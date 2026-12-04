"""Asking the AI about a find a search accepted, without ever holding up the alert.

The alert is queued first, in the same transaction that records the find; the AI is asked
afterwards, here, and its verdict either rides along with the alert (if it is still waiting
in the outbox) or becomes an 'ai_update' that edits the alert already sent. In gate mode the
alert waits a few seconds for the verdict and is dropped on "skip"; a model that is slow or
broken never costs an alert, because the hold simply runs out (see Repo.ai_record).

Search results carry no description and one small photo, so each find's page is read first
(the same read an "All photos" place makes), briefly: without it the search's row will do.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from decimal import Decimal

from vinted_bot import telemetry
from vinted_bot.ai.hub import AiHub
from vinted_bot.ai.judge import wish_hash
from vinted_bot.db.repo import CachedVerdict, Query, Repo
from vinted_bot.log import get_logger
from vinted_bot.vinted.errors import VintedError
from vinted_bot.vinted.models import Item, ItemSnapshot

log = get_logger(__name__)

ItemSnapshotReader = Callable[[str, int], Awaitable[ItemSnapshot]]

# How long a gated alert waits for the verdict before it goes out anyway.
GATE_WAIT_S = 8
# How long the find's page may take. In gate mode it comes out of the same eight seconds.
PAGE_WAIT_S = 3.0
# How long a find may wait for its turn with the model, on top of the call's own timeout
# (the provider's, up to two minutes for the Codex CLI). A verdict later than that is not
# worth having: the alert has long gone out.
JUDGE_WAIT_S = 90.0
# Jobs waiting at most; past this a burst of finds goes out without verdicts rather than
# piling up behind a slow model.
QUEUE_LIMIT = 100
WORKERS = 2


@dataclass(frozen=True, slots=True)
class _Job:
    query: Query
    item: Item
    typical_price: Decimal | None


class AiRunner:
    """A small pool asking for verdicts, fed by the pollers through a bounded queue."""

    def __init__(
        self,
        *,
        repo: Repo,
        hub: AiHub,
        item_snapshot: ItemSnapshotReader | None = None,
        work_available: asyncio.Event | None = None,
    ) -> None:
        self._repo = repo
        self._hub = hub
        self._item_snapshot = item_snapshot
        self._work_available = work_available
        self._queue: asyncio.Queue[_Job] = asyncio.Queue(maxsize=QUEUE_LIMIT)

    def wanted(self, query: Query) -> bool:
        """Whether this search's finds should be judged: it has a wish and a model is on."""
        return query.wants_ai and self._hub.service is not None

    async def submit(self, query: Query, item: Item, typical_price: Decimal | None) -> None:
        """Queue a verdict for an accepted find; a full queue means none (and no wait)."""
        try:
            self._queue.put_nowait(_Job(query, item, typical_price))
        except asyncio.QueueFull:
            log.warning("ai.queue_full", query_id=query.id, item_id=item.item_id)
            await self._repo.ai_failed(query.id, item.item_id, gate=query.ai_mode == "gate")
            self._wake()

    async def submit_all(
        self, query: Query, items: list[Item], typical_prices: Mapping[str, Decimal]
    ) -> None:
        """Queue a verdict for each of a check's announced finds."""
        for item in items:
            await self.submit(query, item, typical_prices.get(item.currency or ""))

    async def run(self, stop: asyncio.Event) -> None:
        async with asyncio.TaskGroup() as tg:
            workers = [tg.create_task(self._work()) for _ in range(WORKERS)]
            await stop.wait()
            for worker in workers:
                worker.cancel()

    async def _work(self) -> None:
        while True:
            job = await self._queue.get()
            try:
                await self.handle(job.query, job.item, job.typical_price)
            except Exception:
                # Storing a verdict can fail too (a locked database). That costs this one
                # verdict, never the worker: its crash would stop the whole app. A held
                # alert still goes when its hold runs out.
                log.exception("ai.crashed", query_id=job.query.id, item_id=job.item.item_id)
            finally:
                self._queue.task_done()

    async def handle(self, query: Query, item: Item, typical_price: Decimal | None) -> None:
        """One verdict: from the cache if this question was asked before, else the model."""
        if query.ai_wish is None:
            return
        gate = query.ai_mode == "gate"
        key = wish_hash(query.ai_wish)
        cached = await self._repo.ai_cached(item.item_id, key)
        if cached is not None:
            await self._repo.ai_record(
                query.id, item.item_id, wish_hash=key, verdict=cached, cost_usd=None, gate=gate
            )
            self._wake()
            return
        service = self._hub.service
        call_s = service.cfg.timeout_s if service is not None else 0.0
        try:
            verdict = await asyncio.wait_for(
                self._hub.judge(
                    item,
                    await self._page(item),
                    query.ai_wish,
                    photos=query.ai_photos,
                    typical_price=typical_price,
                ),
                timeout=JUDGE_WAIT_S + call_s,
            )
        except TimeoutError:
            log.warning("ai.failed", query_id=query.id, item_id=item.item_id, code="timeout")
            verdict = None
        except Exception:
            # A bug in the AI code must cost the verdict, never the alert or this worker.
            log.exception("ai.crashed", query_id=query.id, item_id=item.item_id)
            verdict = None
        if verdict is None:
            # The service already said why in its own log line.
            telemetry.count("ai_failed")
            await self._repo.ai_failed(query.id, item.item_id, gate=gate)
            self._wake()
            return
        telemetry.count(f"ai_{verdict.decision}")
        stored = CachedVerdict(verdict.model, verdict.decision, verdict.model_dump(mode="json"))
        await self._repo.ai_record(
            query.id,
            item.item_id,
            wish_hash=key,
            verdict=stored,
            cost_usd=verdict.cost_usd,
            gate=gate,
        )
        self._wake()

    async def _page(self, item: Item) -> ItemSnapshot | None:
        """The find's own page, for its description and photos; None if slow or refused."""
        if self._item_snapshot is None:
            return None
        try:
            async with asyncio.timeout(PAGE_WAIT_S):
                snapshot = await self._item_snapshot(item.tld, item.item_id)
        except (VintedError, TimeoutError) as exc:
            log.info("ai.page_unavailable", item_id=item.item_id, error=str(exc))
            return None
        return None if snapshot.status == "gone" else snapshot

    def _wake(self) -> None:
        if self._work_available is not None:
            self._work_available.set()

    async def drain(self) -> None:
        """Wait until every queued job is handled (tests and an orderly shutdown)."""
        await self._queue.join()
