from types import SimpleNamespace

from app.matching import MatchingWeights, evaluate_match


def _need(**overrides):
    defaults = {
        "category": "textbooks",
        "quantity_requested": 50,
        "quantity_fulfilled": 0,
        "condition": "good",
        "urgency": "high",
        "priority": "high",
        "city": "Jaipur",
        "region": "Rajasthan",
        "board": "CBSE",
        "language": "Hindi",
        "education_level": "secondary",
        "size_spec": None,
        "required_by": None,
    }
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


def _donation(**overrides):
    defaults = {
        "category": "textbooks",
        "quantity_available": 60,
        "quantity_reserved": 0,
        "condition": "new",
        "city": "Jaipur",
        "region": "Rajasthan",
        "delivery_available": True,
        "pickup_available": True,
        "board": "CBSE",
        "language": "Hindi",
        "education_level": "secondary",
        "size_spec": None,
        "available_until": None,
    }
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


def test_7_factor_scoring_and_explainability() -> None:
    evaluation = evaluate_match(_need(), _donation())
    assert evaluation is not None
    assert 80 <= evaluation.score <= 100
    assert evaluation.factors["same_city"] is True
    assert evaluation.factors["coverage_ratio"] == 1.0
    assert "full inventory coverage" in evaluation.explanation


def test_menstrual_hygiene_safety_gate_requires_new() -> None:
    need = _need(category="menstrual hygiene", condition="good")
    used_donation = _donation(category="menstrual hygiene", condition="good")
    assert evaluate_match(need, used_donation) is None

    new_donation = _donation(category="menstrual hygiene", condition="new")
    ok = evaluate_match(need, new_donation)
    assert ok is not None
    assert ok.factors["girls_education_priority"] is True
    assert "girls' education priority" in ok.explanation


def test_optional_board_language_and_size_gates() -> None:
    assert evaluate_match(_need(language="Hindi"), _donation(language="English")) is None
    assert evaluate_match(_need(board="CBSE"), _donation(board="ICSE")) is None
    assert evaluate_match(_need(size_spec="M"), _donation(size_spec="L")) is None
    assert evaluate_match(_need(size_spec="M"), _donation(size_spec=None)) is not None


def test_custom_weights_respect_bounds() -> None:
    custom = MatchingWeights(
        priority=10,
        coverage=30,
        geography=20,
        time=10,
        condition=10,
        educational_access=10,
        logistics=10,
    )
    evaluation = evaluate_match(_need(), _donation(quantity_available=25), weights=custom)
    assert evaluation is not None
    assert 0 <= evaluation.score <= 100
    assert evaluation.factors["coverage_ratio"] == 0.5
