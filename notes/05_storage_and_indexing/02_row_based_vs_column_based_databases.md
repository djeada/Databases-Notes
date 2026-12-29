# Row Storage and Column Storage

Two people ask the bookshop a question. A customer wants to see order 500,000, and the owner wants to know how many books have been sold in all. Both answers fit on a slip of paper. For the first one PostgreSQL reads 33 kB. For the second it reads 95 MB.

If the same data are stored in the other way, by columns, the owner's question needs 0.5 MB, two hundred times less. The customer's question then needs twenty times more. This note shows where the factor of two hundred comes from, step by step, and why no arrangement is good for both.

## Two questions

The books sold are in the table `order_items`, one row for each line of an order, with five integers: the order, the number of the line, the product, the quantity and the price of one copy. The big shop has 1.8 million such lines.

<!-- run: postgres big varies: /hit=\d+ read=\d+|(hit|read)=\d{5}/ -->
```sql
SET max_parallel_workers_per_gather = 0;
SELECT * FROM order_items WHERE order_id = 500000;
SELECT sum(quantity) FROM order_items;
EXPLAIN (ANALYZE, COSTS OFF, TIMING OFF, SUMMARY OFF) SELECT * FROM order_items WHERE order_id = 500000;
EXPLAIN (ANALYZE, COSTS OFF, TIMING OFF, SUMMARY OFF) SELECT sum(quantity) FROM order_items;
```
```text
SET
 order_id | line_number | product_id | quantity | unit_price_cents
----------+-------------+------------+----------+------------------
   500000 |           1 |       1410 |        1 |             5290
   500000 |           2 |       1290 |        1 |             2490
(2 rows)

   sum
---------
 2640926
(1 row)

                                 QUERY PLAN
-----------------------------------------------------------------------------
 Index Scan using order_items_pkey on order_items (actual rows=2.00 loops=1)
   Index Cond: (order_id = 500000)
   Index Searches: 1
   Buffers: shared hit=4
(4 rows)

                           QUERY PLAN
----------------------------------------------------------------
 Aggregate (actual rows=1.00 loops=1)
   Buffers: shared hit=2397 read=9235
   ->  Seq Scan on order_items (actual rows=1820490.00 loops=1)
         Buffers: shared hit=2397 read=9235
(4 rows)
```

`Buffers` counts pages of 8 kB, whether they were in memory (`hit`) or not (`read`). Four pages are enough for the order, three of the index and one of the table, since its lines lie next to each other. The sum needs every page of the table, 11,632 of them.

PostgreSQL, MySQL and SQLite are **row stores**. They put all columns of a row together and row after row on a page. That is what the customer needs. It is also what the shop needs when it takes an order, because then a few complete rows are written. But the owner wants four bytes of each row and gets all 52, which are 24 bytes of administration, 20 bytes for the five numbers, 4 for a pointer and 4 of padding. (The note on [database pages](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/04_database_pages.md) counts them one by one.)

![A page of the table with the quantities marked: in the row store they are 4 of every 52 bytes and lie scattered over the whole page, in the column store the same 157 quantities are one block](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/05_storage_and_indexing/02_row_based_vs_column_based_databases_page.svg)

## Turning the table by 90 degrees

A **column store** puts all quantities together, then all prices, and so on. The third quantity, the third price and the third product belong to the same line, so the position replaces the row, and no pointer and no header is needed for it.

The sum now reads one column of $1{,}820{,}490\cdot4$ bytes, or 7.3 MB. That is the first step, a factor of $52/4=13$.

The second step is that the numbers in one column resemble each other. There are only six different quantities, 1 to 6. If they are numbered, three bits are enough for each instead of 32. We write the table into a file in the format **Parquet**, which is used by many analytical systems, and look into its list of contents. The tool is DuckDB, a column store that runs inside a program as SQLite does:

