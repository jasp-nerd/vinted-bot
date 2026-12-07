"""Reading what search results leave out, for the places that show it.

Vinted's search gives one photo, no description, no shipping price and no seller country.
A place can ask for any of those (deliver/contents.py; Telegram's All photos look), and
each costs a request to Vinted per alert: the listing's page, or the seller's profile. So
they are read only for alerts that will show them, just before each is sent, and kept: a
second place showing the same listing, or a retry, costs nothing.

A read that fails or takes too long is no reason to hold an alert back. It goes out with
what search gave.
"""

from __future__ import annotations

import asyncio
import dataclasses
import time
from collections import OrderedDict
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any

from vinted_bot import telemetry
from vinted_bot.db.repo import ListingDetails, PendingNotification, Repo
from vinted_bot.deliver import contents
from vinted_bot.log import get_logger
from vinted_bot.vinted.errors import VintedError
from vinted_bot.vinted.models import ItemSnapshot, SellerProfile

log = get_logger(__name__)

# Reads a listing back from its page (VintedClient.item_snapshot), and a member's public
# profile (VintedClient.seller).
ItemSnapshotReader = Callable[[str, int], Awaitable[ItemSnapshot]]
SellerReader = Callable[[str, int], Awaitable[SellerProfile | None]]

# How long an alert waits for what it shows. Longer, and it goes with what search gave: a
# late alert costs more than a photo or a description.
WAIT_S = 5.0

# Pages kept in memory, so the same listing in a second place or a retry is not read again.
_PAGES_KEPT = 200
_PAGE_TTL_S = 600
_RETRY_AFTER_S = 60
# A seller's country barely changes; the seller cache's week is plenty.
SELLER_MAX_AGE_S = 7 * 86_400


@dataclass(frozen=True, slots=True)
class Wants:
    """What one place's alerts need beyond the search results."""

    photos: bool = False
    page: bool = False
    seller: bool = False

    def __bool__(self) -> bool:
        return self.photos or self.page or self.seller


# What a sender is given: the notification, filled in with what this place wants.
Enrich = Callable[[PendingNotification, Wants], Awaitable[PendingNotification]]


class Enricher:
    """Fills in queued alerts from listing pages and seller profiles, with a short memory."""

    def __init__(
        self,
        repo: Repo,
        item_snapshot: ItemSnapshotReader | None,
        seller: SellerReader | None = None,
    ) -> None:
        self._repo = repo
        self._item_snapshot = item_snapshot
        self._seller = seller
        self._pages: OrderedDict[int, tuple[float, ItemSnapshot | None]] = OrderedDict()

    async def __call__(
        self, notification: PendingNotification, wants: Wants
    ) -> PendingNotification:
        item = notification.item
        if wants.photos and len(item.photo_urls) <= 1:
            snapshot = await self._page(notification, counter="all_photos")
            if snapshot is not None and len(snapshot.photo_urls) > 1:
                await self._repo.set_item_photos(item.item_id, snapshot.photo_urls)
                notification = dataclasses.replace(
                    notification, item=item.model_copy(update={"photo_urls": snapshot.photo_urls})
                )
        if wants.page and notification.details is None:
            snapshot = await self._page(notification, counter="alert_details")
            if snapshot is not None:
                notification = dataclasses.replace(
                    notification,
                    details=ListingDetails(
                        description=snapshot.description,
                        shipping_price=snapshot.shipping_price,
                        shipping_currency=snapshot.shipping_currency,
                    ),
                )
        if wants.seller and notification.seller_country is None:
            country = await self._seller_country(notification)
            if country is not None:
                notification = dataclasses.replace(notification, seller_country=country)
        return notification

    async def _page(
        self, notification: PendingNotification, *, counter: str
    ) -> ItemSnapshot | None:
        """The listing's page, from memory when it was read lately; None if unreadable."""
        item = notification.item
        now = time.monotonic()
        kept = self._pages.get(item.item_id)
        # A page that could not be read is tried again sooner than one that could.
        if kept is not None and now - kept[0] < (_PAGE_TTL_S if kept[1] else _RETRY_AFTER_S):
            return kept[1]
        if self._item_snapshot is None:
            return None
        snapshot: ItemSnapshot | None
        try:
            async with asyncio.timeout(WAIT_S):
                snapshot = await self._item_snapshot(item.tld, item.item_id)
        except (VintedError, TimeoutError) as exc:
            telemetry.count(f"{counter}_failed")
            log.info("alert.listing_page_unavailable", item_id=item.item_id, error=str(exc))
            snapshot = None
        else:
            telemetry.count(f"{counter}_loaded")
        self._pages[item.item_id] = (now, snapshot)
        self._pages.move_to_end(item.item_id)
        while len(self._pages) > _PAGES_KEPT:
            self._pages.popitem(last=False)
        return snapshot

    async def _seller_country(self, notification: PendingNotification) -> str | None:
        item = notification.item
        if item.seller_id is None:
            return None
        cached = await self._repo.cached_seller(item.seller_id, max_age_s=SELLER_MAX_AGE_S)
        if cached is not None:
            return cached.country_code
        if self._seller is None:
            return None
        try:
            async with asyncio.timeout(WAIT_S):
                profile = await self._seller(item.tld, item.seller_id)
        except (VintedError, TimeoutError) as exc:
            telemetry.count("alert_seller_failed")
            log.info("alert.seller_unavailable", seller_id=item.seller_id, error=str(exc))
            return None
        telemetry.count("alert_seller_loaded")
        if profile is None:
            return None
        await self._repo.cache_seller(profile)
        return profile.country_code


def wants_for(config: Mapping[str, Any], *, photos: bool = False) -> Wants:
    """What a place's settings ask to be read; `photos` for Telegram's All photos look."""
    return Wants(
        photos=photos, page=contents.wants_page(config), seller=contents.wants_seller(config)
    )


async def fill(
    enrich: Enrich | None, wants: Wants, notification: PendingNotification
) -> PendingNotification:
    """The notification with what this place wants read, if anything and if it can be."""
    if enrich is None or not wants:
        return notification
    return await enrich(notification, wants)
