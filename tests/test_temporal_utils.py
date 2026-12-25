from decimal import Decimal

import pytest

from engine.temporal_utils import (
    exact_elapsed_seconds,
)

from engine.policy_engine import (
    get_rule,
    evaluate_first_goods_receipt,
)


@pytest.mark.parametrize(
    "start, end, expected",
    [
        (
            "2026-01-01T09:00:00+05:30",
            "2026-01-02T09:00:00-06:00",
            "127800",
        ),
        (
            "2026-01-01T09:00:00+05:30",
            "2026-01-01T03:30:00Z",
            "0",
        ),
        (
            "2026-03-07T12:00:00-06:00",
            "2026-03-08T12:00:00-05:00",
            "82800",
        ),
        (
            "2026-10-31T12:00:00-05:00",
            "2026-11-01T12:00:00-06:00",
            "90000",
        ),
        (
            "2026-01-01T09:00:00",
            "2026-01-02T09:00:00",
            "86400",
        ),
        (
            "2026-01-01",
            "2026-01-02",
            "86400",
        ),
        (
            "2026-01-01T09:00:00Z",
            "2026-01-01T09:00:00.000001Z",
            "0.000001",
        ),
        (
            "2026-01-01T09:00:00Z",
            "2026-01-01T08:59:59.999999Z",
            "-0.000001",
        ),
        (
            "2026-01-01T09:00:00Z",
            "2026-01-13T09:00:00Z",
            "1036800",
        ),
    ],
)
def test_exact_elapsed_duration(
    start, end, expected
):

    assert exact_elapsed_seconds(
        start, end
    ) == Decimal(expected)


@pytest.mark.parametrize(
    "start, end",
    [
        (
            "2026-01-01T09:00:00",
            "2026-01-02T09:00:00Z",
        ),
        (
            "2026-01-01T09:00:00Z",
            "2026-01-02T09:00:00",
        ),
        ("invalid", "2026-01-02"),
        ("", "2026-01-02"),
        (None, "2026-01-02"),
        (123, "2026-01-02"),
        ("2026-02-30", "2026-03-01"),
    ],
)
def test_invalid_timestamp_pairs(start, end):

    with pytest.raises(ValueError):
        exact_elapsed_seconds(start, end)


@pytest.mark.parametrize(
    "start, end, expected",
    [
        (
            "2026-01-01T09:00:00+05:30",
            "2026-01-12T21:30:00-06:00",
            "meets_target",
        ),
        (
            "2026-01-01T09:00:00+05:30",
            "2026-01-12T21:30:00.000001-06:00",
            "below_target",
        ),
        (
            "2026-01-01T09:00:00Z",
            "2026-01-02T09:00:00",
            "insufficient_data",
        ),
        (
            "2026-01-01T09:00:00Z",
            "2026-01-01T08:59:59.999999Z",
            "insufficient_data",
        ),
    ],
)
def test_timezone_policy_decisions(
    start, end, expected
):

    rule = get_rule(
        "bpi",
        "BP-GR-001",
        "2026-12-09",
    )

    result = evaluate_first_goods_receipt(
        rule,
        "STD_MATERIAL",
        start,
        end,
    )

    assert result["decision"] == expected
