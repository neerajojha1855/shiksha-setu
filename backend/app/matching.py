from dataclasses import dataclass
from typing import Any

CONDITION_RANK = {
    "new": 5,
    "like new": 5,
    "like_new": 5,
    "excellent": 4,
    "good": 3,
    "fair": 2,
    "usable": 1,
    "any": 0,
}

PRIORITY_SCORE = {
    "critical": 1.0,
    "urgent": 0.9,
    "high": 0.8,
    "medium": 0.5,
    "low": 0.25,
}

GIRLS_EDUCATION_CATEGORIES = {
    "menstrual hygiene",
    "menstrual_hygiene",
    "girls uniforms",
    "girls_uniforms",
    "stem education",
    "stem_education",
}


@dataclass(frozen=True)
class MatchingWeights:
    """Configurable 7-factor scoring weights summing to 100."""

    priority: int = 25
    coverage: int = 20
    geography: int = 15
    time: int = 15
    condition: int = 10
    educational_access: int = 10
    logistics: int = 5


@dataclass(frozen=True)
class MatchEvaluation:
    score: int
    factors: dict[str, str | int | float | bool]
    explanation: str


def _normalise(value: str | None) -> str:
    if not value:
        return ""
    return " ".join(value.casefold().split())


def _condition_meets(donation_cond: str, need_cond: str) -> bool:
    return CONDITION_RANK.get(_normalise(donation_cond), 0) >= CONDITION_RANK.get(
        _normalise(need_cond), 0
    )


def _optional_attr_compatible(need_val: str | None, donation_val: str | None) -> bool:
    n_norm = _normalise(need_val)
    d_norm = _normalise(donation_val)
    if not n_norm or not d_norm:
        return True
    return n_norm == d_norm


def evaluate_match(
    need: Any,
    donation: Any,
    weights: MatchingWeights | None = None,
) -> MatchEvaluation | None:
    """Run hard compatibility gates followed by 7-factor normalized scoring (0-100)."""
    w = weights or MatchingWeights()
    remaining = donation.quantity_available - donation.quantity_reserved
    need_remaining = max(0, need.quantity_requested - need.quantity_fulfilled)

    need_cat = _normalise(need.category)
    donation_cat = _normalise(donation.category)
    category_matches = need_cat == donation_cat
    condition_matches = _condition_meets(donation.condition, need.condition)

    # Category-specific safety gate: menstrual hygiene must be new/unopened
    if need_cat in {"menstrual hygiene", "menstrual_hygiene"} and _normalise(donation.condition) != "new":
        return None

    # Optional specification gates
    if not all(
        (
            _optional_attr_compatible(getattr(need, "board", None), getattr(donation, "board", None)),
            _optional_attr_compatible(getattr(need, "language", None), getattr(donation, "language", None)),
            _optional_attr_compatible(
                getattr(need, "education_level", None), getattr(donation, "education_level", None)
            ),
            _optional_attr_compatible(getattr(need, "size_spec", None), getattr(donation, "size_spec", None)),
        )
    ):
        return None

    same_city = _normalise(need.city) == _normalise(donation.city)
    same_region = _normalise(need.region) == _normalise(donation.region)
    logistics_ok = bool(getattr(donation, "delivery_available", False) or getattr(donation, "pickup_available", False))
    location_compatible = same_region or logistics_ok

    if not category_matches or not condition_matches or remaining <= 0 or need_remaining <= 0 or not location_compatible:
        return None

    # 1. Need Priority (0..1)
    p_norm = max(
        PRIORITY_SCORE.get(_normalise(getattr(need, "priority", "medium")), 0.5),
        PRIORITY_SCORE.get(_normalise(getattr(need, "urgency", "medium")), 0.5),
    )
    # 2. Quantity Coverage (0..1)
    coverage_ratio = min(1.0, remaining / need_remaining)
    # 3. Geographic Compatibility (0..1)
    geo_score = 1.0 if same_city else (0.7 if same_region else 0.3)
    # 4. Time Compatibility (0..1)
    req_by = getattr(need, "required_by", None)
    avail_until = getattr(donation, "available_until", None)
    if req_by is not None and avail_until is not None and avail_until < req_by:
        time_score = 0.5
    else:
        time_score = 1.0
    # 5. Resource Condition (0..1)
    cond_score = min(1.0, CONDITION_RANK.get(_normalise(donation.condition), 0) / 5.0)
    # 6. Educational Access Priority (0..1)
    edu_access_score = 1.0 if need_cat in GIRLS_EDUCATION_CATEGORIES else 0.5
    # 7. Logistics Feasibility (0..1)
    if getattr(donation, "delivery_available", False) and getattr(donation, "pickup_available", False):
        logistics_score = 1.0
    elif logistics_ok:
        logistics_score = 0.7
    else:
        logistics_score = 0.0

    raw_score = (
        w.priority * p_norm
        + w.coverage * coverage_ratio
        + w.geography * geo_score
        + w.time * time_score
        + w.condition * cond_score
        + w.educational_access * edu_access_score
        + w.logistics * logistics_score
    )
    score = max(0, min(100, round(raw_score)))

    factors: dict[str, str | int | float | bool] = {
        "category_match": category_matches,
        "condition_match": condition_matches,
        "quantity_remaining": remaining,
        "coverage_ratio": round(coverage_ratio, 2),
        "same_city": same_city,
        "same_region": same_region,
        "delivery_available": bool(getattr(donation, "delivery_available", False)),
        "pickup_available": bool(getattr(donation, "pickup_available", False)),
        "girls_education_priority": need_cat in GIRLS_EDUCATION_CATEGORIES,
    }

    reasons = ["same category", "condition meets the need"]
    if same_city:
        reasons.append("same city")
    elif same_region:
        reasons.append("same region")
    if coverage_ratio >= 1.0:
        reasons.append("full inventory coverage")
    else:
        reasons.append("partial inventory coverage")
    if need_cat in GIRLS_EDUCATION_CATEGORIES:
        reasons.append("girls' education priority")

    return MatchEvaluation(score=score, factors=factors, explanation="; ".join(reasons) + ".")
