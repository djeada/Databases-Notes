# Materialized Views and Precomputed Results

In the shop's office hangs a screen that shows the sales of every day. It asks the database once a minute, and each time the database reads a million orders and 1.8 million order lines, adds them up, and delivers 1,096 numbers. All but the last few are the same as a minute ago, and as last year.

One can keep the result. A **materialized view** is a query whose answer is stored like a table, so that reading it costs almost nothing. The price is that somebody has to keep it up to date, and between two updates it shows the past. In this note we store the daily sales, look at what an update costs and whom it disturbs, calculate how old the answer can get, and then build a sum that is always right.

## A stored answer

Here is the query of the screen, as an ordinary view. A **view** is only a stored text: whoever reads it runs the query.

<!-- run: postgres big varies: /shared hit=\d+( read=\d+)?/ -->
```sql
SET max_parallel_workers_per_gather = 0;  -- only to keep the plans short
CREATE VIEW daily_sales_now AS
SELECT o.order_date AS day, count(DISTINCT o.order_id) AS orders,
       sum(i.quantity * i.unit_price_cents) AS cents
FROM orders AS o JOIN order_items AS i USING (order_id)
WHERE o.status <> 'cancelled'
GROUP BY o.order_date;

EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT * FROM daily_sales_now;
```
```text
SET
CREATE VIEW
                                   QUERY PLAN
--------------------------------------------------------------------------------
 GroupAggregate (actual rows=1096.00 loops=1)
   Group Key: o.order_date
   Buffers: shared hit=4356 read=13666, temp read=20366 written=20390
...
               ->  Seq Scan on order_items i (actual rows=1820490.00 loops=1)
                     Buffers: shared hit=2302 read=9330
...
                     ->  Seq Scan on orders o (actual rows=970335.00 loops=1)
                           Filter: ((status)::text <> 'cancelled'::text)
                           Rows Removed by Filter: 29665
                           Buffers: shared hit=2048 read=4336
...
```

It has read 18,000 pages, both tables from the first to the last, and because so many rows do not fit into its memory for sorting, it has written them to temporary files as well. Now the same query as a materialized view:

```sql
CREATE MATERIALIZED VIEW daily_sales AS SELECT * FROM daily_sales_now;

EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT * FROM daily_sales;
```
```text
SELECT 1096
                      QUERY PLAN
-------------------------------------------------------
 Seq Scan on daily_sales (actual rows=1096.00 loops=1)
   Buffers: shared hit=8
...
```

Eight pages instead of 18,000. The rows lie in a file of their own, and one can put indexes on them as on any table. The program has to ask for `daily_sales` by name. PostgreSQL does not notice that a query on the original tables could be answered from it, as Oracle and SQL Server can.

## How fine should it be?

The office soon wants more: the sales of each book, and of each customer. The finer the summary, the more questions it can answer, and the less it saves. Let us store three more and compare them with the tables:

```sql
CREATE MATERIALIZED VIEW sales_by_month_and_book AS
SELECT date_trunc('month', o.order_date)::date AS month, i.product_id, sum(i.quantity) AS copies,
       sum(i.quantity * i.unit_price_cents) AS cents
FROM orders AS o JOIN order_items AS i USING (order_id) WHERE o.status <> 'cancelled' GROUP BY 1, 2;

CREATE MATERIALIZED VIEW sales_by_day_and_book AS
SELECT o.order_date AS day, i.product_id, sum(i.quantity) AS copies,
       sum(i.quantity * i.unit_price_cents) AS cents
FROM orders AS o JOIN order_items AS i USING (order_id) WHERE o.status <> 'cancelled' GROUP BY 1, 2;

CREATE MATERIALIZED VIEW sales_by_day_and_customer AS
SELECT o.order_date AS day, o.customer_id, sum(i.quantity) AS copies,
       sum(i.quantity * i.unit_price_cents) AS cents
FROM orders AS o JOIN order_items AS i USING (order_id) WHERE o.status <> 'cancelled' GROUP BY 1, 2;

VACUUM ANALYZE;
SELECT relname, reltuples::integer AS rows, relpages AS pages
FROM pg_class WHERE relname IN ('orders', 'order_items', 'daily_sales') OR relname LIKE 'sales_by%'
ORDER BY relpages;
```
```text
SELECT 18000
SELECT 391708
SELECT 912421
VACUUM
          relname          |  rows   | pages
---------------------------+---------+-------
 daily_sales               |    1096 |     7
 sales_by_month_and_book   |   18000 |   115
 sales_by_day_and_book     |  391708 |  2496
 sales_by_day_and_customer |  912421 |  5824
 orders                    | 1000000 |  6370
 order_items               | 1820490 | 11596
(6 rows)
```

