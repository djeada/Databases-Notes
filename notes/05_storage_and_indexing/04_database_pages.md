# Database Pages

Somebody asks the bookshop for the status of order 500,000. The answer is nine letters, `completed`. To find them, PostgreSQL picks up 32,768 bytes.

It cannot do with less, because a database never reads a row. It reads **pages**, blocks of a fixed size in which tables and indexes are cut up on the disk and in memory. In PostgreSQL a page has 8,192 bytes, and the question about the order needed three pages of an index and one page of the table. Whether a query is cheap or expensive is mostly a question of how many pages it touches, so it pays to know what is on one.

This note opens a page of the shop's table `orders`, counts how many orders fit and why, and compares the same order in three databases. The shop is the large one here, with a million orders.

## Four pages for nine letters

Here is the question, and then the same query once more with `EXPLAIN (ANALYZE)`, which runs it and reports what it did. The other options hide what is not needed here:

<!-- run: postgres big -->
```sql
SELECT status FROM orders WHERE order_id = 500000;

EXPLAIN (ANALYZE, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT status FROM orders WHERE order_id = 500000;
```
```text
  status
-----------
 completed
(1 row)

                            QUERY PLAN
-------------------------------------------------------------------
 Index Scan using orders_pkey on orders (actual rows=1.00 loops=1)
   Index Cond: (order_id = 500000)
   Index Searches: 1
   Buffers: shared hit=4
(4 rows)
```

`Buffers` counts pages. `hit` means that a page was already in the memory of the database, in this case because the first query had just left it there. A page that has to be fetched is counted as `read`.

Every row also has an address, which the hidden column `ctid` shows:

```sql
SELECT ctid, * FROM orders WHERE order_id IN (1, 2, 500000);
```
```text
    ctid    | order_id | customer_id | order_date |  status
------------+----------+-------------+------------+-----------
 (0,1)      |        1 |       48899 | 2023-01-01 | completed
 (0,2)      |        2 |       18769 | 2023-01-01 | completed
 (3184,112) |   500000 |       13134 | 2024-10-09 | completed
(3 rows)
```

The address `(3184,112)` means page 3184, item 112. The pages of a table are numbered from 0, and page 3184 begins at byte $3184\cdot8192=26{,}083{,}328$ of the table's file. How the file is found, and how the index finds the address, are the subjects of the notes on [files](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/01_how_tables_and_indexes_are_stored_on_disk.md) and on the [B-tree](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/06_btree_internals_and_page_splits.md). Here we stay on the page.

## What is on a page

The extension `pageinspect` belongs to PostgreSQL and shows a page as it is, without translating it into rows. First the header, which takes the first 24 bytes:

```sql
CREATE EXTENSION pageinspect;
SELECT lower, upper, special, pagesize FROM page_header(get_raw_page('orders', 0));
```
```text
CREATE EXTENSION
 lower | upper | special | pagesize
-------+-------+---------+----------
   652 |   656 |    8192 |     8192
(1 row)
```

And here are the first items of the same page:

```sql
SELECT lp, lp_off, lp_len, t_hoff, t_data
FROM heap_page_items(get_raw_page('orders', 0)) LIMIT 4;
```
```text
 lp | lp_off | lp_len | t_hoff |                     t_data
----+--------+--------+--------+------------------------------------------------
  1 |   8144 |     46 |     24 | \x0100000003bf0000d120000015636f6d706c65746564
  2 |   8096 |     46 |     24 | \x0200000051490000d120000015636f6d706c65746564
  3 |   8048 |     46 |     24 | \x0300000008640000d120000015636f6d706c65746564
  4 |   8000 |     46 |     24 | \x04000000b77e0000d120000015636f6d706c65746564
(4 rows)
```

The page is filled from both ends. After the header stands a list of pointers with 4 bytes each, one for every row. `lp_off` is the place where the row begins, `lp_len` its length. The rows themselves are laid down from the end of the page towards the middle: the first at byte 8144, the second before it at 8096, and so on. What lies between `lower` and `upper` is free. On this page these are the bytes 652 to 656, four of 8,192.

