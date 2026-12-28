from datetime import datetime, timezone
from sqlalchemy import String, DateTime, ForeignKey, Float, Text, JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db import Base

def utcnow():
    return datetime.now(timezone.utc)

class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    display_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    role: Mapped[str] = mapped_column(String(30), default="collector")  # collector | inspector | admin
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

class CardReference(Base):
    __tablename__ = "card_references"
    id: Mapped[int] = mapped_column(primary_key=True)
    category: Mapped[str] = mapped_column(String(40), index=True)  # sports | pokemon_tcg | other_tcg
    manufacturer: Mapped[str | None] = mapped_column(String(120), nullable=True)
    year: Mapped[int | None] = mapped_column(nullable=True)
    set_name: Mapped[str | None] = mapped_column(String(180), nullable=True)
    card_name: Mapped[str | None] = mapped_column(String(180), nullable=True)
    card_number: Mapped[str | None] = mapped_column(String(80), nullable=True)
    variant: Mapped[str | None] = mapped_column(String(120), nullable=True)
    verification_status: Mapped[str] = mapped_column(String(40), default="unverified")
    source_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    front_image_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    back_image_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

class Inspection(Base):
    __tablename__ = "inspections"
    id: Mapped[int] = mapped_column(primary_key=True)
    public_id: Mapped[str] = mapped_column(String(36), unique=True, index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    category: Mapped[str] = mapped_column(String(40), index=True)
    inspection_mode: Mapped[str] = mapped_column(String(20), default="raw", nullable=False)  # raw | slabbed
    card_name: Mapped[str | None] = mapped_column(String(180), nullable=True)
    set_name: Mapped[str | None] = mapped_column(String(180), nullable=True)
    card_number: Mapped[str | None] = mapped_column(String(80), nullable=True)
    front_image_path: Mapped[str] = mapped_column(String(500))
    back_image_path: Mapped[str] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(40), default="processing")
    risk_level: Mapped[str] = mapped_column(String(40), default="inconclusive")
    risk_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    quality_report: Mapped[dict] = mapped_column(JSON, default=dict)
    findings: Mapped[list] = mapped_column(JSON, default=list)
    limitations: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
