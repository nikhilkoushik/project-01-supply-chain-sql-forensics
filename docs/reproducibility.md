# Reproducibility Guide

## Verified environment

- Python 3.15.0
- PostgreSQL 18.6
- uv dependency management
- PostgreSQL-compatible psycopg driver
- GitHub Actions with isolated PostgreSQL services

The local ingestion commands currently target a macOS
PostgreSQL installation using /tmp and port 5432.
CI uses configurable network connections.

## 1. Install dependencies

From the repository root, create a virtual environment:

    uv venv --python 3.15.0 .venv
    source .venv/bin/activate
    uv pip sync --require-hashes requirements.lock
    uv pip check

## 2. Obtain original source datasets

Obtain the Olist Brazilian E-Commerce dataset and BPI
Challenge 2019 event log from their original providers.

The Olist ingestion pipeline requires:

- olist_customers_dataset.csv
- olist_products_dataset.csv
- olist_orders_dataset.csv
- olist_order_items_dataset.csv

Place these files in the local directory data : olist.

Place the original BPI XES event log in data : bpi2019.

The remaining Olist files are outside the currently
implemented analytical scope.

The source data does not establish unrestricted demand,
inventory availability or actual approved business policies.

## 3. Bootstrap fresh databases

These commands are for a fresh installation only.
Do not rerun database creation against existing databases
or overwrite the historical reference environment.

    createdb -T template0 supply_chain_forensics_ingest

    psql -X -v ON_ERROR_STOP=1 --single-transaction \
      -d supply_chain_forensics_ingest \
      -f sql/bootstrap_schema.sql

    psql -X -v ON_ERROR_STOP=1 \
      -d supply_chain_forensics_ingest \
      -f sql/13_ingestion_manifest.sql

Before importing historical data, create an empty,
isolated ingestion test database:

    createdb -T supply_chain_forensics_ingest \
      supply_chain_forensics_ingest_test

    psql -X -v ON_ERROR_STOP=1 \
      -d supply_chain_forensics_ingest_test \
      -c "REVOKE CONNECT, TEMPORARY ON DATABASE supply_chain_forensics_ingest_test FROM PUBLIC;"

## 4. Import source data

    python python/05_import_olist.py
    python python/03_import_bpi2019.py

Repeating an unchanged import should return
already_imported with its original import ID.

Changed source fingerprints are rejected.

Expected raw table populations:

| Table | Rows |
|---|---:|
| olist.customers | 99,441 |
| olist.orders | 99,441 |
| olist.order_items | 112,650 |
| olist.products | 32,951 |
| bpi2019.procurement_cases | 251,734 |
| bpi2019.procurement_events | 1,595,923 |
| Total | 2,192,140 |

## 5. Provision the development assessment database

After successful ingestion, and with no active connections
to the ingestion database:

    createdb -T supply_chain_forensics_ingest \
      supply_chain_forensics_dev

Provision the restricted sc_policy_reader login role if
it does not already exist.

Use an administrator session and securely configure its
password. Do not store credentials in repository files.

Apply:

    psql -X -v ON_ERROR_STOP=1 \
      -d supply_chain_forensics_dev \
      -f sql/10_policy_reader_permissions.sql

    psql -X -v ON_ERROR_STOP=1 \
      -d supply_chain_forensics_dev \
      -f sql/11_database_access_hardening.sql

The bootstrap schema already incorporates the analytical
view definitions and validated foreign keys.

## 6. Configure runtime and test identities

DATABASE_URL:
Restricted analytical connection for the application.

FORENSICS_TEST_DATABASE_URL:
Restricted sc_policy_reader connection to the development
database for historical integration and security tests.

FORENSICS_SQL_TEST_DATABASE_URL:
Optional development database owner connection for
synthetic SQL regression tests.

FORENSICS_INGEST_TEST_DSN:
Owner connection to the empty ingestion test database.

Use secure environment-variable injection or a secret
manager. Never commit real database credentials.

## 7. Execute the assessment

With DATABASE_URL securely configured:

    python python/04_policy_database_integration.py \
      --assessment-date 2026-12-09 \
      --database supply_chain_forensics_dev \
      --format json

The result is a historical what-if assessment against
simulated policies, not an official compliance determination.

## 8. Execute automated tests

After configuring the required test identities:

    python -m pytest tests -q -ra

The complete local suite was verified with 160 passing tests.

GitHub Actions independently verified 150 mandatory tests
using synthetic data and isolated PostgreSQL databases.

## 9. Historical content reconciliation

The following utility requires the preserved original
historical baseline database, the hardened development
database and the reconstructed ingestion database:

    python python/06_verify_reconstruction.py

The verified result was:

- Six matching raw tables.
- 2,192,140 reconciled raw records.
- Three matching analytical views.
- Zero detected content mismatches.

The generated event_number surrogate identifier is excluded
from content comparison. The procurement business identity
is case_id and event_position.

## 10. Known limitations

This project is a production-oriented analytical reference
implementation, not a deployed commercial ERP platform.

Source validation cannot establish that historical source
records were accurate in real-world operations.

The procurement policy and category mapping are simulated.
Seller handoff performance uses an order-level timestamp
as a proxy for seller-level activity.

The import manifest records source fingerprints, but the
current assessment output does not yet automatically bind
its evidence to an immutable dataset version.

Future AI integration must enforce dataset versioning,
authorization-aware caching, evidence validation and
resource controls.

Deployment also requires environment-specific secret
management, network security, monitoring and operational
service-level requirements.
