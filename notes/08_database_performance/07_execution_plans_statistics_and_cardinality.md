# Execution Plans, Statistics, and Cardinality Estimation

Every morning somebody at the bookshop opens the same list: the orders that have come in since midnight, but only those of customers who have cancelled an order before, because these get a phone call. On New Year's Eve there were 1,110 new orders, and the list took a tenth of a second. On New Year's morning there are 200, and it takes about ten seconds. The SQL is the same, the tables are the same, and there is less to do.

What has changed is what the database believes. It never tries out several ways to answer a query and keeps the fastest. It calculates what each way would cost, and the calculation begins with a guess: how many rows will there be? If that guess is wrong, the rest of the calculation is precise and worthless. This note shows how to read the plan that comes out, where the guess comes from, and what to do when it fails.

The examples use a shop with 1,000,000 orders in PostgreSQL. All tables are in memory, so that the numbers of pages are the same in every run.

## A plan and its price

`EXPLAIN` shows the plan of a query without running it. `EXPLAIN ANALYZE` runs the query and writes what really happened next to what was expected. The first line below switches off parallel workers, only to keep the plans short.

<!-- run: postgres big varies: /actual time=\S+/ /Time: \S+ ms/ -->
```sql
SET max_parallel_workers_per_gather = 0;
EXPLAIN ANALYZE
SELECT order_id, customer_id FROM orders WHERE status = 'open' AND order_date >= '2025-12-25';
```
```text
SET
                                                  QUERY PLAN
--------------------------------------------------------------------------------------------------------------
 Seq Scan on orders  (cost=0.00..21384.00 rows=103 width=8) (actual time=37.037..37.654 rows=5993.00 loops=1)
   Filter: ((order_date >= '2025-12-25'::date) AND ((status)::text = 'open'::text))
   Rows Removed by Filter: 994007
   Buffers: shared hit=6384
...
 Execution Time: 37.831 ms
(8 rows)
```

The plan has a single step, a `Seq Scan`, which reads the table from the first page to the last. The first bracket is the forecast, the second is the measurement.

The **cost** is a price in units of "one page read in sequence". For this plan you can check it by hand. The table has 6,384 pages at a price of 1 each. Handling a row costs 0.01, and evaluating one condition on a row costs 0.0025, and there are two conditions:

$$
6384\cdot 1+1{,}000{,}000\cdot(0.01+2\cdot 0.0025)=21{,}384 .
$$

It is not a time. Costs are only good for comparing plans of the same query with each other. The first number of the pair, `0.00..`, is the cost until the first row can be delivered.

`Buffers` counts pages of 8 kB. A `hit` was found in PostgreSQL's own memory, a `read` had to come from the operating system. PostgreSQL 18 prints this line whenever you write `ANALYZE`; older versions need `EXPLAIN (ANALYZE, BUFFERS)`. It is the best number for comparing two versions of a query, because it does not depend on how busy the computer is.

The most telling pair is `rows`. The planner expected 103 rows, and 5,993 came. The word for this number is **cardinality**, and an error of a factor of 58 deserves an explanation.

One warning before we go on: `EXPLAIN ANALYZE` really runs the statement. An `UPDATE` or `DELETE` really changes rows. Put it between `BEGIN` and `ROLLBACK`, and remember that it takes its locks and its time all the same.

## Where the guess comes from

PostgreSQL keeps a short summary of every column, which the command `ANALYZE` writes and a background process renews from time to time. For the status it knows everything:

```sql
SELECT most_common_vals, most_common_freqs FROM pg_stats
WHERE tablename = 'orders' AND attname = 'status';
```
```text
      most_common_vals      |      most_common_freqs
----------------------------+------------------------------
 {completed,cancelled,open} | {0.955369,0.029665,0.014966}
(1 row)
```

This is a list of the most common values with their frequencies. For `status = 'open'` the planner looks up 0.014966 and multiplies by the million rows, which gives 14,966. That is exactly right.

A date has too many different values for such a list. It gets the 100 most common ones, here mostly days in December, and for the rest a **histogram**: 101 boundaries that cut the remaining rows into 100 buckets of equal size.

