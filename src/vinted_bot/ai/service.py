"""The AI as the engine and the dashboard see it: ask, and get a verdict or nothing.

The engine sends an alert first and asks for the verdict after, so a verdict that never
comes must cost nothing but the AI line. `AiService.judge` therefore never raises: an
unreachable provider, a wrong key, a timeout, a spent budget or a reply we cannot read all
become None plus one log line saying which.

It also keeps the costs down: at most four judgements run at once (one for a local model
or a CLI, which cannot do more anyway), and today's spend is checked against the daily
budget before each call. Up to four calls can be in flight when the budget is reached, so
a day can end a few tenths of a cent over.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from datetime import date, datetime
from decimal import Decimal

import httpx
from pydantic import BaseModel, ConfigDict

from vinted_bot.ai import prompts
from vinted_bot.ai.config import AiConfig
from vinted_bot.ai.judge import Verdict, judge_with
from vinted_bot.ai.providers import AiError, ErrorCode, Prompt, make_provider
from vinted_bot.log import get_logger
from vinted_bot.vinted.models import Item, ItemSnapshot

log = get_logger(__name__)

# Four parallel calls keep a burst of new listings moving without tripping provider rate
# limits.
CONCURRENCY = 4

# Today's reported spend in dollars, counted from the verdicts kept in the database.
SpentToday = Callable[[], Awaitable[float]]
# Keeps what a call that ended without a verdict cost, so the daily budget counts it.
RecordSpend = Callable[[float], Awaitable[None]]


class ConnectionResult(BaseModel):
    """The dashboard's Test button result; the web layer turns `code` into words."""

    model_config = ConfigDict(frozen=True)

    ok: bool
    code: ErrorCode | None
    model: str
    ms: int | None = None
    cost_usd: float | None = None
    detail: str = ""


def _today() -> date:
    return datetime.now().astimezone().date()


class AiService:
    """One AI connection with its budget and concurrency limit."""

    def __init__(
        self,
        cfg: AiConfig,
        http: httpx.AsyncClient,
        *,
        spent_today: SpentToday,
        record_spend: RecordSpend,
    ) -> None:
        self.cfg = cfg
        self._provider = make_provider(cfg, http)
        self._spent_today = spent_today
        self._record_spend = record_spend
        self._slots = asyncio.Semaphore(1 if self._provider.slow else CONCURRENCY)
        self._budget_warned_on: date | None = None

    @property
    def slow(self) -> bool:
        """A local model or a CLI: the dashboard steers these away from gate mode."""
        return self._provider.slow

    async def judge(
        self,
        item: Item,
        snapshot: ItemSnapshot | None,
        wish: str,
        *,
        photos: bool,
        typical_price: Decimal | None = None,
    ) -> Verdict | None:
        """A verdict for this listing and wish, or None when there is none to be had."""
        try:
            async with self._slots:
                if await self._over_budget():
                    return None
                async with asyncio.timeout(self.cfg.timeout_s):
                    verdict = await judge_with(
                        self._provider,
                        item,
                        snapshot,
                        wish,
                        language=self.cfg.language,
                        with_photos=photos,
                        typical_price=typical_price,
                    )
        except AiError as exc:
            log.warning("ai.failed", item_id=item.item_id, code=exc.code, detail=exc.detail[:200])
            if exc.cost_usd:
                await self._record_spend(exc.cost_usd)
            return None
        except TimeoutError:
            log.warning("ai.failed", item_id=item.item_id, code="timeout")
            return None
        log.info(
            "ai.judged",
            item_id=item.item_id,
            decision=verdict.decision,
            model=verdict.model,
            ms=verdict.ms,
            cost_usd=verdict.cost_usd,
            photos=photos,
        )
        return verdict

    async def _over_budget(self) -> bool:
        limit = self.cfg.daily_budget_usd
        if limit is None:
            return False
        spent = await self._spent_today()
        if spent < limit:
            return False
        if self._budget_warned_on != _today():
            self._budget_warned_on = _today()
            log.warning("ai.budget_reached", spent_usd=round(spent, 4), limit_usd=limit)
        return True

    async def test_connection(self) -> ConnectionResult:
        """One tiny structured call, to show the connection works before relying on it."""
        prompt = Prompt(
            system=prompts.PING_SYSTEM,
            user="Is this connection working?",
            schema=prompts.PING_SCHEMA,
            schema_name="connection_check",
            max_tokens=200,
        )
        try:
            async with asyncio.timeout(self.cfg.timeout_s):
                answer = await self._provider.complete(prompt)
        except AiError as exc:
            return ConnectionResult(
                ok=False, code=exc.code, model=self.cfg.model, detail=exc.detail[:200]
            )
        except TimeoutError:
            return ConnectionResult(ok=False, code="timeout", model=self.cfg.model)
        log.info("ai.connection_tested", model=answer.model, ms=answer.ms)
        return ConnectionResult(
            ok=True, code=None, model=answer.model, ms=answer.ms, cost_usd=answer.cost_usd
        )
