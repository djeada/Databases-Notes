# Write Performance, Vacuum, Bloat, and Maintenance

Every night a job asks the delivery company for the state of all orders and writes it into the shop's table, for a million orders, whether anything has changed or not. After a while somebody notices that the table has doubled in size. The number of orders has hardly grown. The report that reads the whole table has twice as many pages to read, and the disk is filling up.

Nothing is broken. In PostgreSQL this is the ordinary price of an `UPDATE`, and it can be small or enormous, depending on a few decisions that are easy to get right once one has seen what a write really does. We shall look at the pages of the table while the job runs, watch the cleaning up, and see what stops it.

## An update is an insert

Every row has an address, `ctid`: the number of its page and its place there. Look at a book before and after a sale.

<!-- run: postgres big -->
```sql
SELECT ctid, title, stock FROM products WHERE product_id = 10;
UPDATE products SET stock = stock - 1 WHERE product_id = 10;
SELECT ctid, title, stock FROM products WHERE product_id = 10;
```
```text
 ctid  |      title      | stock
-------+-----------------+-------
 (0,1) | Database Basics |   134
(1 row)

UPDATE 1
  ctid  |      title      | stock
--------+-----------------+-------
 (4,35) | Database Basics |   133
(1 row)
```

The row has moved from page 0 to page 4. PostgreSQL has not changed it but written a second version, and the old one is still in its place, marked as outdated. There is a good reason. A transaction that began before the sale must go on seeing the old stock, and this way readers and writers never have to wait for each other. The idea is called [multiversion concurrency control](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/03_postgresql.md). Once nobody can need the old version any more, it is a **dead row**: it takes space, and whoever reads the page has to step over it.

Now the job. The table begins with 50 MB. That is no accident: an order needs 24 bytes for the header, 22 for its four columns, 2 to round up, and 4 for the entry in the page's directory. This makes 52 bytes, 157 rows on a page of 8,192 bytes, and $1{,}000{,}000/157=6{,}370$ pages, 50 MB. If each order gets a second version, we expect 100 MB.

```sql
CREATE VIEW space AS
SELECT pg_size_pretty(table_len) AS file, tuple_count AS live_rows,
       dead_tuple_count AS dead_rows, pg_size_pretty(free_space) AS free
FROM pgstattuple('orders');

TABLE space;
UPDATE orders SET status = status;
TABLE space;
```
```text
CREATE VIEW
 file  | live_rows | dead_rows | free
-------+-----------+-----------+-------
 50 MB |   1000000 |         0 | 29 kB
(1 row)

UPDATE 1000000
  file  | live_rows | dead_rows | free
--------+-----------+-----------+-------
 100 MB |   1000000 |   1000000 | 51 kB
(1 row)
```

Not a single value has changed, and PostgreSQL has still written a million new versions. It does not compare. So the first improvement belongs in the job: write only what is different, with `WHERE status IS DISTINCT FROM new_status`. If 2,000 orders change in a night, that is one five-hundredth of the work.

## Cleaning up

`VACUUM` looks for dead rows that nobody can see any more and makes their space usable again.

```sql
VACUUM orders;
TABLE space;
UPDATE orders SET status = status;
TABLE space;
```
```text
VACUUM
  file  | live_rows | dead_rows | free
--------+-----------+-----------+-------
 100 MB |   1000000 |         0 | 50 MB
(1 row)

UPDATE 1000000
  file  | live_rows | dead_rows | free
--------+-----------+-----------+-------
 100 MB |   1000000 |   1000000 | 51 kB
(1 row)
```

The dead rows are gone, half of the file is free, but the file has not become smaller. `VACUUM` gives space back to the table and not to the disk. The second night then uses this space, and the table stays at 100 MB. That is the normal state of a busy table and nothing to worry about: it needs room for its rows and for the versions that die between two cleanings.

Without a vacuum in between, the third night cannot do that:

```sql
UPDATE orders SET status = status;
TABLE space;
```
```text
UPDATE 1000000
  file  | live_rows | dead_rows | free
--------+-----------+-----------+-------
 149 MB |   1000000 |   1000000 | 46 MB
(1 row)
```

Although 46 MB are free now, the update has appended 50 MB. PostgreSQL empties old versions in passing when it reads a page, but only the vacuum enters the free space into the map in which the next writer looks for room. Space that nobody knows of is of no use.

![The file of the orders after each step, divided into live rows, dead rows and free space. An update of all rows doubles it, the vacuum turns dead rows into free space that the next update fills, and an update without a vacuum before it makes the file grow to 149 MB](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/08_database_performance/12_write_performance_vacuum_and_bloat_space.svg)

Space that a table occupies but does not use to any purpose is called **bloat**. A large table is not bloated for being large, and 20% of free space is healthy. Three times the size of the live rows is not, because every query that reads the whole table reads three times as much, and in the memory of the server the empty space displaces useful pages.

