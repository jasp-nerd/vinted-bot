"""An AI verdict that arrives after its alert: the alert is edited, once, in place."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import httpx

from tests.ai_fakes import WISH, sneaker, verdict_content
from vinted_bot import managed
from vinted_bot.config import Settings
from vinted_bot.db.repo import CachedVerdict, Query, Repo
from vinted_bot.deliver.dispatcher import Dispatcher


class Telegram:
    """A Telegram Bot API that accepts everything and numbers the messages it keeps."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        method = request.url.path.rsplit("/", 1)[-1]
        self.calls.append((method, json.loads(request.content)))
        return httpx.Response(200, json={"ok": True, "result": {"message_id": len(self.calls)}})


async def setup(repo: Repo) -> tuple[Query, int]:
    query_id = await repo.add_query(
        name="sneakers",
        url="https://www.vinted.fr/catalog?search_text=air+max",
        tld="fr",
        params={},
        poll_interval_s=60,
        ai_wish=WISH,
        ai_mode="annotate",
    )
    query = await repo.get_query(query_id)
    assert query is not None
    place = await repo.add_destination(kind="telegram", name="me", config={"chat_id": "123"})
    await managed.set_telegram_token(repo, "111111:" + "a" * 35)
    return query, place


def dispatcher(repo: Repo, settings: Settings, telegram: Telegram) -> Dispatcher:
    return Dispatcher(
        repo=repo,
        settings=settings,
        stop=asyncio.Event(),
        work_available=asyncio.Event(),
        client=httpx.AsyncClient(transport=httpx.MockTransport(telegram)),
    )


async def a_verdict_arrives(repo: Repo, query: Query) -> None:
    content = verdict_content()
    stored = {
        "decision": "alert",
        "summary": content["summary"],
        "reasons": [],
        "requirements": [],
        "fair_price_low": 40,
        "fair_price_high": 70,
        "currency": "EUR",
        "price_label": "good",
        "red_flags": [],
        "ask_seller": None,
        "language": "en",
        "model": "m",
        "cost_usd": None,
        "ms": 1,
    }
    await repo.ai_record(
        query.id,
        4242,
        wish_hash="w",
        verdict=CachedVerdict("m", "alert", stored),
        cost_usd=None,
        gate=False,
    )


async def test_a_sent_alert_is_edited_with_the_verdict(repo: Repo, settings: Settings) -> None:
    query, place = await setup(repo)
    await repo.record_new_items(query, [sneaker()], [place], ai_pending=True)
    telegram = Telegram()
    await dispatcher(repo, settings, telegram).drain()
    await a_verdict_arrives(repo, query)
    await dispatcher(repo, settings, telegram).drain()
    method, params = telegram.calls[-1]
    assert (method, params["message_id"], "AI: match" in params["caption"]) == (
        "editMessageCaption",
        1,
        True,
    )


async def test_an_edit_is_sent_once(repo: Repo, settings: Settings) -> None:
    query, place = await setup(repo)
    await repo.record_new_items(query, [sneaker()], [place], ai_pending=True)
    telegram = Telegram()
    await dispatcher(repo, settings, telegram).drain()
    await a_verdict_arrives(repo, query)
    await a_verdict_arrives(repo, query)
    await dispatcher(repo, settings, telegram).drain()
    await dispatcher(repo, settings, telegram).drain()
    assert [method for method, _ in telegram.calls] == ["sendPhoto", "editMessageCaption"]


async def test_an_alert_that_cannot_be_edited_is_left_as_it_was(
    repo: Repo, settings: Settings
) -> None:
    query, place = await setup(repo)
    await repo.record_new_items(query, [sneaker()], [place], ai_pending=True)
    [alert] = await repo.claim_batch(place, 10)
    await repo.mark_sent([alert.outbox_id])
    await a_verdict_arrives(repo, query)
    telegram = Telegram()
    await dispatcher(repo, settings, telegram).drain()
    assert telegram.calls == []
