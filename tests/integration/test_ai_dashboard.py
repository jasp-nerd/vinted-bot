"""The dashboard's AI parts: the Settings card, the search editor's wish, the finds chip.

The model is a scripted chat endpoint (tests/ai_fakes.py), so nothing reaches the network.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from fastapi.testclient import TestClient

from tests.ai_fakes import WISH, Endpoint, chat_reply, sneaker
from vinted_bot.ai.hub import AiHub
from vinted_bot.config import Settings
from vinted_bot.db.repo import CachedVerdict, Repo
from vinted_bot.web.server import create_app

BASE = "http://127.0.0.1"


@pytest.fixture
def make_client(tmp_path: Path, repo: Repo) -> Iterator[Callable[..., TestClient]]:
    """A dashboard whose outgoing requests go to the given scripted endpoint."""
    opened: list[TestClient] = []

    def build(endpoint: Endpoint | None = None) -> TestClient:
        settings = Settings(
            _env_file=None,  # type: ignore[call-arg]
            db_path=tmp_path / "app.db",
            web_enabled=True,
        )
        http = (endpoint or Endpoint()).client()
        client = TestClient(create_app(settings, repo, http=http), base_url=BASE)
        client.__enter__()
        opened.append(client)
        return client

    yield build
    for client in opened:
        client.__exit__(None, None, None)


@pytest.fixture
def client(make_client: Callable[..., TestClient]) -> TestClient:
    return make_client()


def _connect(client: TestClient, **overrides: str) -> Any:
    form = {"preset": "openrouter", "api_key": "sk-or-test-1234", "language": "en"}
    return client.post("/settings/ai", data=form | overrides)


# --- Settings ---------------------------------------------------------------------------


def test_settings_offers_to_connect_a_model(client: TestClient) -> None:
    page = client.get("/settings").text

    assert "Connect OpenRouter" in page


def test_a_pasted_key_connects_and_shows_only_its_last_characters(client: TestClient) -> None:
    _connect(client)

    page = client.get("/settings").text
    assert ("•••• 1234" in page, "sk-or-test-1234" in page) == (True, False)


def test_a_preset_that_needs_a_key_refuses_an_empty_one(client: TestClient) -> None:
    response = _connect(client, api_key="")

    assert (response.status_code, response.json()["field"]) == (400, "api_key")


async def test_changing_the_model_keeps_the_saved_key(client: TestClient, repo: Repo) -> None:
    _connect(client)

    _connect(client, api_key="", model="openai/gpt-5-mini")

    cfg = await AiHub(repo, httpx.AsyncClient()).config()
    assert cfg is not None
    assert (cfg.model, cfg.api_key and cfg.api_key.get_secret_value()) == (
        "openai/gpt-5-mini",
        "sk-or-test-1234",
    )


def test_the_test_button_says_the_model_answered(make_client: Callable[..., TestClient]) -> None:
    client = make_client(Endpoint(chat_reply({"ok": True})))
    _connect(client)

    answer = client.post("/settings/ai/test").json()

    assert answer["message"].startswith("It works: anthropic/claude-haiku-5.5 answered")


def test_the_test_button_explains_a_refused_key(make_client: Callable[..., TestClient]) -> None:
    client = make_client(Endpoint(httpx.Response(401, json={"error": {"message": "No auth"}})))
    _connect(client)

    answer = client.post("/settings/ai/test").json()

    assert answer["error"] == "The key was turned down. Check it, or make a new one."


async def test_disconnecting_forgets_the_key(client: TestClient, repo: Repo) -> None:
    _connect(client)

    client.post("/settings/ai/disconnect")

    assert await AiHub(repo, httpx.AsyncClient()).config() is None


def test_openrouter_sends_the_browser_back_to_its_own_sign_in(client: TestClient) -> None:
    response = client.post("/settings/ai/openrouter", follow_redirects=False)

    query = parse_qs(urlparse(response.headers["location"]).query)
    assert query["callback_url"][0].startswith(f"{BASE}/settings/ai/openrouter/")
    assert query["code_challenge_method"] == ["S256"]


async def test_openrouter_coming_back_saves_the_new_key(
    make_client: Callable[..., TestClient], repo: Repo
) -> None:
    client = make_client(Endpoint(httpx.Response(200, json={"key": "sk-or-v1-fromoauth"})))
    start = client.post("/settings/ai/openrouter", follow_redirects=False)
    callback = parse_qs(urlparse(start.headers["location"]).query)["callback_url"][0]

    client.get(f"{callback}?code=abc", follow_redirects=False)

    cfg = await AiHub(repo, httpx.AsyncClient()).config()
    assert cfg is not None and cfg.api_key is not None
    assert cfg.api_key.get_secret_value() == "sk-or-v1-fromoauth"


async def test_an_unknown_openrouter_return_changes_nothing(client: TestClient, repo: Repo) -> None:
    response = client.get("/settings/ai/openrouter/made-up?code=abc", follow_redirects=False)

    assert (response.status_code, response.headers["location"]) == (303, "/settings#ai")
    assert await AiHub(repo, httpx.AsyncClient()).config() is None


def test_one_click_openrouter_is_only_offered_where_it_can_come_back(
    client: TestClient,
) -> None:
    page = client.get("/settings", headers={"Host": "192.168.1.20:8000"}).text

    assert 'action="/settings/ai/openrouter"' not in page


# --- The search editor ------------------------------------------------------------------


def _search_form(**overrides: Any) -> dict[str, Any]:
    form: dict[str, Any] = {
        "tld": "fr",
        "search_text": "nike air",
        "interval": "60",
        "quiet_mode": "hold",
    }
    return form | overrides


async def test_a_search_keeps_its_wish_and_mode(client: TestClient, repo: Repo) -> None:
    client.post("/searches", data=_search_form(ai_wish=WISH, ai_mode="gate", ai_photos="1"))

    stored = (await repo.list_queries())[0]
    assert (stored.ai_wish, stored.ai_mode, stored.ai_photos) == (WISH, "gate", True)


async def test_a_mode_without_a_wish_is_shown_beside_the_wish(
    client: TestClient, repo: Repo
) -> None:
    response = client.post("/searches", data=_search_form(ai_mode="annotate"))

    assert (response.status_code, 'id="err-ai_wish"' in response.text) == (400, True)
    assert await repo.list_queries() == []


def test_the_editor_points_to_settings_while_no_model_is_connected(client: TestClient) -> None:
    page = client.get("/searches/new").text

    assert "Connect a model in Settings" in page


# --- Finds and the search page ----------------------------------------------------------


async def _judged(repo: Repo, decision: str, summary: str, *, gate: bool) -> int:
    """A search with a wish, one find, and the AI's verdict on it."""
    query_id = await repo.add_query(
        name="Air Max",
        url="https://www.vinted.fr/catalog?search_text=air+max",
        tld="fr",
        params={"search_text": "air max", "order": "newest_first"},
        poll_interval_s=60,
        ai_wish=WISH,
        ai_mode="gate" if gate else "annotate",
    )
    query = await repo.get_query(query_id)
    assert query is not None
    item = sneaker()
    await repo.record_new_items(query, [item], [], ai_pending=True)
    await repo.ai_record(
        query_id,
        item.item_id,
        wish_hash="h",
        verdict=CachedVerdict("m", decision, {"decision": decision, "summary": summary}),
        cost_usd=None,
        gate=gate,
    )
    return query_id


async def test_a_judged_find_shows_the_ai_chip(client: TestClient, repo: Repo) -> None:
    await _judged(repo, "maybe", "Right size, but the soles look worn.", gate=False)

    page = client.get("/").text

    assert 'title="Right size, but the soles look worn.">' in page
    assert "AI: maybe" in page


async def test_a_find_the_ai_skipped_says_why_on_its_search(client: TestClient, repo: Repo) -> None:
    query_id = await _judged(repo, "skip", "Size 44, not 42.", gate=True)

    page = client.get(f"/searches/{query_id}").text

    assert "The AI said it isn" in page


async def test_a_search_with_a_wish_says_what_the_ai_does_with_it(
    client: TestClient, repo: Repo
) -> None:
    query_id = await _judged(repo, "alert", "Fits the wish.", gate=True)

    page = client.get(f"/searches/{query_id}").text

    assert "AI only lets matches through" in page
