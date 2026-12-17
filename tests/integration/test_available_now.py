"""A saved search's "Available now" page: what it asks Vinted, what it shows, when it rests."""

from __future__ import annotations

import asyncio
import html
from collections.abc import Callable, Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.conftest import LOCAL_CLIENT, ScriptedTransport
from vinted_bot.config import Settings
from vinted_bot.db import Database
from vinted_bot.db.repo import Repo
from vinted_bot.vinted.client import PER_PAGE, VintedClient
from vinted_bot.vinted.errors import RateLimitedError, RestingError
from vinted_bot.vinted.session import SessionManager
from vinted_bot.vinted.traffic import Traffic
from vinted_bot.web import preview
from vinted_bot.web.available import site_params
from vinted_bot.web.preview import PreviewService
from vinted_bot.web.server import create_app

MakeItem = Callable[..., dict[str, Any]]


@pytest.fixture
def vinted(db: Database, transport: ScriptedTransport) -> VintedClient:
    return VintedClient(None, SessionManager(db, transport, traffic=transport.traffic))


@pytest.fixture
def dashboard(
    tmp_path: Path, repo: Repo, vinted: VintedClient, monkeypatch: pytest.MonkeyPatch
) -> Iterator[TestClient]:
    monkeypatch.setattr(preview, "MIN_GAP_S", 0.0)
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        db_path=tmp_path / "app.db",
        timezone="UTC",
    )
    app = create_app(settings, repo, client=vinted)
    with TestClient(app, base_url="http://127.0.0.1", client=LOCAL_CLIENT) as client:
        yield client


async def _search(repo: Repo, **filters: Any) -> int:
    return await repo.add_query(
        name="Nike",
        url="https://www.vinted.fr/catalog?search_text=nike",
        tld="fr",
        params={"search_text": "nike", "order": "newest_first"},
        poll_interval_s=60,
        **filters,
    )


def _searches_sent(transport: ScriptedTransport) -> list[dict[str, Any]]:
    return [request for request in transport.requests if "/svc-catalogue/" in request["url"]]


def _open(dashboard: TestClient, query_id: int) -> str:
    return html.unescape(dashboard.get(f"/searches/{query_id}/available").text)


# --- What it shows ---------------------------------------------------------------------


async def test_it_shows_the_listings_the_filters_keep(
    dashboard: TestClient, repo: Repo, transport: ScriptedTransport, make_item: MakeItem
) -> None:
    query_id = await _search(repo, max_total_price=Decimal(30))
    transport.queue_catalog(
        [
            make_item(1, photo_ts=0, title="Cheap one", price="10.0"),
            make_item(2, photo_ts=0, title="Dear one", price="90.0"),
        ]
    )

    page = _open(dashboard, query_id)

    assert ("Cheap one" in page, "Dear one" in page, "Too expensive" in page) == (True, False, True)


async def test_a_listing_someone_paid_to_push_up_is_still_for_sale(
    dashboard: TestClient, repo: Repo, transport: ScriptedTransport, make_item: MakeItem
) -> None:
    """For alerts a bump is old news. Here old listings are the point."""
    query_id = await _search(repo)
    transport.queue_catalog([make_item(1, photo_ts=0, title="Pushed up", promoted=True)])

    assert "Pushed up" in _open(dashboard, query_id)


async def test_blocked_sellers_are_left_out(
    dashboard: TestClient, repo: Repo, transport: ScriptedTransport, make_item: MakeItem
) -> None:
    query_id = await _search(repo)
    await repo.block_seller(1, login="seller", tld="fr", reason="test")
    transport.queue_catalog([make_item(1, photo_ts=0, title="Theirs")])

    assert "Theirs" not in _open(dashboard, query_id)


async def test_several_sites_are_read_once_each_and_sorted_together(
    dashboard: TestClient, repo: Repo, transport: ScriptedTransport, make_item: MakeItem
) -> None:
    query_id = await _search(repo, extra_tlds=["be"])
    transport.queue_catalog([make_item(1, photo_ts=0, title="Middle", price="20.0")])
    transport.queue_catalog(
        [
            make_item(2, photo_ts=0, title="Lowest", price="10.0"),
            make_item(3, photo_ts=0, title="Highest", price="30.0"),
        ]
    )

    page = _open(dashboard, query_id)

    assert len(_searches_sent(transport)) == 2
    places = [page.index(f'title="{title}"') for title in ("Lowest", "Middle", "Highest")]
    assert places == sorted(places)


async def test_the_copy_on_the_search_s_own_site_is_the_one_shown(
    dashboard: TestClient, repo: Repo, transport: ScriptedTransport, make_item: MakeItem
) -> None:
    query_id = await _search(repo, extra_tlds=["be"])
    transport.queue_catalog([make_item(1, photo_ts=0, title="Own site")])
    transport.queue_catalog([make_item(1, photo_ts=0, title="Other site")])

    page = _open(dashboard, query_id)

    assert ("Own site" in page, "Other site" in page) == (True, False)


