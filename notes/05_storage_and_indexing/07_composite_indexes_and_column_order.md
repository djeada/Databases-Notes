# Composite Indexes and Column Order

On the page "my orders" the bookshop adds a choice of the year. Alice clicks on 2025, and the program asks for the orders of one customer between two dates. The query names two columns, so the index should contain both. But an index is a sorted list, and a list can be sorted by customer and then by date, or by date and then by customer. Does it matter?

It does, by a factor of two hundred. This note measures both orders, derives the rule behind them, and shows where the rule bends: with ranges, with sorting, and with an index whose first column the query does not mention.

## The same columns twice

We use the large bookshop with a million orders. First the customer, then the date:

<!-- run: postgres big -->
```sql
CREATE INDEX customer_date ON orders (customer_id, order_date);

EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT * FROM orders
WHERE customer_id = 1 AND order_date BETWEEN '2025-01-01' AND '2025-12-31';
```
```text
CREATE INDEX
                                                      QUERY PLAN
-----------------------------------------------------------------------------------------------------------------------
 Bitmap Heap Scan on orders (actual rows=2.00 loops=1)
   Recheck Cond: ((customer_id = 1) AND (order_date >= '2025-01-01'::date) AND (order_date <= '2025-12-31'::date))
   Heap Blocks: exact=2
   Buffers: shared hit=2 read=3
   ->  Bitmap Index Scan on customer_date (actual rows=2.00 loops=1)
         Index Cond: ((customer_id = 1) AND (order_date >= '2025-01-01'::date) AND (order_date <= '2025-12-31'::date))
         Index Searches: 1
         Buffers: shared read=3
...
```

Alice has two orders in 2025, and the server needed five pages for them: three to go down the tree and two for the rows. (Pages that were in memory are counted as "hit", others as "read". What matters is the sum. The dots stand for lines about the planning.) Now the other way round:

```sql
DROP INDEX customer_date;
CREATE INDEX date_customer ON orders (order_date, customer_id);

EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT * FROM orders
WHERE customer_id = 1 AND order_date BETWEEN '2025-01-01' AND '2025-12-31';
```
```text
DROP INDEX
CREATE INDEX
                                                   QUERY PLAN
-----------------------------------------------------------------------------------------------------------------
 Index Scan using date_customer on orders (actual rows=2.00 loops=1)
   Index Cond: ((order_date >= '2025-01-01'::date) AND (order_date <= '2025-12-31'::date) AND (customer_id = 1))
   Index Searches: 365
   Buffers: shared hit=737 read=369
...
```

Same rows, same columns, same size of index, and 1,106 pages.

## Neighbors in a sorted list

A **composite index** is sorted like a telephone book: by the first column, and only among equal values of the first by the second. In `customer_date` all entries of Alice stand together, and among them those of 2025. The server goes to the first of them, reads on, and stops at the first entry that does not fit any more. Nothing is read in vain.

In `date_customer` the entries of 2025 stand together, but there are 402,190 of them, sorted by day, and on each day by customer. Alice's two are somewhere among them. The picture shows both lists for the first 25 customers. The arrow shows the direction in which an index is sorted. The server reads along it, and what it needs should be one unbroken piece.

![Orders of 25 customers in the year 2025, date against customer. In the index by customer and date the wanted orders are one short piece of a column; in the index by date and customer they are scattered over the whole band of the year](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/05_storage_and_indexing/07_composite_indexes_and_column_order_plane.svg)

For another question the second index is the right one. How many orders came in on the last day of 2025?

```sql
EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT count(*) FROM orders WHERE order_date = '2025-12-31';
```
```text
                                    QUERY PLAN
-----------------------------------------------------------------------------------
 Aggregate (actual rows=1.00 loops=1)
   Buffers: shared hit=5 read=2
   ->  Index Only Scan using date_customer on orders (actual rows=1110.00 loops=1)
         Index Cond: (order_date = '2025-12-31'::date)
         Heap Fetches: 0
         Index Searches: 1
         Buffers: shared hit=5 read=2
...
```

