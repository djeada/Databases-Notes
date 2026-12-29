# Specialized Index Structures: Hash, GIN, GiST, BRIN, and Bitmaps

Which orders contained both *Database Basics* and *SQL Practice*? Which reading rooms are taken on 14 March between 18 and 20 o'clock? What was the name of the customer, something with "zoe kowal"? The bookshop asks all three questions, and no ordinary index helps with any of them.

A B-tree is a sorted list, so it can answer what a sorted list can: equal, smaller, greater, between, and in order. "Contains", "overlaps" and "somewhere in the middle" are not positions in a sorted list. For them there are other structures. The way to choose one is to look at the operator in the query, not at the type of the column. This note tries out the ones that PostgreSQL has, measures what they cost and save, and says which of them exist elsewhere.

## Many values in one row: GIN

Suppose the shop keeps the products of each order together in one array, one row per order:

<!-- run: postgres big varies: /hit=\d{4} read=\d{4}/ -->
```sql
CREATE TABLE baskets AS
SELECT order_id, array_agg(product_id ORDER BY line_number) AS products
FROM order_items GROUP BY order_id ORDER BY order_id;
VACUUM ANALYZE baskets;

SELECT * FROM baskets LIMIT 3;
EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT order_id FROM baskets WHERE products @> '{10, 20}';
```
```text
SELECT 1000000
VACUUM
 order_id |         products
----------+--------------------------
        1 | {480,1090,260,3040,3980}
        2 | {4900,3550}
        3 | {980,4840}
(3 rows)

                          QUERY PLAN
---------------------------------------------------------------
 Gather (actual rows=5.00 loops=1)
   Workers Planned: 2
   Workers Launched: 2
   Buffers: shared hit=2565 read=5697
   ->  Parallel Seq Scan on baskets (actual rows=1.67 loops=3)
         Filter: (products @> '{10,20}'::integer[])
         Rows Removed by Filter: 333332
         Buffers: shared hit=2565 read=5697
(8 rows)
```

The operator `@>` means "contains". Five baskets of a million contain both books, and 8,262 pages were read to find them. A B-tree on `products` would sort the arrays by their first element, and 10 and 20 can stand anywhere.

What helps is the index at the end of a textbook. It does not list the pages with their words, but the words, and for each word its pages. Such an index is called **inverted**, and PostgreSQL's version is **GIN**:

```sql
CREATE INDEX baskets_products ON baskets USING gin (products);

EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT order_id FROM baskets WHERE products @> '{10, 20}';
```
```text
CREATE INDEX
                               QUERY PLAN
------------------------------------------------------------------------
 Bitmap Heap Scan on baskets (actual rows=5.00 loops=1)
   Recheck Cond: (products @> '{10,20}'::integer[])
   Heap Blocks: exact=5
   Buffers: shared hit=10 read=4
   ->  Bitmap Index Scan on baskets_products (actual rows=5.00 loops=1)
         Index Cond: (products @> '{10,20}'::integer[])
         Index Searches: 1
         Buffers: shared hit=9
...
```

The index has 500 entries, one for each product, and behind each a sorted list of the rows in which it occurs. The server takes the 1,017 rows of product 10 and the 9,287 rows of product 20 and keeps those that are in both lists. That took nine pages of the index, and five more for the five rows.

It is also surprisingly small. The baskets hold 1,820,490 products altogether, and in each list the addresses are sorted, so it is enough to store the small distances between them:

```sql
CREATE INDEX items_product_order ON order_items (product_id, order_id);
SELECT relname, pg_size_pretty(pg_relation_size(oid)) AS size, pg_relation_size(oid) / 1820490.0 AS bytes_per_entry
FROM pg_class WHERE relname IN ('baskets_products', 'items_product_order');
```
```text
CREATE INDEX
       relname       |  size   |   bytes_per_entry
---------------------+---------+---------------------
 baskets_products    | 4912 kB |  2.7629308592741515
 items_product_order | 39 MB   | 22.4769375278084472
(2 rows)
```

