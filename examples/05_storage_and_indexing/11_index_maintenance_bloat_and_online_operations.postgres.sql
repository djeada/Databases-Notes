-- The indexes that have gathered on the big shop after some years ...
CREATE INDEX orders_customer ON orders (customer_id);
CREATE INDEX orders_customer_date ON orders (customer_id, order_date);
CREATE INDEX orders_date ON orders (order_date);
CREATE INDEX orders_status ON orders (status);
CREATE INDEX idx_orders_cust ON orders (customer_id);
CREATE INDEX items_product ON order_items (product_id);

-- ... and a day of work, so that there is something to count. EXECUTE makes the server plan
-- each query with its own value, as it does for a query that arrives from a program.
DO $$
BEGIN
    FOR customer IN 1..3000 LOOP  -- the page "my orders"
        EXECUTE format('SELECT * FROM orders WHERE customer_id = %s ORDER BY order_date DESC LIMIT 20', customer);
    END LOOP;
    FOR customer IN 1..200 LOOP  -- the service on the telephone
        EXECUTE format('SELECT * FROM orders WHERE customer_id = %s', customer);
    END LOOP;
    FOR number IN 1..5000 LOOP  -- an order and its lines
        EXECUTE format('SELECT * FROM orders WHERE order_id = %s', number * 199);
        EXECUTE format('SELECT * FROM order_items WHERE order_id = %s', number * 199);
    END LOOP;
    FOR day IN 1..30 LOOP  -- the daily report
        EXECUTE format('SELECT count(*) FROM orders WHERE order_date = DATE ''2025-12-01'' + %s', day);
    END LOOP;
    FOR product IN 1..50 LOOP  -- sales of a book
        EXECUTE format('SELECT sum(quantity) FROM order_items WHERE product_id = %s', product * 10);
    END LOOP;
END $$;
SELECT pg_stat_force_next_flush();
