"""Evidence-based image quality, marketplace, and card risk assessment."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from difflib import SequenceMatcher
from statistics import median
from typing import Any

import cv2
import numpy as np

from app.reference_search.ebay_client import EbayAPIError, EbayConfigurationError
from app.reference_search.marketplace import EbayMarketplaceProvider


@dataclass(frozen=True)
class QualityThresholds:
    min_width: int = 700
    min_height: int = 700
    min_blur_score: float = 60.0
    min_brightness: float = 45.0
    max_brightness: float = 225.0
    min_contrast: float = 18.0
    edge_margin_ratio: float = 0.01

    @classmethod
    def from_env(cls) -> "QualityThresholds":
        return cls(
            min_width=int(os.getenv("CARD_QUALITY_MIN_WIDTH", "700")),
            min_height=int(os.getenv("CARD_QUALITY_MIN_HEIGHT", "700")),
            min_blur_score=float(os.getenv("CARD_QUALITY_MIN_BLUR", "60")),
            min_brightness=float(os.getenv("CARD_QUALITY_MIN_BRIGHTNESS", "45")),
            max_brightness=float(os.getenv("CARD_QUALITY_MAX_BRIGHTNESS", "225")),
            min_contrast=float(os.getenv("CARD_QUALITY_MIN_CONTRAST", "18")),
            edge_margin_ratio=float(os.getenv("CARD_QUALITY_EDGE_MARGIN_RATIO", "0.01")),
        )


def assess_image_quality(front: dict, back: dict, *, front_ocr: dict | None = None,
                         back_ocr: dict | None = None,
                         thresholds: QualityThresholds | None = None) -> dict:
    """Summarize capture quality independently from authenticity risk."""
    limits = thresholds or QualityThresholds.from_env()
    reasons: list[dict[str, str]] = []
    for side, quality in (("front", front), ("back", back)):
        label = side.capitalize()
        width, height = quality.get("width", 0), quality.get("height", 0)
        if width < limits.min_width or height < limits.min_height:
            reasons.append({"code": "low_resolution", "message": f"{label} image resolution is low; move closer and capture at full resolution."})
        if quality.get("blur_score", 0) < limits.min_blur_score:
            reasons.append({"code": "blur", "message": f"{label} image may be blurry; hold the camera steady and refocus."})
        brightness = quality.get("mean_brightness")
        if brightness is not None and brightness < limits.min_brightness:
            reasons.append({"code": "too_dark", "message": f"{label} image is too dark; use even, brighter lighting."})
        elif brightness is not None and brightness > limits.max_brightness:
            reasons.append({"code": "overexposed", "message": f"{label} image is overexposed; reduce glare or direct light."})
        contrast = quality.get("contrast_score")
        if contrast is not None and contrast < limits.min_contrast:
            reasons.append({"code": "low_contrast", "message": f"{label} image has low contrast; use even lighting and avoid reflections."})
        if quality.get("card_cropped"):
            reasons.append({"code": "cropped", "message": f"The {side} card appears cut off by the image edge; include all four card edges."})
        elif not quality.get("card_quad_detected", False):
            reasons.append({"code": "boundary_not_detected", "message": f"The {side} card boundary was not detected; place the full card against a simple background."})
        if (side == "front" and front_ocr is not None and not front_ocr.get("text_detected")) or (
            side == "back" and back_ocr is not None and not back_ocr.get("text_detected")
        ):
            reasons.append({"code": "unreadable", "message": f"Text on the {side} image could not be read; retake with sharper focus and less glare."})

    recapture = bool(reasons)
    return {
        "status": "RECAPTURE_REQUIRED" if recapture else "ACCEPTABLE",
        "confidence": "high" if recapture else "medium",
        "reasons": reasons,
        "suggestions": list(dict.fromkeys(item["message"] for item in reasons)),
        "thresholds": {
            "min_width": limits.min_width, "min_height": limits.min_height,
            "min_blur_score": limits.min_blur_score, "min_brightness": limits.min_brightness,
            "max_brightness": limits.max_brightness, "min_contrast": limits.min_contrast,
        },
        "note": "Image quality is evaluated separately and is not evidence that a card is counterfeit.",
    }


def _normalise_text(value: str | None) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", (value or "").casefold()))


def _title_similarity(title: str, query: str) -> float:
    left, right = _normalise_text(title), _normalise_text(query)
    if not left or not right:
        return 0.0
    a, b = set(left.split()), set(right.split())
    overlap = len(a & b) / max(len(a | b), 1)
    return round(max(overlap, SequenceMatcher(None, left, right).ratio() * 0.7), 3)


def _image_similarity(upload_bytes: bytes, listing_bytes: bytes) -> float | None:
    uploaded = cv2.imdecode(np.frombuffer(upload_bytes, dtype=np.uint8), cv2.IMREAD_COLOR)
    listed = cv2.imdecode(np.frombuffer(listing_bytes, dtype=np.uint8), cv2.IMREAD_COLOR)
    if uploaded is None or listed is None:
        return None
    # A coarse HSV histogram is a weak visual signal, not identity verification.
    uploaded = cv2.resize(uploaded, (160, 220))
    listed = cv2.resize(listed, (160, 220))
    h1 = cv2.calcHist([uploaded], [0, 1], None, [24, 24], [0, 180, 0, 256])
    h2 = cv2.calcHist([listed], [0, 1], None, [24, 24], [0, 180, 0, 256])
    cv2.normalize(h1, h1, alpha=1, norm_type=cv2.NORM_L1)
    cv2.normalize(h2, h2, alpha=1, norm_type=cv2.NORM_L1)
    distance = cv2.compareHist(h1, h2, cv2.HISTCMP_BHATTACHARYYA)
    return round(max(0.0, 1.0 - float(distance)), 3)


def assess_marketplace(identification: dict, *, card_name: str | None = None,
                       set_name: str | None = None, card_number: str | None = None,
                       front_image_bytes: bytes | None = None,
                       client_factory=EbayMarketplaceProvider) -> dict:
    """Search official eBay Browse endpoints; absence/failure never blocks inspection."""
    name = card_name or identification.get("suggested_card_name")
    set_value = set_name or identification.get("suggested_set_or_manufacturer")
    number = card_number or identification.get("suggested_card_number")
    pieces = [str(value).strip() for value in (name, set_value, number) if value and str(value).strip()]
    query = " ".join(pieces)
    if not query:
        return {"status": "pending", "reason": "No usable card name or metadata is available for marketplace search.", "listings": [], "findings": []}
    try:
        with client_factory() as client:
            listings = client.search_keyword(query, limit=20)
            if front_image_bytes:
                try:
                    image_matches = client.search_image(front_image_bytes, content_type="image/jpeg", limit=10)
                    known = {item.get("item_id") for item in listings}
                    listings.extend(item for item in image_matches if item.get("item_id") not in known)
                except EbayAPIError:
                    pass
            listings = listings[:12]
            enriched = []
            for listing_index, listing in enumerate(listings):
                title_score = _title_similarity(listing.get("title", ""), query)
                detail: dict[str, Any] = {}
                item_id = listing.get("item_id")
                if item_id and listing_index < 5 and hasattr(client, "get_item"):
                    try:
                        detail = client.get_item(item_id)
                    except EbayAPIError:
                        detail = {}
                image_bytes = None
                image_url = detail.get("image_url") or listing.get("image_url")
                if image_url and front_image_bytes and hasattr(client, "fetch_listing_image"):
                    try:
                        image_bytes = client.fetch_listing_image(image_url)
                    except EbayAPIError:
                        pass
                image_score = _image_similarity(front_image_bytes, image_bytes) if front_image_bytes and image_bytes else None
                description = detail.get("description") or ""
                description_similarity = _title_similarity(description[:4000], query) if description else None
                image_consistent = None if image_score is None else image_score >= 0.82
                description_consistent = None if description_similarity is None else description_similarity >= 0.25
                enriched.append({
                    "title": listing.get("title"), "item_id": item_id, "url": listing.get("url"),
                    "image_url": image_url, "price": listing.get("price"), "currency": listing.get("currency"),
                    "condition": listing.get("condition"), "title_similarity": title_score,
                    "image_similarity": image_score, "description_similarity": description_similarity,
                    "image_consistent": image_consistent, "description_consistent": description_consistent,
                    "reference_quality": "moderate_unverified" if title_score >= 0.75 and image_consistent else "limited",
                    "seller_feedback_percentage": detail.get("seller_feedback_percentage", listing.get("seller_feedback_percentage")),
                    "seller_feedback_score": detail.get("seller_feedback_score", listing.get("seller_feedback_score")),
                })
    except EbayConfigurationError as exc:
        return {"status": "unavailable", "reason": str(exc), "query": query, "listings": [], "findings": []}
    except Exception as exc:
        return {"status": "unavailable", "reason": f"Marketplace lookup could not be completed ({type(exc).__name__}).", "query": query, "listings": [], "findings": []}

    if not enriched:
        return {"status": "no_results", "reason": "No eBay reference listings were returned for this query.", "query": query, "listings": [], "findings": [], "note": "No result is not evidence of counterfeit status."}
    comparable = [item for item in enriched if item.get("price") is not None and (item.get("title_similarity") or 0) >= 0.18]
    prices_by_currency: dict[str, list[float]] = {}
    for item in comparable:
        try:
            prices_by_currency.setdefault(item.get("currency") or "unknown", []).append(float(item["price"]))
        except (TypeError, ValueError):
            pass
    medians_by_currency = {currency: median(prices) for currency, prices in prices_by_currency.items() if len(prices) >= 3}
    findings = []
    for item in enriched:
        item["price_outlier"] = False
        median_price = medians_by_currency.get(item.get("currency") or "unknown")
        if median_price and median_price > 0 and item.get("price") is not None:
            try:
                price = float(item["price"])
                item["price_outlier"] = price > median_price * 3 or price < median_price / 3
            except (TypeError, ValueError):
                pass
        if item["price_outlier"]:
            findings.append({"type": "unusual_price", "item_id": item.get("item_id"), "message": "Listing price differs substantially from the median of this small comparable set."})
    return {
        "status": "available", "query": query, "result_count": len(enriched),
        "comparable_price_medians": {currency: round(value, 2) for currency, value in medians_by_currency.items()},
        "listings": enriched, "findings": findings,
        "note": "Marketplace listings, image similarity, descriptions, and seller feedback are reference signals only; none prove authenticity.",
    }


def assess_card_risk(image_quality: dict, identification: dict, marketplace: dict,
                     *, card_name: str | None = None, set_name: str | None = None,
                     card_number: str | None = None, ocr_confidence: float | None = None) -> dict:
    """Return conservative status, score only where the evidence supports one."""
    evidence: list[dict[str, Any]] = []
    inconsistencies: list[dict[str, Any]] = []
    recommendations: list[str] = []
    if image_quality.get("status") == "RECAPTURE_REQUIRED":
        return {
            "status": "RECAPTURE_REQUIRED", "risk_score": None, "confidence_level": "not_assessed",
            "risk_score_basis": None,
            "image_quality": image_quality, "evidence": [], "inconsistencies": [],
            "marketplace_findings": marketplace, "recommended_next_steps": image_quality.get("suggestions", []),
            "explanation": "Image quality is not sufficient for a useful risk assessment. Retake the requested images; no authenticity conclusion was made.",
        }

    comparisons = [
        ("card_name", card_name, identification.get("suggested_card_name")),
        ("set_name", set_name, identification.get("suggested_set_or_manufacturer")),
        ("card_number", card_number, identification.get("suggested_card_number")),
    ]
    reliable_mismatches = []
    for field, provided, observed in comparisons:
        if not provided or not observed:
            continue
        similarity = SequenceMatcher(None, _normalise_text(str(provided)), _normalise_text(str(observed))).ratio()
        if similarity < 0.55:
            mismatch = {"field": field, "provided": str(provided), "observed": str(observed), "source": "user metadata compared with OCR suggestion"}
            inconsistencies.append(mismatch)
            field_confidences = identification.get("suggestion_confidence")
            candidate_confidence = field_confidences.get(field) if isinstance(field_confidences, dict) else ocr_confidence
            if candidate_confidence is not None and candidate_confidence >= 0.9:
                reliable_mismatches.append(mismatch)
    for mismatch in reliable_mismatches:
        evidence.append({"type": "high_confidence_metadata_conflict", **mismatch})

    listings = marketplace.get("listings", []) if marketplace.get("status") == "available" else []
    strong_matches = [item for item in listings if (item.get("title_similarity") or 0) >= 0.75 and
                      item.get("image_similarity") is not None and item["image_similarity"] >= 0.82]
    if len(strong_matches) >= 2:
        evidence.append({"type": "multiple_reference_matches", "count": len(strong_matches),
                         "message": "Multiple listings have similar metadata and coarse image appearance."})
    if reliable_mismatches and len(reliable_mismatches) >= 2:
        status, score, confidence = "HIGH_RISK", 78, "medium"
        recommendations.append("Pause and have the card details and images reviewed by an experienced card specialist.")
        explanation = "Multiple high-confidence OCR suggestions conflict with the supplied card details. This is a review signal, not an authenticity verdict."
    elif len(strong_matches) >= 2 and not inconsistencies:
        status, score, confidence = "REFERENCE_CONSISTENT", None, "medium"
        recommendations.append("Treat the references as comparison material and continue with an expert review if authenticity matters.")
        explanation = "Several marketplace references are consistent with the supplied metadata and broad image appearance. This does not establish authenticity."
    else:
        status, score, confidence = "NEEDS_REVIEW", None, "low"
        if inconsistencies:
            recommendations.append("Review the listed OCR and metadata differences against the physical card.")
        if marketplace.get("status") in {"unavailable", "pending", "no_results"}:
            recommendations.append("Marketplace evidence is unavailable or inconclusive; continue with manual review.")
        if not recommendations:
            recommendations.append("Review the images and identification suggestions; seek an expert opinion for a purchase decision.")
        explanation = "The available evidence is insufficient for a meaningful numerical risk score or a reference-consistent finding."
    return {
        "status": status, "risk_score": score, "confidence_level": confidence,
        "risk_score_basis": "Rule-based screening score; not a probability." if score is not None else None,
        "image_quality": image_quality, "evidence": evidence,
        "inconsistencies": inconsistencies, "marketplace_findings": marketplace,
        "recommended_next_steps": recommendations, "explanation": explanation,
        "authenticity_note": "This is evidence-based risk screening. It does not authenticate a physical card or grading slab.",
    }
