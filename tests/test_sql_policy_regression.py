import getpass
import os
from datetime import datetime, timedelta, timezone
from uuid import uuid4
from decimal import Decimal

import pytest

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, make_url

from engine.policy_engine import get_rule


@pytest.fixture(scope="module")
def dev_connection():

    configured_url = os.environ.get(
        "FORENSICS_SQL_TEST_DATABASE_URL"
    )

    if configured_url:
        database_url = make_url(configured_url)
    else:
        database_url = URL.create(
            drivername="postgresql+psycopg",
            username=getpass.getuser(),
            database="supply_chain_forensics_dev",
        )

    if database_url.database != "supply_chain_forensics_dev":
        raise RuntimeError(
            "Unsafe database: development only."
        )

    engine = create_engine(database_url)

    try:
        with engine.connect() as connection:
            transaction = connection.begin()

            try:
                database = connection.scalar(
                    text("SELECT current_database()")
                )

                if database != "supply_chain_forensics_dev":
                    raise RuntimeError(
                        "Unsafe database: development only."
                    )

                is_owner = connection.scalar(
                    text("""
                        SELECT
                            current_user = session_user
                            AND current_user =
                                pg_get_userbyid(datdba)
                        FROM pg_database
                        WHERE datname = current_database()
                    """)
                )

                if not is_owner:
                    raise RuntimeError(
                        "SQL regression tests require "
                        "the development database owner."
                    )

                yield connection

            finally:
                transaction.rollback()

    finally:
        engine.dispose()


@pytest.fixture(scope="module")
def synthetic_cases(dev_connection):

    prefix = f"regression_{uuid4().hex}"

    start = datetime(
        2019, 1, 1, 9, 0,
        tzinfo=timezone.utc,
    )

    deadline = start + timedelta(days=12)

    scenarios = [
        ("early", start, deadline - timedelta(seconds=1)),
        ("exact", start, deadline),
        ("microsecond_late", start,
         deadline + timedelta(microseconds=1)),
        ("late_1", start, deadline + timedelta(seconds=1)),
        ("late_4", start, deadline + timedelta(seconds=4)),
        ("late_5", start, deadline + timedelta(seconds=5)),
        ("missing_receipt", start, None),
        ("missing_po", None, deadline),
    ]

    case_ids = {}
    cases = []
    events = []

    for name, po_created, receipt in scenarios:

        case_id = f"{prefix}_{name}"
        case_ids[name] = case_id

        cases.append({
            "case_id": case_id,
            "item_type": "Standard",
        })

        if po_created is not None:
            events.append({
                "case_id": case_id,
                "event_position": 1,
                "activity": "Create Purchase Order Item",
                "event_timestamp": po_created,
            })

        if receipt is not None:
            events.append({
                "case_id": case_id,
                "event_position": 2,
                "activity": "Record Goods Receipt",
                "event_timestamp": receipt,
            })

    dev_connection.execute(
        text("""
            INSERT INTO bpi2019.procurement_cases
                (case_id, item_type)
            VALUES
                (:case_id, :item_type)
        """),
        cases,
    )

    dev_connection.execute(
        text("""
            INSERT INTO bpi2019.procurement_events
                (
                    event_number,
                    case_id,
                    event_position,
                    activity,
                    event_timestamp
                )
            OVERRIDING SYSTEM VALUE
            VALUES
                (
                    :event_number,
                    :case_id,
                    :event_position,
                    :activity,
                    :event_timestamp
                )
        """),
        [
            {"event_number": -i, **event}
            for i, event in enumerate(events, start=1)
        ],
    )

    return case_ids


@pytest.fixture(scope="module")
def policy_results(dev_connection, synthetic_cases):

    rule = get_rule(
        domain="bpi",
        rule_id="BP-GR-001",
        on_date="2026-12-09",
    )

    target_seconds = Decimal(str(rule["target"])) * Decimal("86400")

    rows = dev_connection.execute(
        text("""
            SELECT
                case_id,
                evidence_status,
                first_receipt_lead_days,
                first_receipt_elapsed_seconds,
                CASE
                    WHEN evidence_status <> 'valid'
                        THEN 'insufficient_data'
                    WHEN first_receipt_elapsed_seconds <= :target_seconds
                        THEN 'meets_target'
                    ELSE 'below_target'
                END AS decision
            FROM bpi2019.v_standard_first_receipt_policy
            WHERE case_id = ANY(:case_ids)
        """),
        {
            "target_seconds": target_seconds,
            "case_ids": list(synthetic_cases.values()),
        },
    ).mappings().all()

    return {
        row["case_id"]: row
        for row in rows
    }


