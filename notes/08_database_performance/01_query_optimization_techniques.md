# Query Optimization: Find and Reduce Unnecessary Work

"The shop is slow in the evening." Within an hour there are three proposals: more memory for the server, an index on every column, and a cache in front of everything. Each of them costs money or work for years, and nobody has said yet which query is slow.

A slow query is nearly always a query that does work nobody asked for. It reads a million orders to show two, or computes the name of the month for every order of three years, or compares every customer with every order. Optimizing means finding this work and leaving it out, while the answer stays the same. This note walks from the complaint to the repaired query once: find the statement, see what it does, change one thing, and check.

## Which statement?

First make sure that it is the database at all. Let the application write down for each page how long the whole request took, how many statements it sent, how long they took together, and how long it waited for a free connection. If a page needs 800 ms and its two statements 3 ms, the answer is not in the SQL. If it sends 300 statements of 1 ms each, it is a case for the note on [round trips and N+1 queries](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/08_connection_pooling_batching_and_n_plus_one.md).

If it is the database, let the server keep the books. PostgreSQL comes with an extension that adds up calls, time and pages for every statement. It has to be loaded when the server starts:

<!-- run: postgres big varies: number -->
```console
$ psql -qc "ALTER SYSTEM SET shared_preload_libraries = 'pg_stat_statements'"
$ pg_ctl restart --silent --log=restart.log
$ psql -qc "CREATE EXTENSION pg_stat_statements"
```

