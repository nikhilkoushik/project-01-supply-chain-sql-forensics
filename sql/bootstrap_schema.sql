--
-- PostgreSQL database dump
--

\restrict RWHeUyayLgJBrLIDgcR4BrHDQm7qS9KvaIRrYQQCm1OxGFP8cwWJhvd4DEhoyXN

-- Dumped from database version 18.6 (Postgres.app)
-- Dumped by pg_dump version 18.6 (Postgres.app)

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET transaction_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: bpi2019; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA bpi2019;


--
-- Name: olist; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA olist;


SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: procurement_cases; Type: TABLE; Schema: bpi2019; Owner: -
--

CREATE TABLE bpi2019.procurement_cases (
    case_id text NOT NULL,
    purchasing_document text,
    item_number text,
    vendor_id text,
    company text,
    document_type text,
    item_type text,
    item_category text,
    spend_area text,
    sub_spend_area text,
    raw_attributes jsonb
);


--
-- Name: procurement_events; Type: TABLE; Schema: bpi2019; Owner: -
--

CREATE TABLE bpi2019.procurement_events (
    event_number bigint NOT NULL,
    case_id text NOT NULL,
    event_position integer NOT NULL,
    activity text,
    event_timestamp timestamp with time zone,
    resource text,
    event_user text,
    cumulative_net_worth_eur numeric,
    raw_attributes jsonb
);


--
-- Name: procurement_events_event_number_seq; Type: SEQUENCE; Schema: bpi2019; Owner: -
--

ALTER TABLE bpi2019.procurement_events ALTER COLUMN event_number ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME bpi2019.procurement_events_event_number_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: v_procurement_case_summary; Type: VIEW; Schema: bpi2019; Owner: -
--

CREATE VIEW bpi2019.v_procurement_case_summary AS
 SELECT e.case_id,
    c.vendor_id,
    c.company,
    c.document_type,
    c.item_category,
    c.item_type,
    c.spend_area,
    count(*) AS total_events,
    min(e.event_timestamp) AS first_event,
    max(e.event_timestamp) AS last_event,
    round((EXTRACT(epoch FROM (max(e.event_timestamp) - min(e.event_timestamp))) / 86400.0), 2) AS case_duration_days,
    count(*) FILTER (WHERE (e.activity = 'Record Goods Receipt'::text)) AS goods_receipt_count,
    count(*) FILTER (WHERE (e.activity = 'Record Service Entry Sheet'::text)) AS service_entry_count,
    count(*) FILTER (WHERE (e.activity = 'Change Quantity'::text)) AS quantity_change_count,
    count(*) FILTER (WHERE (e.activity = 'Change Price'::text)) AS price_change_count,
    count(*) FILTER (WHERE (e.activity = 'Cancel Goods Receipt'::text)) AS goods_receipt_cancellation_count,
    count(*) FILTER (WHERE (e.activity = 'Cancel Invoice Receipt'::text)) AS invoice_receipt_cancellation_count
   FROM (bpi2019.procurement_events e
     JOIN bpi2019.procurement_cases c ON ((e.case_id = c.case_id)))
  GROUP BY e.case_id, c.vendor_id, c.company, c.document_type, c.item_category, c.item_type, c.spend_area;


--
-- Name: v_procurement_investigation_scorecard; Type: VIEW; Schema: bpi2019; Owner: -
--

