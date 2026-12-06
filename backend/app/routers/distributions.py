import json
import logging
import uuid
from datetime import datetime, timezone

import cloudinary.exceptions
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import or_, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.auth import require_roles
from app.cloudinary_client import delete_image, upload_image
from app.core.config import get_settings
from app.db import get_db
from app.models.distribution import (
    Distribution,
    DistributionEvidence,
    DistributionStatus,
    DistributionTransition,
    EvidenceReviewStatus,
)
from app.models.donation import Donation
from app.models.match import DonationMatch
from app.models.need import Need
from app.models.reservation import DonationReservation, ReservationStatus
from app.models.school import AuditEvent, School
from app.models.user import User, UserRole
from app.schemas.distributions import (
    DistributionResponse,
    DistributionTransitionResponse,
    EvidenceResponse,
    EvidenceReview,
    ReceiptConfirmation,
)

router = APIRouter(prefix="/distributions", tags=["distributions"])
logger = logging.getLogger(__name__)
ALLOWED_EVIDENCE_TYPES = {"image/jpeg", "image/png", "image/webp"}
MAX_EVIDENCE_BYTES = 5 * 1024 * 1024


def _distribution_or_404(db: Session, distribution_id: uuid.UUID) -> Distribution:
    distribution = db.get(Distribution, distribution_id)
    if distribution is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Distribution not found")
    return distribution


def _authorized_distribution(db: Session, distribution_id: uuid.UUID, user: User) -> Distribution:
    distribution = _distribution_or_404(db, distribution_id)
    row = db.execute(
        select(Donation, School)
        .select_from(DonationReservation)
        .join(DonationMatch, DonationMatch.id == DonationReservation.match_id)
        .join(Donation, Donation.id == DonationMatch.donation_id)
        .join(Need, Need.id == DonationMatch.need_id)
        .join(School, School.id == Need.school_id)
        .where(DonationReservation.id == distribution.reservation_id)
    ).first()
    if row is None or (row[0].donor_id != user.id and row[1].owner_id != user.id and user.role not in {UserRole.volunteer, UserRole.administrator}):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You cannot access this distribution")
    return distribution


def _transition(
    db: Session,
    distribution_id: uuid.UUID,
    actor: User,
    target: DistributionStatus,
    allowed_roles: set[UserRole],
    note: str | None,
    receipt: ReceiptConfirmation | None = None,
) -> Distribution:
    if actor.role not in allowed_roles:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You cannot perform this distribution transition")
    distribution = db.scalar(
        select(Distribution).where(Distribution.id == distribution_id).with_for_update()
    )
    if distribution is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Distribution not found")
    _authorized_distribution(db, distribution_id, actor)
    if distribution.status is target:
        return distribution
    allowed: dict[DistributionStatus, set[DistributionStatus]] = {
        DistributionStatus.reserved: {DistributionStatus.in_transit, DistributionStatus.cancelled},
        DistributionStatus.in_transit: {
            DistributionStatus.delivered_pending_confirmation,
            DistributionStatus.cancelled,
        },
        DistributionStatus.delivered_pending_confirmation: {
            DistributionStatus.received,
            DistributionStatus.rejected,
        },
        DistributionStatus.received: {DistributionStatus.verified, DistributionStatus.rejected},
        DistributionStatus.verified: set(),
        DistributionStatus.cancelled: set(),
        DistributionStatus.rejected: set(),
    }
    if target not in allowed[distribution.status]:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Distribution cannot move from {distribution.status.value} to {target.value}",
        )
    previous = distribution.status
    if target is DistributionStatus.received:
        if receipt is None or not 0 <= receipt.received_quantity <= distribution.quantity:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Received quantity must be zero or more and no more than the distributed quantity",
            )
        distribution.received_quantity = receipt.received_quantity
        distribution.receipt_note = receipt.receipt_note
        distribution.receipt_confirmed_by = actor.id
        distribution.receipt_confirmed_at = datetime.now(timezone.utc)
    distribution.status = target
    reservation = db.get(DonationReservation, distribution.reservation_id)
    if reservation is not None and target is DistributionStatus.verified:
        reservation.status = ReservationStatus.fulfilled
    if reservation is not None and target is DistributionStatus.cancelled:
        donation = db.scalar(
            select(Donation)
            .join(DonationMatch, DonationMatch.donation_id == Donation.id)
            .where(DonationMatch.id == reservation.match_id)
            .with_for_update()
        )
        need = db.scalar(
            select(Need)
            .join(DonationMatch, DonationMatch.need_id == Need.id)
            .where(DonationMatch.id == reservation.match_id)
            .with_for_update()
        )
        if reservation.status is ReservationStatus.reserved:
            if donation is not None:
                donation.quantity_reserved = max(0, donation.quantity_reserved - reservation.quantity)
            if need is not None:
                need.quantity_fulfilled = max(0, need.quantity_fulfilled - reservation.quantity)
        reservation.status = ReservationStatus.cancelled
    db.add(DistributionTransition(
        distribution_id=distribution.id,
        actor_id=actor.id,
        from_status=previous,
        to_status=target,
        note=note,
    ))
    db.commit()
    db.refresh(distribution)
    return distribution


