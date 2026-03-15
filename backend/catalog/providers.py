from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any, Protocol

import httpx

from backend.config import settings
from backend.models import CatalogProviderSearchResult, NormalizedListing, SearchFilters


class CatalogProvider(Protocol):
    source: str

    async def search_products(
        self, query: str, filters: SearchFilters | None = None
    ) -> CatalogProviderSearchResult: ...

    async def get_products_by_asin(self, asins: list[str]) -> list[NormalizedListing]: ...

    async def get_variations_by_asin(self, parent_asin: str) -> list[NormalizedListing]: ...


def _clamp(value: float, minimum: float = 0.0, maximum: float = 100.0) -> float:
    return max(minimum, min(maximum, value))


def _data_completeness(values: list[Any]) -> float:
    present = sum(value not in (None, "", []) for value in values)
    return _clamp((present / max(len(values), 1)) * 100.0)


def _offer_score(
    price: float | None,
    savings: float | None,
    shipping_included: bool | None,
    preferred_shipping: bool,
) -> float:
    savings_rate = (
        (savings / (price + savings)) * 100.0
        if price is not None and savings not in (None, 0.0)
        else 0.0
    )
    shipping_boost = 10.0 if shipping_included is True else -4.0 if shipping_included is False else 0.0
    source_boost = 4.0 if preferred_shipping else 0.0
    return _clamp(18.0 + savings_rate * 1.8 + shipping_boost + source_boost)


def _trust_score(
    merchant_name: str | None,
    fulfilled_by: str,
    availability: str,
    data_completeness_score: float,
    rating_count: int | None,
    source_trust_boost: float = 0.0,
) -> float:
    score = 18.0 + data_completeness_score * 0.28 + source_trust_boost
    if merchant_name:
        score += 6.0
    if fulfilled_by == "Merchant":
        score += 4.0
    if availability == "InStock":
        score += 10.0
    if rating_count and rating_count >= 20:
        score += 10.0
    elif rating_count and rating_count >= 5:
        score += 5.0
    return _clamp(score)


def _matches_category(filters: SearchFilters | None, *texts: str | None) -> bool:
    if not filters or not filters.category or filters.category == "All":
        return True

    normalized = filters.category.lower()
    aliases = {
        "electronics": ["electronics", "smartphone", "phone", "laptop", "tablet", "audio", "headphone"],
        "fashion": ["fashion", "shirt", "shoe", "clothing", "dress", "jacket", "bag", "jewel"],
        "beauty": ["beauty", "fragrance", "skin", "cosmetic", "makeup"],
        "home": ["home", "furniture", "decor", "kitchen", "appliance"],
        "groceries": ["grocery", "food"],
    }
    terms = aliases.get(normalized, [normalized])
    haystack = " ".join(text for text in texts if text).lower()
    return any(term in haystack for term in terms)


def _apply_filters(items: list[NormalizedListing], filters: SearchFilters | None) -> list[NormalizedListing]:
    filtered: list[NormalizedListing] = []
    for item in items:
        price = item.effective_price
        if filters and filters.min_price is not None and price is not None and price < filters.min_price:
            continue
        if filters and filters.max_price is not None and price is not None and price > filters.max_price:
            continue
        if not _matches_category(filters, item.title, item.brand, item.marketplace, item.variant_dimension):
            continue
        filtered.append(item)
    return filtered


def _normalize_dummyjson(product: dict[str, Any]) -> NormalizedListing:
    price = float(product["price"]) if isinstance(product.get("price"), (int, float)) else None
    discount_pct = float(product["discountPercentage"]) if isinstance(product.get("discountPercentage"), (int, float)) else 0.0
    savings = round(price * discount_pct / 100.0, 2) if price is not None and discount_pct else 0.0
    stock = product.get("stock")
    availability = "InStock" if isinstance(stock, int) and stock > 0 else "OutOfStock" if stock == 0 else "Unknown"
    image_url = product.get("thumbnail") or (product.get("images") or [None])[0]
    data_score = _data_completeness(
        [product.get("title"), product.get("brand"), product.get("description"), image_url, price, stock]
    )
    offer_score = _offer_score(price, savings, True, True)
    trust_score = _trust_score("DummyJSON", "Merchant", availability, data_score, None, source_trust_boost=8.0)

    return NormalizedListing(
        asin=f"dummyjson:{product['id']}",
        parentAsin=product.get("category"),
        variantDimension=None,
        title=product.get("title", "Untitled product"),
        brand=product.get("brand"),
        detailPageUrl=f"https://dummyjson.com/products/{product['id']}",
        imageUrl=image_url,
        marketplace="DummyJSON",
        basePrice=price,
        savingsAmount=savings,
        currency="USD",
        isPrimeEligible=False,
        shippingIncluded=True,
        availability=availability,
        merchantName="DummyJSON",
        fulfilledBy="Merchant",
        condition="New",
        returnInfo=product.get("returnPolicy"),
        salesRank=None,
        reviewCount=None,
        effectivePrice=price,
        offerValueScore=offer_score,
        trustScore=trust_score,
        dataCompletenessScore=data_score,
        raw=product,
    )


