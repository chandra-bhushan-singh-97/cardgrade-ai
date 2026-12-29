from pathlib import Path
import os
import re
import cv2
import numpy as np

# EasyOCR loads its model lazily on the first inspection request.
# It runs on CPU for portability; the first run may download model weights.
_ocr_reader = None

_GRADING_COMPANIES = {
    "PSA": {"PSA", "P5A"},
    "BGS": {"BGS", "B6S", "8GS", "BECKETT"},
    "CGC": {"CGC", "C6C", "GCG"},
    "SGC": {"SGC", "5GC", "S6C", "5G C"},
}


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


def detect_slab_label(image: np.ndarray) -> np.ndarray | None:
    """Find and crop a likely grading label in the upper part of a slab image.

    This deliberately returns no crop when a plausible label rectangle cannot be
    found; a card edge alone should not be treated as a label.
    """
    if image is None or image.ndim < 2 or image.size == 0:
        return None
    height, width = image.shape[:2]
    if height < 40 or width < 40:
        return None
    roi_height = max(1, int(height * 0.62))
    roi = image[:roi_height, :]
    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY) if roi.ndim == 3 else roi
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(blurred, 35, 120)
    edges = cv2.dilate(edges, np.ones((3, 3), np.uint8), iterations=1)
    contours, _ = cv2.findContours(edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)

    candidates = []
    image_area = float(height * width)
    for contour in contours:
        perimeter = cv2.arcLength(contour, True)
        if perimeter <= 0:
            continue
        polygon = cv2.approxPolyDP(contour, 0.025 * perimeter, True)
        if len(polygon) != 4 or not cv2.isContourConvex(polygon):
            continue
        x, y, w, h = cv2.boundingRect(polygon)
        area = float(w * h)
        aspect = w / max(h, 1)
        if area < image_area * 0.012 or area > image_area * 0.48:
            continue
        if not 1.15 <= aspect <= 6.5 or y > height * 0.48:
            continue
        # Prefer larger rectangles near the slab top while avoiding the whole card.
        score = area / image_area - (y / max(height, 1)) * 0.08
        candidates.append((score, x, y, w, h))

    if not candidates:
        return None
    _, x, y, w, h = max(candidates, key=lambda item: item[0])
    pad_x, pad_y = max(3, int(w * 0.035)), max(3, int(h * 0.12))
    left, top = max(0, x - pad_x), max(0, y - pad_y)
    right, bottom = min(width, x + w + pad_x), min(height, y + h + pad_y)
    crop = image[top:bottom, left:right]
    return crop if crop.size else None


def preprocess_slab_label(crop: np.ndarray) -> np.ndarray:
    """Enlarge, equalize local contrast, and sharpen a detected label crop."""
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY) if crop.ndim == 3 else crop
    height, width = gray.shape[:2]
    scale = max(2.0, min(4.0, 1200.0 / max(width, 1)))
    enlarged = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    enhanced = cv2.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8)).apply(enlarged)
    blur = cv2.GaussianBlur(enhanced, (0, 0), 1.1)
    return cv2.addWeighted(enhanced, 1.65, blur, -0.65, 0)


def _canonical_grading_company(text: str) -> str | None:
    """Recognize exact names and a short list of common, unambiguous OCR slips."""
    tokens = re.findall(r"[A-Z0-9]+", text.upper())
    for company, aliases in _GRADING_COMPANIES.items():
        letters = r"[\s._-]*".join(re.escape(letter) for letter in company)
        separated_name = re.search(rf"(?<![A-Z0-9]){letters}(?![A-Z0-9])", text.upper())
        if separated_name or any(token in aliases for token in tokens):
            return company
    return None


def _certification_number(text: str) -> str | None:
    # Prefer a value explicitly adjacent to a certification label. Otherwise only
    # accept a long numeric run, avoiding ordinary grades and card numbers.
    labeled = re.search(r"\b(?:CERT(?:IFICATION)?|SERIAL)\s*(?:NO\.?|NUMBER|#|:)?\s*([0-9OQIl|]{6,14})\b", text, re.I)
    candidate = labeled.group(1) if labeled else None
    if candidate is None:
        match = re.search(r"(?<!\d)(\d{7,12})(?!\d)", text)
        candidate = match.group(1) if match else None
    if candidate is None:
        return None
    # Correct only frequent digit confusions inside an otherwise numeric cert.
    normalized = candidate.translate(str.maketrans({"O": "0", "Q": "0", "I": "1", "l": "1", "|": "1"}))
    return normalized if normalized.isdigit() else None


def _slab_result(text_blocks: list[dict], detected: bool) -> dict:
    original_text = " | ".join(block["text"] for block in text_blocks)
    confidence_values = [float(block["confidence"]) for block in text_blocks if isinstance(block.get("confidence"), (int, float))]
    return {
        "grading_company": _canonical_grading_company(original_text),
        "certification_number": _certification_number(original_text),
        "ocr_confidence": round(sum(confidence_values) / len(confidence_values), 3) if confidence_values else None,
        "detection_status": "detected" if detected else "not_detected",
        "original_text": original_text,
    }


def extract_slab_label(image: np.ndarray, reader=None) -> dict:
    """Detect a slab label and OCR its enhanced crop, returning conservative fields."""
    crop = detect_slab_label(image)
    if crop is None:
        return _slab_result([], False)
    reader = reader or _get_ocr_reader()
    processed = preprocess_slab_label(crop)
    try:
        results = reader.readtext(processed, detail=1, paragraph=False)
    except Exception:
        return _slab_result([], False)
    blocks = []
    for result in results:
        if len(result) < 3:
            continue
        text, confidence = str(result[1]).strip(), result[2]
        if text:
            blocks.append({"text": " ".join(text.split()), "confidence": round(float(confidence), 3)})
    return _slab_result(blocks, True)


