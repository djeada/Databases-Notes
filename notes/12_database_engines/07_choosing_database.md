# Choosing a Database

Four people sit in the office of the bookshop and argue. One wants MongoDB, "because it scales". One has read how a film service uses Cassandra. One always takes PostgreSQL. The fourth has a table on a slide in which every database has stars for *speed*, *flexibility* and *reliability*. After an hour somebody asks how many orders the shop has per day. Nobody knows.

This note begins with that question. Most candidates drop out as soon as there are a few numbers on the table, and the numbers can be had in ten minutes. What kinds of databases there are is explained in [Types of Databases](https://github.com/djeada/Databases-Notes/blob/main/notes/01_introduction_to_databases/02_types_of_databases.md). Here we decide.

## How much is it, really?

The shop has three years of orders. We ask them:

<!-- run: postgres big -->
```sql
SELECT date_part('year', order_date) AS year, count(*) AS orders
FROM orders GROUP BY year ORDER BY year;

SELECT order_date AS busiest_day, count(*) AS orders
FROM orders GROUP BY order_date ORDER BY orders DESC LIMIT 1;

SELECT round(sum(quantity * unit_price_cents) / 100.0 / count(DISTINCT order_id)) AS dollars_per_order
FROM order_items;

SELECT pg_size_pretty(pg_database_size('shop')) AS size,
       pg_database_size('shop') / (SELECT count(*) FROM orders) AS bytes_per_order;
```
```text
 year | orders
------+--------
 2023 | 263588
 2024 | 334222
 2025 | 402190
(3 rows)

 busiest_day | orders
-------------+--------
 2025-12-16  |   2067
(1 row)

 dollars_per_order
-------------------
                92
(1 row)

  size  | bytes_per_order
--------+-----------------
 217 MB |             227
(1 row)
```

On the busiest day of three years, 2,067 people have ordered something. Suppose a tenth of them came in the busiest hour. Then the database had to write

$$
\frac{2{,}067\cdot 0.1}{3{,}600\ \text{s}}=0.06
$$

orders per second, one every 17 seconds. Each order is preceded by, say, a hundred page views, which makes 6 reads per second. And everything the shop has ever sold takes 217 MB. It fits into the memory of a telephone.

On an ordinary SSD, PostgreSQL confirms [3,914 orders per second](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/05_durability.md#what-the-waiting-costs) from one connection and 20,847 from 64. So the shop uses one part in sixty thousand of what the simplest of all solutions can do. "Because it scales" was not an argument. It was an answer to a question that nobody had.

## How long will that last?

But the shop is growing! It is, by 20 to 27% per year, as the first table says. If the load is $r$ today and grows by the factor $g$ every year, it reaches the limit $L$ after

$$
n=\frac{\ln(L/r)}{\ln g}
$$

years. With $r=0.06$, $L=3{,}914$ and $g=1.25$ this is $\ln(65{,}000)/\ln(1.25)=50$ years. If the shop doubles every year, it is 16. If it becomes ten times as large every year, which has happened to a few companies, it is still almost five.

![The number of orders per second in the busiest hour over the years, on a logarithmic axis, for growth by 25%, by 100% and by 900% per year, with the limits of one and of 64 connections. The three lines reach the first limit after 50, 16 and 5 years](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/12_database_engines/07_choosing_database_growth.svg)

Two things can spoil this calculation, and both can be counted as well. The first is a different kind of data. If the website stores every page view, it is not one row per order but a hundred, and if a warehouse sends a temperature every second from 500 shelves, that is 500 rows per second and 16 billion per year. Such data deserve a calculation of their own. The second is a single row that everybody wants. The stock of a bestseller allows only [as many sales](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/14_distributed_sql.md#one-book-fifteen-times-a-second) as commits fit one after another, however large the cluster is. How to make a forecast that one can rely on is shown in [Capacity Planning](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/03_capacity_planning.md).

## Three questions, five engines

The load does not decide, then. What about the kind of work? The program [`same_questions.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/12_database_engines/same_questions.py) gives five engines the same million orders and asks each of them for three things: one order by its number (*lookup*), one new order that is safe on the disk (*commit*), and the sales of each book over all 1.8 million order lines (*report*). For the report it shows the best of many tries, because other work on the computer can only add time. In this order:

<!-- run: sqlite big varies: number -->
```console
$ python -m same_questions
SQLite           23 µs     1264 µs     996 ms
```

<!-- run: postgres big varies: number -->
```console
$ python -m same_questions
PostgreSQL      144 µs      391 µs      72 ms
```

<!-- run: mysql big varies: number -->
```console
$ python -m same_questions
MySQL           372 µs     6344 µs    3471 ms
```

<!-- run: clickhouse big varies: number -->
```console
$ python -m same_questions
ClickHouse     3257 µs    61405 µs      19 ms
```

<!-- run: redis varies: number -->
```console
$ python -m same_questions
Redis            77 µs      447 µs          -
```

These are times on one busy computer, from one Python program, with the default settings. If you repeat it, some will be twice as high or half as high, so do not read a ranking into them. Look at the powers of ten.

![The fifteen numbers as a table with colors, dark for slow. In the column for the lookup only ClickHouse stands out, for the commit again ClickHouse, for the report SQLite and MySQL, and Redis has no report at all](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/12_database_engines/07_choosing_database_answers.svg)

Finding one order takes less than half a millisecond in all four that are made for it. A customer whose page takes 100 ms to travel to him will never notice which one it was. Redis, the fastest of the servers, saves about as much time as sound needs for a few centimeters.

The large differences are at the ends. ClickHouse is the best at the report and the worst at single orders, because there [every INSERT is a folder](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/13_clickhouse.md#each-insert-is-a-folder). For the report PostgreSQL is not far behind, since 1.8 million lines are not many. The distance [grows with the table](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/13_clickhouse.md#when-does-it-pay). Redis cannot answer the report at all. It knows a million keys with a text behind each, and the adding up would be the task of your program. SQLite is quick at the lookup because [nobody has to be asked](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/01_sqlite.md#nobody-to-talk-to), but only one can write at a time.

So the engine matters where it is built for the opposite of what you do. In between it hardly matters, and other questions decide.

## The questions that do decide

*What must change together?* In the shop an order, its lines and the stock are one matter. If the stock goes down and the order is missing, somebody has to search for the difference by hand. That calls for [transactions](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/01_transactions_intro.md) over several tables, and for rules that the database enforces itself. All relational databases have them. Documents have them [for a single document](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/04_mongodb.md) without further effort, key-value and wide-column stores mostly for a single key.

*Do you know the questions in advance?* Cassandra wants [one table for each question](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/07_wide_column_modeling.md), and a new question means a new table and filling it. If the owner asks every Monday for something that he has never asked before, he needs SQL and joins. If ten questions are known and will still be the same in five years, the other way can be right.

*How much may be lost, and how long may the shop be closed?* Here two numbers are to be named, and by the owner, not by the technician. With one backup per night, a fire costs up to a day of orders. On an average day that is $912\cdot 92=84{,}000$ dollars, on the busiest one 190,000. If he does not want that, a [log archive](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/01_backup_and_recovery_strategies.md) reduces it to minutes and a [synchronous standby](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/04_synchronous_vs_asynchronous_replication.md) to nothing. All of them exist for each of the established databases. So this question decides less about the product than about the second server.

*Where are the people who write?* If all sit in one program on one device, SQLite is enough. If they are in one region, so is one server. If they are on two continents and all need the same rows, each commit costs [a journey of 70 ms](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/14_distributed_sql.md#what-light-allows) that nobody can buy off.

*Who gets up at night?* Somebody will have to restore a backup, install an update and find out why everything is slow. A database that three people in the team know well is better than one that suits the task a bit better and that nobody knows. If nobody wants to do this work, it can be [rented](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/06_aws_services.md), and then the list of what the provider offers is the list of candidates.

*What does it cost to leave again?* Ordinary SQL can be taken from one relational database to another with some work. The query language of a single vendor cannot. The license belongs here too. Some products have changed theirs, such as [Elasticsearch](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/12_elasticsearch_and_opensearch.md).

And what about the pictures of the book covers? They belong in no database of this list. A cover of 200 kB is as large as 900 orders. Files go into an object store, and the database keeps the address.

## When a second one is needed

Each further database is a copy that lags behind, has a backup of its own and can fail on its own. What that costs, and what the first one can do instead, is calculated in [Operating NoSQL](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/10_operating_nosql_and_polyglot_persistence.md#do-you-need-a-second-database). So do not start with it. Write down now which number would make you do it:

| if you measure this | look at |
|---|---|
| the same rows are read thousands of times per second and may be some seconds old | [Redis](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/10_redis.md) as a cache |
| reports read gigabytes, and people wait for them | [ClickHouse](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/13_clickhouse.md) |
| customers search and do not find, although the book is there | [OpenSearch](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/12_elasticsearch_and_opensearch.md) |
| questions follow relations over four or more steps | [Neo4j](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/05_neo4j.md) |
| more is written than the largest server can take, always by known keys | [Cassandra](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/11_cassandra.md) |
| the same, but with transactions, or a region may fail without a pause | [distributed SQL](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/14_distributed_sql.md) |

## On one page

The meeting ends with a page that everybody can read again in two years:

> We take PostgreSQL on one server, with a standby in another building.
> In the busiest hour we write 0.06 orders per second, and one server can do 3,900.
> The data have 217 MB and grow by about 90 MB per year.
> An order, its lines and the stock have to change together.
> We may lose no confirmed order and be closed for 15 minutes.
> Three of us know PostgreSQL. MySQL would have done as well, but only one knows it.
> We look at this again when we write 100 orders per second in the busiest hour, when a report takes longer than 10 seconds, or when the data in daily use no longer fit into the memory.

The last sentence is the most useful one. It says under which circumstances the decision is wrong, and it can be watched by a machine. And note what the page does not contain: a word like *scalable*.

For another shop the page would look different. An app that has to work on a hiking trail without a network takes [SQLite](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/01_sqlite.md). A company in which everything runs on [SQL Server](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/09_sql_server.md) stays with it. A network of weather stations with 50,000 measurements per second begins somewhere else. But they all begin with the same ten minutes.

## Questions

<details>
<summary>1. A start-up expects a million users. Each opens the app five times a day, which causes 20 reads and 2 writes each time. The busiest hour has a tenth of the day. Does one server suffice?</summary>

There are 5 million visits per day, 500,000 in the busiest hour, 139 per second. That makes 2,780 reads and 278 writes per second. Yes, one ordinary server can do that, if the queries have indexes and the data in use fit into its memory. And the million users have to come first.
</details>

<details>
<summary>2. Someone objects that a test on one computer says nothing about production. What is it good for then?</summary>

It cannot say whether PostgreSQL will need 0.1 or 0.3 ms on your server. It can show differences of a hundred times and more, which come from the design and are found on any computer: a column store is slow at single orders everywhere. It also gives an upper limit to compare the need with. If the two are close together, a real [load test](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/11_benchmarking_load_testing_and_capacity.md) with your own queries is necessary. Here they are 65,000 times apart.
</details>

<details>
<summary>3. The product data of the shop have very different attributes: books have pages, games have an age, calendars have a year. Is this a reason for a document database?</summary>

Not by itself. The common part, number, title, price and stock, remains in columns, and the rest fits into one column of the type `jsonb` in PostgreSQL or `JSON` in MySQL, which can be searched and indexed. A document database becomes interesting if nearly everything is like that and if a product is always read and written as a whole.
</details>

<details>
<summary>4. A team has chosen a distributed database "to be on the safe side for later". What does this cost it today?</summary>

At least three servers instead of one, for each environment. Commits that wait for a majority of them. Transactions that have to be repeated after error 40001. Some features of PostgreSQL that are missing, and fewer people who know the system. In return it gets something it may need in 16 or 50 years. If the shop keeps to standard SQL, it can move when the time comes, and by then it will know its real load.
</details>
