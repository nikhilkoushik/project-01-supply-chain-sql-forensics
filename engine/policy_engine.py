"""Pure-Python, read-only sample evaluator; no LLM or database connection required."""
from datetime import datetime, date
from pathlib import Path
import json

from decimal import Decimal

from engine.policy_schema import (
    PercentagePolicy,
    ProcurementPolicy,
    validate_configuration,
    validate_rule,
    validate_rule_collection,
    policy_to_dict,
)

RULES_PATH = Path(__file__).resolve().parents[1] / "rules" / "policy_rules.json"


def load_rules(path=RULES_PATH):
    with open(path, encoding="utf-8") as file:
        payload = json.load(
            file,
            parse_float=Decimal,
        )

    configuration = validate_configuration(payload)

    return [
        policy_to_dict(rule)
        for rule in configuration.rules
    ]


def get_rule(domain, rule_id, on_date, rules=None):
    if rules is None:
        rules = load_rules()
    else:
        rules = [
            policy_to_dict(rule)
            for rule in validate_rule_collection(rules)
        ]
    date_value = date.fromisoformat(on_date)
    matches = [r for r in rules if r["domain"] == domain and r["id"] == rule_id
               and date.fromisoformat(r["effective_from"]) <= date_value
               and (r.get("effective_to") is None or date_value <= date.fromisoformat(r["effective_to"]))]
    if len(matches) != 1:
        raise ValueError("Expected exactly one applicable version of this domain-specific rule")
    return matches[0]


def evaluate_percentage(rule, numerator, denominator):

    validated = validate_rule(rule)

    if not isinstance(validated, PercentagePolicy):
        raise ValueError("Rule is not a percentage KPI")

    rule = policy_to_dict(validated)
    if rule["unit"] != "percent":
        raise ValueError("Rule is not a percentage KPI")

    operator = rule.get("operator")

    if operator not in (">=", "<="):
        raise ValueError(
            f"Unsupported percentage policy operator: {operator!r}"
        )
    if not isinstance(numerator, int) or isinstance(numerator, bool) or not isinstance(denominator, int) or isinstance(denominator, bool):
        return {"decision": "insufficient_data", "reason": "Counts must be integers"}
    if denominator < rule.get("min_sample", 1) or numerator < 0 or numerator > denominator:
        return {"decision": "insufficient_data", "reason": "Missing or invalid KPI population"}
    scaled_numerator = Decimal(100) * numerator

    threshold = rule["target"] * denominator

    observed = scaled_numerator / Decimal(denominator)
    if operator == ">=":
        passed = scaled_numerator >= threshold
    else:
        passed = scaled_numerator <= threshold
    return {"decision": "meets_target" if passed else "below_target", "observed": float(round(observed, 4)), "target": rule["target"], "gap_percentage_points": float(round(observed - rule["target"], 4)), "rule_id": rule["id"], "policy_version": rule["policy_version"], "policy_status": rule["approval_status"]}


def evaluate_first_goods_receipt(rule, category, po_created_at, first_gr_at):

    validated = validate_rule(rule)

    if not isinstance(validated, ProcurementPolicy):
        raise ValueError("Incorrect domain or rule unit")

    rule = policy_to_dict(validated)
    if rule["domain"] != "bpi" or rule["unit"] != "calendar_days":
        raise ValueError("Incorrect domain or rule unit")

    operator = rule["operator"]

    if operator != "<=":
        raise ValueError(
            f"Unsupported procurement policy operator: {operator!r}"
        )
    if category is None:
        return {"decision": "insufficient_data", "reason": "Missing category"}
    if category != rule["scope"]:
        return {"decision": "not_applicable", "reason": "Category outside policy scope"}
    if not po_created_at or not first_gr_at:
        return {"decision": "insufficient_data", "reason": "Missing event timestamp"}
    try:
        start, end = datetime.fromisoformat(po_created_at), datetime.fromisoformat(first_gr_at)
        # Both timestamps must use compatible timezone conventions.
        duration = end - start

        elapsed_seconds = (
            Decimal(duration.days) * Decimal(86400)
            + Decimal(duration.seconds)
            + Decimal(duration.microseconds)
              / Decimal(1000000)
        )

        elapsed = elapsed_seconds / Decimal(86400)
    except (ValueError, TypeError):
        return {"decision": "insufficient_data", "reason": "Invalid or incomparable timestamps"}
    if elapsed < 0:
        return {"decision": "insufficient_data", "reason": "Goods receipt predates purchase order"}
    decision = (
        "meets_target"
        if elapsed_seconds <= rule["target"] * Decimal(86400)
        else "below_target"
    )
    return {"decision": decision, "elapsed_calendar_days": float(round(elapsed, 4)), "target": rule["target"], "rule_id": rule["id"], "policy_version": rule["policy_version"], "policy_status": rule["approval_status"]}