def _normalize_fakestore(product: dict[str, Any]) -> NormalizedListing:
    price = float(product["price"]) if isinstance(product.get("price"), (int, float)) else None
    rating = product.get("rating") or {}
    rating_count = rating.get("count") if isinstance(rating.get("count"), int) else None
    data_score = _data_completeness(
        [product.get("title"), product.get("description"), product.get("category"), product.get("image"), price, rating_count]
    )
    offer_score = _offer_score(price, None, None, False)
    trust_score = _trust_score("Fake Store API", "Merchant", "InStock", data_score, rating_count, source_trust_boost=6.0)

    return NormalizedListing(
        asin=f"fakestore:{product['id']}",
        parentAsin=product.get("category"),
        variantDimension=None,
        title=product.get("title", "Untitled product"),
        brand=product.get("category"),
        detailPageUrl=f"https://fakestoreapi.com/products/{product['id']}",
        imageUrl=product.get("image"),
        marketplace="Fake Store API",
        basePrice=price,
        savingsAmount=None,
        currency="USD",
        isPrimeEligible=False,
        shippingIncluded=None,
        availability="InStock",
        merchantName="Fake Store API",
        fulfilledBy="Merchant",
        condition="New",
        returnInfo=None,
        salesRank=None,
        reviewCount=rating_count,
        effectivePrice=price,
        offerValueScore=offer_score,
        trustScore=trust_score,
        dataCompletenessScore=data_score,
        raw=product,
    )


@dataclass
class CachedRecord:
    listing: NormalizedListing
    provider: str
    source_group: str | None = None


