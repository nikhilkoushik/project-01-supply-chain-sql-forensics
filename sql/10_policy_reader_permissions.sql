-- Project 1: Supply Chain SQL Forensics
--
-- Development database permission provisioning.
-- Requires an existing sc_policy_reader role.

BEGIN;

DO $$
BEGIN

    IF current_database()
        <> 'supply_chain_forensics_dev'
    THEN

        RAISE EXCEPTION
            'This migration requires the development database';

    END IF;

END;
$$;

GRANT USAGE ON SCHEMA
    olist,
    bpi2019
TO sc_policy_reader;

GRANT SELECT ON TABLE
    olist.v_delivery_policy_kpi,
    olist.v_seller_order_policy_kpi,
    bpi2019.v_standard_first_receipt_policy
TO sc_policy_reader;

REVOKE SELECT ON TABLE
    olist.orders
FROM sc_policy_reader;

-- Verify the effective access boundary.

DO $$
BEGIN

    IF has_any_column_privilege(
        'sc_policy_reader',
        'olist.orders',
        'SELECT'
    )
    THEN

        RAISE EXCEPTION
            'Unexpected raw orders access remains';

    END IF;

    IF NOT has_table_privilege(
        'sc_policy_reader',
        'olist.v_delivery_policy_kpi',
        'SELECT'
    )
    THEN

        RAISE EXCEPTION
            'Delivery KPI view access is missing';

    END IF;

    IF NOT has_table_privilege(
        'sc_policy_reader',
        'olist.v_seller_order_policy_kpi',
        'SELECT'
    )
    THEN

        RAISE EXCEPTION
            'Seller KPI view access is missing';

    END IF;

    IF NOT has_table_privilege(
        'sc_policy_reader',
        'bpi2019.v_standard_first_receipt_policy',
        'SELECT'
    )
    THEN

        RAISE EXCEPTION
            'Procurement policy view access is missing';

    END IF;

END;
$$;

COMMIT;
