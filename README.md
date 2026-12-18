# Supply Chain SQL Forensics Engine

**PostgreSQL | Python | Pydantic | Process Mining | Data Engineering | GitHub Actions | Policy Governance**

## Overview

An end-to-end supply chain analytics and governance project investigating e-commerce delivery reliability and enterprise procurement operations.

The project combines PostgreSQL analytics, process-event analysis, query optimization, Python-based policy evaluation, automated testing, and restricted database access to turn historical supply-chain records into explainable business findings.

The objective is to demonstrate how data analysts and supply-chain teams can identify operational inefficiencies, prioritize investigations, and evaluate hypothetical service-level policies using reproducible analytical workflows.

## Business Problems

**E-commerce logistics — Olist**
- How reliable are customer delivery estimates?
- Which geographic regions experience the highest late-delivery rates?
- How can seller shipping handoff performance be measured?
- How do product characteristics relate to freight costs and delivery outcomes?

**Enterprise procurement — BPI Challenge 2019**
- How long do procurement processes take?
- Where do goods-receipt and invoice-processing delays occur?
- Which cases contain changes, cancellations, or repeated process activities?
- Which records should analysts prioritize for further investigation?

The datasets are analyzed independently and do not represent a single real company.

## Technologies

- **Database:** PostgreSQL, SQL, pgAdmin
- **Programming:** Python, Pandas
- **Database connectivity:** SQLAlchemy, psycopg
- **Testing:** pytest, Python unittest, GitHub Actions, JUnit XML
- **Data engineering:** PostgreSQL COPY, streaming XES parsing, transactional ingestion, SHA-256 reconciliation
- **Environment management:** uv, hash-locked dependencies, isolated virtual environments
- **Validation:** Pydantic, versioned JSON schemas, deterministic policy evaluation
- **Analysis:** KPI design, process mining, data-quality validation, SQL window functions, execution-plan analysis
- **Governance:** Versioned simulated policies, rule-based evaluations, evidence classification, restricted database access

## Datasets

### Olist Brazilian E-Commerce

Historical transactional data covering orders, sellers, customers, products, and deliveries.

**Key finding:** Approximately 93.23% of 96,470 qualifying delivered orders arrived by the estimated delivery date.

### BPI Challenge 2019

Enterprise purchase-to-pay event data containing:

- **251,734 procurement cases**
- **1,595,923 recorded events**

Historical process analysis identified a mean purchase-order-to-first-goods-receipt interval of approximately 15.48 days for the broader valid population and an average invoice-receipt-to-clearing interval of approximately 48.20 days.

## Key Analytical Findings

| Area | Finding |
|---|---|
| Olist delivery reliability | 93.23% on time across 96,470 eligible orders |
| Olist seller-order handoff proxy | 90.997% on time across 99,000 eligible seller-order pairs |
| Procurement investigations | 16,522 cases classified as high-priority by an exploratory rule-based scorecard |
| Standard procurement first receipt | 206,275 cases with valid first-receipt lead times |
| Simulated procurement 12-day standard | 112,824 within target; 93,451 above target |
| Procurement evidence gaps | 13,911 Standard cases with insufficient first-receipt evidence |

The seller handoff measure uses an order-level carrier timestamp as a proxy and should not be interpreted as verified individual seller compliance.

Missing goods-receipt records are treated as insufficient evidence rather than automatically counted as delays.

## Policy Evaluation Engine

A deterministic Python rules engine evaluates three illustrative operational policies:

| Policy | Simulated standard |
|---|---|
| OL-DEL-001 | At least 97% on-time customer delivery |
| OL-SHP-001 | At least 95% on-time seller-order handoff |
| BP-GR-001 | First goods receipt within 12 calendar days for mapped Standard material cases |

The engine supports:

- Policy identifiers, versions, and effective dates
- Domain-specific scope checking
- Decisions such as `meets_target`, `below_target`, `not_applicable`, and `insufficient_data`
- Historical what-if comparisons
- Explicit separation of source evidence and business-rule decisions

**Governance limitation:** These policies are simulated portfolio assumptions, not approved operational policies from Olist or the BPI dataset contributors. Their 2026 effective dates are not presented as historical obligations.

## SQL Query Optimization