async def test_prices_in_different_currencies_are_compared_by_what_they_are_worth(
    dashboard: TestClient, repo: Repo, transport: ScriptedTransport, make_item: MakeItem
) -> None:
    await repo.set_state_value("exchange_rates", '{"fetched_at": 1, "rates": {"GBP": "0.8"}}')
    query_id = await _search(repo, extra_tlds=["co.uk"])
    euros = {"amount": "11.0", "currency_code": "EUR"}
    pounds = {"amount": "10.0", "currency_code": "GBP"}
    transport.queue_catalog(
        [
            make_item(1, photo_ts=0, title="Eleven euros")
            | {"price": euros, "total_item_price": euros}
        ]
    )
    transport.queue_catalog(
        [
            make_item(2, photo_ts=0, title="Ten pounds")
            | {"price": pounds, "total_item_price": pounds}
        ]
    )

    page = _open(dashboard, query_id)

    assert page.index('title="Eleven euros"') < page.index('title="Ten pounds"')


async def test_a_full_page_says_there_may_be_more(
    dashboard: TestClient, repo: Repo, transport: ScriptedTransport, make_item: MakeItem
) -> None:
    query_id = await _search(repo)
    transport.queue_catalog([make_item(n, photo_ts=0) for n in range(1, PER_PAGE + 1)])

    assert "There may be more on Vinted" in _open(dashboard, query_id)


async def test_a_page_with_room_left_does_not(
    dashboard: TestClient, repo: Repo, transport: ScriptedTransport, make_item: MakeItem
) -> None:
    query_id = await _search(repo)
    transport.queue_catalog([make_item(1, photo_ts=0)])

    assert "There may be more on Vinted" not in _open(dashboard, query_id)


@pytest.mark.parametrize("paused", [True, False])
async def test_an_empty_page_says_whether_alerts_will_follow(
    dashboard: TestClient, repo: Repo, paused: bool
) -> None:
    query_id = await _search(repo)
    await repo.set_paused(query_id, paused)

    page = _open(dashboard, query_id)

    assert ("This search is paused" in page, "You'll get an alert" in page) == (paused, not paused)


async def test_it_says_which_filters_it_did_not_apply(
    dashboard: TestClient, repo: Repo, transport: ScriptedTransport, make_item: MakeItem
) -> None:
    query_id = await _search(repo, countries=["FR"])
    transport.queue_catalog([make_item(1, photo_ts=0)])

    assert "aren't applied here" in _open(dashboard, query_id)


# --- What it asks Vinted ---------------------------------------------------------------


async def test_it_asks_for_the_cheapest_first(
    dashboard: TestClient, repo: Repo, transport: ScriptedTransport
) -> None:
    _open(dashboard, await _search(repo))

    (request,) = _searches_sent(transport)
    assert request["params"]["order"] == "price_low_to_high"


async def test_a_minimum_price_starts_the_page_near_it(
    dashboard: TestClient, repo: Repo, transport: ScriptedTransport
) -> None:
    """The ninety-six cheapest of a broad search all cost 1, so a search from 20 up would
    show nothing. 18.38 plus 5% plus 0.70 is 20."""
    _open(dashboard, await _search(repo, min_total_price=Decimal(20)))

    (request,) = _searches_sent(transport)
    assert Decimal("18.36") < Decimal(request["params"]["price_from"]) < Decimal("18.38")


async def test_a_minimum_is_converted_for_a_site_with_another_currency(repo: Repo) -> None:
    query = await repo.get_query(await _search(repo, min_total_price=Decimal(20)))
    assert query is not None

    # 16 pounds, less 0.56 and then 5%. Without a rate there is no telling what 20 euros are.
    assert site_params(query, "co.uk", {"GBP": Decimal("0.8")})["price_from"] == "14.70"
    assert "price_from" not in site_params(query, "co.uk", {})


async def test_a_search_on_one_foreign_site_needs_no_rate_for_its_minimum(repo: Repo) -> None:
    """Rates are only fetched for searches across currencies, so this one may have none."""
    query_id = await repo.add_query(
        name="Nike",
        url="https://www.vinted.co.uk/catalog?search_text=nike",
        tld="co.uk",
        params={"search_text": "nike"},
        poll_interval_s=60,
        min_total_price=Decimal(21),
    )
    query = await repo.get_query(query_id)
    assert query is not None

    assert site_params(query, "co.uk", {})["price_from"] == "20.00"


async def test_a_lowest_price_stored_with_a_comma_is_understood(
    dashboard: TestClient, repo: Repo, transport: ScriptedTransport
) -> None:
    query_id = await repo.add_query(
        name="Nike",
        url="https://www.vinted.fr/catalog?search_text=nike",
        tld="fr",
        params={"search_text": "nike", "price_from": "19,50"},
        poll_interval_s=60,
        min_total_price=Decimal(20),
    )

    _open(dashboard, query_id)

    (request,) = _searches_sent(transport)
    assert Decimal("19.48") < Decimal(request["params"]["price_from"]) < Decimal("19.50")


