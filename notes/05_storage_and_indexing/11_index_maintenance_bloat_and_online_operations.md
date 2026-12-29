# Index Maintenance, Bloat, Redundancy, and Online Operations

The bookshop is three years old, and its table of orders has six indexes. One was created with the table, one for a report, two by colleagues who did not know of each other, and about the rest nobody remembers anything. Every new order has to be entered into all of them. Which ones can go?

And when that is decided, how does one add or remove an index in a shop that is open day and night? And must an index be rebuilt from time to time, as so many maintenance scripts do every Sunday? These are the three questions of this note.

## Taking stock

For this note the large bookshop has been given the indexes of three years and one day of work: 3,000 customers have looked at "my orders", 5,000 orders were opened with their lines, and a few reports were made. PostgreSQL counts how often each index is used:

<!-- run: postgres big -->
```sql
SELECT s.relname AS "table", s.indexrelname AS index, pg_size_pretty(pg_relation_size(s.indexrelid)) AS size,
       s.idx_scan AS scans, c.contype AS "constraint", i.indisvalid AS valid
FROM pg_stat_user_indexes AS s
JOIN pg_index AS i USING (indexrelid)
LEFT JOIN pg_constraint AS c ON c.conindid = s.indexrelid AND c.contype IN ('p', 'u', 'x')
WHERE s.relname LIKE 'order%'
ORDER BY s.relname, s.idx_scan;
```
```text
    table    |        index         |  size   | scans | constraint | valid
-------------+----------------------+---------+-------+------------+-------
 order_items | items_product        | 12 MB   |    50 |            | t
 order_items | order_items_pkey     | 39 MB   |  5000 | p          | t
 orders      | orders_status        | 6904 kB |     0 |            | t
 orders      | orders_customer      | 7776 kB |     0 |            | t
 orders      | orders_customer_date | 21 MB   |     5 |            | t
 orders      | orders_date          | 7104 kB |    30 |            | t
 orders      | idx_orders_cust      | 7776 kB |  3195 |            | t
 orders      | orders_pkey          | 21 MB   |  5000 | p          | t
(8 rows)
```

It is tempting to delete whatever has a zero. Let us look more closely first.

An index with an entry in the column `constraint` enforces a rule, a primary key (`p`) or a unique constraint (`u`). It works at every `INSERT`, whether anybody searches with it or not, and PostgreSQL refuses to drop it:

```sql
DROP INDEX orders_pkey;
```
```text
ERROR:  cannot drop index orders_pkey because constraint orders_pkey on table orders requires it
HINT:  You can drop constraint orders_pkey on table orders instead.
```

Nobody has used `orders_status`. But a day is a short time. The tax report comes once a year, and the server counts from the last reset of the statistics or the last crash. It also counts only its own queries. If the reports run on a replica, the numbers have to be looked up there as well. Since version 16 the view has a column `last_idx_scan` with the time of the last use, which is often more telling than the count.

The next two are twins: `orders_customer` and `idx_orders_cust` have the same definition. One has 3,195 scans and the other none, but that says nothing about which is better. The planner had two equal offers and took one of them. Twins can be found by comparing the definitions:

```sql
SELECT indrelid::regclass AS "table", array_agg(indexrelid::regclass) AS twins
FROM pg_index GROUP BY indrelid, indkey::text, indclass::text, indpred::text, indexprs::text HAVING count(*) > 1;
```
```text
 table  |               twins
--------+-----------------------------------
 orders | {orders_customer,idx_orders_cust}
(1 row)
```

One of the two is certainly superfluous, and it was not free: it has been written with every order for all this time.

Finally `orders_customer_date`. It is three times as large as the others and was used five times. Is it worth keeping? The five are the customers with the longest histories among the 3,000. For somebody with seven orders the planner takes the small index, fetches all seven and sorts them. Customer 2158 has 1,921 orders:

```sql
EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT * FROM orders WHERE customer_id = 2158 ORDER BY order_date DESC LIMIT 20;
```
```text
                                         QUERY PLAN
--------------------------------------------------------------------------------------------
 Limit (actual rows=20.00 loops=1)
   Buffers: shared hit=8 read=11
   ->  Index Scan Backward using orders_customer_date on orders (actual rows=20.00 loops=1)
         Index Cond: (customer_id = 2158)
         Index Searches: 1
         Buffers: shared hit=8 read=11
...
```

