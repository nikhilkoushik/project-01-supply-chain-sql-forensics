import json

from copy import deepcopy
from decimal import Decimal

import pytest

from pydantic import ValidationError

from engine.policy_engine import (
    RULES_PATH,
    load_rules,
    get_rule,
    evaluate_percentage,
    evaluate_first_goods_receipt,
)

from engine.procurement_service import (
    procurement_target_seconds,
)


def test_invalid_policy_file_is_rejected(tmp_path):

    payload = json.loads(
        RULES_PATH.read_text(encoding="utf-8")
    )

    payload["rules"][0]["target"] = 150

    path = tmp_path / "invalid_rules.json"

    path.write_text(
        json.dumps(payload),
        encoding="utf-8",
    )

    with pytest.raises(ValidationError):
        load_rules(path)


def test_percentage_evaluator_rejects_invalid_target():

    rule = get_rule(
        "olist", "OL-DEL-001", "2026-12-09"
    )

    rule["target"] = 150

    with pytest.raises(ValidationError):
        evaluate_percentage(rule, 97, 100)


def test_procurement_evaluator_requires_operator():

    rule = get_rule(
        "bpi", "BP-GR-001", "2026-12-09"
    )

    del rule["operator"]

    with pytest.raises(ValidationError):
        evaluate_first_goods_receipt(
            rule,
            "STD_MATERIAL",
            "2019-01-01T09:00:00",
            "2019-01-13T09:00:00",
        )


def test_procurement_service_rejects_invalid_scope():

    rule = get_rule(
        "bpi", "BP-GR-001", "2026-12-09"
    )

    rule["scope"] = "SERVICE"

    with pytest.raises(ValidationError):
        procurement_target_seconds(rule)


def test_supplied_overlapping_rules_are_rejected():

    rules = load_rules()

    duplicate = deepcopy(rules[2])

    duplicate["policy_version"] = "0.2"

    duplicate["effective_from"] = "2027-01-01"

    rules.append(duplicate)

    with pytest.raises(
        ValidationError,
        match="Overlapping policy periods",
    ):
        get_rule(
            "bpi",
            "BP-GR-001",
            "2026-12-09",
            rules=rules,
        )


@pytest.mark.parametrize(
    "assessment_date, expected_target",
    [
        ("2026-12-31", Decimal("12")),
        ("2027-01-01", Decimal("10")),
    ],
)
def test_policy_version_transition(
    assessment_date, expected_target
):

    rules = load_rules()

    previous = rules[2]

    previous["effective_to"] = "2026-12-31"

    current = deepcopy(previous)

    current["policy_version"] = "0.2"

    current["effective_from"] = "2027-01-01"

    current["effective_to"] = None

    current["target"] = Decimal("10")

    rules.append(current)

    selected = get_rule(
        "bpi",
        "BP-GR-001",
        assessment_date,
        rules=rules,
    )

    assert selected["target"] == expected_target


def test_fractional_duration_target():

    rule = get_rule(
        "bpi", "BP-GR-001", "2026-12-09"
    )

    rule["target"] = Decimal("10.5")

    assert procurement_target_seconds(rule) == (
        Decimal("907200")
    )


def test_microsecond_late_python():

    rule = get_rule(
        "bpi", "BP-GR-001", "2026-12-09"
    )

    result = evaluate_first_goods_receipt(
        rule,
        "STD_MATERIAL",
        "2019-01-01T09:00:00+00:00",
        "2019-01-13T09:00:00.000001+00:00",
    )

    assert result["decision"] == "below_target"
