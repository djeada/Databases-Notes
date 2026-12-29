# Wide-Column Modeling

Alice opens "my orders" and wants to see the last five, with the titles of the books. In a relational database that is a join of four tables. Now imagine the shop a thousand times larger, with its data on thirty servers. Alice's orders may lie on one of them, the lines of these orders on six others, the titles on two more, and the answer has to be collected from all of them while she waits. For one question this can be done. For ten thousand per second it is hopeless.

Wide-column databases such as Cassandra and HBase take another way. Everything that the page needs is stored in one place, in the order in which the page shows it. So one does not begin with the things that exist, but with the page: which question must be answered, and what will be known when it is asked? This note designs such tables for the shop, runs them on Cassandra 5.0.9 and calculates when they grow too large. How Cassandra stores and finds the data is told in the [note on Cassandra](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/11_cassandra.md).

## A table made for one page

The language, CQL, looks like SQL, but the primary key says more here:

<!-- run: cassandra big -->
```sql
CREATE TABLE orders_by_customer (
    customer_id int,
    order_date  date,
    order_id    int,
    status      text,
    total_cents int,
    books       list<text>,
    PRIMARY KEY ((customer_id), order_date, order_id)
) WITH CLUSTERING ORDER BY (order_date DESC, order_id DESC);
```
```text
```

The part in the inner parentheses, `customer_id`, is the **partition key**. All rows with the same value form a partition, and a partition always lies together on one server (and on the servers that hold its copies). The remaining columns, `order_date` and `order_id`, are the **clustering columns**. They sort the rows inside the partition, here with the newest first.

