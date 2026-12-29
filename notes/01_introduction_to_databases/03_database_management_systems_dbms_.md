# Database Management Systems (DBMS)

Alice opens the page "My orders" in the bookshop. The website shows the last two, with their dates. For that it has sent one sentence to the database:

<!-- run: postgres big -->
```sql
SELECT order_id, order_date FROM orders WHERE customer_id = 1 ORDER BY order_id DESC LIMIT 2;
```
```text
 order_id | order_date
----------+------------
   769903 | 2025-06-22
   606432 | 2025-01-10
(2 rows)
```

The shop has a million orders, and the answer was there before Alice had moved her finger from the mouse. The sentence says *what* is wanted. It does not say in which file the orders are, or how to find two of them among a million. Somebody has to work that out, for every question anew.

This somebody is the **database management system**, or DBMS: the program that stands between everybody who wants something and the files in which the data lie. This note follows Alice's question through one such system, PostgreSQL. It arrives, it is understood, a way is chosen, the way is walked, and the answer goes back. At the end we shall see where the time goes, and what else the system does while nobody asks.

## The question arrives

PostgreSQL is a **server**. It is a program that runs all the time, often on a computer of its own, and waits for others to call. The website is a **client**. Client and server exchange messages, and one can listen to them. The program [`overheard.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/01_introduction_to_databases/overheard.py) asks Alice's question and prints everything that crosses the line:

```console
$ python -m overheard
client  Query             97 bytes  "SELECT order_id, order_date FROM orders WHERE customer_id = 1 ORDER BY order_id DESC LIMIT 2"
server  RowDescription    62 bytes  order_id, order_date
server  DataRow           30 bytes  2 6 '769903' 10 '2025-06-22'
server  DataRow           30 bytes  2 6 '606432' 10 '2025-01-10'
server  CommandComplete   13 bytes  "SELECT 2"
server  ReadyForQuery      5 bytes  I
```

One message goes to the server, and it is simply the text of the question. Five short ones come back: the names of the columns, two rows, the remark that the statement has produced two rows, and "ready for the next one". That is all that a client ever sees. It never touches the files, and it needs no right to do so. That is why the server can give each client exactly what it is allowed to see.

For each client the server starts a helper, a process that serves nobody else until the client says goodbye. From now on we look over the shoulder of this helper.

## Does the question make sense?

First comes the grammar. The **parser** takes the sentence apart and checks that it is SQL. It knows nothing about the shop. Then the names are looked up: is there a table `orders`, and does it have these columns? We can find out where a question fails by asking three wrong ones:

```sql
SELEC order_date FROM orders;
SELECT order_day FROM orders;
SELECT stock / 0 FROM products;
```
```text
ERROR:  syntax error at or near "SELEC"
LINE 1: SELEC order_date FROM orders;
        ^
ERROR:  column "order_day" does not exist
LINE 1: SELECT order_day FROM orders;
               ^
HINT:  Perhaps you meant to reference the column "orders.order_date".
ERROR:  division by zero
```

The first is not a sentence. The second is a correct sentence about a column that does not exist, and PostgreSQL even has a guess at what was meant. The third is correct in both respects. Nothing is wrong with it until somebody really divides, and so it fails only at the last station.

Where does the system look up the names? In tables. The description of the database, called the **catalog**, is stored like everything else, and one can ask for it:

```sql
SELECT attname AS column_name, atttypid::regtype AS type
FROM pg_attribute WHERE attrelid = 'orders'::regclass AND attnum > 0;
```
```text
 column_name |       type
-------------+-------------------
 order_id    | integer
 customer_id | integer
 order_date  | date
 status      | character varying
(4 rows)
```

Therefore a program can find out by itself which tables a database has, and every tool with a graphical window does just that.

## Which way?

Now the question is understood, and there are several ways to answer it. The part that chooses one is called the **planner** or optimizer. With `EXPLAIN` it tells what it has decided, without doing it:

```sql
SET max_parallel_workers_per_gather = 0;  -- one helper is enough, and the plans are shorter
EXPLAIN SELECT order_id, order_date FROM orders WHERE customer_id = 1 ORDER BY order_id DESC LIMIT 2;
```
```text
SET
                                          QUERY PLAN
----------------------------------------------------------------------------------------------
 Limit  (cost=0.42..3670.64 rows=2 width=8)
   ->  Index Scan Backward using orders_pkey on orders  (cost=0.42..34867.43 rows=19 width=8)
         Filter: (customer_id = 1)
(3 rows)
```

This is clever. The orders are numbered in the sequence in which they came in, and there is an index on the number. An **index** is a sorted directory of a table, like the one at the end of a book. PostgreSQL wants to start with the newest order and go backwards, look at the customer of each one, and stop as soon as it has met Alice twice.

The numbers after `cost` are the price that the planner has calculated in advance. They are no seconds, but they allow a comparison. Its other idea appears if we forbid it to use an index in this way:

```sql
SET enable_indexscan = off;
EXPLAIN SELECT order_id, order_date FROM orders WHERE customer_id = 1 ORDER BY order_id DESC LIMIT 2;
RESET enable_indexscan;
```
```text
SET
                              QUERY PLAN
-----------------------------------------------------------------------
 Limit  (cost=18884.19..18884.19 rows=2 width=8)
   ->  Sort  (cost=18884.19..18884.24 rows=19 width=8)
         Sort Key: order_id DESC
         ->  Seq Scan on orders  (cost=0.00..18884.00 rows=19 width=8)
               Filter: (customer_id = 1)
(5 rows)

RESET
```

Read the whole table (`Seq Scan`), keep Alice's orders, sort them, take two. The price is 18,884, five times as much. How it comes about is easy to see. The table fills 6,384 pages of 8 kB, and each costs 1 point. A million rows cost 0.01 points each for taking them into the hand, and 0.0025 for the comparison with Alice:

$$
6{,}384+1{,}000{,}000\cdot(0.01+0.0025)=18{,}884 .
$$

So the planner adds up the work on paper and takes the cheapest way that it finds. It has to guess, though. `rows=19` is the number of orders that an ordinary customer has on average, and it assumes that they are spread evenly over the three years. Whether this is true of Alice we shall see at the next station.

What the planner cannot do is invent a better way that does not exist. If the shop often asks for the orders of a customer, it should have a directory for that:

```sql
CREATE INDEX orders_customer ON orders (customer_id);
EXPLAIN SELECT order_id, order_date FROM orders WHERE customer_id = 1 ORDER BY order_id DESC LIMIT 2;
```
```text
CREATE INDEX
                                        QUERY PLAN
-------------------------------------------------------------------------------------------
 Limit  (cost=77.89..77.90 rows=2 width=8)
   ->  Sort  (cost=77.89..77.94 rows=19 width=8)
         Sort Key: order_id DESC
         ->  Bitmap Heap Scan on orders  (cost=4.57..77.70 rows=19 width=8)
               Recheck Cond: (customer_id = 1)
               ->  Bitmap Index Scan on orders_customer  (cost=0.00..4.57 rows=19 width=0)
                     Index Cond: (customer_id = 1)
(7 rows)
```

Not a letter of the question has changed, and neither has the answer. But now there is a third way, for 78 points: look up Alice in the new index, fetch her few orders, sort them. This is the reason why SQL says what and not how. A better way can be added years later, and the website does not have to know about it.

## Walking the way

The **executor** carries out the plan. It works like a bucket chain. The top line asks the line below for a row, that one asks the next, and only the lowest line goes to the table. `EXPLAIN` with the word `ANALYZE` really does the work and counts. We compare the new way with the clever one from before, for which we hide the index for a moment:

<!-- run: postgres big varies: /shared (hit=\d+)? ?(read=\d+)?/ -->
```sql
EXPLAIN (ANALYZE, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT order_id, order_date FROM orders WHERE customer_id = 1 ORDER BY order_id DESC LIMIT 2;

BEGIN;
DROP INDEX orders_customer;
EXPLAIN (ANALYZE, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT order_id, order_date FROM orders WHERE customer_id = 1 ORDER BY order_id DESC LIMIT 2;
ROLLBACK;
SELECT array_agg(order_id ORDER BY order_id) AS alices_orders FROM orders WHERE customer_id = 1;
```
```text
                                    QUERY PLAN
-----------------------------------------------------------------------------------
 Limit (actual rows=2.00 loops=1)
   Buffers: shared hit=2 read=8
   ->  Sort (actual rows=2.00 loops=1)
         Sort Key: order_id DESC
         Sort Method: top-N heapsort  Memory: 25kB
         Buffers: shared hit=2 read=8
         ->  Bitmap Heap Scan on orders (actual rows=7.00 loops=1)
               Recheck Cond: (customer_id = 1)
               Heap Blocks: exact=7
               Buffers: shared hit=2 read=8
               ->  Bitmap Index Scan on orders_customer (actual rows=7.00 loops=1)
                     Index Cond: (customer_id = 1)
                     Index Searches: 1
                     Buffers: shared read=3
(14 rows)

BEGIN
DROP INDEX
                                    QUERY PLAN
----------------------------------------------------------------------------------
 Limit (actual rows=2.00 loops=1)
   Buffers: shared hit=3587
   ->  Index Scan Backward using orders_pkey on orders (actual rows=2.00 loops=1)
         Filter: (customer_id = 1)
         Rows Removed by Filter: 393567
         Index Searches: 1
         Buffers: shared hit=3587
 Planning:
   Buffers: shared hit=5
(9 rows)

ROLLBACK
                   alices_orders
----------------------------------------------------
 {122249,126122,157515,408174,481985,606432,769903}
(1 row)
```

Look at the word `Buffers`. It counts the pages that were needed. With the index on the customer they are ten: three to find Alice in the index and seven for her seven orders. The clever way needed 3,587. Alice has only seven orders and has bought nothing in the last six months, and so PostgreSQL walked past 393,567 orders of other people before it met her second one. (`Rows Removed by Filter` counts them.) Reading everything would have meant 6,384 pages.

![The million orders as a bar from the oldest to the newest, three times, with Alice's seven orders marked. The first way reads the whole bar, 6,384 pages. The second starts at the newest and stops after 39 percent, 3,587 pages. The third goes straight to the seven orders, 10 pages](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/01_introduction_to_databases/03_database_management_systems_dbms__ways.svg)

How to read such plans is the subject of a [note of its own](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/07_execution_plans_statistics_and_cardinality.md), and so are [indexes](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/05_indexing.md).

The executor does not read files itself. It asks for pages, and the **buffer pool** hands them out, a piece of memory in which recently used pages are kept. `hit` means that the page was already there, `read` that it had to be fetched. This is why the same question is often quicker the second time. The [note on storage](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/01_how_tables_and_indexes_are_stored_on_disk.md) follows a page from the file to the row.

## A change writes a diary first

So far we have only read. When something is changed, one more station is added. Bob cancels the newest order, and then he changes his mind. The extension `pg_walinspect` shows what PostgreSQL has written to the disk for the second change:

<!-- run: postgres big -->
```sql
CREATE EXTENSION pg_walinspect;
UPDATE orders SET status = 'cancelled' WHERE order_id = 1000000;

SELECT pg_current_wal_insert_lsn() AS start \gset
UPDATE orders SET status = 'open' WHERE order_id = 1000000;

SELECT resource_manager, record_type, record_length AS bytes
FROM pg_get_wal_records_info(:'start', pg_current_wal_insert_lsn())
WHERE resource_manager IN ('Heap', 'Transaction');
```
```text
CREATE EXTENSION
UPDATE 1
UPDATE 1
 resource_manager | record_type | bytes
------------------+-------------+-------
 Heap             | HOT_UPDATE  |    73
 Transaction      | COMMIT      |    34
(2 rows)
```

Two short entries, 107 bytes together. "On this page, this row gets a new version", and "this change is valid" (`COMMIT`). They stand in the **write-ahead log**, a diary that is only ever added to at the end. The page of 8,192 bytes itself has been changed in memory only and goes to its file later, together with other changes. If the computer fails before that, the server reads the diary at the next start and does the work again. So Bob gets the message "done" after 107 bytes instead of a whole page, and it is a reliable message all the same. A change in a dozen places still needs only one piece of writing, at the end of the diary. More about this in the notes on [durability](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/05_durability.md) and on [recovery after a crash](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/07_crash_recovery_in_databases.md).

## Where does the time go?

PostgreSQL can report how long a question stays at each station. The program [`stations.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/01_introduction_to_databases/stations.py) collects these reports for three questions, in millionths of a second. The last column is the time that passes in the program between question and answer:

<!-- run: postgres big varies: number -->
```console
$ python -m stations
                            syntax   names    plan  execution  program waits
Alice's last two orders          8      14      35         21            172
one order with its books        12      23     324         50            538
orders in each month            21      44      68    281,237        263,628
```

![The share of the time at each station for three questions. For Alice's two orders more time goes into understanding and planning than into the execution, for an order with its books nearly everything is planning, and for the orders of each month nearly everything is execution](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/01_introduction_to_databases/03_database_management_systems_dbms__stations.svg)

This may be a surprise. For a small question the thinking takes longer than the doing. Four tables can be joined in many different sequences, and the planner compares them, although in the end only a handful of pages are read. For the question about all months it is the other way round. There the execution takes thousands of times as long as everything before it, and it pays to think well.

Two pieces of advice follow. A website that asks the same small question a thousand times per second can hand it in once with a blank for the number of the customer, as a [prepared statement](https://www.postgresql.org/docs/18/sql-prepare.html). Then PostgreSQL need not take it apart each time. And if a question is slow, first find out at which station. An index helps the execution. It does not help if the program sends [a hundred questions instead of one](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/08_connection_pooling_batching_and_n_plus_one.md), or if the question waits because somebody else is changing the same row.

## Who else is at work?

The server is not one process but a small team:

<!-- run: postgres big -->
```console
$ ps -o args= --ppid $(head -1 $PGDATA/postmaster.pid) | grep -v 'autovacuum worker' | sort
postgres: autovacuum launcher
postgres: background writer
postgres: checkpointer
postgres: io worker 0
postgres: io worker 1
postgres: io worker 2
postgres: logical replication launcher
postgres: shop shop [local] idle
postgres: walwriter
```

The one that ends in `idle` is the helper of our client, who has nothing to do just now. With a hundred clients there are a hundred like it. They must not get into each other's way, and that is one of the hardest tasks of the whole system. If Alice changes a row while Bob reads it, Bob goes on seeing the old version, and if both want to change it, one of them has to wait. The chapter on [concurrency](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/01_shared_vs_exclusive_locks.md) is about nothing else.

The others work for all. The `walwriter` writes the diary, and the `checkpointer` and the `background writer` carry changed pages to their files. The `io workers` fetch pages in advance. The `autovacuum launcher` sends somebody to [clear away old versions of rows](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/12_write_performance_vacuum_and_bloat.md) that nobody can see any more. The `logical replication launcher` looks after [copies on other servers](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/01_intro_to_replication.md), if there are any.

## Other systems, same stations

Not every DBMS is a server. **SQLite** is a library that becomes part of your own program. There is no line to listen to, no helper and no team. The program itself reads the file, and it has to finish its work before another one may write. But a question passes the same stations, grammar, names, plan, execution, and changes are written down in a second place first. The [note on SQLite](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/01_sqlite.md) shows what this simplicity gives and takes.

MySQL has a server with threads instead of processes. MongoDB takes its questions as documents instead of SQL, and has a planner, a cache and a diary too. In a [distributed](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/01_distributed_database_systems.md) system the plan also says which server does what, and the messages between the servers often cost more than the work.

If you rent a database from a cloud provider, it is again the same system. The provider starts the server, installs new versions and makes backups. The tables, the indexes and the questions remain your job, and a bad question is as slow there as at home.

## What it does not do

The DBMS keeps what you have told it, and it does what you ask. If a colleague deletes last year's orders by mistake and the deletion is committed, the system has worked perfectly. The diary will even make sure that they stay deleted after a crash. Only a [backup](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/01_backup_and_recovery_strategies.md) brings them back.

It also does not know who sits in front of the website. For PostgreSQL there is one client, the website, and that one [may read all orders](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/08_identity_authentication_and_access_control.md). That Alice sees only her own is the work of the condition `customer_id = 1`, and the website has to put the right number there. The planner will find a very quick way to the orders of a stranger as well.

## Questions

<details>
<summary>1. A table has one page with 40 rows. There is an index on the column that you ask for, but the plan shows that PostgreSQL reads the whole table. Is that a mistake?</summary>

No. Reading the table costs $1+40\cdot0.0125=1.5$ points. The way through the index needs at least one page of the index and then the same page of the table, so it cannot be cheaper. This is why experiments with three rows tell you nothing about indexes. The planner will change its mind by itself when the table has grown, provided that its statistics are up to date.

</details>

<details>
<summary>2. The clever plan, backwards from the newest order, was a bad choice for Alice. For which customers is it a good one?</summary>

For those who order often, because the walk soon meets them twice. The best customer of the shop, number 47461, has 4,493 of the million orders. For this customer PostgreSQL takes the walk even when the index on `customer_id` exists. It passes 1,052 orders of others and needs 14 pages. Through the index it would have to collect all 4,493 orders and sort them. So the best plan depends on the customer, and the planner knows this because it keeps a list of the most frequent values of each column. An index on `(customer_id, order_id)` would be good for all of them. There the orders of each customer lie side by side, already sorted.

</details>

<details>
<summary>3. The program waits longer than all stations together need. Where is the rest?</summary>

On the way. The question has to travel to the server process and the rows back, both processes have to be woken up, and the library in the program turns the messages into Python objects. In our experiment both run on the same computer. With a network in between, half a millisecond is added for each question. For a question that takes 100 microseconds inside the server, that is most of the time.

</details>

<details>
<summary>4. Why does the server write the diary before the pages and not after them?</summary>

Because then every state in which the computer can fail is repairable. If the diary entry is on the disk and the page is not, the change can be repeated from the entry. If the page were written first and the entry not, there would be a change in the file of which nobody knows whether it was ever completed. The order is the whole point, and it has given the method its name, *write-ahead*.

</details>
