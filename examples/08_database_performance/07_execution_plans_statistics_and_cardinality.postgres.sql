-- Keep the tables in memory, so that the plans show the same numbers of pages in every run.
CREATE EXTENSION pg_prewarm;
SELECT pg_prewarm('orders'), pg_prewarm('customers'), pg_prewarm('customers_pkey');
