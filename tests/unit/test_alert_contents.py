"""What each place's alerts show, chosen on the Alerts page (deliver/contents.py)."""

from __future__ import annotations

import dataclasses
from decimal import Decimal
from typing import Any

import pytest

from vinted_bot.db.repo import ListingDetails, PendingNotification
from vinted_bot.deliver import contents, discord, ntfy, telegram
from vinted_bot.deliver.enrich import Enricher, Wants
from vinted_bot.deliver.preview import sample_notification
from vinted_bot.deliver.render import view
from vinted_bot.vinted.errors import BlockedError
from vinted_bot.vinted.models import ItemSnapshot, SellerProfile


def place(**show: bool) -> frozenset[str]:
    return contents.shown({"show": show})


def sample(**changes: Any) -> PendingNotification:
    return dataclasses.replace(sample_notification(deal=True), **changes)


def caption(shown: frozenset[str], notification: PendingNotification | None = None) -> str:
    return telegram.caption(view(notification or sample(), dashboard_url=None, shown=shown))


# --- Choosing ---------------------------------------------------------------------------


def test_a_place_that_changed_nothing_shows_the_defaults() -> None:
    assert contents.shown({}) == contents.DEFAULT
    assert "description" not in contents.DEFAULT
    assert "photo" in contents.DEFAULT


def test_only_what_differs_from_the_defaults_is_kept() -> None:
    chosen = set(contents.DEFAULT) - {"typical"} | {"description"}

    stored = contents.changes("telegram", chosen)

    assert stored == {"typical": False, "description": True}
    assert contents.shown({"show": stored}) == frozenset(chosen)


def test_a_part_a_kind_of_place_cannot_show_is_not_offered() -> None:
    ntfy_parts = {part.key for part in contents.parts_for("ntfy")}

    assert "actions" not in ntfy_parts
    assert "photo_search" not in ntfy_parts
    assert "description" in ntfy_parts


def test_unknown_or_malformed_choices_are_ignored() -> None:
    assert contents.shown({"show": {"nonsense": True, "typical": "no"}}) == contents.DEFAULT
    assert contents.shown({"show": ["typical"]}) == contents.DEFAULT


# --- Telegram ---------------------------------------------------------------------------


def test_the_typical_price_and_badge_can_be_left_out() -> None:
    """thorgnir buys for the family and never looks at the typical price."""
    shown = caption(contents.DEFAULT)
    hidden = caption(place(typical=False))

    assert "typical" in shown.lower()
    assert "typical" not in hidden.lower()
    assert "Steal" not in hidden


def test_description_and_shipping_show_when_asked_for() -> None:
    text = caption(place(description=True, shipping=True))

    assert "Waist 39 cm flat" in text
    assert "€3.95" in text


def test_description_and_shipping_stay_out_by_default() -> None:
    text = caption(contents.DEFAULT)

    assert "Waist 39 cm flat" not in text
    assert "€3.95" not in text


def test_free_shipping_says_so() -> None:
    free = sample(details=ListingDetails(shipping_price=Decimal(0), shipping_currency="EUR"))

    assert "Free shipping" in caption(place(shipping=True), free)


def test_the_seller_country_is_written_out_when_asked_for() -> None:
    assert "IE" in caption(place(seller_country=True))


def test_site_time_and_search_name_can_be_left_out() -> None:
    text = caption(place(found=False, search=False))

    assert " vinted.ie · " not in text
    assert "<i>Test alert</i>" not in text
    assert " vinted.ie · " in caption(contents.DEFAULT)


def test_buttons_can_be_left_out() -> None:
    listing = view(
        sample(),
        dashboard_url="http://192.168.1.5:8000",
        shown=place(price_check=False, actions=False, dashboard=False, photo_search=False),
    )

    labels = [b["text"] for row in telegram.keyboard(listing)["inline_keyboard"] for b in row]

    assert labels == [listing.labels.open]


def test_without_a_photo_a_telegram_alert_is_text_only() -> None:
    listing = view(sample(), dashboard_url=None, shown=place(photo=False))

    method, params = telegram.listing_call(listing, telegram.TelegramOptions(chat_id="1"))

    assert method == "sendMessage"
    assert params["link_preview_options"] == {"is_disabled": True}


