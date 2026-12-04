"""The AI verdict between finding a listing and its alert: asked after, never in the way."""

from __future__ import annotations

import asyncio
import sqlite3
import time
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from tests.ai_fakes import WISH, Endpoint, chat_reply, openrouter, sneaker, verdict_content
from tests.conftest import ScriptedTransport
from vinted_bot.ai.hub import AiHub
from vinted_bot.config import Settings
from vinted_bot.db import Database
from vinted_bot.db.repo import Query, Repo
from vinted_bot.engine import ai as engine_ai
from vinted_bot.engine.ai import GATE_WAIT_S, QUEUE_LIMIT, AiRunner
from vinted_bot.engine.poller import Poller
from vinted_bot.vinted.client import VintedClient
from vinted_bot.vinted.errors import BlockedError
from vinted_bot.vinted.models import ItemSnapshot
from vinted_bot.vinted.session import SessionManager


async def a_search(repo: Repo, *, mode: str = "annotate", wish: str = WISH) -> Query:
    query_id = await repo.add_query(
        name="sneakers",
        url=f"https://www.vinted.fr/catalog?search_text={mode}{len(wish)}",
        tld="fr",
        params={},
        poll_interval_s=60,
        ai_wish=wish,
        ai_mode=mode,
    )
    query = await repo.get_query(query_id)
    assert query is not None
    return query


async def connected(repo: Repo, endpoint: Endpoint) -> AiHub:
    hub = AiHub(repo, endpoint.client())
    await hub.save(openrouter(), preset="openrouter")
    return hub


async def a_place(repo: Repo, kind: str = "telegram") -> int:
    config: dict[str, Any] = (
        {"chat_id": "42"} if kind == "telegram" else {"url": "https://ntfy.sh/test-topic"}
    )
    return await repo.add_destination(kind=kind, name=kind, config=config)


async def found(
    repo: Repo, query: Query, destination_ids: list[int], *, gate: bool = False, **extra: Any
) -> None:
    await repo.record_new_items(
        query,
        [sneaker()],
        destination_ids,
        ai_pending=True,
        gate_until=int(time.time()) + GATE_WAIT_S if gate else None,
        **extra,
    )


async def outbox(repo: Repo) -> list[Any]:
    return await repo._db.fetch_all("SELECT * FROM outbox ORDER BY id")


async def query_item(repo: Repo, query: Query) -> Any:
    return await repo._db.fetch_one(
        "SELECT * FROM query_items WHERE query_id = ? AND item_id = 4242", (query.id,)
    )


async def test_a_verdict_is_kept_with_the_find(repo: Repo) -> None:
    query = await a_search(repo)
    await found(repo, query, [])
    runner = AiRunner(repo=repo, hub=await connected(repo, Endpoint(chat_reply(verdict_content()))))
    await runner.handle(query, sneaker(), None)
    row = await query_item(repo, query)
    assert (row["ai_state"], row["ai_verdict_id"] is not None) == ("done", True)


async def test_an_alert_still_queued_is_drawn_with_the_verdict(repo: Repo) -> None:
    query = await a_search(repo)
    place = await a_place(repo)
    await found(repo, query, [place])
    runner = AiRunner(repo=repo, hub=await connected(repo, Endpoint(chat_reply(verdict_content()))))
    await runner.handle(query, sneaker(), None)
    [pending] = await repo.claim_batch(place, 10)
    assert (pending.ai_verdict or {}).get("decision") == "alert"


async def test_a_sent_telegram_alert_gets_an_edit(repo: Repo) -> None:
    query = await a_search(repo)
    place = await a_place(repo)
    await found(repo, query, [place])
    [pending] = await repo.claim_batch(place, 10)
    await repo.mark_sent([pending.outbox_id], refs={pending.outbox_id: "photo:77"})
    runner = AiRunner(repo=repo, hub=await connected(repo, Endpoint(chat_reply(verdict_content()))))
    await runner.handle(query, sneaker(), None)
    [edit] = await repo.claim_batch(place, 10)
    assert (edit.kind, edit.reply_ref) == ("ai_update", "photo:77")