Now we need the evening. The program [`busy_minute.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/08_database_performance/busy_minute.py) sends what the shop's pages send in one busy minute: 6,000 product pages, 1,500 pages with the lines of an order, 150 account pages that list a customer's open orders, 4 refreshes of a dashboard, and one report. The shop has 1,000,000 orders, and only the primary keys and the email addresses are indexed.

```console
$ python -m busy_minute
7655 queries in 7.4 s
```

What has kept the server busy?

```sql
CREATE VIEW top_queries AS
SELECT sum(calls) AS calls,
       round((sum(total_exec_time) / sum(calls))::numeric, 2) AS mean_ms,
       round(sum(total_exec_time)::numeric) AS total_ms,
       round((100 * sum(total_exec_time) / sum(sum(total_exec_time)) OVER ())::numeric, 1) AS percent,
       round(sum(shared_blks_hit + shared_blks_read) / sum(calls)) AS pages,
       left(btrim(regexp_replace(query, '\s+', ' ', 'g')), 44) AS query
FROM pg_stat_statements WHERE query !~ 'pg_|SET|CREATE'
GROUP BY query ORDER BY total_ms DESC;

SELECT * FROM top_queries;
```
```text
CREATE VIEW
 calls | mean_ms | total_ms | percent | pages |                    query
-------+---------+----------+---------+-------+----------------------------------------------
   150 |   36.61 |     5492 |    79.7 |  6384 | SELECT order_id, order_date FROM orders WHER
     4 |  247.69 |      991 |    14.4 |  6384 | SELECT count(*) FROM orders WHERE to_char(or
     1 |  312.92 |      313 |     4.5 | 11640 | SELECT p.title, sum(i.quantity * i.unit_pric
  1500 |    0.05 |       69 |     1.0 |     9 | SELECT i.line_number, p.title, i.quantity, i
  6000 |    0.00 |       26 |     0.4 |     3 | SELECT title, price_cents, stock FROM produc
(5 rows)
```

`pg_stat_statements` replaces the values in a statement by `$1`, so that all account pages are counted together. (The `GROUP BY` is there because the Python driver sends small and large customer numbers as different integer types, and the extension then keeps two entries with the same text.)

Sort by the total, not by the mean. The report is the slowest statement and would be the first to be noticed in a list of slow queries. But it runs once. The account page is ten times faster and runs 150 times, and it takes four fifths of the server's time. The product page is the most frequent one and costs almost nothing.

How much can be won? If a statement has the share $s$ of the total time and becomes $k$ times faster, the total becomes faster by the factor

$$
\frac{1}{(1-s)+s/k} .
$$

This is Amdahl's law. For the account page with $s=0.80$ and $k=100$ it gives $1/(0.20+0.008)=4.8$. For the report with $s=0.05$ even an infinitely fast version gives only $1/0.95=1.05$.

![How much faster the whole minute gets when one statement is made faster: up to 4.9 times for the account page, 1.17 times for the dashboard and 1.05 times for the report](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/08_database_performance/01_query_optimization_techniques_gain.svg)

The total is the right measure for a server that is too busy. If one person waits for one page, look at the mean and at the slowest calls (`max_exec_time`) of the statements behind this page, even if they are rare. For these the setting `log_min_duration_statement = 500` is useful. It writes every statement that takes longer than 500 ms into the server's log, with its text and its time.

## What does it do?

Take the statement with a real value and ask for its plan. The customer 47461 has placed more orders than anybody else, so this is the hardest case:

<!-- run: postgres big varies: /actual time=\S+/ /Time: \S+ ms/ -->
```sql
SET max_parallel_workers_per_gather = 0;  -- only to keep the plans short
EXPLAIN ANALYZE
SELECT order_id, order_date FROM orders
WHERE customer_id = 47461 AND status = 'open'
ORDER BY order_date DESC, order_id DESC;
```
```text
SET
                                                   QUERY PLAN
-----------------------------------------------------------------------------------------------------------------
 Sort  (cost=21386.03..21386.20 rows=67 width=8) (actual time=38.124..38.127 rows=74.00 loops=1)
   Sort Key: order_date DESC, order_id DESC
   Sort Method: quicksort  Memory: 26kB
   Buffers: shared hit=6390
   ->  Seq Scan on orders  (cost=0.00..21384.00 rows=67 width=8) (actual time=13.659..38.077 rows=74.00 loops=1)
         Filter: ((customer_id = 47461) AND ((status)::text = 'open'::text))
         Rows Removed by Filter: 999926
         Buffers: shared hit=6384
 Planning:
   Buffers: shared hit=96
 Planning Time: 0.211 ms
 Execution Time: 38.143 ms
(12 rows)
```

The line to look at is `Rows Removed by Filter: 999926`. The database has read the whole table, 6,384 pages with a million orders, and has thrown away all but 74. For every row of the answer it has looked at 13,500 rows, and for a normal customer with one open order it is a million. The note on [plans and statistics](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/07_execution_plans_statistics_and_cardinality.md) explains the other lines.

The query itself is fine. It asks for exactly what the page needs. What is missing is a way to the rows, and that is an index:

```sql
CREATE INDEX open_orders ON orders (customer_id, order_date DESC, order_id DESC)
WHERE status = 'open';

EXPLAIN ANALYZE
SELECT order_id, order_date FROM orders
WHERE customer_id = 47461 AND status = 'open'
ORDER BY order_date DESC, order_id DESC;
```
```text
CREATE INDEX
                                                          QUERY PLAN
------------------------------------------------------------------------------------------------------------------------------
 Index Only Scan using open_orders on orders  (cost=0.29..9.46 rows=67 width=8) (actual time=0.030..0.035 rows=74.00 loops=1)
   Index Cond: (customer_id = 47461)
   Heap Fetches: 0
   Index Searches: 1
   Buffers: shared hit=1 read=2
 Planning:
   Buffers: shared hit=22 read=1
 Planning Time: 0.150 ms
 Execution Time: 0.050 ms
(9 rows)
```

Three pages instead of 6,384. The index leads to the customer, and there the open orders already lie in the wanted order, so the sort has disappeared as well. How to choose the columns and their order is explained in the notes on [composite](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/07_composite_indexes_and_column_order.md) and [partial](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/08_covering_partial_and_expression_indexes.md) indexes. Here the condition `WHERE status = 'open'` is worth a look, because only 1.5% of the orders are open:

```sql
CREATE INDEX all_orders ON orders (customer_id, status, order_date DESC, order_id DESC);
SELECT relname, pg_size_pretty(pg_relation_size(oid)) AS size
FROM pg_class WHERE relname IN ('open_orders', 'all_orders');
DROP INDEX all_orders;
```
```text
CREATE INDEX
   relname   |  size
-------------+--------
 open_orders | 480 kB
 all_orders  | 39 MB
(2 rows)

DROP INDEX
```

Both answer our query with a handful of pages. But every index has to be [kept up to date](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/12_write_performance_vacuum_and_bloat.md) by every insert and by many updates, and it takes memory that other pages could use. So do not add indexes "just in case". In production, build a new one with `CREATE INDEX CONCURRENTLY`, since the ordinary form [blocks all writes](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/11_index_maintenance_bloat_and_online_operations.md) to the table until it is done.

## When the query is the problem

The dashboard is next in the list, with 14%. It counts the orders of a month like this:

```sql
EXPLAIN ANALYZE SELECT count(*) FROM orders WHERE to_char(order_date, 'YYYY-MM') = '2025-12';
```
```text
                                                       QUERY PLAN
------------------------------------------------------------------------------------------------------------------------
 Aggregate  (cost=23896.50..23896.51 rows=1 width=8) (actual time=258.324..258.325 rows=1.00 loops=1)
   Buffers: shared hit=6384
   ->  Seq Scan on orders  (cost=0.00..23884.00 rows=5000 width=0) (actual time=241.063..256.383 rows=54980.00 loops=1)
         Filter: (to_char((order_date)::timestamp with time zone, 'YYYY-MM'::text) = '2025-12'::text)
         Rows Removed by Filter: 945020
         Buffers: shared hit=6384
 Planning:
   Buffers: shared hit=9
 Planning Time: 0.070 ms
 Execution Time: 258.346 ms
(10 rows)
```

For every single order the date is turned into a text, a million times, and then the text is compared. No index on `order_date` could help, because the index is sorted by dates and knows nothing about the texts. The planner cannot help either. It has statistics about the dates, but not about the result of the function, so it assumes 5,000 rows where there are 54,980. Ask for a range of the bare column instead:

```sql
EXPLAIN ANALYZE SELECT count(*) FROM orders
WHERE order_date >= '2025-12-01' AND order_date < '2026-01-01';
```
```text
                                                      QUERY PLAN
-----------------------------------------------------------------------------------------------------------------------
 Aggregate  (cost=21529.28..21529.29 rows=1 width=8) (actual time=35.882..35.883 rows=1.00 loops=1)
   Buffers: shared hit=6384
   ->  Seq Scan on orders  (cost=0.00..21384.00 rows=58112 width=0) (actual time=30.848..33.936 rows=54980.00 loops=1)
         Filter: ((order_date >= '2025-12-01'::date) AND (order_date < '2026-01-01'::date))
         Rows Removed by Filter: 945020
         Buffers: shared hit=6384
 Planning:
   Buffers: shared hit=8
 Planning Time: 0.077 ms
 Execution Time: 35.900 ms
(10 rows)
```

It still reads the same 6,384 pages, but it is seven times faster, because comparing two dates is so much cheaper than writing a text. The estimate is good now, and if the dashboard should become important, an index on the date can be used. A condition of this kind, with the column alone on one side, is sometimes called sargable. The upper end is written with `<` and the first day that no longer belongs to it. That is correct for every month and also for a column with times, where `<= '2025-12-31'` would lose the last day except for its first moment.

The same happens with a conversion such as `customer_id::text = '42'`, and with `LIKE '%SQL%'`, since an index is sorted by the beginning of a text and not by its middle. If you cannot change the query, PostgreSQL can index the [result of an expression](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/08_covering_partial_and_expression_indexes.md) such as `lower(email)`.

## The same question in other words

SQL offers several ways to ask one question. Often the planner recognizes them as the same and it does not matter which one you write. Two cases are worth knowing because it does.

The marketing team wants all customers who have ordered in 2025. The first idea is a join, and then `DISTINCT`, because a customer with 50 orders would appear 50 times:

```sql
EXPLAIN (ANALYZE, COSTS OFF, TIMING OFF, BUFFERS OFF)
SELECT DISTINCT c.customer_id, c.name
FROM customers AS c JOIN orders AS o USING (customer_id) WHERE o.order_date >= '2025-01-01';

EXPLAIN (ANALYZE, COSTS OFF, TIMING OFF, BUFFERS OFF)
SELECT c.customer_id, c.name FROM customers AS c
WHERE EXISTS (SELECT FROM orders AS o WHERE o.customer_id = c.customer_id AND o.order_date >= '2025-01-01');
```
```text
                                QUERY PLAN
--------------------------------------------------------------------------
 HashAggregate (actual rows=47316.00 loops=1)
   Group Key: c.customer_id, c.name
   Batches: 1  Memory Usage: 2585kB
   ->  Hash Join (actual rows=402190.00 loops=1)
         Hash Cond: (o.customer_id = c.customer_id)
         ->  Seq Scan on orders o (actual rows=402190.00 loops=1)
               Filter: (order_date >= '2025-01-01'::date)
               Rows Removed by Filter: 597810
         ->  Hash (actual rows=50000.00 loops=1)
               Buckets: 65536  Batches: 1  Memory Usage: 2815kB
               ->  Seq Scan on customers c (actual rows=50000.00 loops=1)
 Planning Time: 0.491 ms
 Execution Time: 154.740 ms
(13 rows)

                               QUERY PLAN
------------------------------------------------------------------------
 Hash Join (actual rows=47316.00 loops=1)
   Hash Cond: (c.customer_id = o.customer_id)
   ->  Seq Scan on customers c (actual rows=50000.00 loops=1)
   ->  Hash (actual rows=47316.00 loops=1)
         Buckets: 65536  Batches: 1  Memory Usage: 2176kB
         ->  HashAggregate (actual rows=47316.00 loops=1)
               Group Key: o.customer_id
               Batches: 1  Memory Usage: 2329kB
               ->  Seq Scan on orders o (actual rows=402190.00 loops=1)
                     Filter: (order_date >= '2025-01-01'::date)
                     Rows Removed by Filter: 597810
 Planning Time: 0.218 ms
 Execution Time: 87.879 ms
(13 rows)
```

The join produces 402,190 rows with names, only to boil them down to 47,316 customers. `EXISTS` asks what is really meant, "is there at least one?", and the database may first reduce the orders to the customer numbers. That takes about half the time here. A `DISTINCT` that repairs duplicates is always a reason to look at the join above it. Sometimes it hides a missing join condition, and then the result is wrong and not only slow.

The second case is worse. Which customers have never ordered?

```sql
EXPLAIN SELECT customer_id FROM customers
WHERE customer_id NOT IN (SELECT customer_id FROM orders);

EXPLAIN SELECT customer_id FROM customers AS c
WHERE NOT EXISTS (SELECT FROM orders AS o WHERE o.customer_id = c.customer_id);
```
```text
                                  QUERY PLAN
------------------------------------------------------------------------------
 Seq Scan on customers  (cost=0.00..694776090.00 rows=25000 width=4)
   Filter: (NOT (ANY (customer_id = (SubPlan 1).col1)))
   SubPlan 1
     ->  Materialize  (cost=0.00..25291.00 rows=1000000 width=4)
           ->  Seq Scan on orders  (cost=0.00..16384.00 rows=1000000 width=4)
(5 rows)

                                 QUERY PLAN
-----------------------------------------------------------------------------
 Hash Right Anti Join  (cost=1590.00..31269.43 rows=2043 width=4)
   Hash Cond: (o.customer_id = c.customer_id)
   ->  Seq Scan on orders o  (cost=0.00..16384.00 rows=1000000 width=4)
   ->  Hash  (cost=965.00..965.00 rows=50000 width=4)
         ->  Seq Scan on customers c  (cost=0.00..965.00 rows=50000 width=4)
(5 rows)
```

The first plan goes through the list of a million orders again and again, for each of the 50,000 customers, until it finds a match. The planner puts the price at 695 million, against 31 thousand for the second. The reason is a detail of `NOT IN`: if the list contains a single `NULL`, the answer is never true, so the database may not simply turn it into a join. PostgreSQL 18 does not even do so if both columns are `NOT NULL`, as they are here. We need not wait for the end to know what that means:

```sql
EXPLAIN (ANALYZE, COSTS OFF, TIMING OFF, BUFFERS OFF)
SELECT customer_id FROM customers
WHERE customer_id <= 200 AND customer_id NOT IN (SELECT customer_id FROM orders);

EXPLAIN (ANALYZE, COSTS OFF, TIMING OFF, BUFFERS OFF)
SELECT customer_id FROM customers AS c
WHERE NOT EXISTS (SELECT FROM orders AS o WHERE o.customer_id = c.customer_id);
```
```text
                                  QUERY PLAN
------------------------------------------------------------------------------
 Index Only Scan using customers_pkey on customers (actual rows=9.00 loops=1)
   Index Cond: (customer_id <= 200)
   Filter: (NOT (ANY (customer_id = (SubPlan 1).col1)))
   Rows Removed by Filter: 191
   Heap Fetches: 0
   Index Searches: 1
   SubPlan 1
     ->  Materialize (actual rows=129729.88 loops=200)
           Storage: Disk  Maximum Storage: 13672kB
           ->  Seq Scan on orders (actual rows=1000000.00 loops=1)
 Planning Time: 0.069 ms
 Execution Time: 1518.634 ms
(12 rows)

                             QUERY PLAN
--------------------------------------------------------------------
 Hash Right Anti Join (actual rows=2043.00 loops=1)
   Hash Cond: (o.customer_id = c.customer_id)
   ->  Seq Scan on orders o (actual rows=1000000.00 loops=1)
   ->  Hash (actual rows=50000.00 loops=1)
         Buckets: 65536  Batches: 1  Memory Usage: 2270kB
         ->  Seq Scan on customers c (actual rows=50000.00 loops=1)
 Planning Time: 0.220 ms
 Execution Time: 107.536 ms
(8 rows)
```

Two hundred customers take longer than all 50,000 with `NOT EXISTS`. For the whole table one has to expect about 250 times as much, several minutes. The dangerous thing about this query is that it was fast when the shop was young. A short list fits into a hash table in memory, and the plan is good. For the first 100,000 orders alone the planner puts the price at 4,832, for the first 300,000 it is 204 million. In between lies the day on which the list became too long for `work_mem`.

## Did it help, and is it still right?

Change one thing at a time and measure under the same conditions as before: the same data, the same values, the same state of the memory. The first run after a restart reads from the disk and later ones do not, and whoever compares a cold "before" with a warm "after" has measured the memory. Here is the busy minute again, with the index and with the dashboard that asks for a range:

<!-- run: postgres big varies: number -->
```console
$ python -m busy_minute --by-range
7655 queries in 1.0 s
```

```sql
SELECT * FROM top_queries;
```
```text
 calls | mean_ms | total_ms | percent | pages |                    query
-------+---------+----------+---------+-------+----------------------------------------------
     1 |  312.46 |      312 |    58.5 | 11640 | SELECT p.title, sum(i.quantity * i.unit_pric
     4 |   34.86 |      139 |    26.1 |  6384 | SELECT count(*) FROM orders WHERE order_date
  1500 |    0.04 |       53 |     9.9 |     9 | SELECT i.line_number, p.title, i.quantity, i
  6000 |    0.00 |       28 |     5.2 |     3 | SELECT title, price_cents, stock FROM produc
   150 |    0.01 |        2 |     0.4 |     2 | SELECT order_id, order_date FROM orders WHER
(5 rows)
```

![Total time of the five statements in the busy minute, before and after: the account page falls from about 5,500 ms to 2 ms, the dashboard from 1,000 to 140 ms, the report stays as it was](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/08_database_performance/01_query_optimization_techniques_before_after.svg)

The report leads the list now. That is how it should be: something always does, and the work is finished when the numbers are good enough, not when nothing is left to improve.

An index cannot change an answer, but a rewritten query can. A forgotten `NULL`, a lost duplicate or another sorting is easily overlooked in a fast result. Let the database compare the old version with the new one, in both directions:

<!-- run: postgres big -->
```sql
WITH old_way AS (
    SELECT DISTINCT c.customer_id, c.name
    FROM customers AS c JOIN orders AS o USING (customer_id) WHERE o.order_date >= '2025-01-01'
), new_way AS (
    SELECT c.customer_id, c.name FROM customers AS c
    WHERE EXISTS (SELECT FROM orders AS o WHERE o.customer_id = c.customer_id AND o.order_date >= '2025-01-01')
)
SELECT (SELECT count(*) FROM (TABLE old_way EXCEPT ALL TABLE new_way) AS a) AS only_old,
       (SELECT count(*) FROM (TABLE new_way EXCEPT ALL TABLE old_way) AS b) AS only_new;
```
```text
 only_old | only_new
----------+----------
        0 |        0
(1 row)
```

## When there is nothing to repair

Some queries are slow and innocent. If a statement takes 2 ms on one day and 30 s on the next with the same plan, it is probably waiting for a [lock](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/02_deadlocks.md). `pg_stat_activity` shows such a session with `wait_event_type = 'Lock'`, and the remedy lies in the transaction that holds the lock.

Other queries need all that they read. The report adds up 1.8 million order lines, and no index makes that short. Then the question is whether it has to be computed each time. A [materialized view](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/04_materialized_views.md) or a [cache](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/03_database_caching.md) keeps the result, and the price is an answer that may be old. Lists that grow without end should be shown in [pages](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/09_pagination_and_large_result_sets.md).

And sometimes the server really is too small. But that is the last conclusion and not the first. In our busy minute, four fifths of the time went into looking at orders that nobody wanted to see, and a server with twice the power would have looked at them twice as fast.

## Questions

<details>
<summary>1. A statement has <code>calls = 2,000,000</code> and <code>mean_ms = 0.05</code>, another one <code>calls = 40</code> and <code>mean_ms = 900</code>. Which one do you look at first?</summary>

The first costs the server 100 s, the second 36 s. So for the load of the server it is the first, and since 0.05 ms can hardly be improved, the question is why it is asked two million times. For a user who waits, it is the second one.

</details>

<details>
<summary>2. The account page gets the new condition <code>status IN ('open', 'cancelled')</code>. What happens to the index?</summary>

It cannot be used any more. The partial index contains only open orders, and the database uses it only if the condition of the query guarantees that nothing else is asked for. You need a second partial index for the cancelled orders, or one with `WHERE status IN ('open', 'cancelled')`, or the larger index on all orders.

</details>

<details>
<summary>3. A page shows the ten newest orders of the whole shop. Which work can be avoided although every order is a candidate?</summary>

The sorting. Without an index the database reads a million orders and keeps the ten best, while an index on `(order_date DESC, order_id DESC)` has them at its beginning, and the reading stops after ten rows. `LIMIT` saves work only if the rows arrive in the right order.

</details>

<details>
<summary>4. After the index was added, the statement is fast in your test, but the total time of the server has hardly changed. What could have happened?</summary>

Perhaps its share was small in the first place, and Amdahl's law did the rest. Perhaps the application sends other values than your test, and for them the planner chooses the old way. Perhaps the statement in the application differs from yours, for example with a conversion of the column, so that the index does not match. `pg_stat_statements` after a reset answers this: look at the pages per call of the real statement.

</details>
