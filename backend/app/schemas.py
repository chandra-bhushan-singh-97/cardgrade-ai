from datetime import datetime
from pydantic import BaseModel, ConfigDict

class InspectionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    public_id: str
    category: str
    inspection_mode: str
    card_name: str | None
    set_name: str | None
    card_number: str | None
    status: str
    risk_level: str
    risk_score: float | None
    quality_report: dict
    findings: list
    limitations: list
    created_at: datetime
