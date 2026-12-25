import os

import psycopg
import pytest

from engine import bpi_ingestion
from engine.bpi_ingestion import ingest_bpi2019
from engine.ingestion import table_counts


TRACE = """
<trace>
    <string key="concept:name" value="CASE-001"/>
    <string key="Item Category" value="Standard"/>
    <event>
        <string key="concept:name"
                value="Create Purchase Order Item"/>
        <date key="time:timestamp"
              value="2019-01-01T09:00:00Z"/>
    </event>
    <event>
        <string key="concept:name"
                value="Record Goods Receipt"/>
        <date key="time:timestamp"
              value="2019-01-10T09:00:00Z"/>
        <float key="Cumulative net worth (EUR)"
               value="125.50"/>
    </event>
</trace>
"""


def write_xes(path, traces):
    path.write_text(
        '<log xmlns="http://www.xes-standard.org/">'
        + traces
        + "</log>",
        encoding="utf-8",
    )
    return path


@pytest.fixture
def source_file(tmp_path):
    return write_xes(
        tmp_path / "sample.xes",
        TRACE,
    )


@pytest.fixture
def connection():
    dsn = os.environ.get(
        "FORENSICS_INGEST_TEST_DSN"
    )

    if not dsn:
        pytest.skip(
            "Ingestion test database not configured"
        )

    with psycopg.connect(
        dsn,
        autocommit=True,
    ) as conn:

        with conn.transaction(force_rollback=True):

            with conn.cursor() as cursor:
                cursor.execute(
                    "SELECT current_database()"
                )

                assert cursor.fetchone()[0] == (
                    "supply_chain_forensics_ingest_test"
                )

                assert all(
                    count == 0
                    for count in table_counts(
                        cursor,
                        "bpi2019",
                    ).values()
                )

            yield conn


def assert_empty(connection):
    with connection.cursor() as cursor:
        assert all(
            count == 0
            for count in table_counts(
                cursor,
                "bpi2019",
            ).values()
        )

        cursor.execute("""
            SELECT COUNT(*)
            FROM ingestion.dataset_imports
            WHERE dataset_key = 'bpi2019'
        """)

        assert cursor.fetchone()[0] == 0


def test_import_and_replay(
    connection,
    source_file,
):
    first = ingest_bpi2019(
        connection,
        source_file,
    )

    assert first["status"] == "imported"

    assert first["row_counts"] == {
        "bpi2019.procurement_cases": 1,
        "bpi2019.procurement_events": 2,
    }

    second = ingest_bpi2019(
        connection,
        source_file,
    )

    assert second["status"] == "already_imported"
    assert second["import_id"] == first["import_id"]

    with connection.cursor() as cursor:
        cursor.execute("""
            SELECT event_position, activity
            FROM bpi2019.procurement_events
            ORDER BY event_position
        """)

        assert cursor.fetchall() == [
            (1, "Create Purchase Order Item"),
            (2, "Record Goods Receipt"),
        ]


def test_changed_source_rejected(
    connection,
    source_file,
):
    ingest_bpi2019(connection, source_file)

    write_xes(
        source_file,
        TRACE.replace("125.50", "999.99"),
    )

    with pytest.raises((ValueError, RuntimeError)):
        ingest_bpi2019(connection, source_file)

    with connection.cursor() as cursor:
        cursor.execute("""
            SELECT cumulative_net_worth_eur
            FROM bpi2019.procurement_events
            WHERE event_position = 2
        """)

        assert float(cursor.fetchone()[0]) == 125.50


def test_naive_timestamp_rejected(
    connection,
    source_file,
):
    write_xes(
        source_file,
        TRACE.replace("09:00:00Z", "09:00:00"),
    )

    with pytest.raises(ValueError):
        ingest_bpi2019(connection, source_file)

    assert_empty(connection)


def test_duplicate_case_rolls_back_batches(
    connection,
    source_file,
    monkeypatch,
):
    monkeypatch.setattr(
        bpi_ingestion,
        "BATCH_SIZE",
        1,
    )

    write_xes(source_file, TRACE + TRACE)

    with pytest.raises(
        psycopg.errors.UniqueViolation
    ):
        ingest_bpi2019(connection, source_file)

    assert_empty(connection)


def test_invalid_late_trace_rolls_back(
    connection,
    source_file,
    monkeypatch,
):
    monkeypatch.setattr(
        bpi_ingestion,
        "BATCH_SIZE",
        1,
    )

    invalid = TRACE.replace(
        "CASE-001",
        "CASE-002",
    ).replace(
        "2019-01-10T09:00:00Z",
        "invalid-timestamp",
    )

    write_xes(
        source_file,
        TRACE + invalid,
    )

    with pytest.raises(ValueError):
        ingest_bpi2019(connection, source_file)

    assert_empty(connection)
