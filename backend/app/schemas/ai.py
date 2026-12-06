import uuid

from pydantic import BaseModel, Field


class AIHealthResponse(BaseModel):
    available: bool
    provider: str
    model: str
    detail: str | None = None


class DonationClassificationRequest(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=2000)


class DonationClassificationResponse(BaseModel):
    category: str
    condition: str
    confidence: float = Field(ge=0.0, le=1.0)
    rationale: str
    provider: str


class NeedSummaryRequest(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    description: str = Field(min_length=5, max_length=3000)
    category: str | None = Field(default=None, max_length=100)
    quantity: int | None = Field(default=None, ge=1)


class NeedSummaryResponse(BaseModel):
    summary: str
    key_points: list[str]
    urgency_hint: str
    provider: str


class MatchExplanationRequest(BaseModel):
    match_id: uuid.UUID


class MatchExplanationResponse(BaseModel):
    match_id: uuid.UUID
    score: int
    explanation: str
    highlights: list[str]
    provider: str


class ImpactSummaryRequest(BaseModel):
    audience: str = Field(default="public", pattern="^(public|donor|school)$")


class ImpactSummaryResponse(BaseModel):
    narrative: str
    highlights: list[str]
    verified_delivered_units: int
    provider: str
