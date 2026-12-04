"""Asking a model about one listing for one wish, and checking what comes back.

The model's answer is validated and then held to three rules in code, because they are too
important to leave to sampling (models break each of them now and then):

- any requirement the model itself marked unmet makes the verdict "skip";
- a likely scam is never an "alert";
- neither is a bait price, a total far below the model's own low estimate.

The fair price is the model's estimate, never a fact: alerts and the dashboard say so.
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from vinted_bot.ai import prompts
from vinted_bot.ai.config import Language
from vinted_bot.ai.providers import AiError, Answer, Prompt, Provider
from vinted_bot.log import get_logger
from vinted_bot.vinted.models import Item, ItemSnapshot

log = get_logger(__name__)

Decision = Literal["alert", "maybe", "skip"]
PriceLabel = Literal["bargain", "good", "fair", "high", "unknown"]
CheckStatus = Literal["met", "unmet", "unknown"]

# A total under this share of the model's low estimate is a bait price: the classic "a
# third of the normal price" listing for a brand people fake.
BAIT_SHARE = Decimal("0.4")
MAX_REASONS = 3
MAX_RED_FLAGS = 4
# A reply that does not fit the schema happens in the json_object and prompt modes and from
# the CLIs, where nothing enforces the shape; a second sample usually fits.
ATTEMPTS = 2

# What an alert says before the summary, in the verdict's language.
_DECISION_WORDS: dict[Language, dict[Decision, str]] = {
    "en": {"alert": "AI: match", "maybe": "AI: maybe", "skip": "AI: not it"},
    "fr": {"alert": "IA : ça colle", "maybe": "IA : peut-être", "skip": "IA : pas ça"},
    "nl": {"alert": "AI: match", "maybe": "AI: misschien", "skip": "AI: niet het"},
}
_CHECK_WORDS: dict[Language, str] = {"en": "Check", "fr": "À vérifier", "nl": "Let op"}
_FAIR_WORDS: dict[Language, str] = {
    "en": "fair price about",
    "fr": "prix juste environ",
    "nl": "redelijke prijs rond",
}


def wish_hash(wish: str) -> str:
    """A short fingerprint of a wish that ignores case and spacing edits.

    Verdicts are kept per listing, wish and model: two searches with the same wish ask the
    same question, and the second gets the answer for free.
    """
    normal = " ".join(wish.casefold().split())
    return hashlib.sha256(normal.encode()).hexdigest()[:16]


class Requirement(BaseModel):
    """One hard requirement from the wish, and whether the listing meets it."""

    model_config = ConfigDict(frozen=True)

    text: str
    status: CheckStatus


class Verdict(BaseModel):
    """What the AI thinks of one listing for one wish."""

    model_config = ConfigDict(frozen=True)

    decision: Decision
    summary: str
    reasons: tuple[str, ...]
    requirements: tuple[Requirement, ...]
    # Whole units of the listing's currency.
    fair_price_low: int | None
    fair_price_high: int | None
    currency: str | None
    price_label: PriceLabel
    red_flags: tuple[str, ...]
    ask_seller: str | None
    language: Language
    model: str
    cost_usd: float | None
    ms: int

    def headline(self) -> str:
        """The alert's AI line: the decision and the summary, in the verdict's language."""
        line = f"{_DECISION_WORDS[self.language][self.decision]}. {self.summary}".strip()
        if self.fair_price_low is not None and self.fair_price_high is not None:
            unit = f" {self.currency}" if self.currency else ""
            line += (
                f" ({_FAIR_WORDS[self.language]} {self.fair_price_low}-{self.fair_price_high}"
                f"{unit})"
            )
        return line

    def warning(self) -> str | None:
        """The first red flag, worded as something to check, or None."""
        if not self.red_flags:
            return None
        return f"{_CHECK_WORDS[self.language]}: {self.red_flags[0]}"


class _Check(BaseModel):
    # The schema's `evidence` is there to make the model look before it rules; we drop it.
    requirement: str
    status: CheckStatus


class _FairPrice(BaseModel):
    low: int
    high: int


class _RawVerdict(BaseModel):
    """The judging schema as the model fills it; lenient where a non-strict mode may skip."""

    checks: list[_Check] = []
    verdict: Decision
    summary: str
    reasons: list[str] = []
    fair_price: _FairPrice | None = None
    price_verdict: PriceLabel = "unknown"
    red_flags: list[str] = []
    scam_risk: Literal["low", "medium", "high"] = "low"
    ask_seller: str = ""


async def ask[Shape: BaseModel](
    provider: Provider, prompt: Prompt, shape: type[Shape]
) -> tuple[Shape, Answer, float | None]:
    """One answer in the given shape, and the cost of every attempt it took."""
    spent: float | None = None
    for attempt in range(ATTEMPTS):
        try:
            answer = await provider.complete(prompt)
        except AiError as exc:
            if exc.cost_usd is not None:
                spent = (spent or 0.0) + exc.cost_usd
            if exc.code != "bad_output" or attempt == ATTEMPTS - 1:
                exc.cost_usd = spent
                raise
            log.info("ai.reply_unreadable", attempt=attempt + 1)
            continue
        if answer.cost_usd is not None:
            spent = (spent or 0.0) + answer.cost_usd
        try:
            return shape.model_validate(answer.content), answer, spent
        except ValidationError as exc:
            if attempt == ATTEMPTS - 1:
                raise AiError("bad_output", str(exc)[:200], cost_usd=spent) from exc
            log.info("ai.reply_off_schema", attempt=attempt + 1)
    raise AssertionError("unreachable: the last attempt always returns or raises")


def _fair_range(raw: _RawVerdict) -> tuple[int | None, int | None]:
    if raw.fair_price is None:
        return None, None
    low, high = sorted((raw.fair_price.low, raw.fair_price.high))
    if low <= 0:
        return None, None
    return low, high


def _clean(texts: Sequence[str], limit: int) -> tuple[str, ...]:
    return tuple(text.strip() for text in texts if text.strip())[:limit]


def decide(raw: _RawVerdict, total: Decimal | None) -> Decision:
    """The model's verdict, held to the rules the module docstring lists."""
    if any(check.status == "unmet" for check in raw.checks):
        return "skip"
    low, _ = _fair_range(raw)
    bait = bool(total and low and total < BAIT_SHARE * low)
    if raw.verdict == "alert" and (raw.scam_risk == "high" or bait):
        return "maybe"
    return raw.verdict


