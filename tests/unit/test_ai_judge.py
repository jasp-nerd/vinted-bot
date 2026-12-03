"""Judging a Vinted listing: the prompt in, a checked verdict out."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import httpx
import pytest

from tests.ai_fakes import PHOTO, WISH, Endpoint, chat_reply, openrouter, sneaker, verdict_content
from vinted_bot.ai import prompts
from vinted_bot.ai.config import Language
from vinted_bot.ai.judge import Verdict, judge_with, wish_hash
from vinted_bot.ai.providers import AiError, ChatProvider
from vinted_bot.vinted.models import Item, ItemSnapshot


async def judged(
    *replies: httpx.Response,
    item: Item | None = None,
    snapshot: ItemSnapshot | None = None,
    photos: bool = False,
    language: Language = "en",
) -> tuple[Verdict, Endpoint]:
    endpoint = Endpoint(*replies)
    async with endpoint.client() as http:
        verdict = await judge_with(
            ChatProvider(openrouter(), http),
            item or sneaker(),
            snapshot,
            WISH,
            language=language,
            with_photos=photos,
        )
    return verdict, endpoint


def user_text(endpoint: Endpoint) -> str:
    text: str = endpoint.bodies()[0]["messages"][1]["content"][0]["text"]
    return text


async def test_a_fitting_listing_becomes_an_alert_with_its_estimate() -> None:
    verdict, _ = await judged(chat_reply(verdict_content(), cost=0.0006))
    assert (
        verdict.decision,
        verdict.fair_price_low,
        verdict.fair_price_high,
        verdict.currency,
        verdict.cost_usd,
    ) == ("alert", 40, 70, "EUR", 0.0006)


async def test_an_unmet_requirement_overrules_an_alert() -> None:
    checks = [{"requirement": "Size 42", "status": "unmet", "evidence": "size 44"}]
    verdict, _ = await judged(chat_reply(verdict_content(checks=checks)))
    assert verdict.decision == "skip"


async def test_a_likely_scam_is_never_an_alert() -> None:
    verdict, _ = await judged(chat_reply(verdict_content(scam_risk="high")))
    assert verdict.decision == "maybe"


async def test_a_bait_price_is_never_an_alert() -> None:
    reply = chat_reply(verdict_content(fair_price={"low": 300, "high": 500}))
    verdict, _ = await judged(reply, item=sneaker(price=Decimal(80), total_price=Decimal(84)))
    assert verdict.decision == "maybe"


async def test_a_low_but_plausible_total_stays_an_alert() -> None:
    reply = chat_reply(verdict_content(fair_price={"low": 60, "high": 90}))
    verdict, _ = await judged(reply)
    assert verdict.decision == "alert"


async def test_a_reply_off_schema_is_asked_again_once() -> None:
    verdict, endpoint = await judged(chat_reply({"nope": 1}), chat_reply(verdict_content()))
    assert (verdict.decision, len(endpoint.requests)) == ("alert", 2)


async def test_a_reply_off_schema_twice_is_bad_output() -> None:
    with pytest.raises(AiError) as caught:
        await judged(chat_reply({"nope": 1}), chat_reply({"nope": 2}))
    assert caught.value.code == "bad_output"


async def test_the_prompt_judges_the_total_with_buyer_protection() -> None:
    _, endpoint = await judged(chat_reply(verdict_content()))
    assert "total with buyer protection 48.95 EUR" in user_text(endpoint)


async def test_the_prompt_carries_brand_size_and_condition() -> None:
    _, endpoint = await judged(chat_reply(verdict_content()))
    text = user_text(endpoint)
    assert tuple(
        line for line in text.splitlines() if line.startswith(("Brand", "Size", "Condition"))
    ) == ("Brand: Nike", "Size: 42", "Condition: Très bon état")


async def test_the_listing_page_adds_description_and_seller_reviews() -> None:
    snapshot = ItemSnapshot(
        item_id=4242,
        tld="fr",
        description="Portées deux fois, comme neuves.",
        seller_login="camille",
        seller_rating=0.96,
        seller_feedback_count=31,
    )
    _, endpoint = await judged(chat_reply(verdict_content()), snapshot=snapshot)
    text = user_text(endpoint)
    assert ("Portées deux fois" in text, "4.8 of 5 stars from 31 reviews" in text) == (True, True)


async def test_a_seller_without_reviews_says_so() -> None:
    _, endpoint = await judged(chat_reply(verdict_content()))
    assert "Seller: camille (no reviews yet)" in user_text(endpoint)


async def test_photos_are_sent_only_when_asked_and_at_most_three() -> None:
    snapshot = ItemSnapshot(
        item_id=4242, tld="fr", photo_urls=tuple(PHOTO.format(n=n) for n in range(5))
    )
    _, endpoint = await judged(chat_reply(verdict_content()), snapshot=snapshot, photos=True)
    parts = endpoint.bodies()[0]["messages"][1]["content"]
    assert [part["image_url"]["url"] for part in parts[1:]] == [PHOTO.format(n=n) for n in range(3)]


async def test_text_only_judging_sends_no_photos() -> None:
    _, endpoint = await judged(chat_reply(verdict_content()))
    assert len(endpoint.bodies()[0]["messages"][1]["content"]) == 1


@pytest.mark.parametrize(
    ("language", "name"), [("en", "English"), ("fr", "French"), ("nl", "Dutch")]
)
def test_answers_are_asked_in_the_chosen_language(language: Language, name: str) -> None:
    assert f"in {name}. summary" in prompts.judge_system("fr", language)


def test_the_schema_puts_the_checklist_before_the_verdict() -> None:
    assert list(prompts.JUDGE_SCHEMA["properties"])[:2] == ["checks", "verdict"]


def verdict(**overrides: Any) -> Verdict:
    fields: dict[str, Any] = {
        "decision": "alert",
        "summary": "White Air Max 90 in size 42.",
        "reasons": (),
        "requirements": (),
        "fair_price_low": None,
        "fair_price_high": None,
        "currency": "EUR",
        "price_label": "fair",
        "red_flags": (),
        "ask_seller": None,
        "language": "en",
        "model": "m",
        "cost_usd": None,
        "ms": 1,
    }
    return Verdict(**(fields | overrides))


def test_the_headline_names_the_decision_in_the_verdicts_language() -> None:
    assert verdict(decision="maybe", language="fr", summary="Taille à vérifier.").headline() == (
        "IA : peut-être. Taille à vérifier."
    )


def test_the_headline_gives_the_estimate_as_an_estimate() -> None:
    line = verdict(fair_price_low=40, fair_price_high=70).headline()
    assert line.endswith("(fair price about 40-70 EUR)")


def test_the_warning_is_the_first_red_flag() -> None:
    assert verdict(red_flags=("Stock photos", "No size")).warning() == "Check: Stock photos"


def test_the_wish_hash_ignores_case_and_spacing() -> None:
    assert wish_hash("Air Max  90, size 42") == wish_hash(" air max 90, SIZE 42 ")
