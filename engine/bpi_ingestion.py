from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

from psycopg.types.json import Jsonb

from engine.ingestion import (
    publish_snapshot,
    snapshot_file,
)

BATCH_SIZE = 1000


def local_name(tag):
    return tag.rsplit("}", 1)[-1]


def get_attributes(element):
    return {
        child.attrib["key"]: child.get("value")
        for child in element
        if "key" in child.attrib
    }


def parse_timestamp(value):
    if not value:
        return None

    timestamp = datetime.fromisoformat(
        value.replace("Z", "+00:00")
    )

    if timestamp.tzinfo is None:
        raise ValueError(
            "BPI timestamp must include a timezone"
        )

    return timestamp.astimezone(timezone.utc)


def parse_decimal(value):
    if value is None or value == "":
        return None

    result = Decimal(value)

    if not result.is_finite():
        raise ValueError(
            "Non-finite procurement value"
        )

    return result


def iter_procurement_cases(path):
    parser = ET.iterparse(
        path,
        events=("start", "end"),
    )

    _, root = next(parser)

    if local_name(root.tag) != "log":
        raise ValueError("Invalid XES root element")

    for action, element in parser:
        if (
            action != "end"
            or local_name(element.tag) != "trace"
        ):
            continue

        attributes = get_attributes(element)

        case_id = attributes.get("concept:name")

        if not case_id or not case_id.strip():
            raise ValueError(
                "Procurement case ID is missing"
            )

        case = (
            case_id,
            attributes.get("Purchasing Document"),
            attributes.get("Item"),
            attributes.get("Vendor"),
            attributes.get("Company"),
            attributes.get("Document Type"),
            attributes.get("Item Type"),
            attributes.get("Item Category"),
            attributes.get("Spend area text"),
            attributes.get("Sub spend area text"),
            Jsonb(attributes),
        )

        events = []

        for child in element:
            if local_name(child.tag) != "event":
                continue

            event = get_attributes(child)

            events.append(
                (
                    case_id,
                    len(events) + 1,
                    event.get("concept:name"),
                    parse_timestamp(
                        event.get("time:timestamp")
                    ),
                    event.get("org:resource"),
                    event.get("User"),
                    parse_decimal(
                        event.get(
                            "Cumulative net worth (EUR)"
                        )
                    ),
                    Jsonb(event),
                )
            )

        yield case, events

        root.remove(element)
        element.clear()


def copy_batch(cursor, cases, events):
    if cases:
        with cursor.copy("""
            COPY bpi2019.procurement_cases (
                case_id,
                purchasing_document,
                item_number,
                vendor_id,
                company,
                document_type,
                item_type,
                item_category,
                spend_area,
                sub_spend_area,
                raw_attributes
            )
            FROM STDIN
        """) as copy:
            for row in cases:
                copy.write_row(row)

    if events:
        with cursor.copy("""
            COPY bpi2019.procurement_events (
                case_id,
                event_position,
                activity,
                event_timestamp,
                resource,
                event_user,
                cumulative_net_worth_eur,
                raw_attributes
            )
            FROM STDIN
        """) as copy:
            for row in events:
                copy.write_row(row)


def ingest_bpi2019(connection, source_file):
    source_file = Path(source_file)

    with TemporaryDirectory(
        prefix="forensics_bpi_"
    ) as directory:

        snapshot = (
            Path(directory) / source_file.name
        )

        manifest = [
            snapshot_file(source_file, snapshot)
        ]

        def load_records(cursor):
            cases = []
            events = []

            case_count = 0
            event_count = 0

            for case, case_events in (
                iter_procurement_cases(snapshot)
            ):
                cases.append(case)
                events.extend(case_events)

                case_count += 1
                event_count += len(case_events)

                if len(cases) >= BATCH_SIZE:
                    copy_batch(
                        cursor,
                        cases,
                        events,
                    )

                    cases.clear()
                    events.clear()

            copy_batch(cursor, cases, events)

            if case_count == 0 or event_count == 0:
                raise ValueError(
                    "BPI source contains no usable data"
                )

            return {
                "bpi2019.procurement_cases": case_count,
                "bpi2019.procurement_events": event_count,
            }

        return publish_snapshot(
            connection,
            "bpi2019",
            manifest,
            load_records,
        )
