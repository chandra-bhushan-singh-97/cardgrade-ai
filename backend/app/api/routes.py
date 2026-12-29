from pathlib import Path
from uuid import uuid4
import shutil
import cv2
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session
from sqlalchemy import inspect, text
from app.db import get_db
from app.models import Base, Inspection
from app.db import engine
from app.schemas import InspectionOut
from app.vision import inspect_image, extract_ocr, identify_card
from app.risk_assessment import assess_card_risk, assess_image_quality, assess_marketplace

router = APIRouter()
UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(exist_ok=True)
ALLOWED = {"image/jpeg", "image/png", "image/webp"}
MAX_BYTES = 12 * 1024 * 1024
Base.metadata.create_all(bind=engine)

# Add the new column to existing local databases; create_all() does not alter tables.
def ensure_inspection_mode_column():
    inspector = inspect(engine)
    if inspector.has_table("inspections"):
        columns = {column["name"] for column in inspector.get_columns("inspections")}
        if "inspection_mode" not in columns:
            with engine.begin() as connection:
                connection.execute(text(
                    "ALTER TABLE inspections "
                    "ADD COLUMN inspection_mode VARCHAR(20) NOT NULL DEFAULT 'raw'"
                ))

ensure_inspection_mode_column()

async def save_image(upload: UploadFile, destination: Path):
    if upload.content_type not in ALLOWED:
        raise HTTPException(415, "Use a JPEG, PNG or WebP image.")
    data = await upload.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "Each image must be 12 MB or smaller.")
    if not data:
        raise HTTPException(400, "Uploaded image is empty.")
    destination.write_bytes(data)

@router.post("/inspections", response_model=InspectionOut, status_code=201)
async def create_inspection(
    category: str = Form(...),
    inspection_mode: str = Form("raw"),
    card_name: str | None = Form(None),
    set_name: str | None = Form(None),
    card_number: str | None = Form(None),
    front: UploadFile = File(...),
    back: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    if category not in {"sports", "pokemon_tcg", "other_tcg"}:
        raise HTTPException(422, "category must be sports, pokemon_tcg or other_tcg")
    if inspection_mode not in {"raw", "slabbed"}:
        raise HTTPException(422, "inspection_mode must be raw or slabbed")
    public_id = str(uuid4())
    folder = UPLOAD_DIR / public_id
    folder.mkdir(parents=True, exist_ok=True)
    front_path, back_path = folder / "front", folder / "back"
    try:
        await save_image(front, front_path)
        await save_image(back, back_path)
        front_quality = inspect_image(str(front_path))
        back_quality = inspect_image(str(back_path))

        # Identification runs only after the user clicks Create Inspection.
        # OCR suggestions are stored with the report and are not authentication results.
        front_image = __import__("cv2").imread(str(front_path))
        back_image = __import__("cv2").imread(str(back_path))
        if front_image is None or back_image is None:
            raise ValueError("One of the uploaded images could not be decoded.")
        front_ocr = extract_ocr(front_image, slabbed=inspection_mode == "slabbed")
        back_ocr = extract_ocr(back_image, slabbed=inspection_mode == "slabbed")
        identification = identify_card(front_ocr, back_ocr, inspection_mode)
        image_quality = assess_image_quality(
            front_quality, back_quality, front_ocr=front_ocr, back_ocr=back_ocr,
        )
        if image_quality["status"] == "RECAPTURE_REQUIRED":
            marketplace = {"status": "pending", "reason": "Marketplace lookup was skipped until usable images are available.", "listings": [], "findings": []}
        else:
            marketplace = assess_marketplace(
                identification, card_name=card_name, set_name=set_name, card_number=card_number,
                front_image_bytes=cv2.imencode(".jpg", front_image)[1].tobytes(),
            )
        risk_assessment = assess_card_risk(
            image_quality, identification, marketplace,
            card_name=card_name, set_name=set_name, card_number=card_number,
        )
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise

    record = Inspection(
        public_id=public_id, category=category, inspection_mode=inspection_mode, card_name=card_name,
        set_name=set_name, card_number=card_number,
        front_image_path=str(front_path), back_image_path=str(back_path),
        status="needs_capture_review" if risk_assessment["status"] == "RECAPTURE_REQUIRED" else "awaiting_authenticity_review",
        risk_level=risk_assessment["status"], risk_score=risk_assessment["risk_score"],
        quality_report={
            "front": front_quality,
            "back": back_quality,
            "identification": identification,
            "ocr": {"front": front_ocr, "back": back_ocr},
            "risk_assessment": risk_assessment,
        },
        findings=[],
        limitations=[
            "This MVP performs capture-quality checks, OCR-based identification suggestions and evidence-based risk screening.",
            "Inspection mode records whether the card is raw or slabbed; it does not authenticate the card or slab.",
            "OCR suggestions and marketplace references are not verified card identification and do not prove authenticity.",
            "A clean image is not evidence that a card is authentic."
        ],
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record

@router.get("/inspections", response_model=list[InspectionOut])
def list_inspections(db: Session = Depends(get_db)):
    return db.query(Inspection).order_by(Inspection.created_at.desc()).limit(100).all()

@router.get("/inspections/{public_id}", response_model=InspectionOut)
def get_inspection(public_id: str, db: Session = Depends(get_db)):
    record = db.query(Inspection).filter_by(public_id=public_id).first()
    if not record:
        raise HTTPException(404, "Inspection not found")
    return record
