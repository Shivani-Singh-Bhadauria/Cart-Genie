from __future__ import annotations

from dataclasses import dataclass
from statistics import median

from backend.models import ListingBreakdown, ListingScores, NormalizedListing, RecommendationOutput


@dataclass
class AgentScore:
    score: float
    confidence: float
    reasons: list[str]
    flags: list[str]


@dataclass
class RankedEntry:
    listing: NormalizedListing
    price: AgentScore
    offers: AgentScore
    trust: AgentScore
    composite_overall: float
    composite_best_price: float
    eligible_for_best_price: bool
    disqualified_reasons: list[str]


@dataclass
class RankedComparison:
    listings: list[NormalizedListing]
    entries: list[RankedEntry]
    breakdowns: list[ListingBreakdown]
    best_overall: RankedEntry
    best_price: RankedEntry
    notes: list[str]


def clamp(value: float, minimum: float = 0.0, maximum: float = 100.0) -> float:
    return max(minimum, min(maximum, value))


def round_score(value: float) -> float:
    return round(value, 1)


def summarize_price(listing: NormalizedListing, minimum_price: float, maximum_price: float) -> AgentScore:
    if listing.effective_price is None:
        return AgentScore(0.0, 0.25, ["Missing a usable price."], ["missing-price"])

    reasons: list[str] = []
    flags: list[str] = []
    span = maximum_price - minimum_price
    score = 78.0 if span <= 0 else 35.0 + ((maximum_price - listing.effective_price) / span) * 55.0

    if listing.effective_price == minimum_price:
        reasons.append("Lowest current price in the set.")
    if listing.is_prime_eligible:
        score += 7.0
        reasons.append("Prime eligibility reduces checkout friction.")
    if listing.shipping_included is True:
        score += 6.0
        reasons.append("Shipping is included.")
    elif listing.shipping_included is False:
        score -= 6.0
        flags.append("shipping-extra")
    if listing.availability == "InStock":
        score += 10.0
        reasons.append("Currently in stock.")
    elif listing.availability == "OutOfStock":
        score -= 42.0
        flags.append("out-of-stock")

    return AgentScore(round_score(clamp(score)), 0.92 if listing.data_completeness_score >= 85 else 0.76, reasons, flags)


def summarize_offers(listing: NormalizedListing, family_median_price: float | None) -> AgentScore:
    score = listing.offer_value_score
    reasons: list[str] = []
    flags: list[str] = []

    if (listing.savings_amount or 0.0) > 0 and listing.base_price:
        savings_rate = ((listing.savings_amount or 0.0) / (listing.base_price + (listing.savings_amount or 0.0))) * 100.0
        reasons.append(f"Savings are about {savings_rate:.0f}% versus the reference price.")
    else:
        flags.append("no-savings")
    if listing.shipping_included is True:
        reasons.append("Free shipping boosts the effective offer.")
    if family_median_price is not None and listing.effective_price is not None and listing.effective_price < family_median_price:
        score += 8.0
        reasons.append("Priced below the nearby variant cluster.")

    return AgentScore(round_score(clamp(score)), 0.88 if listing.savings_amount is not None else 0.70, reasons, flags)


def summarize_trust(listing: NormalizedListing) -> AgentScore:
    score = listing.trust_score
    reasons: list[str] = []
    flags: list[str] = []

    if listing.fulfilled_by == "Platform":
        reasons.append("Handled by the marketplace platform.")
    else:
        flags.append("merchant-fulfilled")
    if listing.merchant_name and "official" in listing.merchant_name.lower():
        reasons.append("Sold by an official store.")
        score += 8.0
    if listing.data_completeness_score >= 90:
        reasons.append("Listing details are complete enough to explain the decision confidently.")
        score += 4.0
    if listing.availability == "OutOfStock":
        score -= 20.0
        flags.append("not-available")
    if (listing.condition or "").lower() != "new":
        flags.append("non-new-condition")

    return AgentScore(round_score(clamp(score)), listing.data_completeness_score / 100.0, reasons, flags)


def sort_key(entry: RankedEntry, score_type: str) -> tuple[float, int, float, float, str]:
    score = entry.composite_overall if score_type == "overall" else entry.composite_best_price
    return (
        score,
        1 if entry.listing.is_prime_eligible else 0,
        entry.trust.score,
        -(entry.listing.effective_price or 10**9),
        entry.listing.asin,
    )


