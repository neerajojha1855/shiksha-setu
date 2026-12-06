from pydantic import BaseModel


class ImpactSummary(BaseModel):
    listed_units: int
    reserved_units: int
    in_transit_units: int
    received_unverified_units: int
    verified_delivered_units: int
    released_expired_units: int
    verified_schools_served: int
    active_needs_count: int
    fulfillment_rate_percent: float
