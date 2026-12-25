"""Reusable, deterministic procurement assessment service."""

from decimal import Decimal

from sqlalchemy import text


SECONDS_PER_DAY = Decimal("86400")


from engine.policy_schema import (
    ProcurementPolicy,
    validate_rule,
)


def procurement_target_seconds(rule):
    """Validate the policy and convert days to seconds."""

    validated = validate_rule(rule)

    if not isinstance(validated, ProcurementPolicy):
        raise ValueError("Unsupported procurement policy")

    return validated.target * SECONDS_PER_DAY


def summarize_procurement(connection, rule, case_ids=None):
    """Return procurement policy counts without modifying data."""

    target_seconds = procurement_target_seconds(rule)

    parameters = {
        "target_seconds": target_seconds,
    }

    case_filter = ""

    if case_ids is not None:
        case_filter = "WHERE case_id = ANY(:case_ids)"
        parameters["case_ids"] = list(case_ids)

    query = text(f"""
        WITH classified AS (
            SELECT
                CASE
                    WHEN evidence_status
                         IS DISTINCT FROM 'valid'
                        THEN 'insufficient_data'

                    WHEN first_receipt_elapsed_seconds IS NULL
                        THEN 'insufficient_data'

                    WHEN first_receipt_elapsed_seconds < 0
                        THEN 'insufficient_data'

                    WHEN first_receipt_elapsed_seconds
                         <= :target_seconds
                        THEN 'meets_target'

                    ELSE 'below_target'
                END AS decision

            FROM bpi2019.v_standard_first_receipt_policy

            {case_filter}
        )
        SELECT
            COUNT(*) AS total_cases,

            COUNT(*) FILTER (
                WHERE decision IN (
                    'meets_target',
                    'below_target'
                )
            ) AS valid_cases,

            COUNT(*) FILTER (
                WHERE decision = 'meets_target'
            ) AS within_target,

            COUNT(*) FILTER (
                WHERE decision = 'below_target'
            ) AS above_target,

            COUNT(*) FILTER (
                WHERE decision = 'insufficient_data'
            ) AS insufficient_evidence

        FROM classified
    """)

    row = connection.execute(
        query,
        parameters,
    ).mappings().one()

    result = {
        key: int(value)
        for key, value in row.items()
    }

    if result["total_cases"] != (
        result["valid_cases"]
        + result["insufficient_evidence"]
    ):
        raise RuntimeError(
            "Procurement population reconciliation failed"
        )

    if result["valid_cases"] != (
        result["within_target"]
        + result["above_target"]
    ):
        raise RuntimeError(
            "Procurement classification reconciliation failed"
        )

    return result
