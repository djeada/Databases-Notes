-- Vacuum by hand only, so that the steps of the note come out the same in every run.
ALTER TABLE orders SET (autovacuum_enabled = off);
ALTER DATABASE shop SET max_parallel_workers_per_gather = 0;
CREATE EXTENSION pgstattuple;
