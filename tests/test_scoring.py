import asyncio

from backend.catalog.providers import MockCatalogProvider
from backend.decision.explanations import explain_comparison
from backend.decision.scoring import rank_listings


def test_rankings_choose_the_trusted_lower_cost_winner():
    provider = MockCatalogProvider()
    listings = asyncio.run(
        provider.get_products_by_asin(["mock:001", "mock:002", "mock:003", "mock:004"])
    )
    ranked = rank_listings(listings)

    assert ranked.best_overall.listing.asin == "mock:003"
    assert ranked.best_price.listing.asin == "mock:003"


def test_out_of_stock_items_are_excluded_from_best_price():
    provider = MockCatalogProvider()
    listings = asyncio.run(provider.get_products_by_asin(["mock:001", "mock:004", "mock:005"]))
    ranked = rank_listings(listings)
    out_of_stock = next(item for item in ranked.breakdowns if item.asin == "mock:005")

    assert out_of_stock.eligible_for_best_price is False
    assert any("out of stock" in reason for reason in out_of_stock.disqualified_reasons)


def test_explanations_fall_back_without_openai_credentials():
    provider = MockCatalogProvider()
    listings = asyncio.run(provider.get_products_by_asin(["mock:001", "mock:003", "mock:004"]))
    ranked = rank_listings(listings)
    explanation = asyncio.run(explain_comparison(ranked))

    assert explanation["source"] == "fallback"
    assert ranked.best_overall.listing.title in explanation["bestOverall"]["rationale"]
    assert ranked.best_price.listing.title in explanation["bestPrice"]["rationale"]
