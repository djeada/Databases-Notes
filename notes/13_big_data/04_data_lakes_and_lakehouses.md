# Data Lakes and Lakehouses

The order lines of the last three years will not change any more, and the shop's application hardly ever asks for them. Once a month somebody wants to know something about them. Must they stay in the database, on its fast and expensive disk, in every backup? One can also write them into files, put the files into a cheap storage service, and ask the files directly.

A **data lake** is nothing more than this: a folder of files, usually Parquet, in a storage such as Amazon's S3, and any number of programs that read them. It is simple as long as nobody changes anything. In this note we build one, look at what a question has to fetch, and then change something. What goes wrong then has led to the **lakehouse**, a lake with a list of its files that is kept as carefully as a database keeps its log.

What Parquet itself does, columns, packing, minimum and maximum of each piece, is measured in the note on [row and column stores](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/02_row_based_vs_column_based_databases.md).

## A folder for each month

We write the 1.8 million order lines of the big shop with DuckDB, once as one file in no particular order, and once with a folder for each month:

<!-- run: python big -->
```python
from lake import ask, connection

connection.execute("""CREATE TABLE lines AS
    SELECT strftime(order_date, '%Y-%m') AS month, order_date, order_id, customer_id, product_id, quantity,
           unit_price_cents
    FROM 'big_shop/order_items.csv' JOIN 'big_shop/orders.csv' USING (order_id)
    ORDER BY order_id, line_number""")
connection.execute("COPY (FROM lines ORDER BY hash(order_id)) TO 'one.parquet'")
connection.execute("COPY lines TO 'months' (FORMAT parquet, PARTITION_BY (month))")
```

```console
$ find months | sort | head -4
months
months/month=2023-01
months/month=2023-01/data_0.parquet
months/month=2023-02
```