def extract_ocr(image: np.ndarray, *, slabbed: bool = False) -> dict:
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

    output = {
        "full_text": " | ".join(item["text"] for item in blocks),
        "text_blocks": blocks,
        "text_detected": bool(blocks),
    }
    if slabbed:
        # Slab-specific processing is independent of legacy full-image OCR. If
        # detection or crop OCR fails, retain the legacy result and report fallback.
        try:
            slab_label = extract_slab_label(image, reader=reader)
        except Exception:
            slab_label = _slab_result([], False)
        if slab_label["detection_status"] != "detected":
            fallback = _slab_result(blocks, False)
            fallback["detection_status"] = "fallback_ocr" if fallback["grading_company"] or fallback["certification_number"] else "not_detected"
            slab_label = fallback
        output["slab_label"] = slab_label
    return output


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

    ocr_blocks = front_ocr.get("text_blocks", []) + back_ocr.get("text_blocks", [])
    def suggestion_confidence(value):
        if not value:
            return None
        normalized_value = re.sub(r"[^a-z0-9]", "", str(value).casefold())
        candidates = []
        for block in ocr_blocks:
            normalized_block = re.sub(r"[^a-z0-9]", "", str(block.get("text", "")).casefold())
            if normalized_value and normalized_value in normalized_block:
                candidates.append(float(block.get("confidence", 0)))
        return max(candidates) if candidates else None

    suggestion_confidences = {
        "card_name": suggestion_confidence(detected_name),
        "set_name": suggestion_confidence(set_candidate),
        "card_number": suggestion_confidence(number_match.group(1) if number_match else None),
    }

    slab_label = front_ocr.get("slab_label") or back_ocr.get("slab_label") or {}
    if mode == "slabbed" and slab_label.get("grading_company"):
        grading_company = slab_label["grading_company"]
    return {
        "method": "OCR text extraction and rule-based suggestions",
        "mode": mode,
        "suggested_card_name": detected_name,
        "suggested_year": int(year_match.group(1)) if year_match else None,
        "suggested_set_or_manufacturer": set_candidate,
        "suggested_card_number": number_match.group(1) if number_match else None,
        "suggestion_confidence": suggestion_confidences,
        "grading_company_text": (slab_label.get("grading_company") or grading_company) if mode == "slabbed" else None,
        "certification_number_text": (slab_label.get("certification_number") or (cert_match.group(1) if cert_match else None)) if mode == "slabbed" else None,
        "slab_label_detection_status": slab_label.get("detection_status", "not_detected") if mode == "slabbed" else None,
        "slab_label_ocr_confidence": slab_label.get("ocr_confidence") if mode == "slabbed" else None,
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
    min_width = int(os.getenv("CARD_QUALITY_MIN_WIDTH", "700"))
    min_height = int(os.getenv("CARD_QUALITY_MIN_HEIGHT", "700"))
    min_blur = float(os.getenv("CARD_QUALITY_MIN_BLUR", "60"))
    min_brightness = float(os.getenv("CARD_QUALITY_MIN_BRIGHTNESS", "45"))
    max_brightness = float(os.getenv("CARD_QUALITY_MAX_BRIGHTNESS", "225"))
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    blur_score = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    brightness = float(np.mean(gray))
    edges = cv2.Canny(gray, 60, 160)
    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    largest = max(contours, key=cv2.contourArea) if contours else None
    quad_found = False
    boundary_box = None
    card_cropped = False
    if largest is not None:
        peri = cv2.arcLength(largest, True)
        approx = cv2.approxPolyDP(largest, 0.02 * peri, True)
        quad_found = len(approx) == 4 and cv2.contourArea(largest) > (w * h * 0.15)
        x, y, box_w, box_h = cv2.boundingRect(largest)
        boundary_box = {"x": x, "y": y, "width": box_w, "height": box_h}
        edge_margin = float(os.getenv("CARD_QUALITY_EDGE_MARGIN_RATIO", "0.01"))
        card_cropped = (
            x <= w * edge_margin or y <= h * edge_margin
            or x + box_w >= w * (1 - edge_margin)
            or y + box_h >= h * (1 - edge_margin)
        )
    warnings = []
    if w < min_width or h < min_height:
        warnings.append("Low resolution: use a closer, higher-resolution capture.")
    if blur_score < min_blur:
        warnings.append("Image may be blurry; retake with the phone held steady.")
    if brightness < min_brightness:
        warnings.append("Image may be too dark.")
    if brightness > max_brightness:
        warnings.append("Image may be overexposed.")
    contrast = float(np.std(gray))
    if contrast < float(os.getenv("CARD_QUALITY_MIN_CONTRAST", "18")):
        warnings.append("Image has low contrast; avoid reflections and use even lighting.")
    if card_cropped:
        warnings.append("Card may be cropped by the image edge; include all four edges.")
    if not quad_found:
        warnings.append("Card boundary was not confidently detected; keep all four edges visible.")
    return {
        "width": w, "height": h, "blur_score": round(blur_score, 2),
        "mean_brightness": round(brightness, 2),
        "contrast_score": round(contrast, 2),
        "card_quad_detected": quad_found,
        "card_boundary_box": boundary_box,
        "card_cropped": card_cropped,
        "warnings": warnings,
        "capture_quality": "good" if not warnings else "retake_recommended"
    }
