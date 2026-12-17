"""What every notification channel has to provide."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

from vinted_bot.db.repo import PendingNotification
from vinted_bot.deals import TIERS, Tier


@dataclass(frozen=True, slots=True)
class SendResult:
    """How a send went, in the terms the dispatcher needs to act on."""

    delivered: list[int] = field(default_factory=list)
    retry: list[int] = field(default_factory=list)
    # Back in the queue without counting as a try: never sent because something before
    # them in the batch stopped it, or turned away only because the server asked us to
    # wait (a 429). Counting those gave up on alerts nothing was wrong with; the outbox's
    # expiry still bounds how long they wait.
    held: list[int] = field(default_factory=list)
    retry_after_s: float | None = None
    permanent_error: str | None = None
    error: str | None = None
    pause_all_for_s: float | None = None
    # The destination's server refused more until then (unix seconds): stop sending to it
    # until that moment, with `error` as the reason shown on the Alerts page.
    pause_until: int | None = None
    # What the platform called each message it accepted, by outbox id, for the ones a
    # later AI verdict can edit (one listing per message, on Telegram and Discord).
    refs: dict[int, str] = field(default_factory=dict)
    # Why the thread, topic or channel picked for these could not be posted to. What was
    # delivered went to the place's main channel instead.
    thread_problem: str | None = None

    @property
    def failure(self) -> str | None:
        """Why nothing arrived, or None when it did."""
        return self.permanent_error or self.error

    @classmethod
    def ok(cls, outbox_ids: list[int]) -> SendResult:
        return cls(delivered=outbox_ids)

    @classmethod
    def transient(
        cls, outbox_ids: list[int], error: str, retry_after_s: float | None = None
    ) -> SendResult:
        return cls(delivered=[], retry=outbox_ids, retry_after_s=retry_after_s, error=error)

    @classmethod
    def slow_down(cls, outbox_ids: list[int], error: str, retry_after_s: float) -> SendResult:
        """The server asked us to wait (a 429): nothing wrong with these, try again later."""
        return cls(delivered=[], held=outbox_ids, retry_after_s=retry_after_s, error=error)

    @classmethod
    def gone(cls, reason: str) -> SendResult:
        """The destination itself is finished: deleted webhook, blocked bot, wrong chat.

        Retrying these is worse than useless — the rejections count against the allowance
        that keeps the rest of your notifications flowing.
        """
        return cls(delivered=[], permanent_error=reason)


class Sender(Protocol):
    """One notification channel."""

    kind: str

    @property
    def max_batch(self) -> int:
        """How many notifications this channel can take in one go."""
        ...

    async def send(self, batch: list[PendingNotification]) -> SendResult: ...

    async def send_status(self, message: str) -> str | None:
        """Deliver an operational notice — a warning, a startup message.

        Returns why it did not arrive, or None when it did: the dispatcher keeps the
        notice and tries again later (see Dispatcher.notify_status).
        """
        ...

    async def aclose(self) -> None: ...


@runtime_checkable
class Editor(Protocol):
    """A channel that can change a message it already sent: Telegram and Discord.

    How an AI verdict that arrives after its alert reaches it: the alert is edited in place
    rather than followed by a second message.
    """

    async def edit(self, notification: PendingNotification) -> SendResult:
        """Redraw the alert `notification.reply_ref` names, verdict included."""
        ...


class SenderConfigError(ValueError):
    """A destination is missing something it needs, such as a webhook URL."""


def require(config: dict[str, Any], key: str, kind: str) -> str:
    value = config.get(key)
    if not isinstance(value, str) or not value.strip():
        raise SenderConfigError(f"{kind} destination needs a {key!r}")
    return value.strip()


def parse_tiers(config: dict[str, Any], key: str, default: tuple[Tier, ...]) -> frozenset[Tier]:
    """A destination's list of deal tiers ("steal", "deal", "normal") under `key`."""
    raw = config.get(key)
    if raw is None:
        return frozenset(default)
    if isinstance(raw, str):
        raw = [part.strip() for part in raw.split(",") if part.strip()]
    if not isinstance(raw, list):
        raise SenderConfigError(f"{key} must be a list of tiers: steal, deal, normal")
    tiers: set[Tier] = set()
    for value in raw:
        tier = next((known for known in TIERS if known == str(value).strip().lower()), None)
        if tier is None:
            raise SenderConfigError(f"{key} can only hold steal, deal and normal, not {value!r}")
        tiers.add(tier)
    return frozenset(tiers)
