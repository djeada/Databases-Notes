# Spark SQL

In the note on [Hadoop](https://github.com/djeada/Databases-Notes/blob/main/notes/13_big_data/02_hadoop_and_hdfs.md) we have counted the copies of each book with a map step, a shuffle and a reduce step. For that we had to write two programs. In SQL the same question is one line:

```text
SELECT product_id, sum(quantity) AS copies FROM order_items GROUP BY product_id
```

**Spark** takes such a line, makes the steps out of it, and runs them on one computer or on a thousand. It is not a database. It keeps no data of its own and has no transactions. It reads files, usually Parquet, calculates, and shows or writes the result. What it takes over is the part in between: which computer reads which piece, what has to go over the network, and what is repeated when one of them dies.

We run it on one computer, with two threads that play the cluster, and watch how much work it does. The question at the end is when one should use it, because the answer is "later than most people think".

## From the query to the tasks

The tables of our big shop lie there as Parquet files. The small module [`spark_shop.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/13_big_data/spark_shop.py) starts Spark, gives each file a name, so that SQL can use it, and contains two helpers. `plan` prints the steps of a query in a short form, `work` prints what really happened.

<!-- run: python big -->
```python
from spark_shop import plan, spark, work

copies = spark.sql("SELECT product_id, sum(quantity) AS copies FROM order_items GROUP BY product_id")
plan(copies)
```
```text
HashAggregate(keys=[product_id], functions=[sum(quantity)]
+- Exchange hashpartitioning(product_id, 8)
   +- HashAggregate(keys=[product_id], functions=[partial_sum(quantity)]
      +- FileScan parquet [product_id,quantity]
```

Read it from the bottom. `FileScan` reads the file, and only the two columns that are needed. The first `HashAggregate` adds up what one task has read (`partial_sum`). That is the combiner. `Exchange` is the shuffle: each book is sent to one of 8 places, chosen by a hash. The upper `HashAggregate` is the reduce step. Whoever has understood map and reduce can read every plan of Spark.

So far nothing has been calculated. Now we ask for the result:

```python
with work():
    copies.collect()
```
```text
stage  tasks   rows read  largest task  rows shuffled  bytes shuffled
    1      2   1,820,490     1,353,847          1,000          11,637
    2      1       1,000         1,000              0               0
```

A **stage** is everything that can be done without a shuffle. It is divided into **tasks**, one for each piece of the data, which run side by side. The first stage read all 1.8 million lines with two tasks, and thanks to the partial sums only 1,000 rows went on to the second one, 500 books from each task.

On a cluster the tasks run in **executors**, processes on many computers. The program that asks, here our Python program, is the [**driver**](https://spark.apache.org/docs/4.3.0/cluster-overview.html). It makes the plan, distributes the tasks and collects the result. That last word is meant literally. `collect()` brings *all* rows into the memory of the driver. For 500 books that is fine. For all order lines of a large company the program dies. One calculates down to a small result first, or lets the executors write files.

## Nothing happens until somebody asks

The result of `spark.sql` is a **DataFrame**. It looks like a table, but it is only a description of how to get one. To see this we use a Python function that counts how often it is called:

```python
calls = spark.sparkContext.accumulator(0)

def short(title):
    calls.add(1)
    return title.split(",")[0]

spark.udf.register("short", short)
books = spark.sql("SELECT product_id, short(title) AS title FROM products")
print("after the query:       ", calls.value, "calls")
for number in (1, 2):
    books.where("title LIKE 'History%'").count()
    print(f"after question {number}:      ", calls.value, "calls")
books.cache()
for number in (3, 4):
    books.where("title LIKE 'History%'").count()
    print(f"with cache, question {number}:", calls.value, "calls")
```
```text
after the query:        0 calls
after question 1:       500 calls
after question 2:       1000 calls
with cache, question 3: 1500 calls
with cache, question 4: 1500 calls
```

The query alone did nothing. Spark waits, because later steps may save work in the earlier ones, for example by leaving out a column. But the second question did everything again, since nobody had told Spark that the intermediate result was worth keeping. In a notebook, where one asks ten questions about the same prepared table, this is the most frequent reason for long waiting. `cache()` tells it to keep the rows in memory the next time it has them, so question 3 still had to calculate and question 4 did not. Only cache what is used several times. The memory is missing elsewhere, and `unpersist()` gives it back.

A name such as `products` is no more durable than that. Our tables here are *temporary views*. They end with the program, and only what was written into files remains.

The function has a price of its own. The rows live in a Java process, and for each of them the title travels to a Python process and back. Spark cannot look into the function either, so no filter can be moved past it. Here are a million orders with a built-in function and with one of ours:

<!-- run: python big varies: /\d+\.\d s/ -->
```python
from time import perf_counter

spark.udf.register("shout", lambda text: text.upper())
for function in ("upper(status)", "upper(status)", "shout(status)"):
    began = perf_counter()
    spark.sql(f"SELECT count(DISTINCT {function}) FROM orders").collect()
    print(f"{function}: {perf_counter() - began:.1f} s")
```
```text
upper(status): 1.5 s
upper(status): 0.2 s
shout(status): 1.0 s
```

The first line contains the warming up of the Java machine. The other two are the fair comparison. Nearly everything that one wants to do with a text or a date exists as a built-in function.

## Two tables

The titles are in another table than the copies. How do two rows meet that are on different computers? There are two ways. We forbid the first one at first, by setting the size limit for it to "never":

<!-- run: python big -->
```python
best = """SELECT title, sum(quantity) AS copies FROM order_items JOIN products USING (product_id)
          GROUP BY title ORDER BY copies DESC LIMIT 3"""
for limit in ("-1", "10MB"):
    spark.conf.set("spark.sql.autoBroadcastJoinThreshold", limit)
    print(f"--- limit {limit}")
    with work():
        spark.sql(best).collect()
```
```text
--- limit -1
stage  tasks   rows read  largest task  rows shuffled  bytes shuffled
    1      1         500           500            500          10,954
    2      2   1,820,490     1,353,847      1,820,490       8,615,077
    3      2   1,820,990       941,404            500          13,074
    4      1         500           500              0               0
--- limit 10MB
stage  tasks   rows read  largest task  rows shuffled  bytes shuffled
    1      1         500           500              0               0
    2      2   1,820,490     1,353,847          1,000          22,843
    3      1       1,000         1,000              0               0
```

![Two ways to join. On the left both tables are divided by the hash of the book, and all order lines travel. On the right each computer gets a copy of the small table of books, and the order lines stay where they are](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/13_big_data/03_spark_sql_joins.svg)

In the first run both tables were sent through the shuffle by the number of the book. All 1.8 million order lines had to travel, 8.6 MB, to find 500 titles. In the second run Spark copied the small table to everybody (a **broadcast join**), the lines stayed where they were, and only partial sums went through the shuffle, 23 kB.

When does that pay? The shuffle moves both tables once, $L+B$ bytes. The broadcast moves the small one to each of $E$ executors, $E\cdot B$. With a hundred executors, 1 TB of order lines and 10 MB of books that is 1 TB against 1 GB. With a table of 20 GB on the other side it would be 2 TB, and besides, those 20 GB would have to fit into the memory of each executor. Spark does it by itself up to [10 MB](https://spark.apache.org/docs/4.3.0/sql-performance-tuning.html#automatically-broadcasting-joins). It has to guess the size beforehand, and after filters and functions it guesses badly. So a slow join is the first thing to look for in a plan: `SortMergeJoin` with two `Exchange` below it, where one of the sides is really small. The hint `/*+ BROADCAST(products) */` helps.

## The bestseller again

If the shuffle cannot be avoided, all lines of one book go to one task. We know from the [last note](https://github.com/djeada/Databases-Notes/blob/main/notes/13_big_data/02_hadoop_and_hdfs.md#the-bestseller) what the bestseller does to it. Spark notices such a **skew** while the query runs, after the first stage, when the sizes of all pieces are known, and can divide a piece that is too large. By default it does so for pieces that are five times as large as the median and larger than 256 MB. Our whole shop is smaller than that, so we set the sizes to 100 kB. We also ask for 64 pieces and force the shuffle with a hint, as if the table of books were too large to be copied:

<!-- run: python big -->
```python
settings = {
    "spark.sql.files.maxPartitionBytes": "1MB",
    "spark.sql.shuffle.partitions": "64",
    "spark.sql.adaptive.coalescePartitions.enabled": "false",
    "spark.sql.adaptive.skewJoin.skewedPartitionThresholdInBytes": "100KB",
    "spark.sql.adaptive.advisoryPartitionSizeInBytes": "100KB",
}
for name, value in settings.items():
    spark.conf.set(name, value)
named = spark.sql("""SELECT /*+ MERGE(products) */ order_id, title, quantity
                     FROM order_items JOIN products USING (product_id)""")
for divide in ("false", "true"):
    spark.conf.set("spark.sql.adaptive.skewJoin.enabled", divide)
    print("--- divide large pieces:", divide)
    with work():
        named.write.mode("overwrite").parquet("named_lines")
```
```text
--- divide large pieces: false
stage  tasks   rows read  largest task  rows shuffled  bytes shuffled
    1      1         500           500            500          20,732
    2     10   1,820,490       247,551      1,820,490      14,756,870
    3     64   1,820,990       137,906              0               0
--- divide large pieces: true
stage  tasks   rows read  largest task  rows shuffled  bytes shuffled
    1      1         500           500            500          20,732
    2     10   1,820,490       247,551      1,820,490      14,756,870
    3     73   1,821,086       100,825              0               0
```

If all 64 tasks of the last stage had the same work, each would read about 28,000 rows. The largest had 138,000, nearly five times as many, and the job waits for it. With the division nine more tasks appear, and the largest one has 101,000. That is better and not good, for the reason that we know: when the first obstacle is out of the way, the next one shows up, and this one is not quite large enough for the rule.

Spark measures the pieces in bytes and not in rows. When we joined only the number of the book and the quantity, without the order, the same division changed nothing. The lines of the bestseller are then all alike, they are compressed to almost nothing, and the piece seems small although it has the most rows.

Each task has also written a file of its own, 73 of them in place of the one that we started with. Many tasks mean many small files, which is the subject of the [next note](https://github.com/djeada/Databases-Notes/blob/main/notes/13_big_data/04_data_lakes_and_lakehouses.md). In a normal installation Spark starts with [200 pieces](https://spark.apache.org/docs/4.3.0/sql-performance-tuning.html#tuning-partitions) and puts small ones together by itself. That was the third of the settings, which we had switched off.

## When does it pay?

One computer can do the same without Spark. [`spark_or_duckdb.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/13_big_data/spark_or_duckdb.py) asks Spark and [DuckDB](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/02_row_based_vs_column_based_databases.md) for the turnover of each book. Both have two processor cores and the same Parquet file, which is read once, 10 times and 100 times:

<!-- run: python big varies: /\d+\.\d+ s/ -->
```console
$ python -m spark_or_duckdb 1 10 100 2> /dev/null
Spark needs 7.0 s to start
  million rows   DuckDB    Spark
           1.8   0.02 s   0.27 s
          18.2   0.11 s   0.64 s
         182.0   1.04 s   5.04 s
```

Both grow in proportion to the data, but Spark needs almost five times as long, and before that seven seconds to start. Its way of working is made for a thousand computers, and one computer has to pay for it all the same: rows are packed for the shuffle, tasks are planned and reported, and everything can be repeated if a computer dies.

This can be put into a formula. From the last two lines one row costs DuckDB $a=2\cdot(1.04-0.11)/163.8\cdot10^{-6}$ s, that is 11 ns of a processor core, and Spark in the same way $b=54$ ns. A single large server with 64 cores then needs $T_1=aN/64$ for $N$ rows. Ten such servers with Spark need $T_{10}=7\ \mathrm{s}+bN/640$. Both are equal at

$$
N=\frac{7\ \mathrm{s}}{\dfrac{11.36\ \mathrm{ns}}{64}-\dfrac{53.72\ \mathrm{ns}}{640}}\approx 75\cdot10^{9}\ \text{rows}.
$$

![Time against the number of rows on two logarithmic axes. The measured points for DuckDB and Spark with two cores, and the calculated lines for one server with 64 cores and for ten servers with Spark. The two lines cross at 75 billion rows, where both need 13 seconds](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/13_big_data/03_spark_sql_pays.svg)

Our lines take 5.4 bytes per row in Parquet, so this is a table of 400 GB, forty thousand times our shop. And even there the one server is finished after 13 seconds. Beyond that ten servers are at most about twice as fast as one, for ten times the money. The calculation is generous to the single server, because it assumes that 64 cores are 32 times as fast as two and that the disk keeps up. But the order of magnitude is no accident. Three researchers looked at many published measurements of such systems and compared them with a good program on a [single processor core](https://www.usenix.org/conference/hotos15/workshop-program/presentation/mcsherry). Often it took hundreds of cores before the large system was faster, and some never were.

What are the good reasons, then? The first is reading. A server gets perhaps 12 GB per second through its network from the storage of a cloud. For 100 TB that is more than two hours, for fifty servers less than three minutes. The second is room. If two tables of many terabytes have to be joined and neither is small, their pieces do not fit into one computer. The third is time to fail. A job that runs for ten hours on a hundred computers will lose one now and then, and Spark calculates only the lost pieces again. As a rule of thumb from these numbers: below about 1 TB of Parquet *per question* try one computer first. The amount per question counts, not the size of the archive, since most questions need three columns and one month.

Many teams use Spark at smaller sizes, because their company has a platform with it, because SQL and Python can be mixed in one job, or because the same code reads a stream. These are fair reasons too, as long as nobody expects it to be faster. If only SQL is asked for, a [warehouse](https://github.com/djeada/Databases-Notes/blob/main/notes/13_big_data/01_data_warehousing.md) means less work. And for the one order that Alice wants to see on her phone, all of them are wrong. A query that starts with a plan, stages and tasks does not answer in a millisecond. That is what the shop's database and its index are for.

## Questions

<details>
<summary>1. Which of these need a shuffle: WHERE, choosing columns, GROUP BY, DISTINCT, ORDER BY, a broadcast join, a window function with PARTITION BY?</summary>

`GROUP BY`, `DISTINCT`, `ORDER BY` and the window function. In all four, rows that lie on different computers have to come to the same place: equal keys, equal rows, neighbors in the order, or the rows of one window. `WHERE` and the choice of columns look at one row at a time, and in a broadcast join each task already has the whole small table. If the data have been divided by the same key before, a shuffle can be saved: a `GROUP BY` after a join over the same column needs no second one.

</details>

<details>
<summary>2. Somebody dislikes the 73 small files and writes <code>named.repartition(1).write.parquet(...)</code>. What happens in our shop, and what happens with 1 TB?</summary>

`repartition(1)` sends all rows through a shuffle to a single task, which writes a single file. With 15 MB nobody notices. With 1 TB one task on one computer writes the whole terabyte, and the others watch. The number of files should follow from the size, for example 1 TB in 1,000 to 4,000 files of 256 MB to 1 GB. `coalesce(n)` makes fewer pieces without a shuffle by letting one task read several, which is cheaper but may leave them uneven.

</details>

<details>
<summary>3. A Python function in a query sends an email to each customer and returns True. How many emails does each customer get?</summary>

Nobody can say. None, as long as no result is asked for or if no later step needs the column. One, if all goes well. Two or more, if two questions are asked without `cache()`, if a task fails and is repeated, or if the rows are thrown out of the cache and are calculated again. Functions in a query must have no effect other than their result. The emails belong into a separate step that reads a finished file and remembers for each customer that the email has gone out, as in the note on [streams](https://github.com/djeada/Databases-Notes/blob/main/notes/13_big_data/05_streaming_kafka_and_cdc.md).

</details>

<details>
<summary>4. Order lines of 50 GB are joined with a table of 200 MB on a cluster with 200 executors. Broadcast or shuffle? And with 20 executors?</summary>

The shuffle moves $50+0.2$ GB. The broadcast moves $200\cdot0.2=40$ GB, about the same, and each executor has to keep the 200 MB in its memory as a hash table, which is larger than the file. With 20 executors the broadcast moves 4 GB and is clearly better. There is another argument for it that the bytes do not show: with a broadcast there is no skew, because no line has to go to a certain place.

</details>
