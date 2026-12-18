"""Command-line interface for supply chain policy assessments."""

import argparse
import os
import sys

from datetime import date
from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError


PROJECT_ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(PROJECT_ROOT))


from engine.assessment_service import run_assessment


def render_percentage(title, result):

    rule = result.policy.rule

    evidence = result.evidence

    print(f"\n=== {title} ===")

    print("Policy ID:", rule.id)
    print("Policy version:", rule.policy_version)
    print("Approval status:", rule.approval_status)
    print("Evidence source:", result.source)
    print("Population unit:", result.population_unit)

    print("Eligible:", evidence.eligible)
    print("On time:", evidence.on_time)
    print("Late:", evidence.eligible - evidence.on_time)

    if evidence.coverage_start is not None:

        print("Coverage start:", evidence.coverage_start)
        print("Coverage end:", evidence.coverage_end)

    print("Target:", rule.target, "%")
    print("Decision:", result.decision)

    if result.observed is not None:

        print(
            "Observed performance:",
            result.observed,
            "%",
        )

        print(
            "Gap in percentage points:",
            result.gap_percentage_points,
        )

    else:

        print("Observed performance: unavailable")
        print("Reason:", result.reason)


def render_text(report):

    print("=== SUPPLY CHAIN POLICY ASSESSMENT ===")

    print("Run ID:", report.run_id)
    print("Assessment date:", report.assessment_date)
    print("Started at:", report.started_at.isoformat())
    print("Completed at:", report.completed_at.isoformat())

    print("Database:", report.database)
    print("Database security identity:", report.database_role)

    render_percentage(
        "OLIST DELIVERY POLICY",
        report.delivery,
    )

    render_percentage(
        "OLIST SELLER HANDOFF POLICY",
        report.seller,
    )

    procurement = report.procurement

    evidence = procurement.evidence

    rule = procurement.policy.rule

    print("\n=== BPI PROCUREMENT POLICY ===")

    print("Policy ID:", rule.id)
    print("Policy version:", rule.policy_version)
    print("Approval status:", rule.approval_status)

    print("Simulated target:", rule.target, "calendar days")

    print("Evidence source:", procurement.source)

    print("Total Standard cases:", evidence.total_cases)
    print("Valid cases:", evidence.valid_cases)
    print("Within simulated target:", evidence.within_target)
    print("Above simulated target:", evidence.above_target)
    print("Insufficient evidence:", evidence.insufficient_evidence)

    print(
        "Within-target percentage:",
        procurement.within_target_percentage,
    )

    print(
        "Above-target percentage:",
        procurement.above_target_percentage,
    )

    print("\n=== LIMITATIONS ===")

    for limitation in report.limitations:

        print("-", limitation)


def main():

    parser = argparse.ArgumentParser(
        description="Read-only supply chain policy assessment"
    )

    parser.add_argument(
        "--assessment-date",
        required=True,
        type=date.fromisoformat,
    )

    parser.add_argument(
        "--database",
        required=True,
        choices=[
            "supply_chain_forensics",
            "supply_chain_forensics_dev",
        ],
    )

    parser.add_argument(
        "--format",
        choices=["text", "json"],
        default="text",
    )

    args = parser.parse_args()

    database_url = os.environ.get("DATABASE_URL")

    if not database_url:

        print(
            "DATABASE_URL is not configured.",
            file=sys.stderr,
        )

        return 1

    try:

        report = run_assessment(
            database_url=database_url,
            expected_database=args.database,
            assessment_date=args.assessment_date,
        )

    except (
        SQLAlchemyError,
        ValueError,
        RuntimeError,
        OSError,
    ) as error:

        # Avoid exposing credentials or database connection
        # details in command-line error output.

        print(
            f"Assessment failed ({type(error).__name__}). "
            "Review policy configuration and database settings.",
            file=sys.stderr,
        )

        return 1

    if args.format == "json":

        print(
            report.model_dump_json(indent=2)
        )

    else:

        render_text(report)

    return 0


if __name__ == "__main__":

    raise SystemExit(main())