![Page 0 of the table orders to scale: 24 bytes of header, 157 pointers growing from the left, 157 rows growing from the right, and four free bytes between them; below, one order with its 24 bytes of row header, 22 bytes of data and two bytes of padding](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/05_storage_and_indexing/04_database_pages_map.svg)

Why the detour over the pointers? Because an index stores the address "page 0, item 2" and not a position in bytes. When rows on the page are deleted or change their length, the database can push the remaining ones together. It corrects the pointers, and no index notices.

`t_data` holds the 22 bytes of the first order. They can be read by hand:

| Bytes | Column | Meaning |
|---|---|---|
| `01000000` | order_id | 1, with the lowest byte first |
| `03bf0000` | customer_id | `0000bf03` in the usual order, that is 48,899 |
| `d1200000` | order_date | `20d1` is 8,401, the days since 1 January 2000 |
| `15` | status | length of the text, packed as $2\cdot10+1$ and counting itself |
| `636f6d706c65746564` | | the letters of `completed` |

The names of the columns appear nowhere, nor do their types. They are stored once, in the catalog. This is why a page without its table definition is so hard to interpret.

## How many rows fit?

Before the data every row has a header of 23 bytes. Among other things it says which transactions have created and deleted this version of the row, which is how several sessions can see [different versions](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/05_serializable_vs_repeatable_read.md) of it. A row with empty columns has a bitmap behind the header, one bit for each column. Then the data must start at a multiple of 8 bytes, so the 23 become 24. That is `t_hoff`, and the 46 bytes of `lp_len` are $24+22$.

The next row must start at a multiple of 8 too, and 46 becomes 48. With the pointer, one order takes 52 bytes, and a page of 8,192 bytes with a header of 24 has room for

$$
\left\lfloor\frac{8192-24}{4+48}\right\rfloor=\lfloor157.08\rfloor=157
$$

orders. A million of them need $1{,}000{,}000/157$ pages, rounded up 6,370. Let us ask the database:

```sql
SELECT max((ctid::text::point)[0]) + 1 AS pages_with_rows,
       pg_relation_size('orders') / 8192 AS pages_in_file
FROM orders;
```
```text
 pages_with_rows | pages_in_file
-----------------+---------------
            6370 |          6384
(1 row)
```

The formula is exact. The file is 14 pages longer, because a big `COPY` extends the file by several pages at a time, and the last ones have remained empty for the orders to come.

The formula is worth a minute before a table is created. Take 22 bytes of data and add 30 bytes of bookkeeping: for narrow rows PostgreSQL needs more than twice the space of the values. It is also the reason why a table with two columns and a billion rows is much larger than people expect, namely $10^9\cdot(4+24+8)$ bytes or 36 GB for two integers of 4 bytes.

## The order of the columns

Within the row the same rule applies. A `bigint` has 8 bytes and must start at a multiple of 8, an `integer` at a multiple of 4, and a `boolean` may stand anywhere. Here is a table of parcels, once with its columns in the order in which somebody thought of them, and once with the wide ones first:

```sql
CREATE TABLE parcels (gift BOOLEAN, order_id BIGINT, fragile BOOLEAN, weight_grams BIGINT);
CREATE TABLE parcels_sorted (order_id BIGINT, weight_grams BIGINT, gift BOOLEAN, fragile BOOLEAN);

INSERT INTO parcels
SELECT order_id % 7 = 0, order_id, order_id % 5 = 0, 400 + order_id % 900 FROM orders;
INSERT INTO parcels_sorted
SELECT order_id, weight_grams, gift, fragile FROM parcels;

SELECT name, max(lp_len) AS row_length,
       pg_relation_size(name::regclass) / 8192 AS pages
FROM (VALUES ('parcels'), ('parcels_sorted')) AS t (name),
     heap_page_items(get_raw_page(name, 0))
GROUP BY name ORDER BY name;
```
```text
CREATE TABLE
CREATE TABLE
INSERT 0 1000000
INSERT 0 1000000
      name      | row_length | pages
----------------+------------+-------
 parcels        |         56 |  7353
 parcels_sorted |         42 |  6370
(2 rows)
```