```sql
SELECT (histogram_bounds::text::date[])[97:101] AS last_boundaries,
       round(1 - (SELECT sum(f) FROM unnest(most_common_freqs) AS f)::numeric, 3) AS rows_in_the_histogram
FROM pg_stats WHERE tablename = 'orders' AND attname = 'order_date';
```
```text
                     last_boundaries                      | rows_in_the_histogram
----------------------------------------------------------+-----------------------
 {2025-10-21,2025-11-01,2025-11-09,2025-11-24,2025-12-31} |                 0.840
(1 row)
```

The histogram stands for 84% of the orders, so every bucket holds 8,400. The last one reaches from 24 November to 31 December. For `order_date >= '2025-12-25'` the planner adds three things. Four of the days are in the list of common values, with 4,685 orders together. From the last bucket it takes the share of the days from the 25th to the 31st, $6/37$ of 8,400, which is 1,362. And it adds one average day, 843 orders, because the condition says "or equal". The sum is 6,890, and in truth there are 8,001 orders. For a summary that fits on one page this is excellent.

In real life the summary is a little worse than here, because `ANALYZE` reads a sample of $300\cdot 100=30{,}000$ rows and not the whole table. (The shop of these notes is set to read everything, so that the numbers can be repeated.) For common values that hardly matters. If a share $p$ of the rows is open, the share in a random sample of $n$ rows has a standard error of

$$
\sqrt{\frac{p(1-p)}{n}}=\sqrt{\frac{0.015\cdot 0.985}{30{,}000}}=0.0007 ,
$$

which is 5% of the value. But a status that only 100 of the million rows have appears about three times in the sample, and sometimes not at all. And one number cannot be read from a sample reliably, however common the values are: how many *different* values there are.

<!-- run: postgres big varies: number -->
```sql
ALTER TABLE orders ALTER COLUMN order_id SET STATISTICS 100;   -- the usual sample
ANALYZE orders;
SELECT n_distinct, (SELECT count(DISTINCT customer_id) FROM orders) AS in_truth
FROM pg_stats WHERE tablename = 'orders' AND attname = 'customer_id';
```
```text
ALTER TABLE
ANALYZE
 n_distinct | in_truth
------------+----------
      29876 |    47957
(1 row)
```

More than a third of the customers is missing. They have ordered so rarely that the sample has not met them, and PostgreSQL's correction for the unseen is too timid when a few customers order hundreds of times. If such a number spoils an important plan, enlarge the sample for the column with `SET STATISTICS 1000`, or write the truth into the table's definition with `ALTER COLUMN customer_id SET (n_distinct = 48000)`.

<!-- run: postgres big varies: /actual time=\S+/ /Time: \S+ ms/ -->
```sql
ALTER TABLE orders ALTER COLUMN order_id SET STATISTICS 10000;  -- back to reading everything
ANALYZE orders;
```

## Two columns that know about each other

Both estimates were good, 14,966 open orders and 6,890 orders since Christmas. How do they become 103? By multiplication:

$$
1{,}000{,}000\cdot 0.014966\cdot 0.006890=103 .
$$

Multiplying is right if the two conditions have nothing to do with each other, if 1.5% of the orders are open whatever the date. But a shop finishes its orders within days or weeks. An order from March is almost never open, and one from yesterday almost always is.

![Orders per day in December 2025, with the open ones marked. The planner assumes 1.5% open orders on every day; in truth the share grows from 4% on 1 December to 100% on the last day](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/08_database_performance/07_execution_plans_statistics_and_cardinality_share.svg)

Such columns are called correlated, and real tables are full of them: city and postal code, country and currency, product and supplier. The summaries describe one column each and cannot show it. You have to ask for a common summary of both:

