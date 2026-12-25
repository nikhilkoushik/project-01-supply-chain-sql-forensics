from datetime import datetime, timedelta

import pytest

from engine.policy_engine import (
    get_rule,
    evaluate_percentage,
    evaluate_first_goods_receipt,
)


ASSESSMENT_DATE = "2026-12-09"


@pytest.fixture
def procurement_rule():
    return get_rule(
        domain="bpi",
        rule_id="BP-GR-001",
        on_date=ASSESSMENT_DATE,
    )


@pytest.fixture
def delivery_rule():
    return get_rule(
        domain="olist",
        rule_id="OL-DEL-001",
        on_date=ASSESSMENT_DATE,
    )


@pytest.mark.parametrize(
    "offset_seconds, expected_decision",
    [
        (-1, "meets_target"),
        (0, "meets_target"),
        (1, "below_target"),
        (4, "below_target"),
        (5, "below_target"),
    ],
)
def test_precise_procurement_boundary(
    procurement_rule,
    offset_seconds,
    expected_decision,
):
    start = datetime(2019, 1, 1, 9, 0)

    end = start + timedelta(
        days=12,
        seconds=offset_seconds,
    )

    result = evaluate_first_goods_receipt(
        rule=procurement_rule,
        category="STD_MATERIAL",
        po_created_at=start.isoformat(),
        first_gr_at=end.isoformat(),
    )

    assert result["decision"] == expected_decision


@pytest.mark.parametrize(
    "invalid_operator",
    ["=>", "==", "!=", "", None],
)
def test_invalid_percentage_operator(
    delivery_rule,
    invalid_operator,
):
    invalid_rule = {
        **delivery_rule,
        "operator": invalid_operator,
    }

    with pytest.raises(ValueError):
        evaluate_percentage(
            rule=invalid_rule,
            numerator=93,
            denominator=100,
        )


def test_invalid_procurement_operator(
    procurement_rule,
):
    invalid_rule = {
        **procurement_rule,
        "operator": ">=",
    }

    with pytest.raises(ValueError):
        evaluate_first_goods_receipt(
            rule=invalid_rule,
            category="STD_MATERIAL",
            po_created_at="2019-01-01T09:00:00",
            first_gr_at="2019-01-10T09:00:00",
        )
