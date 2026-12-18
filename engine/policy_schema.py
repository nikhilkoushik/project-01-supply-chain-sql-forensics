"""Validated schemas for versioned supply chain policies."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)


class BasePolicy(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )

    id: str = Field(min_length=1)

    policy_version: str = Field(
        pattern=r"^\d+\.\d+(\.\d+)?$"
    )

    approval_status: Literal[
        "simulated",
        "approved",
    ]

    effective_from: date
    effective_to: date | None

    target: Decimal = Field(
        ge=0,
        allow_inf_nan=False,
    )

    @field_validator("target", mode="before")
    @classmethod
    def validate_numeric_target(cls, value):

        if isinstance(value, bool):
            raise ValueError(
                "Boolean values are not policy targets"
            )

        if not isinstance(
            value, (int, float, Decimal)
        ):
            raise ValueError(
                "Policy target must be numeric"
            )

        return value

    @model_validator(mode="after")
    def validate_effective_period(self):

        if (
            self.effective_to is not None
            and self.effective_to < self.effective_from
        ):
            raise ValueError(
                "Policy end date precedes start date"
            )

        return self


class PercentagePolicy(BasePolicy):

    domain: Literal["olist"]

    metric: Literal[
        "on_time_delivery_percent",
        "on_time_seller_order_handoff_percent",
    ]

    unit: Literal["percent"]

    operator: Literal[">=", "<="]

    target: Decimal = Field(
        ge=0,
        le=100,
        allow_inf_nan=False,
    )

    scope: Literal[
        "delivered_orders_with_actual_and_estimated_dates",
        "eligible_distinct_seller_order_pairs",
    ]

    min_sample: int = Field(
        ge=1,
        strict=True,
    )

    @model_validator(mode="after")
    def validate_metric_scope(self):

        expected = {
            "OL-DEL-001": (
                "on_time_delivery_percent",
                "delivered_orders_with_actual_and_estimated_dates",
            ),
            "OL-SHP-001": (
                "on_time_seller_order_handoff_percent",
                "eligible_distinct_seller_order_pairs",
            ),
        }

        if expected.get(self.id) != (
            self.metric,
            self.scope,
        ):
            raise ValueError(
                "Incompatible policy ID, metric or scope"
            )

        return self


class ProcurementPolicy(BasePolicy):

    domain: Literal["bpi"]

    metric: Literal[
        "po_to_first_gr_calendar_days"
    ]

    unit: Literal["calendar_days"]

    operator: Literal["<="]

    scope: Literal["STD_MATERIAL"]

    required_fields: tuple[str, ...]

    @model_validator(mode="after")
    def validate_procurement_evidence(self):

        expected = {
            "category",
            "po_created_at",
            "first_gr_at",
        }

        if self.id != "BP-GR-001":
            raise ValueError(
                "Unsupported procurement policy ID"
            )

        if (
            set(self.required_fields) != expected
            or len(self.required_fields) != len(expected)
        ):
            raise ValueError(
                "Invalid procurement evidence requirements"
            )

        return self


Policy = Annotated[
    PercentagePolicy | ProcurementPolicy,
    Field(discriminator="domain"),
]


class PolicyConfiguration(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )

    schema_version: Literal["0.1"]

    disclaimer: str = Field(min_length=1)

    rules: tuple[Policy, ...] = Field(
        min_length=1
    )

    @model_validator(mode="after")
    def validate_policy_versions(self):

        groups = {}
        seen_versions = set()

        for rule in self.rules:

            key = (rule.domain, rule.id)

            version_key = (
                *key,
                rule.policy_version,
            )

            if version_key in seen_versions:
                raise ValueError(
                    f"Duplicate policy version: {version_key}"
                )

            seen_versions.add(version_key)

            groups.setdefault(key, []).append(rule)

        for key, versions in groups.items():

            ordered = sorted(
                versions,
                key=lambda rule: rule.effective_from,
            )

            for previous, current in zip(
                ordered,
                ordered[1:],
            ):

                if (
                    previous.effective_to is None
                    or current.effective_from
                    <= previous.effective_to
                ):
                    raise ValueError(
                        f"Overlapping policy periods: {key}"
                    )

        return self


def validate_configuration(payload):
    """Validate the complete policy configuration."""

    return PolicyConfiguration.model_validate(
        payload
    )


def validate_rule(rule):
    """Validate one policy supplied to an evaluator."""

    from pydantic import TypeAdapter

    return TypeAdapter(Policy).validate_python(rule)


def validate_rule_collection(rules):
    """Validate rules and their version relationships."""

    configuration = validate_configuration({
        "schema_version": "0.1",
        "disclaimer": "Validated policy collection.",
        "rules": rules,
    })

    return configuration.rules


def policy_to_dict(rule):
    """Preserve compatibility with dictionary consumers."""

    result = rule.model_dump(mode="python")

    result["effective_from"] = (
        rule.effective_from.isoformat()
    )

    result["effective_to"] = (
        rule.effective_to.isoformat()
        if rule.effective_to is not None
        else None
    )

    return result