CREATE VIEW bpi2019.v_procurement_investigation_scorecard AS
 WITH case_flags AS (
         SELECT v_procurement_case_summary.case_id,
            v_procurement_case_summary.vendor_id,
            v_procurement_case_summary.item_category,
            v_procurement_case_summary.item_type,
            v_procurement_case_summary.total_events,
            v_procurement_case_summary.first_event,
            v_procurement_case_summary.last_event,
            v_procurement_case_summary.case_duration_days,
            v_procurement_case_summary.goods_receipt_count,
            v_procurement_case_summary.service_entry_count,
            v_procurement_case_summary.quantity_change_count,
            v_procurement_case_summary.price_change_count,
            v_procurement_case_summary.goods_receipt_cancellation_count,
            v_procurement_case_summary.invoice_receipt_cancellation_count,
                CASE
                    WHEN (v_procurement_case_summary.case_duration_days > (90)::numeric) THEN 1
                    ELSE 0
                END AS long_duration_flag,
                CASE
                    WHEN ((v_procurement_case_summary.quantity_change_count > 0) OR (v_procurement_case_summary.price_change_count > 0)) THEN 1
                    ELSE 0
                END AS po_modified_flag,
                CASE
                    WHEN ((v_procurement_case_summary.goods_receipt_cancellation_count > 0) OR (v_procurement_case_summary.invoice_receipt_cancellation_count > 0)) THEN 1
                    ELSE 0
                END AS cancellation_flag
           FROM bpi2019.v_procurement_case_summary
          WHERE ((v_procurement_case_summary.first_event >= '2018-01-01 00:00:00-06'::timestamp with time zone) AND (v_procurement_case_summary.last_event < '2020-01-01 00:00:00-06'::timestamp with time zone))
        ), scored_cases AS (
         SELECT case_flags.case_id,
            case_flags.vendor_id,
            case_flags.item_category,
            case_flags.item_type,
            case_flags.total_events,
            case_flags.first_event,
            case_flags.last_event,
            case_flags.case_duration_days,
            case_flags.goods_receipt_count,
            case_flags.service_entry_count,
            case_flags.quantity_change_count,
            case_flags.price_change_count,
            case_flags.goods_receipt_cancellation_count,
            case_flags.invoice_receipt_cancellation_count,
            case_flags.long_duration_flag,
            case_flags.po_modified_flag,
            case_flags.cancellation_flag,
            ((case_flags.long_duration_flag + case_flags.po_modified_flag) + case_flags.cancellation_flag) AS investigation_score
           FROM case_flags
        )
 SELECT case_id,
    vendor_id,
    item_category,
    item_type,
    total_events,
    first_event,
    last_event,
    case_duration_days,
    goods_receipt_count,
    service_entry_count,
    quantity_change_count,
    price_change_count,
    goods_receipt_cancellation_count,
    invoice_receipt_cancellation_count,
    long_duration_flag,
    po_modified_flag,
    cancellation_flag,
    investigation_score,
        CASE
            WHEN (investigation_score >= 2) THEN 'High'::text
            WHEN (investigation_score = 1) THEN 'Medium'::text
            ELSE 'Low'::text
        END AS investigation_priority
   FROM scored_cases;


--
-- Name: v_standard_first_receipt_policy; Type: VIEW; Schema: bpi2019; Owner: -
--

CREATE VIEW bpi2019.v_standard_first_receipt_policy AS
 WITH standard_cases AS (
         SELECT procurement_cases.case_id,
            procurement_cases.item_type,
            procurement_cases.item_category
           FROM bpi2019.procurement_cases
          WHERE (procurement_cases.item_type = 'Standard'::text)
        ), po_dates AS (
         SELECT e.case_id,
            min(e.event_timestamp) AS po_created_at
           FROM (bpi2019.procurement_events e
             JOIN standard_cases c_1 ON ((e.case_id = c_1.case_id)))
          WHERE (e.activity = 'Create Purchase Order Item'::text)
          GROUP BY e.case_id
        ), first_receipts AS (
         SELECT e.case_id,
            min(e.event_timestamp) AS first_gr_at
           FROM (bpi2019.procurement_events e
             JOIN po_dates p_1 ON ((e.case_id = p_1.case_id)))
          WHERE ((e.activity = 'Record Goods Receipt'::text) AND (e.event_timestamp >= p_1.po_created_at))
          GROUP BY e.case_id
        )
 SELECT c.case_id,
    c.item_type,
    c.item_category,
    'STD_MATERIAL'::text AS policy_category,
    p.po_created_at,
    g.first_gr_at,
        CASE
            WHEN (p.po_created_at IS NULL) THEN 'missing_po_creation'::text
            WHEN (g.first_gr_at IS NULL) THEN 'missing_first_receipt'::text
            ELSE 'valid'::text
        END AS evidence_status,
        CASE
            WHEN ((p.po_created_at IS NOT NULL) AND (g.first_gr_at IS NOT NULL)) THEN round((EXTRACT(epoch FROM (g.first_gr_at - p.po_created_at)) / 86400.0), 4)
            ELSE NULL::numeric
        END AS first_receipt_lead_days,
        CASE
            WHEN ((p.po_created_at IS NOT NULL) AND (g.first_gr_at IS NOT NULL)) THEN EXTRACT(epoch FROM (g.first_gr_at - p.po_created_at))
            ELSE NULL::numeric
        END AS first_receipt_elapsed_seconds
   FROM ((standard_cases c
     LEFT JOIN po_dates p ON ((c.case_id = p.case_id)))
     LEFT JOIN first_receipts g ON ((c.case_id = g.case_id)));