def format_price(listing: NormalizedListing) -> str:
    if listing.effective_price is None:
        return "Price unavailable"
    return f"{listing.currency} {listing.effective_price:,.2f}"


def build_tradeoff(winner: RankedEntry, runner_up: RankedEntry, label: str) -> str:
    winner_price = winner.listing.effective_price or float("inf")
    runner_price = runner_up.listing.effective_price or float("inf")
    if label == "Best Price":
        if winner.trust.score < runner_up.trust.score:
            return "Cheapest reliable option, with a modest trust tradeoff."
        return "Lowest checkout cost without giving up confidence."
    if winner_price > runner_price:
        return "Costs a bit more, but earns the gap back through stronger trust and offer quality."
    return "Wins on balance without overpaying."


def build_recommendation(
    label: str,
    winner: RankedEntry,
    runner_up: RankedEntry,
    rationale: str,
    tradeoff: str | None = None,
) -> RecommendationOutput:
    score = winner.composite_overall if label == "Best Overall" else winner.composite_best_price
    supporting_factors = (winner.price.reasons + winner.offers.reasons + winner.trust.reasons)[:3]
    return RecommendationOutput(
        label=label,
        asin=winner.listing.asin,
        title=winner.listing.title,
        rationale=rationale,
        tradeoff=tradeoff or build_tradeoff(winner, runner_up, label),
        priceSnapshot=format_price(winner.listing),
        score=score,
        supportingFactors=supporting_factors,
    )


def rank_listings(listings: list[NormalizedListing]) -> RankedComparison:
    if len(listings) < 2:
        raise ValueError("At least two listings are required for comparison.")

    prices = [item.effective_price for item in listings if item.effective_price is not None]
    if not prices:
        raise ValueError("No comparable listing prices were found.")
    minimum_price = min(prices)
    maximum_price = max(prices)
    family_median = float(median(prices))

    entries: list[RankedEntry] = []
    for listing in listings:
        price = summarize_price(listing, minimum_price, maximum_price)
        offers = summarize_offers(listing, family_median)
        trust = summarize_trust(listing)
        disqualified: list[str] = []
        eligible = listing.effective_price is not None and listing.availability != "OutOfStock" and trust.score >= 35.0

        if listing.effective_price is None:
            disqualified.append("Excluded from Best Price because pricing is incomplete.")
        if listing.availability == "OutOfStock":
            disqualified.append("Excluded from Best Price because the item is out of stock.")
        if trust.score < 35.0:
            disqualified.append("Excluded from Best Price because trust signals are too weak.")

        entries.append(
            RankedEntry(
                listing=listing,
                price=price,
                offers=offers,
                trust=trust,
                composite_overall=round_score(price.score * 0.5 + offers.score * 0.2 + trust.score * 0.3),
                composite_best_price=round_score(price.score * 0.75 + offers.score * 0.15 + trust.score * 0.1) if eligible else -1.0,
                eligible_for_best_price=eligible,
                disqualified_reasons=disqualified,
            )
        )

    best_overall = sorted(entries, key=lambda item: sort_key(item, "overall"), reverse=True)[0]
    price_candidates = [item for item in entries if item.eligible_for_best_price]
    if not price_candidates:
        raise ValueError("No listings qualified for Best Price.")
    best_price = sorted(price_candidates, key=lambda item: sort_key(item, "best_price"), reverse=True)[0]

    breakdowns = [
        ListingBreakdown(
            asin=entry.listing.asin,
            title=entry.listing.title,
            scores=ListingScores(
                price=entry.price.score,
                offers=entry.offers.score,
                trust=entry.trust.score,
                compositeOverall=entry.composite_overall,
                compositeBestPrice=entry.composite_best_price,
            ),
            eligibleForBestPrice=entry.eligible_for_best_price,
            disqualifiedReasons=entry.disqualified_reasons,
            reasons=entry.price.reasons + entry.offers.reasons + entry.trust.reasons,
        )
        for entry in entries
    ]

    return RankedComparison(
        listings=listings,
        entries=entries,
        breakdowns=breakdowns,
        best_overall=best_overall,
        best_price=best_price,
        notes=[
            "Best Overall weights price 50, offers 20, trust 30.",
            "Best Price weights price 75, offers 15, trust 10, with trust and availability gates.",
        ],
    )
