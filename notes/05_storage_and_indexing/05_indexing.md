# Database Indexing

Alice opens the page "my orders". The bookshop has taken a million orders in three years, and seven of them are hers. How much does the database have to read to find seven rows in a million?

It depends on whether somebody has prepared for the question. This note measures both cases, explains what an index is, and then turns to the less obvious half of the subject: why an index that is perfect for Alice is worthless for another query on the same column, and how to see that in advance.

## Seven rows in a million

The tables here are the large version of the bookshop: 50,000 customers, 500 products and 1,000,000 orders. PostgreSQL stores a table in pages of 8 kB, and `EXPLAIN (ANALYZE, BUFFERS)` runs a query and reports how many of them it has touched. We count pages and not milliseconds, because the count is the same on every computer.

<!-- run: postgres big -->
```sql
EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT * FROM orders WHERE customer_id = 1;
```
```text
                          QUERY PLAN
--------------------------------------------------------------
 Gather (actual rows=7.00 loops=1)
   Workers Planned: 2
   Workers Launched: 2
   Buffers: shared hit=6384
   ->  Parallel Seq Scan on orders (actual rows=2.33 loops=3)
         Filter: (customer_id = 1)
         Rows Removed by Filter: 333331
         Buffers: shared hit=6384
...
```

`Seq Scan` means that the server has read the table from beginning to end, with three processes sharing the work. The line `Buffers` at the top is the price: 6,384 pages, or 50 MB, for seven rows. "Hit" says that the pages were already in the memory of the server (the table was loaded into it before this note began); "read" would mean that they had to be fetched from the operating system. Either way each page had to be looked through, and 999,993 rows were thrown away. (The dots at the end stand for some lines about the planning, which we do not need.)

Now the same query with an index:

```sql
CREATE INDEX orders_customer ON orders (customer_id);

EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT * FROM orders WHERE customer_id = 1;
```
```text
CREATE INDEX
                              QUERY PLAN
-----------------------------------------------------------------------
 Bitmap Heap Scan on orders (actual rows=7.00 loops=1)
   Recheck Cond: (customer_id = 1)
   Heap Blocks: exact=7
   Buffers: shared hit=7 read=3
   ->  Bitmap Index Scan on orders_customer (actual rows=7.00 loops=1)
         Index Cond: (customer_id = 1)
         Index Searches: 1
         Buffers: shared read=3
...
```

Ten pages instead of 6,384: three of the index and seven of the table. The query has not changed. That is the pleasant thing about indexes. They can be added years after the program was written, and the database decides by itself when to use them.

## What is in an index?

An index is a sorted copy of one or more columns, and next to each value stands the address of the row. For the first two customers it contains this:

```sql
SELECT customer_id, ctid FROM orders WHERE customer_id <= 2 ORDER BY customer_id, ctid;
```
```text
 customer_id |    ctid
-------------+------------
           1 | (778,103)
           1 | (803,51)
           1 | (1003,44)
           1 | (2599,131)
           1 | (3069,152)
           1 | (3862,98)
           1 | (4903,132)
           2 | (2353,58)
           2 | (2416,92)
           2 | (3215,52)
           2 | (4058,11)
           2 | (4464,153)
           2 | (4798,151)
           2 | (5530,10)
           2 | (5984,4)
           2 | (6003,53)
(16 rows)
```

The address `(778,103)` says page 778, row 103 on that page. In a sorted list all entries of a customer stand together, so it is enough to find the first one and read on until the number changes. In the table itself the rows stand in the order in which the orders arrived, and Alice's seven orders are spread over three years.

How does one find the first entry without reading the list? With a second list that says which page of the first one begins with which value, and a third one for the second. This is the **B-tree**, and its height is easy to calculate. An entry for a whole number needs 16 bytes, plus 4 bytes for its place in the page. Of the 8,192 bytes of a page 8,152 are free for entries, and PostgreSQL fills them to 90% when it builds an index, so that

$$
\frac{0.9\cdot 8152}{20}\approx 367
$$

entries fit into one page. A million different values fill about 2,730 pages. The level above needs one entry for each of these pages. Upper pages are filled only to 70%, with 285 entries, which makes 10 pages, and one more page is enough for the entries of those 10. So any of a million values is found with three pages, one per level. With a billion orders there would be 2.7 million pages at the bottom, about 9,600 above them, then 34, then one: four levels. A thousand times more data costs one more page.

What the pages look like inside, and what happens when a new entry finds its page full, is the subject of the note on [B-trees and page splits](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/06_btree_internals_and_page_splits.md).