@router.get("/mine", response_model=list[DistributionResponse])
def list_my_distributions(
    include_terminal: bool = Query(default=True),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.donor, UserRole.school, UserRole.volunteer, UserRole.administrator)),
) -> list[Distribution]:
    query = (
        select(Distribution)
        .join(DonationReservation, DonationReservation.id == Distribution.reservation_id)
        .join(DonationMatch, DonationMatch.id == DonationReservation.match_id)
        .join(Donation, Donation.id == DonationMatch.donation_id)
        .join(Need, Need.id == DonationMatch.need_id)
        .join(School, School.id == Need.school_id)
    )
    if current_user.role not in {UserRole.volunteer, UserRole.administrator}:
        query = query.where(or_(Donation.donor_id == current_user.id, School.owner_id == current_user.id))
    if not include_terminal:
        query = query.where(
            Distribution.status.notin_(
                {DistributionStatus.verified, DistributionStatus.cancelled, DistributionStatus.rejected}
            )
        )
    return list(db.scalars(query.order_by(Distribution.created_at.desc())).all())


@router.get("/{distribution_id}/history", response_model=list[DistributionTransitionResponse])
def distribution_history(
    distribution_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.donor, UserRole.school, UserRole.volunteer, UserRole.administrator)),
) -> list[DistributionTransition]:
    _authorized_distribution(db, distribution_id, current_user)
    return list(db.scalars(
        select(DistributionTransition)
        .where(DistributionTransition.distribution_id == distribution_id)
        .order_by(DistributionTransition.created_at.asc())
    ).all())


@router.post("/{distribution_id}/confirm-receipt", response_model=DistributionResponse)
def confirm_receipt(
    distribution_id: uuid.UUID,
    payload: ReceiptConfirmation,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.school)),
) -> Distribution:
    return _transition(
        db,
        distribution_id,
        current_user,
        DistributionStatus.received,
        {UserRole.school},
        payload.receipt_note,
        payload,
    )


@router.get("/{distribution_id}/evidence", response_model=list[EvidenceResponse])
def list_evidence(
    distribution_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(UserRole.donor, UserRole.school, UserRole.volunteer, UserRole.administrator)
    ),
) -> list[DistributionEvidence]:
    _authorized_distribution(db, distribution_id, current_user)
    return list(db.scalars(
        select(DistributionEvidence)
        .where(DistributionEvidence.distribution_id == distribution_id)
        .order_by(DistributionEvidence.created_at.desc())
    ).all())