class FreePublicCatalogProvider:
    source = "live"

    def __init__(self) -> None:
        self.cache: dict[str, CachedRecord] = {}

    async def _fetch_dummyjson_search(self, client: httpx.AsyncClient, query: str) -> list[NormalizedListing]:
        response = await client.get(
            "https://dummyjson.com/products/search",
            params={"q": query, "limit": 10},
        )
        response.raise_for_status()
        data = response.json()
        items = [_normalize_dummyjson(product) for product in data.get("products", []) if isinstance(product, dict)]
        for item in items:
            self.cache[item.asin] = CachedRecord(item, "dummyjson", item.parent_asin)
        return items

    async def _fetch_fakestore_search(self, client: httpx.AsyncClient, query: str) -> list[NormalizedListing]:
        response = await client.get("https://fakestoreapi.com/products")
        response.raise_for_status()
        query_terms = [term for term in query.lower().split() if term]
        products = []
        for product in response.json():
            if not isinstance(product, dict):
                continue
            haystack = " ".join(
                value
                for value in [
                    product.get("title", ""),
                    product.get("description", ""),
                    product.get("category", ""),
                ]
                if value
            ).lower()
            if query_terms and not (all(term in haystack for term in query_terms) or query.lower() in haystack):
                continue
            products.append(_normalize_fakestore(product))
        for item in products[:10]:
            self.cache[item.asin] = CachedRecord(item, "fakestore", item.parent_asin)
        return products[:10]

    async def search_products(
        self, query: str, filters: SearchFilters | None = None
    ) -> CatalogProviderSearchResult:
        async with httpx.AsyncClient(timeout=20.0) as client:
            dummy_items, fake_items = await asyncio.gather(
                self._fetch_dummyjson_search(client, query),
                self._fetch_fakestore_search(client, query),
            )
        merged = _apply_filters(dummy_items + fake_items, filters)
        merged.sort(
            key=lambda item: (
                item.effective_price is None,
                item.effective_price if item.effective_price is not None else 10**9,
                -item.trust_score,
            )
        )
        return CatalogProviderSearchResult(
            items=merged[:10],
            source="live",
            notes=[
                "Fetched public product data from DummyJSON and Fake Store API.",
            ],
        )

    async def _fetch_dummyjson_item(self, client: httpx.AsyncClient, item_id: str) -> NormalizedListing:
        response = await client.get(f"https://dummyjson.com/products/{item_id}")
        response.raise_for_status()
        listing = _normalize_dummyjson(response.json())
        self.cache[listing.asin] = CachedRecord(listing, "dummyjson", listing.parent_asin)
        return listing

    async def _fetch_fakestore_item(self, client: httpx.AsyncClient, item_id: str) -> NormalizedListing:
        response = await client.get(f"https://fakestoreapi.com/products/{item_id}")
        response.raise_for_status()
        listing = _normalize_fakestore(response.json())
        self.cache[listing.asin] = CachedRecord(listing, "fakestore", listing.parent_asin)
        return listing

    async def get_products_by_asin(self, asins: list[str]) -> list[NormalizedListing]:
        results: list[NormalizedListing] = []
        async with httpx.AsyncClient(timeout=20.0) as client:
            for asin in asins:
                cached = self.cache.get(asin)
                if cached:
                    results.append(cached.listing)
                    continue
                provider_name, item_id = asin.split(":", 1)
                if provider_name == "dummyjson":
                    results.append(await self._fetch_dummyjson_item(client, item_id))
                elif provider_name == "fakestore":
                    results.append(await self._fetch_fakestore_item(client, item_id))
        return results

    async def get_variations_by_asin(self, parent_asin: str) -> list[NormalizedListing]:
        if not parent_asin:
            return []

        cached_family = [
            record.listing
            for record in self.cache.values()
            if record.source_group == parent_asin
        ]
        if cached_family:
            return cached_family

        async with httpx.AsyncClient(timeout=20.0) as client:
            response = await client.get("https://dummyjson.com/products/category-list")
            if response.is_success and parent_asin in response.json():
                category_response = await client.get(
                    f"https://dummyjson.com/products/category/{parent_asin}",
                    params={"limit": 10},
                )
                category_response.raise_for_status()
                items = [
                    _normalize_dummyjson(product)
                    for product in category_response.json().get("products", [])
                    if isinstance(product, dict)
                ]
                for item in items:
                    self.cache[item.asin] = CachedRecord(item, "dummyjson", item.parent_asin)
                return items

            all_products = await client.get("https://fakestoreapi.com/products")
            all_products.raise_for_status()
            items = [
                _normalize_fakestore(product)
                for product in all_products.json()
                if isinstance(product, dict) and product.get("category") == parent_asin
            ]
            for item in items:
                self.cache[item.asin] = CachedRecord(item, "fakestore", item.parent_asin)
            return items


def _mock_listing(**kwargs: Any) -> NormalizedListing:
    return NormalizedListing(raw={"mock": True, "asin": kwargs["asin"]}, **kwargs)