The name of the folder contains the value, `month=2023-01`, and the files themselves no longer have the column. This is an old convention that nearly all tools understand. What did the shop earn in November 2024? The function `ask` from [`lake.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/13_big_data/lake.py) prints the answer and counts what had to be fetched, as if the files were far away:

<!-- run: python big varies: /1 file opened, \d+ requests, [\d,]+ bytes/ -->
```python
turnover = "SELECT sum(quantity * unit_price_cents) / 100 AS turnover FROM "
ask(turnover + "'lake://one.parquet' WHERE month = '2024-11'")
ask(turnover + "'lake://months/*/*.parquet' WHERE month = '2024-11'")
```
```text
answer: 2571155.04
   1 file opened, 46 requests, 3,704,948 bytes
answer: 2571155.04
   2 files opened, 3 requests, 97,825 bytes
```

Same answer, about forty times fewer bytes. (For the single file DuckDB does not always read the same amount. On other runs it was 4.8 million bytes.) DuckDB has opened one file to learn the names of the columns and then the one of November. It has not touched the others, because their names told it that they cannot matter. This is called **pruning**, and it works only for the column of the folders. Two more questions show its limits:

<!-- run: python big -->
```python
ask(turnover + "'lake://months/*/*.parquet' WHERE order_date BETWEEN '2024-11-01' AND '2024-11-30'")
ask(turnover + "'lake://months/*/*.parquet' WHERE customer_id = 17")
```
```text
answer: 2571155.04
   36 files opened, 38 requests, 655,142 bytes
answer: 1735.81
   36 files opened, 86 requests, 6,882,099 bytes
```

The first question means the same month but does not name the column `month`. DuckDB has to open all 36 files. It finds in each of them the smallest and the largest date and can then skip 35, but it has asked for 36 of these summaries. The second question gains nothing at all, since customer 17 may have bought in any month. So the folders are chosen after what most questions filter by, and that is nearly always a date.

## Too many small files

If folders for months are good, are folders for days better? And why not for each book within the month, so that questions about one book become fast as well? We try both and ask for the turnover of all three years:

```python
from pathlib import Path

connection.execute("COPY lines TO 'days' (FORMAT parquet, PARTITION_BY (order_date))")
connection.execute("COPY lines TO 'books' (FORMAT parquet, PARTITION_BY (month, product_id))")
for name in ("one.parquet", "months/*/*.parquet", "days/*/*.parquet", "books/*/*/*.parquet"):
    size = sum(file.stat().st_size for file in Path().glob(name))
    print(f"{name}: {size / 1e6:.1f} MB")
    ask(turnover + f"'lake://{name}'")
```
```text
one.parquet: 20.1 MB
answer: 91737012.91
   1 file opened, 16 requests, 2,326,813 bytes
months/*/*.parquet: 14.9 MB
answer: 91737012.91
   36 files opened, 72 requests, 2,915,642 bytes
days/*/*.parquet: 19.9 MB
answer: 91737012.91
   1,096 files opened, 2,192 requests, 20,411,030 bytes
books/*/*/*.parquet: 38.2 MB
answer: 91737012.91
   18,000 files opened, 36,000 requests, 40,153,318 bytes
```

![Bytes and requests for the same question in the four layouts, both on a logarithmic axis. From the single file to a folder for each book and month the bytes grow from 2.3 to 40 MB and the requests from 16 to 36,000](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/13_big_data/04_data_lakes_and_lakehouses_layouts.svg)

The table is the same, but compared with the folders for months it has become two and a half times as large, because each of the 18,000 files has its own description of the columns and 100 rows are too few to pack well. The question fetches 17 times as many bytes and needs over two thousand times as many requests.

The requests are what hurts. A storage service answers the first byte after [100 to 200 milliseconds](https://docs.aws.amazon.com/AmazonS3/latest/userguide/optimizing-performance.html), whether one fetches 1 kB or 1 MB. With 16 requests at a time,

$$
\frac{36{,}000\cdot0.1\ \mathrm{s}}{16}=225\ \mathrm{s}
$$

for a table of 38 MB, against 0.1 s for the single file. Each request has a price, too. Amazon takes [0.40 dollars for a million](https://aws.amazon.com/s3/pricing/) of them (price list for Virginia, read on 29 December 2026). One such question costs 1.4 cents. A dashboard that asks it every minute costs 622 dollars a month, while the storage of the 38 MB costs a tenth of a cent.

Small files are seldom made on purpose. They come from a folder structure that is too fine, from a stream that writes a file every minute, or from a [Spark](https://github.com/djeada/Databases-Notes/blob/main/notes/13_big_data/03_spark_sql.md) job in which each of 200 tasks writes its own. The cure is always the same, to read many small files and write one large one (**compaction**). A useful size is some hundred megabytes for each file. Iceberg, which we meet below, [aims at 512 MB](https://iceberg.apache.org/docs/latest/configuration/). For our shop that means that a single file for all three years, 15 MB when it is sorted by date, would have been the right answer.

## A file that looks different

In November 2025 the shop introduced coupons, and the export got a new column. In December somebody renamed `quantity` to `copies`. No file knows of the others, so nobody complained. We build these three months and ask:

```python
Path("changing").mkdir()
for month, columns in (("2025-10", "*"), ("2025-11", "*, 'NOV10' AS coupon"),
                       ("2025-12", "* RENAME (quantity AS copies), 'XMAS' AS coupon")):
    connection.execute(f"COPY (SELECT {columns} FROM lines WHERE month = '{month}') TO 'changing/{month}.parquet'")
report = """SELECT month, count(*) AS lines, sum(quantity) AS copies, count(coupon) AS coupons
            FROM read_parquet('changing/*.parquet'{}) GROUP BY month ORDER BY month"""
try:
    connection.execute(report.format(""))
except Exception as error:
    print(str(error).splitlines()[0])
print(*connection.execute(report.format(", union_by_name = true")).fetchall(), sep="\n")
```
```text
Binder Error: Referenced column "coupon" not found in FROM clause!
('2025-10', 62086, 89447, 0)
('2025-11', 61486, 88999, 61486)
('2025-12', 99890, None, 99890)
```

By default DuckDB takes the columns of the first file for all of them, and the first one has no coupon. With `union_by_name` it collects the columns of all files, and where one is missing it puts in `NULL`. For the coupon that is right. For December it is a trap: 100,000 lines and no copies, without any error. The report simply stops in December.

A database would have refused the rows with the unknown column when they were written. In a lake nobody checks on writing, and the error appears when somebody reads, perhaps months later. New columns are harmless as long as old programs ignore them. Never rename a column and never change its type or its meaning. Add a new one, fill both for a while, and tell the readers.

## A folder is not a table

Now the lines of November 2025 have to be corrected, and they arrive again in two files. The job deletes the old file, writes the first half, and writes the second. In the meantime people ask questions:

```python
def november():
    print(*connection.execute("SELECT count(*), sum(quantity) FROM 'november/*.parquet'").fetchall()[0])

Path("november").mkdir()
connection.execute("COPY (FROM lines WHERE month = '2025-11') TO 'november/old.parquet'")
november()
Path("november/old.parquet").unlink()
connection.execute("COPY (FROM lines WHERE month = '2025-11' AND order_date < '2025-11-15') TO 'november/new1.parquet'")
november()
connection.execute("COPY (FROM lines WHERE month = '2025-11' AND order_date >= '2025-11-15') TO 'november/new2.parquet'")
november()
```
```text
61486 88999
28532 41288
61486 88999
```

Whoever asked in the middle got half of the month, with no hint that something was missing. If the job had died there, the half would have remained. The other order, first write and then delete, is no better, as for a moment all lines would be there twice. With one file one could replace it in one step, but not with two, and not with a thousand.

The same happens if two jobs change something at once. Each reads the files, each writes new ones, and the last one wins or both results lie side by side. These are the old problems of [atomicity](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/02_atomicity.md) and [isolation](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/04_isolation.md). A file system has no transactions that comprise several files.

## A log makes it a table

But it has one thing that suffices: it can create *one* file if that does not exist yet, and refuse otherwise. S3 can do it [on request](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes.html). So one no longer asks the folder which files belong to the table, but a numbered log. Version 7 of the table is what the entries 0 to 7 say. This is the idea of [Delta Lake](https://raw.githubusercontent.com/delta-io/delta/master/PROTOCOL.md). We use it through a small Python library, without Spark and without a server:

```python
from deltalake import DeltaTable, write_deltalake
from lake import log

half = "FROM lines WHERE month = '2025-11' AND order_date {} '2025-11-15'"
write_deltalake("sales", connection.sql(half.format("<")))
write_deltalake("sales", connection.sql(half.format(">=")), mode="append")
log("sales")
```
```text
 0 WRITE   +A (28,532 rows)
 1 WRITE   +B (32,954 rows)
```

The table consists of ordinary Parquet files, here called A and B, and a folder `_delta_log` with one small text file for each version. Each writer writes its data files first. Nobody sees them, because no entry of the log mentions them. Then it creates the next entry, and this single step makes everything valid at once. A job that dies before it leaves some useless files and no wrong table.

Now two people open the table in version 1. Alice corrects a price, and Bob deletes the lines of customer 4, who has asked for it:

```python
alice, bob = DeltaTable("sales"), DeltaTable("sales")
alice.update(predicate="product_id = 1090", updates={"unit_price_cents": "1500"})
try:
    bob.delete("customer_id = 4")
except Exception as error:
    print(type(error).__name__, str(error).splitlines()[0])
bob = DeltaTable("sales")
done = bob.delete("customer_id = 4")
print("second attempt:", done["num_deleted_rows"], "rows deleted")
log("sales")
```
```text
CommitFailedError Failed to commit transaction: Commit failed: a concurrent transactions added new data.
second attempt: 26 rows deleted
 0 WRITE   +A (28,532 rows)
 1 WRITE   +B (32,954 rows)
 2 UPDATE  +C (61,486 rows) -A -B
 3 DELETE  +D (61,460 rows) -C
```

Bob wanted to write version 2, but there was one already. The library looked at what Alice had done, saw that she had replaced the very files that Bob had read, and refused. On the newest version the same command worked. This is [optimistic concurrency control](https://docs.delta.io/concurrency-control/), which we know from the [double booking](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/04_double_booking_problem.md). It is good for a few large changes per hour. For ten orders per second it is hopeless, since every change competes for the next number. Two jobs that only append do not disturb each other, as the loser may take the next number without looking.

Parquet files cannot be changed, so each correction has written new files with all rows, even for the few lines of one customer. The old files are still there, and that has a pleasant consequence:

```python
for version in (1, 2, 3):
    files = DeltaTable("sales", version=version).file_uris()
    question = "SELECT count(*), sum(quantity * unit_price_cents) / 100 FROM read_parquet(?)"
    print("version", version, *connection.execute(question, [files]).fetchall()[0])
```
```text
version 1 61486 3090761.35
version 2 61486 3085362.35
version 3 61460 3084100.22
```

![The versions 0 to 3 of the table and the files that belong to each. Each version is a set of files, and an old file remains in the folder after it has left the table](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/13_big_data/04_data_lakes_and_lakehouses_versions.svg)

This is called **time travel**. One can repeat last week's report with last week's data and see what a wrong job has destroyed. It is no backup, since everything lies in the same folder, and it does not last: `vacuum` deletes the files that no recent version needs, after [seven days](https://docs.delta.io/delta-utility/) unless told otherwise. It has to run, or the table grows with every change. And as long as it has not run, the lines of customer 4 are still on the disk. Whoever must delete something for legal reasons has to think of this.

The log knows the columns, too. Rows with an unknown column are refused, and a new column has to be ordered:

```python
wrong = connection.sql("SELECT *, 'XMAS' AS coupon FROM lines WHERE month = '2025-12'")
try:
    write_deltalake("sales", wrong, mode="append")
except Exception as error:
    print(type(error).__name__, str(error))
write_deltalake("sales", wrong, mode="append", schema_mode="merge")
log("sales")
```
```text
SchemaMismatchError Cannot cast schema, number of fields does not match: 8 vs 7
 0 WRITE   +A (28,532 rows)
 1 WRITE   +B (32,954 rows)
 2 UPDATE  +C (61,486 rows) -A -B
 3 DELETE  +D (61,460 rows) -C
 4 WRITE   +E (99,890 rows)
```

The check is not a strict one. When we sent the quantities as text, the library quietly turned them into numbers again. Checks of what is *in* the columns remain the work of the job, as in the note on [pipelines](https://github.com/djeada/Databases-Notes/blob/main/notes/13_big_data/06_data_pipelines_orchestration_and_quality.md).

## Which one, and when?

There are three such formats. [Delta Lake](https://docs.delta.io/) comes from Databricks and is at home with Spark. [Apache Iceberg](https://iceberg.apache.org/) was made so that [very different programs](https://iceberg.apache.org/multi-engine-support/), such as Spark, Flink, Trino and Hive, can work on the same table. Each version there points to lists of files, and committing means that [one pointer is exchanged](https://iceberg.apache.org/spec/) in a single step. It gives each column a [number of its own](https://iceberg.apache.org/docs/latest/evolution/), so that a column may be renamed without touching the old files, and it knows the relation between date and month, so that our question with `order_date` would have [skipped the other files](https://iceberg.apache.org/docs/latest/partitioning/) from the list alone. [Apache Hudi](https://hudi.apache.org/docs/overview) is made for tables into which changes flow all the time, such as the [changes of a database](https://github.com/djeada/Databases-Notes/blob/main/notes/13_big_data/05_streaming_kafka_and_cdc.md). Choose the one that all your programs can *write*, not only read. We have only tried the first.

Somebody also has to know that the table `sales` lies in this folder and that version 4 is the newest one. This is the job of a **catalog**, a small service with a database behind it, such as [AWS Glue](https://docs.aws.amazon.com/glue/latest/dg/populate-otf.html) or one that speaks Iceberg's own protocol. If two programs use two catalogs for the same folder, one of them will sooner or later see old data.

Does it pay for our shop? In PostgreSQL an order line takes [81 bytes](https://github.com/djeada/Databases-Notes/blob/main/notes/13_big_data/01_data_warehousing.md), in Parquet 8. Storage for a database with a second copy costs [0.23 dollars](https://aws.amazon.com/rds/postgresql/pricing/) per GB and month at Amazon, S3 costs 0.023. For a billion lines, more than five hundred times our shop, that is

$$
81\cdot0.23=18.63\ \text{dollars against}\ 8\cdot0.023=0.18\ \text{dollars}
$$

a month. Nobody builds anything for 18 dollars. At a thousand billion lines, 81 TB, it would be 18,630 dollars against 184, and one database server would be too small for the questions as well. In between lie three better reasons: several systems have to read the same data, nightly backups get too long because of old rows, or the raw data shall be kept as they came, in case one has understood them wrongly. Start with the folder of monthly Parquet files. It is written in an afternoon. Take a table format when somebody wants to change what is in it.

## Questions

<details>
<summary>1. Somebody wants folders for each customer, because a customer often asks for all of her orders. The shop has 50,000 customers. What do you answer?</summary>

50,000 folders with 36 lines each are the problem of the 18,000 files again, only worse, and each daily load adds a file to thousands of them. Sorting helps instead: files by month, and inside each file the rows sorted by customer. Then the smallest and largest customer of each piece of a file say something, and most pieces are skipped. But a customer who waits for a web page should be served by a database with an index. That is a question for a few rows, and a lake is made for many.

</details>

<details>
<summary>2. A folder contains files that no version of the table mentions. Where can they come from, and may one delete them?</summary>

From jobs that died before they wrote their entry in the log, from jobs that lost the race for a number, and from old versions whose entries have been cleaned up. But they may also belong to a job that is running at this moment and has not finished. This is why the cleaning tools delete only files of a certain age, seven days with Delta Lake. Whoever sets this to zero while a job is writing destroys its result.

</details>

<details>
<summary>3. A job writes 50 kB every minute into the table. How many files and versions exist after a month, and what would you change?</summary>

$60\cdot24\cdot30=43{,}200$ files with together 2 GB, and as many entries in the log. A question about the whole month needs at least 43,200 requests, which is more than four minutes with 16 at a time. Two things help. The job can write every 15 minutes, 2,880 files of 750 kB. And each night a second job rewrites the day as one file of 72 MB. That job is an ordinary change of the table, so nobody notices it. The files of the old versions are removed later by the vacuum.

</details>

<details>
<summary>4. The storage has no operation "create only if it does not exist". Two writers check whether version 8 exists, both see that it does not, and both write it. What happens?</summary>

The second one overwrites the entry of the first. The files of the first writer lie in the folder and belong to no version, so its rows are lost, though it was told that everything had worked. It is the lost update from the notes on concurrency, in the log itself. Checking and writing must be one step. If the storage cannot do that, another system has to hold the number of the current version, for example a catalog with a database behind it, where an `UPDATE ... WHERE version = 7` decides who has won.

</details>
