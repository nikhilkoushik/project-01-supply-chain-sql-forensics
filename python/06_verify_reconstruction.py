import hashlib
from contextlib import contextmanager

import psycopg
from psycopg import sql


BASELINE = "supply_chain_forensics"
DEVELOPMENT = "supply_chain_forensics_dev"
RECONSTRUCTED = "supply_chain_forensics_ingest"


RAW_TABLES = [
    ("olist.customers", ("customer_id",), ()),
    ("olist.orders", ("order_id",), ()),
    (
        "olist.order_items",
        ("order_id", "order_item_id"),
        (),
    ),
    ("olist.products", ("product_id",), ()),
    (
        "bpi2019.procurement_cases",
        ("case_id",),
        (),
    ),
    (
        "bpi2019.procurement_events",
        ("case_id", "event_position"),
        ("event_number",),
    ),
]


POLICY_VIEWS = [
    ("olist.v_delivery_policy_kpi", (), ()),
    ("olist.v_seller_order_policy_kpi", (), ()),
    (
        "bpi2019.v_standard_first_receipt_policy",
        ("case_id",),
        (),
    ),
]


@contextmanager
def read_only_database(database):
    with psycopg.connect(
        dbname=database,
        host="/tmp",
        port=5432,
        autocommit=True,
    ) as connection:

        with connection.transaction():

            connection.execute("""
                SET TRANSACTION
                ISOLATION LEVEL REPEATABLE READ
                READ ONLY
            """)

            connection.execute(
                "SET LOCAL TIME ZONE 'UTC'"
            )

            connection.execute(
                "SET LOCAL DateStyle = 'ISO, YMD'"
            )

            connection.execute(
                "SET LOCAL extra_float_digits = 3"
            )

            connection.execute(
                "SET LOCAL bytea_output = 'hex'"
            )

            connection.execute(
                "SET LOCAL statement_timeout = '300s'"
            )

            identity = connection.execute("""
                SELECT
                    current_database(),
                    current_setting(
                        'transaction_read_only'
                    )
            """).fetchone()

            if identity != (database, "on"):
                raise RuntimeError(
                    "Unexpected database identity"
                )

            yield connection


def get_columns(connection, name, excluded):
    schema, table = name.split(".")

    rows = connection.execute("""
        SELECT
            column_name,
            data_type,
            udt_name
        FROM information_schema.columns
        WHERE table_schema = %s
          AND table_name = %s
        ORDER BY ordinal_position
    """, (schema, table)).fetchall()

    columns = [
        row
        for row in rows
        if row[0] not in excluded
    ]

    if not columns:
        raise RuntimeError(
            f"No columns found for {name}"
        )

    return columns


def fingerprint(connection, name, keys, columns):
    relation = sql.Identifier(*name.split("."))

    names = [column[0] for column in columns]

    count = connection.execute(
        sql.SQL("SELECT COUNT(*) FROM {}").format(
            relation
        )
    ).fetchone()[0]

    selected = sql.SQL(", ").join(
        sql.Identifier(column)
        for column in names
    )

    query = sql.SQL("SELECT {} FROM {}").format(
        selected,
        relation,
    )

    if keys:
        column_types = {
            column[0]: column[2]
            for column in columns
        }

        ordering = []

        for key in keys:
            expression = sql.Identifier(key)

            if column_types[key] in (
                "text",
                "varchar",
                "bpchar",
            ):
                expression = sql.SQL(
                    '{} COLLATE "C"'
                ).format(expression)

            ordering.append(expression)

        query += sql.SQL(" ORDER BY {}").format(
            sql.SQL(", ").join(ordering)
        )

    elif count > 1:
        raise RuntimeError(
            f"Deterministic ordering required: {name}"
        )

    statement = sql.SQL(
        "COPY ({}) TO STDOUT "
        "WITH (FORMAT CSV, FORCE_QUOTE *)"
    ).format(query)

    digest = hashlib.sha256()

    with connection.cursor() as cursor:
        with cursor.copy(statement) as copy:
            for block in copy:
                digest.update(block)

    return count, digest.hexdigest()


def compare(source, target, objects):
    successful = 0
    total_rows = 0

    for name, keys, excluded in objects:
        source_columns = get_columns(
            source, name, excluded
        )

        target_columns = get_columns(
            target, name, excluded
        )

        if source_columns != target_columns:
            raise RuntimeError(
                f"Column definition mismatch: {name}"
            )

        original = fingerprint(
            source,
            name,
            keys,
            source_columns,
        )

        reconstructed = fingerprint(
            target,
            name,
            keys,
            target_columns,
        )

        matched = original == reconstructed

        print(f"\n{name}", flush=True)
        print(f"  Original rows: {original[0]:,}")
        print(
            f"  Reconstructed rows: "
            f"{reconstructed[0]:,}"
        )
        print(f"  Original SHA-256: {original[1]}")
        print(
            f"  Reconstructed SHA-256: "
            f"{reconstructed[1]}"
        )
        print(
            f"  Content parity: "
            f"{'PASS' if matched else 'FAIL'}",
            flush=True,
        )

        if not matched:
            raise RuntimeError(
                f"Content mismatch detected: {name}"
            )

        successful += 1
        total_rows += original[0]

    return successful, total_rows


def main():
    with read_only_database(BASELINE) as original:
        with read_only_database(
            RECONSTRUCTED
        ) as rebuilt:

            raw_matches, raw_rows = compare(
                original,
                rebuilt,
                RAW_TABLES,
            )

    with read_only_database(DEVELOPMENT) as dev:
        with read_only_database(
            RECONSTRUCTED
        ) as rebuilt:

            view_matches, _ = compare(
                dev,
                rebuilt,
                POLICY_VIEWS,
            )

    print("\n===== RECONCILIATION SUMMARY =====")
    print(f"Raw tables matched: {raw_matches}/6")
    print(f"Raw records verified: {raw_rows:,}")
    print(f"Policy views matched: {view_matches}/3")
    print("Content reconciliation: SUCCESS")


if __name__ == "__main__":
    main()
