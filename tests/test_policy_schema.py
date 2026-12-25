import json

from copy import deepcopy
from datetime import date
from decimal import Decimal

import pytest

from pydantic import ValidationError

from engine.policy_engine import RULES_PATH

from engine.policy_schema import (
    PercentagePolicy,
    ProcurementPolicy,
    validate_configuration,
)


@pytest.fixture
def payload():

    return json.loads(
        RULES_PATH.read_text(encoding="utf-8")
    )


def test_existing_configuration_is_valid(payload):

    config = validate_configuration(payload)

    assert len(config.rules) == 3

    assert isinstance(
        config.rules[0], PercentagePolicy
    )

    assert isinstance(
        config.rules[2], ProcurementPolicy
    )

    assert config.rules[2].target == Decimal("12")


@pytest.mark.parametrize(
    "index, field, value",
    [
        (0, "target", 101),
        (0, "target", -1),
        (0, "target", True),
        (0, "target", "97"),
        (0, "target", float("nan")),
        (0, "target", float("inf")),
        (0, "operator", "=>"),
        (0, "min_sample", 0),
        (0, "min_sample", True),
        (0, "domain", "unknown"),
        (0, "policy_version", ""),
        (0, "approval_status", "unknown"),
        (0, "effective_from", "2026-02-30"),
        (0, "effective_to", "2025-12-31"),
        (0, "scope", "unknown"),
        (0, "scope", "eligible_distinct_seller_order_pairs"),
        (2, "target", -12),
        (2, "operator", ">="),
        (2, "unit", "hours"),
        (2, "required_fields", ["category"]),
        (2, "unexpected_field", "invalid"),
    ],
)
def test_invalid_policy_rejected(
    payload, index, field, value
):

    payload["rules"][index][field] = value

    with pytest.raises(ValidationError):
        validate_configuration(payload)


@pytest.mark.parametrize(
    "field",
    [
        "operator",
        "target",
        "scope",
        "effective_from",
        "policy_version",
        "approval_status",
        "required_fields",
    ],
)
def test_missing_required_field_rejected(
    payload, field
):

    del payload["rules"][2][field]

    with pytest.raises(ValidationError):
        validate_configuration(payload)


def test_duplicate_policy_version_rejected(payload):

    duplicate = deepcopy(payload["rules"][2])

    payload["rules"].append(duplicate)

    with pytest.raises(
        ValidationError,
        match="Duplicate policy version",
    ):
        validate_configuration(payload)


def test_overlapping_policy_versions_rejected(payload):

    new_rule = deepcopy(payload["rules"][2])

    new_rule["policy_version"] = "0.2"

    new_rule["effective_from"] = "2027-01-01"

    payload["rules"].append(new_rule)

    with pytest.raises(
        ValidationError,
        match="Overlapping policy periods",
    ):
        validate_configuration(payload)


def test_adjacent_policy_versions_accepted(payload):

    old_rule = payload["rules"][2]

    old_rule["effective_to"] = "2026-12-31"

    new_rule = deepcopy(old_rule)

    new_rule["policy_version"] = "0.2"
    new_rule["effective_from"] = "2027-01-01"
    new_rule["effective_to"] = None
    new_rule["target"] = 10

    payload["rules"].append(new_rule)

    config = validate_configuration(payload)

    assert len(config.rules) == 4

    assert config.rules[-1].target == Decimal("10")

    assert config.rules[-1].effective_from == date(
        2027, 1, 1
    )


def test_unsupported_schema_version_rejected(payload):

    payload["schema_version"] = "99.0"

    with pytest.raises(ValidationError):
        validate_configuration(payload)
