"""Searches that post to their own channel: the webhook, the Discord bot and the main channel.

FakeDiscord answers the way the real one was seen to: a webhook refuses a `thread_id` that
is not a thread of its own channel with a 400 and code 10003, and posts nothing.
"""

from __future__ import annotations

import asyncio
import dataclasses
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi.testclient import TestClient

from tests.integration.test_delivery import a_named_search, listing
from vinted_bot import managed
from vinted_bot.config import Settings
from vinted_bot.db.repo import Query, Repo, RouteThread
from vinted_bot.deliver.discord import DiscordSender
from vinted_bot.deliver.discord_bot import Bot
from vinted_bot.deliver.dispatcher import Dispatcher
from vinted_bot.web.server import create_app

WEBHOOK = "https://discord.com/api/webhooks/1/x"
# Made up, and put together here so it doesn't read as a leaked one.
TOKEN = ".".join(["not-a-real-token-at-all", "for-a", "test-of-the-discord-bot-card"])
MAIN, THREAD, TRAINERS, FORUM, PRIVATE = "10", "11", "20", "30", "40"

UNKNOWN_CHANNEL = httpx.Response(400, json={"message": "Unknown Channel", "code": 10003})
NO_ACCESS = httpx.Response(403, json={"message": "Missing Access", "code": 50001})


class FakeDiscord:
    def __init__(self) -> None:
        self.channels = {TRAINERS: ("trainers", 0), FORUM: ("deals", 15)}
        self.token = TOKEN
        # Alerts posted: the channel, who posted it ("webhook" or "bot") and the payload.
        self.posted: list[tuple[str, str]] = []
        self.payloads: list[str] = []
        self.notices: list[tuple[str, str]] = []
        self.edited: list[tuple[str, str]] = []
        self.locked: set[str] = set()
        self.webhook_tries = 0
        self.refusals = 0
        # Whether the next question about its servers comes too soon after another.
        self.busy = False

    def handler(self, request: httpx.Request) -> httpx.Response:
        if request.url.path.startswith("/api/webhooks/"):
            return self._webhook(request)
        if request.headers["authorization"] != f"Bot {self.token}":
            self.refusals += 1
            return httpx.Response(401, json={"message": "401: Unauthorized", "code": 0})
        path = request.url.path.removeprefix("/api/v10/")
        if path == "applications/@me":
            answer: Any = {"id": "77", "name": "Alerts app", "bot": {"username": "Mags"}}
        elif path == "users/@me/guilds":
            if self.busy:
                self.busy = False
                return httpx.Response(429, json={"retry_after": 0.5})
            answer = [{"id": "1", "name": "Flip Club"}]
        else:
            return self._channel(request, *path.split("/")[1:])
        return httpx.Response(200, json=answer)

    def _channel(self, request: httpx.Request, channel: str, *rest: str) -> httpx.Response:
        if channel in self.channels:
            name, kind = self.channels[channel]
            if rest:
                return self._message(request, channel, "bot")
            return httpx.Response(200, json={"id": channel, "name": name, "type": kind})
        if channel == PRIVATE:
            return NO_ACCESS
        return httpx.Response(404, json={"message": "Unknown Channel", "code": 10003})

    def _webhook(self, request: httpx.Request) -> httpx.Response:
        self.webhook_tries += request.method == "POST"
        channel = request.url.params.get("thread_id")
        if channel in self.locked:
            return httpx.Response(403, json={"message": "Thread is locked", "code": 160005})
        if channel not in {None, THREAD}:
            return UNKNOWN_CHANNEL
        return self._message(request, channel or MAIN, "webhook")

    def _message(self, request: httpx.Request, channel: str, sender: str) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(404, json={"message": "Unknown Message", "code": 10008})
        body = request.content.decode()
        if "for now" in body:
            self.notices.append((channel, body))
            return httpx.Response(200, json={"id": "1"})
        (self.posted if request.method == "POST" else self.edited).append((channel, sender))
        self.payloads.append(body)
        return httpx.Response(200, json={"id": str(len(self.posted)), "channel_id": channel})

    def client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.MockTransport(self.handler))


@pytest.fixture
def discord() -> FakeDiscord:
    return FakeDiscord()