## A rehearsal

What would happen to this query without the index? In PostgreSQL one can try it out, because `DROP INDEX` belongs to the transaction like everything else:

```sql
BEGIN;
DROP INDEX orders_customer_date;
EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT * FROM orders WHERE customer_id = 2158 ORDER BY order_date DESC LIMIT 20;
ROLLBACK;
```
```text
BEGIN
DROP INDEX
                                    QUERY PLAN
-----------------------------------------------------------------------------------
 Limit (actual rows=20.00 loops=1)
   Buffers: shared hit=120 read=32
   ->  Index Scan Backward using orders_date on orders (actual rows=20.00 loops=1)
         Filter: (customer_id = 2158)
         Rows Removed by Filter: 9775
         Index Searches: 1
         Buffers: shared hit=120 read=32
 Planning:
   Buffers: shared hit=5
(9 rows)

ROLLBACK
```

The planner now takes the index on the date. It walks back from the newest order of the whole shop and skips 9,775 orders of other people until it has found twenty of this customer. That makes 152 pages instead of 19, and it goes so well only because the customer has bought something recently. The number of scans says how often an index is used, but not how much each use has saved.

Now the opposite experiment, both of the twins gone and the large index alone:

```sql
BEGIN;
DROP INDEX orders_customer, idx_orders_cust;
EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT * FROM orders WHERE customer_id = 1 ORDER BY order_date DESC LIMIT 20;
ROLLBACK;
```
```text
BEGIN
DROP INDEX
                                       QUERY PLAN
----------------------------------------------------------------------------------------
 Limit (actual rows=7.00 loops=1)
   Buffers: shared hit=8 read=5
   ->  Sort (actual rows=7.00 loops=1)
         Sort Key: order_date DESC
         Sort Method: quicksort  Memory: 25kB
         Buffers: shared hit=8 read=5
         ->  Bitmap Heap Scan on orders (actual rows=7.00 loops=1)
               Recheck Cond: (customer_id = 1)
               Heap Blocks: exact=7
               Buffers: shared hit=5 read=5
               ->  Bitmap Index Scan on orders_customer_date (actual rows=7.00 loops=1)
                     Index Cond: (customer_id = 1)
                     Index Searches: 1
                     Buffers: shared hit=2 read=1
 Planning:
   Buffers: shared hit=21
(16 rows)

ROLLBACK
```

The bitmap scan finds Alice's seven orders with ten pages, exactly as many as with the small index. An index on `(customer_id, order_date)` can do everything that one on `customer_id` can, since it is [sorted by customer first](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/07_composite_indexes_and_column_order.md). So the list shrinks by both twins, 15 MB together, and the index with the five scans stays. The scans had suggested the opposite.

An index that is the beginning of another one is nearly always superfluous, but look for three exceptions: it is unique and the longer one is not, it has a `WHERE` that makes it tiny, or it is so much smaller that a query reading large parts of it notices.

