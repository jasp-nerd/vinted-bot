"""Searches someone looks at in the dashboard: real ones, answered from a short cache.

The editor and the setup show what a search would match right now, and a saved search's
"Available now" page shows what already does. Those are real requests to Vinted, so they
are spent carefully: identical parameters within a minute are answered from memory, and
live requests are spaced out across the whole dashboard, so someone typing quickly cannot
turn the preview into a burst that gets the address slowed down.
"""

from __future__ import annotations

import asyncio
import time
from collections import Counter, OrderedDict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal

from vinted_bot.db.repo import Query
from vinted_bot.engine import filters
from vinted_bot.vinted.client import VintedClient
from vinted_bot.vinted.models import Item

CACHE_TTL_S = 60.0
CACHE_SIZE = 32
# Live preview requests are at least this far apart, dashboard-wide.
MIN_GAP_S = 4.0


_Key = tuple[str, tuple[tuple[str, str], ...]]


def _key(tld: str, params: dict[str, str]) -> _Key:
    return tld, tuple(sorted(params.items()))


class TooSoonError(Exception):
    """A live request was asked for before the gap since the last one had passed."""

    def __init__(self, wait_s: float) -> None:
        super().__init__(f"try again in {wait_s:.1f}s")
        self.wait_s = wait_s


class RestingError(Exception):
    """Vinted refused a request lately, so nothing is asked that can wait."""

    def __init__(self, rest_s: float) -> None:
        super().__init__(f"resting for another {rest_s:.0f}s")
        self.rest_s = rest_s


@dataclass(frozen=True, slots=True)
class Outcome:
    """What a search would do with the listings on Vinted right now."""

    seen: int
    matched: list[Item]
    removed: list[tuple[str, int]]


class PreviewService:
    def __init__(self, client: VintedClient) -> None:
        self._client = client
        self._cache: OrderedDict[_Key, tuple[float, list[Item]]] = OrderedDict()
        self._lock = asyncio.Lock()
        self._last_live = 0.0

    async def listings(self, tld: str, params: dict[str, str]) -> list[Item]:
        """The first page of a search, from the cache or one live request.

        Raises `TooSoonError` rather than queueing, so the page can say "one moment"
        and the person is never left looking at a spinner they did not ask for.
        """
        if (cached := self._cached(tld, params)) is not None:
            return cached
        async with self._lock:
            wait = self._last_live + MIN_GAP_S - time.monotonic()
            if wait > 0:
                raise TooSoonError(wait)
            return await self._ask(tld, params)

    async def pages(self, searches: Sequence[tuple[str, dict[str, str]]]) -> list[list[Item]]:
        """The first page of each (site, parameters), in order, for a page someone opened.

        It waits out the gap since the last live request, a few seconds at most, because a
        page cannot ask again by itself. Raises `RestingError` after a refusal, whoever met
        it, and otherwise the first site's error if one fails; what the others answered is
        kept, so trying again does not ask them twice.
        """
        async with self._lock:
            found = {
                search: page
                for search, (tld, params) in enumerate(searches)
                if (page := self._cached(tld, params)) is not None
            }
            missing = [search for search in range(len(searches)) if search not in found]
            if missing:
                if rest_s := self._client.rest_s:
                    raise RestingError(rest_s)
                await asyncio.sleep(self._last_live + MIN_GAP_S - time.monotonic())
            answers = await asyncio.gather(
                *(self._ask(*searches[search]) for search in missing), return_exceptions=True
            )
        for search, answer in zip(missing, answers, strict=True):
            if isinstance(answer, BaseException):
                if rest_s := self._client.rest_s:
                    raise RestingError(rest_s) from answer
                raise answer
            found[search] = answer
        return [found[search] for search in range(len(searches))]

    def _cached(self, tld: str, params: dict[str, str]) -> list[Item] | None:
        kept = self._cache.get(_key(tld, params))
        if kept is None or time.monotonic() - kept[0] >= CACHE_TTL_S:
            return None
        return kept[1]

    async def _ask(self, tld: str, params: dict[str, str]) -> list[Item]:
        self._last_live = time.monotonic()
        items = await self._client.search_now(tld, params)
        key = _key(tld, params)
        self._cache[key] = (time.monotonic(), items)
        self._cache.move_to_end(key)
        while len(self._cache) > CACHE_SIZE:
            self._cache.popitem(last=False)
        return items


def judge(
    items: list[Item],
    query: Query,
    typical: dict[str, Decimal],
    *,
    excluded_everywhere: list[str] | None = None,
    blocked_sellers: frozenset[int] = frozenset(),
    rates: Mapping[str, Decimal] | None = None,
) -> Outcome:
    """Run the search's cheap rules over a page of listings and count what each removed.

    Seller checks are left out: they cost a request per seller, which a preview should
    not spend. The page says so next to the receipt.
    """
    rules = filters.Rules(query)
    matched: list[Item] = []
    reasons: Counter[str] = Counter()
    for item in items:
        rejection = rules.check(
            item,
            excluded_everywhere=excluded_everywhere or [],
            blocked_sellers=blocked_sellers,
            rates=rates,
        ) or filters.check_deal(item, query, typical.get(item.currency or ""))
        if rejection is None:
            matched.append(item)
        else:
            reasons[rejection.reason] += 1
    return Outcome(seen=len(items), matched=matched, removed=reasons.most_common())
