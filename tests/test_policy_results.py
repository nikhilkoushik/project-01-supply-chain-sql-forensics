import json

from decimal import Decimal

import pytest

from pydantic import ValidationError

from engine.policy_engine import get_rule

from engine.policy_results import (
    PercentageAssessment,
    ProcurementAssessment,
    build_percentage_assessment,
    build_procurement_assessment,
    policy_fingerprint,
)


ASSESSMENT_DATE = "2026-12-09"


@pytest.fixture
def delivery_rule():

    return get_rule(
        "olist",
        "OL-DEL-001",
        ASSESSMENT_DATE,
    )


@pytest.fixture
def procurement_rule():

    return get_rule(
        "bpi",
        "BP-GR-001",
        ASSESSMENT_DATE,
    )


@pytest.fixture
def procurement_summary():

    return {
        "total_cases": 220186,
        "valid_cases": 206275,
        "within_target": 112824,
        "above_target": 93451,
        "insufficient_evidence": 13911,
    }


def test_delivery_contract(delivery_rule):

    result = build_percentage_assessment(
        delivery_rule,
        ASSESSMENT_DATE,
        96470,
        89936,
        "2016-09-15",
        "2018-08-29",
    )

    payload = json.loads(
        result.model_dump_json()
    )

    assert payload["schema_version"] == "1.0"

    assert payload["decision"] == "below_target"

    assert payload["observed"] == "93.2269"

    assert payload["gap_percentage_points"] == "-3.7731"

    assert payload["evidence"]["eligible"] == 96470

    assert (
        payload["policy"]["rule"]["approval_status"]
        == "simulated"
    )

    restored = PercentageAssessment.model_validate_json(
        result.model_dump_json()
    )

    assert restored == result


def test_seller_contract():

    rule = get_rule(
        "olist",
        "OL-SHP-001",
        ASSESSMENT_DATE,
    )

    result = build_percentage_assessment(
        rule,
        ASSESSMENT_DATE,
        99000,
        90087,
    )

    assert result.observed == Decimal("90.997")

    assert result.population_unit == "seller_order_pair"

    assert result.source == (
        "olist.v_seller_order_policy_kpi"
    )

    assert result.evidence.coverage_start is None


def test_zero_denominator(delivery_rule):

    result = build_percentage_assessment(
        delivery_rule,
        ASSESSMENT_DATE,
        0,
        0,
    )

    assert result.decision == "insufficient_data"

    assert result.observed is None

    assert result.gap_percentage_points is None

    assert result.reason is not None

    assert result.policy.rule.id == "OL-DEL-001"


def test_zero_successes_is_not_missing(delivery_rule):

    result = build_percentage_assessment(
        delivery_rule,
        ASSESSMENT_DATE,
        100,
        0,
    )

    assert result.decision == "below_target"

    assert result.observed == Decimal("0")

    assert result.reason is None


@pytest.mark.parametrize(
    "eligible,on_time",
    [
        (-1, 0),
        (100, -1),
        (100, 101),
        (True, 0),
    ],
)
def test_invalid_counts(
    delivery_rule,
    eligible,
    on_time,
):

    with pytest.raises(ValidationError):

        build_percentage_assessment(
            delivery_rule,
            ASSESSMENT_DATE,
            eligible,
            on_time,
        )


def test_tampered_result_rejected(delivery_rule):

    result = build_percentage_assessment(
        delivery_rule,
        ASSESSMENT_DATE,
        100,
        93,
    )

    payload = result.model_dump(mode="json")

    payload["decision"] = "meets_target"

    with pytest.raises(ValidationError):

        PercentageAssessment.model_validate(
            payload
        )


def test_policy_fingerprint(delivery_rule):

    original_hash = policy_fingerprint(
        delivery_rule
    )

    changed = delivery_rule.copy()

    changed["target"] = Decimal("95")

    assert len(original_hash) == 64

    assert original_hash != policy_fingerprint(
        changed
    )

    assert original_hash == policy_fingerprint(
        delivery_rule.copy()
    )


def test_policy_date_rejected(delivery_rule):

    with pytest.raises(ValidationError):

        build_percentage_assessment(
            delivery_rule,
            "2018-01-01",
            100,
            93,
        )


def test_procurement_contract(
    procurement_rule,
    procurement_summary,
):

    result = build_procurement_assessment(
        procurement_rule,
        ASSESSMENT_DATE,
        procurement_summary,
    )

    assert result.evidence.total_cases == 220186

    assert result.evidence.valid_cases == 206275

    assert result.within_target_percentage == round(
        Decimal(112824) * 100 / Decimal(206275),
        4,
    )

    payload = json.loads(
        result.model_dump_json()
    )

    assert "decision" not in payload

    assert payload["kind"] == "procurement_summary"

    restored = ProcurementAssessment.model_validate_json(
        result.model_dump_json()
    )

    assert restored == result


def test_procurement_no_valid_cases(procurement_rule):

    result = build_procurement_assessment(
        procurement_rule,
        ASSESSMENT_DATE,
        {
            "total_cases": 10,
            "valid_cases": 0,
            "within_target": 0,
            "above_target": 0,
            "insufficient_evidence": 10,
        },
    )

    assert result.within_target_percentage is None

    assert result.above_target_percentage is None


@pytest.mark.parametrize(
    "field",
    [
        "total_cases",
        "above_target",
    ],
)
def test_procurement_reconciliation_rejected(
    procurement_rule,
    procurement_summary,
    field,
):

    procurement_summary[field] += 1

    with pytest.raises(ValidationError):

        build_procurement_assessment(
            procurement_rule,
            ASSESSMENT_DATE,
            procurement_summary,
        )