![Pages of the summaries on a logarithmic axis: 7 for the days, 115 for month and book, about 2,500 for day and book and 5,800 for day and customer, against 18,000 pages of the two tables](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/08_database_performance/04_materialized_views_grain.svg)

The sales by day and customer have 912,000 rows, almost as many as there are orders, because hardly anybody orders twice on one day. This "summary" summarizes nothing. It costs a refresh and 45 MB of disk, and saves a factor of three. An [index](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/05_indexing.md) on the customer would have served better. So before storing a result count its rows. If they are not many times fewer than those behind it, think again.

A finer summary can replace a coarser one, since the days of a month can be added up. This is true for sums and counts, and it is false for some other numbers. How many different customers ordered in December?

```sql
SELECT sum(customers) AS sum_of_days,
       (SELECT count(DISTINCT customer_id) FROM orders WHERE order_date >= '2025-12-01') AS customers
FROM (SELECT order_date, count(DISTINCT customer_id) AS customers
      FROM orders WHERE order_date >= '2025-12-01' GROUP BY order_date) AS days;
```
```text
 sum_of_days | customers
-------------+-----------
       49916 |     26105
(1 row)
```

Whoever came on two days is counted twice in the first number. Averages have the same trouble. The mean of 31 daily means is not the mean of the month, as the days differ in size. For an average store the sum and the count, and divide at the end. For different customers, medians and percentiles there is no such way, and they have to be calculated separately for each period.

## Refreshing

A new order arrives, and the stored answer does not know of it:

```sql
INSERT INTO orders VALUES (1000001, 1, '2025-12-31', 'open');
INSERT INTO order_items VALUES (1000001, 1, 20, 1, 2500);
SELECT 'now' AS source, * FROM daily_sales_now WHERE day = '2025-12-31'
UNION ALL SELECT 'stored', * FROM daily_sales WHERE day = '2025-12-31';
```
```text
INSERT 0 1
INSERT 0 1
 source |    day     | orders |  cents
--------+------------+--------+----------
 now    | 2025-12-31 |   1111 | 10463370
 stored | 2025-12-31 |   1110 | 10460870
(2 rows)
```

`REFRESH MATERIALIZED VIEW` runs the whole query again and replaces the content. While `A` does that, `B` stands in front of the screen:

```text
A> BEGIN;
BEGIN
A> REFRESH MATERIALIZED VIEW daily_sales;
REFRESH MATERIALIZED VIEW
B> SELECT * FROM daily_sales WHERE day = '2025-12-31';
(B waits)
A> COMMIT;
COMMIT
(B goes on)
    day     | orders |  cents
------------+--------+----------
 2025-12-31 |   1111 | 10463370
(1 row)
```

The refresh locks the view even against reading, from its first moment to its last. A query of half an hour means a black screen for half an hour. The other form leaves the readers alone. It compares the new answer with the old one row by row, and for this it needs a unique index, by which it can tell which rows belong together:

```sql
REFRESH MATERIALIZED VIEW CONCURRENTLY daily_sales;
CREATE UNIQUE INDEX daily_sales_day ON daily_sales (day);
```
```text
ERROR:  cannot refresh materialized view "public.daily_sales" concurrently
HINT:  Create a unique index with no WHERE clause on one or more columns of the materialized view.
CREATE INDEX
```

```text
A> BEGIN;
BEGIN
A> REFRESH MATERIALIZED VIEW CONCURRENTLY daily_sales;
REFRESH MATERIALIZED VIEW
B> SELECT * FROM daily_sales WHERE day = '2025-12-31';
    day     | orders |  cents
------------+--------+----------
 2025-12-31 |   1111 | 10463370
(1 row)
C> REFRESH MATERIALIZED VIEW CONCURRENTLY daily_sales;
(C waits)
A> COMMIT;
COMMIT
(C goes on)
REFRESH MATERIALIZED VIEW
```

`B` got the old answer at once. Only `C`, who wanted to refresh as well, had to wait, because there can be only one refresh of a view at a time. If the job is started every minute and needs longer than a minute, the refreshes queue up.