async def judge_with(
    provider: Provider,
    item: Item,
    snapshot: ItemSnapshot | None,
    wish: str,
    *,
    language: Language,
    with_photos: bool,
    typical_price: Decimal | None = None,
) -> Verdict:
    """Judge one listing against a wish. Raises AiError when no answer could be had."""
    prompt = Prompt(
        system=prompts.judge_system(item.tld, language),
        user=prompts.judge_user(item, snapshot, wish, typical_price=typical_price),
        schema=prompts.JUDGE_SCHEMA,
        schema_name="listing_verdict",
        photo_urls=prompts.photos_of(item, snapshot) if with_photos else (),
    )
    raw, answer, cost = await ask(provider, prompt, _RawVerdict)
    total = item.total_price if item.total_price is not None else item.price
    low, high = _fair_range(raw)
    return Verdict(
        decision=decide(raw, total),
        summary=raw.summary.strip(),
        reasons=_clean(raw.reasons, MAX_REASONS),
        requirements=tuple(
            Requirement(text=check.requirement.strip(), status=check.status) for check in raw.checks
        ),
        fair_price_low=low,
        fair_price_high=high,
        currency=item.currency,
        price_label=raw.price_verdict,
        red_flags=_clean(raw.red_flags, MAX_RED_FLAGS),
        ask_seller=raw.ask_seller.strip() or None,
        language=language,
        model=answer.model,
        cost_usd=cost,
        ms=answer.ms,
    )
