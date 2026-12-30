import hashlib
import json
import uuid
from typing import Any

from fastapi import HTTPException, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.idempotency import IdempotencyRecord


def compute_request_hash(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def lookup_idempotent_response(
    db: Session,
    *,
    actor_id: uuid.UUID,
    idempotency_key: str | None,
    method: str,
    path: str,
    request_hash: str,
) -> JSONResponse | None:
    if not idempotency_key:
        return None
    record = db.scalar(
        select(IdempotencyRecord).where(
            IdempotencyRecord.actor_id == actor_id,
            IdempotencyRecord.idempotency_key == idempotency_key,
            IdempotencyRecord.method == method,
            IdempotencyRecord.path == path,
        )
    )
    if record is None:
        return None
    if record.request_hash != request_hash:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Idempotency-Key was already used with a different request payload.",
        )
    return JSONResponse(
        status_code=record.status_code,
        content=json.loads(record.response_body),
    )


def save_idempotent_response(
    db: Session,
    *,
    actor_id: uuid.UUID,
    idempotency_key: str | None,
    method: str,
    path: str,
    request_hash: str,
    status_code: int,
    response_model: BaseModel,
) -> None:
    if not idempotency_key:
        return
    db.add(
        IdempotencyRecord(
            actor_id=actor_id,
            idempotency_key=idempotency_key,
            method=method,
            path=path,
            request_hash=request_hash,
            status_code=status_code,
            response_body=response_model.model_dump_json(),
        )
    )
