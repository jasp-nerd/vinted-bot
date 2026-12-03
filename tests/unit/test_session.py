"""Anonymous sessions: how many homepage loads things cost, and what gets replaced when."""

from __future__ import annotations

import asyncio

import pytest
import structlog

from tests.conftest import ScriptedTransport
from vinted_bot.db import Database
from vinted_bot.vinted.errors import BlockedError
from vinted_bot.vinted.proxies import ProxyRotation
from vinted_bot.vinted.session import SessionManager
from vinted_bot.vinted.transport import Response, TransportPool


def homepage_loads(transport: ScriptedTransport) -> int:
    return sum(1 for request in transport.requests if request["url"].endswith(".fr/"))


async def test_searches_starting_together_share_one_homepage_load(
    db: Database, transport: ScriptedTransport
) -> None:
    sessions = SessionManager(db, transport)

    await asyncio.gather(*(sessions.get("fr") for _ in range(5)))

    assert homepage_loads(transport) == 1


async def test_a_session_just_replaced_by_another_search_is_kept(
    db: Database, transport: ScriptedTransport
) -> None:
    sessions = SessionManager(db, transport)
    await sessions.get("fr")

    # A second search reports the same refusal after the first already rotated.
    await sessions.rotate("fr")

    assert homepage_loads(transport) == 1


async def test_a_session_refused_right_after_it_was_made_is_still_replaced(
    db: Database, transport: ScriptedTransport
) -> None:
    sessions = SessionManager(db, transport)
    session = await sessions.get("fr")
    session.failed = True

    await sessions.invalidate("fr")
    await sessions.get("fr")

    assert homepage_loads(transport) == 2


async def test_a_refused_rotation_keeps_the_session_that_works(
    db: Database, transport: ScriptedTransport
) -> None:
    sessions = SessionManager(db, transport, rotate_after_minutes=60)
    working = await sessions.get("fr")
    working.created_at -= 600  # old enough to be worth replacing
    transport.queue_root(Response(status_code=403, text="", headers={}, cookies={}))

    with pytest.raises(BlockedError):
        await sessions.rotate("fr")

    assert await sessions.get("fr") is working
    assert homepage_loads(transport) == 2, "no third homepage load to replace it"


async def test_an_expired_session_is_logged_once_when_it_is_replaced(
    db: Database, transport: ScriptedTransport
) -> None:
    sessions = SessionManager(db, transport, rotate_after_minutes=0)
    await sessions.get("fr")

    with structlog.testing.capture_logs() as events:
        await sessions.get("fr")

    assert [event["event"] for event in events].count("session.expired") == 1


async def test_the_market_comes_from_the_cookie_the_site_set(
    db: Database, transport: ScriptedTransport
) -> None:
    transport.queue_root(
        Response(
            status_code=200,
            text="",
            headers={},
            cookies={"access_token_web": "t", "anonymous-iso-locale": "nl-NL"},
        )
    )

    session = await SessionManager(db, transport).get("bg")

    assert session.locale == "nl-NL"


async def test_without_that_cookie_the_market_follows_the_site(
    db: Database, transport: ScriptedTransport
) -> None:
    session = await SessionManager(db, transport).get("pl")

    assert session.locale == "pl-PL"


async def test_a_session_minted_through_a_proxy_goes_out_through_it_after_a_restart(
    db: Database, transport: ScriptedTransport
) -> None:
    """The proxy was not stored, so after a restart a cookie a proxy obtained was replayed
    from the direct address."""
    proxy = "http://user:secret@proxy.test:8080"
    built: list[str | None] = []

    def build(route: str | None) -> ScriptedTransport:
        built.append(route)
        return transport

    first = SessionManager(db, TransportPool(build), proxies=ProxyRotation(proxies=[proxy]))
    await first.get("fr")

    restarted = SessionManager(db, TransportPool(build), proxies=ProxyRotation(proxies=[proxy]))
    session = await restarted.get("fr")

    assert session.proxy == proxy
    assert homepage_loads(transport) == 1


async def test_a_session_whose_proxy_was_removed_is_not_reused(
    db: Database, transport: ScriptedTransport
) -> None:
    pool = TransportPool(lambda _: transport)
    old = ProxyRotation(proxies=["http://proxy.test:8080"])
    await SessionManager(db, pool, proxies=old).get("fr")

    session = await SessionManager(db, pool, proxies=ProxyRotation()).get("fr")

    assert session.proxy is None
    assert homepage_loads(transport) == 2


async def test_a_proxy_s_password_is_never_stored(
    db: Database, transport: ScriptedTransport
) -> None:
    proxy = ProxyRotation(proxies=["http://user:secret@proxy.test:8080"])
    await SessionManager(db, TransportPool(lambda _: transport), proxies=proxy).get("fr")

    rows = await db.fetch_all("SELECT * FROM sessions")

    assert "secret" not in repr([tuple(row) for row in rows])


async def test_requests_are_counted_without_a_database_write_each(
    db: Database, transport: ScriptedTransport
) -> None:
    sessions = SessionManager(db, transport)
    session = await sessions.get("fr")

    for _ in range(3):
        await sessions.note_request(session)

    stored = await db.fetch_value("SELECT request_count FROM sessions WHERE tld = 'fr'")
    assert (session.request_count, stored) == (3, 1)
