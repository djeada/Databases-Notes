# How Tables and Indexes Are Stored on Disk

Alice's last order has the number 769,903. In SQL it is a row in the table `orders`. On the disk there are no tables, only files, and a file is a long line of bytes. So where is the order? In which file, and at which byte?

This note goes and finds it, with a tool that knows nothing about databases. On the way we meet the parts of which every storage engine is built: the catalog, files, pages, the memory for pages, and the log. At the end Alice changes her name, and we look at the file to see when the change arrives there. It is not when one would expect.

## From the name to the file

PostgreSQL keeps all databases in one folder. A list of all tables and indexes, the **catalog**, says which file belongs to which name. (The shop is the large one with a million orders.)

<!-- run: postgres big -->
```sql
SELECT pg_relation_filepath('orders');
```
```text
 pg_relation_filepath
----------------------
 base/16384/16406
(1 row)
```

The folder `16384` is our database and `16406` the table. These are the files that begin with the number of the table, with their sizes in bytes. In the shell the variable `PGDATA` holds the name of the folder with all databases:

```console
$ cd $PGDATA/base/16384 && stat -c '%10s  %n' 16406*
  52297728  16406
     32768  16406_fsm
      8192  16406_vm
```

The first file holds the rows, 52 MB of them. The other two are small helpers. The [free space map](https://www.postgresql.org/docs/18/storage-file-layout.html) (`_fsm`) knows which pages have room for new rows, and the visibility map (`_vm`) knows which pages contain only rows that everybody may see. When a table grows beyond 1 GB, PostgreSQL begins a second file `16406.1`, then `16406.2`, and so on. Commands that write a table anew, such as `TRUNCATE` or `VACUUM FULL`, give it a new file with another number, so ask the catalog each time and never keep the number.

Every index is a file of its own too. Here is everything the shop consists of:

```sql
SELECT relname AS name, CASE relkind WHEN 'r' THEN 'table' ELSE 'index' END AS kind,
       pg_relation_filenode(oid) AS file, round(pg_relation_size(oid) / 1e6, 1) AS megabytes
FROM pg_class WHERE relnamespace = 'public'::regnamespace
ORDER BY kind DESC, pg_relation_size(oid) DESC;
```
```text
        name         | kind  | file  | megabytes
---------------------+-------+-------+-----------
 order_items         | table | 16422 |      95.3
 orders              | table | 16406 |      52.3
 customers           | table | 16385 |       3.8
 products            | table | 16395 |       0.0
 order_items_pkey    | index | 16432 |      40.9
 orders_pkey         | index | 16415 |      22.5
 customers_email_key | index | 16393 |       3.1
 customers_pkey      | index | 16391 |       1.1
 products_pkey       | index | 16404 |       0.0
(9 rows)
```

The four tables take 151 MB and their five indexes 68 MB. Nobody has written `CREATE INDEX` so far. The indexes belong to the primary keys and to the unique e-mail address, because without an index the database could not check quickly enough that a key is new.

## From the row to the byte

The file is divided into **pages** of 8,192 bytes, and the hidden column `ctid` tells on which page a row lies and at which place in the page's own list:

```sql
SELECT ctid, * FROM orders WHERE order_id = 769903;
```
```text
    ctid    | order_id | customer_id | order_date |  status
------------+----------+-------------+------------+-----------
 (4903,132) |   769903 |           1 | 2025-06-22 | completed
(1 row)
```

Page 4903, item 132. The pages are counted from 0, so this one begins at byte $4903\cdot8192=40{,}165{,}376$ of the file. Where item 132 begins on the page is written on the page itself. The extension `pageinspect` reads it for us:

```sql
CREATE EXTENSION pageinspect;
SELECT lp_off, lp_len FROM heap_page_items(get_raw_page('orders', 4903)) WHERE lp = 132;
```
```text
CREATE EXTENSION
 lp_off | lp_len
--------+--------
   1856 |     46
(1 row)
```

Hence the row begins at byte $40{,}165{,}376+1{,}856=40{,}167{,}232$ and has a length of 46 bytes. The program `od` prints any part of any file. `-j` says how many bytes to jump over and `-N` how many to show:

```console
$ od -A d -t x1z -j 40167232 -N 46 $PGDATA/base/16384/16406
40167232 f9 02 00 00 00 00 00 00 00 00 00 00 00 00 27 13  >..............'.<
40167248 84 00 04 00 02 0b 18 00 6f bf 0b 00 01 00 00 00  >........o.......<
40167264 58 24 00 00 15 63 6f 6d 70 6c 65 74 65 64        >X$...completed<
40167278
```

There it is, `completed` in plain letters. Before it stand the other columns. `6f bf 0b 00` is the number of the order with the lowest byte first, `0x0bbf6f` = 769,903. The next four bytes, `01 00 00 00`, are Alice, customer 1. The first 24 bytes belong to the database and not to the shop. Even in them one can recognize something: `27 13` and `84 00` are 4903 and 132, the row's own address. What the rest is for, and how the page is organized, is explained in the note on [database pages](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/04_database_pages.md).

![From the folder to the byte: the files of the shop drawn to scale, the file of the orders with page 4903 marked, that page with item 132 marked, and the 46 bytes of the row with order number, customer, date and status](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/05_storage_and_indexing/01_how_tables_and_indexes_are_stored_on_disk_zoom.svg)

## The way of a query

A query goes the same way, only it does not know the `ctid` beforehand. It learns it from the index `orders_pkey`, a tree of pages in the file `16415`. We first let the database forget the pages of both files, so that it must fetch them again, and ask twice:

```sql
CREATE EXTENSION pg_buffercache;
SELECT buffers_evicted > 0 AS forgotten FROM pg_buffercache_evict_relation('orders');
SELECT buffers_evicted > 0 AS forgotten FROM pg_buffercache_evict_relation('orders_pkey');

EXPLAIN (ANALYZE, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT status FROM orders WHERE order_id = 769903;
EXPLAIN (ANALYZE, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT status FROM orders WHERE order_id = 769903;
```
```text
CREATE EXTENSION
 forgotten
-----------
 t
(1 row)

 forgotten
-----------
 t
(1 row)

                            QUERY PLAN
-------------------------------------------------------------------
 Index Scan using orders_pkey on orders (actual rows=1.00 loops=1)
   Index Cond: (order_id = 769903)
   Index Searches: 1
   Buffers: shared read=4
(4 rows)

                            QUERY PLAN
-------------------------------------------------------------------
 Index Scan using orders_pkey on orders (actual rows=1.00 loops=1)
   Index Cond: (order_id = 769903)
   Index Searches: 1
   Buffers: shared hit=4
(4 rows)
```

`Buffers` counts pages. The query needs four, three of the [tree](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/06_btree_internals_and_page_splits.md) and one of the table. For nine letters of status it has touched 32 kB, and that is a good result, because reading the whole table would have meant 6,384 pages. When you ask whether a query is fast, do not count the rows of the result. Count the pages on the way to them.

The first time the pages had to be fetched (`read`), the second time they were there (`hit`). PostgreSQL has a piece of memory for pages, `shared_buffers`, 128 MB unless you change it, and everything goes through it. Other engines call it the buffer pool or page cache. If the files lie on a hard disk that needs 8 ms to find a page, the first query takes 32 ms and the second a few hundredths of one. So run a query twice before you judge it, and ask yourself which of the two cases your customers meet.

A `read` does not even mean that the disk was busy. PostgreSQL asks the operating system for the page, and Linux keeps recently used parts of files in its own memory. The number tells you what the database did not have. (An application that keeps finished results, for example in Redis, adds a third layer with [rules of its own](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/03_database_caching.md).)

## Committed, but not in the file

Now to the other direction. Alice Liddell wants her full name in the shop. The change is committed, and we search for the new name in the file of the table `customers`, which is `16385`, and in the files of the log. `grep -c` counts the matches:

```console
$ psql -c "UPDATE customers SET name = 'Alice Liddell' WHERE customer_id = 1"
UPDATE 1
$ cd $PGDATA && echo "in the table: $(grep -c 'Alice Liddell' base/16384/16385)"
in the table: 0
$ cd $PGDATA && echo "in the log:   $(cat pg_wal/0* | grep -c 'Alice Liddell')"
in the log:   1
```

The change is safe, every query shows the new name, and the file of the table does not know about it. PostgreSQL has changed the page in memory only. Such a page is called **dirty**. What it has written to the disk, before it reported `UPDATE 1`, is a short note in the **write-ahead log**, which says what is to be changed on which page. If the power fails now, the server reads the log at the next start and repeats the change.

This looks like a detour, but it is a bargain. A transaction that changes a hundred rows all over the shop would have to write a hundred pages of 8 kB in a hundred places. The log needs one short piece at the end of one file. And a page that is changed a thousand times in five minutes is written once. That happens at the next **checkpoint**, when all dirty pages go to their files, by default at least every five minutes. We can ask for one:

```console
$ psql -c "CHECKPOINT"
CHECKPOINT
$ cd $PGDATA && echo "in the table: $(grep -c 'Alice Liddell' base/16384/16385)"
in the table: 1
```

So three things have to be kept apart: a change is *logged*, a transaction is *committed*, a page is *written*. The first must come before the other two, and between the second and the third there may be minutes. How a commit reaches the disk is told in the note on [durability](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/05_durability.md), and what happens after a crash in the one on [recovery](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/07_crash_recovery_in_databases.md).

## Files do not shrink

The shop deletes all orders of the first year, and later new ones come in:

```sql
SELECT pg_relation_size('orders') AS bytes_before;
DELETE FROM order_items WHERE order_id IN (SELECT order_id FROM orders WHERE order_date < '2024-01-01');
DELETE FROM orders WHERE order_date < '2024-01-01';
VACUUM orders;
SELECT pg_relation_size('orders') AS bytes_after_vacuum;
INSERT INTO orders SELECT 1000000 + n, 1, '2026-01-01' FROM generate_series(1, 200000) AS n;
SELECT pg_relation_size('orders') AS bytes_after_new_orders;
```
```text
 bytes_before
--------------
     52297728
(1 row)

DELETE 480779
DELETE 263588
VACUUM
 bytes_after_vacuum
--------------------
           52183040
(1 row)

INSERT 0 200000
 bytes_after_new_orders
------------------------
               52183040
(1 row)
```

A quarter of the rows has gone, and the file has become shorter by 14 of its 6,384 pages. `DELETE` only marks rows. `VACUUM` turns their places into free space and enters it in the free space map, but it can give pages back to the operating system only at the end of the file. There were 14 that had never been used. The old orders were at the front. The 200,000 new orders found room in the gaps. So a file is as large as the table has been at its largest, more or less. For a table that keeps growing this is no loss. When it is one, and what to do then, is the subject of the note on [vacuum and bloat](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/12_write_performance_vacuum_and_bloat.md).

## The same shop in other engines

The way from the name over the page to the row is the same everywhere. The files are not. MySQL makes one file for each table, with all its indexes in it, and names it after the table:

<!-- run: mysql big -->
```console
$ cd mysqldata/shop && stat -c '%10s  %n' *
  15728640  customers.ibd
 134217728  order_items.ibd
  75497472  orders.ibd
    147456  products.ibd
```

```sql
SELECT table_name, index_name, round(stat_value * @@innodb_page_size / 1e6, 1) AS megabytes
FROM mysql.innodb_index_stats WHERE database_name = 'shop' AND stat_name = 'size'
ORDER BY table_name, stat_value DESC;
```
```text
+-------------+-------------+-----------+
| table_name  | index_name  | megabytes |
+-------------+-------------+-----------+
| customers   | PRIMARY     |       3.7 |
| customers   | email       |       3.7 |
| order_items | PRIMARY     |      76.1 |
| order_items | product_id  |      46.7 |
| orders      | PRIMARY     |      43.6 |
| orders      | customer_id |      21.5 |
| products    | PRIMARY     |       0.1 |
+-------------+-------------+-----------+
7 rows in set
```

SQLite puts everything into a single file, the four tables, their indexes and the catalog on page 1:

<!-- run: sqlite big -->
```console
$ stat -c '%10s  %n' shop.db
 100724736  shop.db
```

```sql
SELECT s.tbl_name, s.type, s.name, s.rootpage, round(sum(d.pgsize) / 1e6, 1) AS megabytes
FROM sqlite_schema AS s JOIN dbstat AS d ON d.name = s.name
WHERE s.tbl_name NOT LIKE 'sqlite%'
GROUP BY s.name ORDER BY s.tbl_name, s.type DESC;
```
```text
╭─────────────┬───────┬────────────────────────────────┬──────────┬───────────╮
│  tbl_name   │ type  │              name              │ rootpage │ megabytes │
╞═════════════╪═══════╪════════════════════════════════╪══════════╪═══════════╡
│ customers   │ table │ customers                      │        2 │       2.4 │
│ customers   │ index │ sqlite_autoindex_customers_1   │        3 │       2.0 │
│ order_items │ table │ order_items                    │        6 │      35.8 │
│ order_items │ index │ sqlite_autoindex_order_items_1 │        7 │      27.9 │
│ orders      │ table │ orders                         │        5 │      32.5 │
│ products    │ table │ products                       │        4 │       0.0 │
╰─────────────┴───────┴────────────────────────────────┴──────────┴───────────╯
```

The primary keys are missing in SQLite's list for `orders` and `products`, and MySQL's index `PRIMARY` is as large as a whole table. Both have the same reason. These engines keep the rows themselves in a tree that is arranged by a key, so that this tree is the table. PostgreSQL throws the rows on a heap and keeps every index beside it. What follows from that for queries is the subject of the note on [clustered tables](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/09_clustered_indexes_heap_tables_and_row_locality.md).

![Space for tables and indexes of the same shop in PostgreSQL, MySQL and SQLite](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/05_storage_and_indexing/01_how_tables_and_indexes_are_stored_on_disk_engines.svg)

The sizes differ for reasons that we can now name. SQLite packs numbers tightly and keeps no information about versions with the rows. MySQL has two indexes more than the others, on `orders.customer_id` and `order_items.product_id`, because it creates one for every foreign key. Its files are also larger than their contents, 226 MB for 195 MB of trees. It gives space to a large table in blocks of 64 pages or 1 MB, called [extents](https://dev.mysql.com/doc/refman/9.7/en/innodb-file-space.html), and several of them at a time, so that pages that belong together lie together. SQL Server works in the same way with extents of [eight pages](https://learn.microsoft.com/en-us/sql/relational-databases/pages-and-extents-architecture-guide), and there one file holds many tables.

If one disk is not enough, or some tables shall lie on a faster one, most large databases allow it to be said. The place is called a **tablespace** in PostgreSQL, MySQL and Oracle, and a **filegroup** in SQL Server. In times when a server had ten disks this was an important tool. With a single fast SSD it has become rare.

All of this is about engines that store whole rows. There are others that put each column into a place of its own, and a report on a single column can read two hundred times less with them. That is the [next note](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/02_row_based_vs_column_based_databases.md).

## Questions

<details>
<summary>1. To make a backup, somebody copies the file <code>16406</code> with <code>cp</code> while the shop is open. What is wrong with the copy?</summary>

It is a mixture of times. The latest changes are only in memory and in the log. While the copying goes on, some pages are written and others not, so the beginning of the copy may be older than its end, and a page can even be caught half written. Nor does the file mean anything without the catalog and the information about which transactions have been committed. A usable copy needs all files together with the log of the time in which they were copied. That is what `pg_basebackup` makes, as the note on [backups](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/01_backup_and_recovery_strategies.md) shows.

</details>

<details>
<summary>2. The orders have grown to 3 GB. In which file does page 200,000 lie, and where in it?</summary>

A file of 1 GB has $2^{30}/8192=131{,}072$ pages. Page 200,000 is therefore in the second file, `16406.1`, and there it is page $200{,}000-131{,}072=68{,}928$, which begins at byte $68{,}928\cdot8192=564{,}658{,}176$.

</details>

<details>
<summary>3. A table is emptied once with <code>DELETE FROM orders</code> and once with <code>TRUNCATE orders</code>. What happens to the file in each case?</summary>

`DELETE` goes through all 6,370 pages, marks a million rows as deleted and writes about each of them to the log. The file keeps its length until a vacuum finds that all pages to its end are empty and cuts them off. `TRUNCATE` looks at no row. It gives the table a new, empty file with a new number, and the old one is deleted when the transaction commits. That takes the same short time for ten rows and for a billion. In return it needs a lock that keeps out even readers.

</details>

<details>
<summary>4. <code>EXPLAIN</code> reports <code>read=6370</code> for a report, but the monitoring of the server shows no activity of the disk. Is one of them wrong?</summary>

No. PostgreSQL did not have the pages in its own memory and asked the operating system for them. The operating system had them in its cache, from the last report perhaps, and only copied them. That is slower than a `hit` and much faster than a disk. After a restart of the whole machine the same report would take longer, with the same number in the plan.

</details>
