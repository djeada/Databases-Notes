-- 100,000 reviews: one for the first book of every tenth order.
CREATE TABLE reviews (
    review_id   INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers (customer_id),
    product_id  INTEGER NOT NULL REFERENCES products (product_id),
    stars       INTEGER NOT NULL CHECK (stars BETWEEN 1 AND 5)
);
INSERT INTO reviews (customer_id, product_id, stars)
SELECT customer_id, product_id, 5 - order_id % 4
FROM orders JOIN order_items USING (order_id)
WHERE order_id % 10 = 0 AND line_number = 1
ORDER BY order_id;

-- The big shop keeps very detailed statistics about its keys, with which PostgreSQL needs 50 ms to
-- plan a query with a list of 500 keys. With the normal amount it needs less than a millisecond.
ALTER TABLE orders ALTER COLUMN order_id SET STATISTICS DEFAULT;
ALTER TABLE order_items ALTER COLUMN order_id SET STATISTICS DEFAULT;
ANALYZE orders, order_items, reviews;