The two forms also write very different amounts. The program [`refresh_cost.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/08_database_performance/refresh_cost.py) refreshes the sales by day and book after a single new order, and measures the [write-ahead log](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/07_crash_recovery_in_databases.md), which is also what every replica has to receive:

<!-- run: postgres big varies: /[\d.]+ MB/ -->
```console
$ python -m refresh_cost
                                 rows written        log   file after
plain                                 391,708    39.5 MB      20.4 MB
concurrently                                1     0.2 MB      20.4 MB
concurrently, with now()              391,708   117.7 MB      47.2 MB
```

The plain refresh writes all 391,708 rows and their index again. `CONCURRENTLY` calculates just as much, but it writes one row. If only a little changes between two refreshes, it is therefore the better choice in every respect. If nearly everything changes, the plain form is quicker, because it does not compare.

The third line is a trap. Somebody wanted to know how old the answer is and added `now()` as a column to the view. With that every row differs from its predecessor in every refresh. All of them are written anew, the old versions stay behind as [dead rows](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/12_write_performance_vacuum_and_bloat.md), and the log is three times as large as with the plain form.

## How old is the answer?

The wish itself was right. PostgreSQL does not record when a materialized view was last refreshed, and a refresh that has failed for a week looks exactly like one that works. So write down the time in a table of its own, in the same transaction:

<!-- run: postgres big varies: time -->
```sql
CREATE TABLE refreshes (view_name TEXT PRIMARY KEY, data_as_of TIMESTAMPTZ NOT NULL);

BEGIN;
REFRESH MATERIALIZED VIEW CONCURRENTLY daily_sales;
INSERT INTO refreshes VALUES ('daily_sales', now())
ON CONFLICT (view_name) DO UPDATE SET data_as_of = excluded.data_as_of;
COMMIT;
SELECT * FROM refreshes;
```
```text
CREATE TABLE
BEGIN
REFRESH MATERIALIZED VIEW
INSERT 0 1
COMMIT
  view_name  |          data_as_of
-------------+-------------------------------
 daily_sales | 2026-12-29 11:47:43.838748+00
(1 row)
```

`now()` is the moment when the transaction *began*, and that is what we want, because the answer describes the shop at the beginning of the refresh and not at its end. If the refresh fails, the old time stays as well. The screen can show it, and an [alarm](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/05_performance_monitoring_and_tuning.md) can compare it with the clock.

How old can the answer get? Let a refresh start every $I$ seconds and take $D$ seconds. When it is finished, its data are already $D$ old. They stay until the next one is finished, $I$ seconds later. So the age moves between

$$
D\quad\text{and}\quad I+D ,
$$

and on average it is $D+I/2$. A report that is calculated every hour and needs 20 minutes shows a shop that is between 20 and 80 minutes old. The program [`view_age.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/08_database_performance/view_age.py) refreshes the daily sales every four seconds and keeps asking for the age:

<!-- run: postgres big varies: /\d+\.\d s/ /(\d*\.\d?\s*)+(?!.)/ /\d{2,3}/ -->
```console
$ python -m view_age
refresh every 4 s   looks   longest wait   oldest answer
plain                  62         1.6 s           4.0 s
concurrently          105         0.0 s           5.3 s

age of the answer in seconds, asked every half second (a dot: no answer yet)
plain           1.3    .    .    .  2.0  2.5  3.0  3.5    .    .    .    .  2.0  2.5  3.0  3.5  4.0    .    .    .
concurrently    1.8  2.3  2.8  1.5  2.0  2.5  3.0  3.5  4.0  4.5  5.0  1.5  2.0  2.5  3.0  3.5  4.0  4.5  5.0  1.5
```

![Age of the answer over eleven seconds as a sawtooth: it grows by one second per second and falls back with each refresh. With the plain refresh there are gaps in which nobody gets an answer](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/08_database_performance/04_materialized_views_age.svg)

The lower line runs between 1.3 and 5.3 seconds, which is what the formula says for $I=4$ and $D=1.3$. With the plain refresh the answers would be just as old, but in the oldest second and a half of each round nobody gets one.

To make the answer fresher one can shorten the interval, but only down to $D$. From there on the server does nothing else but refresh, and only a cheaper refresh helps.

## Only what can still change

A complete refresh calculates three years again because of one day. In our shop it takes about two seconds, and then every further thought is a waste of time. With a thousand times as many orders it takes half an hour, and one wants to calculate only what can have changed. PostgreSQL's `REFRESH` cannot do that. But one can do it by hand.

The first way divides the answer. The past comes from the store, and today is calculated freshly:

