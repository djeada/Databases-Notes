# ClickHouse

The owner of the bookshop wants to know how many copies of *SQL Practice* have been sold in three years. The table of order lines has 1.8 million rows. PostgreSQL without a suitable index [reads all of it](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/02_row_based_vs_column_based_databases.md#two-questions), 11,632 pages or 95 MB. ClickHouse can answer the same question from 131 kB. It can also need 14.6 MB for it, a hundred times as much, and the only difference is one line in the `CREATE TABLE`.

ClickHouse is a column store with a server around it, made for questions of this kind over billions of rows. Why columns help is explained in [Row Storage and Column Storage](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/02_row_based_vs_column_based_databases.md). This note is about the rest: what that one line decides, and what you give up for the speed.

## A sorted pile

We create the table and fill it from a file. `OPTIMIZE` puts it into its final form, and why that is necessary will become clear below. Then the first question is not that of the owner but one that a shop asks all day, the total of one order:

<!-- run: clickhouse big -->
```sql
CREATE TABLE order_items (
    order_id         UInt32,
    line_number      UInt8,
    product_id       UInt32,
    quantity         UInt32,
    unit_price_cents UInt32
) ENGINE = MergeTree ORDER BY (order_id, line_number);

INSERT INTO order_items SELECT * FROM file('big_shop/order_items.csv');
OPTIMIZE TABLE order_items FINAL;
SELECT sum(quantity * unit_price_cents) / 100 AS total FROM order_items WHERE order_id = 500000;
```
```text
Ok.

Ok.

Ok.

┌─total─┐
│  77.8 │
└───────┘
read: 8,192 rows, 48.90 kB
```

The last line is the report of the server on its work. An order has one to five lines, and it read 8,192 rows to find them. That is no accident but the smallest amount it can read.

The `ORDER BY` in the table definition is the line that matters. The rows are kept sorted by it, each column in a file of its own. Every 8,192 rows form a **granule**, and for each granule the server remembers only the key of its first row. This list is the primary index. It is **sparse**: it does not know where a row is, only in which granule it must be if it exists.

$$
\frac{1{,}820{,}490\ \text{rows}}{8{,}192}=222.2\quad\rightarrow\quad 223\ \text{granules}.
$$

How large is it, and what does it achieve?

```sql
SELECT rows, marks, primary_key_size AS index_bytes FROM system.parts
WHERE table = 'order_items' AND active;
SELECT trim(explain) AS plan
FROM (EXPLAIN indexes = 1 SELECT count() FROM order_items WHERE order_id = 500000)
WHERE explain LIKE '%Granules: %/%' OR explain LIKE '%Search%';
```
```text
┌────rows─┬─marks─┬─index_bytes─┐
│ 1820490 │   224 │         918 │
└─────────┴───────┴─────────────┘
read: 1 rows, 44 B

┌─plan────────────────────────────┐
│ Granules: 1/223                 │
│ Search Algorithm: binary search │
└─────────────────────────────────┘
read: 21 rows, 736 B
```

There are 223 granules and one more mark for the end. With a binary search, eight steps lead to the right one, since $2^8=256$. The whole index has less than a kilobyte and always fits into memory. For comparison, a B-tree has an entry for every single row, and in PostgreSQL the primary key of this table [takes 39 MB](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/03_primary_key_vs_secondary_key.md). With a billion rows the ClickHouse index has 122,000 entries, and it still fits into memory without any trouble. The price is paid when one looks for a single row. Then 8,191 others are read along with it.

## The order is the design

Now the question of the owner. How many copies of book 20?

```sql
SELECT sum(quantity) FROM order_items WHERE product_id = 20;
```
```text
┌─sum(quantity)─┐
│         13422 │
└───────────────┘
read: 1,820,490 rows, 14.56 MB
```

All rows were read, two columns of four bytes each, $1{,}820{,}490\cdot 8=14.6$ MB. The index was of no help. It is sorted by the order number, and book 20 has been bought at all times, so it can be in any granule. In PostgreSQL one would add a second index now. Here one asks a different question: is this the right order for the rows? The owner always asks about books and months, never about a single order. So we make a table for him, with the date from the table `orders`, sorted by the book:

```sql
CREATE TABLE orders (order_id UInt32, customer_id UInt32, order_date Date, status String)
ENGINE = MergeTree ORDER BY order_id;
INSERT INTO orders SELECT * FROM file('big_shop/orders.csv');

CREATE TABLE sales (
    product_id       UInt32,
    order_date       Date,
    order_id         UInt32,
    quantity         UInt32,
    unit_price_cents UInt32
) ENGINE = MergeTree ORDER BY (product_id, order_date, order_id);

INSERT INTO sales
SELECT product_id, order_date, order_id, quantity, unit_price_cents
FROM order_items JOIN orders USING (order_id);
OPTIMIZE TABLE sales FINAL;

SELECT sum(quantity) FROM sales WHERE product_id = 20;
SELECT sum(quantity) FROM sales WHERE product_id = 20 AND order_date >= '2025-12-01';
```
```text
Ok.

Ok.

Ok.

Ok.

Ok.

┌─sum(quantity)─┐
│         13422 │
└───────────────┘
read: 16,384 rows, 131.07 kB

┌─sum(quantity)─┐
│           687 │
└───────────────┘
read: 8,192 rows, 57.60 kB
```

Two granules in place of 223. All sales of the book are neighbors, and for a single month one granule is enough. The question of the shop, on the other hand, is now the expensive one:

```sql
SELECT sum(quantity) FROM sales WHERE order_id = 500000;
```
```text
┌─sum(quantity)─┐
│             2 │
└───────────────┘
read: 1,820,490 rows, 7.33 MB
```

![The 223 granules of the table as small squares, twice. Sorted by the order number, all of them have to be read for one book. Sorted by the book, two are enough](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/12_database_engines/13_clickhouse_granules.svg)

So one begins a table in ClickHouse with a list of the questions, and puts the columns that appear in nearly every `WHERE` first into the `ORDER BY`. If there are two kinds of questions, there may be two tables. The [rules for composite indexes](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/07_composite_indexes_and_column_order.md) hold here too, only that there is just one index and the table itself follows it.

The order has a second effect, and it is easily overlooked. How much space do the columns take, in kilobytes, before and after compression?

```sql
SELECT table, name AS column, round(data_uncompressed_bytes / 1000) AS plain,
       round(data_compressed_bytes / 1000) AS packed
FROM system.columns WHERE database = 'shop' AND table IN ('order_items', 'sales')
ORDER BY table, position;
```
```text
┌─table───────┬─column───────────┬─plain─┬─packed─┐
│ order_items │ order_id         │  7282 │   4056 │
│ order_items │ line_number      │  1820 │   1061 │
│ order_items │ product_id       │  7282 │   5250 │
│ order_items │ quantity         │  7282 │   1523 │
│ order_items │ unit_price_cents │  7282 │   5298 │
│ sales       │ product_id       │  7282 │     35 │
│ sales       │ order_date       │  3641 │   1121 │
│ sales       │ order_id         │  7282 │   7313 │
│ sales       │ quantity         │  7282 │   1523 │
│ sales       │ unit_price_cents │  7282 │     36 │
└─────────────┴──────────────────┴───────┴────────┘
read: 10 rows, 705 B
```

`product_id` has shrunk from 5,250 kB to 35. Sorted by the book, the column consists of 9,287 times the number 20, then 915 times the number 30, and so on, and that is quickly said. The price follows, because each book always costs the same. The order number has become more expensive, since its neighbors no longer resemble each other. In total the second table has 10.0 MB and the first 17.2, although the second has a date as well.

![Compressed size of each column in the two tables. In the one sorted by the order number, product and price are the largest columns; in the one sorted by the book they have almost vanished, and the order number dominates](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/12_database_engines/13_clickhouse_columns.svg)

## Each INSERT is a folder

Every page view on the website is to be counted as well. A program that is used to PostgreSQL sends an `INSERT` for each. We do this a hundred times, and tell the server for the moment not to tidy up:

```sql
CREATE TABLE views (seen DateTime, product_id UInt32) ENGINE = MergeTree ORDER BY seen;
SYSTEM STOP MERGES views;
CREATE VIEW parts AS
SELECT count() AS parts, sum(rows) AS rows, sum(files) AS files, sum(bytes_on_disk) AS bytes
FROM system.parts WHERE table = 'views' AND active;
```

<!-- run: clickhouse big varies: /\d{4,5} │/ -->
```console
$ for n in $(seq 100); do echo "INSERT INTO shop.views VALUES (now(), $n);"; done > views.sql
$ clickhouse client --queries-file views.sql
$ clickhouse client -q "SELECT * FROM shop.parts FORMAT PrettyCompact"
┌─parts─┬─rows─┬─files─┬─bytes─┐
│   100 │  100 │   600 │ 72399 │
└───────┴──────┴───────┴───────┘
$ clickhouse client -q "SYSTEM START MERGES shop.views; OPTIMIZE TABLE shop.views FINAL"
$ clickhouse client -q "SELECT * FROM shop.parts FORMAT PrettyCompact"
┌─parts─┬─rows─┬─files─┬─bytes─┐
│     1 │  100 │     6 │  2014 │
└───────┴──────┴───────┴───────┘
```

A hundred rows of eight bytes became 600 files. The sorted files of a table are never changed, so each `INSERT` creates a new folder, a **part**, with its own columns and its own little index. In the background the server merges small parts into larger ones, much as [Cassandra](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/11_cassandra.md) does with its files. `OPTIMIZE ... FINAL` forces that and has made one part out of a hundred, which takes a small fraction of the space.

If the parts come faster than they can be merged, every query has to look into thousands of them. ClickHouse defends itself. From 1,000 parts on it slows the writers down, and from 3,000 on it refuses, with the error "too many parts". The manual recommends [10,000 to 100,000 rows](https://clickhouse.com/docs/optimize/bulk-inserts) for an `INSERT`, and about one such statement per second. So page views are collected before they are written, in the program or in a queue. Or one lets the server do it with [`async_insert`](https://clickhouse.com/docs/optimize/asynchronous-inserts). It then gathers small inserts for a fraction of a second and writes them together.

## Twice the same key

Whoever comes from another database will be caught by this at some point. The word is the same, the meaning is not:

<!-- run: clickhouse big -->
```sql
CREATE TABLE products (product_id UInt32, title String, price_cents UInt32)
ENGINE = MergeTree PRIMARY KEY product_id;
INSERT INTO products VALUES (20, 'SQL Practice', 2500);
INSERT INTO products VALUES (20, 'SQL Practice', 2500);
SELECT * FROM products;
```
```text
Ok.

Ok.

Ok.

┌─product_id─┬─title────────┬─price_cents─┐
│         20 │ SQL Practice │        2500 │
│         20 │ SQL Practice │        2500 │
└────────────┴──────────────┴─────────────┘
read: 2 rows, 42 B
```

A `PRIMARY KEY` in ClickHouse is a statement about the order and promises nothing. How should it? In order to refuse the second row, the server would have to look for the first one with every insert, and the sparse index cannot do that cheaply. So if a program repeats an insert after a lost connection, the sales may be counted twice.

There is a kind of table that throws away older rows with the same key, `ReplacingMergeTree`. But it does this only while merging, and [nobody knows when](https://clickhouse.com/docs/engines/table-engines/mergetree-family/replacingmergetree) that happens. The price of the book goes up:

```sql
CREATE TABLE prices (product_id UInt32, price_cents UInt32, changed DateTime)
ENGINE = ReplacingMergeTree(changed) ORDER BY product_id;
SYSTEM STOP MERGES prices;
INSERT INTO prices VALUES (20, 2500, '2025-01-01 10:00:00');
INSERT INTO prices VALUES (20, 2700, '2025-02-01 10:00:00');
SELECT * FROM prices ORDER BY changed;
SELECT * FROM prices FINAL;
```
```text
Ok.

Ok.

Ok.

Ok.

┌─product_id─┬─price_cents─┬─────────────changed─┐
│         20 │        2500 │ 2025-01-01 10:00:00 │
│         20 │        2700 │ 2025-02-01 10:00:00 │
└────────────┴─────────────┴─────────────────────┘
read: 2 rows, 24 B

┌─product_id─┬─price_cents─┬─────────────changed─┐
│         20 │        2700 │ 2025-02-01 10:00:00 │
└────────────┴─────────────┴─────────────────────┘
read: 2 rows, 24 B
```

Without the word `FINAL` you may see both, with it the server merges while it reads. Another way is to write queries so that they do not care, for instance `argMax(price_cents, changed)`, the price that belongs to the latest change.

There are no foreign keys, no `CHECK` across tables, and no transactions over several statements as one knows them from PostgreSQL. A single `INSERT` of [one block](https://clickhouse.com/docs/guides/developer/transactional) arrives completely or not at all. That is enough for a copy of the data from which reports are made. It is not enough for the shop itself.

## One copy instead of two

A customer calls and corrects his order, one copy instead of two. In PostgreSQL that is a matter of [one page](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/12_write_performance_vacuum_and_bloat.md). Here the classic way is a **mutation**, and the log of the parts shows what it did:

<!-- run: clickhouse big varies: /\d+\.\d+ MB/ -->
```console
$ clickhouse client -q "ALTER TABLE shop.sales UPDATE quantity = 1 WHERE order_id = 500000 SETTINGS mutations_sync = 1"
$ clickhouse client -q "SYSTEM FLUSH LOGS"
$ clickhouse client -q "SELECT event_type, read_rows, rows AS written_rows, formatReadableDecimalSize(size_in_bytes) AS part_size FROM system.part_log WHERE table = 'sales' AND event_type = 'MutatePart' FORMAT PrettyCompact"
┌─event_type─┬─read_rows─┬─written_rows─┬─part_size─┐
│ MutatePart │   1820490 │      1820490 │ 10.04 MB  │
└────────────┴───────────┴──────────────┴───────────┘
```

For one number the server went through 1.8 million rows and wrote the changed column anew, together with a new part around it. It works like this because the file is compressed and sorted, and nothing in it can be replaced in place. One such correction in the evening does no harm. One for every order would be the end of the server. Newer versions also have an `UPDATE` that writes only [a small patch](https://clickhouse.com/docs/sql-reference/statements/update), which is applied when reading. It is marked as beta and has to be prepared when the table is created.

Deleting is cheap if whole months go. With `PARTITION BY toYYYYMM(order_date)` the parts of different months never mix, and `ALTER TABLE sales DROP PARTITION 202301` removes folders and touches no row. But partitions are meant for that and not for speed. If you divide by day and by customer, you get thousands of tiny parts and the problem from above. [Partitioning](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/02_partitioning.md) has more about the choice.

## When does it pay?

Let us calculate with what we have measured. In PostgreSQL a line takes 52 bytes, and for a sum all of them have to be read. In `sales` the quantity takes $1{,}523{,}000/1{,}820{,}490=0.84$ bytes. If the disk delivers 1 GB per second:

| order lines | PostgreSQL reads | takes | ClickHouse reads | takes |
|---:|---:|---:|---:|---:|
| 1.8 million | 95 MB | 0.1 s | 1.5 MB | 0.002 s |
| 100 million | 5.2 GB | 5 s | 84 MB | 0.08 s |
| 10 billion | 520 GB | 9 min | 8.4 GB | 8 s |

The bookshop is in the first line. It takes PostgreSQL a tenth of a second, and nobody notices the difference. For such a shop a second system is only work: the data have to be copied, the copy is late, and somebody has to look after another server. In the second line a [materialized view](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/04_materialized_views.md) may still help, if the questions are always the same. In the third line, with page views, measurements or logs, and with people who think up new questions while they wait, there is no way around a column store.

ClickHouse is then the copy and not the original. The orders are written in PostgreSQL, with keys, checks and transactions, and travel from there in batches.

To try all this, start the server with the [compose file](https://github.com/djeada/Databases-Notes/blob/main/scripts/clickhouse/docker-compose.yml) in this repository. Its ports are bound to `127.0.0.1` and can be reached from this computer only.

## Questions

<details>
<summary>1. A table has 50 billion rows of page views. How many entries does its primary index have, and how many steps does the search for one key take?</summary>

$50\cdot 10^9/8{,}192=6.1$ million entries. With keys of 8 bytes that is about 49 MB, which fits into memory. A binary search takes 23 steps, because $2^{23}=8.4$ million. After that at least one granule of 8,192 rows has to be read and unpacked, for each column that the query mentions.
</details>

<details>
<summary>2. The table is sorted by product and date. Is it of any use for the question about the sales of all books in December 2025?</summary>

Some. December lies at the end of the block of each book, so the server can skip granules that contain only older dates of one book:

```sql
SELECT count() FROM sales WHERE order_date >= '2025-12-01';
```
```text
┌─count()─┐
│   99890 │
└─────────┘
read: 1,206,090 rows, 2.41 MB
```

It has read two thirds of the rows, although December is only 5% of them. There are 500 books and only 223 granules, so most granules contain the end of some book. If the question is important, the date belongs first, or the owner gets a second table.
</details>

<details>
<summary>3. A colleague wants to sort the table by a random number for each row, so that "the load is spread evenly". What happens to the size and to the queries?</summary>

Both get worse. Neighbors no longer have anything in common, so every column compresses as badly as the order number did after re-sorting. And no `WHERE` can exclude a granule, since each contains a bit of everything. Every query reads the whole column.
</details>

<details>
<summary>4. Why does the server not simply check for duplicates when merging, and report an error?</summary>

At that time the customer has been gone for a long time. His `INSERT` was confirmed when the part was written, perhaps an hour before. A check that is to refuse something has to take place before the confirmation, and then it needs an index that finds single rows. This is exactly what ClickHouse has saved.
</details>
