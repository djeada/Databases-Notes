-- The big shop keeps very detailed statistics about its keys, so that the plans in the notes never
-- change. With them PostgreSQL needs 50 ms to plan a query with a list of 500 keys. Go back to the
-- normal amount, with which it needs less than a millisecond.
ALTER TABLE orders ALTER COLUMN order_id SET STATISTICS DEFAULT;
ALTER TABLE order_items ALTER COLUMN order_id SET STATISTICS DEFAULT;
ANALYZE orders, order_items;