To shrink the file, the table has to be written anew:

```sql
VACUUM FULL orders;
TABLE space;
```
```text
VACUUM
 file  | live_rows | dead_rows | free
-------+-----------+-----------+-------
 50 MB |   1000000 |         0 | 29 kB
(1 row)
```

`VACUUM FULL` locks the table against everything, even against reading, until it is done, and it needs room for the second copy. For the shop's 50 MB this is a second, for 500 GB it is an outage. It is a repair after an accident and not a routine. A normal `VACUUM` runs beside all reads and writes.

The accident can be avoided. Divide a change of a million rows into portions, and let the vacuum follow:

```sql
UPDATE orders SET status = status WHERE order_id BETWEEN 1 AND 100000;
VACUUM orders;
UPDATE orders SET status = status WHERE order_id BETWEEN 100001 AND 200000;
VACUUM orders;
UPDATE orders SET status = status WHERE order_id BETWEEN 200001 AND 300000;
VACUUM orders;
TABLE space;
```
```text
UPDATE 100000
VACUUM
UPDATE 100000
VACUUM
UPDATE 100000
VACUUM
 file  | live_rows | dead_rows |  free
-------+-----------+-----------+---------
 55 MB |   1000000 |         0 | 5107 kB
(1 row)
```

After three of ten portions the file has grown by 5 MB, and it stays there, since each portion fills the space that the one before has left. Portions have other advantages. The locks on the changed rows are released soon, a failure costs only one portion, and replicas can follow. The price is that the change is not made in one step. If the program stops in the middle, half of the orders are converted, so it must be able to go on where it was.

## When does it run?