async def test_a_place_that_cannot_edit_gets_no_edit(repo: Repo) -> None:
    query = await a_search(repo)
    place = await a_place(repo, "ntfy")
    await found(repo, query, [place])
    [pending] = await repo.claim_batch(place, 10)
    await repo.mark_sent([pending.outbox_id])
    runner = AiRunner(repo=repo, hub=await connected(repo, Endpoint(chat_reply(verdict_content()))))
    await runner.handle(query, sneaker(), None)
    assert len(await outbox(repo)) == 1


async def test_an_edit_waits_for_the_alert_being_sent(repo: Repo) -> None:
    query = await a_search(repo)
    place = await a_place(repo)
    await found(repo, query, [place])
    await repo.claim_batch(place, 10)
    runner = AiRunner(repo=repo, hub=await connected(repo, Endpoint(chat_reply(verdict_content()))))
    await runner.handle(query, sneaker(), None)
    assert await repo.claim_batch(place, 10) == []


async def test_gate_mode_holds_the_alert(repo: Repo) -> None:
    query = await a_search(repo, mode="gate")
    place = await a_place(repo)
    await found(repo, query, [place], gate=True)
    assert await repo.claim_batch(place, 10) == []


async def test_a_match_releases_a_held_alert(repo: Repo) -> None:
    query = await a_search(repo, mode="gate")
    place = await a_place(repo)
    await found(repo, query, [place], gate=True)
    runner = AiRunner(repo=repo, hub=await connected(repo, Endpoint(chat_reply(verdict_content()))))
    await runner.handle(query, sneaker(), None)
    assert len(await repo.claim_batch(place, 10)) == 1


async def test_a_skip_drops_a_held_alert(repo: Repo) -> None:
    query = await a_search(repo, mode="gate")
    place = await a_place(repo)
    await found(repo, query, [place], gate=True)
    reply = chat_reply(verdict_content(verdict="skip", summary="Size 44, not 42."))
    runner = AiRunner(repo=repo, hub=await connected(repo, Endpoint(reply)))
    await runner.handle(query, sneaker(), None)
    [row] = await outbox(repo)
    assert row["status"] == "cancelled"


async def test_a_skipped_find_says_why_under_not_sent(repo: Repo) -> None:
    query = await a_search(repo, mode="gate")
    place = await a_place(repo)
    await found(repo, query, [place], gate=True)
    reply = chat_reply(verdict_content(verdict="skip", summary="Size 44, not 42."))
    runner = AiRunner(repo=repo, hub=await connected(repo, Endpoint(reply)))
    await runner.handle(query, sneaker(), None)
    [rejection] = await repo.rejections_for(query.id)
    assert (rejection.reason, rejection.detail) == ("ai_skip", "Size 44, not 42.")


async def test_a_failing_model_lets_a_held_alert_go(repo: Repo) -> None:
    query = await a_search(repo, mode="gate")
    place = await a_place(repo)
    await found(repo, query, [place], gate=True)
    broken = Endpoint(httpx.Response(401, json={"error": {"message": "revoked"}}))
    await AiRunner(repo=repo, hub=await connected(repo, broken)).handle(query, sneaker(), None)
    assert len(await repo.claim_batch(place, 10)) == 1


async def test_the_gate_does_not_cut_quiet_hours_short(repo: Repo) -> None:
    query = await a_search(repo, mode="gate")
    place = await a_place(repo)
    await found(repo, query, [place], gate=True, hold_until=int(time.time()) + 3600)
    runner = AiRunner(repo=repo, hub=await connected(repo, Endpoint(chat_reply(verdict_content()))))
    await runner.handle(query, sneaker(), None)
    assert await repo.claim_batch(place, 10) == []


