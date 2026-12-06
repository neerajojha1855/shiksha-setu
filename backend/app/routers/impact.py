from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_db
from app.schemas.impact import ImpactSummary
from app.services.impact import compute_impact_summary

router = APIRouter(prefix="/impact", tags=["impact"])


@router.get("/summary", response_model=ImpactSummary)
def get_impact_summary(db: Session = Depends(get_db)) -> ImpactSummary:
    return compute_impact_summary(db)