@router.post(
    "/{distribution_id}/evidence",
    response_model=EvidenceResponse,
    status_code=status.HTTP_201_CREATED,
)
def upload_evidence(
    distribution_id: uuid.UUID,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(UserRole.donor, UserRole.school, UserRole.volunteer)
    ),
) -> DistributionEvidence:
    distribution = _authorized_distribution(db, distribution_id, current_user)
    if distribution.status in {
        DistributionStatus.cancelled,
        DistributionStatus.rejected,
    }:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cancelled or rejected distributions cannot receive evidence",
        )
    if file.content_type not in ALLOWED_EVIDENCE_TYPES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Only JPEG, PNG, and WebP evidence images are supported",
        )
    contents = file.file.read(MAX_EVIDENCE_BYTES + 1)
    if len(contents) > MAX_EVIDENCE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Evidence must be 5 MB or smaller",
        )
    if not contents:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Evidence file is empty")

    settings = get_settings()
    try:
        result = upload_image(
            contents,
            folder=f"{settings.cloudinary_folder}/distributions/{distribution.id}",
        )
    except cloudinary.exceptions.Error as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Evidence upload failed") from exc

    evidence = DistributionEvidence(
        distribution_id=distribution.id,
        uploaded_by=current_user.id,
        asset_id=result["asset_id"],
        public_id=result["public_id"],
        secure_url=result["secure_url"],
        format=result.get("format", ""),
        bytes=result["bytes"],
        width=result.get("width", 0),
        height=result.get("height", 0),
    )
    db.add(evidence)
    db.flush()
    db.add(AuditEvent(
        actor_id=current_user.id,
        action="distribution.evidence_uploaded",
        resource_type="distribution_evidence",
        resource_id=evidence.id,
        details=json.dumps({"distribution_id": str(distribution.id)}),
    ))
    try:
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        try:
            delete_image(result["public_id"])
        except cloudinary.exceptions.Error:
            logger.exception("Cloudinary evidence cleanup failed for %s", result["public_id"])
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Evidence metadata could not be saved",
        ) from exc
    db.refresh(evidence)
    return evidence


@router.post(
    "/{distribution_id}/evidence/{evidence_id}/review",
    response_model=EvidenceResponse,
)
def review_evidence(
    distribution_id: uuid.UUID,
    evidence_id: uuid.UUID,
    payload: EvidenceReview,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.administrator)),
) -> DistributionEvidence:
    _distribution_or_404(db, distribution_id)
    evidence = db.scalar(select(DistributionEvidence).where(
        DistributionEvidence.id == evidence_id,
        DistributionEvidence.distribution_id == distribution_id,
    ))
    if evidence is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence not found")
    if evidence.review_status is not EvidenceReviewStatus.pending:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Evidence has already been reviewed")
    if payload.status is EvidenceReviewStatus.rejected and not payload.reason:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="A rejection reason is required")
    evidence.review_status = payload.status
    evidence.review_reason = payload.reason
    evidence.reviewed_by = current_user.id
    evidence.reviewed_at = datetime.now(timezone.utc)
    db.add(AuditEvent(
        actor_id=current_user.id,
        action=f"distribution.evidence_{payload.status.value}",
        resource_type="distribution_evidence",
        resource_id=evidence.id,
        details=json.dumps({"distribution_id": str(distribution_id), "reason": payload.reason}),
    ))
    db.commit()
    db.refresh(evidence)
    return evidence


@router.post("/{distribution_id}/dispatch", response_model=DistributionResponse)
def dispatch_distribution(
    distribution_id: uuid.UUID,
    note: str | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.donor, UserRole.school, UserRole.volunteer)),
) -> Distribution:
    return _transition(db, distribution_id, current_user, DistributionStatus.in_transit, {UserRole.donor, UserRole.school, UserRole.volunteer}, note)


@router.post("/{distribution_id}/mark-delivered", response_model=DistributionResponse)
def mark_delivered(
    distribution_id: uuid.UUID,
    note: str | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.donor, UserRole.school, UserRole.volunteer)),
) -> Distribution:
    return _transition(db, distribution_id, current_user, DistributionStatus.delivered_pending_confirmation, {UserRole.donor, UserRole.school, UserRole.volunteer}, note)


@router.post("/{distribution_id}/verify", response_model=DistributionResponse)
def verify_distribution(
    distribution_id: uuid.UUID,
    note: str | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.administrator)),
) -> Distribution:
    return _transition(db, distribution_id, current_user, DistributionStatus.verified, {UserRole.administrator}, note)


@router.post("/{distribution_id}/cancel", response_model=DistributionResponse)
def cancel_distribution(
    distribution_id: uuid.UUID,
    note: str | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.donor, UserRole.school, UserRole.volunteer)),
) -> Distribution:
    return _transition(db, distribution_id, current_user, DistributionStatus.cancelled, {UserRole.donor, UserRole.school, UserRole.volunteer}, note)
