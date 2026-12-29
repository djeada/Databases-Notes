# Shared and Exclusive Locks

The bookshop raises the price of *Database Basics*. The office has opened a transaction, typed the `UPDATE`, and now looks at the result once more before committing. In this half minute Bob opens the page of the book, and then he buys it. Does he have to wait?

In the following transcript `A` is the office and `B` is Bob. Both are connected to PostgreSQL.

<!-- run: postgres -->
```text
A> BEGIN;
BEGIN
A> UPDATE products SET price_cents = 1700 WHERE product_id = 10;
UPDATE 1
B> SELECT title, price_cents, stock FROM products WHERE product_id = 10;
      title      | price_cents | stock
-----------------+-------------+-------
 Database Basics |        1500 |     5
(1 row)
B> UPDATE products SET stock = stock - 1 WHERE product_id = 10;
(B waits)
A> COMMIT;
COMMIT
(B goes on)
UPDATE 1
```

Looking is free. Bob sees the old price, since the new one is not committed yet, and he sees it at once. Buying is not. His `UPDATE` changes a different column, but it is the same row, and he has to stand in line until the office is done.

What holds him up is a **lock**: a mark that says which transaction is working on which row, and that others must respect. This note is about who has to wait for whom, what exactly is locked, and how long the lines become.

## Two kinds of lock

There are two reasons for wanting others to keep their hands off a row. Either you are changing it, or you rely on it staying as it is. The second is harmless for others who rely on it too, so the textbook has two kinds of lock. An **exclusive** lock (X) belongs to one transaction alone. A **shared** lock (S) may be held by many, but it keeps out everybody who wants to change the row.

| | another asks for S | another asks for X |
|---|---|---|
| **S is held** | goes on | waits |
| **X is held** | waits | waits |

Suppose that the office puts together a bundle of two books, and the price of the bundle is calculated from the two single prices. Until the bundle is stored, neither price may change. `FOR SHARE` asks for such a lock, and two colleagues can hold it at the same time:

```text
A> BEGIN;
BEGIN
A> SELECT price_cents FROM products WHERE product_id = 20 FOR SHARE;
 price_cents
-------------
        2500
(1 row)
B> BEGIN;
BEGIN
B> SELECT price_cents FROM products WHERE product_id = 20 FOR SHARE;
 price_cents
-------------
        2500
(1 row)
C> UPDATE products SET price_cents = 2700 WHERE product_id = 20;
(C waits)
A> COMMIT;
COMMIT
B> COMMIT;
COMMIT
(C goes on)
UPDATE 1
```

The new price has to wait for both of them. Row locks are kept until the transaction ends, and apart from a return to a savepoint nothing gives one back earlier. Why that is so is the subject of the note on [two-phase locking](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/03_two_phase_locking.md).

