# Covering, Partial, and Expression Indexes

How many copies of *SQL Practice* has the bookshop sold, and for how much money? The big shop has 1.8 million order lines, and 9,287 of them are about this book. An index on the product finds them at once. Then the server fetches 9,287 rows from all over the table, only to take two small numbers out of each.

An ordinary index says where the rows are. This note is about three ways to put something more useful into it: the answer itself, only the rows that anybody asks for, or a calculated value instead of a column. Each of them can save a factor of ten to several hundred, and each has a trap that one can see only by measuring.

## The answer in the index

First the ordinary index. (`Buffers` counts the pages of 8 kB that were touched, "hit" in the memory of the server and "read" outside of it. The dots at the end of some plans stand for lines about the planning.)

<!-- run: postgres big varies: /hit=1[67]\d\d read=4[67]\d\d/ -->
```sql
CREATE INDEX items_product ON order_items (product_id);

EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT sum(quantity), sum(quantity * unit_price_cents) FROM order_items WHERE product_id = 20;
```
```text
CREATE INDEX
                                  QUERY PLAN
------------------------------------------------------------------------------
 Aggregate (actual rows=1.00 loops=1)
   Buffers: shared hit=1645 read=4779
   ->  Bitmap Heap Scan on order_items (actual rows=9287.00 loops=1)
         Recheck Cond: (product_id = 20)
         Heap Blocks: exact=6413
         Buffers: shared hit=1645 read=4779
         ->  Bitmap Index Scan on items_product (actual rows=9287.00 loops=1)
               Index Cond: (product_id = 20)
               Index Searches: 1
               Buffers: shared read=11
...
```

Eleven pages of the index name the rows, and the rows lie on 6,413 different pages, more than half of the table. This is what happens to rows that are scattered, as the note on [indexing](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/05_indexing.md) calculates.

The query needs only three columns: the product, the quantity and the price. If the index contained all three, the table would not be needed.

```sql
CREATE INDEX items_include ON order_items (product_id) INCLUDE (quantity, unit_price_cents);

EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT sum(quantity), sum(quantity * unit_price_cents) FROM order_items WHERE product_id = 20;
```
```text
CREATE INDEX
                                       QUERY PLAN
----------------------------------------------------------------------------------------
 Aggregate (actual rows=1.00 loops=1)
   Buffers: shared hit=1 read=39
   ->  Index Only Scan using items_include on order_items (actual rows=9287.00 loops=1)
         Index Cond: (product_id = 20)
         Heap Fetches: 0
         Index Searches: 1
         Buffers: shared hit=1 read=39
...
```

`Index Only Scan`, and 40 pages instead of 6,424. An index that contains everything a query needs is called **covering**. That is a property of the pair, not of the index: a query that also asks for the order number is not covered by it, and `SELECT *` hardly ever is.

`INCLUDE` puts the two numbers into the lowest level of the index as luggage. The entries are not sorted by them and cannot be searched by them. The obvious alternative is to make them ordinary columns of the index:

```sql
CREATE INDEX items_key ON order_items (product_id, quantity, unit_price_cents);

EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT sum(quantity), sum(quantity * unit_price_cents) FROM order_items WHERE product_id = 20;
```
```text
CREATE INDEX
                                     QUERY PLAN
------------------------------------------------------------------------------------
 Aggregate (actual rows=1.00 loops=1)
   Buffers: shared hit=1 read=11
   ->  Index Only Scan using items_key on order_items (actual rows=9287.00 loops=1)
         Index Cond: (product_id = 20)
         Heap Fetches: 0
         Index Searches: 1
         Buffers: shared hit=1 read=11
...
```

Twelve pages. And the sizes are even further apart:

```sql
SELECT relname, relpages, pg_size_pretty(pg_relation_size(oid)) AS size
FROM pg_class WHERE relname LIKE 'items%' OR relname = 'order_items' ORDER BY relname;
```
```text
    relname    | relpages | size
---------------+----------+-------
 items_include |     7013 | 55 MB
 items_key     |     1598 | 12 MB
 items_product |     1565 | 12 MB
 order_items   |    11632 | 91 MB
(4 rows)
```