<!-- run: python big -->
```python
import duckdb

db = duckdb.connect()
db.execute("SET threads = 1")
db.execute("""
    CREATE TABLE order_items (
        order_id INTEGER NOT NULL, line_number INTEGER NOT NULL, product_id INTEGER NOT NULL,
        quantity INTEGER NOT NULL, unit_price_cents INTEGER NOT NULL
    )""")
db.execute("INSERT INTO order_items SELECT * FROM read_csv('big_shop/order_items.csv')")
db.execute("COPY order_items TO 'order_items.parquet'")

print(db.sql("""
    SELECT path_in_schema AS name, any_value(encodings) AS encoding, count(*) AS pieces,
           sum(total_compressed_size) AS bytes,
           round(8 * sum(total_compressed_size) / sum(num_values), 1) AS bits_per_value
    FROM parquet_metadata('order_items.parquet') GROUP BY name ORDER BY min(column_id)"""))
```
```text
┌──────────────────┬──────────────────┬────────┬─────────┬────────────────┐
│       name       │     encoding     │ pieces │  bytes  │ bits_per_value │
│     varchar      │     varchar      │ int64  │ int128  │     double     │
├──────────────────┼──────────────────┼────────┼─────────┼────────────────┤
│ order_id         │ PLAIN            │     15 │ 4583109 │           20.1 │
│ line_number      │ PLAIN_DICTIONARY │     15 │  539960 │            2.4 │
│ product_id       │ PLAIN_DICTIONARY │     15 │ 2086221 │            9.2 │
│ quantity         │ PLAIN_DICTIONARY │     15 │  458748 │            2.0 │
│ unit_price_cents │ PLAIN_DICTIONARY │     15 │ 1837474 │            8.1 │
└──────────────────┴──────────────────┴────────┴─────────┴────────────────┘
```

The quantities take 459 kB, or two bits each. In the **dictionary** encoding the file holds a list of the different values, and in place of each value its number in the list. The 500 products need 9 bits, since $2^9=512$, and the 148 different prices 8. A general compression on top of that turns the three bits of the quantity into two.

Is that good? 85% of the lines have quantity 1, and 3% each of the others. Shannon's formula says how many bits per value a perfect code needs when the values follow each other at random:

$$
-0.85\log_2 0.85-5\cdot0.03\log_2 0.03=0.20+0.76=0.96 .
$$

So there would be another factor of two to gain, but not more.

Both steps together make $13\cdot32/2=208$. The table in PostgreSQL has 95.3 MB, the column in the Parquet file 0.459 MB, and $95.3/0.459=208$. This is the whole secret of the factor of two hundred: 13 because the other columns stay where they are, and 16 because equal things lie together.