@pytest.fixture
def dispatcher(repo: Repo, settings: Settings, discord: FakeDiscord) -> Dispatcher:
    return Dispatcher(
        repo=repo,
        settings=settings,
        stop=asyncio.Event(),
        work_available=asyncio.Event(),
        client=discord.client(),
    )


@pytest.fixture
def client(tmp_path: Path, repo: Repo, discord: FakeDiscord) -> Iterator[TestClient]:
    settings = Settings(_env_file=None, db_path=tmp_path / "app.db")  # type: ignore[call-arg]
    app = create_app(settings, repo, http=discord.client())
    with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as opened:
        yield opened


async def a_place(repo: Repo, **config: Any) -> int:
    return await repo.add_destination(
        kind="discord", name="Phones", config={"url": WEBHOOK, "username": "Mags", **config}
    )


async def a_search_in(repo: Repo, place: int, channel: str, name: str = "apple") -> Query:
    query = await a_named_search(repo, name)
    await repo.set_routes(query.id, [place], {place: channel})
    return query


async def set_up_bot(repo: Repo) -> None:
    await managed.set_discord_bot(repo, Bot(id="77", name="Mags", token=TOKEN))


async def deliver(dispatcher: Dispatcher) -> None:
    while await dispatcher.drain():
        pass


# --- Sending --------------------------------------------------------------------------


async def test_searches_post_to_channels_and_threads_side_by_side(
    repo: Repo, dispatcher: Dispatcher, discord: FakeDiscord
) -> None:
    place = await a_place(repo)
    await set_up_bot(repo)
    trainers = await a_search_in(repo, place, TRAINERS, "trainers")
    phones = await a_search_in(repo, place, THREAD, "phones")
    rest = await a_named_search(repo, "rest")
    for number, query in enumerate((trainers, phones, rest), 1):
        await repo.record_new_items(query, [listing(number)], [place])

    await deliver(dispatcher)

    # The webhook keeps its own threads, and the name and picture set for the place.
    assert discord.posted == [(TRAINERS, "bot"), (THREAD, "webhook"), (MAIN, "webhook")]
    assert ["username" in payload for payload in discord.payloads] == [False, True, True]


async def test_the_webhook_is_not_asked_again_for_a_channel_it_cannot_reach(
    repo: Repo, dispatcher: Dispatcher, discord: FakeDiscord
) -> None:
    place = await a_place(repo)
    await set_up_bot(repo)
    query = await a_search_in(repo, place, TRAINERS)

    for number in (1, 2, 3):
        await repo.record_new_items(query, [listing(number)], [place])
        await deliver(dispatcher)

    assert (len(discord.posted), discord.webhook_tries) == (3, 1)


async def test_an_alert_for_another_channel_is_not_lost_without_a_bot(
    repo: Repo, dispatcher: Dispatcher, discord: FakeDiscord
) -> None:
    """Discord's 400 counted as a bad message, so the alert was given up on at once while
    the place kept looking healthy."""
    place = await a_place(repo)
    query = await a_search_in(repo, place, TRAINERS)
    await repo.record_new_items(query, [listing(1)], [place])

    await deliver(dispatcher)

    assert discord.posted == [(MAIN, "webhook")]
    assert (await repo.delivery_for_query(query.id)).failed == 0


async def test_a_closed_channel_is_explained_once_in_the_main_channel(
    repo: Repo, dispatcher: Dispatcher, discord: FakeDiscord
) -> None:
    place = await a_place(repo)
    await set_up_bot(repo)
    query = await a_search_in(repo, place, PRIVATE)

    for number in (1, 2):
        await repo.record_new_items(query, [listing(number)], [place])
        await deliver(dispatcher)

    [(channel, notice)] = discord.notices
    assert channel == MAIN
    assert "apple" in notice and "private channel" in notice
    assert (await repo.route_threads(query.id))[place].problem is not None