## Finding is cheap, fetching is not

The three pages for the search are the same for everybody. The rest of the bill is for the pages of the table on which the rows lie, and there customers differ. Number 47461 is probably a library, with more orders than anybody else:

```sql
EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT * FROM orders WHERE customer_id = 47461;
```
```text
                                QUERY PLAN
--------------------------------------------------------------------------
 Bitmap Heap Scan on orders (actual rows=4493.00 loops=1)
   Recheck Cond: (customer_id = 47461)
   Heap Blocks: exact=3252
   Buffers: shared hit=3253 read=6
   ->  Bitmap Index Scan on orders_customer (actual rows=4493.00 loops=1)
         Index Cond: (customer_id = 47461)
         Index Searches: 1
         Buffers: shared hit=1 read=6
(8 rows)
```

The library has 4,493 orders. That is less than half a percent of the table, and yet the server had to read 3,252 of its 6,384 pages, more than half. The reason is the scattering. A page of the table holds 157 orders of 157 mostly different customers, and it has to be read as a whole even if only one of them is wanted.

This can be calculated. Let the table have $N$ pages, and let $r$ matching rows be thrown onto them at random. One given page is missed by one row with the probability $1-1/N$, and by all of them with $(1-1/N)^r\approx e^{-r/N}$. So the number of pages with at least one matching row is about

$$
N\left(1-e^{-r/N}\right) .
$$

For Alice $r=7$ is tiny against $N=6384$, and the formula gives 7: each row costs one page. For the library it gives $6384\cdot(1-e^{-4493/6384})=3226$, close to the 3,252 that were read. At three rows per page of the table, $r=3N$ or 1.9% of all orders, 95% of the pages are needed. From there on the index can hardly save anything.

