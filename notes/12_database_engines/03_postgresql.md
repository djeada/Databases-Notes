# PostgreSQL

Bob, who works in the office, is raising the price of a book. He has typed the change but not confirmed it yet, and then the phone rings. While he is talking, Alice opens the page of this book. She does not have to wait, she gets no error, and she sees the old price. Two years later the same shop stops taking orders. The disk is not full and nothing is broken, but the server has run out of numbers.

The two events have the same cause. PostgreSQL never overwrites a row, and it numbers the changes. This note shows how that works, down to the numbers, and two other things that surprise people who come from another database: every customer gets a process of their own, and the database can learn new data types from strangers.

## One customer, one process

SQLite is [a library](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/01_sqlite.md) in the program, and MySQL is [one process with many threads](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/02_mysql.md#looking-inside). PostgreSQL is a family of processes. We can ask it who is there:

<!-- run: postgres -->
```console
$ psql -c "SELECT backend_type, count(*) FROM pg_stat_activity GROUP BY backend_type ORDER BY backend_type"
         backend_type         | count
------------------------------+-------
 autovacuum launcher          |     1
 background writer            |     1
 checkpointer                 |     1
 client backend               |     1
 io worker                    |     3
 logical replication launcher |     1
 walwriter                    |     1
(7 rows)
```

The **client backend** is ours. It has been started for our connection by the parent of the family, the **postmaster**, and [serves nobody else](https://www.postgresql.org/docs/18/connect-estab.html). The others are the staff. The *walwriter* writes the [log](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/07_crash_recovery_in_databases.md), the *checkpointer* and the *background writer* bring changed pages to the files, the *io workers* read pages ahead for everybody, and the *autovacuum launcher* sends out cleaners, of whom we will hear again.

Processes are walled off from each other by the operating system. If one of them goes wild, it cannot damage the private memory of another. But they have to work on the same tables, so there is one region that all of them see, the **shared buffers**, 128 MB by default. What one customer has fetched from the disk is there for the next. We start the server afresh and let two customers, each with a new process, read the same table:

<!-- run: postgres varies: /(hit|read)=(1\d+|[2-9]\d+)/ -->
```console
$ pg_ctl restart --silent --log server.log --options "-k $PGHOST" > /dev/null
$ for customer in Alice Bob; do
>   echo "$customer: $(psql -qAtc "EXPLAIN (ANALYZE, BUFFERS, COSTS OFF) SELECT * FROM products" | sed -n 2p)"
> done
Alice:   Buffers: shared read=1 dirtied=1
Bob:   Buffers: shared hit=1
```

The first one had to read the page (and left a small mark on it, which is why it counts as *dirtied*). The second one found it in memory, a hit. How to read such plans is the subject of [another note](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/07_execution_plans_statistics_and_cardinality.md).

The shared region has a price. What happens if one process dies in the middle of its work, because the machine is short of memory and the operating system picks a victim? We do it ourselves, with `kill -9`, to a customer who is only waiting:

<!-- run: postgres varies: /PID \d+/ -->
```console
$ psql -c "SELECT pg_sleep(60)" > bob.txt 2>&1 &
> sleep 1
> kill -9 $(psql -Atc "SELECT pid FROM pg_stat_activity WHERE query LIKE '%sleep(60)' AND pid <> pg_backend_pid()")
> sleep 2; grep -E 'terminat|recovery|ready' server.log | tail -5 | cut -d ' ' -f 5-
LOG:  terminating any other active server processes
LOG:  all server processes terminated; reinitializing
LOG:  database system was not properly shut down; automatic recovery in progress
LOG:  checkpoint starting: end-of-recovery immediate wait
LOG:  database system is ready to accept connections
```

One customer was shot, and all were sent home. The postmaster cannot know whether the dead process was just writing to the shared memory. So it trusts nothing in there, ends every other process, throws the memory away and repairs the database from the log. This takes a moment, and no confirmed order is lost, but every open transaction is. That is why one never uses `kill -9` here, and has `SELECT pg_terminate_backend(pid)` instead, which asks the process to leave in an orderly way.

A process also costs more than a thread, both at the start and while it is there. A few hundred connections are no problem, a few thousand are, and then a [connection pool](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/08_connection_pooling_batching_and_n_plus_one.md#the-price-of-a-connection) belongs in front of the server.

## Two numbers on every row

Now to Bob and his phone call. Each transaction that changes something gets a number, counted up from one to the next. Each version of a row carries two of them in columns that one does not see unless one asks for them: `xmin`, the transaction that wrote this version, and `xmax`, the transaction that replaced or deleted it. Bob is `B`. Alice buys something in between, and looks at the price twice.

<!-- run: postgres -->
```text
B> BEGIN;
BEGIN
B> UPDATE products SET price_cents = 2700 WHERE product_id = 20;
UPDATE 1
B> SELECT pg_current_xact_id();
 pg_current_xact_id
--------------------
                761
(1 row)
A> INSERT INTO orders VALUES (104, 1, '2025-01-13', 'open');
INSERT 0 1
A> SELECT pg_current_snapshot();
 pg_current_snapshot
---------------------
 761:763:761
(1 row)
A> SELECT xmin, xmax, price_cents FROM products WHERE product_id = 20;
 xmin | xmax | price_cents
------+------+-------------
  758 |  761 |        2500
(1 row)
B> COMMIT;
COMMIT
A> SELECT pg_current_snapshot();
 pg_current_snapshot
---------------------
 763:763:
(1 row)
A> SELECT xmin, xmax, price_cents FROM products WHERE product_id = 20;
 xmin | xmax | price_cents
------+------+-------------
  761 |    0 |        2700
(1 row)
```

Bob did not touch the row that Alice read, apart from one number. He wrote 761 into its `xmax` and put a new version beside it. Both lie in the same page of the table, and an extension lets us look at it:

```sql
CREATE EXTENSION pageinspect;
SELECT lp AS place, t_xmin AS xmin, t_xmax AS xmax
FROM heap_page_items(get_raw_page('products', 0));
```
```text
CREATE EXTENSION
 place | xmin | xmax
-------+------+------
     1 |  758 |  760
     2 |  758 |  761
     3 |  758 |    0
     4 |  761 |    0
(4 rows)
```

Places 2 and 4 are the same book. How does a process decide which of them to show? It takes a **snapshot** when the query begins, and a snapshot consists only of a few numbers. The first one above was `761:763:761`. All transactions below 761 are finished, 763 and everything above has not begun, and what is still running in between is listed after the second colon, here 761. A transaction counts as *past* if it is below the second number, not on the list, and was committed. Then the rule is short:

> A version is visible if its `xmin` is past and its `xmax` is not.

(A transaction also sees its own changes, although it is not past yet.)

Let us apply it by hand. For the old version, 758 is below 763 and not on the list, so it is past. 761 is on the list, so it is not. Visible. For the new version, 761 is not past, so it is not visible. Alice sees 2,500. After Bob's `COMMIT` the snapshot is `763:763:` with an empty list. Now 761 is past, the old version disappears for her, and the new one appears.

![Two snapshots over a line of transaction numbers. In the first, transaction 761 is still running, so the version it wrote is hidden and the one it replaced is visible. In the second it is past, and it is the other way round](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/12_database_engines/03_postgresql_snapshot.svg)

Nobody waits, because nobody has to: "reading never blocks writing and writing never blocks reading", as [the manual](https://www.postgresql.org/docs/18/mvcc-intro.html) puts it. Two people who change the same row do wait for each other, and [several notes](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/03_two_phase_locking.md) are about that. The rule explains some other things too.

The isolation levels differ in when the snapshot is taken. With `READ COMMITTED` every query takes a new one, with `REPEATABLE READ` one serves the whole transaction. [Isolation](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/04_isolation.md) shows what follows from that.

Rolling back a million changed rows takes no longer than rolling back one. PostgreSQL only notes, in two bits, that this transaction has failed, and from then on its versions are never past for anybody. MySQL has to carry every old value [back into its place](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/02_atomicity.md#where-the-old-values-wait).

The number of rows in a table is not written down anywhere. Alice and Bob may have different snapshots, so there is no single right answer, and for `count(*)` somebody has to go and count.

And outdated versions have to be cleaned up, by `VACUUM`. How much space they cost and what happens if the cleaning fails is told in [the note on writing](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/12_write_performance_vacuum_and_bloat.md).

One entry in the page does not seem to fit. The first book has an `xmax` of 760, although nobody has deleted it. That was the transaction that filled `order_items`. The foreign key makes it lock the book, so that nobody removes it at that moment, and row locks are written into the same field, with a mark that says "only locked". So never read a filled `xmax` as "deleted".

## Out of numbers

The numbers have 32 bits. That makes $2^{32}$ of them, 4.3 billion, and after that the count starts again. So "below" cannot simply mean smaller. PostgreSQL [compares in a circle](https://www.postgresql.org/docs/18/routine-vacuuming.html#VACUUM-FOR-WRAPAROUND): seen from the present, half of the numbers lie in the past and half in the future. That works as long as no row is older than half the circle, $2^{31}=2{,}147{,}483{,}648$ transactions. If one were, it would slip into the future from one moment to the next, and by our rule it would be invisible. An order from years ago would be gone.

How long does that take? A shop with 100 changing transactions per second needs

$$
\frac{2^{31}}{100\cdot 86{,}400}=249\ \text{days},
$$

and one with 1,000 per second 25 days. So it is not a problem of the distant future, and PostgreSQL has to do something about it all the time. It is a second job of `VACUUM`. Rows that have been committed long enough get a mark, **frozen**, which means past for everybody and forever, whatever number they carry. For each table the server remembers how old the oldest row without the mark can be. When this age reaches 200 million, the cleaners come, even if autovacuum has been switched off. At 1.6 billion they drop everything that is [not essential](https://www.postgresql.org/docs/18/runtime-config-vacuum.html#GUC-VACUUM-FAILSAFE-AGE) in order to be faster.

![Left: the transaction numbers as a circle, half of them past and half future, seen from the present. Right: the age of the oldest row over the days for three speeds of the shop, with the marks at 200 million, 1.6 billion and the end at 2.1 billion](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/12_database_engines/03_postgresql_numbers.svg)

And if the cleaners do not get through? We can visit the end without waiting for 249 days. The program [`turn_the_clock.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/12_database_engines/turn_the_clock.py) makes a copy of the server, on port 5433, and sets the counter of the copy forward, so that three transactions remain.

```console
$ python -m turn_the_clock 3
the next transaction has the number 2,144,484,388
$ for order in 105 106 107 108; do
>   psql -p 5433 -c "INSERT INTO orders VALUES ($order, 1, '2025-02-01', 'open')" 2>&1 | grep -E 'WARN|ERR|INSERT'
> done
WARNING:  database "template1" must be vacuumed within 3000003 transactions
INSERT 0 1
WARNING:  database "template1" must be vacuumed within 3000002 transactions
INSERT 0 1
WARNING:  database "template1" must be vacuumed within 3000001 transactions
INSERT 0 1
ERROR:  database is not accepting commands that assign new transaction IDs to avoid wraparound data loss in database "template1"
$ psql -p 5433 -c "SELECT count(*) FROM orders"
 count
-------
     7
(1 row)
```

The server does not wait for the bitter end. Three million numbers before it, it stops, because a shop that takes no orders is better than one whose orders disappear. Reading still works. The warnings begin much earlier, when 40 million are left, and stand in the log of the server where, as experience shows, nobody looks.

The way out is `VACUUM`. In our case nothing stands in its way, the server has merely had no time yet. We let it look for work every second instead of every minute, and try to order until it succeeds:

<!-- run: postgres varies: /214448\d+/ -->
```console
$ psql -p 5433 -qc "ALTER SYSTEM SET autovacuum_naptime = 1" -c "SELECT pg_reload_conf()" > /dev/null
$ for try in $(seq 60); do psql -p 5433 -c "INSERT INTO orders VALUES (108, 1, '2025-02-01', 'open')" 2> /dev/null && break; sleep 1; done
INSERT 0 1
$ psql -p 5433 -c "SELECT order_id, xmin FROM orders ORDER BY order_id"
 order_id |    xmin
----------+------------
      101 |        759
      102 |        759
      103 |        759
      104 |        762
      105 | 2144484388
      106 | 2144484389
      107 | 2144484390
      108 | 2144484391
(8 rows)
```

Order 101 was written by transaction 759, more than two billion transactions ago. It is still there and still visible, because it is frozen now.

In real life something does stand in the way, or it would not have come to this. A transaction may have been open for weeks, or a replica that no longer exists may still have a reserved place, a replication slot. Both hold on to an old snapshot, and no row version that is newer may be frozen. The hint in the error message, which we have cut off here, names these two. So this is worth a daily look, and an alarm if a number exceeds 500 million:

<!-- run: postgres -->
```sql
SELECT datname, age(datfrozenxid) < 500000000 AS healthy FROM pg_database ORDER BY datname;
```
```text
  datname  | healthy
-----------+---------
 postgres  | t
 shop      | t
 template0 | t
 template1 | t
(4 rows)
```

## A type that knows what an ISBN is

The shop wants to store the ISBN of its books. In most databases that is a text, and the check whether it is a valid one is up to the program. PostgreSQL has extensions. 46 of them have been installed along with the server here, and one knows how books are numbered:

```sql
CREATE EXTENSION isn;
ALTER TABLE products ADD COLUMN isbn isbn13 UNIQUE;
UPDATE products SET isbn = '0-306-40615-2' WHERE product_id = 10;
SELECT product_id, title, isbn FROM products WHERE isbn = '978-0-306-40615-7';
UPDATE products SET isbn = '978-0-306-40615-1' WHERE product_id = 20;
```
```text
CREATE EXTENSION
ALTER TABLE
UPDATE 1
 product_id |      title      |       isbn
------------+-----------------+-------------------
         10 | Database Basics | 978-0-306-40615-7
(1 row)

ERROR:  invalid check digit for ISBN number: "978-0-306-40615-1", should be 7
LINE 1: UPDATE products SET isbn = '978-0-306-40615-1' WHERE product...
                                   ^
```

We put in an old number with ten digits, searched for the new one with thirteen, and found the book. The type knows that the two mean the same thing, and the unique index knows it as well. And it noticed the mistyped digit. The last digit of an ISBN is calculated from the others: multiply them by 1 and 3 in turn, add up, and take what is missing to the next ten.

$$
9+3\cdot 7+8+3\cdot 0+3+3\cdot 0+6+3\cdot 4+0+3\cdot 6+1+3\cdot 5=93,\qquad 100-93=7 .
$$

What is special about it is not the arithmetic. A new type brings its own rules for comparing, and with them it works in indexes, in `ORDER BY`, in `UNIQUE` and in joins, just like an integer. That is possible because PostgreSQL keeps its own knowledge in tables. Which types, operators, functions and kinds of index exist is not fixed in the program but listed in a catalog, and `CREATE EXTENSION` adds rows to it. Not even the kinds of index are fixed. Here one is added:

```sql
SELECT string_agg(amname, ', ' ORDER BY amname) AS kinds_of_index FROM pg_am WHERE amtype = 'i';
CREATE EXTENSION bloom;
SELECT string_agg(amname, ', ' ORDER BY amname) AS kinds_of_index FROM pg_am WHERE amtype = 'i';
```
```text
            kinds_of_index
--------------------------------------
 brin, btree, gin, gist, hash, spgist
(1 row)

CREATE EXTENSION
               kinds_of_index
---------------------------------------------
 bloom, brin, btree, gin, gist, hash, spgist
(1 row)
```

What the first six are good for is shown in [Specialized Index Structures](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/10_specialized_index_structures.md).

Many a system that one would otherwise set up beside the database exists as an extension. [PostGIS](https://postgis.net/) adds places and distances, [pgvector](https://github.com/pgvector/pgvector) finds similar texts and pictures, and [postgres_fdw](https://www.postgresql.org/docs/18/postgres-fdw.html) makes tables of another server look like one's own. Before you add one, ask three questions. Does your cloud provider allow it? Most have a list. Who will adapt it to the next major version, and how fast? And how much do you trust its authors? An extension written in C runs inside the server process and can do whatever the server can.

## What feels different after MySQL

Someone who changes from MySQL to PostgreSQL or back stumbles over a handful of things. Each is shown with a run in the note named beside it.

- The table is a heap without an order, and all indexes point to addresses in it. In MySQL the table is [part of its primary key](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/09_clustered_indexes_heap_tables_and_row_locality.md), which makes neighbors cheap and wide keys expensive.
- `CREATE TABLE` and `ALTER TABLE` belong to the transaction and can be [rolled back](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/02_mysql.md#a-commit-that-nobody-ordered).
- After an error a transaction [accepts nothing more](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/02_atomicity.md#an-error-is-not-a-rollback) until it is rolled back.
- The default level is `READ COMMITTED`, in MySQL it is `REPEATABLE READ`, and [the same name](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/05_serializable_vs_repeatable_read.md) does not mean the same thing in both.
- A foreign key creates no index on the column that refers to the other table.

## Looking inside

Nearly everything can be asked in SQL. `pg_stat_activity` shows what each process is doing and what it is waiting for, and `pg_locks` which locks it holds. `pg_stat_user_tables` counts live and dead rows and the visits of the cleaners. [`pg_stat_statements`](https://www.postgresql.org/docs/18/pgstatstatements.html) adds up the time of all statements, and is the first thing to switch on, since it has to be loaded when the server starts. On the command line, `psql` shows the structure of a table with `\d orders` and all its other abilities with `\?`.

Two defaults deserve a thought. `shared_buffers` with 128 MB is meant for small machines, and the manual [recommends a quarter](https://www.postgresql.org/docs/18/runtime-config-resource.html#GUC-SHARED-BUFFERS) of the memory on a server of its own. Not 80% as for MySQL, because PostgreSQL also relies on the file cache of the operating system. And `work_mem`, 4 MB, limits not a connection but [each sort and each hash table](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/07_execution_plans_statistics_and_cardinality.md). One query can use it several times, so a hundred connections with 100 MB each are an invitation to the `kill -9` from the beginning.

## Where it ends

PostgreSQL suits a shop whose data have many relations and rules, and it suits people who want to ask questions nobody has thought of before. Three kinds of work do not suit it so well. A table whose rows change all the time, such as a counter of page views, produces an old version with each change, and the cleaners run behind it. [Redis](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/10_redis.md) can count better. Sums over billions of rows are done faster by a [column store](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/13_clickhouse.md). And all writing goes through one server. Replicas share [the reading](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/01_intro_to_replication.md), but if one machine can no longer do the writing, the data have to be [divided](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/03_sharding.md) or moved to a [distributed database](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/14_distributed_sql.md). When that point is reached can be [calculated](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/07_choosing_database.md), and for most shops it never is.

## Questions

<details>
<summary>1. A snapshot reads `900:905:900,903`. Which of the versions with the `xmin` 899 or 901 or 903 or 907 can you see, if none of them has an xmax and all transactions that are finished were committed?</summary>

Those with 899 and 901. Transaction 899 is below everything. 901 is below 905 and not on the list, so it is finished, although 900, which began earlier, is still running. 903 is on the list, and 907 had not begun when the snapshot was taken.
</details>

<details>
<summary>2. The nightly import dies after 999,999 of 1,000,000 rows and is rolled back, at once. Next morning the table is twice as large on the disk as before. Why?</summary>

The rollback was so quick because it cleaned nothing up. The 999,999 versions are still in their pages, and nobody can see them. `VACUUM` makes their space free again for later rows, and the next import will use it, but the file usually stays as large as it is.
</details>

<details>
<summary>3. A server commits 2,000 transactions per second, but 90% of them only read. How many days does it take from a fresh start to the first forced vacuum at 200 million?</summary>

Only transactions that change something get a number. That is 200 per second, or 17.3 million a day, so it takes $200/17.3=11.6$ days. This is also a good reason not to begin a changing transaction for each single row of an import.
</details>

<details>
<summary>4. Somebody swaps two neighboring digits when typing an ISBN. Does the check always notice?</summary>

Nearly always. If the digits are $a$ and $b$, the sum changes by $2(a-b)$, because one weight is 3 and the other 1. The check digit stays the same if this is a multiple of 10, so if the two digits differ by exactly 5. In 978-0-306-40**61**5-7 this happens to be the case, and 978-0-306-40165-7 is accepted:

```sql
SELECT isbn13('978-0-306-40165-7');
```
```text
      isbn13
-------------------
 978-0-306-40165-7
(1 row)
```

A single wrong digit, on the other hand, is always found, since neither 1 nor 3 times a number from 1 to 9 is a multiple of 10.
</details>