Each single `boolean` in front of a `bigint` drags seven unused bytes behind it. In the first table a row has $24+1+7+8+1+7+8=56$ bytes and takes 60 with its pointer, so 136 fit on a page. In the second it has $24+8+8+1+1=42$, rounded up to 48, and 157 fit. The same million parcels need 13% fewer pages. For a new table the rule costs nothing: columns of 8 bytes first, then those of 4 and 2, then single bytes and texts. To rewrite an existing table for it is seldom worth the trouble. Nor does it help if the gain disappears in the rounding at the end of the row, as it would for `orders`, whose 46 bytes are already packed without a gap.

## The same order in three databases

Every engine has its own way of packing a page. We can ask SQLite and MySQL, which hold the same million orders, how many of them stand on one page:

<!-- run: sqlite big -->
```sql
SELECT count(*) AS leaf_pages, sum(ncell) AS orders, max(pgsize) AS page_size,
       round(1.0 * sum(ncell) / count(*), 1) AS orders_per_page,
       round(1.0 * sum(payload) / sum(ncell), 1) AS record_bytes
FROM dbstat WHERE name = 'orders' AND pagetype = 'leaf';
```
```text
╭────────────┬─────────┬───────────┬─────────────────┬──────────────╮
│ leaf_pages │ orders  │ page_size │ orders_per_page │ record_bytes │
╞════════════╪═════════╪═══════════╪═════════════════╪══════════════╡
│       7916 │ 1000000 │      4096 │           126.3 │         26.3 │
╰────────────┴─────────┴───────────┴─────────────────┴──────────────╯
```

<!-- run: mysql big -->
```sql
SELECT stat_value AS leaf_pages, @@innodb_page_size AS page_size,
       round(1000000 / stat_value, 1) AS orders_per_page
FROM mysql.innodb_index_stats
WHERE table_name = 'orders' AND index_name = 'PRIMARY' AND stat_name = 'n_leaf_pages';
```
```text
+------------+-----------+-----------------+
| leaf_pages | page_size | orders_per_page |
+------------+-----------+-----------------+
|       2594 |     16384 |           385.5 |
+------------+-----------+-----------------+
1 row in set
```

SQLite's record is frugal. Integers get only as many bytes as their value needs, so a customer number takes 2 or 3. `order_id` does not appear in the record at all, since it is the key under which the row is filed. With 26.3 bytes for the [record](https://www.sqlite.org/fileformat2.html#record_format), 4 for its length and key, and 2 for the pointer, an order takes 32.3 bytes, although the date is stored as a text of ten letters.

In MySQL's engine InnoDB an order takes 39 bytes: 5 for the header of the record and 1 for the length of the text, 6 for the number of the transaction that wrote it, 7 for a pointer to its previous version, and 20 for the four columns, $4+4+3+9$. The pages are twice as large as PostgreSQL's, 16,384 bytes, and one sixteenth stays free on purpose for later changes.

![Bytes that one order takes in SQLite, MySQL and PostgreSQL, divided into data, bookkeeping for versions and structure](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/05_storage_and_indexing/04_database_pages_engines.svg)

The differences are not waste. PostgreSQL's 24 bytes in front of each row carry the information about versions that InnoDB keeps partly in a separate undo log and that SQLite, with its single writer, does not need. For rows of a few hundred bytes all of this hardly matters. For narrow ones it decides the size of the table.

## Values that do not fit