async def test_a_channel_that_works_again_is_used_again(
    repo: Repo, dispatcher: Dispatcher, discord: FakeDiscord
) -> None:
    place = await a_place(repo)
    await set_up_bot(repo)
    query = await a_search_in(repo, place, PRIVATE)
    await repo.record_new_items(query, [listing(1)], [place])
    await deliver(dispatcher)

    discord.channels[PRIVATE] = ("private", 0)
    await repo.record_new_items(query, [listing(2)], [place])
    await deliver(dispatcher)

    assert discord.posted == [(MAIN, "webhook"), (PRIVATE, "bot")]
    assert (await repo.route_threads(query.id))[place].problem is None


async def test_a_revoked_token_leaves_the_webhook_working(
    repo: Repo, dispatcher: Dispatcher, discord: FakeDiscord
) -> None:
    place = await a_place(repo)
    await set_up_bot(repo)
    discord.token = "another"
    away = await a_search_in(repo, place, TRAINERS, "away")
    home = await a_search_in(repo, place, THREAD, "home")
    await repo.record_new_items(away, [listing(1)], [place])
    await repo.record_new_items(home, [listing(2)], [place])

    await deliver(dispatcher)

    assert discord.posted == [(MAIN, "webhook"), (THREAD, "webhook")]
    destination = await repo.get_destination(place)
    assert destination is not None and destination.active


async def test_a_place_whose_own_thread_is_gone_says_so_once(
    repo: Repo, dispatcher: Dispatcher, discord: FakeDiscord
) -> None:
    place = await a_place(repo, thread_id="999")
    query = await a_named_search(repo, "apple")

    for number in (1, 2):
        await repo.record_new_items(query, [listing(number)], [place])
        await deliver(dispatcher)

    assert discord.posted == [(MAIN, "webhook")] * 2
    assert len(discord.notices) == 1


async def test_a_locked_thread_leaves_the_rest_of_the_place_working(
    repo: Repo, dispatcher: Dispatcher, discord: FakeDiscord
) -> None:
    """Discord's 403 for the thread counted as a deleted webhook, which switched the whole
    place off and dropped everything waiting for it."""
    place = await a_place(repo)
    locked = await a_search_in(repo, place, THREAD, "locked")
    healthy = await a_named_search(repo, "healthy")
    discord.locked.add(THREAD)
    await repo.record_new_items(locked, [listing(1)], [place])
    await repo.record_new_items(healthy, [listing(2)], [place])

    await deliver(dispatcher)

    assert discord.posted == [(MAIN, "webhook")] * 2


async def test_the_explanation_comes_where_the_alerts_come(
    repo: Repo, dispatcher: Dispatcher, discord: FakeDiscord
) -> None:
    place = await a_place(repo, thread_id=THREAD)
    query = await a_search_in(repo, place, TRAINERS)
    await repo.record_new_items(query, [listing(1)], [place])

    await deliver(dispatcher)
    await deliver(dispatcher)

    assert discord.posted == [(THREAD, "webhook")]
    assert [channel for channel, _ in discord.notices] == [THREAD]


async def test_a_refused_token_is_not_tried_for_every_alert(
    repo: Repo, dispatcher: Dispatcher, discord: FakeDiscord
) -> None:
    place = await a_place(repo)
    await set_up_bot(repo)
    discord.token = "another"
    query = await a_search_in(repo, place, TRAINERS)

    for number in (1, 2, 3):
        await repo.record_new_items(query, [listing(number)], [place])
        await deliver(dispatcher)

    assert (len(discord.posted), discord.refusals, len(discord.notices)) == (3, 1, 1)


async def test_a_verdict_is_added_where_the_alert_was_posted(
    repo: Repo, settings: Settings, discord: FakeDiscord
) -> None:
    place = await a_place(repo)
    query = await a_search_in(repo, place, TRAINERS)
    await repo.record_new_items(query, [listing(1)], [place])
    [alert] = await repo.claim_batch(place, 10)
    sender = DiscordSender({"url": WEBHOOK}, client=discord.client(), bot_token=TOKEN)

    sent = await sender.send([alert])

    # The search has moved on since; its old alert has not.
    moved = dataclasses.replace(alert, reply_ref=sent.refs[alert.outbox_id], thread_id=THREAD)
    result = await sender.edit(moved)

    assert (discord.edited, result.delivered) == ([(TRAINERS, "bot")], [alert.outbox_id])


# --- The dashboard --------------------------------------------------------------------


