from __future__ import annotations

import uuid
from datetime import datetime, timezone

from backend.catalog.providers import create_catalog_provider
from backend.decision.explanations import explain_comparison
from backend.decision.scoring import build_recommendation, rank_listings
from backend.models import ComparePayload, ComparisonResult, SearchPayload
from backend.store import get_comparison, get_effective_openai_credentials, save_comparison


async def search_catalog(payload: SearchPayload):
    provider = create_catalog_provider(payload.use_mock)
    return await provider.search_products(payload.query, payload.filters)


async def create_comparison(payload: ComparePayload) -> ComparisonResult:
    provider = create_catalog_provider(payload.use_mock)
    selected = await provider.get_products_by_asin(payload.asins)
    if len(selected) < 2:
        raise ValueError("Need at least two valid listings to compare.")

    listings = list(selected)
    notes: list[str] = []

    if payload.include_variations:
        unique = {item.asin: item for item in listings}
        for item in selected:
            variations = await provider.get_variations_by_asin(item.parent_asin or item.asin)
            for variation in variations:
                unique[variation.asin] = variation
        listings = list(unique.values())
        notes.append("Sibling variants were included for variant-aware value checks.")

    ranked = rank_listings(listings)
    openai_api_key, openai_model = get_effective_openai_credentials()
    explanation = await explain_comparison(ranked, openai_api_key=openai_api_key, openai_model=openai_model)
    best_overall_runner = next(
        (entry for entry in ranked.entries if entry.listing.asin != ranked.best_overall.listing.asin),
        ranked.best_overall,
    )
    best_price_runner = next(
        (
            entry
            for entry in ranked.entries
            if entry.listing.asin != ranked.best_price.listing.asin and entry.eligible_for_best_price
        ),
        ranked.best_price,
    )

    result = ComparisonResult(
        id=uuid.uuid4().hex[:8],
        createdAt=datetime.now(timezone.utc),
        source=provider.source,
        notes=ranked.notes + notes,
        listings=ranked.listings,
        breakdowns=ranked.breakdowns,
        winners={
            "bestOverall": build_recommendation(
                "Best Overall",
                ranked.best_overall,
                best_overall_runner,
                explanation["bestOverall"]["rationale"],
                explanation["bestOverall"]["tradeoff"],
            ),
            "bestPrice": build_recommendation(
                "Best Price",
                ranked.best_price,
                best_price_runner,
                explanation["bestPrice"]["rationale"],
                explanation["bestPrice"]["tradeoff"],
            ),
        },
        explanationSource=explanation["source"],
    )
    return save_comparison(result)


def get_stored_comparison(comparison_id: str) -> ComparisonResult | None:
    return get_comparison(comparison_id)