A row may not extend over two pages in PostgreSQL. A book description of 100,000 letters therefore needs another home. As soon as a row gets wider than about 2 kB, PostgreSQL first tries to compress the long values and then moves them into a [second table](https://www.postgresql.org/docs/18/storage-toast.html), in pieces that fit four to a page. The mechanism is called TOAST.

<!-- run: postgres big -->
```sql
CREATE TABLE descriptions (product_id INTEGER PRIMARY KEY, body TEXT NOT NULL);
INSERT INTO descriptions VALUES
    (10, (SELECT string_agg(md5(n::text), '') FROM generate_series(1, 3125) AS n)),
    (20, repeat('A book about SQL. ', 5556)),
    (30, 'A short one.');

SELECT product_id, length(body) AS letters, pg_column_size(body) AS bytes_stored, lp_len AS row_length
FROM descriptions
JOIN heap_page_items(get_raw_page('descriptions', 0)) ON t_ctid = descriptions.ctid
ORDER BY product_id;
```
```text
CREATE TABLE
INSERT 0 3
 product_id | letters | bytes_stored | row_length
------------+---------+--------------+------------
         10 |  100000 |       100000 |         46
         20 |  100008 |         1176 |       1204
         30 |      12 |           13 |         41
(3 rows)
```

All three rows fit on one page. The first text looks random and cannot be compressed, so the row keeps only a pointer of 18 bytes, and $24+4+18=46$. The text lies elsewhere in $\lceil100{,}000/1996\rceil=51$ pieces. The second repeats itself and shrinks to about one percent, which fits into the row. This has a practical side:

```sql
EXPLAIN (ANALYZE, COSTS OFF, TIMING OFF, SUMMARY OFF) SELECT product_id FROM descriptions;
EXPLAIN (ANALYZE, COSTS OFF, TIMING OFF, SUMMARY OFF) SELECT product_id, md5(body) FROM descriptions;
```
```text
                     QUERY PLAN
-----------------------------------------------------
 Seq Scan on descriptions (actual rows=3.00 loops=1)
   Buffers: shared hit=1
(2 rows)

                     QUERY PLAN
-----------------------------------------------------
 Seq Scan on descriptions (actual rows=3.00 loops=1)
   Buffers: shared hit=15
(2 rows)
```

One page against fifteen, for three rows. Who writes `SELECT *` on such a table pays for the long texts even if the program throws them away. MySQL and SQLite do the same thing in their own way, with [overflow pages](https://www.sqlite.org/fileformat2.html#cell_payload_overflow_pages) that hang on the row.

## Changing a row

Order 1 is cancelled after all. The new word has the same length as the old one, so one could think that PostgreSQL overwrites nine letters:

```sql
UPDATE orders SET status = 'cancelled' WHERE order_id = 1 RETURNING ctid;
SELECT lp, lp_off, t_xmax <> 0 AS replaced, t_ctid
FROM heap_page_items(get_raw_page('orders', 0)) LIMIT 2;
```
```text
   ctid
-----------
 (6369,68)
(1 row)

UPDATE 1
 lp | lp_off | replaced |  t_ctid
----+--------+----------+-----------
  1 |   8144 | t        | (6369,68)
  2 |   8096 | f        | (0,2)
(2 rows)
```

It does not. The old version stays where it was, because another session may still need it. It gets a mark that it has been replaced, and `t_ctid` now leads to the new version. That needs 52 bytes, and page 0 has four free. So the new version has moved to page 6369, the last one with room. The space of the old one is given back later by [vacuum](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/12_write_performance_vacuum_and_bloat.md). InnoDB and SQLite change the row in its place and keep the way back in a log.

If a table is updated all the time, it can be told to leave room on every page: `ALTER TABLE orders SET (fillfactor = 90)` keeps a tenth of each newly filled page free. The new version then finds a place next to the old one, and if no indexed column has changed, the indexes need not be touched at all.

## Why not larger, why not smaller?

The size of a page can be chosen, in SQLite for each file. The program [`page_size.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/05_storage_and_indexing/page_size.py) stores the million orders eight times and looks at the way from the root of the tree to one order:

<!-- run: sqlite big -->
```console
$ python -m page_size shop.db
page size  leaf pages  orders/leaf  levels  bytes for one lookup
      512       66444           15       4                  2048
     1024       32176           31       4                  4096
     2048       15895           63       3                  6144
     4096        7916          126       3                 12288
     8192        3949          253       3                 24576
    16384        1972          507       3                 49152
    32768         986         1014       2                 65536
    65536         493         2028       2                131072
```

Larger pages make the tree flatter, and each lookup needs fewer reads. But each read gets longer. From 512 bytes to 65,536 the number of reads falls from four to two, while the amount of data for a single order grows from 2 kB to 128 kB.

![Reads and kilobytes for one lookup against the page size: the reads fall from four to two, the kilobytes rise from 2 to 128](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/05_storage_and_indexing/04_database_pages_size.svg)

For the disk alone, large pages would win. Suppose that an SSD needs 0.1 ms to answer and then delivers 2 GB per second. Three reads of 4 kB take 0.31 ms, two reads of 64 kB take 0.27 ms. The trouble is the memory. A thousand popular orders that lie scattered over the table occupy a thousand pages in the cache. That is 4 MB with pages of 4 kB and 64 MB with pages of 64 kB, and nearly all of it is orders that nobody has asked for. Writing suffers too, because a change of nine letters makes the whole page dirty, and sooner or later the whole page is written. A report that reads everything does not care about any of this and likes large pages, and the [column stores](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/02_row_based_vs_column_based_databases.md) built for reports read blocks of hundreds of kilobytes.

SQLite's 4 kB, PostgreSQL's 8 kB and InnoDB's 16 kB all lie in the middle of the table, where the tree has three levels. In PostgreSQL the size is fixed when the program is compiled, in MySQL when the server is initialized, and changing it is almost never the cure for a slow query. Reading fewer pages is.

## A page that has been damaged

One more field of the page header deserves a look, the checksum. PostgreSQL computes it when a page is written and checks it when the page is read. Since [version 18](https://www.postgresql.org/docs/18/release-18.html) this is switched on in every new cluster. Let us play a failing disk. The first command makes the database write out its changes and forget the pages of `products`, so that it has to read them again. The second overwrites a single byte in the file:

<!-- run: postgres big -->
```console
$ psql -qAt -c "CHECKPOINT" -c "CREATE EXTENSION pg_buffercache" -c "SELECT pg_buffercache_evict_relation('products')" > /dev/null
$ printf 'X' | dd of=$PGDATA/$(psql -Atc "SELECT pg_relation_filepath('products')") bs=1 seek=8000 conv=notrunc status=none
$ psql -c "SELECT count(*) FROM products"
ERROR:  invalid page in block 0 of relation "base/16384/16395"
```

Without the check the database would have delivered a book with a wrong title or price, today and in every backup that follows. The checksum repairs nothing. It turns a silent error into a loud one, while there is still a good [backup](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/01_backup_and_recovery_strategies.md) from before.

## Questions

<details>
<summary>1. The table <code>order_items</code> has five columns of type INTEGER and 1,820,490 rows. How many pages do the rows need in PostgreSQL?</summary>

A row has $24+20=44$ bytes, rounded up to 48, and with its pointer 52. So again 157 rows fit on a page, and $1{,}820{,}490/157$ rounded up is 11,596 pages or 95 MB. The values alone are 36 MB. Four of the 48 bytes are padding: a sixth integer in every row would not make the table larger by a single page.

</details>

<details>
<summary>2. Somebody adds a column <code>note TEXT</code> to <code>orders</code>, and it is empty (NULL) in nearly all rows. How much space does that cost? And what if there are five such columns?</summary>

One column costs nothing. A row with an empty value needs a bitmap with one bit for each of the 5 columns, and this one byte fits exactly between the 23 bytes of the header and the multiple of 8 where the data start. The table keeps its 157 rows per page.

With five new columns there are 9 bits, so the bitmap needs a second byte. The header grows from 24 to 32 bytes, the row from 48 to 56, and 136 rows fit instead of 157. Beyond that, further columns are free again until there are more than 72 of them.

</details>

<details>
<summary>3. The table <code>products</code> has 500 rows on 5 pages. Its index has a root page and two leaves. What does the index gain for a query that looks for one product?</summary>

It touches the root, one leaf and one page of the table, three pages instead of five. That is hardly worth mentioning. For tables of a few pages an index serves to guarantee unique keys, not to save time, and it should not surprise you if the plan of the database ignores it.

</details>

<details>
<summary>4. You delete every second one of the million orders. How many pages does a report read that adds up something over the whole table?</summary>

As many as before. Every page has lost half of its rows, but every page still has the other half, so all 6,370 must be read. After a vacuum the gaps can be filled by new orders. Only rewriting the table would bring its size down. Had you deleted the oldest half instead, 3,185 pages at the front would now be empty. The report would still read them, because the file can only be cut off at its end.

</details>
