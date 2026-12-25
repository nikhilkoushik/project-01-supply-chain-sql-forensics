-- Add missing referential integrity constraints.

BEGIN;

DO $$
BEGIN

    IF current_database() <> 'supply_chain_forensics_dev'
    THEN

        RAISE EXCEPTION
            'This migration requires the development database';

    END IF;

END;
$$;

SET LOCAL lock_timeout = '5s';

ALTER TABLE olist.orders

ADD CONSTRAINT fk_orders_customers

FOREIGN KEY (customer_id)

REFERENCES olist.customers(customer_id)

NOT VALID;


ALTER TABLE olist.order_items

ADD CONSTRAINT fk_order_items_products

FOREIGN KEY (product_id)

REFERENCES olist.products(product_id)

NOT VALID;


ALTER TABLE olist.orders

VALIDATE CONSTRAINT fk_orders_customers;


ALTER TABLE olist.order_items

VALIDATE CONSTRAINT fk_order_items_products;

COMMIT;
