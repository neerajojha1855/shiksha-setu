import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.reservation import ReservationStatus


class ReservationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    match_id: uuid.UUID
    quantity: int
    status: ReservationStatus
    expires_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class ReservationSweepResponse(BaseModel):
    released_count: int
    released_units: int
