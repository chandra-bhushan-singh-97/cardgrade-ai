import cv2
import numpy as np

from app.risk_assessment import (
    QualityThresholds,
    assess_card_risk,
    assess_image_quality,
    assess_marketplace,
)


def _quality(status="ACCEPTABLE"):
    return {"status": status, "confidence": "medium", "reasons": [], "suggestions": []}


def test_quality_reports_reasons_and_recapture_without_authenticity_claim():
    image = {"width": 500, "height": 900, "blur_score": 20, "mean_brightness": 30,
             "contrast_score": 10, "card_quad_detected": False, "card_cropped": True}
    result = assess_image_quality(image, image, thresholds=QualityThresholds())
    assert result["status"] == "RECAPTURE_REQUIRED"
    assert {reason["code"] for reason in result["reasons"]} >= {
        "low_resolution", "blur", "too_dark", "low_contrast", "cropped"
    }
    assert "counterfeit" in result["note"]


def test_recap_required_keeps_authenticity_risk_unassessed():
    result = assess_card_risk(_quality("RECAPTURE_REQUIRED"), {}, {"status": "pending"})
    assert result["status"] == "RECAPTURE_REQUIRED"
    assert result["risk_score"] is None
    assert result["confidence_level"] == "not_assessed"


def test_needs_review_has_no_score_when_evidence_is_insufficient():
    result = assess_card_risk(_quality(), {}, {"status": "unavailable", "listings": []})
    assert result["status"] == "NEEDS_REVIEW"
    assert result["risk_score"] is None
    assert any("Marketplace" in step for step in result["recommended_next_steps"])


def test_reference_consistent_requires_multiple_metadata_and_image_matches():
    marketplace = {"status": "available", "listings": [
        {"title_similarity": 0.9, "image_similarity": 0.9},
        {"title_similarity": 0.85, "image_similarity": 0.86},
    ]}
    result = assess_card_risk(_quality(), {}, marketplace)
    assert result["status"] == "REFERENCE_CONSISTENT"
    assert result["risk_score"] is None
    assert "does not establish authenticity" in result["explanation"]


def test_high_risk_requires_multiple_high_confidence_metadata_conflicts():
    identification = {"suggested_card_name": "Michael Jordan", "suggested_set_or_manufacturer": "Fleer"}
    result = assess_card_risk(
        _quality(), identification, {"status": "no_results", "listings": []},
        card_name="Kobe Bryant", set_name="Topps", ocr_confidence=0.96,
    )
    assert result["status"] == "HIGH_RISK"
    assert result["risk_score"] is not None
    assert len(result["inconsistencies"]) == 2
    assert "not an authenticity verdict" in result["explanation"]


def test_one_mismatch_does_not_escalate_to_high_risk():
    result = assess_card_risk(
        _quality(), {"suggested_card_number": "85"}, {"status": "unavailable", "listings": []},
        card_number="86", ocr_confidence=0.99,
    )
    assert result["status"] == "NEEDS_REVIEW"
    assert result["risk_score"] is None


def test_marketplace_missing_credentials_is_non_blocking(monkeypatch):
    monkeypatch.delenv("EBAY_CLIENT_ID", raising=False)
    monkeypatch.delenv("EBAY_CLIENT_SECRET", raising=False)
    result = assess_marketplace({"suggested_card_name": "Michael Jordan"})
    assert result["status"] == "unavailable"
    assert "EBAY_CLIENT_ID" in result["reason"]


def test_marketplace_waits_when_there_is_no_search_query():
    result = assess_marketplace({})
    assert result["status"] == "pending"
    assert result["listings"] == []


def test_marketplace_reports_listing_evidence_without_authenticity_claim():
    image = np.full((120, 90, 3), 160, dtype=np.uint8)
    image_bytes = cv2.imencode(".jpg", image)[1].tobytes()

    class FakeProvider:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def search_keyword(self, query, limit=20):
            return [{"title": "Michael Jordan 1988 Fleer #57", "item_id": "one", "url": "https://example.test/item",
                     "image_url": "https://i.ebayimg.com/image.jpg", "price": "100", "currency": "USD",
                     "seller_feedback_percentage": "99.8", "seller_feedback_score": 1200}]

        def search_image(self, image, content_type="image/jpeg", limit=10):
            return []

        def get_item(self, item_id):
            return {"description": "1988 Fleer Michael Jordan card number 57", "image_url": "https://i.ebayimg.com/image.jpg"}

        def fetch_listing_image(self, image_url):
            return image_bytes

    result = assess_marketplace(
        {"suggested_card_name": "Michael Jordan"}, set_name="1988 Fleer", card_number="57",
        front_image_bytes=image_bytes, client_factory=FakeProvider,
    )
    listing = result["listings"][0]
    assert result["status"] == "available"
    assert listing["seller_feedback_score"] == 1200
    assert listing["image_consistent"] is True
    assert listing["description_similarity"] is not None
    assert "none prove authenticity" in result["note"]
