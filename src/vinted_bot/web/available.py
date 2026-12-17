"""What is on Vinted right now for a saved search, for its "Available now" page.

Alerts only cover what is listed after a search is added. This reads one page per country
site, cheapest first, because the newest listings are the ones alerts already cover, and
runs the search's own rules over it.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import ROUND_DOWN, Decimal

from vinted_bot.db.repo import Query, Repo
from vinted_bot.deals import site_currency
from vinted_bot.engine import rates
from vinted_bot.vinted import urls
from vinted_bot.vinted.client import PER_PAGE
from vinted_bot.vinted.models import Item
from vinted_bot.web.preview import Outcome, PreviewService, judge

# Buyer protection: a fixed part plus a share of the price, as Vinted charges it in most
# countries. Only used to decide where a page starts; whether a listing fits is judged on
# the total Vinted gives. Not rounded further down to be safe: on a broad search one whole
# page shares a price, so starting even a euro too low can fill it with listings just short
# of the minimum.
_FEE_FIXED_EUR = Decimal("0.70")
_FEE_SHARE = Decimal("0.05")


@dataclass(frozen=True, slots=True)
class Available:
    outcome: Outcome
    # Sites whose page was full, so more may match past it.
    full: list[str]


def site_params(query: Query, site: str, per_euro: Mapping[str, Decimal]) -> dict[str, str]:
    """The search's parameters for one site, cheapest first.

    With a minimum price the page starts there: the cheapest ninety-six listings of a broad
    search all cost 1, and a search from 20 up would find nothing among them. Vinted filters
    on the price before buyer protection, so the fee is taken off the minimum first.
    """
    params = {**query.params, "order": "price_low_to_high"}
    if query.min_total_price is None:
        return params
    currency = site_currency(site)
    minimum = rates.convert(query.min_total_price, site_currency(query.tld), currency, per_euro)
    if minimum is None:
        return params
    # Rates are only fetched for searches across currencies. Without one, starting up to
    # the fixed part too high beats a page of listings far below the minimum.
    fixed = rates.convert(_FEE_FIXED_EUR, "EUR", currency, per_euro) or Decimal(0)
    before_fee = ((minimum - fixed) / (1 + _FEE_SHARE)).quantize(Decimal("0.01"), ROUND_DOWN)
    own = Decimal(urls.normalise_price(params.get("price_from", "")) or 0)
    params["price_from"] = format(max(own, before_fee, Decimal(0)), "f")
    return params


async def find(repo: Repo, previews: PreviewService, query: Query) -> Available:
    """The listings that match now, cheapest first. Raises what `PreviewService.pages` does."""
    per_euro = await rates.load(repo)
    pages = await previews.pages(
        [(site, site_params(query, site, per_euro)) for site in query.sites]
    )
    found: dict[int, Item] = {}
    for page in pages:
        for item in page:
            # Listed on several sites, it is the search's own site's copy that is kept.
            found.setdefault(item.item_id, item)
    outcome = judge(
        list(found.values()),
        query,
        await repo.typical_prices(query.id),
        excluded_everywhere=await repo.excluded_everywhere(),
        blocked_sellers=frozenset(await repo.blocked_seller_ids()),
        rates=per_euro,
        allow_promoted=True,  # old news for an alert, but still for sale
    )

    def cost(item: Item) -> tuple[bool, Decimal]:
        """In the search's currency; a price that cannot be converted goes last."""
        total = item.total_price if item.total_price is not None else item.price
        own = site_currency(query.tld)
        known = total and rates.convert(total, (item.currency or own).upper(), own, per_euro)
        return not known, known or Decimal(0)

    outcome.matched.sort(key=cost)
    return Available(
        outcome=outcome,
        full=[site for site, page in zip(query.sites, pages, strict=True) if len(page) >= PER_PAGE],
    )