Seven pages. With `customer_date` the day of each of the 48,000 customers would be in a different place, and the server would do better to read the table. So there is no best order of columns in itself, only one for a query.

## Equality first, then the range

The pattern behind the first example is general. A condition with `=` on the first column leaves one unbroken piece of the list, and inside this piece the entries are sorted by the second column, ready for the next condition. A range such as `BETWEEN`, `<` or `>=` also leaves one piece, but inside it the second column is not sorted any more: it starts again at every new value of the first. So a range ends the usefulness of the order, and the columns with `=` belong before it.

Here is the same effect with a status. How many orders since the beginning of 2025 were cancelled?

```sql
CREATE INDEX date_status ON orders (order_date, status);

EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT count(*) FROM orders WHERE status = 'cancelled' AND order_date >= '2025-01-01';
```
```text
CREATE INDEX
                                        QUERY PLAN
-------------------------------------------------------------------------------------------
 Aggregate (actual rows=1.00 loops=1)
   Buffers: shared hit=72 read=348
   ->  Index Only Scan using date_status on orders (actual rows=11682.00 loops=1)
         Index Cond: ((order_date >= '2025-01-01'::date) AND (status = 'cancelled'::text))
         Heap Fetches: 0
         Index Searches: 37
         Buffers: shared hit=72 read=348
...
```
```sql
DROP INDEX date_status;
CREATE INDEX status_date ON orders (status, order_date);

EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT count(*) FROM orders WHERE status = 'cancelled' AND order_date >= '2025-01-01';
```
```text
DROP INDEX
CREATE INDEX
                                        QUERY PLAN
-------------------------------------------------------------------------------------------
 Aggregate (actual rows=1.00 loops=1)
   Buffers: shared hit=1 read=14
   ->  Index Only Scan using status_date on orders (actual rows=11682.00 loops=1)
         Index Cond: ((status = 'cancelled'::text) AND (order_date >= '2025-01-01'::date))
         Heap Fetches: 0
         Index Searches: 1
         Buffers: shared hit=1 read=14
...
```

Both indexes contain everything that is needed to count, and the table is not touched. One needs 420 pages, the other 15. The numbers can be predicted. A bit more than 40% of all orders are from 2025, so the first index has to go through some 40% of its 904 pages. The second reads only the 11,682 matching entries, and at 7 to 8 bytes each they fill about 12 pages.

A third column follows the same logic. For `customer_id = ? AND status = ? AND order_date >= ?` the range goes last, and the two equalities may stand in either order.

## Must the most selective column come first?

A popular rule says so: put the column first that has more different values. The library, customer 47461, has 134 cancelled orders. There are 3 kinds of status and 48,000 customers with orders, so by that rule the customer must lead. We build the "wrong" one first:

```sql
DROP INDEX status_date, date_customer;
CREATE INDEX status_customer ON orders (status, customer_id);

EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT count(*) FROM orders WHERE status = 'cancelled' AND customer_id = 47461;
```
```text
DROP INDEX
CREATE INDEX
                                     QUERY PLAN
------------------------------------------------------------------------------------
 Aggregate (actual rows=1.00 loops=1)
   Buffers: shared hit=1 read=3
   ->  Index Only Scan using status_customer on orders (actual rows=134.00 loops=1)
         Index Cond: ((status = 'cancelled'::text) AND (customer_id = 47461))
         Heap Fetches: 0
         Index Searches: 1
         Buffers: shared hit=1 read=3
...
```

Four pages. The index with the customer in front needs exactly as many, since for both the wanted entries are one unbroken piece of 134 entries. When all conditions are equalities, their order makes no difference to this query. What decides is the *other* queries. Somebody will also ask for all orders of a customer whatever their status, and hardly anybody for all completed orders. That speaks for the customer in front, not the number of different values.

