"""The AI service: a verdict or nothing, within the budget, a few at a time."""

from __future__ import annotations

import asyncio

import httpx

from tests.ai_fakes import WISH, Endpoint, chat_reply, openrouter, sneaker, verdict_content
from vinted_bot.ai.config import AiConfig
from vinted_bot.ai.service import CONCURRENCY, AiService


def service(http: httpx.AsyncClient, cfg: AiConfig | None = None, spent: float = 0.0) -> AiService:
    async def spent_today() -> float:
        return spent

    async def record_spend(cost_usd: float) -> None:
        return None

    return AiService(cfg or openrouter(), http, spent_today=spent_today, record_spend=record_spend)


async def test_a_verdict_comes_back() -> None:
    endpoint = Endpoint(chat_reply(verdict_content()))
    async with endpoint.client() as http:
        verdict = await service(http).judge(sneaker(), None, WISH, photos=False)
    assert verdict is not None and verdict.decision == "alert"


async def test_a_spent_budget_stops_asking() -> None:
    endpoint = Endpoint()
    async with endpoint.client() as http:
        verdict = await service(http, spent=0.50).judge(sneaker(), None, WISH, photos=False)
    assert (verdict, endpoint.requests) == (None, [])


async def test_no_daily_limit_never_stops_asking() -> None:
    endpoint = Endpoint(chat_reply(verdict_content()))
    async with endpoint.client() as http:
        ai = service(http, openrouter(daily_budget_usd=None), spent=100.0)
        verdict = await ai.judge(sneaker(), None, WISH, photos=False)
    assert verdict is not None


async def test_a_provider_failure_is_none() -> None:
    endpoint = Endpoint(httpx.Response(401, json={"error": {"message": "bad key"}}))
    async with endpoint.client() as http:
        assert await service(http).judge(sneaker(), None, WISH, photos=False) is None


async def test_a_slow_answer_times_out_to_none() -> None:
    async def slow(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(1)
        return chat_reply(verdict_content())

    async with httpx.AsyncClient(transport=httpx.MockTransport(slow)) as http:
        ai = service(http, openrouter(timeout_s=0.05))
        assert await ai.judge(sneaker(), None, WISH, photos=False) is None


async def test_at_most_four_judgements_run_at_once() -> None:
    running = 0
    most = 0

    async def answer(request: httpx.Request) -> httpx.Response:
        nonlocal running, most
        running += 1
        most = max(most, running)
        await asyncio.sleep(0.02)
        running -= 1
        return chat_reply(verdict_content())

    async with httpx.AsyncClient(transport=httpx.MockTransport(answer)) as http:
        ai = service(http)
        await asyncio.gather(
            *(ai.judge(sneaker(item_id=n), None, WISH, photos=False) for n in range(10))
        )
    assert most == CONCURRENCY


async def test_a_local_model_counts_as_slow() -> None:
    async with httpx.AsyncClient() as http:
        cfg = openrouter(provider="openai_compatible", base_url="http://localhost:11434/v1")
        assert service(http, cfg).slow is True


async def test_the_connection_test_reports_the_model() -> None:
    endpoint = Endpoint(chat_reply({"ok": True}))
    async with endpoint.client() as http:
        result = await service(http).test_connection()
    assert (result.ok, result.model) == (True, "anthropic/claude-haiku-5.5")


async def test_the_connection_test_names_a_wrong_key() -> None:
    endpoint = Endpoint(httpx.Response(401, json={"error": {"message": "No auth"}}))
    async with endpoint.client() as http:
        result = await service(http).test_connection()
    assert (result.ok, result.code) == (False, "auth")