The version with `INCLUDE` is more than four times as large as the one with three key columns, although both hold the same values. The reason is deduplication. PostgreSQL stores equal entries only once, with a list of the rows behind them, and most sales of *SQL Practice* are one copy at 2,500 cents. An index with `INCLUDE` [never uses this](https://www.postgresql.org/docs/18/btree.html#BTREE-DEDUPLICATION). It has 1.8 million separate entries of 24 bytes plus 4 for their place in the page, and at 90% filling this makes $1{,}820{,}490\cdot 28/(0.9\cdot 8152)\approx 6950$ pages.

So `INCLUDE` is not automatically the lean choice. It is right in three cases: if the index is unique and only the first column may count for the uniqueness, if the luggage has a type that cannot be sorted, or if the entries are all different anyway, so that there is nothing to save. The first case is common. The login page looks up a customer by email and greets her by name:

```sql
CREATE UNIQUE INDEX customers_login ON customers (email) INCLUDE (name);
```

With `(email, name)` as the key, the same address could appear twice with two names.

## The table is needed after all

The rows of a table in PostgreSQL know which transactions may see them. The entries of an index do not. When the server reads only the index, it has to be sure that the row is visible for everybody, and for this there is a small file with one bit for each page of the table, the **visibility map**. `VACUUM` sets the bit when all rows of a page are old enough to be seen by all, and any change on the page clears it. In the plans above, `Heap Fetches: 0` said that all the bits were set.

Now the shop corrects one order in a hundred. It does not even change anything about our three columns:

```sql
UPDATE order_items SET line_number = line_number + 10 WHERE order_id % 100 = 0;
SELECT sum(quantity) FROM order_items WHERE product_id = 20;

EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT sum(quantity), sum(quantity * unit_price_cents) FROM order_items WHERE product_id = 20;
```
```text
UPDATE 18390
  sum
-------
 13422
(1 row)

                                     QUERY PLAN
------------------------------------------------------------------------------------
 Aggregate (actual rows=1.00 loops=1)
   Buffers: shared hit=6277
   ->  Index Only Scan using items_key on order_items (actual rows=9287.00 loops=1)
         Index Cond: (product_id = 20)
         Heap Fetches: 8140
         Index Searches: 1
         Buffers: shared hit=6277
(7 rows)
```

The plan is still called `Index Only Scan`, but nearly nine tenths of the rows had to be looked up in the table, and the twelve pages have become thousands. One percent of changes was enough, because the bit belongs to the page and not to the row. A page holds 157 lines, which are about 86 orders. If every hundredth order changes, 86 of 100 pages contain one of them.

`VACUUM` repairs it:

```sql
VACUUM order_items;

EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT sum(quantity), sum(quantity * unit_price_cents) FROM order_items WHERE product_id = 20;
```
```text
VACUUM
                                     QUERY PLAN
------------------------------------------------------------------------------------
 Aggregate (actual rows=1.00 loops=1)
   Buffers: shared hit=12
   ->  Index Only Scan using items_key on order_items (actual rows=9287.00 loops=1)
         Index Cond: (product_id = 20)
         Heap Fetches: 0
         Index Searches: 1
         Buffers: shared hit=12
...
```

![Left: pages read for the same sum with four states of the index, from 6,424 without the values to 12 with them, thousands again after changes and 12 after VACUUM. Right: the index with INCLUDE takes 55 MB, the one with three key columns 12 MB](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/05_storage_and_indexing/08_covering_partial_and_expression_indexes_covering.svg)

Autovacuum does this in the background, but by default only after a fifth of the table has changed. Covering indexes therefore suit tables whose old rows are left in peace, such as the history of orders. On a table that changes everywhere all the time they mostly take space. How to make vacuum come earlier is described in the note on [vacuum and bloat](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/12_write_performance_vacuum_and_bloat.md).

## Only the rows that somebody asks for

The packing department has a screen with the orders that have been waiting longest. Of a million orders 14,966 are open, nearly all of them from the last days, but a few have been forgotten for years. Those are the interesting ones. With an index on the date the server can start at the oldest order and go on until it has found five that are open:

```sql
CREATE INDEX orders_date ON orders (order_date);

EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT order_id, order_date FROM orders WHERE status = 'open' ORDER BY order_date LIMIT 5;
```
```text
CREATE INDEX
                               QUERY PLAN
-------------------------------------------------------------------------
 Limit (actual rows=5.00 loops=1)
   Buffers: shared read=121
   ->  Index Scan using orders_date on orders (actual rows=5.00 loops=1)
         Filter: ((status)::text = 'open'::text)
         Rows Removed by Filter: 16210
         Index Searches: 1
         Buffers: shared read=121
...
```

It has passed 16,210 finished orders on the way. A **partial index** has a `WHERE` of its own and contains only the rows that satisfy it:

```sql
CREATE INDEX orders_open ON orders (order_date) WHERE status = 'open';

EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT order_id, order_date FROM orders WHERE status = 'open' ORDER BY order_date LIMIT 5;
```
```text
CREATE INDEX
                               QUERY PLAN
-------------------------------------------------------------------------
 Limit (actual rows=5.00 loops=1)
   Buffers: shared hit=5 read=2
   ->  Index Scan using orders_open on orders (actual rows=5.00 loops=1)
         Index Searches: 1
         Buffers: shared hit=5 read=2
...
```

Two pages of the index and one for each of the five rows. The query mentions the status, but the plan does not check it any more, because every entry of this index is open. And the index is tiny:

```sql
SELECT relname, relpages, pg_size_pretty(pg_relation_size(oid)) AS size
FROM pg_class WHERE relname IN ('orders_date', 'orders_open') ORDER BY relname;
```
```text
   relname   | relpages |  size
-------------+----------+---------
 orders_date |      888 | 7104 kB
 orders_open |       16 | 128 kB
(2 rows)
```

![The index on the date holds a million entries, with the open orders thinly scattered over the first years. The partial index holds only the open ones and is drawn to the same scale](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/05_storage_and_indexing/08_covering_partial_and_expression_indexes_partial.svg)

A fiftieth of the size also means that it stays in memory, and that a finished order never has to be entered. Still, do not expect too much for the writing here: every new order begins as open and enters the index, and leaves it when it is completed. An index `WHERE status = 'cancelled'` would be spared 97% of all orders.

## When the server cannot prove it

The server may use a partial index only if the condition of the query guarantees that no row is missing. It does not try very hard to prove this. `status = 'open' AND customer_id = 1` is fine. A program that sends the status as a parameter can run into a surprise:

```sql
PREPARE waiting(text) AS
SELECT order_id, order_date FROM orders WHERE status = $1 ORDER BY order_date LIMIT 5;
SET plan_cache_mode = force_generic_plan;

EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, TIMING OFF, SUMMARY OFF) EXECUTE waiting('open');
```
```text
PREPARE
SET
                               QUERY PLAN
-------------------------------------------------------------------------
 Limit (actual rows=5.00 loops=1)
   Buffers: shared hit=121
   ->  Index Scan using orders_date on orders (actual rows=5.00 loops=1)
         Filter: ((status)::text = $1)
         Rows Removed by Filter: 16210
         Index Searches: 1
         Buffers: shared hit=121
(7 rows)
```

A prepared statement can get a plan that is made once for all values. `$1` might be 'completed', so the partial index is out of the question. We have forced this with a setting here. Normally PostgreSQL plans the first five executions with the real value and then decides whether one plan for all [looks hardly more expensive](https://www.postgresql.org/docs/18/sql-prepare.html). The safe way is to write the condition of a partial index into the query as a constant: `status = 'open'` is not something that varies.

SQLite makes even less of an effort. It compares the two conditions [term by term](https://www.sqlite.org/partialindex.html), so the query has to contain `status = 'open'` in exactly this form.

## A rule for some of the rows

A partial index can also be unique, and then it expresses a rule that no ordinary constraint can. The shop wants to keep old prices. A product may have many of them, but only one that is valid now:

```sql
CREATE TABLE prices (
    product_id  INTEGER NOT NULL REFERENCES products (product_id),
    price_cents INTEGER NOT NULL,
    valid_until DATE
);
CREATE UNIQUE INDEX one_current_price ON prices (product_id) WHERE valid_until IS NULL;

INSERT INTO prices VALUES (20, 2200, '2024-06-30'), (20, 2400, '2025-01-31'), (20, 2500, NULL);
INSERT INTO prices VALUES (20, 2700, NULL);
```
```text
CREATE TABLE
CREATE INDEX
INSERT 0 3
ERROR:  duplicate key value violates unique constraint "one_current_price"
DETAIL:  Key (product_id)=(20) already exists.
```

Old prices do not get in each other's way, and a second current one is refused, even if two programs try it at the same moment. The same pattern allows one active account per email while deleted accounts are kept, or one confirmed booking per seat while cancelled ones stay in the table.

## A calculated value

Alice types her address as `Alice@Example.com`. In the table it is written in small letters, and the program compares in small letters to be sure:

<!-- run: postgres big varies: /465( written=\d+)?/ -->
```sql
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY OFF)
SELECT * FROM customers WHERE lower(email) = lower('Alice@Example.com');
```
```text
                                        QUERY PLAN
------------------------------------------------------------------------------------------
 Seq Scan on customers  (cost=0.00..1215.00 rows=250 width=43) (actual rows=1.00 loops=1)
   Filter: (lower((email)::text) = 'alice@example.com'::text)
   Rows Removed by Filter: 49999
   Buffers: shared read=465
...
```

There is a unique index on `email`, and it is of no use. It is sorted by the email as it is written, and where `lower(email)` would stand in that order the server does not know. So it calculates 50,000 values and compares them. The planner has no idea either how many will match, and guesses 250, half a percent.

An **expression index** is sorted by the result of the calculation:

```sql
CREATE UNIQUE INDEX customers_email_lower ON customers (lower(email));
ANALYZE customers;

EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY OFF)
SELECT * FROM customers WHERE lower(email) = lower('Alice@Example.com');
```
```text
CREATE INDEX
ANALYZE
                                                    QUERY PLAN
-------------------------------------------------------------------------------------------------------------------
 Index Scan using customers_email_lower on customers  (cost=0.41..8.43 rows=1 width=43) (actual rows=1.00 loops=1)
   Index Cond: (lower((email)::text) = 'alice@example.com'::text)
   Index Searches: 1
   Buffers: shared hit=1 read=3
...
```

Four pages instead of 465. The estimate is right now too, because `ANALYZE` collects statistics on the expression of an index as if it were a column. And since the index is unique, nobody can open a second account by typing capitals:

```sql
INSERT INTO customers VALUES (50001, 'Another Alice', 'ALICE@example.com');
```
```text
ERROR:  duplicate key value violates unique constraint "customers_email_lower"
DETAIL:  Key (lower(email::text))=(alice@example.com) already exists.
```

The query must contain the same expression. `upper(email)` or a comparison of the bare column does not match, so it is a good idea to have one place in the program that builds this condition. If several programs need it, a column of its own is more visible. `email_key text GENERATED ALWAYS AS (lower(email)) STORED` is calculated by the database, can be indexed like any other, and shows up in the description of the table.

Not every expression is allowed. The index keeps the result, so the function must give the same answer for ever:

```sql
CREATE INDEX orders_month ON orders (to_char(order_date, 'YYYY-MM'));
```
```text
ERROR:  functions in index expression must be marked IMMUTABLE
```

`to_char` depends on settings of the session, such as the language for the names of months, and PostgreSQL refuses it. In this case the refusal is good advice. A month is a range of dates, and `order_date >= '2025-12-01' AND order_date < '2026-01-01'` uses the index on the date that is already there. Before you index an expression, see whether you can turn the condition around so that the column stands alone on its side.

## The same in other databases

MySQL has expression indexes, called functional key parts, with a second pair of parentheses. It has no partial indexes and no `INCLUDE`, but every index of an InnoDB table contains the primary key as well, so an index on `(customer_id, order_date)` also covers `order_id`:

<!-- run: mysql -->
```sql
CREATE INDEX customers_email_lower ON customers ((lower(email)));
CREATE INDEX customer_date ON orders (customer_id, order_date);
EXPLAIN FORMAT=TREE SELECT name FROM customers WHERE lower(email) = 'alice@example.com';
EXPLAIN FORMAT=TREE SELECT order_id, order_date FROM orders WHERE customer_id = 1;
SELECT name FROM customers WHERE email = 'ALICE@example.com';
```
```text
Query OK, 0 rows affected
Records: 0  Duplicates: 0  Warnings: 0

Query OK, 0 rows affected
Records: 0  Duplicates: 0  Warnings: 0

+--------------------------------------------------------------------------------------------------------------------+
| EXPLAIN                                                                                                            |
+--------------------------------------------------------------------------------------------------------------------+
| -> Index lookup on customers using customers_email_lower (lower(email) = 'alice@example.com')  (cost=0.35 rows=1)
 |
+--------------------------------------------------------------------------------------------------------------------+
1 row in set

+-----------------------------------------------------------------------------------------------+
| EXPLAIN                                                                                       |
+-----------------------------------------------------------------------------------------------+
| -> Covering index lookup on orders using customer_date (customer_id = 1)  (cost=0.45 rows=2)
 |
+-----------------------------------------------------------------------------------------------+
1 row in set

+-------+
| name  |
+-------+
| Alice |
+-------+
1 row in set
```

The last query shows that for emails MySQL would not even need the first index: its usual collation does not distinguish capital from small letters. SQLite has partial indexes and expression indexes, and its plans say `COVERING INDEX` where the table is not needed. SQL Server has `INCLUDE` and calls partial indexes [filtered](https://learn.microsoft.com/en-us/sql/relational-databases/indexes/create-filtered-indexes).

## What to try first

All three forms make an index better for a few queries and useless for the others. So they are tools for queries that you know, that run often, and that a plain index does not make fast enough. Of the three, the partial index has the least to lose: it is smaller than what it replaces. An expression index is the only cure if the expression cannot be avoided. Covering costs the most. It copies columns that will have to be kept up to date, and on a busy table the saving disappears between two runs of vacuum. Look at `Heap Fetches` in production before you believe the plan from the test system.

## Questions

<details>
<summary>1. The query of the first section shall also show the number of different customers who bought the book. Does the covering index still help?</summary>

Not as a covering index. The customer stands in `orders`, not in `order_items`, so the server needs the order numbers of the 9,287 lines, and `order_id` is not in the index. It could be added. But then every entry is different, deduplication has nothing to save, and the index grows to about the size of the one with `INCLUDE`. For a report that runs once a day, the plain index and 6,424 pages are the better bargain.

</details>

<details>
<summary>2. The bookshop marks deleted customers with a date in <code>deleted_at</code>, and nearly every query contains <code>deleted_at IS NULL</code>. 2% of the customers are deleted. Is a partial index worthwhile?</summary>

As a way of saving space hardly, since it still contains 98% of the rows. It is worthwhile if it is unique: with `UNIQUE (email) WHERE deleted_at IS NULL` a customer who has left can come back with the same address. The other way round, `WHERE deleted_at IS NOT NULL` would be a very small index for the rare question who has left.

</details>

<details>
<summary>3. After the correction of one order in a hundred, 86% of the pages had lost their bit. What would it have been with one <em>line</em> in a thousand, chosen at random?</summary>

A page has 157 lines, and it keeps its bit if none of them has changed: $0.999^{157}=0.85$. So 15% of the pages lose it, and about 15% of the rows of a query have to be looked up in the table. With one line in a hundred it is $1-0.99^{157}=0.79$. The share of changed rows is always multiplied by roughly the number of rows on a page, as long as the result is small.

</details>

<details>
<summary>4. Why does PostgreSQL accept an index on <code>lower(email)</code> but not one on <code>age(order_date)</code>, the time since an order?</summary>

`age(order_date)` depends on today's date. The entries would be right on the day on which they were made and wrong on the next, although no row has changed, and the database would have to rebuild the index every midnight. `lower(email)` depends on nothing but the row. To find orders older than 30 days, compare the date with a calculated constant: `order_date < current_date - 30`.

</details>