![Position of the matching rows in the table for five conditions: Alice's seven orders, December 2025, the open orders, customer 47461 and the cancelled orders](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/05_storage_and_indexing/05_indexing_places.svg)

Notice what does not occur in the formula: the size of the table in rows. You may have heard rules like "an index pays below 5% of the rows". The better question is how many matching rows there are *per page*. With large rows, five to a page, 1.9% of the table would be one matching row in ten pages, and the index would still save nine tenths of the reading.

## Two ways to use the same index

Between the index and the table the last two plans had a step in the middle. A **bitmap scan** first collects all addresses from the index, sorts them by page, and then visits each page of the table once. A plain **index scan** fetches row after row in the order of the index. If the orders of many customers are wanted, it comes back to the same page again and again. The program [`break_even.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/05_storage_and_indexing/break_even.py) asks for the orders of the customers 1 to $k$, forces the planner to do it in both ways, and also notes what the planner would have done by itself:

```console
$ python -m break_even customer_id
     k      rows  index scan  bitmap scan  formula   planner takes
     1         7          10            7        7   bitmap scan
     3        22          25           22       22   bitmap scan
    10       446         433          422      431   bitmap scan
    40       852         839          789      798   bitmap scan
   100     1,551       1,538        1,364    1,377   bitmap scan
   300     5,949       5,911        3,892    3,870   bitmap scan
  1000    19,334      19,244        6,082    6,075   bitmap scan
  5000   101,560     100,348        6,370    6,384   bitmap scan
 10000   201,445     199,053        6,370    6,384   bitmap scan
 25000   491,509     486,727        6,370    6,384   bitmap scan
 50000 1,000,000     987,046        6,370    6,384   whole table
The planner reads the whole table from k = 25,881 on (509,948 rows).
Without bitmap scans it does so from k = 372 on (7,141 rows).
```

Read the column "index scan" first. It costs about one page per row, so it passes the 6,384 pages of the whole table somewhere near $r=N$, at 0.6% of the rows. For all rows it would touch 987,046 pages, 155 times as many as the table has. The bitmap scan cannot get worse than the table, and it follows the formula closely all the way. (It stops at 6,370, because 14 pages of the table happen to be empty.)

The last column is a surprise, though. With 20,000 rows the bitmap scan already reads 95% of the table, but the planner keeps using it until half of all orders are wanted. The planner adds up more than pages. By its [default settings](https://www.postgresql.org/docs/18/runtime-config-query.html) a page that is read in sequence costs 1, a page somewhere else 4, and handling a row 0.01 plus 0.0025 for checking the condition. Reading the whole table costs

$$
6384\cdot 1+1{,}000{,}000\cdot 0.0125=18{,}884 ,
$$

and two thirds of this is the work on a million rows. The bitmap scan reads the same pages in the same order, so they cost it no more, but it looks only at the rows that match. In return it has to work through their entries in the index, which costs roughly as much per row as looking at the row itself. When half of the rows match, the two bills are equal. So the planner's change of mind at 509,948 rows is not the point at which the index becomes useful, but the one at which it begins to do harm. Between 2% and 50% it does neither. (The 4 is a compromise. Where nearly all pages are found in memory, the documentation suggests lowering `random_page_cost`, and then the planner stays with its indexes longer.)

![Pages read against the number of matching rows: the index scan on scattered rows crosses the size of the table at 0.6% of the rows, the bitmap scan levels off there, and on the sorted column the index pays almost to the end](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/05_storage_and_indexing/05_indexing_break_even.svg)

Not every database has bitmap scans. Without them an index scan on many scattered rows is a real danger, and the switch to the whole table has to come early. The last line of the output shows it: with bitmap scans switched off, PostgreSQL gives up the index at 7,141 rows, 0.7% of the table.

## Neighbors in the table

Everything so far was about rows that are scattered at random. Orders are written down as they arrive, so the orders of one day stand next to each other in the table. The formula for such rows is simpler: at 157 per page, $r$ rows lie on $r/157$ pages.

```sql
CREATE INDEX orders_date ON orders (order_date);
```

```console
$ python -m break_even order_date
     k      rows  index scan  bitmap scan  formula   planner takes
     1       561           7            4        4   index scan
    10     5,795          44           37       37   index scan
   100    59,863         437          382      382   index scan
   300   195,239       1,418        1,244    1,246   index scan
   600   457,145       3,317        2,912    2,918   index scan
   800   664,670       4,821        4,234    4,243   index scan
   900   766,235       5,557        4,881    4,892   whole table
  1000   872,645       6,330        5,559    5,571   whole table
  1096 1,000,000       7,253        6,370    6,384   whole table
The planner reads the whole table from k = 818 on (682,522 rows).
Without bitmap scans it does so from k = 818 on (682,522 rows).
```

The 59,863 orders of the first hundred days cost 437 pages, index included. The same number of rows scattered would have cost the whole table. On this column the index saves pages up to about 88% of the rows, and the planner uses it for more than two thirds of the table. It is the same kind of index on the same table. The only difference is that here the order of the index is also the order of the rows.

PostgreSQL measures this agreement for every column when it runs `ANALYZE`, as a correlation between -1 and 1:

```sql
SELECT attname, n_distinct, correlation FROM pg_stats WHERE tablename = 'orders' ORDER BY attname;
```
```text
   attname   | n_distinct | correlation
-------------+------------+--------------
 customer_id |      47957 | 0.0006691706
 order_date  |       1096 |            1
 order_id    |         -1 |            1
 status      |          3 |    0.9434636
(4 rows)
```

With 0.0007 for the customers and 1 for the date, the planner knows which of the two formulas applies. But look at the status: 0.94, almost sorted? An index on it shows what this number is worth.

```sql
CREATE INDEX orders_status ON orders (status);

EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY OFF)
SELECT * FROM orders WHERE status = 'open';
```
```text
CREATE INDEX
                                                    QUERY PLAN
-------------------------------------------------------------------------------------------------------------------
 Index Scan using orders_status on orders  (cost=0.42..3208.26 rows=14966 width=21) (actual rows=14966.00 loops=1)
   Index Cond: ((status)::text = 'open'::text)
   Index Searches: 1
   Buffers: shared hit=722 read=15
...
```
```sql
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY OFF)
SELECT * FROM orders WHERE status = 'cancelled';
```
```text
                                                    QUERY PLAN
-------------------------------------------------------------------------------------------------------------------
 Index Scan using orders_status on orders  (cost=0.42..3601.16 rows=29665 width=21) (actual rows=29665.00 loops=1)
   Index Cond: ((status)::text = 'cancelled'::text)
   Index Searches: 1
   Buffers: shared hit=6286 read=27
(4 rows)
```

The open orders are nearly all from the last days, and 1.5% of the rows lie on a ninth of the pages. Cancelled orders happen at any time. With 157 orders on a page and 3% cancelled, the chance that a page has none is only $0.97^{157}=0.008$, and so 3% of the rows need 98% of the pages. The planner does not see the difference. It has one correlation for the whole column, which comes out high because 95.5% of all orders have the same status, "completed". For the cancelled orders it expects a cost of 3,601, less than a fifth of the 18,884 for the whole table, and it is wrong. No harm is done here, since the index reads about as many pages as the table has. But it is a reason to look at the pages in `EXPLAIN (ANALYZE, BUFFERS)` and not only at the estimates.

## What an index costs

An index is a copy, and a copy takes space and has to be kept up to date.

```sql
SELECT relname, relpages, pg_size_pretty(pg_relation_size(oid)) AS size
FROM pg_class WHERE relname LIKE 'orders%' ORDER BY relpages DESC;
```
```text
     relname     | relpages |  size