A targeted PostgreSQL partial index improved one locally measured procurement query from **692.982 ms to 4.235 ms**, approximately a 164× observed execution-time difference.

This is a single local query-plan comparison, not a guaranteed production improvement or a repeated performance benchmark.

## Automated Testing and Security

Verified production-hardening results:

| Verification | Result |
|---|---:|
| Complete local test suite | 160 passed |
| GitHub Actions CI suite | 150 passed |
| Database security regression tests | 19 passed |
| Raw historical records reconciled | 2,192,140 |
| Raw tables with matching content fingerprints | 6/6 |
| Analytical views with matching content fingerprints | 3/3 |
| Standard procurement cases evaluated | 220,186 |
| SQL/Python procurement decision mismatches | 0 |

The CI pipeline provisions isolated PostgreSQL databases,
installs hash-locked Python dependencies, executes mandatory
tests, and rejects skipped tests.

Historical full-population tests are verified separately
against locally imported source datasets.

The restricted database account, sc_policy_reader, can
access three approved analytical views but cannot directly
access the six raw application tables.

Security controls include restricted database privileges,
parameterized SQL, read-only assessment transactions,
identity verification and authorization regression tests.

See [Database Security Architecture](docs/database_security.md).

## Data Engineering and Reproducibility

The ingestion pipeline provides:

- Transactional PostgreSQL bulk loading using COPY.
- Streaming XES processing for procurement events.
- CSV schema and record-width validation.
- Source file SHA-256 fingerprints.
- Atomic ingestion metadata registration.
- Idempotent replay detection.
- Changed-source rejection and transactional rollback.
- Referential integrity and content-level reconciliation.

### Measured local execution times

| Operation | Elapsed time |
|---|---:|
| Initial Olist ingestion | 4.095 seconds |
| Unchanged Olist replay | 0.750 seconds |
| Initial BPI ingestion | 44.977 seconds |
| Unchanged BPI replay | 1.242 seconds |
| Full database content reconciliation | 18.496 seconds |

These are observed local timings, not guaranteed production
service-level objectives or statistically repeated benchmarks.

Content reconciliation excludes regenerated procurement
event surrogate IDs while retaining the business event key
and remaining source attributes.

See [Reproducibility Guide](docs/reproducibility.md).

## Structured Assessment Service

The deterministic assessment service generates validated
text and JSON results containing:

- Policy identifiers, versions and fingerprints.
- Assessment and execution timestamps.
- Evidence sources and population counts.
- Validated KPI calculations and policy decisions.
- Explicit assessment limitations.

This establishes a foundation for future AI-assisted
analytical applications without delegating business
calculations or policy decisions to an LLM.

## Project Structure

| Folder | Purpose |
|---|---|
| `sql/` | Data-quality analysis, supply-chain KPIs, process investigations, optimization, and policy views |
| `python/` | Dataset exploration, procurement import, and policy database integration |
| `engine/` | Deterministic Python policy evaluator |
| `rules/` | Versioned simulated policy definitions |
| `policies/` | Business-policy assumptions and governance documentation |
| `tests/` | Unit, boundary, and database integration tests |
| `reports/` | Executive findings |
| `docs/` | Testing, security, and architecture documentation |

## Local Setup

Python 3.15.0 and PostgreSQL 18 were used for the
verified production-hardening environment.

Install the locked dependencies in an isolated environment
using uv.

Follow the [Reproducibility Guide](docs/reproducibility.md)
for source ingestion, database provisioning, test
configuration and assessment execution.

Never commit database credentials or source datasets.

## Data and Reproducibility Notes

Raw source datasets are excluded from GitHub because of their size. Users must obtain the datasets from the original providers and load them into PostgreSQL before running database-backed assessments.

The Olist and BPI Challenge 2019 datasets remain analytically separate. No cross-dataset relationships are asserted.

The risk prioritization scorecard is an exploratory investigation heuristic, not a validated predictive model.

## Future Development

This project forms the historical analytics and governance foundation for a larger supply-chain AI portfolio that will include demand forecasting, inventory simulation, event-stream processing, and an agentic command center.

Future agents will be expected to use approved deterministic tools, retrieve versioned policies, cite source evidence, and request human approval for consequential operational actions.