```sql
CREATE STATISTICS orders_status_date (mcv) ON status, order_date FROM orders;
ALTER STATISTICS orders_status_date SET STATISTICS 1000;
ANALYZE orders;
EXPLAIN SELECT order_id, customer_id FROM orders WHERE status = 'open' AND order_date >= '2025-12-25';
```
```text
CREATE STATISTICS
ALTER STATISTICS
ANALYZE
                                     QUERY PLAN
------------------------------------------------------------------------------------
 Seq Scan on orders  (cost=0.00..21384.00 rows=5993 width=8)
   Filter: ((order_date >= '2025-12-25'::date) AND ((status)::text = 'open'::text))
(2 rows)
```

Now `ANALYZE` also stores the 1,000 most common *pairs* of status and date, and the estimate is exact. With the usual 100 pairs it would have been 1,197, because then the list fills up with completed orders of December days before most of the open ones have their turn. There is a second kind of common statistics, `dependencies`, which stores in how far one column determines the other. It is smaller, but the [documentation](https://www.postgresql.org/docs/18/planner-stats.html) limits it to conditions with `=` and `IN`, so it would not have helped with our `>=`.

PostgreSQL never creates such statistics by itself, and it does not tell you that they are missing. The gap between 103 and 5,993 in the plan is the only sign.

## What a wrong number does to a join

A single table that has to be read from front to back does not care how many rows come out. The damage is done one step later. The shop wants the customers' names next to the open orders, and there are three ways to bring two tables together.

A **nested loop** takes the rows of one table one by one and looks up the partner of each in the other, usually through an index. One lookup of a customer costs three pages, two in the index and one in the table. A **hash join** first reads one side completely, normally the smaller one, and builds a hash table from it. Then it runs through the other side and finds each partner in memory. A **merge join** walks through both tables in the same order, like closing a zipper, and is attractive when both are sorted already.

The nested loop pays per row, the hash join pays once. Which is better depends only on the number of rows. The program [`join_cost.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/08_database_performance/join_cost.py) asks PostgreSQL what it would cost to add the names to the last 30 to 20,000 orders:

```console
$ python -m join_cost
         nested loop       hash join
  rows   cost   pages     cost   pages
    30    241      90     1590     465
   100    691     300     1590     465
   200   1190     600     1591     465
   300   1556     900     1591     465
   500   2014    1500     1591     465
  1000   2724    3000     1593     465
  2000   3031    6000     1595     465
  6000   4261   18000     1606     465
 20000   8566   60000     1643     465
```

![Cost of adding the customers' names: the nested loop grows with the number of orders, the hash join stays at 1,600. The lines cross at about 300 rows, between the estimate of 103 and the real 5,993](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/08_database_performance/07_execution_plans_statistics_and_cardinality_join.svg)

The lines cross at about 300 rows. A planner that believes in 103 rows stands on the left side and decides for the nested loop, and it is right to do so. The real 5,993 rows are far on the other side:

```sql
DROP STATISTICS orders_status_date;
EXPLAIN ANALYZE
SELECT o.order_id, c.name FROM orders AS o JOIN customers AS c USING (customer_id)
WHERE o.status = 'open' AND o.order_date >= '2025-12-25';
```
```text
DROP STATISTICS
                                                               QUERY PLAN
-----------------------------------------------------------------------------------------------------------------------------------------
 Nested Loop  (cost=0.29..22091.67 rows=103 width=15) (actual time=34.815..43.565 rows=5993.00 loops=1)
   Buffers: shared hit=24363
   ->  Seq Scan on orders o  (cost=0.00..21384.00 rows=103 width=8) (actual time=34.749..35.734 rows=5993.00 loops=1)
         Filter: ((order_date >= '2025-12-25'::date) AND ((status)::text = 'open'::text))
         Rows Removed by Filter: 994007
         Buffers: shared hit=6384
   ->  Index Scan using customers_pkey on customers c  (cost=0.29..6.87 rows=1 width=15) (actual time=0.001..0.001 rows=1.00 loops=5993)
         Index Cond: (customer_id = o.customer_id)
         Index Searches: 5993
         Buffers: shared hit=17979
...
 Execution Time: 43.861 ms
(14 rows)
```

Read such a tree from the inside to the outside. The most indented steps come first and hand their rows to the step above them. The lower branch has `loops=5993`, because it ran once for every order. Time and rows of a branch are averages *per loop*, so 0.001 ms has to be multiplied by 5,993, while the buffers are already the sum.

The lookups touch 17,979 pages where the hash join needs 465. As long as everything is in memory, both take a few milliseconds, and nobody notices. If the pages have to come from a disk that needs 0.1 ms for each, it is 1.8 s against 0.05 s.

## New Year's morning

Now to the ten seconds. Two hundred new orders arrive after midnight, all of them open, and the list is opened:

```sql
INSERT INTO orders
SELECT 1000000 + n, 1 + n * 7919 % 50000, '2026-01-01', 'open' FROM generate_series(1, 200) AS n;

EXPLAIN ANALYZE
SELECT o.order_id, o.customer_id, earlier.order_id AS cancelled_order
FROM orders AS o JOIN orders AS earlier ON earlier.customer_id = o.customer_id
WHERE o.order_date >= '2026-01-01' AND o.status = 'open' AND earlier.status = 'cancelled';
```
```text
INSERT 0 200
                                                           QUERY PLAN
--------------------------------------------------------------------------------------------------------------------------------
 Nested Loop  (cost=0.00..40638.81 rows=5 width=12) (actual time=376.083..11330.537 rows=102.00 loops=1)
   Join Filter: (o.customer_id = earlier.customer_id)
   Rows Removed by Join Filter: 5932898
   Buffers: shared hit=1283184
   ->  Seq Scan on orders o  (cost=0.00..21384.00 rows=1 width=8) (actual time=34.686..34.890 rows=200.00 loops=1)
         Filter: ((order_date >= '2026-01-01'::date) AND ((status)::text = 'open'::text))
         Rows Removed by Filter: 1000000
         Buffers: shared hit=6384
   ->  Seq Scan on orders earlier  (cost=0.00..18884.00 rows=29665 width=8) (actual time=0.027..55.365 rows=29665.00 loops=200)
         Filter: ((status)::text = 'cancelled'::text)
         Rows Removed by Filter: 970535
         Buffers: shared hit=1276800
 Planning Time: 0.097 ms
 Execution Time: 11330.601 ms
(14 rows)
```

Look at the inner `Seq Scan`: `loops=200`. The whole table of orders was read once for every new order, 1.28 million pages for 102 rows. No sensible person would choose this plan, but the planner had a reason, and it stands in the line above: `rows=1`. If there is only one new order, reading the table once in a loop is the same as reading it once, and the work of building a hash table can be saved.

And why did it expect one row? The newest date in the summary is 31 December. For a day after the last boundary the histogram has no rows at all. PostgreSQL carefully assumes a tiny share instead of zero, here 84 rows, multiplies it by the 1.5% of open orders, and arrives at one. The day before, the date was known, the estimate was 13, and for 13 rows a hash join is cheaper.

The background process that renews the summaries waits until 50 rows plus a tenth of the table have [changed](https://www.postgresql.org/docs/18/runtime-config-vacuum.html). For this table that is 100,050 rows, about three months of orders. So in a big table that grows at one end, the newest days are always the ones that the planner has not heard of, and they are the ones that everybody asks for. After a bulk load, run `ANALYZE` yourself, and for such a table lower the limit:

```sql
ALTER TABLE orders SET (autovacuum_analyze_scale_factor = 0, autovacuum_analyze_threshold = 5000);
ANALYZE orders;

EXPLAIN ANALYZE
SELECT o.order_id, o.customer_id, earlier.order_id AS cancelled_order
FROM orders AS o JOIN orders AS earlier ON earlier.customer_id = o.customer_id
WHERE o.order_date >= '2026-01-01' AND o.status = 'open' AND earlier.status = 'cancelled';
```
```text
ALTER TABLE
ANALYZE
                                                             QUERY PLAN
------------------------------------------------------------------------------------------------------------------------------------
 Hash Join  (cost=19257.31..40717.99 rows=65 width=12) (actual time=87.619..87.685 rows=102.00 loops=1)
   Hash Cond: (o.customer_id = earlier.customer_id)
   Buffers: shared hit=12768
   ->  Seq Scan on orders o  (cost=0.00..21387.00 rows=13 width=8) (actual time=36.139..36.160 rows=200.00 loops=1)
         Filter: ((order_date >= '2026-01-01'::date) AND ((status)::text = 'open'::text))
         Rows Removed by Filter: 1000000
         Buffers: shared hit=6384
...
 Execution Time: 87.711 ms
(18 rows)
```

The estimate of the new orders is still poor, 13 instead of 200, since status and date are correlated as before. But it is on the right side of the crossing, and that is all that a plan needs. An estimate does not have to be right, only right enough to choose the same plan as the truth would.

With parallel workers allowed, PostgreSQL happens to choose a hash join even for the estimate of one row, and the disaster does not take place. That is luck. An index on `orders (customer_id)` is a better protection, because then a nested loop with too many rows is slow in proportion and not catastrophic. So ask two questions of a plan: what it costs if the estimate is right, and what it costs if the estimate is wrong.

## One plan for very different customers

A program does not send a new query for every customer. It prepares one with a parameter, and the database may then plan it without knowing the value. How far this can be from the truth depends on the skew of the data. The best customer of the shop has placed 4,493 orders, Alice 19.

```sql
CREATE INDEX orders_by_customer ON orders (customer_id);
EXPLAIN SELECT * FROM orders WHERE customer_id = 47461;
EXPLAIN (GENERIC_PLAN) SELECT * FROM orders WHERE customer_id = $1;
```
```text
CREATE INDEX
                                     QUERY PLAN
-------------------------------------------------------------------------------------
 Bitmap Heap Scan on orders  (cost=55.25..6211.82 rows=4493 width=21)
   Recheck Cond: (customer_id = 47461)
   ->  Bitmap Index Scan on orders_by_customer  (cost=0.00..54.12 rows=4493 width=0)
         Index Cond: (customer_id = 47461)
(4 rows)

                                    QUERY PLAN
----------------------------------------------------------------------------------
 Bitmap Heap Scan on orders  (cost=4.59..85.24 rows=21 width=21)
   Recheck Cond: (customer_id = $1)
   ->  Bitmap Index Scan on orders_by_customer  (cost=0.00..4.58 rows=21 width=0)
         Index Cond: (customer_id = $1)
(4 rows)
```

Without the value the planner takes the average, 1,000,200 orders divided by 47,957 customers. PostgreSQL deals with this [cautiously](https://www.postgresql.org/docs/18/sql-prepare.html). The first five executions of a prepared statement are planned with the real values. After that it uses the general plan only if its cost is not much higher than the average of those five. The bad case is a statement that was prepared and used for five small customers and then gets the big one. If a query is fast in the console and slow in the program, compare the two plans, and try `SET plan_cache_mode = force_custom_plan`. For the same reason, test a query with your largest customer as well as with a typical one.

## How to read a bad plan

Go from the inside to the outside and look for the first step where the two `rows` are apart by a factor of ten or more. What lies above it is a consequence. Then ask why: old statistics, two correlated columns, or a condition that the planner cannot look up at all, such as `lower(email) = ...` without an index or statistics on the expression.

If the estimates are fine, look for work that is thrown away. `Rows Removed by Filter: 994007` in the first plan means that the database looked at a million orders to find 6,000. This is where an [index](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/05_indexing.md) helps. But do not chase the word `Seq Scan`. When a large part of the table is needed, reading it in sequence is the cheapest way, because an index makes the database jump from page to page and fetch some of them several times. For a query on all completed orders, 96% of the table, an index on the status cannot win.

The third thing to look for is work that does not fit into memory:

```sql
EXPLAIN (ANALYZE, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT order_id FROM orders ORDER BY status, customer_id;
```
```text
                        QUERY PLAN
-----------------------------------------------------------
 Sort (actual rows=1000200.00 loops=1)
   Sort Key: status, customer_id
   Sort Method: external merge  Disk: 29392kB
   Buffers: shared hit=6384, temp read=7338 written=7353
   ->  Seq Scan on orders (actual rows=1000200.00 loops=1)
         Buffers: shared hit=6384
(6 rows)
```

A sort may use `work_mem`, 4 MB by default. What does not fit goes to files, here 29 MB, and `temp` counts their pages. That is worth knowing but not always bad. With `work_mem` at 100 MB the same query sorts in memory, and on this computer it was not faster: both ways took 1.1 s, because the files stay in the memory of the operating system. Before you raise the limit, remember that it holds for every sort and every hash table of every connection, so 100 connections with 64 MB each may ask for 6.4 GB.

Other databases print other trees with the same ideas. SQLite only tells you which way it takes:

<!-- run: sqlite -->
```sql
EXPLAIN QUERY PLAN
SELECT o.order_id, c.name FROM orders AS o JOIN customers AS c USING (customer_id)
WHERE o.status = 'open';
```
```text
QUERY PLAN
|--SCAN o
`--SEARCH c USING INTEGER PRIMARY KEY (rowid=?)
```

`SCAN` reads a whole table, `SEARCH` uses an index or the primary key, and one line below the other is a nested loop, the only kind of join that SQLite [has](https://www.sqlite.org/optoverview.html). There are no estimated and no measured rows, so here you count yourself.

## What statistics cannot repair

Some guesses stay wrong whatever you collect. Statistics describe one table. If a query asks for `products.title = 'Statistics Basics for Beginners'` and joins the order lines, the planner knows that this is one product, but not that it is the bestseller, and it expects an average product with 3,641 lines instead of 110,495. The remedy is to find the `product_id` first and to put its value into the second query, since for a value it can look into the list of common ones.

Many databases let you force a plan with a hint. PostgreSQL has none, only switches like `enable_nestloop`, which are good for an experiment, as in `join_cost.py`. A forced plan is a photograph of today's data. It is right as long as nothing changes, and it will not tell you when it stops being right. So first give the planner better numbers and better indexes, and keep the hint for the case where you know something about the data that you cannot express in any other way.

## Questions

<details>
<summary>1. A plan contains a step with <code>actual time=0.020..0.030 rows=1.00 loops=80000</code>. How long did the step take, and how many rows did it deliver?</summary>

The numbers are averages per loop. It delivered 80,000 rows, and it needed $80{,}000\cdot 0.030$ ms, which is 2.4 s. A tiny time next to a huge number of loops is easy to overlook, and it is often the most expensive line of the plan.

</details>

<details>
<summary>2. The shop adds a column <code>paid BOOLEAN</code>. All completed orders are paid, and no open one is. What does the planner expect for <code>status = 'open' AND paid</code>, and for <code>status = 'completed' AND paid</code>?</summary>

It multiplies in both cases. About 95.5% of the orders are completed and paid. For the first query it expects $1{,}000{,}000\cdot 0.015\cdot 0.955$, about 14,300 rows, and gets none. For the second it expects $0.955\cdot 0.955$, 91% instead of 95.5%, which is a small error. Correlation hurts most where the combination is much rarer or much more common than the parts suggest. Here `CREATE STATISTICS (mcv)` repairs both, since there are only a few pairs.

</details>

<details>
<summary>3. A colleague proposes a nightly <code>ANALYZE</code> of all tables. Would it have prevented the slow New Year's morning?</summary>

Only if it meets the new day. At eleven in the evening there is nothing to see yet. At two in the morning perhaps ten of the 200 orders exist, but the usual sample takes 30,000 of the million rows, so it contains 0.3 of them on average, and most likely the date is still unknown afterward. In the morning, with 200 orders, six are expected in the sample, and that is enough: the last boundary of the histogram moves to 1 January. The problem is the newest day, and not old numbers in general.

</details>

<details>
<summary>4. Why does a wrong estimate of the <em>last</em> join in a plan matter less than one of the first?</summary>

The number of rows of an early step is an input of everything that follows. The second join is planned with the wrong number, its result is wrong again, and in a chain of joins the errors multiply: a factor of 10 in each of three steps is a factor of 1,000. The last join has only the sorting and the output above it. That is why you read a plan from the inside.

</details>
