"""Historical database and policy consistency tests."""

import os
from collections import Counter
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from engine.policy_engine import (
    get_rule,
    evaluate_percentage,
    evaluate_first_goods_receipt,
)

from engine.procurement_service import (
    procurement_target_seconds,
    summarize_procurement,
)


EXPECTED_DATABASE = "supply_chain_forensics_dev"
EXPECTED_READER = "sc_policy_reader"

POLICY_REFERENCE_DATE = "2026-12-09"

BATCH_SIZE = 2000


@pytest.fixture(scope="module")
def database_connection():

    database_url = os.environ.get(
        "FORENSICS_TEST_DATABASE_URL"
    )

    if not database_url:
        pytest.skip(
            "Set FORENSICS_TEST_DATABASE_URL "
            "to run database integration tests."
        )

    url = make_url(database_url)

    if url.database != EXPECTED_DATABASE:
        pytest.fail(
            "Integration tests must target "
            "the isolated development database."
        )

    if url.username != EXPECTED_READER:
        pytest.fail(
            "Integration tests require "
            "the restricted reader account."
        )

    db_engine = create_engine(
        url,
        connect_args={"connect_timeout": 5},
    )

    try:
        with db_engine.connect() as connection:

            connection.exec_driver_sql(
                "SET TRANSACTION ISOLATION LEVEL "
                "REPEATABLE READ, READ ONLY"
            )

            identity = connection.execute(
                text("""
                    SELECT
                        current_database()
                            AS database_name,
                        current_user
                            AS role_name,
                        current_setting(
                            'transaction_read_only'
                        ) AS read_only,
                        current_setting(
                            'transaction_isolation'
                        ) AS isolation_level
                """)
            ).mappings().one()

            assert (
                identity["database_name"]
                == EXPECTED_DATABASE
            )

            assert (
                identity["role_name"]
                == EXPECTED_READER
            )

            assert identity["read_only"] == "on"

            assert (
                identity["isolation_level"]
                == "repeatable read"
            )

            yield connection

    finally:
        db_engine.dispose()


def test_olist_delivery_policy_against_database(
    database_connection,
):

    result = database_connection.execute(
        text("""
            SELECT
                COUNT(*) AS eligible,
                COUNT(*) FILTER (
                    WHERE order_delivered_customer_date::date
                        <= order_estimated_delivery_date::date
                ) AS on_time
            FROM olist.orders
            WHERE order_status = 'delivered'
              AND order_delivered_customer_date IS NOT NULL
              AND order_estimated_delivery_date IS NOT NULL
        """)
    ).mappings().one()

    rule = get_rule(
        domain="olist",
        rule_id="OL-DEL-001",
        on_date=POLICY_REFERENCE_DATE,
    )

    assessment = evaluate_percentage(
        rule,
        int(result["on_time"]),
        int(result["eligible"]),
    )

    assert assessment["decision"] == "below_target"

    observed = Decimal(
        str(assessment["observed"])
    )

    assert observed.quantize(
        Decimal("0.01")
    ) == Decimal("93.23")


def test_olist_seller_policy_against_database(
    database_connection,
):

    result = database_connection.execute(
        text("""
            SELECT
                eligible_seller_orders,
                on_time_seller_orders
            FROM olist.v_seller_order_policy_kpi
        """)
    ).mappings().one()

    rule = get_rule(
        domain="olist",
        rule_id="OL-SHP-001",
        on_date=POLICY_REFERENCE_DATE,
    )

    assessment = evaluate_percentage(
        rule,
        int(result["on_time_seller_orders"]),
        int(result["eligible_seller_orders"]),
    )

    assert assessment["decision"] == "below_target"

    observed = Decimal(
        str(assessment["observed"])
    )

    assert observed.quantize(
        Decimal("0.01")
    ) == Decimal("91.00")


def test_bpi_population_reconciliation(
    database_connection,
):

    rule = get_rule(
        domain="bpi",
        rule_id="BP-GR-001",
        on_date=POLICY_REFERENCE_DATE,
    )

    summary = summarize_procurement(
        connection=database_connection,
        rule=rule,
    )

    assert summary["total_cases"] == 220186

    assert summary["valid_cases"] == 206275

    assert summary["within_target"] == 112824

    assert summary["above_target"] == 93451

    assert summary["insufficient_evidence"] == 13911

    assert summary["total_cases"] == (
        summary["valid_cases"]
        + summary["insufficient_evidence"]
    )

    assert summary["valid_cases"] == (
        summary["within_target"]
        + summary["above_target"]
    )


def test_bpi_sql_python_policy_consistency(
    database_connection,
):

    rule = get_rule(
        domain="bpi",
        rule_id="BP-GR-001",
        on_date=POLICY_REFERENCE_DATE,
    )

    target_seconds = procurement_target_seconds(
        rule
    )

    query = text("""
        SELECT
            case_id,
            policy_category,
            po_created_at,
            first_gr_at,
            evidence_status,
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
    """).execution_options(
        yield_per=BATCH_SIZE
    )

    counts = Counter()

    result = database_connection.execute(
        query,
        {"target_seconds": target_seconds},
    )

    try:
        for row in result.mappings():

            po_created_at = (
                row["po_created_at"].isoformat()
                if row["po_created_at"] is not None
                else None
            )

            first_gr_at = (
                row["first_gr_at"].isoformat()
                if row["first_gr_at"] is not None
                else None
            )

            python_result = evaluate_first_goods_receipt(
                rule=rule,
                category=row["policy_category"],
                po_created_at=po_created_at,
                first_gr_at=first_gr_at,
            )

            python_decision = python_result["decision"]

            assert python_decision == row["sql_decision"], (
                f"Case: {row['case_id']}; "
                f"Evidence: {row['evidence_status']}; "
                f"Elapsed seconds: "
                f"{row['first_receipt_elapsed_seconds']}; "
                f"SQL: {row['sql_decision']}; "
                f"Python: {python_decision}"
            )

            counts[python_decision] += 1

    finally:
        result.close()

    summary = summarize_procurement(
        connection=database_connection,
        rule=rule,
    )

    assert sum(counts.values()) == 220186

    assert sum(counts.values()) == (
        summary["total_cases"]
    )

    assert counts["meets_target"] == (
        summary["within_target"]
    )

    assert counts["below_target"] == (
        summary["above_target"]
    )

    assert counts["insufficient_data"] == (
        summary["insufficient_evidence"]
    )

    print("\nFull-population reconciliation:")
    print("Cases evaluated:", sum(counts.values()))
    print("Within target:", counts["meets_target"])
    print("Above target:", counts["below_target"])
    print(
        "Insufficient evidence:",
        counts["insufficient_data"],
    )
    print("SQL/Python decision mismatches: 0")
