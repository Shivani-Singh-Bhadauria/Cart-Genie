from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

AvailabilityStatus = Literal["InStock", "OutOfStock", "Unknown"]
FulfillmentChannel = Literal["Platform", "Merchant", "Unknown"]
ProviderSource = Literal["live", "mock"]


class SearchFilters(BaseModel):
    category: str | None = None
    min_price: float | None = None
    max_price: float | None = None


class SearchPayload(BaseModel):
    query: str
    filters: SearchFilters | None = None
    use_mock: bool = False


class ComparePayload(BaseModel):
    asins: list[str]
    include_variations: bool = False
    use_mock: bool = False


class RuntimeSettingsPayload(BaseModel):
    openai_api_key: str | None = None
    openai_model: str | None = None
    clear_openai_api_key: bool = False


class RuntimeSettingsResponse(BaseModel):
    live_fetch_requires_key: bool = False
    has_openai_api_key: bool = False
    openai_model: str
    key_source: Literal["none", "env", "session"]
    note: str


class NormalizedListing(BaseModel):
    asin: str
    parent_asin: str | None = Field(default=None, validation_alias="parentAsin", serialization_alias="parentAsin")
    variant_dimension: str | None = Field(default=None, validation_alias="variantDimension", serialization_alias="variantDimension")
    title: str
    brand: str | None = None
    detail_page_url: str = Field(validation_alias="detailPageUrl", serialization_alias="detailPageUrl")
    image_url: str | None = Field(default=None, validation_alias="imageUrl", serialization_alias="imageUrl")
    marketplace: str
    base_price: float | None = Field(default=None, validation_alias="basePrice", serialization_alias="basePrice")
    savings_amount: float | None = Field(default=None, validation_alias="savingsAmount", serialization_alias="savingsAmount")
    currency: str = "USD"
    is_prime_eligible: bool = Field(default=False, validation_alias="isPrimeEligible", serialization_alias="isPrimeEligible")
    shipping_included: bool | None = Field(default=None, validation_alias="shippingIncluded", serialization_alias="shippingIncluded")
    availability: AvailabilityStatus = "Unknown"
    merchant_name: str | None = Field(default=None, validation_alias="merchantName", serialization_alias="merchantName")
    fulfilled_by: FulfillmentChannel = Field(default="Unknown", validation_alias="fulfilledBy", serialization_alias="fulfilledBy")
    condition: str | None = None
    return_info: str | None = Field(default=None, validation_alias="returnInfo", serialization_alias="returnInfo")
    sales_rank: int | None = Field(default=None, validation_alias="salesRank", serialization_alias="salesRank")
    review_count: int | None = Field(default=None, validation_alias="reviewCount", serialization_alias="reviewCount")
    effective_price: float | None = Field(default=None, validation_alias="effectivePrice", serialization_alias="effectivePrice")
    offer_value_score: float = Field(default=0.0, validation_alias="offerValueScore", serialization_alias="offerValueScore")
    trust_score: float = Field(default=0.0, validation_alias="trustScore", serialization_alias="trustScore")
    data_completeness_score: float = Field(
        default=0.0,
        validation_alias="dataCompletenessScore",
        serialization_alias="dataCompletenessScore",
    )
    raw: Any = None

    model_config = ConfigDict(populate_by_name=True)


class CatalogProviderSearchResult(BaseModel):
    items: list[NormalizedListing]
    source: ProviderSource
    notes: list[str]


class ListingScores(BaseModel):
    price: float
    offers: float
    trust: float
    composite_overall: float = Field(validation_alias="compositeOverall", serialization_alias="compositeOverall")
    composite_best_price: float = Field(validation_alias="compositeBestPrice", serialization_alias="compositeBestPrice")

    model_config = ConfigDict(populate_by_name=True)


class ListingBreakdown(BaseModel):
    asin: str
    title: str
    scores: ListingScores
    eligible_for_best_price: bool = Field(validation_alias="eligibleForBestPrice", serialization_alias="eligibleForBestPrice")
    disqualified_reasons: list[str] = Field(validation_alias="disqualifiedReasons", serialization_alias="disqualifiedReasons")
    reasons: list[str]

    model_config = ConfigDict(populate_by_name=True)


class RecommendationOutput(BaseModel):
    label: Literal["Best Overall", "Best Price"]
    asin: str
    title: str
    rationale: str
    tradeoff: str
    price_snapshot: str = Field(validation_alias="priceSnapshot", serialization_alias="priceSnapshot")
    score: float
    supporting_factors: list[str] = Field(validation_alias="supportingFactors", serialization_alias="supportingFactors")

    model_config = ConfigDict(populate_by_name=True)


class ComparisonResult(BaseModel):
    id: str
    created_at: datetime = Field(validation_alias="createdAt", serialization_alias="createdAt")
    source: ProviderSource
    notes: list[str]
    listings: list[NormalizedListing]
    breakdowns: list[ListingBreakdown]
    winners: dict[str, RecommendationOutput]
    explanation_source: Literal["llm", "fallback"] = Field(
        validation_alias="explanationSource",
        serialization_alias="explanationSource",
    )

    model_config = ConfigDict(populate_by_name=True)
