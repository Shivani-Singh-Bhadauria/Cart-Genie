import asyncio

from backend.catalog.providers import MockCatalogProvider
from backend.models import SearchFilters


def test_mock_provider_respects_search_terms_and_filters():
    provider = MockCatalogProvider()
    result = asyncio.run(
        provider.search_products(
            "headphones",
            filters=SearchFilters(min_price=190, max_price=260),
        )
    )

    assert len(result.items) >= 2
    assert all((item.effective_price or 0) >= 190 for item in result.items)
    assert all((item.effective_price or 0) <= 260 for item in result.items)


def test_mock_provider_returns_sibling_variants():
    provider = MockCatalogProvider()
    variants = asyncio.run(provider.get_variations_by_asin("audio-headphones"))

    assert len(variants) == 2
    assert all(item.parent_asin == "audio-headphones" for item in variants)