@pytest.mark.parametrize(
    "scenario, expected_decision",
    [
        ("early", "meets_target"),
        ("exact", "meets_target"),
        ("microsecond_late", "below_target"),
        ("late_1", "below_target"),
        ("late_4", "below_target"),
        ("late_5", "below_target"),
        ("missing_receipt", "insufficient_data"),
        ("missing_po", "insufficient_data"),
    ],
)
def test_sql_policy_boundary(
    synthetic_cases,
    policy_results,
    scenario,
    expected_decision,
):

    case_id = synthetic_cases[scenario]

    result = policy_results[case_id]

    assert result["decision"] == expected_decision, (
        f"Scenario: {scenario}; "
        f"duration: {result['first_receipt_lead_days']}; "
        f"actual: {result['decision']}; "
        f"expected: {expected_decision}"
    )


@pytest.mark.parametrize(
    "target_days, expected_within, expected_above",
    [
        (10, 0, 6),
        (12, 2, 4),
        (15, 6, 0),
    ],
)
def test_procurement_service_dynamic_threshold(
    dev_connection,
    synthetic_cases,
    target_days,
    expected_within,
    expected_above,
):
    from engine.procurement_service import (
        summarize_procurement,
    )

    rule = get_rule(
        domain="bpi",
        rule_id="BP-GR-001",
        on_date="2026-12-09",
    )

    scenario_rule = {
        **rule,
        "target": target_days,
    }

    result = summarize_procurement(
        connection=dev_connection,
        rule=scenario_rule,
        case_ids=list(synthetic_cases.values()),
    )

    assert result == {
        "total_cases": 8,
        "valid_cases": 6,
        "within_target": expected_within,
        "above_target": expected_above,
        "insufficient_evidence": 2,
    }


@pytest.mark.parametrize("target_days", [10, 12, 15])
def test_sql_python_decision_parity(
    dev_connection,
    synthetic_cases,
    target_days,
):
    from engine.policy_engine import (
        evaluate_first_goods_receipt,
    )

    from engine.procurement_service import (
        summarize_procurement,
        procurement_target_seconds,
    )

    rule = get_rule(
        domain="bpi",
        rule_id="BP-GR-001",
        on_date="2026-12-09",
    )

    rule = {
        **rule,
        "target": target_days,
    }

    case_ids = list(synthetic_cases.values())

    rows = dev_connection.execute(
        text("""
            SELECT
                case_id,
                policy_category,
                po_created_at,
                first_gr_at,
                first_receipt_elapsed_seconds,

                CASE
                    WHEN evidence_status
                         IS DISTINCT FROM 'valid'
                        THEN 'insufficient_data'

                    WHEN first_receipt_elapsed_seconds
                         IS NULL
                        THEN 'insufficient_data'

                    WHEN first_receipt_elapsed_seconds < 0
                        THEN 'insufficient_data'

                    WHEN first_receipt_elapsed_seconds
                         <= :target_seconds
                        THEN 'meets_target'

                    ELSE 'below_target'
                END AS sql_decision

            FROM bpi2019.v_standard_first_receipt_policy

            WHERE case_id = ANY(:case_ids)
        """),
        {
            "target_seconds": procurement_target_seconds(rule),
            "case_ids": case_ids,
        },
    ).mappings().all()

    assert len(rows) == 8

    counts = {
        "meets_target": 0,
        "below_target": 0,
        "insufficient_data": 0,
    }

    for row in rows:

        start = row["po_created_at"]
        end = row["first_gr_at"]

        python_result = evaluate_first_goods_receipt(
            rule=rule,
            category=row["policy_category"],
            po_created_at=(
                start.isoformat()
                if start is not None
                else None
            ),
            first_gr_at=(
                end.isoformat()
                if end is not None
                else None
            ),
        )

        python_decision = python_result["decision"]

        assert python_decision == row["sql_decision"], (
            f"Decision mismatch for {row['case_id']}: "
            f"SQL={row['sql_decision']}, "
            f"Python={python_decision}"
        )

        counts[python_decision] += 1

    summary = summarize_procurement(
        connection=dev_connection,
        rule=rule,
        case_ids=case_ids,
    )

    assert summary["total_cases"] == len(rows)

    assert summary["within_target"] == (
        counts["meets_target"]
    )

    assert summary["above_target"] == (
        counts["below_target"]
    )

    assert summary["insufficient_evidence"] == (
        counts["insufficient_data"]
    )

    assert summary["valid_cases"] == (
        counts["meets_target"]
        + counts["below_target"]
    )