<!-- run: postgres big varies: /shared hit=\d+( read=\d+)?/ -->
```sql
CREATE INDEX orders_date ON orders (order_date);
CREATE VIEW sales_up_to_now AS
SELECT * FROM daily_sales WHERE day < '2025-12-31'          -- in real life: current_date
UNION ALL
SELECT * FROM daily_sales_now WHERE day >= '2025-12-31';

EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, TIMING OFF, SUMMARY OFF) SELECT * FROM sales_up_to_now;
```
```text
CREATE INDEX
CREATE VIEW
                                                QUERY PLAN
----------------------------------------------------------------------------------------------------------
 Append (actual rows=1096.00 loops=1)
   Buffers: shared hit=4469 read=1
   ->  Seq Scan on daily_sales (actual rows=1095.00 loops=1)
         Filter: (day < '2025-12-31'::date)
         Rows Removed by Filter: 1
         Buffers: shared hit=8
   ->  GroupAggregate (actual rows=1.00 loops=1)
         Group Key: o.order_date
         Buffers: shared hit=4461 read=1
...
                     ->  Index Scan using orders_date on orders o (actual rows=1111.00 loops=1)
                           Index Cond: (order_date >= '2025-12-31'::date)
                           Filter: ((status)::text <> 'cancelled'::text)
                           Index Searches: 1
                           Buffers: shared hit=11 read=1
                     ->  Index Scan using order_items_pkey on order_items i (actual rows=1.84 loops=1111)
                           Index Cond: (order_id = o.order_id)
                           Index Searches: 1111
                           Buffers: shared hit=4450
...
```

With some 4,500 pages this is no bargain, but it is a quarter of the whole, it does not grow with the age of the shop, and new orders appear at once.

The second way keeps the sums in an ordinary table and replaces only the last days, in one transaction, so that nobody sees the gap:

```sql
CREATE TABLE daily_sums AS SELECT * FROM daily_sales;
BEGIN;
DELETE FROM daily_sums WHERE day >= '2025-12-01';
INSERT INTO daily_sums SELECT * FROM daily_sales_now WHERE day >= '2025-12-01';
COMMIT;
```
```text
SELECT 1096
BEGIN
DELETE 31
INSERT 0 31
COMMIT
```

This job may fail at any point and be started again, and the result is the same. Jobs of this kind should always *replace* a day and never *add* to it, because one that adds counts twice when it runs twice.

But how many days are "the last days"? Yesterday's orders can still change today, since an open order may be cancelled. The data themselves tell how far back that goes:

```sql
SELECT count(*) AS open_orders,
       count(*) FILTER (WHERE order_date < '2025-12-25') AS older_than_a_week,
       count(*) FILTER (WHERE order_date < '2025-12-01') AS than_a_month,
       count(*) FILTER (WHERE order_date < '2025-10-01') AS than_three_months,
       min(order_date) AS oldest
FROM orders WHERE status = 'open';
```
```text
 open_orders | older_than_a_week | than_a_month | than_three_months |   oldest
-------------+-------------------+--------------+-------------------+------------
       14967 |              8973 |          657 |               196 | 2023-01-20
(1 row)
```

A window of one week would miss a cancellation among 8,973 orders. With three months 196 remain, and the oldest is almost three years old. No window catches them all. So replace the last three months every night and everything once a week, and whatever slips through is repaired on Sunday.

## A sum that is always right

If the number must be correct at every moment, the purchase itself has to keep it. The shop adds to the sum of the day in the same transaction in which it inserts the order. Both appear together or not at all.

```sql
CREATE TABLE daily_live (day DATE PRIMARY KEY, orders BIGINT NOT NULL, cents BIGINT NOT NULL);
```

```text
A> BEGIN;
BEGIN
A> INSERT INTO orders VALUES (1000002, 1, '2026-01-01', 'open');
INSERT 0 1
A> INSERT INTO daily_live AS d VALUES ('2026-01-01', 1, 2500) ON CONFLICT (day) DO UPDATE SET orders = d.orders + 1, cents = d.cents + excluded.cents;
INSERT 0 1
B> BEGIN;
BEGIN
B> INSERT INTO orders VALUES (1000003, 2, '2026-01-01', 'open');
INSERT 0 1
B> INSERT INTO daily_live AS d VALUES ('2026-01-01', 1, 4500) ON CONFLICT (day) DO UPDATE SET orders = d.orders + 1, cents = d.cents + excluded.cents;
(B waits)
A> COMMIT;
COMMIT
(B goes on)
INSERT 0 1
B> COMMIT;
COMMIT
B> SELECT * FROM daily_live;
    day     | orders | cents
------------+--------+-------
 2026-01-01 |      2 |  7000
(1 row)
```

