"""The speed limit on requests to Vinted: how many, in which order, and counting what."""

from __future__ import annotations

import asyncio
import time

import httpx
import pytest

from vinted_bot.app import _transport_pool
from vinted_bot.config import Settings
from vinted_bot.vinted.pace import Pace
from vinted_bot.vinted.transport import HttpxTransport

PER_S = 50


async def _queue_up(pace: Pace, *requests: tuple[str, bool]) -> list[str]:
    """The order requests leave in when they all ask at once behind one just sent."""
    left: list[str] = []

    async def send(name: str, ahead: bool) -> None:
        await pace.wait(ahead=ahead)
        left.append(name)

    await pace.wait()
    await asyncio.gather(*(send(name, ahead) for name, ahead in requests))
    return left


async def test_requests_at_once_leave_no_faster_than_the_limit() -> None:
    started = time.monotonic()

    await _queue_up(Pace(PER_S), *((str(n), False) for n in range(5)))

    assert time.monotonic() - started >= 5 / PER_S * 0.95


async def test_searches_leave_in_the_order_they_asked() -> None:
    order = await _queue_up(Pace(PER_S), ("a", False), ("b", False), ("c", False))

    assert order == ["a", "b", "c"]


async def test_what_an_alert_waits_for_goes_before_waiting_searches() -> None:
    order = await _queue_up(Pace(PER_S), ("search", False), ("seller", True))

    assert order == ["seller", "search"]


async def test_one_that_stopped_waiting_leaves_no_gap() -> None:
    """An alert gives up on a listing's page after a few seconds. Its place must not stay
    reserved, or a low limit would be spent on requests nobody sends."""
    pace = Pace(PER_S)
    await pace.wait()
    gone = [asyncio.create_task(pace.wait()) for _ in range(20)]
    await asyncio.sleep(0)
    for task in gone:
        task.cancel()
    started = time.monotonic()

    await pace.wait()

    assert time.monotonic() - started < 5 / PER_S


async def test_the_limit_holds_after_a_quiet_spell() -> None:
    """Time nobody used is not saved up for a burst."""
    pace = Pace(PER_S)
    await pace.wait()
    await asyncio.sleep(5 / PER_S)
    started = time.monotonic()

    for _ in range(3):
        await pace.wait()

    assert time.monotonic() - started >= 2 / PER_S * 0.95


@pytest.fixture
async def redirecting() -> HttpxTransport:
    """The real transport behind a site that redirects a listing to its full address."""

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/items/1":
            return httpx.Response(301, headers={"location": "/items/1-nike"})
        return httpx.Response(200, text="listing")

    transport = HttpxTransport(pace=Pace(PER_S))
    transport._client._transport = httpx.MockTransport(handler)
    return transport


async def test_a_redirect_counts_as_a_request(redirecting: HttpxTransport) -> None:
    started = time.monotonic()

    for _ in range(2):
        await redirecting.get("https://www.vinted.fr/items/1", headers={})

    assert time.monotonic() - started >= 3 / PER_S * 0.95


async def test_the_measured_time_leaves_out_the_wait_for_a_turn(
    redirecting: HttpxTransport,
) -> None:
    """The time a search took is reported in the usage statistics; a full queue is not
    Vinted being slow."""
    url = "https://www.vinted.fr/items/1-nike"

    answers = await asyncio.gather(*(redirecting.get(url, headers={}) for _ in range(6)))

    assert max(answer.elapsed_s for answer in answers) < 5 / PER_S


async def test_the_app_has_one_limit_whichever_way_requests_leave(settings: Settings) -> None:
    """A limit per proxy would let two proxies send twice what the setting says."""
    pool = _transport_pool(settings.model_copy(update={"max_searches_per_s": PER_S}))
    direct, proxied = pool.get(None), pool.get("http://127.0.0.1:9")
    assert isinstance(direct, HttpxTransport)
    assert isinstance(proxied, HttpxTransport)

    assert direct._pace is not None
    assert direct._pace is proxied._pace

    await pool.aclose()
