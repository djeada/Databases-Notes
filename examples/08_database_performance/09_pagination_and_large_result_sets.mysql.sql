-- 50,000 more orders, 200 for each day from 6 February 2025 on, and the index of the note.
SET SESSION cte_max_recursion_depth = 100000;
INSERT INTO orders (order_id, customer_id, order_date, status)
WITH RECURSIVE n (i) AS (SELECT 1000 UNION ALL SELECT i + 1 FROM n WHERE i < 50999)
SELECT i, 1 + i % 3, DATE_ADD('2025-02-01', INTERVAL i DIV 200 DAY), 'completed' FROM n;
CREATE INDEX orders_newest ON orders (order_date DESC, order_id DESC);
ANALYZE TABLE orders;