--
-- Name: customers; Type: TABLE; Schema: olist; Owner: -
--

CREATE TABLE olist.customers (
    customer_id character varying(32) NOT NULL,
    customer_unique_id character varying(32) NOT NULL,
    customer_zip_code_prefix character(5),
    customer_city text,
    customer_state character(2)
);


--
-- Name: order_items; Type: TABLE; Schema: olist; Owner: -
--

CREATE TABLE olist.order_items (
    order_id character varying(32) NOT NULL,
    order_item_id integer NOT NULL,
    product_id character varying(32) NOT NULL,
    seller_id character varying(32) NOT NULL,
    shipping_limit_date timestamp without time zone,
    price numeric(12,2),
    freight_value numeric(12,2)
);


--
-- Name: orders; Type: TABLE; Schema: olist; Owner: -
--

CREATE TABLE olist.orders (
    order_id character varying(32) NOT NULL,
    customer_id character varying(32) NOT NULL,
    order_status character varying(30) NOT NULL,
    order_purchase_timestamp timestamp without time zone,
    order_approved_at timestamp without time zone,
    order_delivered_carrier_date timestamp without time zone,
    order_delivered_customer_date timestamp without time zone,
    order_estimated_delivery_date timestamp without time zone
);


--
-- Name: products; Type: TABLE; Schema: olist; Owner: -
--

CREATE TABLE olist.products (
    product_id character varying(32) NOT NULL,
    product_category_name text,
    product_name_lenght integer,
    product_description_lenght integer,
    product_photos_qty integer,
    product_weight_g numeric(12,2),
    product_length_cm numeric(12,2),
    product_height_cm numeric(12,2),
    product_width_cm numeric(12,2)
);


--
-- Name: v_delivery_date_exceptions; Type: VIEW; Schema: olist; Owner: -
--

CREATE VIEW olist.v_delivery_date_exceptions AS
 SELECT order_id,
    customer_id,
    order_status,
    order_delivered_customer_date,
    order_estimated_delivery_date
   FROM olist.orders
  WHERE (((order_status)::text = 'delivered'::text) AND (order_delivered_customer_date IS NULL));


--
-- Name: v_delivery_policy_kpi; Type: VIEW; Schema: olist; Owner: -
--

CREATE VIEW olist.v_delivery_policy_kpi AS
 SELECT count(*) AS eligible_orders,
    count(*) FILTER (WHERE ((order_delivered_customer_date)::date <= (order_estimated_delivery_date)::date)) AS on_time_orders,
    (min(order_purchase_timestamp))::date AS first_purchase_date,
    (max(order_purchase_timestamp))::date AS last_purchase_date
   FROM olist.orders
  WHERE (((order_status)::text = 'delivered'::text) AND (order_delivered_customer_date IS NOT NULL) AND (order_estimated_delivery_date IS NOT NULL));


--
-- Name: VIEW v_delivery_policy_kpi; Type: COMMENT; Schema: olist; Owner: -
--

COMMENT ON VIEW olist.v_delivery_policy_kpi IS 'Aggregated historical customer delivery KPI. Preserves existing eligibility rules. Does not determine actual policy compliance.';


