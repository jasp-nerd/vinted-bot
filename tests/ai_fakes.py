"""Shared fakes for the AI tests: a scripted chat endpoint, a listing and model replies."""

from __future__ import annotations

import json
from collections.abc import Callable
from decimal import Decimal
from typing import Any

import httpx

from vinted_bot.ai.config import AiConfig
from vinted_bot.vinted.models import Item

PHOTO = "https://images1.vinted.net/t/01_abc/f800/{n}.webp?s=sig"
WISH = "Nike Air Max 90 in size 42, white, under 60 euros, no fakes"


def sneaker(**overrides: Any) -> Item:
    fields: dict[str, Any] = {
        "item_id": 4242,
        "tld": "fr",
        "title": "Nike Air Max 90 blanches",
        "url": "https://www.vinted.fr/items/4242",
        "brand": "Nike",
        "size": "42",
        "condition": "Très bon état",
        "price": Decimal("45.00"),
        "total_price": Decimal("48.95"),
        "currency": "EUR",
        "photo_url": PHOTO.format(n=0),
        "seller_login": "camille",
    }
    return Item(**(fields | overrides))


def verdict_content(**overrides: Any) -> dict[str, Any]:
    """A reply in the judging schema: the wished-for sneakers at a fair price."""
    content: dict[str, Any] = {
        "checks": [
            {"requirement": "Air Max 90", "status": "met", "evidence": "title"},
            {"requirement": "Size 42", "status": "met", "evidence": "size 42"},
            {"requirement": "Under 60 euros", "status": "met", "evidence": "48.95 total"},
        ],
        "verdict": "alert",
        "summary": "White Air Max 90 in size 42, within budget.",
        "reasons": ["Size 42", "White", "Within budget"],
        "fair_price": {"low": 40, "high": 70},
        "price_verdict": "good",
        "red_flags": [],
        "scam_risk": "low",
        "ask_seller": "Are there any marks on the soles?",
    }
    return content | overrides


def chat_reply(
    content: dict[str, Any] | str,
    *,
    cost: float | None = 0.0005,
    model: str = "anthropic/claude-haiku-5.5",
) -> httpx.Response:
    text = content if isinstance(content, str) else json.dumps(content)
    usage: dict[str, Any] = {"prompt_tokens": 900, "completion_tokens": 300}
    if cost is not None:
        usage["cost"] = cost
    return httpx.Response(
        200,
        json={
            "model": model,
            "choices": [{"message": {"role": "assistant", "content": text}}],
            "usage": usage,
        },
    )


class Endpoint:
    """A chat endpoint that answers from a script and keeps every request it got."""

    def __init__(self, *responses: httpx.Response | Callable[[httpx.Request], httpx.Response]):
        self._responses = list(responses)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if not self._responses:
            raise AssertionError(f"unexpected request {request.method} {request.url}")
        response = self._responses.pop(0)
        return response(request) if callable(response) else response

    def bodies(self) -> list[dict[str, Any]]:
        """The JSON bodies of the POSTs, in order (photo downloads are GETs)."""
        return [json.loads(r.content) for r in self.requests if r.method == "POST"]

    def client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.MockTransport(self))


def openrouter(**overrides: Any) -> AiConfig:
    fields: dict[str, Any] = {"api_key": "sk-or-test", "timeout_s": 5.0}
    return AiConfig.model_validate(fields | overrides)
