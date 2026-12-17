"""When a request may go to Vinted: the speed limit, and the rest after a refusal.

Vinted counts requests by address, whatever they ask for, so one `Traffic` covers all of
them. `SessionManager` takes the turns, before a request is prepared, so none waits with a
session that is replaced meanwhile. The transport takes one for every redirect it follows
and reports every refusal it sees.
"""

from __future__ import annotations

import asyncio
import heapq
import itertools
import time

from vinted_bot.vinted.errors import RestingError

# What an alert or a whole site is waiting for goes before searches that asked up to this
# much earlier. In one plain line, a search needing ten seller lookups would queue behind
# every other search ten times before its alert could leave. A head start rather than a
# line of its own, so a search that has waited this long goes first again.
_HEAD_START_S = 5.0

# After a refusal, requests that can wait do so this long, or longer if Vinted says so.
_REST_S = 600.0


class Traffic:
    """Lets at most `per_s` requests a second go, or any number without a limit."""

    def __init__(self, per_s: float | None = None) -> None:
        self._gap_s = 1.0 / per_s if per_s else 0.0
        self._line: list[tuple[float, int, asyncio.Future[None]]] = []
        self._arrivals = itertools.count()
        self._free_at = 0.0
        self._timer: asyncio.TimerHandle | None = None
        self._rest_until = 0.0

    async def turn(self, *, ahead: bool = False, can_wait: bool = False) -> None:
        """Return when one request may be sent.

        One that `can_wait` raises `RestingError` instead if Vinted refused something
        lately, also when that happened while it stood in line.
        """
        if self._gap_s:
            await self._stand_in_line(ahead)
        if can_wait and (rest_s := self.rest_s):
            raise RestingError(rest_s)

    async def _stand_in_line(self, ahead: bool) -> None:
        loop = asyncio.get_running_loop()
        turn: asyncio.Future[None] = loop.create_future()
        asked = loop.time() - (_HEAD_START_S if ahead else 0.0)
        heapq.heappush(self._line, (asked, next(self._arrivals), turn))
        if self._timer is None:
            self._timer = loop.call_at(self._free_at, self._next_turn)
        await turn

    def _next_turn(self) -> None:
        self._timer = None
        loop = asyncio.get_running_loop()
        while self._line:
            _, _, turn = heapq.heappop(self._line)
            if turn.done():  # cancelled: whoever it was stopped waiting, so the next may go
                continue
            turn.set_result(None)
            self._free_at = loop.time() + self._gap_s
            if self._line:
                self._timer = loop.call_at(self._free_at, self._next_turn)
            return

    def refused(self, retry_after: float | None) -> None:
        """Vinted turned a request down (403 or 429)."""
        rest = max(_REST_S, retry_after or 0.0)
        self._rest_until = max(self._rest_until, time.monotonic() + rest)

    @property
    def rest_s(self) -> float:
        """How much longer requests that can wait should. Alerts have their own backoff."""
        return max(0.0, self._rest_until - time.monotonic())
