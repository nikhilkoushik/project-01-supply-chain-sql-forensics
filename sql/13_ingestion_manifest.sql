-- Track successfully committed historical dataset imports.

BEGIN;

DO $$
BEGIN

    IF current_database() <> 'supply_chain_forensics_ingest'
    THEN

        RAISE EXCEPTION
            'This migration requires the ingestion database';

    END IF;

END;
$$;

REVOKE CONNECT, TEMPORARY

ON DATABASE supply_chain_forensics_ingest

FROM PUBLIC;


CREATE SCHEMA IF NOT EXISTS ingestion;


CREATE TABLE IF NOT EXISTS ingestion.dataset_imports (

    dataset_key TEXT PRIMARY KEY,

    import_id UUID NOT NULL UNIQUE,

    source_fingerprint TEXT NOT NULL,

    source_manifest JSONB NOT NULL,

    loader_version TEXT NOT NULL,

    row_counts JSONB NOT NULL,

    imported_at TIMESTAMPTZ NOT NULL
        DEFAULT clock_timestamp(),

    CONSTRAINT valid_dataset_key
        CHECK (
            dataset_key IN ('olist', 'bpi2019')
        ),

    CONSTRAINT valid_source_fingerprint
        CHECK (
            source_fingerprint ~ '^[a-f0-9]{64}$'
        ),

    CONSTRAINT valid_source_manifest
        CHECK (
            jsonb_typeof(source_manifest) = 'array'
        ),

    CONSTRAINT valid_row_counts
        CHECK (
            jsonb_typeof(row_counts) = 'object'
        )
);


COMMENT ON TABLE ingestion.dataset_imports IS
    'Successfully committed imports for an immutable historical dataset baseline.';

COMMIT;
