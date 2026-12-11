"""Declarative override rule DSL evaluator."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from modules.decision.models import AdvisoryOverride
from shared.exceptions import AppError

ALLOWED_FIELDS = {
    "max_precip_prob_48h",
    "max_precip_mm_48h",
    "temp_max_c",
    "temp_min_c",
    "temp_avg_c",
    "wind_speed_ms",
    "humidity_pct",
    "solar_rad_mj",
    "et0_mm",
    "etc_mm",
}

OPERATORS: dict[str, Callable[[float, float], bool]] = {
    ">=": lambda a, b: a >= b,
    ">": lambda a, b: a > b,
    "<=": lambda a, b: a <= b,
    "<": lambda a, b: a < b,
    "==": lambda a, b: a == b,
    "!=": lambda a, b: a != b,
}


class RuleEvaluationError(AppError):
    """Raised when an advisory_overrides condition_json or action_json is malformed."""

    def __init__(self, message: str) -> None:
        super().__init__(message=message, code="rule_evaluation_error", status_code=500)


@dataclass(frozen=True)
class OverrideMatch:
    """First matching override rule and its action specification."""

    rule_id: str
    name_ar: str
    name_en: str
    priority: int
    action: str
    water_liters_multiplier: float | None
    time_window: str | None
    # Snapshot of the matched rule's condition and context for auditability.
    details: dict[str, Any]


def _eval_clause(clause: dict[str, Any], context: dict[str, float]) -> bool:
    if not isinstance(clause, dict):
        raise RuleEvaluationError("Condition clause must be a JSON object.")

    field = clause.get("field")
    op = clause.get("op")
    value = clause.get("value")

    if not isinstance(field, str) or field not in ALLOWED_FIELDS:
        raise RuleEvaluationError(f"Unsupported condition field: {field!r}")
    if not isinstance(op, str) or op not in OPERATORS:
        raise RuleEvaluationError(f"Unsupported condition operator: {op!r}")
    if not isinstance(value, int | float):
        raise RuleEvaluationError(f"Condition value must be numeric, got: {value!r}")

    actual = context.get(field)
    if actual is None:
        return False
    return OPERATORS[op](float(actual), float(value))


def _eval_condition(condition: dict[str, Any], context: dict[str, float]) -> bool:
    if not isinstance(condition, dict) or not condition:
        raise RuleEvaluationError("Condition JSON must be a non-empty object.")

    if "all" in condition:
        clauses = condition["all"]
        if not isinstance(clauses, list) or not clauses:
            raise RuleEvaluationError("'all' condition must be a non-empty list.")
        return all(_eval_clause(c, context) for c in clauses)

    if "any" in condition:
        clauses = condition["any"]
        if not isinstance(clauses, list) or not clauses:
            raise RuleEvaluationError("'any' condition must be a non-empty list.")
        return any(_eval_clause(c, context) for c in clauses)

    raise RuleEvaluationError("Condition JSON must contain 'all' or 'any'.")


def evaluate_overrides(
    rules: list[AdvisoryOverride],
    context: dict[str, float],
) -> OverrideMatch | None:
    """Evaluate active override rules sorted by priority ASC; first match wins."""
    sorted_rules = sorted(
        (r for r in rules if r.is_active),
        key=lambda r: r.priority,
    )

    for rule in sorted_rules:
        if _eval_condition(rule.condition_json, context):
            action_json = rule.action_json
            action = action_json.get("action")
            if not isinstance(action, str):
                raise RuleEvaluationError(
                    f"Rule {rule.rule_id} missing string 'action' in action_json."
                )

            mult_raw = action_json.get("water_liters_multiplier")
            multiplier = float(mult_raw) if isinstance(mult_raw, int | float) else None
            tw_raw = action_json.get("time_window")
            time_window = str(tw_raw) if isinstance(tw_raw, str) else None

            return OverrideMatch(
                rule_id=rule.rule_id,
                name_ar=rule.name_ar,
                name_en=rule.name_en,
                priority=rule.priority,
                action=action.lower(),
                water_liters_multiplier=multiplier,
                time_window=time_window,
                details={
                    "rule_id": rule.rule_id,
                    "priority": rule.priority,
                    "condition": rule.condition_json,
                    "action": rule.action_json,
                    "matched_context": context,
                },
            )
    return None