--
-- Name: v_order_categories; Type: VIEW; Schema: olist; Owner: -
--

CREATE VIEW olist.v_order_categories AS
 SELECT DISTINCT i.order_id,
    COALESCE(p.product_category_name, 'unknown'::text) AS product_category
   FROM (olist.order_items i
     JOIN olist.products p ON (((i.product_id)::text = (p.product_id)::text)));


--
-- Name: v_order_logistics; Type: VIEW; Schema: olist; Owner: -
--

CREATE VIEW olist.v_order_logistics AS
 SELECT i.order_id,
    count(*) AS item_count,
    sum(p.product_weight_g) AS total_weight_g,
    sum(((p.product_length_cm * p.product_height_cm) * p.product_width_cm)) AS total_product_volume_cm3,
    sum(i.freight_value) AS freight_total,
    sum(i.price) AS product_value,
    count(*) FILTER (WHERE ((p.product_weight_g IS NULL) OR (p.product_length_cm IS NULL) OR (p.product_height_cm IS NULL) OR (p.product_width_cm IS NULL))) AS items_missing_physical_data
   FROM (olist.order_items i
     JOIN olist.products p ON (((i.product_id)::text = (p.product_id)::text)))
  GROUP BY i.order_id;


--
-- Name: v_order_value; Type: VIEW; Schema: olist; Owner: -
--

CREATE VIEW olist.v_order_value AS
 SELECT order_id,
    count(*) AS item_count,
    sum(price) AS product_value,
    sum(freight_value) AS freight_total,
    sum((price + freight_value)) AS order_total
   FROM olist.order_items
  GROUP BY order_id;


--
-- Name: v_order_weight; Type: VIEW; Schema: olist; Owner: -
--

CREATE VIEW olist.v_order_weight AS
 SELECT i.order_id,
    count(*) AS total_items,
    sum(p.product_weight_g) AS total_weight_g,
    count(*) FILTER (WHERE (p.product_weight_g IS NULL)) AS items_missing_weight
   FROM (olist.order_items i
     JOIN olist.products p ON (((i.product_id)::text = (p.product_id)::text)))
  GROUP BY i.order_id;


--
-- Name: v_seller_orders; Type: VIEW; Schema: olist; Owner: -
--

CREATE VIEW olist.v_seller_orders AS
 SELECT DISTINCT seller_id,
    order_id
   FROM olist.order_items;


--
-- Name: v_seller_delivery_performance; Type: VIEW; Schema: olist; Owner: -
--

CREATE VIEW olist.v_seller_delivery_performance AS
 SELECT s.seller_id,
    count(*) AS delivered_orders,
    count(*) FILTER (WHERE ((o.order_delivered_customer_date)::date > (o.order_estimated_delivery_date)::date)) AS late_orders,
    round(((100.0 * (count(*) FILTER (WHERE ((o.order_delivered_customer_date)::date > (o.order_estimated_delivery_date)::date)))::numeric) / (NULLIF(count(*), 0))::numeric), 2) AS late_order_percentage
   FROM (olist.v_seller_orders s
     JOIN olist.orders o ON (((s.order_id)::text = (o.order_id)::text)))
  WHERE (((o.order_status)::text = 'delivered'::text) AND (o.order_delivered_customer_date IS NOT NULL) AND (o.order_estimated_delivery_date IS NOT NULL))
  GROUP BY s.seller_id;


--
-- Name: v_seller_order_policy_kpi; Type: VIEW; Schema: olist; Owner: -
--

CREATE VIEW olist.v_seller_order_policy_kpi AS
 WITH seller_order_handoffs AS (
         SELECT i.seller_id,
            i.order_id,
            min(i.shipping_limit_date) AS shipping_deadline,
            o.order_delivered_carrier_date AS carrier_handoff
           FROM (olist.order_items i
             JOIN olist.orders o ON (((i.order_id)::text = (o.order_id)::text)))
          WHERE ((o.order_delivered_carrier_date IS NOT NULL) AND (i.shipping_limit_date IS NOT NULL))
          GROUP BY i.seller_id, i.order_id, o.order_delivered_carrier_date
        )
 SELECT count(*) AS eligible_seller_orders,
    count(*) FILTER (WHERE (carrier_handoff <= shipping_deadline)) AS on_time_seller_orders,
    count(*) FILTER (WHERE (carrier_handoff > shipping_deadline)) AS late_seller_orders,
    round(((100.0 * (count(*) FILTER (WHERE (carrier_handoff <= shipping_deadline)))::numeric) / (NULLIF(count(*), 0))::numeric), 2) AS on_time_percentage
   FROM seller_order_handoffs;


