-- Loads the table order_items into the memory of the server, so that the plans of the note
-- say "shared hit" for its pages, whatever was read before.
CREATE EXTENSION pg_prewarm;
SELECT pg_prewarm('order_items');