In normal operation nobody types `VACUUM`. A background process, the autovacuum, looks every minute for tables with enough dead rows. The [limit](https://www.postgresql.org/docs/18/routine-vacuuming.html) for a table with $n$ rows is

$$
\min(50+0.2\cdot n,\ 100{,}000{,}000) .
$$

For the 500 products it is 150 dead rows, for the million orders 200,050. So a table may carry 20% of dead rows before anything happens, which is fine at this size. With 400 million order lines it means 80 million dead rows, 4 GB in our format, and then a long vacuum with much to do. For big tables with many updates lower the share, so that the cleaning comes more often and has less to do each time:

```sql
ALTER TABLE orders SET (autovacuum_vacuum_scale_factor = 0.02);
```

The autovacuum also slows itself down so as not to disturb the shop. It may spend 200 points and then sleeps for 2 ms. A page from memory costs 1 point, one from the disk 2, and one that it has to change 20 more. If every page has to be changed, this allows

$$
\frac{200}{2\text{ ms}}\cdot\frac{1}{21}\approx 4{,}800\text{ pages per second},
$$

which is 39 MB/s. A table of 50 GB full of dead rows then takes 22 minutes, without its indexes. If the vacuum cannot keep up with the changes, raise `autovacuum_vacuum_cost_limit` to 1,000 or 2,000. The frequent proposal to switch the autovacuum off because it "takes power" ends with the disaster of the next section, and sooner or later with a server that refuses all writes. For the vacuum has a second duty. The numbers of transactions are used in a circle, and it has to freeze old rows, that is, to mark them as visible for all, [before two billion transactions have passed](https://www.postgresql.org/docs/18/routine-vacuuming.html).

## The transaction that stops the cleaning

A row version may be removed only when nobody can see it any more. "Nobody" is meant for the whole database, and one forgotten session is enough. `A` is an analyst who has begun a transaction in the morning and gone for lunch. `B` is the shop.

```text
A> BEGIN ISOLATION LEVEL REPEATABLE READ;
BEGIN
A> SELECT count(*) FROM customers;
 count
-------
 50000
(1 row)
B> UPDATE products SET stock = stock;
UPDATE 500
B> VACUUM VERBOSE products;
...
tuples: 0 removed, 1000 remain, 500 are dead but not yet removable
...
VACUUM
B> SELECT state, age(backend_xmin) AS transactions_ago, query FROM pg_stat_activity WHERE backend_xmin IS NOT NULL AND pid <> pg_backend_pid();
        state        | transactions_ago |              query
---------------------+------------------+---------------------------------
 idle in transaction |                1 | SELECT count(*) FROM customers;
(1 row)
A> COMMIT;
COMMIT
B> VACUUM VERBOSE products;
...
tuples: 500 removed, 500 remain, 0 are dead but not yet removable
...
VACUUM
```

The first vacuum has done its work for nothing: 0 rows removed, 500 "dead but not yet removable". That the analyst has only read `customers` does not matter, because PostgreSQL cannot know what she will ask next. After her `COMMIT` the same command removes them all.

How bad is that? The program [`old_transaction.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/08_database_performance/old_transaction.py) sells the bestseller 10,000 times and counts the pages that a customer needs to look at its stock, by primary key, once without and once with such a session beside it:

<!-- run: postgres big varies: number -->
```console
$ python -m old_transaction
sales            0   2000   4000   6000   8000  10000   table
alone            5      3      3      3      3      3     5 pages
with an old      3     22     40     59     78     96    98 pages
```

![Pages needed to read one row against the number of sales: 3 when nothing else is open, growing steadily to about 100 beside an old transaction](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/08_database_performance/12_write_performance_vacuum_and_bloat_old.svg)

A lookup by primary key, the cheapest query there is, has become 30 times as expensive, and it gets worse with every sale. The index leads to old versions as well, and the database has to visit them all to find the one that counts. One harmless `SELECT` in a forgotten window has made the busiest page of the shop slow.

Which sessions are dangerous? In the default level READ COMMITTED a session that has only read and now sits idle in its transaction does no harm, because each statement sees its own state. But as soon as it has changed one row, or runs at REPEATABLE READ, or is still busy with a statement of three hours, everything that dies meanwhile has to stay. Backups with `pg_dump` and [replication slots](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/02_master_standby_replication.md) of a replica that is switched off have the same effect.

So watch the age of the oldest transaction with the query above, and set limits: `idle_in_transaction_session_timeout = '1min'` ends sessions that have forgotten their transaction. Long reports belong on a copy of the database. More vacuum does not help here at all, it only finds the same rows more often.

## Updates that leave the indexes alone

A new version has a new address, and every index of the table points to addresses. Does each update have to touch each index? Not if two conditions hold: no indexed column has changed, and the new version finds room on the same page as the old one. Then PostgreSQL chains the new version to the old one, and the index entries stay as they are. This is called a [HOT update](https://www.postgresql.org/docs/18/storage-hot.html), for "heap-only tuple". Such chains are even shortened in passing by the next query that visits the page, without waiting for the vacuum. That is why the bestseller above stayed at 3 pages.

The program [`update_cost.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/08_database_performance/update_cost.py) completes 100,000 open orders on five tables that differ in one thing each:

```console
$ python -m update_cost
table                    HOT updates   indexes before   after     log
full pages                      85 %           2.3 MB  2.3 MB   21 MB
10% of each page free          100 %           2.3 MB  2.3 MB   18 MB
index on order_date             85 %           3.0 MB  3.0 MB   23 MB
index on status                  0 %           3.0 MB  3.9 MB   35 MB
index on open orders             0 %           3.7 MB  3.7 MB   27 MB
```

On freshly filled pages there is no room, so the first updates have to move to other pages, and only the space they leave behind lets the later ones stay. With `fillfactor = 90` the table is filled to 90% only, is a tenth larger, and all updates are HOT. An index on `order_date` changes nothing, since the date stays the same.

An index on `status` is different. Every single update changes an indexed column, HOT becomes impossible, and *all* indexes get new entries, also the primary key. The log grows by two thirds. The last line may surprise you: a partial index `WHERE status = 'open'` is just as bad, although it contains no status, because its condition mentions the column. For the shop, whose orders are completed once and read many times, the [index on open orders](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/01_query_optimization_techniques.md) is worth it. For a column that changes every few seconds, such as a stock or a "last seen", think twice. Your own share stands in `pg_stat_user_tables`, as `n_tup_hot_upd` divided by `n_tup_upd`.

## What an index costs when writing

An `INSERT` has no such way out. It adds an entry to every index. How expensive that is depends less on the number of indexes than on the place where the entries go. The program [`insert_cost.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/08_database_performance/insert_cost.py) inserts the first 1,000 orders of a new day into the big table and measures the [write-ahead log](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/07_crash_recovery_in_databases.md), into which every change goes first and which is also what a replica receives:

<!-- run: postgres big varies: /[\d,]+ kB/ -->
```console
$ python -m insert_cost
indexes                     log records   whole pages     log
primary key                        2003             5     165 kB
+ (order_date)                     3031             8     251 kB
+ (status, order_date)             4047            10     335 kB
+ (customer_id)                    5033           702   5,555 kB
```

The orders themselves are 46 kB. With the primary key alone the log grows by about 170 kB. That is one record of 70 bytes for each row, one for each entry in the index, and a few whole pages. The indexes that begin with the date or the status add a third and a fourth record, but little else. All new entries go to the same place, the end of the index, and the same few pages take them all.

The index on the customer multiplies the log by more than 16. A thousand customers are spread over the whole index of about 970 pages, and most entries meet a page of their own. The first time a page is changed after a checkpoint, PostgreSQL copies the *whole* page into the log, so that a page half written in a power failure can be repaired. With $m$ random entries in $p$ pages one expects

$$
p\left(1-e^{-m/p}\right)=970\left(1-e^{-1000/970}\right)\approx 620
$$

different pages. The measurement shows about 690, since our customer numbers are spread a little more evenly than chance would do it. So an index entry of 16 bytes costs 8 kB. The same happens with random identifiers such as UUID version 4 as primary keys. If the log is your bottleneck, longer intervals between checkpoints (`max_wal_size`) reduce the number of such copies, at the price of a longer recovery after a crash.

None of this is an argument against the index on the customer. Without it, every account page reads a million orders. It is an argument for knowing which indexes are used, since the unused ones cost the same.

## Deleting old orders

After ten years the orders of the first year may go. A `DELETE` writes a mark on every row and an entry into the log, and leaves the space to the vacuum:

<!-- run: postgres big varies: number -->
```sql
CREATE TABLE orders_2023 AS SELECT * FROM orders WHERE order_date < '2024-01-01';
SELECT pg_current_wal_insert_lsn() AS start \gset
DELETE FROM orders_2023;
VACUUM orders_2023;
SELECT pg_size_pretty(pg_wal_lsn_diff(pg_current_wal_insert_lsn(), :'start')) AS log_of_delete;

SELECT pg_current_wal_insert_lsn() AS start \gset
DROP TABLE orders_2023;
SELECT pg_size_pretty(pg_wal_lsn_diff(pg_current_wal_insert_lsn(), :'start')) AS log_of_drop;
```
```text
SELECT 263588
DELETE 263588
VACUUM
 log_of_delete
---------------
 15 MB
(1 row)

DROP TABLE
 log_of_drop
-------------
 1520 bytes
(1 row)
```

Dropping the table is thousands of times cheaper, because nobody looks at the rows. If the orders are [partitioned](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/02_partitioning.md) by year, the old year is a table of its own, and this is how one gets rid of it. Without partitions delete in portions, as above.

Many shops never delete but set a column `deleted_at`. That is convenient for undoing a mistake, but the rows stay in every page and every index. Partial indexes with `WHERE deleted_at IS NULL` keep at least the indexes small, and a job that moves old rows to an archive does the rest.

Whatever changes many rows is not finished when the table is done. A million changed rows are also a million entries for the replicas and a million events for a search index or a data warehouse that listens to the changes. Do it in portions, watch how far the replicas are behind, and pause when they fall back.

## Other databases

The versions have to live somewhere. MySQL's InnoDB changes the row in its place and keeps what is needed to rebuild the old version in a separate [undo log](https://dev.mysql.com/doc/refman/9.7/en/innodb-multi-versioning.html), which is cleaned by the "purge". There a long transaction makes the undo log grow. SQLite keeps the emptied pages in the file, and its [`VACUUM`](https://www.sqlite.org/lang_vacuum.html) rebuilds the whole file like PostgreSQL's `VACUUM FULL`. Cassandra writes a [tombstone](https://cassandra.apache.org/doc/latest/cassandra/managing/operating/compaction/tombstones.html) for a deleted row, and both disappear when files are merged, by default not before ten days. Everywhere the same three questions are worth asking: where do old versions go, who cleans them up, and what can stop the cleaner?

## Questions

<details>
<summary>1. A table has 10 million rows, of which 300,000 are updated each day, evenly distributed. How often does the autovacuum run with the default settings, and how many dead rows are there at most?</summary>

The limit is $50+0.2\cdot 10{,}000{,}000=2{,}000{,}050$ dead rows, so it runs about every seven days, and the table carries up to 20% of dead rows. If the updates are HOT, many dead versions are removed in passing, and it may take much longer. With a scale factor of 0.02 it runs more than once in 16 hours and has a tenth to do.

</details>

<details>
<summary>2. The report on the big table is slow. A colleague runs <code>VACUUM</code>, and afterward the table has the same size and the report the same speed. Was it useless?</summary>

No. The space is free for new rows now, so the table will not grow further, and queries that only need an index can skip the visit to the table for the cleaned pages. But the report reads all pages, whether they are full or empty. Only a rewritten table makes it faster, or time: if many new rows arrive, they will fill the holes.

</details>

<details>
<summary>3. An index on <code>products (stock)</code> would speed up the page "almost sold out". What does it do to the sale of a book?</summary>

Every sale changes the stock, so no sale can be a HOT update any more. Each one writes new entries into the primary key and into the new index, and the old versions wait for the vacuum. For 500 products one can read the whole table, five pages, in less time than the discussion takes. No index is the best answer here.

</details>

<details>
<summary>4. After deleting 90% of the rows the file of a table is as large as before, but in another case it became empty after the <code>VACUUM</code>. What makes the difference?</summary>

The place of the remaining rows. `VACUUM` can cut off pages at the end of the file if they are completely empty. If all rows were deleted, or the newest ones at the end, the file shrinks. If a few rows survive on every page, no page is empty, and nothing can be cut off.

</details>
