"""What a place's alerts show, chosen per place on the Alerts page.

Everyone looks at an alert differently. Someone buying for their family looks at the photo,
the price and the condition, and never at the typical price; a reseller wants the margin
and the eBay button. So each part of an alert can be switched off, and a few that cost a
request to Vinted per alert (the description, shipping, the seller's country) can be
switched on.

A place keeps only what it changed, under `show` in its settings: `{"typical": false,
"description": true}`. Everything it never touched follows the defaults here, so a part
added later reaches every place that did not say otherwise.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal

Group = Literal["listing", "details", "buttons"]

# Where a part can be shown. The JSON webhook always carries everything.
TELEGRAM, DISCORD, NTFY, APPRISE = "telegram", "discord", "ntfy", "apprise"
_ALL = frozenset({TELEGRAM, DISCORD, NTFY, APPRISE})
_CHATS = frozenset({TELEGRAM, DISCORD})


@dataclass(frozen=True, slots=True)
class Part:
    key: str
    label: str
    help: str
    default: bool
    group: Group
    kinds: frozenset[str] = _ALL


PARTS: tuple[Part, ...] = (
    Part("photo", "Photo", "", True, "listing"),
    Part(
        "typical",
        "Typical price and deal badge",
        "Steal or Good deal, and the usual price.",
        True,
        "listing",
    ),
    Part(
        "asking",
        "Price before buyer protection",
        "Shown when it differs from the total.",
        True,
        "listing",
    ),
    Part("margin", "Resale margin", "For searches with a resale price.", True, "listing"),
    Part("size", "Size", "", True, "listing"),
    Part("condition", "Condition", "", True, "listing"),
    Part("brand", "Brand", "", True, "listing"),
    Part("seller", "Seller and rating", "", True, "listing"),
    Part("favourites", "Favourites", "How many people saved it.", True, "listing"),
    Part("found", "Site and when it was found", "", True, "listing"),
    Part("search", "Search name", "", True, "listing"),
    Part("ai", "AI verdict", "When a search has an AI wish.", True, "listing"),
    Part(
        "shipping",
        "Shipping cost",
        "Read from the listing's page, so each alert arrives a moment later.",
        False,
        "details",
    ),
    Part(
        "description",
        "Description",
        "The start of what the seller wrote, read from the listing's page.",
        False,
        "details",
    ),
    Part(
        "seller_country",
        "Seller's country",
        "Asks Vinted about the seller once a week per seller.",
        False,
        "details",
    ),
    Part("message", "Message seller", "", True, "buttons"),
    Part(
        "dashboard",
        "Dashboard",
        "When the dashboard opens from a phone.",
        True,
        "buttons",
        _CHATS,
    ),
    Part("price_check", "eBay sold", "", True, "buttons", _CHATS),
    Part(
        "photo_search",
        "Photo search",
        "Google Lens on the photo.",
        True,
        "buttons",
        frozenset({TELEGRAM}),
    ),
    Part(
        "actions",
        "Block, Mute and Hide",
        "Answered by the paired bot.",
        True,
        "buttons",
        frozenset({TELEGRAM}),
    ),
)

_BY_KEY = {part.key: part for part in PARTS}
KEYS: frozenset[str] = frozenset(_BY_KEY)
DEFAULT: frozenset[str] = frozenset(part.key for part in PARTS if part.default)
# The parts that need the listing's own page, read once per listing.
PAGE_PARTS = frozenset({"shipping", "description"})


def parts_for(kind: str) -> list[Part]:
    """The parts a place of this kind can switch, in the order the dashboard lists them."""
    return [part for part in PARTS if kind in part.kinds]


def shown(config: Mapping[str, Any]) -> frozenset[str]:
    """What this place's alerts show: the defaults, with what it changed applied."""
    changes = config.get("show")
    if not isinstance(changes, Mapping):
        return DEFAULT
    on = {key for key, value in changes.items() if value is True and key in _BY_KEY}
    off = {key for key, value in changes.items() if value is False and key in _BY_KEY}
    return frozenset((DEFAULT - off) | on)


def changes(kind: str, chosen: set[str]) -> dict[str, bool]:
    """What to store for a place whose boxes are `chosen`: only what differs from the
    defaults, among the parts this kind of place can switch."""
    return {
        part.key: part.key in chosen
        for part in parts_for(kind)
        if (part.key in chosen) != part.default
    }


def wants_page(config: Mapping[str, Any]) -> bool:
    """Whether this place's alerts need the listing's page read."""
    return bool(shown(config) & PAGE_PARTS)


def wants_seller(config: Mapping[str, Any]) -> bool:
    return "seller_country" in shown(config)
