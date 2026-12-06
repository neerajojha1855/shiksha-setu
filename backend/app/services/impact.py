from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.distribution import Distribution, DistributionStatus
from app.models.donation import Donation, DonationStatus
from app.models.match import DonationMatch
from app.models.need import Need, NeedStatus
from app.models.reservation import DonationReservation, ReservationStatus
from app.models.school import School, VerificationStatus
from app.schemas.impact import ImpactSummary


def compute_impact_summary(db: Session) -> ImpactSummary:
    """Compute strictly separated, database-backed impact metrics with zero student PII."""
    listed_units = db.scalar(
        select(func.coalesce(func.sum(Donation.quantity_available), 0)).where(
            Donation.status == DonationStatus.active
        )
    ) or 0

    reserved_units = db.scalar(
        select(func.coalesce(func.sum(Distribution.quantity), 0)).where(
            Distribution.status == DistributionStatus.reserved
        )
    ) or 0

    in_transit_units = db.scalar(
        select(func.coalesce(func.sum(Distribution.quantity), 0)).where(
            Distribution.status == DistributionStatus.in_transit
        )
    ) or 0

    received_unverified_units = db.scalar(
        select(
            func.coalesce(
                func.sum(func.coalesce(Distribution.received_quantity, Distribution.quantity)),
                0,
            )
        ).where(
            Distribution.status.in_(
                [
                    DistributionStatus.delivered_pending_confirmation,
                    DistributionStatus.received,
                ]
            )
        )
    ) or 0

    verified_delivered_units = db.scalar(
        select(
            func.coalesce(
                func.sum(func.coalesce(Distribution.received_quantity, Distribution.quantity)),
                0,
            )
        ).where(Distribution.status == DistributionStatus.verified)
    ) or 0

    released_expired_units = db.scalar(
        select(func.coalesce(func.sum(DonationReservation.quantity), 0)).where(
            DonationReservation.status == ReservationStatus.released
        )
    ) or 0

    verified_schools_served = db.scalar(
        select(func.count(func.distinct(School.id)))
        .select_from(Distribution)
        .join(DonationReservation, DonationReservation.id == Distribution.reservation_id)
        .join(DonationMatch, DonationMatch.id == DonationReservation.match_id)
        .join(Need, Need.id == DonationMatch.need_id)
        .join(School, School.id == Need.school_id)
        .where(
            Distribution.status == DistributionStatus.verified,
            School.verification_status == VerificationStatus.approved,
        )
    ) or 0

    active_needs_count = db.scalar(
        select(func.count(Need.id)).where(Need.status == NeedStatus.published)
    ) or 0

    total_requested = db.scalar(
        select(func.coalesce(func.sum(Need.quantity_requested), 0)).where(
            Need.status.in_([NeedStatus.published, NeedStatus.closed])
        )
    ) or 0

    fulfillment_rate = (
        round((verified_delivered_units / total_requested) * 100.0, 2)
        if total_requested > 0
        else 0.0
    )

    return ImpactSummary(
        listed_units=int(listed_units),
        reserved_units=int(reserved_units),
        in_transit_units=int(in_transit_units),
        received_unverified_units=int(received_unverified_units),
        verified_delivered_units=int(verified_delivered_units),
        released_expired_units=int(released_expired_units),
        verified_schools_served=int(verified_schools_served),
        active_needs_count=int(active_needs_count),
        fulfillment_rate_percent=fulfillment_rate,
    )
