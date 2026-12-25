"""Timestamp normalization and precise elapsed-time utilities."""

from datetime import datetime, timezone
from decimal import Decimal


SECONDS_PER_DAY = Decimal("86400")
MICROSECONDS_PER_SECOND = Decimal("1000000")


def parse_timestamp(value):
    """Parse a supported ISO timestamp."""

    if not isinstance(value, str):
        raise ValueError("Timestamp must be a string")

    if not value.strip():
        raise ValueError("Timestamp cannot be empty")

    return datetime.fromisoformat(value)


def normalize_timestamp_pair(start_value, end_value):
    """Normalize compatible timestamp pairs to UTC."""

    start = parse_timestamp(start_value)
    end = parse_timestamp(end_value)

    start_aware = start.utcoffset() is not None
    end_aware = end.utcoffset() is not None

    if start_aware != end_aware:
        raise ValueError(
            "Cannot mix naive and aware timestamps"
        )

    if not start_aware:
        start = start.replace(tzinfo=timezone.utc)
        end = end.replace(tzinfo=timezone.utc)

    return (
        start.astimezone(timezone.utc),
        end.astimezone(timezone.utc),
    )


def exact_elapsed_seconds(start_value, end_value):
    """Calculate elapsed seconds without float conversion."""

    start, end = normalize_timestamp_pair(
        start_value,
        end_value,
    )

    duration = end - start

    return (
        Decimal(duration.days) * SECONDS_PER_DAY
        + Decimal(duration.seconds)
        + Decimal(duration.microseconds)
        / MICROSECONDS_PER_SECOND
    )