--
-- Name: v_seller_shipping_performance; Type: VIEW; Schema: olist; Owner: -
--

CREATE VIEW olist.v_seller_shipping_performance AS
 SELECT i.seller_id,
    count(*) AS analyzed_items,
    count(*) FILTER (WHERE (o.order_delivered_carrier_date > i.shipping_limit_date)) AS after_deadline_items,
    round(((100.0 * (count(*) FILTER (WHERE (o.order_delivered_carrier_date > i.shipping_limit_date)))::numeric) / (NULLIF(count(*), 0))::numeric), 2) AS after_deadline_percentage
   FROM (olist.order_items i
     JOIN olist.orders o ON (((i.order_id)::text = (o.order_id)::text)))
  WHERE (((o.order_status)::text = 'delivered'::text) AND (o.order_delivered_carrier_date IS NOT NULL) AND (i.shipping_limit_date IS NOT NULL))
  GROUP BY i.seller_id;


--
-- Name: v_seller_scorecard; Type: VIEW; Schema: olist; Owner: -
--

CREATE VIEW olist.v_seller_scorecard AS
 SELECT d.seller_id,
    d.delivered_orders,
    d.late_orders,
    d.late_order_percentage,
    s.analyzed_items,
    s.after_deadline_items,
    s.after_deadline_percentage,
        CASE
            WHEN ((d.late_order_percentage >= (15)::numeric) AND (s.after_deadline_percentage >= (20)::numeric)) THEN 'High'::text
            WHEN ((d.late_order_percentage >= (15)::numeric) OR (s.after_deadline_percentage >= (20)::numeric)) THEN 'Medium'::text
            ELSE 'Low'::text
        END AS investigation_priority
   FROM (olist.v_seller_delivery_performance d
     JOIN olist.v_seller_shipping_performance s ON (((d.seller_id)::text = (s.seller_id)::text)))
  WHERE ((d.delivered_orders >= 30) AND (s.analyzed_items >= 30));


--
-- Name: v_state_delivery_performance; Type: VIEW; Schema: olist; Owner: -
--

CREATE VIEW olist.v_state_delivery_performance AS
 SELECT c.customer_state,
    count(*) AS total_deliveries,
    count(*) FILTER (WHERE ((o.order_delivered_customer_date)::date <= (o.order_estimated_delivery_date)::date)) AS on_time_deliveries,
    count(*) FILTER (WHERE ((o.order_delivered_customer_date)::date > (o.order_estimated_delivery_date)::date)) AS late_deliveries,
    round(((100.0 * (count(*) FILTER (WHERE ((o.order_delivered_customer_date)::date > (o.order_estimated_delivery_date)::date)))::numeric) / (NULLIF(count(*), 0))::numeric), 2) AS late_delivery_percentage,
    round(avg(((o.order_estimated_delivery_date)::date - (o.order_purchase_timestamp)::date)), 2) AS avg_promised_days,
    round(avg(((o.order_delivered_customer_date)::date - (o.order_purchase_timestamp)::date)), 2) AS avg_actual_days,
    round(avg(((o.order_delivered_customer_date)::date - (o.order_estimated_delivery_date)::date)), 2) AS avg_days_early_or_late
   FROM (olist.orders o
     JOIN olist.customers c ON (((o.customer_id)::text = (c.customer_id)::text)))
  WHERE (((o.order_status)::text = 'delivered'::text) AND (o.order_delivered_customer_date IS NOT NULL) AND (o.order_estimated_delivery_date IS NOT NULL) AND (o.order_purchase_timestamp IS NOT NULL))
  GROUP BY c.customer_state;