The sum is right, and Bob had to wait for Alice, although they buy different books. All purchases of a day want the same row, and whoever changes it [holds it](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/01_shared_vs_exclusive_locks.md) until the commit. If it is held for $h$ seconds, the shop cannot sell more than $1/h$ times per second, however many processors it has. In the program [`summary_cost.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/08_database_performance/summary_cost.py) eight customers buy without a pause, and a purchase needs 5 ms besides its statements:

<!-- run: postgres big varies: number -->
```console
$ python -m summary_cost
             purchases per second   sum of the day   orders of the day
no sum                      1,265                -                2530
sum first                     170              340                 340
sum last                    1,323             2646                2646
```

If the sum is corrected at the beginning of the transaction, the row is locked for the whole purchase, and eight customers together are as slow as one. The same statement at the end costs hardly anything, because then only the commit happens under the lock. If that is still too slow, divide the row: 16 rows for each day, of which every purchase picks one at random, and the reader adds them up.

The hard part is not the speed. *Every* program that changes an order has to correct the sum, also the one that cancels, the one that changes a quantity, and the colleague who repairs something by hand. A trigger on the tables is safer than the programs. And even then compare the sum with a full calculation every night. It should find nothing, and one day it will.

Between the two extremes lies the way over a queue: the changes are written into a list, or are read from the [stream of changes](https://github.com/djeada/Databases-Notes/blob/main/notes/13_big_data/05_streaming_kafka_and_cdc.md) of the database, and a second program adds them up some seconds later. The purchase does not wait then. In exchange this program must cope with changes that arrive twice or in the wrong order.

## In other databases

Oracle can refresh a materialized view from a [log of changes](https://docs.oracle.com/en/database/oracle/oracle-database/26/dwhsg/basic-materialized-views.html) on the tables, which it calls a fast refresh, even at each commit. The query has to follow certain rules, for example it needs a `count(*)` beside every sum, and Oracle warns against the refresh at commit if many users change the tables at the same time. We know the reason now. SQL Server's [indexed view](https://learn.microsoft.com/en-us/sql/relational-databases/views/create-indexed-views) is always kept up to date within the changing statement itself, and it allows neither averages nor `min` and `max`. Neither was run for this note. MySQL and SQLite have no materialized views, and one uses a table as above.

## Is it worth it?

First look whether the query is slow because it adds up a lot, or because it searches badly. Searching is the business of an index, which is never out of date. If many people ask for the same expensive answer, and nobody wants to filter or join it any further, a [cache](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/03_database_caching.md) in front of the database does the same as a materialized view and saves the trip as well. If every question is a new one, stored answers do not help at all. Then the data belong into a [column store](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/02_row_based_vs_column_based_databases.md) or a [warehouse](https://github.com/djeada/Databases-Notes/blob/main/notes/13_big_data/01_data_warehousing.md), where adding up a billion rows is nothing special.

What remains is a large field: known questions, much smaller answers than data, and an age that somebody has agreed to. Write this age down next to the view, together with the name of the person who asked for it. A few years later there will be forty views, and somebody will want to know which of them may go.

## Questions

<details>
<summary>1. The refresh of a report takes 8 minutes and runs every 10. The office asks for data that are never older than 10 minutes. What do you answer?</summary>

At the moment the answer is between 8 and 18 minutes old. Even if one refresh followed directly on the other, it would be between 8 and 16. An interval cannot repair that, only a shorter calculation: at most 5 minutes if it runs without a pause. The better way is to calculate only what has changed, with the stored past and today's orders joined together.

</details>

<details>
<summary>2. After a refresh with <code>CONCURRENTLY</code> somebody finds that the file of the view has doubled, though the number of rows is the same. What has happened?</summary>

Many rows differed from the last time. For each of them the refresh has written a new version, and the old ones stay until the vacuum. A column like `now()` is one cause, another is a value that changes in every row each time, such as a rank or a share of the total. If most rows really change, the plain refresh is the better one, since it writes a new file without leftovers.

</details>

<details>
<summary>3. A view stores the average price per order for each day. Can one calculate the average of the year from it?</summary>

Not from the averages alone. A day before Christmas with 2,000 orders would count as much as one in January with 950. If the number of orders is stored as well, multiply each average with it, add up, and divide by the sum of the numbers. It is simpler to store the sum and the count from the start and to leave the division to the reader.

</details>

<details>
<summary>4. Why does the program with the sum at the beginning reach only some 150 purchases per second, and what would eight customers reach if a purchase needed 50 ms?</summary>

Under the lock lie the 5 ms, the three statements and the commit, together 6 to 8 ms depending on the disk, and $1/0.0065\approx150$. With 50 ms it would be about $1/0.0515$, or 19 per second for all eight customers together. With the sum at the end only the last statement and the commit are under the lock. The eight then work side by side and reach $8/0.0515\approx155$.

</details>
