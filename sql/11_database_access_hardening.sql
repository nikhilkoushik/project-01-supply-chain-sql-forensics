-- Project 1: Supply Chain SQL Forensics
--
-- Restrict development database access.
-- Preserve owner access and explicitly allow the
-- analytical reader to connect.

BEGIN;

DO $$
BEGIN

    IF current_database()
        <> 'supply_chain_forensics_dev'
    THEN

        RAISE EXCEPTION
            'This migration requires the development database';

    END IF;

    IF EXISTS (
        SELECT 1
        FROM pg_stat_activity
        WHERE datname = current_database()
          AND backend_type = 'client backend'
          AND usename NOT IN (
              current_user,
              'sc_policy_reader'
          )
    )
    THEN

        RAISE EXCEPTION
            'Unexpected database sessions detected. Review before continuing.';

    END IF;

END;
$$;

-- Explicitly preserve reader connectivity.

GRANT CONNECT
ON DATABASE supply_chain_forensics_dev
TO sc_policy_reader;

-- Remove unnecessary default access.

REVOKE CONNECT, TEMPORARY
ON DATABASE supply_chain_forensics_dev
FROM PUBLIC;

REVOKE TEMPORARY
ON DATABASE supply_chain_forensics_dev
FROM sc_policy_reader;


-- Verify the resulting access configuration.

DO $$
BEGIN

    IF NOT has_database_privilege(
        'sc_policy_reader',
        current_database(),
        'CONNECT'
    )
    THEN

        RAISE EXCEPTION
            'Reader connectivity must be preserved';

    END IF;

    IF has_database_privilege(
        'sc_policy_reader',
        current_database(),
        'TEMP'
    )
    THEN

        RAISE EXCEPTION
            'Unexpected reader temporary table privilege';

    END IF;

    IF NOT has_database_privilege(
        current_user,
        current_database(),
        'CONNECT'
    )
    THEN

        RAISE EXCEPTION
            'Administrative connectivity must be preserved';

    END IF;

    IF NOT has_database_privilege(
        current_user,
        current_database(),
        'TEMP'
    )
    THEN

        RAISE EXCEPTION
            'Administrative temporary table privilege must be preserved';

    END IF;

END;
$$;

COMMIT;
