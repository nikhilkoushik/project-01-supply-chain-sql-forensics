"""Transactional ingestion for immutable historical datasets."""

import csv
import hashlib
import json
import os
import tempfile

from pathlib import Path
from uuid import uuid4

from psycopg import sql
from psycopg.types.json import Jsonb


LOADER_VERSION = "1.0"

CHUNK_SIZE = 1024 * 1024

ALLOWED_DATABASES = {
    "supply_chain_forensics_ingest",
    "supply_chain_forensics_ingest_test",
}

DATASET_TABLES = {
    "olist": (
        "olist.customers",
        "olist.products",
        "olist.orders",
        "olist.order_items",
    ),
    "bpi2019": (
        "bpi2019.procurement_cases",
        "bpi2019.procurement_events",
    ),
}


OLIST_SOURCES = (
    (
        "customers",
        "olist_customers_dataset.csv",
        (
            "customer_id",
            "customer_unique_id",
            "customer_zip_code_prefix",
            "customer_city",
            "customer_state",
        ),
    ),
    (
        "products",
        "olist_products_dataset.csv",
        (
            "product_id",
            "product_category_name",
            "product_name_lenght",
            "product_description_lenght",
            "product_photos_qty",
            "product_weight_g",
            "product_length_cm",
            "product_height_cm",
            "product_width_cm",
        ),
    ),
    (
        "orders",
        "olist_orders_dataset.csv",
        (
            "order_id",
            "customer_id",
            "order_status",
            "order_purchase_timestamp",
            "order_approved_at",
            "order_delivered_carrier_date",
            "order_delivered_customer_date",
            "order_estimated_delivery_date",
        ),
    ),
    (
        "order_items",
        "olist_order_items_dataset.csv",
        (
            "order_id",
            "order_item_id",
            "product_id",
            "seller_id",
            "shipping_limit_date",
            "price",
            "freight_value",
        ),
    ),
)


def snapshot_file(source, destination):
    """Copy source bytes while calculating their fingerprint."""

    source = Path(source)
    destination = Path(destination)

    digest = hashlib.sha256()

    size = 0

    with source.open("rb") as input_file:

        before = os.fstat(input_file.fileno())

        with destination.open("wb") as output_file:

            while chunk := input_file.read(CHUNK_SIZE):

                digest.update(chunk)
                output_file.write(chunk)
                size += len(chunk)

        after = os.fstat(input_file.fileno())

    if (
        before.st_size != after.st_size
        or before.st_mtime_ns != after.st_mtime_ns
        or size != before.st_size
    ):

        raise ValueError(
            f"Source changed during snapshot: {source.name}"
        )

    if size == 0:

        raise ValueError(
            f"Empty source file: {source.name}"
        )

    return {
        "filename": source.name,
        "bytes": size,
        "sha256": digest.hexdigest(),
    }


def profile_csv(path, expected_columns):
    """Validate the CSV header and logical record widths."""

    with Path(path).open(
        encoding="utf-8-sig",
        newline="",
    ) as source:

        reader = csv.reader(
            source,
            strict=True,
        )

        header = next(reader, None)

        if header != list(expected_columns):

            raise ValueError(
                f"Unexpected CSV header: {Path(path).name}"
            )

        rows = 0

        for row in reader:

            rows += 1

            if len(row) != len(expected_columns):

                raise ValueError(
                    f"Malformed CSV record {rows}: "
                    f"{Path(path).name}"
                )

    if rows == 0:

        raise ValueError(
            f"No data records: {Path(path).name}"
        )

    return rows


def manifest_fingerprint(manifest):

    canonical = json.dumps(
        sorted(
            manifest,
            key=lambda record: record["filename"],
        ),
        sort_keys=True,
        separators=(",", ":"),
    )

    return hashlib.sha256(
        canonical.encode("utf-8")
    ).hexdigest()


def table_identifier(table_name):

    schema, table = table_name.split(".", 1)

    return sql.Identifier(schema, table)


def table_counts(cursor, dataset_key):

    counts = {}

    for table in DATASET_TABLES[dataset_key]:

        cursor.execute(
            sql.SQL("SELECT COUNT(*) FROM {}")
            .format(table_identifier(table))
        )

        counts[table] = cursor.fetchone()[0]

    return counts