Do the rehearsal on a copy or in a quiet minute. `DROP INDEX` locks the whole table until the `ROLLBACK`, even for readers. MySQL has a gentler way. An index can be made [invisible](https://dev.mysql.com/doc/refman/9.7/en/invisible-indexes.html), which means that it is still kept up to date but not used, and after a week without complaints it is dropped:

<!-- run: mysql -->
```sql
CREATE INDEX orders_date ON orders (order_date);
ALTER TABLE orders ALTER INDEX orders_date INVISIBLE;
EXPLAIN FORMAT=TREE SELECT * FROM orders WHERE order_date = '2025-01-12';
ALTER TABLE orders ALTER INDEX orders_date VISIBLE;
EXPLAIN FORMAT=TREE SELECT * FROM orders WHERE order_date = '2025-01-12';
```
```text
Query OK, 0 rows affected
Records: 0  Duplicates: 0  Warnings: 0

Query OK, 0 rows affected
Records: 0  Duplicates: 0  Warnings: 0

+--------------------------------------------------------------------------------------------------------------------------+
| EXPLAIN                                                                                                                  |
+--------------------------------------------------------------------------------------------------------------------------+
| -> Filter: (orders.order_date = DATE'2025-01-12')  (cost=0.55 rows=1.5)
    -> Table scan on orders  (cost=0.55 rows=3)
 |
+--------------------------------------------------------------------------------------------------------------------------+
1 row in set

Query OK, 0 rows affected
Records: 0  Duplicates: 0  Warnings: 0

+-------------------------------------------------------------------------------------------------+
| EXPLAIN                                                                                         |
+-------------------------------------------------------------------------------------------------+
| -> Index lookup on orders using orders_date (order_date = DATE'2025-01-12')  (cost=0.7 rows=2)
 |
+-------------------------------------------------------------------------------------------------+
1 row in set
```

## Building while the shop is open

The packing department needs an index on the status and the date. Session A is just completing an order, B creates the index, and C wants to complete another order:

<!-- run: postgres big -->
```text
A> BEGIN;
BEGIN
A> UPDATE orders SET status = 'completed' WHERE order_id = 999999;
UPDATE 1
B> CREATE INDEX orders_status_date ON orders (status, order_date);
(B waits)
C> UPDATE orders SET status = 'completed' WHERE order_id = 1000000;
(C waits)
A> COMMIT;
COMMIT
(B goes on)
CREATE INDEX
(C goes on)
UPDATE 1
```

`CREATE INDEX` must not miss any row, so it locks the table against all changes. Reading goes on, but nobody can order anything until it has finished. On this table that is less than a second. On one a thousand times larger it is an outage.

The transcript shows a second trap. B has to wait for A, who came first, and C has to wait behind B, although A and C do not disturb each other at all. A single forgotten transaction and an index that would take one second can stop the shop for as long as the transaction stays open. Therefore set a limit before every such command. It gives up and lets the others pass:

```text
A> BEGIN;
BEGIN
A> UPDATE orders SET status = 'completed' WHERE order_id = 999998;
UPDATE 1
B> SET lock_timeout = '500ms';
SET
B> CREATE INDEX orders_status_day ON orders (status, order_date);
ERROR:  canceling statement due to lock timeout
A> COMMIT;
COMMIT
```

The other way is `CONCURRENTLY`:

```sql
DROP INDEX orders_status_date;
```

```text
A> BEGIN;
BEGIN
A> UPDATE orders SET status = 'completed' WHERE order_id = 999997;
UPDATE 1
B> RESET lock_timeout;
RESET
B> CREATE INDEX CONCURRENTLY orders_status_date ON orders (status, order_date);
(B waits)
C> UPDATE orders SET status = 'completed' WHERE order_id = 999996;
UPDATE 1
A> COMMIT;
COMMIT
(B goes on)
CREATE INDEX
```

This time C goes through at once. PostgreSQL first announces the index, so that every new change is entered into it, then reads the table, and then reads it a second time to add what has been missed in between. B still has to wait for A, because A's changes were made before the announcement, but nobody has to wait for B. The price is [two passes over the table instead of one](https://www.postgresql.org/docs/18/sql-createindex.html#SQL-CREATEINDEX-CONCURRENTLY), and that the command cannot be part of a transaction. That is why migration tools need a special mark for it.

It can also fail halfway. A colleague believes that no customer orders twice on the same day:

<!-- run: postgres big varies: /\(\d+, \S+\)/ -->
```sql
CREATE UNIQUE INDEX CONCURRENTLY one_order_a_day ON orders (customer_id, order_date);
SELECT indexrelid::regclass AS index, indisvalid AS valid, pg_size_pretty(pg_relation_size(indexrelid)) AS size
FROM pg_index WHERE NOT indisvalid;
```
```text
ERROR:  could not create unique index "one_order_a_day"
DETAIL:  Key (customer_id, order_date)=(28018, 2024-10-13) is duplicated.
      index      | valid |  size
-----------------+-------+---------
 one_order_a_day | f     | 0 bytes
(1 row)
```

That is not so, and the remains of the index are still there. These are empty, because the build failed in the first pass. If it fails in the second, every new order is entered into an index that no query may use, and that [even enforces its rule](https://www.postgresql.org/docs/18/sql-createindex.html#SQL-CREATEINDEX-CONCURRENTLY). Remove such remains with `DROP INDEX CONCURRENTLY`, and look for `indisvalid = false` whenever a migration has been interrupted. The view `pg_stat_progress_create_index` shows how far a running build has come.

"Concurrently" does not mean "for free". The whole index goes through the write-ahead log, and from there to every replica:

<!-- run: postgres big -->
```sql
DROP INDEX CONCURRENTLY one_order_a_day;
SELECT pg_current_wal_lsn() AS before \gset
CREATE INDEX CONCURRENTLY items_product_order ON order_items (product_id, order_id);
SELECT pg_size_pretty(pg_relation_size('items_product_order')) AS index_size,
       round(pg_wal_lsn_diff(pg_current_wal_lsn(), :'before') / 1024 / 1024) AS log_in_mb;
DROP INDEX items_product_order;
```
```text
DROP INDEX
CREATE INDEX
 index_size | log_in_mb
------------+-----------
 39 MB      |        35
(1 row)

DROP INDEX
```

An index of 40 GB therefore means nearly as much for each replica to receive and to write, and as long as it does, it may lag behind. Build one index at a time, and not in the hour in which the shop earns its money.

## Do indexes wear out?

The pages of a new index are filled to 90%. Rows are deleted and changed, entries disappear, and the pages become emptier. This is called **bloat**. How bad it gets depends less on the amount of change than on *where* the new entries go.

The program [`leaf_fill.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/05_storage_and_indexing/leaf_fill.py) walks through the lowest level of an index from the smallest to the largest value and prints how full the pages are, in ten sections. We compare the two indexes of the order lines, the primary key `(order_id, line_number)` and the index on the product:

```console
$ python -m leaf_fill order_items_pkey items_product
index                size   filling in percent, from the smallest to the largest value
order_items_pkey    39 MB    90  90  90  90  90  90  90  90  90  90
items_product       12 MB    89  89  89  88  89  89  88  88  89  89
```

Now the shop clears out. The lines of all completed orders before 2025 are deleted, more than half of the table, and vacuum removes their entries:

```sql
DELETE FROM order_items USING orders
WHERE orders.order_id = order_items.order_id AND order_date < '2025-01-01' AND status = 'completed';
VACUUM order_items;
```
```text
DELETE 1056378
VACUUM
```

```console
$ python -m leaf_fill order_items_pkey items_product
index                size   filling in percent, from the smallest to the largest value
order_items_pkey    39 MB     3   3   3   3   3   5  90  90  90  90
items_product       12 MB    36  41  40  38  36  43  39  39  38  40
```

Neither index has become smaller. In the one on the product all pages have lost a bit more than half of their entries, because every product was sold in every year. In the primary key the old orders stand on the left. There only the cancelled ones have been left over, some 3%, and those pages are practically empty. But only practically. PostgreSQL gives a page back for other use when its *last* entry is gone, and a single cancelled order is enough to keep it.

Then the shop goes on selling, about 400,000 lines in half a year:

```sql
INSERT INTO orders
SELECT order_id + 1000000, customer_id, order_date + 184, 'completed' FROM orders WHERE order_date >= '2025-07-01';
INSERT INTO order_items
SELECT order_id + 1000000, line_number, product_id, quantity, unit_price_cents
FROM order_items WHERE order_id >= (SELECT min(order_id) FROM orders WHERE order_date = '2025-07-01');
```
```text
INSERT 0 221244
INSERT 0 402490
```

```console
$ python -m leaf_fill order_items_pkey items_product
index                size   filling in percent, from the smallest to the largest value
order_items_pkey    48 MB     3   3   3   3  13  90  90  90  90  90
items_product       12 MB    64  66  64  67  66  60  69  69  68  61
```

The index on the product has not grown at all. The new sales are about the same books, so their entries go to the places that have become free. It has healed itself. The primary key has grown by almost a quarter, although the table has a third fewer lines than at the beginning. New orders have higher numbers and belong at the right end, and no new order will ever have a number from 2023. The gaps on the left will never be filled.

![Filling of the pages from the smallest to the largest value, before the deletion, after it, after half a year of new sales and after a rebuild. The primary key keeps a long stretch of nearly empty pages, the index on the product fills up again](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/05_storage_and_indexing/11_index_maintenance_bloat_and_online_operations_fill.svg)

So one can say in advance which index will suffer: the one whose values only grow, when old rows are deleted *with exceptions*. Without exceptions the pages become quite empty and are used again. If the values come back everywhere, an index fluctuates around two thirds full and is healthy in this state. Old versions of rows leave gaps of the same kind, and they stay until vacuum can remove them. That story is told in the note on [vacuum and bloat](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/12_write_performance_vacuum_and_bloat.md).

## Rebuild, but when?

For the primary key of our example a rebuild makes sense:

```sql
REINDEX INDEX CONCURRENTLY order_items_pkey;
```

```console
$ python -m leaf_fill order_items_pkey
index                size   filling in percent, from the smallest to the largest value
order_items_pkey    25 MB    90  90  90  90  90  90  90  90  90  90
```

`REINDEX` without `CONCURRENTLY` blocks not only the writers. The planner looks at every index of a table before it chooses one, so [nearly all queries on the table have to wait](https://www.postgresql.org/docs/18/sql-reindex.html). The concurrent form builds a second index beside the old one and then exchanges them. It needs the space for both, and if it is interrupted, an invalid index with the ending `_ccnew` remains.

The size is halved. What has been gained? Less than one might think. A search for one order needed three pages of the index before and needs three pages now, since a half-empty tree is not higher. What gets cheaper is reading long stretches, making backups, and keeping the index in memory. If none of these hurts, the bloat does not either. And rebuilding a healthy index does harm. It packs the pages to 90%, and the entries that arrive in the middle afterwards split one page after the other until the index is back at its old size.

A rebuild every Sunday is therefore work without a reason. There are four good reasons: a measured gap such as the one above, for example with `pgstatindex` from the extension `pgstattuple`; a damaged index; an invalid one; and a changed setting such as `fillfactor`, which only applies to pages that are written anew. For SQL Server one often reads fixed limits for "fragmentation". Microsoft's own [guide](https://learn.microsoft.com/en-us/sql/relational-databases/indexes/reorganize-and-rebuild-indexes) advises against relying on them alone. It recommends measuring whether the queries profit at all, and points out that the improvement after a rebuild often comes from the fresh statistics, which are much cheaper to get. (SQL Server was not run for this note.)

## Once a year

Print the list of the first section, with the definition of each index beside it. Look for twins and beginnings of others, then for zeros, on every replica, over a period that contains the yearly reports. For each candidate find out which constraint or query it was made for, and do the rehearsal. Before you drop one, write down the command that creates it again and how long that takes, because on a large table a mistake costs hours of slow queries. Then drop one at a time, with `CONCURRENTLY`, and wait.

The best time to do this work is earlier. If every index gets a comment when it is created, `COMMENT ON INDEX orders_status_date IS 'oldest open orders, packing department'`, the question of the first paragraph does not come up.

## Questions

<details>
<summary>1. The view shows 40,000 scans for an index on <code>status</code>. Is that a proof that it is useful?</summary>

No. It shows that the planner preferred it, not that much was gained. If the scans look for completed orders, 95% of the table, they are hardly better than none. Look at the queries behind them and at the pages. The column `idx_tup_read` of the same view helps: divided by the scans it gives the entries read each time, and a large number is a sign that the index does not narrow much down.

</details>

<details>
<summary>2. A table of messages is used as a queue. Rows get increasing numbers, are processed within seconds and deleted. Will its primary key bloat?</summary>

Hardly, as long as everything is processed. The entries disappear from the left, whole pages become empty, vacuum frees them, and new entries at the right end can use them. It becomes a problem if vacuum does not keep up, for example because a transaction has been open for hours, or if a few messages are never deleted. Then the pages stay, each held by one entry, and a query for the oldest message has to walk through all of them.

</details>

<details>
<summary>3. Why is dropping an index and creating it again worse than <code>REINDEX CONCURRENTLY</code>, even at night?</summary>

Between the two commands the index does not exist. Queries that relied on it read the whole table, and if it was unique, nothing prevents duplicates in the meantime. If one gets in, the index cannot be created again. `REINDEX CONCURRENTLY` uses the old index until the new one is complete.

</details>

<details>
<summary>4. After the deletion the section of the old orders was filled to a few percent. Estimate how many entries there are on such a page, and how many cancelled orders would have been few enough to free most of the pages.</summary>

A full page has 367 entries. They belong to about 200 orders with 1.8 lines each. With 3% cancelled this leaves 6 orders or 11 entries, so every page survives. A page becomes free if none of its 200 orders was cancelled, with the probability $(1-p)^{200}$. For half of the pages to become free, $p$ must be about $0.7/200=0.35$ percent, a tenth of what the shop has.

</details>
