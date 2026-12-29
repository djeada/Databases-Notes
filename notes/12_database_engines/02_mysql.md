# MySQL

The bookshop has bought a smaller competitor, whose website runs on MySQL. Dana, who has looked after a PostgreSQL server for years, gets the password and thinks that she knows what to expect. The tables are the same, the SQL looks the same. In the first week a login page lets in everybody who sends a zero, a rollback leaves an order behind, and a server with half of the usual memory is just as fast as the big one on ordinary days, and half as fast on the day of the inventory.

None of this is a bug, and most of it has a common cause. MySQL is two programs under one roof. An upper floor speaks SQL, and a lower floor stores rows, and the lower one can be exchanged. We begin with the house, and the three surprises follow from it one by one. Everything here was run on MySQL 9.7 with the big shop, which has a million orders.

## Two floors

The upper floor accepts connections, reads the SQL, makes a plan and writes a log for the replicas. The lower floor is a **storage engine**. It knows how rows lie on the disk, and it alone knows about row locks and transactions. Each table chooses its own:

<!-- run: mysql big -->
```sql
SELECT engine, support, transactions FROM information_schema.engines ORDER BY engine;
```
```text
+--------------------+---------+--------------+
| engine             | support | transactions |
+--------------------+---------+--------------+
| ARCHIVE            | YES     | NO           |
| BLACKHOLE          | YES     | NO           |
| CSV                | YES     | NO           |
| FEDERATED          | NO      | NULL         |
| InnoDB             | DEFAULT | YES          |
| MEMORY             | YES     | NO           |
| MRG_MYISAM         | YES     | NO           |
| MyISAM             | YES     | NO           |
| ndbcluster         | NO      | NULL         |
| ndbinfo            | NO      | NULL         |
| PERFORMANCE_SCHEMA | YES     | NO           |
+--------------------+---------+--------------+
11 rows in set
```

The answer to the question "is MySQL transactional?" therefore depends on the table. Dana finds one that counts the visits of the site and was created with MyISAM, the default engine of the time before 2010:

```sql
CREATE TABLE visits (visit_id INT PRIMARY KEY AUTO_INCREMENT, page VARCHAR(50)) ENGINE = MyISAM;
START TRANSACTION;
INSERT INTO visits (page) VALUES ('/books/10');
ROLLBACK;
SHOW WARNINGS;
SELECT * FROM visits;
```
```text
Query OK, 0 rows affected

Query OK, 0 rows affected

Query OK, 1 row affected

Query OK, 0 rows affected, 1 warning

+---------+------+---------------------------------------------------------------+
| Level   | Code | Message                                                       |
+---------+------+---------------------------------------------------------------+
| Warning | 1196 | Some non-transactional changed tables couldn't be rolled back |
+---------+------+---------------------------------------------------------------+
1 row in set

+----------+-----------+
| visit_id | page      |
+----------+-----------+
|        1 | /books/10 |
+----------+-----------+
1 row in set
```

The rollback has done nothing, and only the warning admits it. MyISAM also locks the whole table for each change, knows no foreign keys, and has to be repaired by hand after a crash. It is sometimes still recommended for reports, because it is simple and small. Do not follow that. Reports over many rows belong in a [column store](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/02_row_based_vs_column_based_databases.md), and everything else belongs in **InnoDB**, the default. InnoDB has transactions, row locks, foreign keys and a recovery after a crash.