The program [`wide_rows.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/10_nosql_databases/wide_rows.py) takes the data from the large example shop and does the joins once and for all. To keep it quick, only the orders of customers 1 to 5,000 are used:

```console
$ python -m wide_rows
orders_by_customer.csv: 101,560 rows
orders_by_day.csv: 8,001 rows
views_by_book.csv: 100,000 rows
book 1090 was ordered 110,495 times in 36 months, 6,235 times in the best one
$ cqlsh -k shop -e "COPY orders_by_customer (customer_id, order_date, order_id, status, total_cents, books) FROM 'orders_by_customer.csv' WITH HEADER = true" > /dev/null
```

```sql
SELECT order_date, order_id, total_cents, books FROM orders_by_customer WHERE customer_id = 1 LIMIT 4;
```
```text
 order_date | order_id | total_cents | books
------------+----------+-------------+---------------------------------------------------------------------------------------------------------------
 2025-06-22 |   769903 |       16498 | ['Networks Reader', 'Astronomy Primer', 'Networks Reader, Second Edition', 'Statistics Basics for Beginners']
 2025-01-10 |   606432 |       17600 |                                     ['Networks Puzzles, Second Edition', 'Algorithms Primer, Second Edition']
 2024-09-19 |   481985 |        1600 |                                                                            ['Astronomy Workbook Made Simple']
 2024-06-27 |   408174 |       16697 |                                     ['History Notebook, Second Edition', 'Networks Workbook, Second Edition']

(4 rows)
```

To answer this, Cassandra calculates a hash of the number 1, the **token**. It says which servers have the partition, and on [one of these](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/05_consistent_hashing.md) the first rows are read from the beginning of the partition. The work does not depend on how many customers there are, nor on the number of servers. That is the whole benefit of the model, and everything else in this note is its price.

![The partitions of three customers, spread over three servers by the hash of the customer number. Inside a partition the orders are sorted by date, and a query reads the first ones](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/10_nosql_databases/07_wide_column_modeling_layout.svg)

The order of the clustering columns matters as in a [composite index](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/07_composite_indexes_and_column_order.md). A range of dates for one customer is one piece of the partition. An order number without the date is not:

```sql
SELECT order_id, status FROM orders_by_customer
    WHERE customer_id = 1 AND order_date >= '2025-01-01' AND order_date < '2026-01-01';
SELECT * FROM orders_by_customer WHERE customer_id = 1 AND order_id = 769903;
```
```text
 order_id | status
----------+-----------
   769903 | completed
   606432 | completed

(2 rows)
InvalidRequest: Error from server: code=2200 [Invalid query] message="PRIMARY KEY column "order_id" cannot be restricted as preceding column "order_date" is not restricted"
```

## The question nobody has planned

In the warehouse they want to see the orders that are still open. The column is there, so why not ask?

```sql
SELECT order_id FROM orders_by_customer WHERE status = 'open';
```
```text
InvalidRequest: Error from server: code=2200 [Invalid query] message="Cannot execute this query as it might involve data filtering and thus may have unpredictable performance. If you want to execute this query despite the performance unpredictability, use ALLOW FILTERING"
```

A relational database would have read the whole table without a word. Cassandra refuses and names the words with which you can force it. How much work it would be, tracing shows. It reports for each step how many rows were read, and `awk` adds them up:

```console
$ cat > rows_read.sh <<'END'
> cqlsh -k shop -e "TRACING ON; $1" | grep -oE 'Read [0-9]+ live' | awk '{rows += $2} END {print rows, "rows read"}'
> END
$ bash rows_read.sh "SELECT order_id FROM orders_by_customer WHERE customer_id = 1 LIMIT 5"
5 rows read
$ bash rows_read.sh "SELECT count(*) FROM orders_by_customer WHERE status = 'open' ALLOW FILTERING"
101560 rows read
$ cqlsh -k shop -e "SELECT count(*) FROM orders_by_customer WHERE status = 'open' ALLOW FILTERING" | sed -n 4p
  1518
```

It read all 101,560 rows to find 1,518. With thirty servers all thirty would have done so. `ALLOW FILTERING` is harmless when the partition key is given as well and only the rows of one customer are filtered. Without it, it is a scan of everything, and it works splendidly in the test with a hundred rows.

Since version 5.0 there is a decent index, called SAI, and with it the refused query runs:

```console
$ cqlsh -k shop -e "CREATE INDEX ON orders_by_customer (status) USING 'sai'"
$ until cqlsh -k shop -e "SELECT * FROM orders_by_customer WHERE status = 'open' LIMIT 1" > /dev/null 2>&1; do sleep 1; done
$ bash rows_read.sh "SELECT count(*) FROM orders_by_customer WHERE status = 'open'"
1518 rows read
```

(The loop waits until the index has been built.) Now only the open orders are read. But each server indexes only its own rows, because the table is spread by customer and not by status. The question still goes to all servers and is answered when the slowest has finished. For a list that the warehouse opens a few times per hour this is a good solution. For a page that every visitor sees it is not.

## A table for each question

The answer that fits the model is a second table for the second question. The warehouse works day by day, so the day becomes the partition key:

```sql
CREATE TABLE orders_by_day (
    order_date  date,
    order_id    int,
    customer_id int,
    status      text,
    PRIMARY KEY ((order_date), order_id)
);
```
```text
```

```console
$ cqlsh -k shop -e "COPY orders_by_day (order_date, order_id, customer_id, status) FROM 'orders_by_day.csv' WITH HEADER = true" > /dev/null
$ bash rows_read.sh "SELECT order_id FROM orders_by_day WHERE order_date = '2025-12-31' LIMIT 20"
20 rows read
```

The same order now exists twice, and this is on purpose. When Carol orders, the program writes two rows, and when the parcel leaves, it changes two:

```sql
BEGIN BATCH
    INSERT INTO orders_by_customer (customer_id, order_date, order_id, status, total_cents, books)
        VALUES (3, '2026-01-02', 1000001, 'open', 2500, ['SQL Practice']);
    INSERT INTO orders_by_day (order_date, order_id, customer_id, status)
        VALUES ('2026-01-02', 1000001, 3, 'open');
APPLY BATCH;
SELECT * FROM orders_by_day WHERE order_date = '2026-01-02';
```
```text
 order_date | order_id | customer_id | status
------------+----------+-------------+--------
 2026-01-02 |  1000001 |           3 |   open

(1 rows)
```

A `BATCH` promises that [either all or none](https://cassandra.apache.org/doc/5.0/cassandra/architecture/guarantees.html) of its writes will arrive in the end, even if a server fails in between. It does not promise that they become visible at the same moment, and it does not make anything faster. On the contrary, the whole batch is first written to a log on another server. It is a tool for keeping copies together and not for loading many rows.

Whoever changes the status needs the complete key of both rows, so customer, date and number must be known. Plan that before you choose the keys. And decide for each copied column what it means. The titles in `books` are those of the day of the order, and if a title is corrected later, the old one may well stay. The status, on the other hand, must agree in both tables. If one copy is written by a program that knows nothing of the other, no constraint will notice.

The price can be calculated. With $q$ tables for $q$ questions each order is written $q$ times and needs $q$ times the space, and each new question means one more table, which has to be filled from the old data first. That is why this model is right for a few questions that are asked very often and wrong for a business that has a new idea every week.

## How large does a partition get?

Alice has 7 orders in three years. Nobody will ever have a million. But suppose that the shop also records who has looked at which book, so that the page of a book can show "seen 40 times in the last hour":

```sql
CREATE TABLE views_by_book (
    product_id  int,
    viewed_at   timestamp,
    session_id  uuid,
    customer_id int,
    came_from   text,
    PRIMARY KEY ((product_id), viewed_at, session_id)
) WITH CLUSTERING ORDER BY (viewed_at DESC, session_id DESC);
```
```text
```

The question is answered perfectly. The `session_id` is in the key because two people may look in the same millisecond, and without it the second row would silently replace the first. But now the partition grows for as long as the book is sold. Let us measure a row, with 100,000 views of the bestseller:

<!-- run: cassandra big varies: /4\.4\d+/ -->
```console
$ cqlsh -k shop -e "COPY views_by_book (product_id, viewed_at, session_id, customer_id, came_from) FROM 'views_by_book.csv' WITH HEADER = true" > /dev/null
$ nodetool flush shop views_by_book; nodetool compact shop views_by_book
$ sstablepartitions --min-size 1MiB $CASSANDRA_DATA/shop/views_by_book-*/*-Data.db | grep -oE "Partition: '1090'.*rows: [0-9]+"
Partition: '1090' (00000442) live, size: 4.450 MiB, rows: 100000
```

That is 4.45 MiB for 100,000 rows, or 47 bytes per row. The size of a partition is the rate of new rows, times the bytes per row, times the time:

$$
S=r\cdot b\cdot T .
$$

Book 1090 was ordered 110,495 times in three years. If there are 100 views for each order, that makes 11 million rows and $11{,}049{,}500\cdot47\text{ B}\approx520$ MB, and there is no end to it.

Is that too much? The hard limit is [2 billion values](https://cassandra.apache.org/doc/5.0/cassandra/developing/data-modeling/data-modeling_refining.html) per partition, but the trouble starts long before. A partition cannot be divided between servers, so it must be read, repaired and copied as one piece. When Cassandra tidies up its files, it has to go through all of it. Cassandra 4.1 [logged a warning](https://cassandra.apache.org/doc/4.1/cassandra/configuration/cass_yaml_file.html) from 100 MiB on, and that is still a good rule of thumb.

So the time has to become part of the partition key. This is called **bucketing**:

<!-- run: cassandra big -->
```sql
CREATE TABLE views_by_book_and_month (
    product_id  int,
    month       text,
    viewed_at   timestamp,
    session_id  uuid,
    customer_id int,
    came_from   text,
    PRIMARY KEY ((product_id, month), viewed_at, session_id)
) WITH CLUSTERING ORDER BY (viewed_at DESC, session_id DESC);
```
```text
```

In its best month the book was ordered 6,235 times. That gives 623,500 views and 29 MB, and in the next month a new partition begins. A slow seller gets partitions of a few kB, which does no harm.

![Size of the partition of the bestseller over three years. Without buckets it grows to more than 500 MB, with one partition per month none is larger than 29 MB](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/10_nosql_databases/07_wide_column_modeling_growth.svg)

How long should a bucket be? Solve the formula for $T$ and leave some room for success. In the best month $623{,}500\cdot47\text{ B}/31\approx0.95$ MB arrive per day, so with a limit of 100 MB a bucket could last $100/0.95=105$ days, more than three months. With ten times the views it would be 10 days, so a bucket per week. Shorter is not simply better, because the program must now know which buckets to ask. "The last ten views" on the first of January, a few minutes after midnight, finds three rows in the new month and has to go on in the old one. "All views of the year" are twelve queries.

## Everybody writes to the same place

A partition can be small and still cause trouble. All orders of today go into the partition of today in `orders_by_day`. With three copies of each partition, three servers receive every order of the shop, and the other 27 watch. Tomorrow it is the turn of three others. For our shop with a few thousand orders per day that does not matter at all. With 30,000 orders per second it is the end, however many servers one buys, because the busiest partition can never be faster than one server.

Then one splits artificially. Add a column `shard` to the partition key, `((order_date, shard), order_id)`, and set it to the remainder of the order number divided by 16. The orders of a day are then spread over 16 partitions on different servers, each with a sixteenth of the writes. To read the day, the program asks all 16 and merges the answers. It is the same trade as with the split counter in [key-value modeling](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/06_key_value_modeling.md), cheaper writing against dearer reading.

The worst partition keys have few values and one of them very often: the country, the status, "is a member". They are too large and too busy at the same time. A good one has many values, is known at every read, and no single value is responsible for a noticeable share of the traffic.

## From the question to the table

So the way goes like this. Write down each question with its `WHERE` and its order. What is always given with `=` becomes the partition key, and what is sorted or asked for as a range becomes the clustering columns. Something that makes the row unique comes last. Then calculate the largest partition with $S=r\cdot b\cdot T$ for the most successful book and not for the average one, and add a bucket if necessary. Estimate how often the busiest partition is written. Then decide who writes the copies, and what happens if one is missing.

If you do this for the shop as it is, with a million orders in three years, the result is clear: don't. All its orders fit into the memory of a single PostgreSQL server, which answers these questions and those that nobody has thought of yet, and which checks the foreign keys. The average rate is one order every 95 seconds. The model begins to pay when the writes no longer fit on one machine, when the service must go on although a machine or a whole data center is missing, and when the questions are known and few. Views, measurements of sensors, messages and activity logs are of this kind, which is where such databases are mostly found. And even then the monthly report is made elsewhere, in a [warehouse](https://github.com/djeada/Databases-Notes/blob/main/notes/13_big_data/01_data_warehousing.md) that likes to read everything.

## Questions

<details>
<summary>1. The page "my orders" gets a filter: only the open ones. Do you need a new table?</summary>

Probably not. The customer is given, so the query stays within one partition. `WHERE customer_id = 1 AND status = 'open' ALLOW FILTERING` reads the orders of one customer and throws most of them away, and even the most eager customers have only some hundred. The program could filter as well. A table `((customer_id), status, order_date, order_id)` would be tidier for this one question. But the status is then part of the key, and changing it means deleting one row and inserting another.

</details>

<details>
<summary>2. A sensor sends a row of 60 bytes every second. How long may a bucket be if a partition should stay below 100 MB?</summary>

It produces $60\cdot86{,}400\approx5.2$ MB per day, so 100 MB are full after 19 days. A bucket per week makes 36 MB and leaves room for more columns. A bucket per day would work too, but a chart of the last month would then be 30 queries instead of 5.

</details>

<details>
<summary>3. Somebody proposes <code>PRIMARY KEY ((order_id))</code> for the orders, because then the load is spread perfectly. What is wrong?</summary>

The spreading is perfect, and nothing else is. Such a table answers only "show order 769903". The orders of Alice are scattered over all servers, and there is no order among them. A partition key has to do two things, spread the load and keep together what is read together, and here the second is missing.

</details>

<details>
<summary>4. A day is split into 16 shards, but there are only 10 servers with one copy each. Does the busiest server get a tenth of the writes?</summary>

No, more. The hash throws 16 partitions at 10 servers at random. Even the most even result would give 2 to some and 1 to others, so 2 of 16, or 12.5%. In a small simulation the busiest server had nearly 4 on average, which is 24% of the writes. With 256 shards it was 13%, close to a tenth, but then each read needs 256 queries.

</details>
