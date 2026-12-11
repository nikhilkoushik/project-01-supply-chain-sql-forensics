"""Reusable, deterministic procurement assessment service."""

from decimal import Decimal, InvalidOperation

from sqlalchemy import text


SECONDS_PER_DAY = Decimal("86400")


def procurement_target_seconds(rule):
    """Validate the procurement policy and convert days to seconds."""

    if (
        rule.get("domain") != "bpi"
        or rule.get("unit") != "calendar_days"
        or rule.get("operator") != "<="
        or rule.get("scope") != "STD_MATERIAL"
    ):
        raise ValueError("Unsupported procurement policy")

    try:
        target_days = Decimal(str(rule.get("target")))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(
            "Invalid procurement policy target"
        ) from exc

    if not target_days.is_finite() or target_days < 0:
        raise ValueError("Invalid procurement policy target")

    return target_days * SECONDS_PER_DAY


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
