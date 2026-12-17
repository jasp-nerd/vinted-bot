"""The advanced-search data layer: page mining, caching, and the filter services."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest

from tests.conftest import ScriptedTransport
from vinted_bot.db import Database
from vinted_bot.db.repo import Repo
from vinted_bot.vinted.errors import MalformedResponseError
from vinted_bot.vinted.session import SessionManager
from vinted_bot.vinted.taxonomy import (
    Taxonomy,
    compact_tree,
    extract_catalog_tree,
    flatten_options,
)
from vinted_bot.vinted.transport import Response

TREE = [
    {
        "id": 1904,
        "title": "Women",
        "url": "/catalog/1904-women",
        "photo": {"url": "irrelevant"},
        "catalogs": [
            {"id": 4, "title": "Clothing", "catalogs": []},
            {"id": 1242, "title": 'Shoes & "sneakers"', "catalogs": []},
        ],
    },
    {"id": 5, "title": "Men", "catalogs": []},
]


def flight_page(
    tree: list[dict[str, Any]] | None = TREE, csrf: str | None = "abc-123-def-456"
) -> str:
    """A page the way Vinted serves it: the data inside an escaped JS string."""
    payload: dict[str, Any] = {}
    if csrf is not None:
        payload["CSRF_TOKEN"] = csrf
    if tree is not None:
        payload["catalogTree"] = tree
    embedded = json.dumps(json.dumps(payload))
    return f"<html><script>self.__next_f.push([1,{embedded}])</script></html>"


# --- Mining the page ------------------------------------------------------------------


def test_the_tree_is_found_inside_the_escaped_flight_payload() -> None:
    tree = extract_catalog_tree(flight_page())

    assert [node["id"] for node in tree] == [1904, 5]
    assert tree[0]["children"][1]["title"] == 'Shoes & "sneakers"'


def test_the_tree_is_found_when_served_as_plain_json_too() -> None:
    html = f'<script>{{"catalogTree":{json.dumps(TREE)}}}</script>'

    tree = extract_catalog_tree(html)

    assert [node["id"] for node in tree] == [1904, 5]


def test_a_page_without_the_tree_says_so() -> None:
    with pytest.raises(MalformedResponseError):
        extract_catalog_tree("<html>just a page</html>")


def test_a_truncated_tree_is_refused_rather_than_half_parsed() -> None:
    html = flight_page()
    cut = html[: html.rindex("]") - 40]

    with pytest.raises(MalformedResponseError):
        extract_catalog_tree(cut)


def test_compacting_keeps_only_what_the_picker_needs() -> None:
    compacted = compact_tree(
        [
            {"id": "7", "title": "  Kids ", "photo": {"big": "blob"}, "catalogs": []},
            {"id": None, "title": "no id"},
            {"title": "no id at all"},
            {"id": 9, "title": ""},
            "not even a dict",
        ]
    )

    assert compacted == [{"id": 7, "title": "Kids", "children": []}]


def test_facet_options_flatten_with_groups_and_counts() -> None:
    options = flatten_options(
        [
            {"id": 6, "title": "New with tags", "items_count": 34047},
            {
                "id": "SHOES-MEN-FR",
                "options": [{"id": "776", "title": "38", "items_count": 5708}],
            },
            {"id": "not-a-number", "title": "skipped"},
            42,
        ]
    )

    assert options == [
        {"id": 6, "title": "New with tags", "count": 34047},
        {"id": 776, "title": "38", "count": 5708, "group": "SHOES-MEN-FR"},
    ]


# --- The service ----------------------------------------------------------------------


class Clock:
    def __init__(self) -> None:
        self.now = 1_000_000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def taxonomy(db: Database, repo: Repo, transport: ScriptedTransport, clock: Clock) -> Taxonomy:
    sessions = SessionManager(db, transport)
    return Taxonomy(sessions, repo, clock=clock)


def queue_page(transport: ScriptedTransport, html: str) -> None:
    transport.queue_root(
        Response(status_code=200, text=html, headers={}, cookies={"access_token_web": "t"})
    )


def queue_bootstrap(transport: ScriptedTransport) -> None:
    """The homepage fetch that mints the session, which happens before any page mining."""
    queue_page(transport, "<html>the homepage</html>")


async def test_the_tree_is_fetched_once_then_served_from_the_database(
    taxonomy: Taxonomy, transport: ScriptedTransport
) -> None:
    queue_bootstrap(transport)
    queue_page(transport, flight_page())

    first = await taxonomy.categories("fr")
    fetches = len(transport.requests)
    second = await taxonomy.categories("fr")

    assert first[0]["title"] == "Women"
    assert second == first
    assert len(transport.requests) == fetches, "the second call should not touch Vinted"


async def test_the_cached_tree_expires_and_is_refetched(
    taxonomy: Taxonomy, transport: ScriptedTransport, clock: Clock
) -> None:
    queue_bootstrap(transport)
    queue_page(transport, flight_page())
    await taxonomy.categories("fr")

    clock.now += 8 * 24 * 3600
    fresh_tree = [{"id": 1, "title": "Everything", "catalogs": []}]
    queue_page(transport, flight_page(tree=fresh_tree))

    tree = await taxonomy.categories("fr")

    assert tree == [{"id": 1, "title": "Everything", "children": []}]


def facet_response(options: list[dict[str, Any]]) -> Response:
    return Response(
        status_code=200,
        text=json.dumps({"filter_code": "status", "options": options}),
        headers={},
        cookies={},
    )


async def test_facets_come_from_the_filter_service_scoped_by_category(
    taxonomy: Taxonomy, transport: ScriptedTransport
) -> None:
    transport.queue(facet_response([{"id": "6", "title": "New", "items_count": 3}]))

    options = await taxonomy.facet_options("fr", "status", "1242")

    assert options == [{"id": 6, "title": "New", "count": 3}]
    request = transport.requests[-1]
    assert request["url"] == "https://api.vinted.fr/svc-filters/filters/facets"
    assert request["params"] == {"filter_code": "status", "attribute_ids[catalog]": "1242"}


async def test_facet_requests_name_the_market_they_want(
    taxonomy: Taxonomy, transport: ScriptedTransport
) -> None:
    transport.queue_root(
        Response(
            status_code=200,
            text="<html></html>",
            headers={},
            cookies={"access_token_web": "t", "anon_id": "anon-1", "anonymous-iso-locale": "pl-PL"},
        )
    )
    transport.queue(facet_response([]))

    await taxonomy.facet_options("pl", "color")

    headers = transport.requests[-1]["headers"]
    assert (headers["Locale"], headers["X-Anon-Id"]) == ("pl-PL", "anon-1")


async def test_a_401_gets_one_fresh_session_and_one_retry(
    taxonomy: Taxonomy, transport: ScriptedTransport
) -> None:
    transport.queue_status(401, json.dumps({"code": "UNAUTHORIZED", "message": "expired"}))
    transport.queue_root(
        Response(
            status_code=200, text="<html></html>", headers={}, cookies={"access_token_web": "a"}
        )
    )
    transport.queue_root(
        Response(
            status_code=200, text="<html></html>", headers={}, cookies={"access_token_web": "b"}
        )
    )
    transport.queue(facet_response([{"id": 1, "title": "Black"}]))

    options = await taxonomy.facet_options("fr", "color")

    assert options == [{"id": 1, "title": "Black"}]
    facet_calls = [r for r in transport.requests if "filters/facets" in r["url"]]
    assert [call["cookies"]["access_token_web"] for call in facet_calls] == ["a", "b"]


async def test_an_unknown_facet_is_refused_locally(taxonomy: Taxonomy) -> None:
    with pytest.raises(ValueError, match="not a filter"):
        await taxonomy.facet_options("fr", "shoe_smell")


async def test_brand_search_without_a_category_uses_the_global_endpoint(
    taxonomy: Taxonomy, transport: ScriptedTransport
) -> None:
    transport.queue(
        Response(
            status_code=200,
            text=json.dumps(
                {"brands": [{"id": 53, "title": "Nike", "item_count": 9, "slug": "nike"}]}
            ),
            headers={},
            cookies={},
        )
    )

    brands = await taxonomy.brands("fr", "nik")

    assert brands == [{"id": 53, "title": "Nike", "count": 9}]
    request = transport.requests[-1]
    assert "/api/v2/brands" in request["url"]
    assert request["params"] == {"keyword": "nik"}


async def test_brand_search_within_a_category_uses_the_scoped_endpoint(
    taxonomy: Taxonomy, transport: ScriptedTransport
) -> None:
    transport.queue(
        Response(
            status_code=200,
            text=json.dumps({"options": [{"id": 53, "title": "Nike"}]}),
            headers={},
            cookies={},
        )
    )

    brands = await taxonomy.brands("fr", "nik", catalog_ids="1242")

    assert brands == [{"id": 53, "title": "Nike"}]
    request = transport.requests[-1]
    assert request["url"] == "https://api.vinted.fr/svc-filters/filters/search"
    assert request["params"] == {
        "filter_search_code": "brand",
        "filter_search_text": "nik",
        "attribute_ids[catalog]": "1242",
    }


def _queue_json(transport: ScriptedTransport, payload: object, status_code: int = 200) -> None:
    transport.queue(
        Response(status_code=status_code, text=json.dumps(payload), headers={}, cookies={})
    )


async def test_the_brand_typed_in_full_comes_first(
    taxonomy: Taxonomy, transport: ScriptedTransport
) -> None:
    names = {1: "Paco Rabanne", 2: "Rabe", 3: "Rab"}
    _queue_json(transport, {"brands": [{"id": n, "title": title} for n, title in names.items()]})

    brands = await taxonomy.brands("fr", "rab")

    assert [brand["title"] for brand in brands] == ["Rab", "Paco Rabanne", "Rabe"]


# As many as Vinted ever suggests.
_FULL_LIST = [{"id": n, "title": f"Rabbit {n}"} for n in range(1, 11)]


@pytest.mark.parametrize(("catalog_ids", "key"), [("", "brands"), ("5", "options")])
async def test_a_full_list_gets_the_brands_of_listings_with_that_word(
    taxonomy: Taxonomy, transport: ScriptedTransport, catalog_ids: str, key: str
) -> None:
    _queue_json(transport, {key: _FULL_LIST})
    found = {10: "Rabbit 10", 53: "Nike", 54: "Crabtree", 55: "Maison Rabih", 56: "Rab"}
    options = [{"id": str(n), "title": title, "items_count": 3} for n, title in found.items()]
    _queue_json(transport, {"options": options})

    brands = await taxonomy.brands("fr", "rab", catalog_ids)

    rab, rabih = {"id": 56, "title": "Rab"}, {"id": 55, "title": "Maison Rabih"}
    assert brands == [rab, *_FULL_LIST, rabih]
    request = transport.requests[-1]
    assert request["url"] == "https://api.vinted.fr/svc-filters/filters/facets"
    category = {"attribute_ids[catalog]": catalog_ids} if catalog_ids else {}
    assert request["params"] == {"filter_code": "brand", "search_text": "rab", **category}


async def test_the_suggestions_stay_when_the_longer_list_fails(
    taxonomy: Taxonomy, transport: ScriptedTransport
) -> None:
    _queue_json(transport, {"brands": _FULL_LIST})
    _queue_json(transport, {}, status_code=500)

    assert await taxonomy.brands("fr", "rab") == _FULL_LIST


async def test_the_longer_list_is_not_asked_for_while_vinted_wants_rest(
    db: Database, repo: Repo, transport: ScriptedTransport
) -> None:
    sessions = SessionManager(db, transport)
    sessions.traffic.refused(60)
    _queue_json(transport, {"brands": _FULL_LIST})

    assert await Taxonomy(sessions, repo).brands("fr", "rab") == _FULL_LIST
    assert "/api/v2/brands" in transport.requests[-1]["url"]


async def test_the_suggestions_do_not_wait_for_a_slow_longer_list(
    taxonomy: Taxonomy, transport: ScriptedTransport, monkeypatch: pytest.MonkeyPatch
) -> None:
    _queue_json(transport, {"brands": _FULL_LIST})
    _queue_json(transport, {"options": [{"id": 56, "title": "Rab"}]})
    answer = transport.get

    async def slowly(*args: Any, **kwargs: Any) -> Response:
        await asyncio.sleep(0.01)
        return await answer(*args, **kwargs)

    monkeypatch.setattr(transport, "get", slowly)
    monkeypatch.setattr("vinted_bot.vinted.taxonomy._MORE_BRANDS_TIMEOUT_S", 0)

    assert await taxonomy.brands("fr", "rab") == _FULL_LIST


async def test_a_blank_brand_query_asks_vinted_nothing(
    taxonomy: Taxonomy, transport: ScriptedTransport
) -> None:
    assert await taxonomy.brands("fr", "   ") == []
    assert transport.requests == []