-----------------+----------+---------
 orders          |     6384 | 50 MB
 orders_pkey     |     2745 | 21 MB
 orders_customer |      972 | 7776 kB
 orders_date     |      888 | 7104 kB
 orders_status   |      863 | 6904 kB
(5 rows)
```

The index of the primary key takes 21 MB, for a table of 50 MB. The other three are a third of that, although they have as many rows to point at. PostgreSQL stores a value that occurs many times only once and puts a list of addresses behind it, which leaves 7 or 8 bytes per row. Together the four indexes take 43 MB.

Every new order has to be entered into all of them, and so does every changed one if the row has to move. How much an insert pays for each further index is measured in the note on [choosing indexes for a workload](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/02_indexing_strategies.md). It is the reason not to index every column just in case. The index on the status is a good candidate for removal: it helps to find open orders and nothing else, and for that purpose there is a way to build it a twentieth of the size.

## Where to read on

Some indexes are there without anybody asking. A primary key and a `UNIQUE` constraint are enforced through an index, in PostgreSQL as in most systems. A foreign key is not: `orders.customer_id` refers to a customer, and still we had to create its index ourselves. MySQL creates one. What follows from this for the design of tables is told in [indexes in the design](https://github.com/djeada/Databases-Notes/blob/main/notes/02_database_design/04_indexing_strategies.md).

The next step is usually an index on [two or more columns](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/07_composite_indexes_and_column_order.md), where their order decides. Then come indexes that contain the answer itself, or only some of the rows, or a [calculated value](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/08_covering_partial_and_expression_indexes.md). A B-tree can only do what a sorted list can do: find a value, find a range, and deliver in order. For words in a text, overlapping periods or distances there are [other structures](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/10_specialized_index_structures.md). And after some years somebody has to ask [which indexes are still needed](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/11_index_maintenance_bloat_and_online_operations.md).

In MySQL and SQL Server the table itself is usually stored in the order of the primary key, as the lowest level of a B-tree. That changes the bill for fetching rows, and it is explained in the note on [clustered indexes and heap tables](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/09_clustered_indexes_heap_tables_and_row_locality.md).

## Questions

<details>
<summary>1. A table of photos has 1,000,000 rows and only 4 rows per page. A query matches 20,000 rows that are scattered at random. How many pages does a bitmap scan read, and what share of the table is that?</summary>

The table has $N=250{,}000$ pages. With $r=20{,}000$ the formula gives $250{,}000\cdot(1-e^{-0.08})=19{,}221$ pages, 7.7% of the table. In the table of orders the same 2% of the rows needed 95% of the pages. The index pays here because the rows are large.

</details>

<details>
<summary>2. The shop wants the ten newest orders of all customers. Which of the indexes of this note helps, and how many pages will be read, roughly?</summary>

The one on `order_date`, read backwards from its end. The three pages of the search lead to the largest value, the next entries stand beside it, and the ten rows lie next to each other at the end of the table. So about five pages. Without the index the server has to read all orders and keep the best ten, 6,384 pages.

</details>

<details>
<summary>3. Somebody sorts the table once by customer (in PostgreSQL with <code>CLUSTER orders USING orders_customer</code>). What happens to the bills of the library and of a query for one week?</summary>

The 4,493 orders of the library then stand side by side on about 29 pages instead of 3,252. The orders of a week are now scattered, and a query for them pays for it: 8,000 orders reach $6384\cdot(1-e^{-8000/6384})=4561$ pages instead of 51. A table can be sorted in one way only. And PostgreSQL does not keep the order, new orders go on being written at the end or into gaps.

</details>

<details>
<summary>4. After the index on <code>customer_id</code> has been created, a query for Alice's orders without <code>ORDER BY</code> returns them sorted by date. May the program rely on that?</summary>

No. The rows come in the order of the plan. Here the bitmap scan visits the pages in the order of the table, and there the orders stand by date. A parallel scan of the whole table, a different index or an update that moves a row changes the order without any warning. Only `ORDER BY` promises something, and if an index already delivers the rows in that order, it costs nothing.

</details>