def _edit(query: Query, place: int, channel: str) -> dict[str, Any]:
    return {
        "name": query.name,
        "tld": query.tld,
        "search_text": query.name,
        "interval": "60",
        "quiet_mode": "hold",
        "dest": [str(place)],
        f"thread_{place}": channel,
    }


async def test_a_bot_is_checked_before_it_is_kept(client: TestClient, repo: Repo) -> None:
    await a_place(repo)

    wrong = client.post("/destinations/discord/token", data={"discord_token": TOKEN[:-4] + "zzzz"})
    assert (wrong.status_code, await managed.discord_bot(repo)) == (400, None)
    assert client.post("/destinations/discord/token", data={"discord_token": "77"}).is_error

    client.post("/destinations/discord/token", data={"discord_token": f" {TOKEN}\n"})
    page = client.get("/alerts").text

    assert "client_id=77&amp;scope=bot" in page
    assert "In Flip Club." in page
    assert TOKEN not in page


async def test_opening_the_page_twice_still_shows_the_bot_as_ready(
    client: TestClient, repo: Repo, discord: FakeDiscord, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("vinted_bot.deliver.discord_bot.asyncio.sleep", AsyncMock())
    await set_up_bot(repo)
    discord.busy = True

    assert "In Flip Club." in client.get("/alerts").text


async def test_a_picked_channel_is_shown_by_name(client: TestClient, repo: Repo) -> None:
    place = await a_place(repo)
    await set_up_bot(repo)
    query = await a_named_search(repo, "apple")

    link = f"https://discord.com/channels/1/{TRAINERS}"
    client.post(f"/searches/{query.id}", data=_edit(query, place, link))

    assert await repo.route_threads(query.id) == {place: RouteThread(TRAINERS, "#trainers")}
    assert "Phones, #trainers" in client.get(f"/searches/{query.id}").text


@pytest.mark.parametrize(
    ("channel", "bot", "says"),
    [
        (TRAINERS, False, "set up the Discord bot"),
        (FORUM, True, "forum"),
        (PRIVATE, True, "private channel"),
        ("999", True, "may have been deleted"),
    ],
)
async def test_a_channel_alerts_cannot_go_to_is_refused_when_saving(
    client: TestClient, repo: Repo, channel: str, bot: bool, says: str
) -> None:
    place = await a_place(repo)
    if bot:
        await set_up_bot(repo)
    query = await a_named_search(repo, "apple")

    response = client.post(f"/searches/{query.id}", data=_edit(query, place, channel))

    assert response.status_code == 400
    assert says in response.text
    assert await repo.route_threads(query.id) == {}


async def test_a_channel_that_broke_later_does_not_block_other_changes(
    client: TestClient, repo: Repo
) -> None:
    place = await a_place(repo)
    query = await a_search_in(repo, place, TRAINERS)

    client.post(f"/searches/{query.id}", data=_edit(query, place, TRAINERS) | {"name": "pears"})

    saved = await repo.get_query(query.id)
    assert saved is not None and saved.name == "pears"


async def test_a_test_from_the_search_editor_goes_to_the_typed_channel(
    client: TestClient, repo: Repo, discord: FakeDiscord
) -> None:
    place = await a_place(repo, mention="@everyone")
    await set_up_bot(repo)

    good = client.post(f"/destinations/{place}/test", data={"thread": TRAINERS}).json()
    bad = client.post(f"/destinations/{place}/test", data={"thread": PRIVATE}).json()

    client.post(f"/destinations/{place}/test", data={"thread": ""})

    assert discord.posted == [(TRAINERS, "bot"), (MAIN, "webhook"), (MAIN, "webhook")]
    assert (good["ok"], bad["ok"]) == (True, False)
    assert not any("@everyone" in payload for payload in discord.payloads)


async def test_a_closed_channel_shows_on_the_alerts_page(client: TestClient, repo: Repo) -> None:
    place = await a_place(repo)
    await a_search_in(repo, place, TRAINERS)
    await repo.note_thread_problem(place, TRAINERS, "It is closed.")

    assert "Alerts for apple come to the main channel for now." in client.get("/alerts").text

    client.post("/destinations/discord/token", data={"discord_token": TOKEN})
    assert "It is closed." not in client.get("/alerts").text
