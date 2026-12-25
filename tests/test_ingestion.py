"""Source validation, replay and recovery tests."""

import csv
import os

import psycopg
import pytest

from engine.ingestion import (
    OLIST_SOURCES,
    ingest_olist,
    profile_csv,
    table_counts,
)


@pytest.fixture
def source_files(tmp_path):

    rows = {
        "customers": [
            "customer-1",
            "identity-1",
            "00001",
            "test city",
            "SP",
        ],
        "products": [
            "product-1",
            "test_category",
            10,
            20,
            1,
            100,
            10,
            10,
            10,
        ],
        "orders": [
            "order-1",
            "customer-1",
            "delivered",
            "2020-01-01 10:00:00",
            "2020-01-01 11:00:00",
            "2020-01-02 10:00:00",
            "2020-01-03 10:00:00",
            "2020-01-05 00:00:00",
        ],
        "order_items": [
            "order-1",
            1,
            "product-1",
            "seller-1",
            "2020-01-03 00:00:00",
            "50.00",
            "10.00",
        ],
    }

    for table, filename, columns in OLIST_SOURCES:

        with (tmp_path / filename).open(
            "w",
            encoding="utf-8",
            newline="",
        ) as file:

            writer = csv.writer(file)

            writer.writerow(columns)

            writer.writerow(rows[table])

    return tmp_path


@pytest.fixture
def ingestion_connection():

    dsn = os.environ.get(
        "FORENSICS_INGEST_TEST_DSN"
    )

    if not dsn:

        pytest.skip(
            "Ingestion tests require "
            "FORENSICS_INGEST_TEST_DSN"
        )

    with psycopg.connect(dsn) as connection:

        if (
            connection.info.dbname
            != "supply_chain_forensics_ingest_test"
        ):

            pytest.fail(
                "Expected isolated ingestion test database"
            )

        with connection.transaction(
            force_rollback=True
        ):

            with connection.cursor() as cursor:

                assert not any(
                    table_counts(cursor, "olist").values()
                )

            yield connection


def test_csv_header_rejected(tmp_path):

    path = tmp_path / "invalid.csv"

    path.write_text(
        "wrong,header\n1,2\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError):

        profile_csv(
            path,
            ("expected", "columns"),
        )


def test_csv_width_rejected(tmp_path):

    path = tmp_path / "invalid.csv"

    path.write_text(
        "first,second\n1\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError):

        profile_csv(
            path,
            ("first", "second"),
        )


def test_csv_multiline_record(tmp_path):

    path = tmp_path / "valid.csv"

    path.write_text(
        'first,second\n1,"line one\nline two"\n',
        encoding="utf-8",
    )

    assert profile_csv(
        path,
        ("first", "second"),
    ) == 1


def test_ingestion_replay_and_changed_source(
    ingestion_connection,
    source_files,
):

    first = ingest_olist(
        ingestion_connection,
        source_files,
    )

    assert first["status"] == "imported"

    assert all(
        count == 1
        for count in first["row_counts"].values()
    )

    second = ingest_olist(
        ingestion_connection,
        source_files,
    )

    assert second["status"] == "already_imported"

    assert second["import_id"] == first["import_id"]

    assert second["row_counts"] == first["row_counts"]

    path = (
        source_files
        / "olist_order_items_dataset.csv"
    )

    original = path.read_text(
        encoding="utf-8"
    )

    path.write_text(
        original.replace("50.00", "60.00"),
        encoding="utf-8",
    )

    with pytest.raises(
        ValueError,
        match="Source version changed",
    ):

        ingest_olist(
            ingestion_connection,
            source_files,
        )

    with ingestion_connection.cursor() as cursor:

        cursor.execute(
            "SELECT price FROM olist.order_items"
        )

        assert cursor.fetchone()[0] == 50


def test_ingestion_rolls_back_on_invalid_numeric(
    ingestion_connection,
    source_files,
):

    path = (
        source_files
        / "olist_order_items_dataset.csv"
    )

    original = path.read_text(
        encoding="utf-8"
    )

    path.write_text(
        original.replace(
            "50.00",
            "invalid-price",
        ),
        encoding="utf-8",
    )

    with pytest.raises(psycopg.Error):

        ingest_olist(
            ingestion_connection,
            source_files,
        )

    with ingestion_connection.cursor() as cursor:

        counts = table_counts(
            cursor,
            "olist",
        )

        assert all(
            count == 0
            for count in counts.values()
        )

        cursor.execute("""
            SELECT COUNT(*)
            FROM ingestion.dataset_imports
            WHERE dataset_key = 'olist'
        """)

        assert cursor.fetchone()[0] == 0
