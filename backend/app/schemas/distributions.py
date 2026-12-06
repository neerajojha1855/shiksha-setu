import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.distribution import DistributionStatus, EvidenceReviewStatus


class DistributionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    reservation_id: uuid.UUID
    quantity: int
    delivery_method: str | None
    tracking_reference: str | None
    notes: str | None
    received_quantity: int | None
    receipt_note: str | None
    receipt_confirmed_by: uuid.UUID | None
    receipt_confirmed_at: datetime | None
    status: DistributionStatus
    created_at: datetime
    updated_at: datetime


class DistributionTransitionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    distribution_id: uuid.UUID
    actor_id: uuid.UUID
    from_status: DistributionStatus | None
    to_status: DistributionStatus
    note: str | None
    created_at: datetime


class ReceiptConfirmation(BaseModel):
    received_quantity: int = Field(ge=0)
    receipt_note: str | None = None


class EvidenceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    distribution_id: uuid.UUID
    uploaded_by: uuid.UUID
    secure_url: str
    format: str
    bytes: int
    width: int
    height: int
    review_status: EvidenceReviewStatus
    review_reason: str | None
    reviewed_by: uuid.UUID | None
    reviewed_at: datetime | None
    created_at: datetime


class EvidenceReview(BaseModel):
    status: EvidenceReviewStatus
    reason: str | None = None
