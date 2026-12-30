from typing import Any

from fastapi import APIRouter, Depends

from app.agents import SetuCoordinator, get_coordinator
from app.ai import GroqLLMProvider, get_llm_provider
from app.schemas.agents import (
    ConciergeRequest,
    ConciergeResponse,
    DonationExtractionRequest,
    DonationExtractionResponse,
    NeedExtractionRequest,
    NeedExtractionResponse,
)

router = APIRouter(prefix="/ai", tags=["ai"])


@router.get("/health")
def ai_health(provider: GroqLLMProvider = Depends(get_llm_provider)) -> dict[str, Any]:
    return provider.health_check()


@router.post("/extract-needs", response_model=NeedExtractionResponse)
def extract_needs(
    payload: NeedExtractionRequest,
    coordinator: SetuCoordinator = Depends(get_coordinator),
) -> NeedExtractionResponse:
    return coordinator.extract_needs(payload)


@router.post("/extract-donation", response_model=DonationExtractionResponse)
def extract_donation(
    payload: DonationExtractionRequest,
    coordinator: SetuCoordinator = Depends(get_coordinator),
) -> DonationExtractionResponse:
    return coordinator.extract_donation(payload)


@router.post("/concierge", response_model=ConciergeResponse)
def concierge(
    payload: ConciergeRequest,
    coordinator: SetuCoordinator = Depends(get_coordinator),
) -> ConciergeResponse:
    return coordinator.handle_concierge(payload)
