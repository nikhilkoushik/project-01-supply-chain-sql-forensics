"""Regression tests for restricted database access."""

import os
from uuid import uuid4

import pytest

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError


EXPECTED_DATABASE = "supply_chain_forensics_dev"
EXPECTED_ROLE = "sc_policy_reader"

# Approved analytical view access contract.
APPROVED_OBJECTS = {
    "olist.v_delivery_policy_kpi",
    "olist.v_seller_order_policy_kpi",
    "bpi2019.v_standard_first_receipt_policy",
}


@pytest.fixture(scope="module")
def restricted_engine():

    database_url = os.environ.get(
        "FORENSICS_TEST_DATABASE_URL"
    )

    if not database_url:
        pytest.skip(
            "Security tests require "
            "FORENSICS_TEST_DATABASE_URL"
        )

    url = make_url(database_url)

    if url.database != EXPECTED_DATABASE:
        pytest.fail(
            "Security tests require the development database"
        )

    if url.username != EXPECTED_ROLE:
        pytest.fail(
            "Security tests require the restricted role"
        )

    engine = create_engine(
        url,
        connect_args={"connect_timeout": 5},
    )

    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def security_connection(restricted_engine):

    with restricted_engine.connect() as connection:

        transaction = connection.begin()

        try:

            connection.exec_driver_sql(
                "SET TRANSACTION READ WRITE"
            )

            connection.exec_driver_sql(
                "SET LOCAL statement_timeout = '10s'"
            )

            connection.exec_driver_sql(
                "SET LOCAL lock_timeout = '3s'"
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
                        ) AS read_only
                """)
            ).mappings().one()

            assert (
                identity["database_name"]
                == EXPECTED_DATABASE
            )

            assert (
                identity["role_name"]
                == EXPECTED_ROLE
            )

            assert (
                identity["session_role"]
                == EXPECTED_ROLE
            )

            assert identity["read_only"] == "off"

            yield connection

        finally:
            transaction.rollback()


def test_role_security_attributes(
    security_connection,
):

    role = security_connection.execute(
        text("""
            SELECT
                rolsuper,
                rolcreaterole,
                rolcreatedb,
                rolreplication,
                rolbypassrls,
                rolcanlogin
            FROM pg_roles
            WHERE rolname = current_user
        """)
    ).mappings().one()

    assert not role["rolsuper"]
    assert not role["rolcreaterole"]
    assert not role["rolcreatedb"]
    assert not role["rolreplication"]
    assert not role["rolbypassrls"]
    assert role["rolcanlogin"]

    memberships = security_connection.execute(
        text("""
            SELECT rolname
            FROM pg_roles
            WHERE rolname <> current_user
              AND pg_has_role(
                  current_user,
                  rolname,
                  'MEMBER'
              )
        """)
    ).scalars().all()

    assert memberships == []


def test_database_and_schema_boundaries(
    security_connection,
):

    assert not security_connection.scalar(
        text("""
            SELECT has_database_privilege(
                current_user,
                current_database(),
                'CREATE'
            )
        """)
    )

    schemas = security_connection.execute(
        text("""
            SELECT nspname
            FROM pg_namespace
            WHERE nspname IN (
                'olist',
                'bpi2019',
                'public'
            )
            AND has_schema_privilege(
                current_user,
                oid,
                'CREATE'
            )
        """)
    ).scalars().all()

    assert schemas == []


def test_effective_object_privileges(
    security_connection,
):

    rows = security_connection.execute(
        text("""
            SELECT

                n.nspname || '.' || c.relname
                    AS object_name,

                has_any_column_privilege(
                    current_user, c.oid, 'SELECT'
                ) AS can_read,

                (
                    has_any_column_privilege(
                        current_user, c.oid, 'INSERT'
                    )

                    OR has_any_column_privilege(
                        current_user, c.oid, 'UPDATE'
                    )

                    OR has_table_privilege(
                        current_user, c.oid, 'DELETE'
                    )

                    OR has_table_privilege(
                        current_user, c.oid, 'TRUNCATE'
                    )

                    OR has_table_privilege(
                        current_user, c.oid, 'TRIGGER'
                    )

                    OR has_any_column_privilege(
                        current_user, c.oid, 'REFERENCES'
                    )

                    OR has_table_privilege(
                        current_user, c.oid, 'MAINTAIN'
                    )

                ) AS has_non_read_access

            FROM pg_class c

            JOIN pg_namespace n
                ON n.oid = c.relnamespace

            WHERE n.nspname IN (
                'olist',
                'bpi2019',
                'public'
            )

            AND c.relkind IN (
                'r', 'v', 'm', 'p', 'f'
            )
        """)
    ).mappings().all()

    readable_objects = set()

    for row in rows:

        assert not row["has_non_read_access"], (
            f"Unexpected non-read privilege: "
            f"{row['object_name']}"
        )

        if row["can_read"]:
            readable_objects.add(
                row["object_name"]
            )

    assert readable_objects == APPROVED_OBJECTS


def test_sequence_privileges(
    security_connection,
):

    accessible_sequences = (
        security_connection.execute(
            text("""
                SELECT
                    n.nspname || '.' || c.relname
                FROM pg_class c

                JOIN pg_namespace n
                    ON n.oid = c.relnamespace

                WHERE c.relkind = 'S'

                  AND n.nspname IN (
                      'olist',
                      'bpi2019',
                      'public'
                  )

                  AND (
                      has_sequence_privilege(
                          current_user,
                          c.oid,
                          'USAGE'
                      )

                      OR has_sequence_privilege(
                          current_user,
                          c.oid,
                          'SELECT'
                      )

                      OR has_sequence_privilege(
                          current_user,
                          c.oid,
                          'UPDATE'
                      )
                  )
            """)
        ).scalars().all()
    )

    assert accessible_sequences == []


@pytest.mark.parametrize(
    "object_name",
    sorted(APPROVED_OBJECTS),
)
def test_approved_read_access(
    security_connection,
    object_name,
):

    result = security_connection.execute(
        text(
            f"SELECT * FROM {object_name} LIMIT 0"
        )
    )

    assert result.returns_rows


@pytest.mark.parametrize(
    "statement",
    [
        "SELECT * FROM olist.orders LIMIT 0",
        "SELECT * FROM olist.customers LIMIT 0",

        "SELECT * FROM olist.order_items LIMIT 0",

        "SELECT * FROM bpi2019.procurement_cases LIMIT 0",

        "SELECT * FROM bpi2019.procurement_events LIMIT 0",

        """
        INSERT INTO olist.orders (order_id)
        SELECT 'security_probe'
        WHERE FALSE
        """,

        """
        UPDATE olist.orders
        SET order_status = order_status
        WHERE FALSE
        """,

        """
        DELETE FROM olist.orders
        WHERE FALSE
        """,
    ],
    ids=[
        "read_raw_orders",
        "read_customers",
        "read_order_items",
        "read_procurement_cases",
        "read_procurement_events",
        "insert_orders",
        "update_orders",
        "delete_orders",
    ],
)
def test_unauthorized_operations_denied(
    security_connection,
    statement,
):

    with pytest.raises(DBAPIError) as error:

        security_connection.execute(
            text(statement)
        )

    assert error.value.orig.sqlstate == "42501", (
        f"Unexpected SQLSTATE: "
        f"{error.value.orig.sqlstate}"
    )


def test_permanent_table_creation_denied(
    security_connection,
):

    probe_name = (
        f"security_probe_{uuid4().hex}"
    )

    with pytest.raises(DBAPIError) as error:

        security_connection.execute(
            text(
                f"CREATE TABLE public.{probe_name} "
                "(id integer)"
            )
        )

    assert error.value.orig.sqlstate == "42501"


def test_database_access_contract(
    security_connection,
):

    permissions = security_connection.execute(
        text("""
            SELECT

                has_database_privilege(
                    current_user,
                    current_database(),
                    'CONNECT'
                ) AS can_connect,

                has_database_privilege(
                    current_user,
                    current_database(),
                    'TEMP'
                ) AS can_create_temp,

                has_database_privilege(
                    current_user,
                    current_database(),
                    'CREATE'
                ) AS can_create_schema
        """)
    ).mappings().one()

    assert permissions["can_connect"]

    assert not permissions["can_create_temp"]

    assert not permissions["can_create_schema"]

    public_grants = security_connection.execute(
        text("""
            SELECT a.privilege_type

            FROM pg_database d

            CROSS JOIN LATERAL aclexplode(
                COALESCE(
                    d.datacl,
                    acldefault('d', d.datdba)
                )
            ) a

            WHERE d.datname = current_database()

              AND a.grantee = 0

              AND a.privilege_type IN (
                  'CONNECT',
                  'TEMPORARY'
              )
        """)
    ).scalars().all()

    assert public_grants == []


def test_temporary_table_creation_denied(
    security_connection,
):

    probe_name = (
        f"temp_security_probe_{uuid4().hex}"
    )

    with pytest.raises(DBAPIError) as error:

        security_connection.execute(
            text(
                f"CREATE TEMPORARY TABLE {probe_name} "
                "(id integer)"
            )
        )

    assert error.value.orig.sqlstate == "42501"


def test_no_unapproved_security_definer_routines(
    security_connection,
):

    routines = security_connection.execute(
        text("""
            SELECT
                n.nspname || '.' || p.proname
                    AS routine_name

            FROM pg_proc p

            JOIN pg_namespace n
                ON n.oid = p.pronamespace

            WHERE n.nspname IN (
                'olist',
                'bpi2019',
                'public'
            )

            AND p.prosecdef

            AND has_function_privilege(
                current_user,
                p.oid,
                'EXECUTE'
            )
        """)
    ).scalars().all()

    assert routines == [], (
        f"Unexpected executable "
        f"SECURITY DEFINER routines: {routines}"
    )