--
-- Name: procurement_cases procurement_cases_pkey; Type: CONSTRAINT; Schema: bpi2019; Owner: -
--

ALTER TABLE ONLY bpi2019.procurement_cases
    ADD CONSTRAINT procurement_cases_pkey PRIMARY KEY (case_id);


--
-- Name: procurement_events procurement_events_pkey; Type: CONSTRAINT; Schema: bpi2019; Owner: -
--

ALTER TABLE ONLY bpi2019.procurement_events
    ADD CONSTRAINT procurement_events_pkey PRIMARY KEY (event_number);


--
-- Name: procurement_events uq_case_event_position; Type: CONSTRAINT; Schema: bpi2019; Owner: -
--

ALTER TABLE ONLY bpi2019.procurement_events
    ADD CONSTRAINT uq_case_event_position UNIQUE (case_id, event_position);


--
-- Name: customers customers_pkey; Type: CONSTRAINT; Schema: olist; Owner: -
--

ALTER TABLE ONLY olist.customers
    ADD CONSTRAINT customers_pkey PRIMARY KEY (customer_id);


--
-- Name: orders orders_pkey; Type: CONSTRAINT; Schema: olist; Owner: -
--

ALTER TABLE ONLY olist.orders
    ADD CONSTRAINT orders_pkey PRIMARY KEY (order_id);


--
-- Name: order_items pk_order_items; Type: CONSTRAINT; Schema: olist; Owner: -
--

ALTER TABLE ONLY olist.order_items
    ADD CONSTRAINT pk_order_items PRIMARY KEY (order_id, order_item_id);


--
-- Name: products products_pkey; Type: CONSTRAINT; Schema: olist; Owner: -
--

ALTER TABLE ONLY olist.products
    ADD CONSTRAINT products_pkey PRIMARY KEY (product_id);


--
-- Name: idx_bpi_cancel_gr_recent; Type: INDEX; Schema: bpi2019; Owner: -
--

CREATE INDEX idx_bpi_cancel_gr_recent ON bpi2019.procurement_events USING btree (event_timestamp DESC) WHERE (activity = 'Cancel Goods Receipt'::text);


--
-- Name: idx_customers_state; Type: INDEX; Schema: olist; Owner: -
--

CREATE INDEX idx_customers_state ON olist.customers USING btree (customer_state);


--
-- Name: idx_orders_customer_id; Type: INDEX; Schema: olist; Owner: -
--

CREATE INDEX idx_orders_customer_id ON olist.orders USING btree (customer_id);


--
-- Name: procurement_events fk_procurement_case; Type: FK CONSTRAINT; Schema: bpi2019; Owner: -
--

ALTER TABLE ONLY bpi2019.procurement_events
    ADD CONSTRAINT fk_procurement_case FOREIGN KEY (case_id) REFERENCES bpi2019.procurement_cases(case_id);


--
-- Name: order_items fk_order_items_orders; Type: FK CONSTRAINT; Schema: olist; Owner: -
--

ALTER TABLE ONLY olist.order_items
    ADD CONSTRAINT fk_order_items_orders FOREIGN KEY (order_id) REFERENCES olist.orders(order_id);


--
-- Name: order_items fk_order_items_products; Type: FK CONSTRAINT; Schema: olist; Owner: -
--

ALTER TABLE ONLY olist.order_items
    ADD CONSTRAINT fk_order_items_products FOREIGN KEY (product_id) REFERENCES olist.products(product_id);


--
-- Name: orders fk_orders_customers; Type: FK CONSTRAINT; Schema: olist; Owner: -
--

ALTER TABLE ONLY olist.orders
    ADD CONSTRAINT fk_orders_customers FOREIGN KEY (customer_id) REFERENCES olist.customers(customer_id);


--
-- PostgreSQL database dump complete
--

\unrestrict RWHeUyayLgJBrLIDgcR4BrHDQm7qS9KvaIRrYQQCm1OxGFP8cwWJhvd4DEhoyXN