MOCK_LISTINGS = [
    _mock_listing(
        asin="mock:001",
        parentAsin="audio-headphones",
        variantDimension="Midnight / 128 GB",
        title="Nordline QuietWave ANC Headphones",
        brand="Nordline",
        detailPageUrl="https://example.com/products/mock-001",
        imageUrl="https://placehold.co/240x240?text=QuietWave",
        marketplace="Mock Catalog",
        basePrice=249.99,
        savingsAmount=70.0,
        currency="USD",
        isPrimeEligible=False,
        shippingIncluded=True,
        availability="InStock",
        merchantName="Mock Catalog",
        fulfilledBy="Merchant",
        condition="New",
        returnInfo="30-day returns",
        salesRank=22,
        reviewCount=52,
        effectivePrice=249.99,
        offerValueScore=84.0,
        trustScore=88.0,
        dataCompletenessScore=96.0,
    ),
    _mock_listing(
        asin="mock:002",
        parentAsin="audio-headphones",
        variantDimension="Sand / 128 GB",
        title="Nordline QuietWave ANC Headphones",
        brand="Nordline",
        detailPageUrl="https://example.com/products/mock-002",
        imageUrl="https://placehold.co/240x240?text=QuietWave+Sand",
        marketplace="Mock Catalog",
        basePrice=229.99,
        savingsAmount=40.0,
        currency="USD",
        isPrimeEligible=False,
        shippingIncluded=True,
        availability="InStock",
        merchantName="Mock Catalog",
        fulfilledBy="Merchant",
        condition="New",
        returnInfo="30-day returns",
        salesRank=31,
        reviewCount=26,
        effectivePrice=229.99,
        offerValueScore=72.0,
        trustScore=79.0,
        dataCompletenessScore=90.0,
    ),
    _mock_listing(
        asin="mock:003",
        parentAsin=None,
        variantDimension=None,
        title="Auralite StudioMax Wireless Headphones",
        brand="Auralite",
        detailPageUrl="https://example.com/products/mock-003",
        imageUrl="https://placehold.co/240x240?text=StudioMax",
        marketplace="Mock Catalog",
        basePrice=199.99,
        savingsAmount=55.0,
        currency="USD",
        isPrimeEligible=False,
        shippingIncluded=True,
        availability="InStock",
        merchantName="Mock Catalog",
        fulfilledBy="Merchant",
        condition="New",
        returnInfo="30-day returns",
        salesRank=27,
        reviewCount=88,
        effectivePrice=199.99,
        offerValueScore=81.0,
        trustScore=90.0,
        dataCompletenessScore=96.0,
    ),
    _mock_listing(
        asin="mock:004",
        parentAsin=None,
        variantDimension=None,
        title="SonicPeak Flex ANC Headphones",
        brand="SonicPeak",
        detailPageUrl="https://example.com/products/mock-004",
        imageUrl="https://placehold.co/240x240?text=Flex+ANC",
        marketplace="Mock Catalog",
        basePrice=179.99,
        savingsAmount=10.0,
        currency="USD",
        isPrimeEligible=False,
        shippingIncluded=False,
        availability="InStock",
        merchantName="Mock Catalog",
        fulfilledBy="Merchant",
        condition="New",
        returnInfo=None,
        salesRank=78,
        reviewCount=11,
        effectivePrice=179.99,
        offerValueScore=49.0,
        trustScore=55.0,
        dataCompletenessScore=86.0,
    ),
    _mock_listing(
        asin="mock:005",
        parentAsin=None,
        variantDimension=None,
        title="Nordline QuietWave ANC Headphones Refurbished",
        brand="Nordline",
        detailPageUrl="https://example.com/products/mock-005",
        imageUrl="https://placehold.co/240x240?text=Refurb",
        marketplace="Mock Catalog",
        basePrice=159.99,
        savingsAmount=0.0,
        currency="USD",
        isPrimeEligible=False,
        shippingIncluded=False,
        availability="OutOfStock",
        merchantName="Mock Catalog",
        fulfilledBy="Merchant",
        condition="Renewed",
        returnInfo=None,
        salesRank=110,
        reviewCount=3,
        effectivePrice=159.99,
        offerValueScore=28.0,
        trustScore=37.0,
        dataCompletenessScore=75.0,
    ),
]


class MockCatalogProvider:
    source = "mock"

    async def search_products(
        self, query: str, filters: SearchFilters | None = None
    ) -> CatalogProviderSearchResult:
        terms = [term for term in query.lower().split() if term]
        items: list[NormalizedListing] = []
        for item in MOCK_LISTINGS:
            haystack = " ".join(
                value
                for value in [item.title, item.brand or "", item.variant_dimension or ""]
                if value
            ).lower()
            if terms and not (all(term in haystack for term in terms) or query.lower() in haystack):
                continue
            items.append(item)
        return CatalogProviderSearchResult(
            items=_apply_filters(items[:10], filters),
            source="mock",
            notes=["Serving mock catalog data."],
        )

    async def get_products_by_asin(self, asins: list[str]) -> list[NormalizedListing]:
        wanted = set(asins)
        return [item for item in MOCK_LISTINGS if item.asin in wanted]

    async def get_variations_by_asin(self, parent_asin: str) -> list[NormalizedListing]:
        family = [item for item in MOCK_LISTINGS if item.parent_asin == parent_asin or item.asin == parent_asin]
        if not family:
            return []
        family_key = family[0].parent_asin or family[0].asin
        return [item for item in MOCK_LISTINGS if item.parent_asin == family_key or item.asin == family_key]


def create_catalog_provider(prefer_mock: bool = False) -> CatalogProvider:
    if prefer_mock or settings.catalog_provider_mode == "mock":
        return MockCatalogProvider()
    if settings.catalog_provider_mode not in {"auto", "live"}:
        return MockCatalogProvider()
    return FreePublicCatalogProvider()
