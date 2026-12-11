from uuid import uuid4

import pytest

from modules.decision.models import AdvisoryOverride
from modules.decision.overrides import RuleEvaluationError, evaluate_overrides
from tests.conftest import _seed_override_rules


def test_each_seeded_override_rule_fires_and_priority_respected() -> None:
    """Each seeded rule (R1-R4) fires correctly and lower priority wins."""
    rules = _seed_override_rules()

    # R1 (priority 10) beats R2 (20) and R3 (30) when both heavy rain and heat apply
    m1 = evaluate_overrides(
        rules,
        {"max_precip_prob_48h": 75.0, "temp_max_c": 40.0, "wind_speed_ms": 10.0},
    )
    assert m1 is not None
    assert m1.rule_id == "rain_heavy_48h"
    assert m1.action == "postpone"
    assert m1.water_liters_multiplier == 0.0

    # R2 (priority 20)
    m2 = evaluate_overrides(
        rules,
        {"max_precip_prob_48h": 40.0, "temp_max_c": 30.0, "wind_speed_ms": 3.0},
    )
    assert m2 is not None
    assert m2.rule_id == "rain_light_48h"
    assert m2.action == "reduce"
    assert m2.water_liters_multiplier == 0.5

    # R3 (priority 30)
    m3 = evaluate_overrides(
        rules,
        {"max_precip_prob_48h": 10.0, "temp_max_c": 39.0, "wind_speed_ms": 9.0},
    )
    assert m3 is not None
    assert m3.rule_id == "heat_stress"
    assert m3.time_window == "early_morning"

    # R4 (priority 40)
    m4 = evaluate_overrides(
        rules,
        {"max_precip_prob_48h": 10.0, "temp_max_c": 28.0, "wind_speed_ms": 8.5},
    )
    assert m4 is not None
    assert m4.rule_id == "high_wind"
    assert m4.time_window == "evening"


def test_override_no_match_returns_none() -> None:
    """When no rule condition matches, evaluate_overrides returns None."""
    rules = _seed_override_rules()
    assert (
        evaluate_overrides(
            rules,
            {"max_precip_prob_48h": 5.0, "temp_max_c": 25.0, "wind_speed_ms": 2.5},
        )
        is None
    )


def test_override_any_condition_and_malformed_raises() -> None:
    """'any' combinator works and malformed DSL raises RuleEvaluationError."""
    any_rule = AdvisoryOverride(
        id=uuid4(),
        rule_id="any_test",
        name_ar="اختبار",
        name_en="Any test",
        priority=1,
        is_active=True,
        condition_json={"any": [{"field": "temp_max_c", "op": ">", "value": 42}]},
        action_json={"action": "SKIP"},
    )
    match = evaluate_overrides([any_rule], {"temp_max_c": 43.0})
    assert match is not None and match.action == "skip"

    bad_rule = AdvisoryOverride(
        id=uuid4(),
        rule_id="bad_rule",
        name_ar="خطأ",
        name_en="Bad",
        priority=1,
        is_active=True,
        condition_json={"all": [{"field": "unknown_field", "op": ">=", "value": 1}]},
        action_json={"action": "SKIP"},
    )
    with pytest.raises(RuleEvaluationError):
        evaluate_overrides([bad_rule], {"temp_max_c": 25.0})