It would be easy to remember that `SELECT` takes S and `UPDATE` takes X. For most databases of today the first half is wrong. An ordinary `SELECT` in PostgreSQL, in MySQL with its usual InnoDB tables, or in [Oracle](https://docs.oracle.com/en/database/oracle/oracle-database/23/cncpt/data-concurrency-and-consistency.html) takes no lock on the row at all. These databases keep the old version of a changed row for as long as somebody may want to see it, and every reader gets the version that is right for the moment of the question. That is why Bob could look at the book while it was being changed. How the versions work is explained in the note on [isolation](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/04_isolation.md).

SQL Server can do both. Without further settings its readers take shared locks at the level READ COMMITTED, and give them back [as soon as the row is read](https://learn.microsoft.com/en-us/sql/relational-databases/sql-server-transaction-locking-and-row-versioning-guide). With the option `READ_COMMITTED_SNAPSHOT`, the default in Azure SQL Database, they read versions. It also has a third kind, the update lock (U), for readers who will probably write later. It goes along with shared locks but not with another update lock, and `WITH (UPDLOCK)` after the name of a table asks for it.

## Why PostgreSQL has four

Every line of an order refers to a product through a foreign key. While Alice's order is being written, the product must not disappear, so the database itself locks the product's row. If that were a plain shared lock, nobody could sell a copy of the book until Alice has committed, because a sale changes the stock in the same row. For this case PostgreSQL has split both kinds in two. The program [`who_waits.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/07_concurrency_control/who_waits.py) holds each kind in one connection, asks for each in another, and then looks up which one a statement takes:

```console
$ python -m who_waits
lock held          SELECT             FOR KEY SHARE      FOR SHARE          FOR NO KEY UPDATE  FOR UPDATE
FOR KEY SHARE      goes on            goes on            goes on            goes on            waits
FOR SHARE          goes on            goes on            goes on            waits              waits
FOR NO KEY UPDATE  goes on            goes on            waits              waits              waits
FOR UPDATE         goes on            waits              waits              waits              waits

statement                                                  lock on the product's row
SELECT * FROM products WHERE product_id = 30               none
INSERT INTO order_items VALUES (102, 2, 30, 1, 1800)       For Key Share
UPDATE products SET stock = 7 WHERE product_id = 30        No Key Update
UPDATE products SET product_id = 31 WHERE product_id = 30  Update
DELETE FROM products WHERE product_id = 30                 Update
```

The line of the order takes the weakest lock, `FOR KEY SHARE`, which only says that the product number has to stay. Selling a copy takes `FOR NO KEY UPDATE`, and in the first line of the table these two go together. Only deleting the product or changing its number has to wait. The first column is the ordinary `SELECT`, which never waits for any of them.

MySQL has just the two kinds of the textbook, and there the same two steps end differently:

<!-- run: mysql -->
```text
A> START TRANSACTION;
Query OK, 0 rows affected
A> INSERT INTO order_items VALUES (102, 2, 20, 1, 2500);
Query OK, 1 row affected
B> UPDATE products SET stock = stock - 1 WHERE product_id = 20;
(B waits)
A> COMMIT;
Query OK, 0 rows affected
(B goes on)
Query OK, 1 row affected
Rows matched: 1  Changed: 1  Warnings: 0
```

In MySQL it pays to write the order line as late as possible. If two customers do this at the same moment, they can even block each other for good, as the note on [deadlocks](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/02_deadlocks.md) shows.

## What exactly is locked?

"The row" is the short answer. Watch what MySQL locks when the office cancels all orders of 10 January. There is one, number 101. At the same time order 102, from another day, gets a new status.

```text
A> START TRANSACTION;
Query OK, 0 rows affected
A> UPDATE orders SET status = 'cancelled' WHERE order_date = '2025-01-10';
Query OK, 1 row affected
Rows matched: 1  Changed: 1  Warnings: 0
B> UPDATE orders SET status = 'completed' WHERE order_id = 102;
(B waits)
C> SELECT index_name, lock_type, lock_mode, lock_status, lock_data FROM performance_schema.data_locks WHERE object_name = 'orders' ORDER BY lock_status, lock_type DESC, lock_data;
+------------+-----------+---------------+-------------+------------------------+
| index_name | lock_type | lock_mode     | lock_status | lock_data              |
+------------+-----------+---------------+-------------+------------------------+
| NULL       | TABLE     | IX            | GRANTED     | NULL                   |
| NULL       | TABLE     | IX            | GRANTED     | NULL                   |
| PRIMARY    | RECORD    | X             | GRANTED     | 101                    |
| PRIMARY    | RECORD    | X             | GRANTED     | 102                    |
| PRIMARY    | RECORD    | X             | GRANTED     | 103                    |
| PRIMARY    | RECORD    | X             | GRANTED     | supremum pseudo-record |
| PRIMARY    | RECORD    | X,REC_NOT_GAP | WAITING     | 102                    |
+------------+-----------+---------------+-------------+------------------------+
7 rows in set
A> ROLLBACK;
Query OK, 0 rows affected
(B goes on)
Query OK, 1 row affected
Rows matched: 1  Changed: 1  Warnings: 0
```

One order was changed, and all three are locked. InnoDB locks the entries of an index, and it locks [every entry that the statement looks at](https://dev.mysql.com/doc/refman/9.7/en/innodb-locks-set.html), whether it fits the condition or not. There is no index on the date, so the statement walks through the whole primary key. The `supremum pseudo-record` stands for the place behind the last entry. It is locked as well, so nobody can add a new order either.

The plan shows this walk, and what an index on the date makes of it:

```sql
EXPLAIN FORMAT=TREE SELECT * FROM orders WHERE order_date = '2025-01-10' FOR UPDATE;
CREATE INDEX orders_date ON orders (order_date);
EXPLAIN FORMAT=TREE SELECT * FROM orders WHERE order_date = '2025-01-10' FOR UPDATE;
```
```text
+------------------------------------------------------------------------------------------------------------------------+
| EXPLAIN                                                                                                                |
+------------------------------------------------------------------------------------------------------------------------+
| -> Filter: (orders.order_date = DATE'2025-01-10')  (cost=0.55 rows=1)
    -> Table scan on orders  (cost=0.55 rows=3)
 |
+------------------------------------------------------------------------------------------------------------------------+
1 row in set

Query OK, 0 rows affected
Records: 0  Duplicates: 0  Warnings: 0

+--------------------------------------------------------------------------------------------------+
| EXPLAIN                                                                                          |
+--------------------------------------------------------------------------------------------------+
| -> Index lookup on orders using orders_date (order_date = DATE'2025-01-10')  (cost=0.35 rows=1)
 |
+--------------------------------------------------------------------------------------------------+
1 row in set
```

```text
A> START TRANSACTION;
Query OK, 0 rows affected
A> UPDATE orders SET status = 'cancelled' WHERE order_date = '2025-01-10';
Query OK, 1 row affected
Rows matched: 1  Changed: 1  Warnings: 0
B> UPDATE orders SET status = 'open' WHERE order_id = 102;
Query OK, 1 row affected
Rows matched: 1  Changed: 1  Warnings: 0
C> SELECT index_name, lock_type, lock_mode, lock_data FROM performance_schema.data_locks WHERE object_name = 'orders' AND lock_type = 'RECORD' ORDER BY index_name, lock_data;
+-------------+-----------+---------------+--------------+
| index_name  | lock_type | lock_mode     | lock_data    |
+-------------+-----------+---------------+--------------+
| orders_date | RECORD    | X             | 1036842, 101 |
| orders_date | RECORD    | X,GAP         | 1036844, 102 |
| PRIMARY     | RECORD    | X,REC_NOT_GAP | 101          |
+-------------+-----------+---------------+--------------+
3 rows in set
A> ROLLBACK;
Query OK, 0 rows affected
```

Order 102 is free. In such a list `X,REC_NOT_GAP` means the entry alone, `X,GAP` only the space before the entry, and a plain `X` both together. So order 101 is locked in both indexes, and the date index is also closed for new entries on either side of it. As long as these **gap locks** are there, nobody can insert another order of 10 January. This protects against rows that appear out of nowhere, and it is explained in the note on [isolation levels](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/05_serializable_vs_repeatable_read.md).

PostgreSQL locks the rows that it changes and no others, with or without an index:

<!-- run: postgres varies: /\{\d+\}/ -->
```sql
CREATE EXTENSION IF NOT EXISTS pgrowlocks;
```

```text
A> BEGIN;
BEGIN
A> UPDATE orders SET status = 'cancelled' WHERE order_date = '2025-01-10';
UPDATE 1
B> UPDATE orders SET status = 'completed' WHERE order_id = 102;
UPDATE 1
C> SELECT order_id, modes, pids FROM orders JOIN pgrowlocks('orders') ON locked_row = orders.ctid;
 order_id |       modes       | pids
----------+-------------------+------
      101 | {"No Key Update"} | {34}
(1 row)
A> ROLLBACK;
ROLLBACK
```

![The entries of the three orders and the gaps between them: MySQL without an index locks everything, with an index on the date entry 101 and the gaps beside it, PostgreSQL only row 101](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/07_concurrency_control/01_shared_vs_exclusive_locks_footprint.svg)

So in MySQL a missing index is more than a slow query. It can make an update of one order stop the whole shop, though at the level READ COMMITTED the server [gives back](https://dev.mysql.com/doc/refman/9.7/en/innodb-transaction-isolation-levels.html) the locks on orders that do not fit the condition. In PostgreSQL it only makes the statement slow, though a slow statement keeps its locks longer too.

## The table has locks as well

If one transaction works on a row, another must not remove the table under its feet. Therefore every statement also takes a lock on the table, usually a very weak one. In MySQL these are the **intention locks**. The `IX` in the list above announces that some of its rows are being locked exclusively. Whoever wants the whole table sees that at once and need not search a million rows for locks.

Most of these locks get along with each other. The strongest does not even tolerate reading, and in PostgreSQL [most forms of `ALTER TABLE`](https://www.postgresql.org/docs/18/sql-altertable.html) take it. This can stop a shop in an unexpected way:

```text
A> BEGIN;
BEGIN
A> SELECT title FROM products WHERE product_id = 30;
        title
----------------------
 History of Computing
(1 row)
B> ALTER TABLE products ADD COLUMN isbn VARCHAR(13);
(B waits)
C> SELECT title FROM products WHERE product_id = 30;
(C waits)
A> COMMIT;
COMMIT
(B goes on)
ALTER TABLE
(C goes on)
        title
----------------------
 History of Computing
(1 row)
```

Adding a column takes a few milliseconds. But it must wait for `A`, a transaction that has only read something and was then forgotten. And `C` must wait although it gets along with `A`, because waiting requests form a line and `ALTER TABLE` is ahead of it. From this moment no page of the shop shows a book. So limit the patience of such commands and try again later:

```text
A> BEGIN;
BEGIN
A> SELECT title FROM products WHERE product_id = 30;
        title
----------------------
 History of Computing
(1 row)
C> SET lock_timeout = '500ms';
SET
C> ALTER TABLE products ADD COLUMN pages INTEGER;
ERROR:  canceling statement due to lock timeout
A> COMMIT;
COMMIT
```

SQL Server adds a surprise of its own. When a single statement has collected [5,000 locks](https://learn.microsoft.com/en-us/sql/relational-databases/sql-server-transaction-locking-and-row-versioning-guide) on a table, the server may exchange them for one lock on the whole table. Large clean-ups are therefore done there in portions of some hundred rows.

## How long is the line?

Suppose that each purchase of *SQL Practice* holds the lock on its row for $h$ seconds, and that $\lambda$ customers per second want the book. Then the lock is in use for the share $\rho=\lambda h$ of the time. At $h=5$ ms, 100 customers per second occupy it half of the time, and more than 200 cannot be served at all, no matter how many processors the server has.

The line becomes a problem long before that, because customers arrive at random moments and some come close together. Let $W$ be the average time in line. With probability $\rho$ a new customer finds the lock in use, and then on average half a purchase is still to be done, which gives $\rho h/2$. In front of the customer stand those who have arrived during one waiting time, $\lambda W$ of them, and each needs $h$. That is another $\lambda Wh=\rho W$. So $W=\rho h/2+\rho W$, or

$$
W=\frac{\rho}{1-\rho}\cdot\frac{h}{2} .
$$

At 100 customers per second $\rho=0.5$ and $W=2.5$ ms, which nobody notices. At 180 per second $\rho=0.9$ and $W=22.5$ ms, and at 198 it is 247.5 ms. The program [`lock_queue.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/07_concurrency_control/lock_queue.py) sends such customers to a real database, for ten seconds at each rate:

<!-- run: postgres varies: /^ +\d+ .*/ -->
```console
$ python -m lock_queue
customers per second   lock in use   mean wait (ms)   formula (ms)
                  20           14%              2.9            0.6
                  60           36%              2.7            1.6
                 100           60%              5.6            4.5
                 130           74%             10.2            8.1
                 150           91%             51.9           32.0
```

The program works for 5 ms while it holds the lock, and the statements need a little more, so the limit is below 200 per second. The formula uses the measured time. The waits follow it and lie somewhat above it, because the lock also has to be handed from one connection to the next.

![Average waiting time against customers per second: flat up to about 100, then rising steeply toward the limit, with the measured points close to the curve](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/07_concurrency_control/01_shared_vs_exclusive_locks_queue.svg)

The formula says what to do. The limit is $1/h$, so everything depends on how long the lock is held. If the program calls the credit card company between `UPDATE` and `COMMIT`, and the answer takes 300 ms, the shop can sell this book three times per second. Do such work before the transaction or after it.

## If you do not want to wait

Sometimes an answer now is better than the right to a row later. `NOWAIT` turns the waiting into an error. `SKIP LOCKED` leaves out the rows that others have locked, which suits a list of jobs. Here two packers each take the next completed order:

<!-- run: postgres -->
```text
A> BEGIN;
BEGIN
A> SELECT order_id FROM orders WHERE status = 'completed' ORDER BY order_id LIMIT 1 FOR UPDATE SKIP LOCKED;
 order_id
----------
      101
(1 row)
B> SELECT order_id FROM orders WHERE status = 'completed' ORDER BY order_id LIMIT 1 FOR UPDATE SKIP LOCKED;
 order_id
----------
      102
(1 row)
B> SELECT order_id FROM orders WHERE order_id = 101 FOR UPDATE NOWAIT;
ERROR:  could not obtain lock on row in relation "orders"
A> ROLLBACK;
ROLLBACK
```

If a packer's program crashes, its transaction ends, the lock is gone, and somebody else gets the order. MySQL knows both words too. Use `SKIP LOCKED` only for such lists. A report written with it would silently leave out orders.

## Who is in the way?

When the shop hangs, ask PostgreSQL which session waits and for whom:

<!-- run: postgres varies: /^ +\d+(?= \|)/ /\{\d+\}/ -->
```text
A> BEGIN;
BEGIN
A> UPDATE products SET stock = 4 WHERE product_id = 10;
UPDATE 1
B> UPDATE products SET stock = 3 WHERE product_id = 10;
(B waits)
C> SELECT pid, state, pg_blocking_pids(pid) AS waits_for, query FROM pg_stat_activity WHERE datname = 'shop' AND query LIKE 'UPDATE%';
 pid |        state        | waits_for |                        query
-----+---------------------+-----------+------------------------------------------------------
  34 | idle in transaction | {}        | UPDATE products SET stock = 4 WHERE product_id = 10;
  36 | active              | {34}      | UPDATE products SET stock = 3 WHERE product_id = 10;
(2 rows)
A> COMMIT;
COMMIT
(B goes on)
UPDATE 1
```

The second line waits for the first, and the first is `idle in transaction`: it does nothing and holds a lock. That is the usual picture, a program that has forgotten to commit or is busy with something else. `SELECT pg_terminate_backend(...)` with its number ends it. In MySQL the view `sys.innodb_lock_waits` shows the same, together with the `KILL` command to use. SQL Server has the view `sys.dm_tran_locks` and the column `blocking_session_id` in `sys.dm_exec_requests`.

## Databases with other locks

SQLite has no row locks and no `FOR UPDATE`. Its unit is the whole file. Many connections can read it, one can write, and a second writer waits or gets the error `database is locked`. MongoDB changes each document in one indivisible step, so `updateOne` with a condition does the work of the single `UPDATE`. There is no `FOR UPDATE` either, and two transactions that change the same document do not wait for each other. The later one is refused at once. Both are shown in the notes on [deadlocks](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/02_deadlocks.md) and on [isolation levels](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/05_serializable_vs_repeatable_read.md).

Finally, a row lock protects rows that exist. It cannot protect an evening on which the reading room is still free, nor a rule such as "at most two open orders". For the first use a constraint, as in the note on [double booking](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/04_double_booking_problem.md). For the second see [isolation levels](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/05_serializable_vs_repeatable_read.md).

## Questions

<details>
<summary>1. A nightly report reads all orders for ten minutes in one PostgreSQL transaction with ordinary <code>SELECT</code> statements. Can customers buy during that time? And can the table get a new column?</summary>

They can buy. The report takes no row locks, and its lock on the table only collides with the strongest kind. The new column has to wait until the report is finished, and every query that comes after the `ALTER TABLE` waits with it.

</details>

<details>
<summary>2. In MySQL without the index on the date, would inserting an order with the number 104 have waited too?</summary>

Yes. Number 104 belongs behind 103, the last entry of the primary key. That place is the `supremum pseudo-record`, which the update has locked. With the index the order would only have to wait if its date fell into the locked gap, that is, for every day up to 11 January.

</details>

<details>
<summary>3. A purchase holds its lock for 20 ms, and 40 customers per second want the same book. How long do they wait on average, and what changes if the lock is held for 10 ms?</summary>

With $\rho=40\cdot0.02=0.8$ the wait is $\frac{0.8}{0.2}\cdot10=40$ ms. With 10 ms it is $\rho=0.4$ and $\frac{0.4}{0.6}\cdot5=3.3$ ms. Half the time in the lock gives a twelfth of the waiting.

</details>

<details>
<summary>4. Your program must check a customer's address and then insert an order for it. Which lock on the customer's row is enough in PostgreSQL?</summary>

`FOR SHARE`, because nobody may change the address in between, but others may rely on it as well. `FOR KEY SHARE` would be too weak. It protects only the customer number, and that lock is taken by the foreign key of the order anyway.

</details>
