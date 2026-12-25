"""Reusable database-backed policy assessment service."""

from datetime import date, datetime, timezone
from typing import Literal
from uuid import UUID, uuid4

from pydantic import (
    AwareDatetime,
    model_validator,
)

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from engine.policy_engine import (
    get_rule,
    load_rules,
)

from engine.policy_results import (
    ResultModel,
    PercentageAssessment,
    ProcurementAssessment,
    build_percentage_assessment,
    build_procurement_assessment,
)

from engine.procurement_service import (
    summarize_procurement,
)


ALLOWED_DATABASES = {
    "supply_chain_forensics",
    "supply_chain_forensics_dev",
}

EXPECTED_ROLE = "sc_policy_reader"


class AssessmentRun(ResultModel):

    schema_version: Literal["1.0"] = "1.0"

    assessment_type: Literal[
        "historical_what_if"
    ] = "historical_what_if"

    run_id: UUID

    started_at: AwareDatetime

    completed_at: AwareDatetime

    assessment_date: date

    database: Literal[
        "supply_chain_forensics",
        "supply_chain_forensics_dev",
    ]

    database_role: Literal["sc_policy_reader"]

    transaction_isolation: Literal[
        "repeatable read"
    ] = "repeatable read"

    transaction_read_only: Literal[True] = True

    delivery: PercentageAssessment

    seller: PercentageAssessment

    procurement: ProcurementAssessment

    limitations: tuple[str, ...] = (
        "Historical what-if assessment only.",
        "Simulated policies do not establish historical noncompliance.",
        "Seller handoff uses an order-level carrier timestamp as a proxy.",
        "Procurement categories use a simulated Standard material mapping.",
        "No aggregate procurement performance target is defined.",
        "Named evidence sources do not constitute an immutable dataset version.",
    )

    @model_validator(mode="after")
    def validate_run(self):

        if self.completed_at < self.started_at:

            raise ValueError(
                "Completion precedes assessment start"
            )

        expected = (
            (self.delivery, "OL-DEL-001"),
            (self.seller, "OL-SHP-001"),
            (self.procurement, "BP-GR-001"),
        )

        for result, policy_id in expected:

            if result.assessment_date != self.assessment_date:

                raise ValueError(
                    "Inconsistent assessment dates"
                )

            if result.policy.rule.id != policy_id:

                raise ValueError(
                    "Unexpected policy in assessment run"
                )

        return self


def run_assessment(
    database_url,
    expected_database,
    assessment_date,
):
    """Evaluate approved policies using a consistent snapshot."""

    if expected_database not in ALLOWED_DATABASES:

        raise ValueError(
            "Unsupported assessment database"
        )

    url = make_url(database_url)

    if url.drivername != "postgresql+psycopg":

        raise ValueError(
            "Expected PostgreSQL psycopg driver"
        )

    if url.database != expected_database:

        raise ValueError(
            "Database URL does not match expected database"
        )

    if url.username != EXPECTED_ROLE:

        raise ValueError(
            "Restricted database account required"
        )

    if isinstance(assessment_date, str):

        assessment_date = date.fromisoformat(
            assessment_date
        )

    run_id = uuid4()

    started_at = datetime.now(timezone.utc)

    # Load a single policy configuration for the run.

    rules = load_rules()

    reference_date = assessment_date.isoformat()

    delivery_rule = get_rule(
        "olist",
        "OL-DEL-001",
        reference_date,
        rules=rules,
    )

    seller_rule = get_rule(
        "olist",
        "OL-SHP-001",
        reference_date,
        rules=rules,
    )

    procurement_rule = get_rule(
        "bpi",
        "BP-GR-001",
        reference_date,
        rules=rules,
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

            connection.exec_driver_sql(
                "SET LOCAL statement_timeout = '60s'"
            )

            connection.exec_driver_sql(
                "SET LOCAL lock_timeout = '5s'"
            )

            identity = connection.execute(
                text("""
                    SELECT

                        current_database()
                            AS database_name,

                        current_user
                            AS role_name,

                        session_user
                            AS session_role,

                        current_setting(
                            'transaction_read_only'
                        ) AS read_only,

                        current_setting(
                            'transaction_isolation'
                        ) AS isolation_level
                """)
            ).mappings().one()

            if (
                identity["database_name"]
                != expected_database

                or identity["role_name"]
                != EXPECTED_ROLE

                or identity["session_role"]
                != EXPECTED_ROLE

                or identity["read_only"]
                != "on"

                or identity["isolation_level"]
                != "repeatable read"
            ):

                raise RuntimeError(
                    "Database security identity check failed"
                )

            delivery_row = connection.execute(
                text("""
                    SELECT
                        eligible_orders,
                        on_time_orders,
                        first_purchase_date,
                        last_purchase_date

                    FROM olist.v_delivery_policy_kpi
                """)
            ).mappings().one()

            seller_row = connection.execute(
                text("""
                    SELECT
                        eligible_seller_orders,
                        on_time_seller_orders,
                        late_seller_orders

                    FROM olist.v_seller_order_policy_kpi
                """)
            ).mappings().one()

            procurement_summary = summarize_procurement(
                connection=connection,
                rule=procurement_rule,
            )

            if seller_row["eligible_seller_orders"] != (
                seller_row["on_time_seller_orders"]
                + seller_row["late_seller_orders"]
            ):

                raise RuntimeError(
                    "Seller population failed reconciliation"
                )

            delivery = build_percentage_assessment(
                rule=delivery_rule,
                assessment_date=assessment_date,
                eligible=delivery_row["eligible_orders"],
                on_time=delivery_row["on_time_orders"],
                coverage_start=delivery_row["first_purchase_date"],
                coverage_end=delivery_row["last_purchase_date"],
            )

            seller = build_percentage_assessment(
                rule=seller_rule,
                assessment_date=assessment_date,
                eligible=seller_row["eligible_seller_orders"],
                on_time=seller_row["on_time_seller_orders"],
            )

            procurement = build_procurement_assessment(
                rule=procurement_rule,
                assessment_date=assessment_date,
                summary=procurement_summary,
            )

    finally:

        db_engine.dispose()

    return AssessmentRun(
        run_id=run_id,
        started_at=started_at,
        completed_at=datetime.now(timezone.utc),
        assessment_date=assessment_date,
        database=expected_database,
        database_role=EXPECTED_ROLE,
        delivery=delivery,
        seller=seller,
        procurement=procurement,
    )