def publish_snapshot(
    connection,
    dataset_key,
    manifest,
    load_records,
):
    """Load one source version atomically or return a replay."""

    tables = DATASET_TABLES[dataset_key]

    fingerprint = manifest_fingerprint(manifest)

    with connection.transaction():

        with connection.cursor() as cursor:

            cursor.execute("""
                SELECT
                    current_database(),
                    current_user,
                    session_user,
                    pg_get_userbyid(datdba)
                FROM pg_database
                WHERE datname = current_database()
            """)

            database, role, session_role, owner = (
                cursor.fetchone()
            )

            if database not in ALLOWED_DATABASES:

                raise RuntimeError(
                    "Ingestion database is not approved"
                )

            if role != owner or session_role != role:

                raise RuntimeError(
                    "Unexpected ingestion database identity"
                )

            cursor.execute(
                "SET LOCAL lock_timeout = '5s'"
            )

            cursor.execute(
                "SET LOCAL statement_timeout = '180s'"
            )

            cursor.execute(
                sql.SQL(
                    "LOCK TABLE {} "
                    "IN SHARE ROW EXCLUSIVE MODE"
                ).format(
                    sql.SQL(", ").join(
                        table_identifier(table)
                        for table in tables
                    )
                )
            )

            cursor.execute("""
                SELECT
                    import_id,
                    source_fingerprint,
                    loader_version,
                    row_counts
                FROM ingestion.dataset_imports
                WHERE dataset_key = %s
            """, (dataset_key,))

            previous = cursor.fetchone()

            existing_counts = table_counts(
                cursor,
                dataset_key,
            )

            if previous:

                import_id, old_hash, version, counts = previous

                if fingerprint != old_hash:

                    raise ValueError(
                        "Source version changed; "
                        "explicit snapshot replacement required"
                    )

                if version != LOADER_VERSION:

                    raise ValueError(
                        "Loader version changed; "
                        "explicit snapshot review required"
                    )

                if existing_counts != counts:

                    raise RuntimeError(
                        "Existing database population "
                        "does not match ingestion registry"
                    )

                return {
                    "status": "already_imported",
                    "import_id": str(import_id),
                    "row_counts": counts,
                    "source_fingerprint": fingerprint,
                }

            if any(existing_counts.values()):

                raise RuntimeError(
                    "Nonempty target without ingestion metadata"
                )

            expected_counts = load_records(cursor)

            actual_counts = table_counts(
                cursor,
                dataset_key,
            )

            if actual_counts != expected_counts:

                raise RuntimeError(
                    "Source-to-database reconciliation failed"
                )

            import_id = uuid4()

            cursor.execute("""
                INSERT INTO ingestion.dataset_imports (
                    dataset_key,
                    import_id,
                    source_fingerprint,
                    source_manifest,
                    loader_version,
                    row_counts
                )
                VALUES (
                    %s, %s, %s, %s, %s, %s
                )
            """, (
                dataset_key,
                import_id,
                fingerprint,
                Jsonb(manifest),
                LOADER_VERSION,
                Jsonb(actual_counts),
            ))

            return {
                "status": "imported",
                "import_id": str(import_id),
                "row_counts": actual_counts,
                "source_fingerprint": fingerprint,
            }


def ingest_olist(connection, source_directory):

    source_directory = Path(source_directory)

    with tempfile.TemporaryDirectory(
        prefix="olist_ingestion_"
    ) as directory:

        snapshot_directory = Path(directory)

        manifest = []

        snapshots = []

        expected_counts = {}

        for table, filename, columns in OLIST_SOURCES:

            destination = snapshot_directory / filename

            metadata = snapshot_file(
                source_directory / filename,
                destination,
            )

            records = profile_csv(
                destination,
                columns,
            )

            metadata["logical_rows"] = records

            manifest.append(metadata)

            snapshots.append(
                (table, destination, columns)
            )

            expected_counts[f"olist.{table}"] = records

        def load_records(cursor):

            for table, path, columns in snapshots:

                statement = sql.SQL(
                    "COPY {} ({}) FROM STDIN "
                    "WITH (FORMAT CSV, HEADER TRUE, "
                    "ENCODING 'UTF8')"
                ).format(
                    sql.Identifier("olist", table),
                    sql.SQL(", ").join(
                        sql.Identifier(column)
                        for column in columns
                    ),
                )

                with cursor.copy(statement) as copy:

                    with path.open("rb") as source:

                        while chunk := source.read(CHUNK_SIZE):

                            copy.write(chunk)

            return expected_counts

        return publish_snapshot(
            connection,
            "olist",
            manifest,
            load_records,
        )
