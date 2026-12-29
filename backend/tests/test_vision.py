import numpy as np

from app import vision


class FakeReader:
    def __init__(self, results):
        self.results = results
        self.images = []

    def readtext(self, image, detail=1, paragraph=False):
        self.images.append(image)
        return self.results


def _slab_image():
    image = np.zeros((900, 600, 3), dtype=np.uint8)
    # A bright, framed label in the upper part of a slab.
    image[70:230, 90:510] = 245
    image[70:230, 90:510] = 245
    import cv2
    cv2.rectangle(image, (90, 70), (510, 230), (20, 20, 20), 5)
    return image


def test_slab_label_rectangle_is_detected_and_preprocessed():
    crop = vision.detect_slab_label(_slab_image())
    assert crop is not None
    enhanced = vision.preprocess_slab_label(crop)
    assert enhanced.ndim == 2
    assert enhanced.shape[1] > crop.shape[1]


def test_slab_label_ocr_extracts_company_cert_and_confidence():
    reader = FakeReader([([0, 0, 1, 1], "P5A CERT NO 12345678", 0.91)])
    result = vision.extract_slab_label(_slab_image(), reader=reader)
    assert result["grading_company"] == "PSA"
    assert result["certification_number"] == "12345678"
    assert result["ocr_confidence"] == 0.91
    assert result["detection_status"] == "detected"
    assert result["original_text"] == "P5A CERT NO 12345678"
    assert len(reader.images) == 1


def test_label_detection_failure_falls_back_to_existing_ocr(monkeypatch):
    reader = FakeReader([([0, 0, 1, 1], "SGC certification 7654321", 0.8)])
    monkeypatch.setattr(vision, "_get_ocr_reader", lambda: reader)
    monkeypatch.setattr(vision, "detect_slab_label", lambda image: None)
    result = vision.extract_ocr(np.zeros((200, 200, 3), dtype=np.uint8), slabbed=True)
    assert result["text_detected"] is True
    assert result["slab_label"]["grading_company"] == "SGC"
    assert result["slab_label"]["certification_number"] == "7654321"
    assert result["slab_label"]["detection_status"] == "fallback_ocr"


def test_raw_ocr_keeps_existing_output_shape(monkeypatch):
    reader = FakeReader([([0, 0, 1, 1], "Card text", 0.8)])
    monkeypatch.setattr(vision, "_get_ocr_reader", lambda: reader)
    result = vision.extract_ocr(np.zeros((200, 200, 3), dtype=np.uint8))
    assert set(result) == {"full_text", "text_blocks", "text_detected"}


def test_no_label_or_slab_text_returns_empty_fields():
    result = vision.extract_slab_label(np.zeros((200, 200, 3), dtype=np.uint8), reader=FakeReader([]))
    assert result == {
        "grading_company": None,
        "certification_number": None,
        "ocr_confidence": None,
        "detection_status": "not_detected",
        "original_text": "",
    }
