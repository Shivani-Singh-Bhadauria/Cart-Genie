from __future__ import annotations

import json
from typing import Any

import httpx

from backend.config import settings
from backend.decision.scoring import RankedComparison


def _extract_output_text(payload: dict[str, Any]) -> str | None:
    if isinstance(payload.get("output_text"), str) and payload["output_text"].strip():
        return payload["output_text"]
    collected: list[str] = []
    for item in payload.get("output", []):
        for content in item.get("content", []):
            if content.get("type") == "output_text" and isinstance(content.get("text"), str):
                collected.append(content["text"])
    text = "".join(collected).strip()
    return text or None


def _fallback_payload(comparison: RankedComparison) -> dict[str, Any]:
    best_overall = comparison.best_overall.listing
    best_price = comparison.best_price.listing
    return {
        "bestOverallAsin": best_overall.asin,
        "bestOverallReason": f"{best_overall.title} wins Best Overall because it balances price, offer quality, and trust more cleanly than the other listings.",
        "bestPriceAsin": best_price.asin,
        "bestPriceReason": f"{best_price.title} wins Best Price because it is the lowest-cost option that still clears the trust and availability guardrails.",
        "tradeoffs": [
            f"{best_overall.title} is the safer all-around choice.",
            f"{best_price.title} is the sharper cost-focused pick.",
        ],
    }


def _structured_facts(comparison: RankedComparison) -> dict[str, Any]:
    return {
        "listings": [
            {
                "asin": entry.listing.asin,
                "title": entry.listing.title,
                "price": entry.listing.effective_price,
                "currency": entry.listing.currency,
                "priceScore": entry.price.score,
                "offersScore": entry.offers.score,
                "trustScore": entry.trust.score,
                "compositeOverall": entry.composite_overall,
                "compositeBestPrice": entry.composite_best_price,
                "availability": entry.listing.availability,
                "isPrimeEligible": entry.listing.is_prime_eligible,
                "fulfilledBy": entry.listing.fulfilled_by,
            }
            for entry in comparison.entries
        ],
        "winners": {
            "bestOverallAsin": comparison.best_overall.listing.asin,
            "bestPriceAsin": comparison.best_price.listing.asin,
        },
    }


async def explain_comparison(
    comparison: RankedComparison,
    openai_api_key: str = "",
    openai_model: str = "",
) -> dict[str, Any]:
    fallback = _fallback_payload(comparison)
    effective_key = openai_api_key.strip() or settings.openai_api_key
    effective_model = openai_model.strip() or settings.openai_model
    if not effective_key:
        return {
            "source": "fallback",
            "bestOverall": {
                "rationale": fallback["bestOverallReason"],
                "tradeoff": fallback["tradeoffs"][0],
            },
            "bestPrice": {
                "rationale": fallback["bestPriceReason"],
                "tradeoff": fallback["tradeoffs"][1],
            },
        }

    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            response = await client.post(
                "https://api.openai.com/v1/responses",
                headers={
                    "Authorization": f"Bearer {effective_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": effective_model,
                    "store": False,
                    "instructions": "Explain deterministic e-commerce rankings. Use only provided facts. Never change winners and never invent missing data.",
                    "input": [
                        {
                            "role": "user",
                            "content": [
                                {"type": "input_text", "text": json.dumps(_structured_facts(comparison))}
                            ],
                        }
                    ],
                    "text": {
                        "format": {
                            "type": "json_schema",
                            "name": "comparison_explanation",
                            "strict": True,
                            "schema": {
                                "type": "object",
                                "additionalProperties": False,
                                "properties": {
                                    "bestOverallAsin": {"type": "string"},
                                    "bestOverallReason": {"type": "string"},
                                    "bestPriceAsin": {"type": "string"},
                                    "bestPriceReason": {"type": "string"},
                                    "tradeoffs": {
                                        "type": "array",
                                        "items": {"type": "string"},
                                        "minItems": 2,
                                        "maxItems": 3,
                                    },
                                },
                                "required": [
                                    "bestOverallAsin",
                                    "bestOverallReason",
                                    "bestPriceAsin",
                                    "bestPriceReason",
                                    "tradeoffs",
                                ],
                            },
                        }
                    },
                },
            )
            response.raise_for_status()
            payload = response.json()
            text = _extract_output_text(payload)
            if not text:
                raise RuntimeError("No explanation payload returned.")
            data = json.loads(text)
            if (
                data["bestOverallAsin"] != comparison.best_overall.listing.asin
                or data["bestPriceAsin"] != comparison.best_price.listing.asin
            ):
                raise RuntimeError("Explanation winners do not match deterministic ranking.")
            return {
                "source": "llm",
                "bestOverall": {
                    "rationale": data["bestOverallReason"],
                    "tradeoff": data["tradeoffs"][0],
                },
                "bestPrice": {
                    "rationale": data["bestPriceReason"],
                    "tradeoff": data["tradeoffs"][1] if len(data["tradeoffs"]) > 1 else data["tradeoffs"][0],
                },
            }
    except Exception:
        return {
            "source": "fallback",
            "bestOverall": {
                "rationale": fallback["bestOverallReason"],
                "tradeoff": fallback["tradeoffs"][0],
            },
            "bestPrice": {
                "rationale": fallback["bestPriceReason"],
                "tradeoff": fallback["tradeoffs"][1],
            },
        }
