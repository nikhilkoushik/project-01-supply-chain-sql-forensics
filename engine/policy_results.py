"""Validated machine-readable policy assessment contracts."""

import hashlib
import json

from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from engine.policy_engine import evaluate_percentage

from engine.policy_schema import (
    Policy,
    PercentagePolicy,
    ProcurementPolicy,
    validate_rule,
)


Count = Annotated[
    int,
    Field(ge=0, strict=True),
]

Metric = Annotated[
    Decimal,
    Field(allow_inf_nan=False),
]


PERCENTAGE_SOURCES = {
    "OL-DEL-001": (
        "olist.v_delivery_policy_kpi",
        "order",
    ),
    "OL-SHP-001": (
        "olist.v_seller_order_policy_kpi",
        "seller_order_pair",
    ),
}


def decimal_display(value):
    """Normalize a rounded display metric."""

    if value is None:
        return None

    return Decimal(str(value)).quantize(
        Decimal("0.0001")
    )


def calculate_rate(numerator, denominator):
    """Return a percentage or null for an undefined rate."""

    if denominator == 0:
        return None

    return round(
        Decimal(100) * numerator
        / Decimal(denominator),
        4,
    )


def policy_fingerprint(rule):
    """Fingerprint the complete validated policy."""

    validated = validate_rule(rule)

    canonical = json.dumps(
        validated.model_dump(mode="json"),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )

    return hashlib.sha256(
        canonical.encode("utf-8")
    ).hexdigest()


class ResultModel(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )


class PolicySnapshot(ResultModel):

    rule: Policy

    sha256: str = Field(
        pattern=r"^[a-f0-9]{64}$"
    )

    @field_validator("rule", mode="before")
    @classmethod
    def restore_serialized_decimal(cls, value):

        # JSON result contracts encode Decimal as text.
        # Restore the numeric value before validating
        # the original policy schema.

        if isinstance(value, dict):

            value = value.copy()

            target = value.get("target")

            if isinstance(target, str):

                try:
                    value["target"] = Decimal(target)

                except InvalidOperation as error:

                    raise ValueError(
                        "Invalid serialized policy target"
                    ) from error

        return value

    @model_validator(mode="after")
    def validate_fingerprint(self):

        if self.sha256 != policy_fingerprint(self.rule):

            raise ValueError(
                "Policy fingerprint does not match content"
            )

        return self


class AssessmentBase(ResultModel):

    schema_version: Literal["1.0"] = "1.0"

    assessment_type: Literal[
        "historical_what_if"
    ] = "historical_what_if"

    assessment_date: date

    policy: PolicySnapshot

    @model_validator(mode="after")
    def validate_assessment_date(self):

        rule = self.policy.rule

        if self.assessment_date < rule.effective_from:

            raise ValueError(
                "Assessment predates selected policy"
            )

        if (
            rule.effective_to is not None
            and self.assessment_date > rule.effective_to
        ):

            raise ValueError(
                "Assessment follows policy expiration"
            )

        return self


class PercentageEvidence(ResultModel):

    eligible: Count

    on_time: Count

    coverage_start: date | None = None

    coverage_end: date | None = None

    @model_validator(mode="after")
    def reconcile(self):

        if self.on_time > self.eligible:

            raise ValueError(
                "On-time count exceeds eligible population"
            )

        if (
            (self.coverage_start is None)
            != (self.coverage_end is None)
        ):

            raise ValueError(
                "Coverage dates must be supplied together"
            )

        if (
            self.coverage_start is not None
            and self.coverage_end < self.coverage_start
        ):

            raise ValueError(
                "Coverage end precedes coverage start"
            )

        return self


