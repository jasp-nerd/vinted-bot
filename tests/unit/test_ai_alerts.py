"""The AI's verdict in alerts: on every channel, and as an edit of one already sent."""

from __future__ import annotations

import dataclasses
from typing import Any

import httpx

from tests.unit.sending import Recorder, fast_bucket, notification
from tests.unit.test_discord import all_text
from vinted_bot.db.repo import PendingNotification
from vinted_bot.deliver.discord import DiscordSender
from vinted_bot.deliver.ntfy import NtfySender
from vinted_bot.deliver.render import view
from vinted_bot.deliver.telegram import TelegramSender
from vinted_bot.deliver.webhook import WebhookSender

VERDICT: dict[str, Any] = {
    "decision": "alert",
    "summary": "Nike hoodie in M, as wished.",
    "reasons": ["Size M"],
    "requirements": [{"text": "Size M", "status": "met"}],
    "fair_price_low": 15,
    "fair_price_high": 25,
    "currency": "GBP",
    "price_label": "good",
    "red_flags": ["Stock photos"],
    "ask_seller": "Any stains?",
    "language": "en",
    "model": "anthropic/claude-haiku-5.5",
    "cost_usd": 0.0004,
    "ms": 3800,
}
HEADLINE = "AI: match. Nike hoodie in M, as wished. (fair price about 15-25 GBP)"


def judged(item_id: int = 1, **kwargs: Any) -> PendingNotification:
    return dataclasses.replace(notification(item_id), ai_verdict=VERDICT, **kwargs)


def telegram(recorder: Recorder, **config: Any) -> TelegramSender:
    return TelegramSender(
        {"chat_id": "123", **config}, bot_token="t", client=recorder.client(), bucket=fast_bucket()
    )


def discord(recorder: Recorder, **config: Any) -> DiscordSender:
    return DiscordSender(
        {"url": "https://discord.test/hook", **config},
        client=recorder.client(),
        bucket=fast_bucket(),
    )


def telegram_sent(message_id: int) -> httpx.Response:
    return httpx.Response(200, json={"ok": True, "result": {"message_id": message_id}})


def test_a_verdict_reads_as_one_line_and_a_warning() -> None:
    listing = view(judged(), dashboard_url=None)
    assert (listing.ai_line, listing.ai_warning) == (HEADLINE, "Check: Stock photos")


def test_a_verdict_that_no_longer_reads_is_left_out() -> None:
    listing = view(dataclasses.replace(notification(1), ai_verdict={"x": 1}), dashboard_url=None)
    assert listing.ai_line is None


async def test_a_telegram_caption_carries_the_verdict() -> None:
    recorder = Recorder()
    await telegram(recorder).send([judged()])
    assert HEADLINE in recorder.payload()["caption"]


async def test_a_telegram_alert_remembers_its_message() -> None:
    result = await telegram(Recorder(telegram_sent(77))).send([notification(1)])
    assert result.refs == {1: "sendPhoto:77"}


async def test_a_telegram_digest_is_not_remembered_for_edits() -> None:
    recorder = Recorder(*(telegram_sent(n) for n in range(10)))
    result = await telegram(recorder).send([notification(n) for n in range(1, 8)])
    assert sorted(result.refs) == [1, 2, 3, 4, 5]


async def test_a_telegram_photo_alert_is_redrawn_with_its_caption() -> None:
    recorder = Recorder(telegram_sent(77))
    await telegram(recorder).edit(judged(reply_ref="sendPhoto:77"))
    payload = recorder.payload()
    assert (recorder.method(), payload["message_id"], HEADLINE in payload["caption"]) == (
        "editMessageCaption",
        77,
        True,
    )


async def test_a_telegram_edit_keeps_the_buttons() -> None:
    recorder = Recorder(telegram_sent(77))
    await telegram(recorder).edit(judged(reply_ref="sendPhoto:77"))
    assert "inline_keyboard" in recorder.payload()["reply_markup"]


async def test_a_telegram_text_alert_is_redrawn_as_text() -> None:
    recorder = Recorder(telegram_sent(78))
    await telegram(recorder).edit(judged(reply_ref="sendMessage:78"))
    assert recorder.method() == "editMessageText"


async def test_an_edit_telegram_finds_unchanged_counts_as_done() -> None:
    unchanged = httpx.Response(
        400, json={"ok": False, "description": "Bad Request: message is not modified"}
    )
    result = await telegram(Recorder(unchanged)).edit(judged(reply_ref="sendPhoto:77"))
    assert result.delivered == [1]


async def test_a_discord_card_carries_the_verdict() -> None:
    recorder = Recorder()
    await discord(recorder).send([judged()])
    # Discord's markdown is escaped in the payload and shows as plain text.
    assert HEADLINE in all_text(recorder.payload()).replace("\\", "")


async def test_a_discord_alert_waits_for_its_message_id() -> None:
    recorder = Recorder(httpx.Response(200, json={"id": "9001"}))
    result = await discord(recorder).send([notification(1)])
    assert (recorder.requests[0].url.params["wait"], result.refs) == (
        "true",
        {1: "v2:9001:webhook:"},
    )


async def test_a_discord_alert_is_redrawn_in_place() -> None:
    recorder = Recorder(httpx.Response(200, json={"id": "9001"}))
    await discord(recorder).edit(judged(reply_ref="v2:9001"))
    request = recorder.requests[0]
    assert (request.method, request.url.path) == ("PATCH", "/hook/messages/9001")


async def test_a_discord_edit_does_not_change_the_sender() -> None:
    recorder = Recorder(httpx.Response(200, json={"id": "9001"}))
    await discord(recorder).edit(judged(reply_ref="v2:9001"))
    assert {"username", "avatar_url"}.isdisjoint(recorder.payload())


async def test_a_discord_embed_alert_is_redrawn_as_embeds() -> None:
    recorder = Recorder(httpx.Response(200, json={"id": "9002"}))
    await discord(recorder).edit(judged(reply_ref="classic:9002"))
    assert HEADLINE in recorder.payload()["embeds"][0]["description"].replace("\\", "")


async def test_an_ntfy_push_carries_the_verdict() -> None:
    recorder = Recorder()
    await NtfySender({"topic": "deals"}, client=recorder.client(), bucket=fast_bucket()).send(
        [judged()]
    )
    assert HEADLINE in recorder.payload()["message"]


async def test_the_webhook_payload_carries_the_verdict() -> None:
    recorder = Recorder()
    hook = WebhookSender(
        {"url": "https://example.test/hook"}, client=recorder.client(), bucket=fast_bucket()
    )
    await hook.send([judged()])
    ai = recorder.payload()["items"][0]["ai"]
    assert (ai["decision"], "cost_usd" in ai) == ("alert", False)
