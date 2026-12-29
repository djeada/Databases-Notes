-- PostgreSQL as a router: the table recent_orders lies on the four servers of shards.py.
-- The servers need not run yet; PostgreSQL connects when the table is used for the first time.

CREATE EXTENSION postgres_fdw;

CREATE SERVER shard1 FOREIGN DATA WRAPPER postgres_fdw OPTIONS (host '127.0.0.11', dbname 'shop', async_capable 'true', batch_size '1000');
CREATE SERVER shard2 FOREIGN DATA WRAPPER postgres_fdw OPTIONS (host '127.0.0.12', dbname 'shop', async_capable 'true', batch_size '1000');
CREATE SERVER shard3 FOREIGN DATA WRAPPER postgres_fdw OPTIONS (host '127.0.0.13', dbname 'shop', async_capable 'true', batch_size '1000');
CREATE SERVER shard4 FOREIGN DATA WRAPPER postgres_fdw OPTIONS (host '127.0.0.14', dbname 'shop', async_capable 'true', batch_size '1000');

CREATE USER MAPPING FOR shop SERVER shard1 OPTIONS (user 'shop');
CREATE USER MAPPING FOR shop SERVER shard2 OPTIONS (user 'shop');
CREATE USER MAPPING FOR shop SERVER shard3 OPTIONS (user 'shop');
CREATE USER MAPPING FOR shop SERVER shard4 OPTIONS (user 'shop');

CREATE TABLE recent_orders (LIKE orders) PARTITION BY HASH (customer_id);
CREATE FOREIGN TABLE recent_1 PARTITION OF recent_orders FOR VALUES WITH (MODULUS 4, REMAINDER 0) SERVER shard1 OPTIONS (table_name 'recent_orders');
CREATE FOREIGN TABLE recent_2 PARTITION OF recent_orders FOR VALUES WITH (MODULUS 4, REMAINDER 1) SERVER shard2 OPTIONS (table_name 'recent_orders');
CREATE FOREIGN TABLE recent_3 PARTITION OF recent_orders FOR VALUES WITH (MODULUS 4, REMAINDER 2) SERVER shard3 OPTIONS (table_name 'recent_orders');
CREATE FOREIGN TABLE recent_4 PARTITION OF recent_orders FOR VALUES WITH (MODULUS 4, REMAINDER 3) SERVER shard4 OPTIONS (table_name 'recent_orders');
