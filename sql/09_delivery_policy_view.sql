-- Project 1: Supply Chain SQL Forensics
--
-- Restricted customer delivery KPI interface.
--
-- Preserves existing historical KPI semantics.
-- Policy thresholds remain in the policy engine.

BEGIN;

CREATE OR REPLACE VIEW
    olist.v_delivery_policy_kpi AS

SELECT

    COUNT(*) AS eligible_orders,

    COUNT(*) FILTER (
        WHERE order_delivered_customer_date::date
            <= order_estimated_delivery_date::date
    ) AS on_time_orders,

    MIN(order_purchase_timestamp)::date
        AS first_purchase_date,

    MAX(order_purchase_timestamp)::date
        AS last_purchase_date

FROM olist.orders

WHERE order_status = 'delivered'

  AND order_delivered_customer_date IS NOT NULL

  AND order_estimated_delivery_date IS NOT NULL;

COMMENT ON VIEW olist.v_delivery_policy_kpi IS
    'Aggregated historical customer delivery KPI. '
    'Preserves existing eligibility rules. '
    'Does not determine actual policy compliance.';

COMMIT;
