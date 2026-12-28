from pathlib import Path
import re
import cv2
import numpy as np

# EasyOCR loads its model lazily on the first inspection request.
# It runs on CPU for portability; the first run may download model weights.
_ocr_reader = None


def _get_ocr_reader():
    global _ocr_reader
    if _ocr_reader is None:
        try:
            import easyocr
        except ImportError as exc:
            raise RuntimeError(
                "OCR dependency is missing. Install it with: pip install easyocr"
            ) from exc
        _ocr_reader = easyocr.Reader(["en"], gpu=False, verbose=False)
    return _ocr_reader


def extract_ocr(image: np.ndarray) -> dict:
    """Extract visible text. OCR is evidence for identification, not authentication."""
    reader = _get_ocr_reader()
    h, w = image.shape[:2]

    # Run OCR on the full image and an enlarged top region to help read slab labels.
    enlarged = cv2.resize(image, None, fx=1.5, fy=1.5, interpolation=cv2.INTER_CUBIC)
    results = reader.readtext(enlarged, detail=1, paragraph=False)

    top_h = max(1, int(h * 0.38))
    top = cv2.resize(image[:top_h, :], None, fx=2.0, fy=2.0,
                     interpolation=cv2.INTER_CUBIC)
    top_results = reader.readtext(top, detail=1, paragraph=False)

    blocks = []
    seen = set()
    for box, text, confidence in results + top_results:
        clean = " ".join(str(text).split()).strip()
        key = clean.casefold()
        if not clean or key in seen:
            continue
        seen.add(key)
        blocks.append({
            "text": clean,
            "confidence": round(float(confidence), 3)
        })

    return {
        "full_text": " | ".join(item["text"] for item in blocks),
        "text_blocks": blocks,
        "text_detected": bool(blocks)
    }


def identify_card(front_ocr: dict, back_ocr: dict, mode: str) -> dict:
    """Create conservative text-based suggestions; never claims authenticity."""
    front_text = front_ocr.get("full_text", "")
    back_text = back_ocr.get("full_text", "")
    combined = f"{front_text} {back_text}"
    upper = combined.upper()

    year_match = re.search(r"\b(19[5-9]\d|20[0-2]\d)\b", combined)
    number_match = re.search(r"(?:#|NO\.?|CARD\s*)\s*([A-Z0-9]{1,8})\b", upper)
    cert_match = re.search(r"\b(\d{7,12})\b", combined)

    grading_company = None
    for name in ("PSA", "BGS", "BECKETT", "CGC", "SGC"):
        if re.search(rf"\b{re.escape(name)}\b", upper):
            grading_company = name
            break

    # Surface text candidates are suggestions only. OCR often reads names imperfectly.
    common_terms = [
        "CHARLES BARKLEY", "MICHAEL JORDAN", "KOBE BRYANT",
        "LEBRON JAMES", "WAYNE GRETZKY", "PICKACHU", "CHARIZARD"
    ]
    detected_name = next(
        (name.title() for name in common_terms if name in upper),
        None
    )

    set_candidate = None
    if "FLEER" in upper:
        set_candidate = "Fleer"
    elif "TOPPS" in upper:
        set_candidate = "Topps"
    elif "PANINI" in upper:
        set_candidate = "Panini"
    elif "UPPER DECK" in upper:
        set_candidate = "Upper Deck"
    elif "POKEMON" in upper or "POKÉMON" in upper:
        set_candidate = "Pokémon"

    return {
        "method": "OCR text extraction and rule-based suggestions",
        "mode": mode,
        "suggested_card_name": detected_name,
        "suggested_year": int(year_match.group(1)) if year_match else None,
        "suggested_set_or_manufacturer": set_candidate,
        "suggested_card_number": number_match.group(1) if number_match else None,
        "grading_company_text": grading_company if mode == "slabbed" else None,
        "certification_number_text": cert_match.group(1) if mode == "slabbed" and cert_match else None,
        "front_text": front_text,
        "back_text": back_text,
        "identification_status": (
            "suggestions_found" if any([detected_name, year_match, set_candidate, number_match])
            else "manual_identification_needed"
        ),
        "limitations": [
            "OCR suggestions can be incorrect and must be reviewed.",
            "Text recognition does not verify the physical card, grading label or certification.",
            "No verified-reference image matching or counterfeit classifier is enabled."
        ]
    }


def inspect_image(path: str) -> dict:
    """Capture-quality checks. This does NOT detect counterfeits."""
    image = cv2.imread(str(path))
    if image is None:
        raise ValueError("Image could not be decoded")
    h, w = image.shape[:2]
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    blur_score = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    brightness = float(np.mean(gray))
    edges = cv2.Canny(gray, 60, 160)
    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    largest = max(contours, key=cv2.contourArea) if contours else None
    quad_found = False
    if largest is not None:
        peri = cv2.arcLength(largest, True)
        approx = cv2.approxPolyDP(largest, 0.02 * peri, True)
        quad_found = len(approx) == 4 and cv2.contourArea(largest) > (w * h * 0.15)
    warnings = []
    if min(w, h) < 700:
        warnings.append("Low resolution: use a closer, higher-resolution capture.")
    if blur_score < 60:
        warnings.append("Image may be blurry; retake with the phone held steady.")
    if brightness < 45:
        warnings.append("Image may be too dark.")
    if brightness > 225:
        warnings.append("Image may be overexposed.")
    if not quad_found:
        warnings.append("Card boundary was not confidently detected; keep all four edges visible.")
    return {
        "width": w, "height": h, "blur_score": round(blur_score, 2),
        "mean_brightness": round(brightness, 2),
        "card_quad_detected": quad_found,
        "warnings": warnings,
        "capture_quality": "good" if not warnings else "retake_recommended"
    }
