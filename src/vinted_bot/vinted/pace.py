"""The speed limit on everything sent to Vinted.

Vinted counts requests by address, whatever they ask for, so one limit covers all of them:
searches, homepages, seller profiles, listing pages and the editor's lookups, each
redirect included. It sits in the transport, where nothing can be sent around it.
"""

from __future__ import annotations

import asyncio
from collections import deque


class Pace:
    """Lets at most `per_s` requests a second through, one at a time.

    There are two lines. A new search waits in the ordinary one. Whatever finishes work
    already begun (the seller lookups and pages an alert is waiting for, a homepage every
    search on that site needs) goes ahead of it: in one line, a search needing ten seller
    lookups would queue behind every other search ten times before its alert could leave.
    Searches still get their turn, because each starts only a limited number of lookups.

    Someone who stops waiting (a timeout, the app closing) gives up their place, so it is
    not left empty.
    """

    def __init__(self, per_s: float) -> None:
        self._gap_s = 1.0 / per_s
        self._free_at = 0.0
        self._ahead: deque[asyncio.Future[None]] = deque()
        self._in_line: deque[asyncio.Future[None]] = deque()
        self._timer: asyncio.TimerHandle | None = None

    async def wait(self, *, ahead: bool = False) -> None:
        """Return when it is this request's turn to be sent."""
        loop = asyncio.get_running_loop()
        now = loop.time()
        if self._timer is None and now >= self._free_at:
            self._free_at = now + self._gap_s
            return
        turn: asyncio.Future[None] = loop.create_future()
        (self._ahead if ahead else self._in_line).append(turn)
        if self._timer is None:
            self._timer = loop.call_at(self._free_at, self._next_turn)
        await turn

    def _next_turn(self) -> None:
        """Let the first one still waiting go, and come back for the next."""
        self._timer = None
        loop = asyncio.get_running_loop()
        while line := self._ahead or self._in_line:
            turn = line.popleft()
            if not turn.done():  # done here means cancelled: they stopped waiting
                turn.set_result(None)
                self._free_at = loop.time() + self._gap_s
                self._timer = loop.call_at(self._free_at, self._next_turn)
                return
