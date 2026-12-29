\set product 10 * random_zipfian(1, 500, 1.1)
\set customer random(1, 50000)
BEGIN;
UPDATE products SET stock = stock - 1 WHERE product_id = :product AND stock > 0;
INSERT INTO orders VALUES (nextval('new_order'), :customer, '2026-01-02', 'open') RETURNING order_id \gset
INSERT INTO order_items VALUES (:order_id, 1, :product, 1, 1000);
COMMIT;