The other engines are for special corners. MEMORY keeps a table in memory and loses its rows at a restart. ARCHIVE compresses its rows, which [can be added and read](https://dev.mysql.com/doc/refman/9.7/en/archive-storage-engine.html) but not changed. CSV stores a table as a text file, MERGE shows several MyISAM tables as one, FEDERATED shows a table of another server, and BLACKHOLE throws everything away and is good for tests. NDB belongs to a separate product, MySQL Cluster, which spreads the rows over several computers. That is why the list says `NO` for it.

From here on, MySQL means MySQL with InnoDB.

## The table is an index

InnoDB does not put rows on a heap, as PostgreSQL does. The table itself is a B-tree arranged by the primary key, and every other index holds the primary key instead of an address. Two rules follow for the design. Choose a short key that grows, because it is copied into every index and because random keys spread the new rows over the whole tree. And expect that a search through a secondary index has to go down two trees. The measurements are in the note on [clustered tables](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/09_clustered_indexes_heap_tables_and_row_locality.md#the-table-as-an-index).

Some indexes appear by themselves. The schema `sys` knows which ones nobody has used since the server was started:

```sql
SELECT object_name, index_name FROM sys.schema_unused_indexes WHERE object_schema = 'shop';
```
```text
+-------------+-------------+
| object_name | index_name  |
+-------------+-------------+
| order_items | product_id  |
| orders      | customer_id |
+-------------+-------------+
2 rows in set
```

We did not create these two. MySQL makes [an index for each foreign key](https://dev.mysql.com/doc/refman/9.7/en/create-table-foreign-keys.html) if there is none, because it needs one to find out whether a customer who is to be deleted still has orders. So do not drop them, although the list seems to suggest it. PostgreSQL creates none.

A changed row is overwritten in its place, and the old version goes to a separate undo log, from which readers with an older view get it back. So there is no vacuum, but a transaction that stays open for hours [makes the undo log grow](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/12_write_performance_vacuum_and_bloat.md#other-databases) in the same way as dead rows.

Locks are different as well. The isolation level is REPEATABLE READ unless you ask for another, and at this level a locking statement also locks the *gaps* between the rows it has looked at, so that nothing can be inserted there. This leads to waits and [deadlocks](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/02_deadlocks.md#one-row-is-enough-and-so-is-none) that a PostgreSQL programmer has never seen, and an `UPDATE` without a fitting index locks [every row that it passes](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/01_shared_vs_exclusive_locks.md#what-exactly-is-locked). An ordinary `SELECT` takes no locks at all. What the level promises and what it does not is played through in the note on [isolation levels](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/05_serializable_vs_repeatable_read.md#two-views-at-once-in-mysql).

## A zero that opens every door

The login page reads the email address from the request and looks for the customer. Somebody sends the number 0 instead of a text, and the program passes it on as it is:

```sql
SELECT count(*) FROM customers WHERE email = 0;
```
```text
+----------+
| count(*) |
+----------+
|    50000 |
+----------+
1 row in set, 50000 warnings
```

Every customer matches. If a text is compared with a number, MySQL [turns both into floating-point numbers](https://dev.mysql.com/doc/refman/9.7/en/type-conversion.html). A text that does not begin with a digit becomes 0, and 0 = 0 is true. The program takes the first row and greets the visitor as Alice. PostgreSQL would have refused with "operator does not exist: character varying = integer". The cure is a program that checks the type of what it receives, and a driver that sends texts as texts.

MySQL has a reputation for being generous with wrong data, and it comes from the time before 2015. Since version 5.7 the generous behavior is switched off by a setting, `sql_mode`:

```sql
SELECT REPLACE(@@sql_mode, ',', '\n') AS sql_mode;
INSERT INTO products VALUES (6000, 'Compilers Primer', 1200, 'many');
INSERT INTO orders VALUES (2000000, 3, '2025-02-30', 'open');
UPDATE products SET price_cents = 100 WHERE title = 0;
```
```text
+-----------------------------------------------------------------------------------------------------------------------+
| sql_mode                                                                                                              |
+-----------------------------------------------------------------------------------------------------------------------+
| ONLY_FULL_GROUP_BY
STRICT_TRANS_TABLES
NO_ZERO_IN_DATE
NO_ZERO_DATE
ERROR_FOR_DIVISION_BY_ZERO
NO_ENGINE_SUBSTITUTION |
+-----------------------------------------------------------------------------------------------------------------------+
1 row in set

ERROR 1366 (HY000): Incorrect integer value: 'many' for column 'stock' at row 1

ERROR 1292 (22007): Incorrect date value: '2025-02-30' for column 'order_date' at row 1

ERROR 1292 (22007): Truncated incorrect DOUBLE value: 'Database Basics'
```

All three are errors, as they should be. But the setting belongs to the *session*. Any program can change it when it connects, and old ones do, because they would not run otherwise. This is what the same statements do then:

```sql
SET sql_mode = '';
INSERT INTO products VALUES (6000, 'Compilers Primer', 1200, 'many');
SHOW WARNINGS;
INSERT INTO orders VALUES (2000000, 3, '2025-02-30', 'open');
SELECT * FROM orders WHERE order_id = 2000000;
UPDATE products SET price_cents = 100 WHERE title = 0;
```
```text
Query OK, 0 rows affected

Query OK, 1 row affected, 1 warning

+---------+------+-------------------------------------------------------------+
| Level   | Code | Message                                                     |
+---------+------+-------------------------------------------------------------+
| Warning | 1366 | Incorrect integer value: 'many' for column 'stock' at row 1 |
+---------+------+-------------------------------------------------------------+
1 row in set

Query OK, 1 row affected, 1 warning

+----------+-------------+------------+--------+
| order_id | customer_id | order_date | status |
+----------+-------------+------------+--------+
|  2000000 |           3 | 0000-00-00 | open   |
+----------+-------------+------------+--------+
1 row in set

Query OK, 501 rows affected, 501 warnings
Rows matched: 501  Changed: 501  Warnings: 501
```

"Many" has become 0, February 30 has become a day that does not exist in any calendar, and every book in the shop now costs one dollar. Each time MySQL has reported success and a warning, and no program reads warnings. So look at the mode that your programs *really* have, for example with `SELECT @@sql_mode` through the same driver, and set it in the server's configuration and in the connection.

Two more things are treated generously in every mode. Texts are compared [without regard to capital letters and accents](https://dev.mysql.com/doc/refman/9.7/en/charset-server.html), so `'Zoe' = 'Zoë'` is true. For email addresses that is pleasant, for tokens and file names it is not, and those columns want the collation `utf8mb4_bin`. And before version 9.0 a foreign key written behind the column, `customer_id INTEGER REFERENCES customers (customer_id)`, was [read and ignored](https://dev.mysql.com/doc/refman/9.7/en/ansi-diff-foreign-keys.html). If a table was created on an older server, look with `SHOW CREATE TABLE` whether the constraint exists.

## A commit that nobody ordered

The second surprise. A script adds an order and creates a table for coupons, and all of it is to be undone:

```sql
SET sql_mode = DEFAULT;
START TRANSACTION;
INSERT INTO orders VALUES (2000001, 1, '2026-01-05', 'open');
CREATE TABLE coupons (code VARCHAR(20) PRIMARY KEY);
ROLLBACK;
SELECT * FROM orders WHERE order_id = 2000001;
```
```text
Query OK, 0 rows affected

Query OK, 0 rows affected

Query OK, 1 row affected

Query OK, 0 rows affected

Query OK, 0 rows affected

+----------+-------------+------------+--------+
| order_id | customer_id | order_date | status |
+----------+-------------+------------+--------+
|  2000001 |           1 | 2026-01-05 | open   |
+----------+-------------+------------+--------+
1 row in set
```

`CREATE TABLE` has committed the order, without a word. The same is true of [every statement that changes the schema](https://dev.mysql.com/doc/refman/9.7/en/implicit-commit.html). A single one of them is safe against a crash, it happens completely or not at all. But several of them cannot be tied together. If a migration consists of five steps and the fourth fails, three are done and stay done. In PostgreSQL and SQLite the whole migration can be one transaction. On MySQL write each step so that it can be repeated or taken back by itself, and never put changes of data and changes of tables into the same transaction.

## Two logs, one commit

The two floors also keep separate books. The lower floor has the **redo log**, with which InnoDB repairs its pages after a crash. The upper floor has the **binary log**, a list of all changes for replicas and for [going back to a point in time](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/01_backup_and_recovery_strategies.md#the-same-in-mysql). PostgreSQL uses one log for both purposes.

The two are written in different languages. The redo log speaks of pages and bytes. The binary log speaks of rows, whatever engine has stored them, and one can read it. Alice's purchase looks like this:

```sql
UPDATE products SET stock = stock - 1 WHERE product_id = 20;
```

```console
$ mysqlbinlog --base64-output=decode-rows -v mysqldata/binlog.000001 | grep '^###' | tail -11
### UPDATE `shop`.`products`
### WHERE
###   @1=20
###   @2='SQL Practice'
###   @3=100
###   @4=359
### SET
###   @1=20
###   @2='SQL Practice'
###   @3=100
###   @4=358
```

The complete row before and the complete row after, with numbers in place of the column names. (The price is still the one dollar of the accident above.) This has a price, and it can be calculated. A row of `order_items` has five integers, 20 bytes, and one byte that says which columns are empty. A change writes it twice, 42 bytes. We change the lines of the first 100,000 orders and look at the growth of the log:

```sql
SELECT sum_number_of_bytes_write INTO @before
FROM performance_schema.file_summary_by_event_name WHERE event_name = 'wait/io/file/sql/binlog';
UPDATE order_items SET quantity = quantity + 1 WHERE order_id <= 100000;
SELECT round((sum_number_of_bytes_write - @before) / 182650) AS bytes_for_each_row
FROM performance_schema.file_summary_by_event_name WHERE event_name = 'wait/io/file/sql/binlog';
```
```text
Query OK, 1 row affected

Query OK, 182650 rows affected
Rows matched: 182650  Changed: 182650  Warnings: 0

+--------------------+
| bytes_for_each_row |
+--------------------+
|                 42 |
+--------------------+
1 row in set
```

Whoever changes one column in ten million wide rows should know this number, because all of it travels to every replica and waits there to be [repeated](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/01_intro_to_replication.md).

Two logs can contradict each other. If the server dies after the order has gone into one of them and before it is in the other, the shop and its replica have different orders. MySQL prevents that with a commit in three steps:

![The way of a commit through both logs. First the change goes into the redo log with the mark prepared, then into the binary log, then the redo log gets the mark committed. A crash before the second step undoes the order, a crash after it completes the order](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/12_database_engines/02_mysql_commit.svg)

The second step decides. After a crash MySQL [compares the two](https://dev.mysql.com/doc/refman/9.7/en/binary-log.html). A transaction that is only prepared is completed if the binary log contains it, and otherwise undone. For this to work, the first two steps have to wait for the disk. We can count these waits for 100 orders with one commit each:

<!-- run: mysql big varies: number -->
```sql
CREATE VIEW waits AS
SELECT event_name, count_misc AS waits FROM performance_schema.file_summary_by_event_name
WHERE event_name IN ('wait/io/file/sql/binlog', 'wait/io/file/innodb/innodb_log_file');
```

```console
$ for n in $(seq 2000101 2000200); do echo "INSERT INTO orders VALUES ($n, 1, '2026-01-05', 'open');"; done > orders.sql
$ mysql -u root shop -t -e "TABLE waits"
+-------------------------------------+-------+
| event_name                          | waits |
+-------------------------------------+-------+
| wait/io/file/innodb/innodb_log_file |  1699 |
| wait/io/file/sql/binlog             |    24 |
+-------------------------------------+-------+
$ mysql -u root shop < orders.sql
$ mysql -u root shop -t -e "TABLE waits"
+-------------------------------------+-------+
| event_name                          | waits |
+-------------------------------------+-------+
| wait/io/file/innodb/innodb_log_file |  1812 |
| wait/io/file/sql/binlog             |   124 |
+-------------------------------------+-------+
```

One hundred in each log, so two per order, where PostgreSQL needs one. When many customers order at the same time, their commits [share the waits](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/05_durability.md#what-the-waiting-costs). The settings `sync_binlog` and `innodb_flush_log_at_trx_commit` can switch them off. Both are 1 today, which means safe. In old configuration files one often finds 0 and 2, "for speed", and then a power failure costs about a second of orders or makes the replica disagree with its source.

## The memory that decides

The third surprise is about speed. InnoDB keeps pages in the **buffer pool**, a region of memory whose size is set with `innodb_buffer_pool_size`. The default is 128 MB, which is little for a server with 64 GB. Nothing else in the configuration matters as much, and the manual says that on a machine of its own the database [often gets up to 80%](https://dev.mysql.com/doc/refman/9.7/en/innodb-buffer-pool.html) of the memory.

How much is needed? The program [`buffer_pool.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/12_database_engines/buffer_pool.py) starts the server with four different sizes and looks up the lines of 20,000 orders. In one column the orders come from all three years, in the other from the last month. It counts how often a page was missing in memory. The table has 4,647 pages of 16 kB, 76 MB.

```console
$ python -m buffer_pool
buffer pool     misses per 100 lookups
                all orders   last month
      16 MB           78.5          0.0
      32 MB           66.6          0.0
      64 MB           11.4          0.0
     128 MB            0.4          0.0
```

If any order is as likely as any other, the chance to find its page in memory is about the share of the table that fits in. For a pool of size $M$ and a table of size $S$ the misses are $1-M/S$. For 32 MB this gives $1-32/76=0.58$ and for 64 MB 0.16. The measurement follows this rule, though not exactly, since the pool also holds other things and its list is not a perfect record of what was used last.

But customers do not ask at random. They look at the orders of the last days. The last month is 5% of the orders and, since the table is arranged by the order number, 5% of the pages, 4 MB. That fits into the smallest pool, and there are no misses at all. So what counts is not the size of the database but the part of it that is in use, the **working set**. That is why the small server is fine on ordinary days, and slow on the day when somebody goes through all orders for the inventory.

What does a miss cost? Say a lookup takes $t_m=10$ microseconds if everything is in memory, and a page from the disk takes $t_d$. With a share $m$ of misses the average is

$$
T=t_m+m\cdot t_d .
$$

A fast SSD needs about 100 microseconds. With 1% of misses the average is 11, hardly noticeable, with 12% it is 22, twice as slow, and with 79% it is 89. A hard disk needs 8,000 microseconds, and there 1% is enough to make the average nine times as high. This is the cliff that surprises people. The data grow slowly for months, everything is fine, and within a week, as soon as the working set no longer fits, the server is several times slower.

![Left: misses per 100 lookups for buffer pools from 16 to 128 MB, for orders of all years and of the last month. Right: the average time of a lookup against the share of misses, for an SSD and for a hard disk](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/12_database_engines/02_mysql_pool.svg)

A nightly report that reads a whole table could push everything useful out of memory. InnoDB has a defense against that. New pages do not enter at the front of the list but at [three eighths from its end](https://dev.mysql.com/doc/refman/9.7/en/innodb-buffer-pool.html), and only pages that are asked for again later move to the front.

## Looking inside

The server is one process, and each connection is [a thread](https://dev.mysql.com/doc/refman/9.7/en/connection-interfaces.html) in it. That makes connections cheaper than in PostgreSQL, where each is a [process](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/03_postgresql.md), although a thousand busy ones still fight for the same processor cores.

What the threads do is recorded in the schema `performance_schema`, and the schema `sys` contains readable views of it, such as the unused indexes above. `sys.innodb_lock_waits` shows who waits for whom, and `sys.statement_analysis` shows which statements take the most time. `SHOW ENGINE INNODB STATUS` prints a long report whose section about the latest deadlock is the best thing to read after error 1213.

## Is it the right one?

For a shop, a blog or a booking system MySQL is a sound choice. Such programs find rows by their key, change a few of them, and need replicas that are easy to set up. A great many programs such as WordPress expect it, and most hosting companies offer it.

It is less good where the database itself is to do a lot of thinking. There are no partial indexes, no ranges with exclusion constraints, no `RETURNING`, no `MERGE` and no `FULL OUTER JOIN`. New types and index methods cannot be added as extensions, and schema changes cannot be tested in a transaction and thrown away. A team that needs these things will be happier with [PostgreSQL](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/03_postgresql.md). Which of the two is faster cannot be said in general. It depends on whether the queries follow the primary key, and on the memory, more than on the name.

## Questions

<details>
<summary>1. A shop writes its orders into an InnoDB table and a protocol of all changes into a MyISAM table, in one transaction. What goes wrong, and what does MySQL 9.7 say to it?</summary>

If the transaction is rolled back, the order disappears and the protocol keeps an entry for something that never happened. After a crash the opposite is possible as well. MySQL 9.7 refuses the second statement with error 1785, "Statement violates GTID consistency", because its default settings number all transactions for the replicas, and half a transaction cannot have a number. On older servers or with other settings it goes through with a warning at the rollback. The cure is `ALTER TABLE ... ENGINE = InnoDB`.

</details>

<details>
<summary>2. The server crashes between the second and the third step of the commit. The customer has not received an answer. Is the order there after the restart?</summary>

Yes. The binary log contains the order, so a replica may already have it, and MySQL completes the prepared transaction. The customer sees an error or a broken connection and tries again, and the shop has two orders. The database cannot help here. The program has to give each order an identification of its own before the first attempt, with a unique index, so that the second attempt is recognized.

</details>

<details>
<summary>3. A table of 200 GB lies on a server with a buffer pool of 50 GB. Its primary key is a random UUID. A colleague says that only the orders of the last week are used, 2 GB, so the memory is more than enough. Is he right?</summary>

Not with this key. The orders of the last week are spread over the whole tree, because the table is arranged by the random key. If a page holds 100 rows, nearly every new order lies on a different page, and to keep 2 GB of rows at hand one needs almost all of the pages, up to 200 GB. The working set is counted in pages, not in rows. With a key that grows, such as a number or a UUID of version 7 that begins with the time, the orders of a week are neighbors and fill 2 GB.

</details>

<details>
<summary>4. Why does <code>SELECT ... WHERE email = 0</code> read the whole table, although there is an index on <code>email</code>?</summary>

The index is sorted by texts. The comparison turns each text into a number, and the texts '0', '0.0', ' 0' and 'alice@example.com' all become 0 although they stand far apart in the index. There is no place where one could begin to search. The same happens with a numeric code that is stored as text and compared without quotes, `WHERE code = 1234`: the answer is usually right, but every row has to be read and converted.

</details>