In a program in which many shops share one table, the same reasoning puts the number of the shop first, even if there are only twenty of them. Every query names it.

## When the first column is missing

The usual advice is that an index on `(status, customer_id)` is useless for a query that names only the customer, like a telephone book for somebody who knows only the first name. Let us see:

```sql
EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT count(*) FROM orders WHERE customer_id = 1;
```
```text
                                    QUERY PLAN
----------------------------------------------------------------------------------
 Aggregate (actual rows=1.00 loops=1)
   Buffers: shared hit=13 read=5
   ->  Index Only Scan using status_customer on orders (actual rows=7.00 loops=1)
         Index Cond: (customer_id = 1)
         Heap Fetches: 0
         Index Searches: 4
         Buffers: shared hit=13 read=5
(7 rows)
```

Eighteen pages, or thirteen if one asks again and the server no longer has to look things up in its catalog. That is a little more than the four with the right index, and nothing like the whole table. The line `Index Searches: 4` explains it. The server knows that the list consists of a few large groups, one for each status. It searches for Alice among the cancelled orders, then among the completed ones, then among the open ones, and one more search finds that there are no other groups. This is called a **skip scan**. PostgreSQL can do it [since version 18](https://www.postgresql.org/docs/18/release-18.html), which is why older texts say that it cannot.

The second index at the beginning was read in this way too, but there it hardly helped. The plan said `Index Searches: 365`, one for each day of the year. At three pages each this makes 1,095 pages, and the 402,190 entries of the year fill about as many. A skip scan pays when each group is much larger than the few pages of one search. Three kinds of status in a million orders give groups of thousands of entries and more. A day has 1,100 orders on three pages, and there is nothing to skip.

If the first column has many values, the missing condition is as bad as ever:

```sql
DROP INDEX status_customer;
CREATE INDEX customer_status ON orders (customer_id, status);

EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT count(*) FROM orders WHERE status = 'cancelled';
```
```text
DROP INDEX
CREATE INDEX
                                      QUERY PLAN
--------------------------------------------------------------------------------------
 Aggregate (actual rows=1.00 loops=1)
   Buffers: shared hit=27 read=1115
   ->  Index Only Scan using customer_status on orders (actual rows=29665.00 loops=1)
         Index Cond: (status = 'cancelled'::text)
         Heap Fetches: 0
         Index Searches: 13
         Buffers: shared hit=27 read=1115
...
```

The server has read practically the whole index. That is still less than the table, because an index is smaller, but it is not a search any more.

SQLite has known the trick for longer. Its plan says `ANY` for the column that it goes through:

<!-- run: sqlite big -->
```sql
CREATE INDEX status_customer ON orders (status, customer_id);
ANALYZE;
EXPLAIN QUERY PLAN SELECT * FROM orders WHERE customer_id = 1;
```
```text
QUERY PLAN
`--SEARCH orders USING INDEX status_customer (ANY(status) AND customer_id=?)
```

It needs the `ANALYZE`, because without statistics SQLite does not know that there are only three values, and then it [never does this](https://www.sqlite.org/optoverview.html#skipscan).

## The order of the result

So far the index has helped to find rows. It can also save the sorting. The library has 4,493 orders, and its page shows the newest twenty. With an index on the customer alone:

<!-- run: postgres big -->
```sql
DROP INDEX customer_status;
CREATE INDEX orders_customer ON orders (customer_id);

EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT * FROM orders WHERE customer_id = 47461 ORDER BY order_date DESC LIMIT 20;
```
```text
DROP INDEX
CREATE INDEX
                                      QUERY PLAN
--------------------------------------------------------------------------------------
 Limit (actual rows=20.00 loops=1)
   Buffers: shared hit=3252 read=7
   ->  Sort (actual rows=20.00 loops=1)
         Sort Key: order_date DESC
         Sort Method: top-N heapsort  Memory: 27kB
         Buffers: shared hit=3252 read=7
         ->  Bitmap Heap Scan on orders (actual rows=4493.00 loops=1)
               Recheck Cond: (customer_id = 47461)
               Heap Blocks: exact=3252
               Buffers: shared hit=3252 read=7
               ->  Bitmap Index Scan on orders_customer (actual rows=4493.00 loops=1)
                     Index Cond: (customer_id = 47461)
                     Index Searches: 1
                     Buffers: shared read=7
...
```

The server has to fetch all 4,493 orders before it can know which are the newest, and then throws 4,473 of them away. With the date as the second column:

```sql
CREATE INDEX customer_date ON orders (customer_id, order_date);

EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT * FROM orders WHERE customer_id = 47461 ORDER BY order_date DESC LIMIT 20;
```
```text
CREATE INDEX
                                     QUERY PLAN
-------------------------------------------------------------------------------------
 Limit (actual rows=20.00 loops=1)
   Buffers: shared hit=16 read=3
   ->  Index Scan Backward using customer_date on orders (actual rows=20.00 loops=1)
         Index Cond: (customer_id = 47461)
         Index Searches: 1
         Buffers: shared hit=16 read=3
...
```

19 pages instead of 3,259. The entries of the customer are already sorted by date. The server starts at the last one, walks backwards, and stops after twenty. The larger a customer's history grows, the more this saves, since twenty orders remain twenty orders.

![Pages read with the better and the worse index for four questions of the bookshop, on a logarithmic scale](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/05_storage_and_indexing/07_composite_indexes_and_column_order_pages.svg)

The index was built in ascending order and read in descending order, so there is no need for a second one with `DESC`. A direction has to be declared only if the query mixes them. A list with the newest day first and the customers of each day in ascending order cannot be read out of `(order_date, customer_id)` in either direction. For that there is

```sql
CREATE INDEX date_desc_customer ON orders (order_date DESC, customer_id);
```

As before, this works only behind equalities. With `WHERE customer_id IN (1, 2)` or a range of customers the dates are sorted within each customer but not overall, and the server has to sort again.

## One index with two columns or two with one?

If there are separate indexes on the customer and on the date, the server can use both. It collects the addresses from each, and visits only the pages that are in both collections:

```sql
DROP INDEX customer_date, date_desc_customer;
CREATE INDEX orders_date ON orders (order_date);

EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT * FROM orders WHERE customer_id = 47461 AND order_date >= '2025-12-01';
```
```text
DROP INDEX
CREATE INDEX
                                   QUERY PLAN
--------------------------------------------------------------------------------
 Bitmap Heap Scan on orders (actual rows=245.00 loops=1)
   Recheck Cond: ((customer_id = 47461) AND (order_date >= '2025-12-01'::date))
   Heap Blocks: exact=177
   Buffers: shared hit=186 read=48
   ->  BitmapAnd (actual rows=0.00 loops=1)
         Buffers: shared hit=9 read=48
         ->  Bitmap Index Scan on orders_customer (actual rows=4493.00 loops=1)
               Index Cond: (customer_id = 47461)
               Index Searches: 1
               Buffers: shared hit=7
         ->  Bitmap Index Scan on orders_date (actual rows=54980.00 loops=1)
               Index Cond: (order_date >= '2025-12-01'::date)
               Index Searches: 1
               Buffers: shared hit=2 read=48
...
```

That is 234 pages for 245 orders, of which 177 are the rows themselves. The composite index would have needed three pages of index instead of 57. Combining works, and it is more flexible, since each of the two indexes also serves queries of its own. But the server had to go through 59,473 entries for 245 results, and the order of the dates is lost on the way, so that "the newest twenty" would again need a sort.

The usual course is therefore a composite index for the few queries that run all the time, and single ones for the many that are asked now and then. When you have `(customer_id, order_date)`, a separate index on `customer_id` is nearly always superfluous, because the longer list is sorted by customer too. There is a price, though:

```sql
CREATE INDEX customer_date ON orders (customer_id, order_date);
SELECT relname, pg_size_pretty(pg_relation_size(oid)) AS size
FROM pg_class WHERE relname IN ('orders_customer', 'orders_date', 'customer_date') ORDER BY relname;
```
```text
CREATE INDEX
     relname     |  size
-----------------+---------
 customer_date   | 21 MB
 orders_customer | 7776 kB
 orders_date     | 7104 kB
(3 rows)
```

The single columns repeat their values, and PostgreSQL stores a repeated value once. The pair of customer and date is nearly always unique, and the index is almost three times as large. It is as large as both of the others and half as much again. Every further column makes it wider, and the columns behind a range do not even help to search. PostgreSQL's documentation [advises](https://www.postgresql.org/docs/18/indexes-multicolumn.html) against more than three except for very uniform workloads.

## Uniqueness over two columns

The primary key of `order_items` is `(order_id, line_number)`. As a rule, "no order has two lines with the same number", the order of the two is irrelevant. As an index it matters as much as anywhere else. The lines of one order are found at once, while the question "who has bought product 20?" gets no help from it at all, and needs an index that begins with `product_id`. When you declare a key over two columns, put the one first that your queries know.

## Finding the order

Take the query, not the table, and write down three things: the columns that are compared with `=`, the column by which the result is sorted, and the columns with a range. Put them into the index in this sequence. If sorting and range concern the same column, as in "Alice's orders of 2025, newest first", everything fits. If they concern different columns, you can have only one of the two, and `LIMIT` usually speaks for the sorting. Then look at the other frequent queries, and let them decide between orders that are equally good for the first. Finally measure with real data, and not only with Alice. An index that is right for a customer with seven orders and one with four thousand is a good index.

The rule stops where there is no list to be sorted. Two ranges at once, such as "between these two dates and between these two prices", leave one of them unused in any order. And the columns that a query only returns, without searching for them, belong into an index for a different reason, which is explained in the note on [covering indexes](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/08_covering_partial_and_expression_indexes.md).

## Questions

<details>
<summary>1. For the query <code>WHERE product_id = 20 AND quantity >= 3 ORDER BY order_id DESC LIMIT 10</code> on <code>order_items</code>: which two indexes could you try, and what does each of them save?</summary>

`(product_id, order_id)` delivers the lines of the product in the wanted order, and the server reads backwards and drops those with fewer than three copies until it has ten. `(product_id, quantity)` finds exactly the lines with three or more, but then has to fetch and sort all of them. If one line in ten has three or more, the first reads about a hundred entries, and the second reads a tenth of all lines of the product. For a book that sells well the first wins.

</details>

<details>
<summary>2. The table of a chain has the columns <code>shop_id</code> (20 shops), <code>order_date</code> and <code>status</code>. Every query names one shop and a range of dates, some also a status. Which index?</summary>

`(shop_id, order_date)`. If the status is part of many queries, `(shop_id, status, order_date)` is better for these, and in PostgreSQL 18 the others can still use it: they skip through the few kinds of status and search the dates in each. In an older version, or with a status that has hundreds of values, the shorter index is the safe choice.

</details>

<details>
<summary>3. How large would the skip scan at the beginning have to be, that is how many orders per day, before it saved nine tenths of the pages?</summary>

One search costs about three pages per day. It saves nine tenths if a day fills thirty pages. The index has 1,000,000 entries on about 2,700 pages, so 370 per page, and thirty pages are 11,000 orders a day, ten times what the bookshop has.

</details>

<details>
<summary>4. A colleague wants <code>(customer_id, order_date)</code> and also <code>(customer_id, order_date DESC)</code>, since the shop shows old and new orders first in different places. What do you answer?</summary>

One is enough, because the server reads an index in both directions. The two differ only in a query that sorts by customer *and* date, for example all customers in ascending order and for each of them the newest order first. If that query exists, keep the one with `DESC` and drop the other: with one customer fixed it does everything that the first does.

</details>