async def test_a_minimum_smaller_than_the_fee_starts_at_nothing(
    dashboard: TestClient, repo: Repo, transport: ScriptedTransport
) -> None:
    _open(dashboard, await _search(repo, min_total_price=Decimal("0.50")))

    (request,) = _searches_sent(transport)
    assert Decimal(0) < Decimal(request["params"]["price_from"]) < Decimal("0.01")


async def test_opening_it_again_within_a_minute_asks_nothing(
    dashboard: TestClient, repo: Repo, transport: ScriptedTransport, make_item: MakeItem
) -> None:
    query_id = await _search(repo)
    transport.queue_catalog([make_item(1, photo_ts=0, title="Kept")])
    _open(dashboard, query_id)

    assert "Kept" in _open(dashboard, query_id)
    assert len(_searches_sent(transport)) == 1


async def test_an_expired_session_is_renewed_on_the_spot(
    dashboard: TestClient, repo: Repo, transport: ScriptedTransport, make_item: MakeItem
) -> None:
    """With every search paused, nothing else would renew it."""
    query_id = await _search(repo)
    transport.queue_status(401)
    transport.queue_catalog([make_item(1, photo_ts=0, title="Second try")])

    assert "Second try" in _open(dashboard, query_id)


# --- When Vinted says no ---------------------------------------------------------------


async def test_after_a_refusal_it_asks_nothing_for_a_while(
    dashboard: TestClient, repo: Repo, transport: ScriptedTransport
) -> None:
    query_id = await _search(repo)
    transport.queue_status(403)
    first = _open(dashboard, query_id)
    asked = len(transport.requests)

    second = _open(dashboard, query_id)

    assert ("Taking a break until" in first, "Taking a break until" in second) == (True, True)
    assert len(transport.requests) == asked


async def test_a_refusal_met_by_an_alerts_seller_lookup_counts_too(
    dashboard: TestClient, repo: Repo, transport: ScriptedTransport, vinted: VintedClient
) -> None:
    query_id = await _search(repo)
    transport.queue_status(429)
    with pytest.raises(RateLimitedError):
        await vinted.seller("fr", 1)

    assert "Taking a break until" in _open(dashboard, query_id)
    assert _searches_sent(transport) == []


@pytest.mark.parametrize(("asked", "rests"), [("30", 600), ("1800", 1800)])
async def test_the_break_is_ten_minutes_or_longer_if_vinted_asks(
    transport: ScriptedTransport, vinted: VintedClient, asked: str, rests: int
) -> None:
    transport.queue_status(429, **{"retry-after": asked})
    with pytest.raises(RateLimitedError):
        await vinted.search("fr", {"search_text": "nike"})

    assert vinted.rest_s == pytest.approx(rests, abs=2)


async def test_a_refusal_while_it_waits_its_turn_stops_it(
    transport: ScriptedTransport, vinted: VintedClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(preview, "MIN_GAP_S", 0.2)
    previews = PreviewService(vinted)
    await previews.listings("fr", {"search_text": "nike"})
    opened = asyncio.create_task(previews.pages([("fr", {"search_text": "adidas"})]))
    await asyncio.sleep(0)

    transport.traffic.refused(None)

    with pytest.raises(RestingError):
        await opened
    assert len(_searches_sent(transport)) == 1


async def test_a_refusal_by_one_site_stops_the_others_still_in_line(
    db: Database, transport: ScriptedTransport
) -> None:
    transport.traffic = Traffic(20)
    vinted = VintedClient(None, SessionManager(db, transport, traffic=transport.traffic))
    for site in ("fr", "be"):
        await vinted.search(site, {"search_text": "nike"})
    asked = len(_searches_sent(transport))
    transport.queue_status(429)

    with pytest.raises(RestingError):
        await PreviewService(vinted).pages([("fr", {}), ("be", {})])

    assert len(_searches_sent(transport)) == asked + 1


async def test_trying_again_asks_only_the_site_that_failed(
    dashboard: TestClient, repo: Repo, transport: ScriptedTransport, make_item: MakeItem
) -> None:
    query_id = await _search(repo, extra_tlds=["be"])
    transport.queue_catalog([make_item(1, photo_ts=0, title="From France")])
    transport.queue_status(500)
    transport.queue_catalog([make_item(2, photo_ts=0, title="From Belgium")])
    _open(dashboard, query_id)

    page = _open(dashboard, query_id)

    assert ("From France" in page, "From Belgium" in page) == (True, True)
    assert len(_searches_sent(transport)) == 3


async def test_a_passing_error_offers_to_try_again(
    dashboard: TestClient, repo: Repo, transport: ScriptedTransport
) -> None:
    query_id = await _search(repo)
    transport.queue_status(500)

    page = _open(dashboard, query_id)

    assert ("Try again" in page, "Taking a break" in page) == (True, False)


async def test_a_search_that_does_not_exist_is_a_404(dashboard: TestClient) -> None:
    assert dashboard.get("/searches/999/available").status_code == 404


async def test_the_search_page_links_to_it(dashboard: TestClient, repo: Repo) -> None:
    query_id = await _search(repo)

    assert f'href="/searches/{query_id}/available"' in dashboard.get(f"/searches/{query_id}").text