Less than 3 bytes per product and order, where a B-tree over the same pairs needs 22.

The price is paid when a row is written. One new basket with five products changes five lists in five different places, and a text with 300 different words changes 300. PostgreSQL therefore collects new entries in an unsorted list first and sorts them in later, when vacuum comes by or the list has grown to 4 MB:

```sql
INSERT INTO baskets SELECT order_id + 1000000, products FROM baskets WHERE order_id <= 1000;

EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT order_id FROM baskets WHERE products @> '{10, 20}';
```
```text
INSERT 0 1000
                               QUERY PLAN
------------------------------------------------------------------------
 Bitmap Heap Scan on baskets (actual rows=5.00 loops=1)
   Recheck Cond: (products @> '{10,20}'::integer[])
   Heap Blocks: exact=5
   Buffers: shared hit=19
   ->  Bitmap Index Scan on baskets_products (actual rows=5.00 loops=1)
         Index Cond: (products @> '{10,20}'::integer[])
         Index Searches: 1
         Buffers: shared hit=14
...
```

The index part has gone from nine pages to fourteen, because every search now reads the five waiting pages from beginning to end. With the default limit there could be 500 of them. If a GIN index is sometimes fast and sometimes slow without a visible reason, this list is the first suspect. `WITH (fastupdate = off)` abolishes it and makes [every insert pay at once](https://www.postgresql.org/docs/18/gin.html).

The same structure answers questions about JSON documents ("contains this key with this value") and, as we shall see now, about text. For a single field, such as the country in an address, an ordinary [index on the expression](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/08_covering_partial_and_expression_indexes.md) is smaller and also knows an order.

## Pieces of text

A customer is on the telephone, and all that was understood is "zoe kowal". `LIKE 'zoe kowal%'` looks for the beginning of a string, and with a suitable collation a B-tree can do that. For a pattern that begins with `%` it cannot, no more than a dictionary helps to find all words with "owa" in them.

The extension `pg_trgm` cuts every string into pieces of three characters and puts these into a GIN index:

```sql
CREATE EXTENSION pg_trgm;
SELECT show_trgm('Kowal');
CREATE INDEX customers_name_pieces ON customers USING gin (name gin_trgm_ops);

EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT * FROM customers WHERE name ILIKE '%zoe kowal%';
```
```text
CREATE EXTENSION
            show_trgm
---------------------------------
 {"  k"," ko","al ",kow,owa,wal}
(1 row)

CREATE INDEX
                                  QUERY PLAN
------------------------------------------------------------------------------
 Bitmap Heap Scan on customers (actual rows=25.00 loops=1)
   Recheck Cond: ((name)::text ~~* '%zoe kowal%'::text)
   Heap Blocks: exact=25
   Buffers: shared hit=42
   ->  Bitmap Index Scan on customers_name_pieces (actual rows=25.00 loops=1)
         Index Cond: ((name)::text ~~* '%zoe kowal%'::text)
         Index Searches: 1
         Buffers: shared hit=17
...
```

A name that matches must contain all pieces of the pattern, so the server keeps only the rows that are in the lists of all of them, as it did with the products. Then it looks at the 25 rows, because the pieces could also occur in the wrong order. A pattern with fewer than three letters in a row has no pieces to look for, and the index is no help.

**Full-text search** cuts differently, into words, and it knows a language:

```sql
SELECT product_id, title, to_tsvector('english', title) AS words
FROM products WHERE to_tsvector('english', title) @@ to_tsquery('english', 'beginner & cooking & basic');
```
```text
 product_id |            title             |             words
------------+------------------------------+-------------------------------
       1060 | Cooking Basics for Beginners | 'basic':2 'beginn':4 'cook':1
(1 row)
```

"Basics" and "Beginners" have been reduced to their stems, "for" has been dropped as too common, and the query was treated in the same way. That is why it finds "Basics" although it says "basic". An index on `to_tsvector('english', title)` with `USING gin` stores these stems. For our 500 titles it is not worth the trouble, because the whole table has five pages. For product descriptions or reviews it is the difference between reading everything and reading some lists.

Pieces find parts of words, but they do not know that "books" and "book" belong together. When results must be ranked, forgive typing errors and appear while the customer is still typing, a [search engine](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/12_elasticsearch_and_opensearch.md) does more, at the cost of a second system that has to be kept in step. SQLite offers full-text search as a [separate kind of table](https://www.sqlite.org/fts5.html) that you fill yourself, and MySQL has `FULLTEXT` indexes.

## Overlap and distance: GiST

The shop lets 20 reading rooms for two hours at a time. The table `room_bookings`, prepared for this note, holds the 131,520 bookings of three years, each with a period in the column `during`. Which ones overlap the evening of 14 March 2024?

Two periods overlap if each begins before the other one ends. With a B-tree that contains both ends one can write exactly this:

```sql
CREATE INDEX bookings_bounds ON room_bookings (lower(during), upper(during));
ANALYZE room_bookings;

EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT * FROM room_bookings
WHERE lower(during) < '2024-03-14 20:00' AND upper(during) > '2024-03-14 18:00';
```
```text
CREATE INDEX
ANALYZE
                                                                             QUERY PLAN
---------------------------------------------------------------------------------------------------------------------------------------------------------------------
 Bitmap Heap Scan on room_bookings (actual rows=40.00 loops=1)
   Recheck Cond: ((lower(during) < '2024-03-14 20:00:00'::timestamp without time zone) AND (upper(during) > '2024-03-14 18:00:00'::timestamp without time zone))
   Heap Blocks: exact=1
   Buffers: shared hit=10 read=54
   ->  Bitmap Index Scan on bookings_bounds (actual rows=40.00 loops=1)
         Index Cond: ((lower(during) < '2024-03-14 20:00:00'::timestamp without time zone) AND (upper(during) > '2024-03-14 18:00:00'::timestamp without time zone))
         Index Searches: 1
         Buffers: shared hit=9 read=54
...
```

The table itself gave only one page, but 63 pages of the index were read. The first condition is true for everything that began before that evening, 52,680 bookings. The second is a range as well, and behind a range the [second column is not sorted any more](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/07_composite_indexes_and_column_order.md), so the server has to check it entry by entry. Each half of the condition is weak, and only both together are strong. And it gets worse from year to year, because the past grows.

**GiST** is a tree of another kind. Every entry of an upper page is a period that encloses everything below it, and a search goes down only where this period overlaps the wanted one:

```sql
CREATE INDEX bookings_during ON room_bookings USING gist (during);

EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT * FROM room_bookings WHERE during && '[2024-03-14 18:00, 2024-03-14 20:00)';
```
```text
CREATE INDEX
                                        QUERY PLAN
------------------------------------------------------------------------------------------
 Bitmap Heap Scan on room_bookings (actual rows=40.00 loops=1)
   Recheck Cond: (during && '["2024-03-14 18:00:00","2024-03-14 20:00:00")'::tsrange)
   Heap Blocks: exact=1
   Buffers: shared hit=1 read=4
   ->  Bitmap Index Scan on bookings_during (actual rows=40.00 loops=1)
         Index Cond: (during && '["2024-03-14 18:00:00","2024-03-14 20:00:00")'::tsrange)
         Index Searches: 1
         Buffers: shared read=4
...
```

The same 40 bookings, two for each room, with four pages of the index instead of 63, and the past does not matter any more. This is also the index behind the constraint that [forbids two bookings of one room at the same time](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/04_double_booking_problem.md).

With rectangles instead of periods one has a map. A search for a region follows the rectangles that touch it, and even [the nearest three](https://www.postgresql.org/docs/18/indexes-types.html) of something can be found with `ORDER BY location <-> point '(3,4)' LIMIT 3`. Two B-trees on longitude and latitude cannot do that, for the same reason as above: each gives a strip across the whole map. For complicated shapes the rectangle around the shape is only the first sieve, and an exact test follows for the few candidates. The extension PostGIS builds on GiST, and SQLite has an [R*Tree](https://www.sqlite.org/rtree.html) for the same purpose. A relative called SP-GiST divides the space into parts that do not overlap, which suits points and prefixes such as telephone numbers.

## Where it cannot be: BRIN

The structures so far store something for every row. The **BRIN**, a block range index, stores something for every 128 pages, by default the smallest and the largest value in them.

```sql
CREATE INDEX date_btree ON orders (order_date);
CREATE INDEX date_brin ON orders USING brin (order_date);
CREATE INDEX customer_brin ON orders USING brin (customer_id);

SELECT relname, relpages, pg_size_pretty(pg_relation_size(oid)) AS size
FROM pg_class WHERE relname IN ('date_btree', 'date_brin', 'customer_brin') ORDER BY relname;
```
```text
CREATE INDEX
CREATE INDEX
CREATE INDEX
    relname    | relpages |  size
---------------+----------+---------
 customer_brin |        3 | 24 kB
 date_brin     |        3 | 24 kB
 date_btree    |      888 | 7104 kB
(3 rows)
```

24 kB instead of 7 MB. The table has 6,384 pages, so the index holds 50 pairs of dates. We can look at the first ones:

```sql
CREATE EXTENSION pageinspect;
SELECT d.blknum AS first_page, d.value AS dates, c.value AS customers
FROM brin_page_items(get_raw_page('date_brin', 2), 'date_brin') AS d
JOIN brin_page_items(get_raw_page('customer_brin', 2), 'customer_brin') AS c USING (blknum)
ORDER BY d.blknum LIMIT 3;
```
```text
CREATE EXTENSION
 first_page |           dates            |  customers
------------+----------------------------+--------------
          0 | {2023-01-01 .. 2023-02-04} | {4 .. 50000}
        128 | {2023-02-04 .. 2023-03-10} | {4 .. 49995}
        256 | {2023-03-10 .. 2023-04-11} | {4 .. 49998}
(3 rows)
```

A BRIN does not say where a row is, but where it cannot be. An order of 1 June 2025 cannot be in the first 128 pages, which end with 4 February 2023, so they are skipped. For the customers every range contains nearly the smallest and nearly the largest number, and nothing can be ruled out.

![Smallest and largest value of each range of 128 pages. For the date the 50 ranges form a staircase, and a single day meets one of them. For the customer every range goes from about 0 to 50,000, and every customer meets all of them](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/05_storage_and_indexing/10_specialized_index_structures_brin.svg)

So a BRIN makes sense only where the values follow the order of the rows in the table, as with dates in a table that only grows. Then it is very good value:

```sql
DROP INDEX date_btree;
EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT * FROM orders WHERE order_date = '2025-06-01';
```
```text
DROP INDEX
                             QUERY PLAN
--------------------------------------------------------------------
 Bitmap Heap Scan on orders (actual rows=1084.00 loops=1)
   Recheck Cond: (order_date = '2025-06-01'::date)
   Rows Removed by Index Recheck: 19012
   Heap Blocks: lossy=128
   Buffers: shared hit=14 read=128
   ->  Bitmap Index Scan on date_brin (actual rows=1280.00 loops=1)
         Index Cond: (order_date = '2025-06-01'::date)
         Index Searches: 1
         Buffers: shared hit=14
...
```

One range remained, 128 pages, and in it 19,012 rows of other days had to be sorted out. (The rest is for the index and, the first time, the catalog.) The B-tree would have needed about a dozen pages. For a report over a whole year the difference is a few percent, and an index of three pages always fits into memory and costs almost nothing to maintain. With `pages_per_range = 16` the ranges get finer and the index a little larger. New pages at the end of the table are summarized only by the next vacuum, and until then every query reads them.

The weak point is a change in old rows. PostgreSQL writes the new version of a row where there is room, and that is at the end of the table:

```sql
UPDATE orders SET status = 'completed' WHERE order_id % 1000 = 0;

EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT * FROM orders WHERE order_date = '2025-06-01';
```
```text
UPDATE 1000
                             QUERY PLAN
--------------------------------------------------------------------
 Bitmap Heap Scan on orders (actual rows=1084.00 loops=1)
   Recheck Cond: (order_date = '2025-06-01'::date)
   Rows Removed by Index Recheck: 35272
   Heap Blocks: lossy=240
   Buffers: shared hit=242
   ->  Bitmap Index Scan on date_brin (actual rows=2400.00 loops=1)
         Index Cond: (order_date = '2025-06-01'::date)
         Index Searches: 1
         Buffers: shared hit=2
...
```

Now two ranges were read. A thousand old orders have landed in the last one, which goes from January 2023 to December 2025 since then. Every query, for whatever day, has to read it as well. If old rows change often, the staircase dissolves.

Analytical databases use the same idea without being asked. They keep the smallest and largest value of every block and skip the blocks that cannot match, as described in the note on [row and column storage](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/02_row_based_vs_column_based_databases.md).

## Only equality: hash

A hash index calculates a number of 4 bytes from the value and uses it to find the right bucket. The number says nothing about order, so the index can answer `=` and nothing else. In exchange it does not need to store the value. That should pay for long values:

```sql
CREATE INDEX email_btree ON customers (email);
CREATE INDEX email_hash ON customers USING hash (email);
CREATE INDEX order_id_hash ON orders USING hash (order_id);

SELECT relname, pg_size_pretty(pg_relation_size(oid)) AS size
FROM pg_class WHERE relname IN ('email_btree', 'email_hash', 'orders_pkey', 'order_id_hash') ORDER BY relname;
EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT * FROM customers WHERE email = 'alice@example.com';
```
```text
CREATE INDEX
CREATE INDEX
CREATE INDEX
    relname    |  size
---------------+---------
 email_btree   | 2456 kB
 email_hash    | 2064 kB
 order_id_hash | 32 MB
 orders_pkey   | 21 MB
(4 rows)

                             QUERY PLAN
---------------------------------------------------------------------
 Index Scan using email_hash on customers (actual rows=1.00 loops=1)
   Index Cond: ((email)::text = 'alice@example.com'::text)
   Index Searches: 1
   Buffers: shared hit=3
...
```

For emails of some 25 characters the hash is a sixth smaller than the B-tree. For numbers it is half as large again. The planner prefers the hash index here and gets the row with three pages, where the B-tree needs four. But a hash index cannot enforce uniqueness:

```sql
CREATE UNIQUE INDEX email_unique ON customers USING hash (email);
```
```text
ERROR:  access method "hash" does not support unique indexes
```

So the customers need the B-tree on their email in any case, and the saved page does not justify a second index.

That leaves a narrow field: long, nearly unique values such as web addresses, in a large table, that are only ever compared with `=`. In MySQL the question does not arise, since InnoDB tables accept `USING HASH` and then [build a B-tree](https://dev.mysql.com/doc/refman/9.7/en/create-index.html).

## Two things called bitmap

A plan in PostgreSQL often says `Bitmap Index Scan`, although nobody has created a bitmap index. There is none in PostgreSQL. The bitmap is made while the query runs: the server goes through an ordinary index, marks each address that it finds, and then visits the marked pages in the order of the table. What this detour is good for is measured in the note on [indexing](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/05_indexing.md). Marks from several indexes, even of different kinds, can be combined with AND and OR before the first row is fetched.

Usually there is a mark for each row. If the marks would need more memory than `work_mem` allows, or if the index knows no better, as the BRIN above, there is only one for each page. The plan then says `Heap Blocks: lossy`, and all rows of these pages have to be checked again, which is what `Recheck Cond` is for.

A **stored bitmap index** is something else. Oracle has it, for columns with few different values. For each value it keeps one bit per row. Our three kinds of status would need three times a million bits, 375 kB before compression, where the B-tree takes 7 MB, and "cancelled and paid by card and from Poland" is answered by combining three rows of bits. The other side is writing. When one row changes its status, Oracle [locks the entry of that value](https://docs.oracle.com/en/database/oracle/oracle-database/19/cncpt/indexes-and-index-organized-tables.html), and with it many other rows that share it. So it belongs into a data warehouse that is loaded at night, not into a shop. (Oracle was not run for this note.) Where there are no stored bitmaps, a column with few values calls for a [partial index](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/08_covering_partial_and_expression_indexes.md) on the rare ones and for no index on the frequent ones.

## Which one?

| The query asks | Structure in PostgreSQL | It pays with |
| --- | --- | --- |
| `=`, `<`, `BETWEEN`, `ORDER BY`, beginning of a string | B-tree | nearly everything |
| only `=`, on long values | hash | long, nearly unique values |
| `@>` in arrays and JSON, words in a text | GIN | many rows, few changes |
| `LIKE '%part%'`, similar strings | GIN with `gin_trgm_ops` | at least three letters |
| `&&` for periods, regions, the nearest | GiST, sometimes SP-GiST | two or more ranges at once |
| `<`, `BETWEEN` on a very large table | BRIN | values in the order of the rows |

![Size of the specialized index and of a B-tree for the same rows: BRIN 24 kB against 7 MB, GIN 5 MB against 39 MB, hash 2.0 against 2.4 MB for emails and 32 against 21 MB for numbers](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/05_storage_and_indexing/10_specialized_index_structures_sizes.svg)

What an index can do is determined by its **operator class**, the `gin_trgm_ops` in the example above. A GIN index on a name without it is refused, and one on a JSON column supports different operators depending on the class. When a plan ignores a special index, first compare the operator in your query with those of the class.

And start with the B-tree. All the others are slower to build or to change, or serve a single kind of question. The B-tree is the only one that also sorts, enforces uniqueness and covers a query with several columns.

## Questions

<details>
<summary>1. How large would a BRIN index on the date be if the shop had a billion orders, and how many pages would a query for one day read, if a day had a million orders?</summary>

The table would have 6.4 million pages in 50,000 ranges. Our 50 ranges and some overhead fit into 24 kB; at some 28 bytes per range 50,000 of them need about 1.4 MB, against 7 GB for the B-tree. A day of a million orders fills 6,370 pages, which touch about 51 ranges or 6,500 pages. The coarseness costs only 2%, because the ranges are now small compared with a day.

</details>

<details>
<summary>2. Why is a GIN index of no use for <code>ORDER BY products</code>, and what does that mean for "the ten newest orders with product 20"?</summary>

Its lists are sorted by the address of the row, not by date, and it delivers them as a bitmap. So the server has to fetch all 9,287 baskets, look up their dates and sort. A B-tree on `(product_id, order_id)` reads the last ten entries of product 20 and stops, provided that a higher number means a newer order.

</details>

<details>
<summary>3. You store sensor values with a timestamp. The devices send their data with a delay of up to one day. Does this ruin a BRIN index on the timestamp?</summary>

No. It widens every range by about a day, and a query for one hour reads the pages of a day more. That is bad only if a day is a large part of the table. What ruins it is a single device that sends a value from 1970: the range in which it lands then begins in 1970 and is read by every query for older data. The operator class `minmax_multi` keeps several smaller intervals per range and [is made for such outliers](https://www.postgresql.org/docs/18/brin.html).

</details>