async def test_a_second_search_with_the_same_wish_costs_no_second_call(repo: Repo) -> None:
    first, second = await a_search(repo), await a_search(repo, mode="gate")
    await found(repo, first, [])
    await found(repo, second, [])
    endpoint = Endpoint(chat_reply(verdict_content()))
    runner = AiRunner(repo=repo, hub=await connected(repo, endpoint))
    await runner.handle(first, sneaker(), None)
    await runner.handle(second, sneaker(), None)
    assert ((await query_item(repo, second))["ai_state"], len(endpoint.requests)) == ("done", 1)


async def test_the_listing_page_is_read_for_the_description(repo: Repo) -> None:
    query = await a_search(repo)
    await found(repo, query, [])
    endpoint = Endpoint(chat_reply(verdict_content()))

    async def page(tld: str, item_id: int) -> ItemSnapshot:
        return ItemSnapshot(item_id=item_id, tld=tld, description="Worn twice, like new.")

    runner = AiRunner(repo=repo, hub=await connected(repo, endpoint), item_snapshot=page)
    await runner.handle(query, sneaker(), None)
    assert "Worn twice, like new." in endpoint.bodies()[0]["messages"][1]["content"][0]["text"]


async def test_a_refused_listing_page_still_gets_a_verdict(repo: Repo) -> None:
    query = await a_search(repo)
    await found(repo, query, [])

    async def refused(tld: str, item_id: int) -> ItemSnapshot:
        raise BlockedError("403")

    hub = await connected(repo, Endpoint(chat_reply(verdict_content())))
    await AiRunner(repo=repo, hub=hub, item_snapshot=refused).handle(query, sneaker(), None)
    assert (await query_item(repo, query))["ai_state"] == "done"


async def test_a_full_queue_lets_a_held_alert_go(repo: Repo) -> None:
    query = await a_search(repo, mode="gate")
    place = await a_place(repo)
    await found(repo, query, [place], gate=True)
    runner = AiRunner(repo=repo, hub=await connected(repo, Endpoint()))
    for _ in range(QUEUE_LIMIT):
        await runner.submit(query, sneaker(item_id=1), None)
    await runner.submit(query, sneaker(), None)
    assert len(await repo.claim_batch(place, 10)) == 1


async def test_nothing_is_wanted_until_a_model_is_connected(repo: Repo) -> None:
    query = await a_search(repo)
    runner = AiRunner(repo=repo, hub=AiHub(repo, httpx.AsyncClient()))
    assert runner.wanted(query) is False


async def test_todays_spend_counts_answers_that_never_became_a_verdict(repo: Repo) -> None:
    """Otherwise a model that keeps answering off the schema spends past the daily limit."""
    query = await a_search(repo)
    await found(repo, query, [])
    unreadable = Endpoint(chat_reply("not json", cost=0.0004), chat_reply("still not", cost=0.0004))
    hub = await connected(repo, unreadable)
    await AiRunner(repo=repo, hub=hub).handle(query, sneaker(), None)
    assert await hub.spent_today() == (0, 0.0008)


async def test_an_emptied_daily_limit_stays_empty(repo: Repo) -> None:
    """Saving no limit used to bring the $0.50 default back."""
    hub = AiHub(repo, httpx.AsyncClient())
    await hub.save(openrouter(daily_budget_usd=None), preset="openrouter")
    config = await AiHub(repo, httpx.AsyncClient()).config()
    assert config is not None and config.daily_budget_usd is None


