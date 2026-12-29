-- Keep the orders in memory, so that the plans show the same numbers in every run.
CREATE EXTENSION pg_prewarm;
SELECT pg_prewarm('orders');