class PercentageAssessment(AssessmentBase):

    kind: Literal[
        "percentage_kpi"
    ] = "percentage_kpi"

    source: Literal[
        "olist.v_delivery_policy_kpi",
        "olist.v_seller_order_policy_kpi",
    ]

    population_unit: Literal[
        "order",
        "seller_order_pair",
    ]

    evidence: PercentageEvidence

    decision: Literal[
        "meets_target",
        "below_target",
        "insufficient_data",
    ]

    observed: Metric | None

    gap_percentage_points: Metric | None

    reason: str | None = None

    @model_validator(mode="after")
    def validate_consistency(self):

        rule = self.policy.rule

        if not isinstance(rule, PercentagePolicy):

            raise ValueError(
                "Expected a percentage policy"
            )

        expected_source, expected_unit = (
            PERCENTAGE_SOURCES[rule.id]
        )

        if (
            self.source != expected_source
            or self.population_unit != expected_unit
        ):

            raise ValueError(
                "Policy and evidence source do not match"
            )

        expected = evaluate_percentage(
            rule,
            self.evidence.on_time,
            self.evidence.eligible,
        )

        if (
            self.decision != expected["decision"]
            or self.observed != decimal_display(
                expected.get("observed")
            )
            or self.gap_percentage_points
            != decimal_display(
                expected.get("gap_percentage_points")
            )
            or self.reason != expected.get("reason")
        ):

            raise ValueError(
                "Assessment does not match policy evaluation"
            )

        return self


class ProcurementEvidence(ResultModel):

    total_cases: Count

    valid_cases: Count

    within_target: Count

    above_target: Count

    insufficient_evidence: Count

    @model_validator(mode="after")
    def reconcile(self):

        if self.total_cases != (
            self.valid_cases
            + self.insufficient_evidence
        ):

            raise ValueError(
                "Procurement population does not reconcile"
            )

        if self.valid_cases != (
            self.within_target
            + self.above_target
        ):

            raise ValueError(
                "Procurement classifications do not reconcile"
            )

        return self


class ProcurementAssessment(AssessmentBase):

    kind: Literal[
        "procurement_summary"
    ] = "procurement_summary"

    source: Literal[
        "bpi2019.v_standard_first_receipt_policy"
    ] = "bpi2019.v_standard_first_receipt_policy"

    population_unit: Literal[
        "procurement_case"
    ] = "procurement_case"

    evidence: ProcurementEvidence

    within_target_percentage: Metric | None

    above_target_percentage: Metric | None

    @model_validator(mode="after")
    def validate_consistency(self):

        if not isinstance(
            self.policy.rule,
            ProcurementPolicy,
        ):

            raise ValueError(
                "Expected a procurement policy"
            )

        evidence = self.evidence

        if self.within_target_percentage != calculate_rate(
            evidence.within_target,
            evidence.valid_cases,
        ):

            raise ValueError(
                "Incorrect within-target percentage"
            )

        if self.above_target_percentage != calculate_rate(
            evidence.above_target,
            evidence.valid_cases,
        ):

            raise ValueError(
                "Incorrect above-target percentage"
            )

        return self


def build_policy_snapshot(rule):

    validated = validate_rule(rule)

    return PolicySnapshot(
        rule=validated,
        sha256=policy_fingerprint(validated),
    )


def build_percentage_assessment(
    rule,
    assessment_date,
    eligible,
    on_time,
    coverage_start=None,
    coverage_end=None,
):

    snapshot = build_policy_snapshot(rule)

    if not isinstance(
        snapshot.rule,
        PercentagePolicy,
    ):

        raise ValueError(
            "Expected a percentage policy"
        )

    evidence = PercentageEvidence(
        eligible=eligible,
        on_time=on_time,
        coverage_start=coverage_start,
        coverage_end=coverage_end,
    )

    result = evaluate_percentage(
        snapshot.rule,
        evidence.on_time,
        evidence.eligible,
    )

    source, unit = PERCENTAGE_SOURCES[
        snapshot.rule.id
    ]

    return PercentageAssessment(
        assessment_date=assessment_date,
        policy=snapshot,
        source=source,
        population_unit=unit,
        evidence=evidence,
        decision=result["decision"],
        observed=decimal_display(
            result.get("observed")
        ),
        gap_percentage_points=decimal_display(
            result.get("gap_percentage_points")
        ),
        reason=result.get("reason"),
    )


def build_procurement_assessment(
    rule,
    assessment_date,
    summary,
):

    snapshot = build_policy_snapshot(rule)

    evidence = ProcurementEvidence.model_validate(
        summary
    )

    return ProcurementAssessment(
        assessment_date=assessment_date,
        policy=snapshot,
        evidence=evidence,
        within_target_percentage=calculate_rate(
            evidence.within_target,
            evidence.valid_cases,
        ),
        above_target_percentage=calculate_rate(
            evidence.above_target,
            evidence.valid_cases,
        ),
    )
