import json
import time
import uuid
from collections import defaultdict, deque

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.ai import LLMProvider, get_llm_provider
from app.auth import get_current_user, require_roles
from app.core.config import get_settings
from app.db import get_db
from app.models.donation import Donation
from app.models.match import DonationMatch
from app.models.need import Need
from app.models.school import School
from app.models.user import User, UserRole
from app.schemas.ai import (
    AIHealthResponse,
    DonationClassificationRequest,
    DonationClassificationResponse,
    ImpactSummaryRequest,
    ImpactSummaryResponse,
    MatchExplanationRequest,
    MatchExplanationResponse,
    NeedSummaryRequest,
    NeedSummaryResponse,
)
from app.services.impact import compute_impact_summary

router = APIRouter(prefix="/ai", tags=["ai"])

_USER_AI_CALLS: dict[uuid.UUID, deque[float]] = defaultdict(deque)


def clear_ai_rate_limits() -> None:
    _USER_AI_CALLS.clear()


def enforce_ai_rate_limit(current_user: User = Depends(get_current_user)) -> User:
    limit = get_settings().ai_rate_limit_per_minute
    now = time.monotonic()
    window = _USER_AI_CALLS[current_user.id]
    while window and now - window[0] >= 60.0:
        window.popleft()
    if len(window) >= limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="AI request rate limit exceeded. Please wait before trying again.",
        )
    window.append(now)
    return current_user


@router.get("/health", response_model=AIHealthResponse)
def ai_health(provider: LLMProvider = Depends(get_llm_provider)) -> AIHealthResponse:
    return provider.health_check()


@router.post("/classify-donation", response_model=DonationClassificationResponse)
def classify_donation(
    payload: DonationClassificationRequest,
    _: User = Depends(require_roles(UserRole.donor, UserRole.administrator)),
    __: User = Depends(enforce_ai_rate_limit),
    provider: LLMProvider = Depends(get_llm_provider),
) -> DonationClassificationResponse:
    return provider.classify_donation(payload)


@router.post("/summarize-need", response_model=NeedSummaryResponse)
def summarize_need(
    payload: NeedSummaryRequest,
    _: User = Depends(enforce_ai_rate_limit),
    provider: LLMProvider = Depends(get_llm_provider),
) -> NeedSummaryResponse:
    return provider.summarize_need(payload)


@router.post("/explain-match", response_model=MatchExplanationResponse)
def explain_match(
    payload: MatchExplanationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(enforce_ai_rate_limit),
    provider: LLMProvider = Depends(get_llm_provider),
) -> MatchExplanationResponse:
    match = db.get(DonationMatch, payload.match_id)
    if match is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found")
    need = db.get(Need, match.need_id)
    donation = db.get(Donation, match.donation_id)
    school = db.get(School, need.school_id) if need is not None else None
    if need is None or donation is None or school is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found")
    if (
        current_user.role is not UserRole.administrator
        and school.owner_id != current_user.id
        and donation.donor_id != current_user.id
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You cannot access this match explanation",
        )
    factors = json.loads(match.match_factors)
    return provider.explain_match(
        match_id=match.id,
        score=match.score,
        factors=factors,
        need_title=need.title,
        donation_title=donation.title,
    )


@router.post("/summarize-impact", response_model=ImpactSummaryResponse)
def summarize_impact(
    payload: ImpactSummaryRequest,
    db: Session = Depends(get_db),
    _: User = Depends(enforce_ai_rate_limit),
    provider: LLMProvider = Depends(get_llm_provider),
) -> ImpactSummaryResponse:
    metrics = compute_impact_summary(db).model_dump()
    return provider.summarize_impact(metrics=metrics, audience=payload.audience)