async def test_a_database_error_costs_one_verdict_not_the_worker(
    repo: Repo, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The worker's crash used to take the whole app down with it."""
    query = await a_search(repo)
    await found(repo, query, [])
    runner = AiRunner(repo=repo, hub=await connected(repo, Endpoint(chat_reply(verdict_content()))))
    real = repo.ai_cached
    calls = 0

    async def locked_once(item_id: int, wish_hash: str) -> Any:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise sqlite3.OperationalError("database is locked")
        return await real(item_id, wish_hash)

    monkeypatch.setattr(repo, "ai_cached", locked_once)
    stop = asyncio.Event()
    running = asyncio.create_task(runner.run(stop))
    await runner.submit(query, sneaker(), None)
    await runner.submit(query, sneaker(), None)
    await asyncio.wait_for(runner.drain(), 5)
    stop.set()
    await asyncio.wait_for(running, 5)
    assert (await query_item(repo, query))["ai_state"] == "done"


async def test_a_slow_model_gets_its_own_timeout_after_waiting_its_turn(
    repo: Repo, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The Codex CLI may take two minutes, but the runner cut every call off at 90 s."""
    monkeypatch.setattr(engine_ai, "JUDGE_WAIT_S", 0.05)
    query = await a_search(repo)
    await found(repo, query, [])
    hub = AiHub(repo, Endpoint(chat_reply(verdict_content())).client())
    await hub.save(openrouter(timeout_s=2.0), preset="openrouter")
    judge = hub.judge

    async def slow(*args: Any, **kwargs: Any) -> Any:
        await asyncio.sleep(0.2)
        return await judge(*args, **kwargs)

    monkeypatch.setattr(hub, "judge", slow)
    await AiRunner(repo=repo, hub=hub).handle(query, sneaker(), None)
    assert (await query_item(repo, query))["ai_state"] == "done"


async def test_todays_spend_counts_the_verdicts(repo: Repo) -> None:
    query = await a_search(repo)
    await found(repo, query, [])
    hub = await connected(repo, Endpoint(chat_reply(verdict_content(), cost=0.0007)))
    await AiRunner(repo=repo, hub=hub).handle(query, sneaker(), None)
    assert await hub.spent_today() == (1, 0.0007)


async def a_checked_search(
    transport: ScriptedTransport,
    repo: Repo,
    settings: Settings,
    db: Database,
    make_item: Callable[..., dict[str, Any]],
    *,
    mode: str,
    runner: AiRunner,
) -> Query:
    """A search with a wish, checked twice: once to seed, once finding a new listing."""
    query = await a_search(repo, mode=mode)
    place = await a_place(repo, "ntfy")
    await repo.route(query.id, place)
    sessions = SessionManager(db, transport)
    poller = Poller(
        query,
        repo=repo,
        client=VintedClient(transport, sessions),
        sessions=sessions,
        settings=settings,
        stop=asyncio.Event(),
        ai=runner,
    )
    now = int(time.time())
    transport.queue_catalog([make_item(1, photo_ts=now - 300)])
    await poller.tick()
    transport.queue_catalog([make_item(2, photo_ts=now - 10), make_item(1, photo_ts=now - 300)])
    await poller.tick()
    return query


async def test_a_check_asks_the_ai_about_what_it_announces(
    transport: ScriptedTransport,
    repo: Repo,
    settings: Settings,
    db: Database,
    make_item: Callable[..., dict[str, Any]],
) -> None:
    endpoint = Endpoint(chat_reply(verdict_content()))
    runner = AiRunner(repo=repo, hub=await connected(repo, endpoint))
    query = await a_checked_search(
        transport, repo, settings, db, make_item, mode="annotate", runner=runner
    )
    job = runner._queue.get_nowait()
    assert (job.query.id, job.item.item_id) == (query.id, 2)


async def test_a_gated_check_holds_its_alert_for_the_verdict(
    transport: ScriptedTransport,
    repo: Repo,
    settings: Settings,
    db: Database,
    make_item: Callable[..., dict[str, Any]],
) -> None:
    runner = AiRunner(repo=repo, hub=await connected(repo, Endpoint()))
    await a_checked_search(transport, repo, settings, db, make_item, mode="gate", runner=runner)
    [row] = await outbox(repo)
    assert row["next_attempt_at"] > time.time()


async def test_a_check_without_a_model_asks_nothing(
    transport: ScriptedTransport,
    repo: Repo,
    settings: Settings,
    db: Database,
    make_item: Callable[..., dict[str, Any]],
) -> None:
    runner = AiRunner(repo=repo, hub=AiHub(repo, httpx.AsyncClient()))
    await a_checked_search(transport, repo, settings, db, make_item, mode="gate", runner=runner)
    [row] = await outbox(repo)
    assert (runner._queue.qsize(), row["next_attempt_at"] <= time.time()) == (0, True)