The column `order_id` compresses badly with 20 bits, because each number occurs only once or a few times. But the numbers grow, and the difference from one line to the next is 0 or 1. An encoding that stores [the differences](https://parquet.apache.org/docs/file-format/data-pages/encodings/) needs about one bit, and in a test the column shrank from 4.6 MB to 0.24. Column stores choose the encoding for each column separately, which would be impossible if the columns were mixed.

## Measuring it

The program [`bytes_read.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/05_storage_and_indexing/bytes_read.py) stores `order_items` in four files and counts the bytes that five questions read: the sum of the quantity, the turnover (quantity times price), the sums of all five columns, everything about order 500,000, and the copies sold of product 20.

```console
$ python -m bytes_read big_shop
kilobytes read         one column  two columns  all columns    one order  one product
SQLite                     35,807       35,807       35,807           29       35,807
DuckDB                      3,932        7,602        8,651        1,049        4,194
Parquet                       475        2,313        9,522          660        2,577
Parquet by product            477          481        8,459        8,459           49
```

SQLite is a row store, more tightly packed than PostgreSQL, but the rule is the same: whatever one wants to know about all rows costs the whole table, 36 MB. In the column stores the price depends on the columns that a question names. That is why `SELECT *`, a mere bad habit in a row store, is an expensive mistake in a column store.

DuckDB's own format reads more than Parquet here. It keeps the data in blocks of 256 kB, in which pieces of several columns can lie together, and it always reads whole blocks. In return the file can be changed, as we shall see.

![Kilobytes read for one column, all columns and one order in PostgreSQL, SQLite, DuckDB and Parquet, on a logarithmic axis: for one column Parquet reads 0.5 MB and PostgreSQL 95 MB, for one order PostgreSQL reads 33 kB and Parquet 660 kB](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/05_storage_and_indexing/02_row_based_vs_column_based_databases_bytes.svg)

Now the customer. SQLite reads 29 kB for order 500,000, Parquet 660 kB. Why not everything, since there is no index? A Parquet file is cut into pieces of 122,880 rows or a little more, called row groups, and for each piece and column the smallest and the largest value are written down:

```python
print(db.sql("""
    SELECT row_group_id, row_group_num_rows AS rows,
           stats_min_value::INTEGER AS first_order, stats_max_value::INTEGER AS last_order
    FROM parquet_metadata('order_items.parquet') WHERE path_in_schema = 'order_id'
    AND row_group_id BETWEEN 5 AND 8 ORDER BY row_group_id"""))
```
```text
┌──────────────┬────────┬─────────────┬────────────┐
│ row_group_id │  rows  │ first_order │ last_order │
│    int64     │ int64  │    int32    │   int32    │
├──────────────┼────────┼─────────────┼────────────┤
│            5 │ 122880 │      337046 │     404449 │
│            6 │ 122880 │      404449 │     472017 │
│            7 │ 122880 │      472017 │     539534 │
│            8 │ 122880 │      539535 │     606879 │
└──────────────┴────────┴─────────────┴────────────┘
```

Order 500,000 can only be in one of the fifteen pieces, and the others are skipped. But of this one piece all five columns have to be read and unpacked, more than a hundred thousand lines, in order to put two of them together again. An index that leads to a single row would not help much, because a compressed block can only be unpacked as a whole.

## The order of the rows

The same small list decides whether a condition is cheap. Product 20 is sold every day, so it occurs in all fifteen pieces. Nothing can be skipped, and the question reads two complete columns, 2.6 MB. For the last line of the output above the file was sorted by product before it was written. Now all lines of product 20 lie in one piece, and 49 kB are enough. The turnover profits as well, 0.5 MB instead of 2.3, because equal prices now lie together and shrink to almost nothing.

The price is paid by the customer. The numbers of the orders are now in disorder, every piece contains small and large ones, and the search for order 500,000 reads 8.5 MB, practically the whole file.

In a column store the sorting does the work that indexes do in a row store, and there is only one sorting for each copy of the data. Most tables of this kind are sorted by time, because most reports ask for a period. That is why [ClickHouse](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/13_clickhouse.md) asks for a sorting key when a table is created.

## The price is paid when writing

A customer calls, he wants two copies and not one, and the quantity in one line changes from 1 to 2. In PostgreSQL that touches one page of the table, which lies ready in memory, and adds a note to the log. In a column store the number sits inside a compressed block. DuckDB, too, first writes a note into its log. But at the next checkpoint, the moment when changes move from the log into the file, it has to pack the block again:

<!-- run: python big varies: /\d+ bytes/ -->
```python
from pathlib import Path


def written():
    return int(Path("/proc/self/io").read_text().split()[3])


shop = duckdb.connect("shop.duckdb")
shop.execute("CREATE TABLE order_items AS FROM 'order_items.parquet'")
shop.execute("CHECKPOINT")

for statement in (
    "UPDATE order_items SET quantity = 2 WHERE order_id = 500000 AND line_number = 1",
    "CHECKPOINT",
):
    before = written()
    shop.execute(statement)
    print(f"{written() - before:>8} bytes written by {statement[:27]}")
```
```text
     181 bytes written by UPDATE order_items SET quan
  528444 bytes written by CHECKPOINT
```

Half a megabyte for one number. A Parquet file cannot be changed at all, one can only write a new one. If a shop with ten orders per second packed each of them at once, it would write several megabytes per second for a few hundred bytes of news. If the same column store gets a million lines together, it packs them once, and nothing is wasted.

So every column store that accepts single rows collects them first in something else. In SQL Server a table with a [columnstore index](https://learn.microsoft.com/en-us/sql/relational-databases/indexes/columnstore-indexes-overview) puts new rows into an ordinary B-tree, the deltastore, and packs them into columns when about a million have come together. A deleted row is only marked. A query has to look in both places and put the results together. The same product can also keep a table by rows and a second copy of some columns by columns, up to date at every moment. That is convenient, and every order then pays for both.

## Why the calculation is faster as well

Reading less is only one half. In a row store the database goes from row to row. For each it checks whether the row is visible, finds the place of the fourth column, takes out the number and hands it to the addition. In a column store there is an array of numbers. DuckDB works on [2,048 values at a time](https://duckdb.org/docs/2.0/internals/vector.html) in one short loop, which modern processors execute several values at a time. This is called **vectorized** execution. In a test with a single processor core and all data in memory PostgreSQL needed about 100 ms for the sum and DuckDB 3 ms.

## Two words that sound the same

Cassandra and HBase are often called wide-column databases, and they are not column stores in the sense of this note. They keep the data of one key together, as a row store does, and are built for fetching and writing single keys on many servers. The name comes from the idea that rows may have very many and different columns, and in [HBase](https://hbase.apache.org/docs/datamodel) they still may. The owner's question would have to go through every key there too. They have a [note of their own](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/07_wide_column_modeling.md).

## What should the shop do?

Work with many short transactions, such as orders, payments and changes of address, is called **OLTP**, online transaction processing. Reports over many rows are called **OLAP**, online analytical processing. The first belongs in a row store and the second, if it gets large, in a column store.

*If it gets large* is the important part. The shop has 95 MB of order lines, and the owner's question takes a tenth of a second. A second system would be a waste. With a hundred times as many lines it would be 9.5 GB and ten seconds or more, for each question, and at the same time the report would push the pages of the current orders out of the memory. That is the time to copy the data every night into Parquet files or a [warehouse](https://github.com/djeada/Databases-Notes/blob/main/notes/13_big_data/01_data_warehousing.md). The copy has its own price. Somebody has to build it and watch over it, and the reports show the shop as it was last night. For the question how many books have been sold that is good enough. For the question whether one copy of *SQL Practice* is left it is not, and that one should always go to the row store.

## Questions

<details>
<summary>1. The table <code>orders</code> has a million rows, sorted by date, from 1,096 different days. How much space does the column <code>order_date</code> need in a column store?</summary>

As plain dates of 4 bytes it would be 4 MB, and with a dictionary of 1,096 days, 11 bits for each row, still 1.4 MB. But all rows of one day stand together. It is enough to write each day once, together with the number of times it is repeated, which is called run-length encoding. With some 8 bytes for each of the 1,096 runs that makes about 9 kB. A test with Parquet gave 8 kB. In PostgreSQL the same column costs 4 MB, and one finds it scattered over the 52 MB of the table.

</details>

<details>
<summary>2. In PostgreSQL somebody creates an index on <code>order_items (quantity)</code>. The index has all quantities and is much smaller than the table. Does that make a column store?</summary>

For this one question nearly. In a test the index had 1,543 pages, 12.6 MB, and PostgreSQL could add up the quantities from it without visiting the table, with an eighth of the reading. But next to each value the index keeps the address of its row, 6 bytes, which is more than the value itself. A question about quantity times price needs another index with both columns. And each index has to be changed with every new line, whereas a column store has all columns in this form at once. Such an index pays if there is one important question, not if there are fifty.

</details>

<details>
<summary>3. To make single orders cheaper, a colleague writes Parquet files with pieces of 2,048 rows instead of 122,880. What happens?</summary>

Less than hoped. The list of contents now describes 889 pieces with five columns each, and it has to be read before anything else. In a test the file grew from 9.5 to 13.1 MB, the sum of the quantities needed 1,057 kB instead of 475, and the order still 474 kB, nearly all of it for the list. In the other direction, with pieces of a million rows, the sum gets hardly cheaper, but the order costs 5.2 MB. The best size for this small table was in between, with 20,000 rows: 544 kB for the sum and 172 kB for the order. The usual hundred thousand rows are a compromise for much larger files, in which the list must stay short and a piece must still be small enough to be skipped with profit.

</details>

<details>
<summary>4. A report on a column store reads only three of forty columns, but it filters by customer, and the data are sorted by date. A customer has about 20 of the million rows. What does the report read, and what would help?</summary>

It reads the customer column completely, because every piece contains small and large customer numbers and none can be skipped, and then the pieces of the other two columns in which a matching row was found. With 20 rows spread over the whole period that is almost every piece. So it reads three complete columns for 20 rows. A second copy sorted by customer would bring that down to one or two pieces. If the question comes from a customer who is waiting for a page, and not from a report, it belongs in the row store with an index on the customer.

</details>
