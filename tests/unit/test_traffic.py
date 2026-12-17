"""When a request may go to Vinted: how many a second, in which order, and counting what."""

from __future__ import annotations

import asyncio
import time

import httpx
import pytest

from tests.conftest import ScriptedTransport
from vinted_bot.app import _transport_pool
from vinted_bot.config import Settings
from vinted_bot.db import Database
from vinted_bot.vinted import traffic as traffic_module
from vinted_bot.vinted.client import VintedClient
from vinted_bot.vinted.errors import VintedError
from vinted_bot.vinted.session import SessionManager
from vinted_bot.vinted.traffic import Traffic
from vinted_bot.vinted.transport import HttpxTransport, Response

PER_S = 50


async def _queue_up(traffic: Traffic, *requests: tuple[str, bool]) -> list[str]:
    """The order requests leave in when they all ask at once behind one just sent."""
    left: list[str] = []

    async def send(name: str, ahead: bool) -> None:
        await traffic.turn(ahead=ahead)
        left.append(name)

    await traffic.turn()
    await asyncio.gather(*(send(name, ahead) for name, ahead in requests))
    return left


async def test_requests_at_once_leave_no_faster_than_the_limit() -> None:
    started = time.monotonic()

    await _queue_up(Traffic(PER_S), *((str(n), False) for n in range(5)))

    assert time.monotonic() - started >= 5 / PER_S * 0.95


async def test_searches_leave_in_the_order_they_asked() -> None:
    order = await _queue_up(Traffic(PER_S), ("a", False), ("b", False), ("c", False))

    assert order == ["a", "b", "c"]


async def test_what_an_alert_waits_for_goes_before_waiting_searches() -> None:
    order = await _queue_up(Traffic(PER_S), ("search", False), ("seller", True))

    assert order == ["seller", "search"]


async def test_a_search_that_waited_long_enough_goes_before_new_lookups(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With a low limit, lookups alone can use all of it. Searches still get their turn."""
    monkeypatch.setattr(traffic_module, "_HEAD_START_S", 3 / PER_S)
    traffic = Traffic(PER_S)

    async def look_up_forever() -> None:
        while True:
            await traffic.turn(ahead=True)

    lookups = [asyncio.create_task(look_up_forever()) for _ in range(5)]
    await asyncio.sleep(0)
    try:
        async with asyncio.timeout(3):
            await traffic.turn()
    finally:
        for task in lookups:
            task.cancel()


async def test_one_that_stopped_waiting_leaves_no_gap() -> None:
    """An alert gives up on a listing's page after a few seconds. Its place must not stay
    reserved, or a low limit would be spent on requests nobody sends."""
    traffic = Traffic(PER_S)
    await traffic.turn()
    gone = [asyncio.create_task(traffic.turn()) for _ in range(200)]
    await asyncio.sleep(0)
    for task in gone:
        task.cancel()

    async with asyncio.timeout(100 / PER_S):
        await traffic.turn()


async def test_the_limit_holds_after_a_quiet_spell() -> None:
    """Time nobody used is not saved up for a burst."""
    traffic = Traffic(PER_S)
    await traffic.turn()
    await asyncio.sleep(5 / PER_S)
    started = time.monotonic()

    for _ in range(3):
        await traffic.turn()

    assert time.monotonic() - started >= 2 / PER_S * 0.95


@pytest.fixture
async def redirecting() -> HttpxTransport:
    """The real transport behind a site that redirects a listing to its full address."""

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/items/1":
            return httpx.Response(301, headers={"location": "/items/1-nike"})
        return httpx.Response(200, text="listing")

    transport = HttpxTransport(traffic=Traffic(PER_S))
    transport._client._transport = httpx.MockTransport(handler)
    return transport


async def test_a_redirect_counts_as_a_request(redirecting: HttpxTransport) -> None:
    """Whoever asks took a turn for the listing; the address it moved to needs another."""
    started = time.monotonic()

    for _ in range(3):
        await redirecting.get("https://www.vinted.fr/items/1", headers={})

    assert time.monotonic() - started >= 2 / PER_S * 0.95


async def test_the_app_has_one_limit_whichever_way_requests_leave(settings: Settings) -> None:
    """A limit per proxy would let two proxies send twice what the setting says."""
    traffic = Traffic(PER_S)
    pool = _transport_pool(settings, traffic)
    direct, proxied = pool.get(None), pool.get("http://127.0.0.1:9")
    assert isinstance(direct, HttpxTransport)
    assert isinstance(proxied, HttpxTransport)

    assert direct._traffic is proxied._traffic is traffic

    await pool.aclose()


# --- Through a session -----------------------------------------------------------------


@pytest.fixture
def limited(transport: ScriptedTransport) -> Traffic:
    transport.traffic = Traffic(PER_S)
    return transport.traffic


@pytest.mark.parametrize("replaced_while_waiting", [False, True])
async def test_a_slow_homepage_does_not_let_searches_leave_at_once(
    db: Database,
    transport: ScriptedTransport,
    limited: Traffic,
    monkeypatch: pytest.MonkeyPatch,
    replaced_while_waiting: bool,
) -> None:
    """Turns taken while a session is being made would all be used the moment it is there."""
    sent: list[float] = []
    answer = transport._next_response

    async def slow_homepage(
        url: str, headers: dict[str, str], params: dict[str, str] | None
    ) -> tuple[Response, dict[str, str]]:
        del headers, params
        if "/svc-" in url:
            sent.append(time.monotonic())
        else:
            await asyncio.sleep(10 / PER_S)
        response = answer(url)
        return response, response.cookies

    monkeypatch.setattr(transport, "_answer", slow_homepage)
    sessions = SessionManager(db, transport, traffic=limited)
    client = VintedClient(None, sessions)
    if replaced_while_waiting:
        await sessions.get("fr")
    searches = [asyncio.create_task(client.search("fr", {"search_text": str(n)})) for n in range(5)]
    if replaced_while_waiting:
        await asyncio.sleep(0)
        (await sessions.get("fr")).failed = True
        await sessions.discard("fr")

    await asyncio.gather(*searches)

    assert sent[-1] - sent[-4] >= 3 / PER_S * 0.9


async def test_a_search_that_waited_leaves_with_the_session_of_that_moment(
    db: Database, transport: ScriptedTransport, limited: Traffic
) -> None:
    sessions = SessionManager(db, transport, traffic=limited)
    client = VintedClient(None, sessions)
    await client.search("fr", {"search_text": "first"})
    waiting = asyncio.create_task(client.search("fr", {"search_text": "second"}))
    await asyncio.sleep(0)
    (await sessions.get("fr")).failed = True
    transport.queue_root(Response(200, "", {}, {"access_token_web": "replacement"}))
    await sessions.rotate("fr")

    await waiting

    assert transport.requests[-1]["cookies"] == {"access_token_web": "replacement"}


@pytest.mark.parametrize("status", [403, 429])
async def test_a_refused_homepage_starts_the_rest_too(
    db: Database, transport: ScriptedTransport, limited: Traffic, status: int
) -> None:
    transport.queue_root(Response(status, "", {}, {}))

    with pytest.raises(VintedError):
        await SessionManager(db, transport, traffic=limited).get("fr")

    assert limited.rest_s == pytest.approx(600, abs=5)