# --- Discord and ntfy -------------------------------------------------------------------


def test_a_discord_card_quotes_the_description() -> None:
    listing = view(sample(), dashboard_url=None, shown=place(description=True))

    texts = [c["content"] for c in discord.card(listing)["components"] if c["type"] == 10]

    assert any(text.startswith("> Worn a handful of times") for text in texts)


def test_a_discord_card_can_drop_the_ebay_button() -> None:
    listing = view(sample(), dashboard_url=None, shown=place(price_check=False))

    row = next(c for c in discord.card(listing)["components"] if c["type"] == 1)

    assert listing.labels.price_check not in [b["label"] for b in row["components"]]


def test_an_ntfy_push_carries_the_description_and_no_photo_when_asked() -> None:
    listing = view(sample(), dashboard_url=None, shown=place(description=True, photo=False))

    body = ntfy.push(listing, topic="t")

    assert "Waist 39 cm flat" in body["message"]
    assert "attach" not in body


# --- Reading what search leaves out -----------------------------------------------------


class FakeRepo:
    def __init__(self, cached: SellerProfile | None = None) -> None:
        self.cached = cached
        self.photos: list[tuple[int, tuple[str, ...]]] = []
        self.saved: list[SellerProfile] = []

    async def set_item_photos(self, item_id: int, photos: tuple[str, ...]) -> None:
        self.photos.append((item_id, photos))

    async def cached_seller(self, seller_id: int, *, max_age_s: int) -> SellerProfile | None:
        return self.cached

    async def cache_seller(self, profile: SellerProfile) -> None:
        self.saved.append(profile)


class Pages:
    def __init__(self, *, fail: bool = False) -> None:
        self.read = 0
        self.fail = fail

    async def __call__(self, tld: str, item_id: int) -> ItemSnapshot:
        self.read += 1
        if self.fail:
            raise BlockedError("refused")
        return ItemSnapshot(
            item_id=item_id,
            tld=tld,
            description="Measured flat: 39 cm",
            shipping_price=Decimal("4.20"),
            shipping_currency="EUR",
            photo_urls=("https://a/1.jpg", "https://a/2.jpg"),
        )


def one_listing() -> PendingNotification:
    notification = sample_notification()
    item = notification.item.model_copy(update={"photo_urls": (), "seller_id": 99, "item_id": 5})
    return dataclasses.replace(notification, item=item, details=None, seller_country=None)


async def test_a_listing_page_is_read_once_for_every_place_that_shows_it() -> None:
    pages = Pages()
    enrich = Enricher(FakeRepo(), pages)  # type: ignore[arg-type]

    first = await enrich(one_listing(), Wants(page=True))
    second = await enrich(one_listing(), Wants(page=True, photos=True))

    assert pages.read == 1
    assert first.details is not None
    assert first.details.description == "Measured flat: 39 cm"
    assert second.item.photo_urls == ("https://a/1.jpg", "https://a/2.jpg")


async def test_a_page_that_cannot_be_read_does_not_hold_the_alert_back() -> None:
    enrich = Enricher(FakeRepo(), Pages(fail=True))  # type: ignore[arg-type]

    notification = await enrich(one_listing(), Wants(page=True))

    assert notification.details is None


async def test_nothing_is_read_for_a_place_that_shows_nothing_extra() -> None:
    pages = Pages()
    enrich = Enricher(FakeRepo(), pages)  # type: ignore[arg-type]

    await enrich(one_listing(), Wants())

    assert pages.read == 0


@pytest.mark.parametrize("cached", [True, False])
async def test_the_sellers_country_comes_from_the_cache_or_one_lookup(cached: bool) -> None:
    profile = SellerProfile(seller_id=99, tld="ie", country_code="FR")
    repo = FakeRepo(cached=profile if cached else None)
    lookups: list[int] = []

    async def seller(tld: str, seller_id: int) -> SellerProfile:
        lookups.append(seller_id)
        return profile

    enrich = Enricher(repo, None, seller)  # type: ignore[arg-type]

    notification = await enrich(one_listing(), Wants(seller=True))

    assert notification.seller_country == "FR"
    assert lookups == ([] if cached else [99])
    assert repo.saved == ([] if cached else [profile])
