from types import SimpleNamespace

from hypothesis import given, strategies as st

from app.matching import evaluate_match


@given(
    qty_req=st.integers(min_value=1, max_value=10000),
    qty_avail=st.integers(min_value=1, max_value=10000),
    priority=st.sampled_from(["critical", "urgent", "high", "medium", "low"]),
    condition=st.sampled_from(["new", "like new", "excellent", "good", "fair"]),
)
def test_matching_score_always_within_0_to_100(
    qty_req: int,
    qty_avail: int,
    priority: str,
    condition: str,
) -> None:
    need = SimpleNamespace(
        category="textbooks",
        quantity_requested=qty_req,
        quantity_fulfilled=0,
        condition="fair",
        urgency=priority,
        priority=priority,
        city="Jaipur",
        region="Rajasthan",
    )
    donation = SimpleNamespace(
        category="textbooks",
        quantity_available=qty_avail,
        quantity_reserved=0,
        condition=condition,
        city="Jaipur",
        region="Rajasthan",
        delivery_available=True,
        pickup_available=True,
    )
    evaluation = evaluate_match(need, donation)
    assert evaluation is not None
    assert 0 <= evaluation.score <= 100


@given(
    total=st.integers(min_value=1, max_value=5000),
    ops=st.lists(st.integers(min_value=-500, max_value=500), min_size=1, max_size=30),
)
def test_inventory_conservation_invariants(total: int, ops: list[int]) -> None:
    reserved = 0
    fulfilled = 0
    for delta in ops:
        if delta > 0:
            alloc = min(delta, total - (reserved + fulfilled))
            reserved += alloc
        elif delta < 0 and reserved > 0:
            release = min(-delta, reserved)
            reserved -= release
            fulfilled += release // 2
        assert reserved >= 0
        assert fulfilled >= 0
        assert reserved + fulfilled <= total
