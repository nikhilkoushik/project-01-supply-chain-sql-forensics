# Database Security Architecture

## Objective

Apply least-privilege database access to the supply
chain policy evaluation application.

The application evaluates historical evidence against
simulated, versioned business policies.

## Database identities

- Database owner: administrative operations,
  ingestion, schema management and migrations.
- sc_policy_reader: restricted analytical access.

The analytical application must not use owner or
superuser credentials.

## Approved analytical objects

The policy reader is authorized to query:

- olist.v_delivery_policy_kpi
- olist.v_seller_order_policy_kpi
- bpi2019.v_standard_first_receipt_policy

Direct access to the six raw application tables
is denied.

## Security controls

- Explicit database connection privileges.
- No additional role memberships.
- No application table modification privileges.
- No schema creation privileges.
- No permanent or temporary table creation privileges.
- No application sequence privileges.
- No unapproved executable SECURITY DEFINER routines
  within the audited application schemas.
- Application-level read-only transactions.
- Database and role identity verification.
- Parameterized procurement policy thresholds.
- Database authorization regression tests.

## Deployment order

The database schemas, source tables and existing
analytical views must already exist.

Apply the following migrations in order:

1. sql/08_policy_kpi_views.sql
2. sql/09_delivery_policy_view.sql
3. sql/10_policy_reader_permissions.sql
4. sql/11_database_access_hardening.sql

The permission scripts require an existing
sc_policy_reader database role.

The permission migrations are currently guarded
to target supply_chain_forensics_dev.

## Automated security testing

The database security test suite verifies effective
table and column permissions, database privileges,
role attributes and authorization failures.

Unauthorized SQL operations are tested within
rolled-back read-write transactions.

The expected authorization failure is PostgreSQL
SQLSTATE 42501.

Tests require FORENSICS_TEST_DATABASE_URL configured
with the restricted development database identity.

The policy application uses DATABASE_URL.

Credentials must not be committed to source control.

## Verified development results

- 19 passing database security tests.
- No direct read access to raw application tables.
- Three approved analytical views.
- No unexpected role memberships.
- Exact preservation of the existing delivery KPI.

## Limitations

The procurement policy view currently exposes
case-level analytical evidence.

Future AI-facing applications may require a separate
database identity with narrower aggregate-only access.

Database access restrictions do not replace application
authorization, query validation, prompt-injection
defenses or execution resource controls.

Production deployment additionally requires external
secret management, transport security, monitoring,
environment-specific access provisioning and operational
review.

The original historical database has not been modified
by these development permission migrations.
