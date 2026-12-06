import json
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import require_roles
from app.core.config import get_settings
from app.db import get_db
from app.models.distribution import Distribution, DistributionStatus, DistributionTransition
from app.models.donation import Donation
from app.models.match import DonationMatch, MatchStatus
from app.models.need import Need
from app.models.reservation import DonationReservation, ReservationStatus
from app.models.school import AuditEvent, School
from app.models.user import User, UserRole
from app.schemas.reservations import ReservationResponse, ReservationSweepResponse
from app.services.idempotency import (
    compute_request_hash,
    lookup_idempotent_response,
    save_idempotent_response,
)

router = APIRouter(prefix="/reservations", tags=["reservations"])


def _authorized_match(db: Session, match_id: uuid.UUID, user: User) -> DonationMatch:
    match = db.get(DonationMatch, match_id)
    if match is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found")
    need = db.get(Need, match.need_id)
    donation = db.get(Donation, match.donation_id)
    school = db.get(School, need.school_id) if need else None
    if need is None or donation is None or school is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found")
    if school.owner_id != user.id and donation.donor_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You cannot access this reservation",
        )
    return match


def _reserve_match(db: Session, match_id: uuid.UUID, actor_id: uuid.UUID) -> DonationReservation:
    match = db.scalar(
        select(DonationMatch).where(DonationMatch.id == match_id).with_for_update()
    )
    if match is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found")
    existing = db.scalar(
        select(DonationReservation).where(DonationReservation.match_id == match.id)
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This match already has a reservation",
        )
    if match.status is not MatchStatus.proposed:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only proposed matches can be reserved",
        )

    need = db.scalar(select(Need).where(Need.id == match.need_id).with_for_update())
    donation = db.scalar(select(Donation).where(Donation.id == match.donation_id).with_for_update())
    if need is None or donation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match resources not found")
    donation_remaining = donation.quantity_available - donation.quantity_reserved
    need_remaining = need.quantity_requested - need.quantity_fulfilled
    quantity = min(donation_remaining, need_remaining)
    if quantity <= 0 or donation.status.value != "active" or need.status.value != "published":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No inventory remains for this reservation",
        )

    ttl_hours = get_settings().reservation_ttl_hours
    expires_at = datetime.now(timezone.utc) + timedelta(hours=ttl_hours)
    reservation = DonationReservation(
        match_id=match.id,
        quantity=quantity,
        expires_at=expires_at,
    )
    donation.quantity_reserved += quantity
    need.quantity_fulfilled += quantity
    match.status = MatchStatus.accepted
    db.add(reservation)
    db.flush()
    distribution = Distribution(
        reservation_id=reservation.id,
        quantity=quantity,
        status=DistributionStatus.reserved,
    )
    db.add(distribution)
    db.flush()
    db.add(
        DistributionTransition(
            distribution_id=distribution.id,
            actor_id=actor_id,
            from_status=None,
            to_status=DistributionStatus.reserved,
            note="Reservation created",
        )
    )
    db.add(
        AuditEvent(
            actor_id=actor_id,
            action="donation.reserved",
            resource_type="donation_reservation",
            resource_id=reservation.id,
            details=json.dumps({"match_id": str(match.id), "quantity": quantity}),
        )
    )
    return reservation


def release_expired_reservations(
    db: Session,
    actor_id: uuid.UUID | None = None,
) -> tuple[int, int]:
    """Reclaim unshipped reservations past expires_at to prevent stranded inventory waste."""
    now = datetime.now(timezone.utc)
    expired = db.scalars(
        select(DonationReservation)
        .where(
            DonationReservation.status == ReservationStatus.reserved,
            DonationReservation.expires_at.is_not(None),
            DonationReservation.expires_at <= now,
        )
        .with_for_update()
    ).all()

    released_count = 0
    released_units = 0
    for reservation in expired:
        distribution = db.scalar(
            select(Distribution)
            .where(Distribution.reservation_id == reservation.id)
            .with_for_update()
        )
        if distribution is not None and distribution.status is not DistributionStatus.reserved:
            continue

        match = db.scalar(
            select(DonationMatch)
            .where(DonationMatch.id == reservation.match_id)
            .with_for_update()
        )
        if match is not None:
            donation = db.scalar(
                select(Donation).where(Donation.id == match.donation_id).with_for_update()
            )
            need = db.scalar(select(Need).where(Need.id == match.need_id).with_for_update())
            if donation is not None:
                donation.quantity_reserved = max(0, donation.quantity_reserved - reservation.quantity)
            if need is not None:
                need.quantity_fulfilled = max(0, need.quantity_fulfilled - reservation.quantity)
            match.status = MatchStatus.expired

        reservation.status = ReservationStatus.released
        if distribution is not None:
            distribution.status = DistributionStatus.cancelled
            if actor_id is not None:
                db.add(
                    DistributionTransition(
                        distribution_id=distribution.id,
                        actor_id=actor_id,
                        from_status=DistributionStatus.reserved,
                        to_status=DistributionStatus.cancelled,
                        note="Reservation expired automatically",
                    )
                )
        if actor_id is not None:
            db.add(
                AuditEvent(
                    actor_id=actor_id,
                    action="donation.reservation_expired",
                    resource_type="donation_reservation",
                    resource_id=reservation.id,
                    details=json.dumps({"quantity": reservation.quantity}),
                )
            )
        released_count += 1
        released_units += reservation.quantity

    return released_count, released_units


@router.post("/matches/{match_id}", response_model=ReservationResponse, status_code=status.HTTP_201_CREATED)
def reserve_match(
    match_id: uuid.UUID,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.donor, UserRole.school)),
) -> ReservationResponse | JSONResponse:
    req_hash = compute_request_hash({"match_id": str(match_id)})
    replay = lookup_idempotent_response(
        db,
        actor_id=current_user.id,
        idempotency_key=idempotency_key,
        method=request.method,
        path=request.url.path,
        request_hash=req_hash,
    )
    if replay is not None:
        return replay

    match = _authorized_match(db, match_id, current_user)
    reservation = _reserve_match(db, match.id, current_user.id)
    db.flush()
    db.refresh(reservation)
    response_model = ReservationResponse.model_validate(reservation)
    save_idempotent_response(
        db,
        actor_id=current_user.id,
        idempotency_key=idempotency_key,
        method=request.method,
        path=request.url.path,
        request_hash=req_hash,
        status_code=status.HTTP_201_CREATED,
        response_model=response_model,
    )
    db.commit()
    return response_model


@router.post("/sweep-expired", response_model=ReservationSweepResponse)
def sweep_expired_reservations(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.administrator)),
) -> ReservationSweepResponse:
    released_count, released_units = release_expired_reservations(db, actor_id=current_user.id)
    db.commit()
    return ReservationSweepResponse(
        released_count=released_count,
        released_units=released_units,
    )


@router.get("/mine", response_model=list[ReservationResponse])
def list_my_reservations(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.donor, UserRole.school)),
) -> list[DonationReservation]:
    rows = db.execute(
        select(DonationReservation)
        .join(DonationMatch, DonationMatch.id == DonationReservation.match_id)
        .join(Donation, Donation.id == DonationMatch.donation_id)
        .join(Need, Need.id == DonationMatch.need_id)
        .join(School, School.id == Need.school_id)
        .where((Donation.donor_id == current_user.id) | (School.owner_id == current_user.id))
        .order_by(DonationReservation.created_at.desc())
    ).scalars().all()
    return list(rows)
