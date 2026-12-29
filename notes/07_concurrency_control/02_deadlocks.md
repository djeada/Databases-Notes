# Deadlocks

Alice has *Database Basics* and *SQL Practice* in her basket. Bob has the same two books, but he put them in the other way round. Both pay in the same second, and the shop takes one copy of each book from the stock, in the order of the basket.

<!-- run: postgres varies: /\b(process|Process|transaction) \d+/ -->
```text
A> BEGIN;
BEGIN
B> BEGIN;
BEGIN
A> UPDATE products SET stock = stock - 1 WHERE product_id = 10;
UPDATE 1
B> UPDATE products SET stock = stock - 1 WHERE product_id = 20;
UPDATE 1
A> UPDATE products SET stock = stock - 1 WHERE product_id = 20;
(A waits)
B> UPDATE products SET stock = stock - 1 WHERE product_id = 10;
ERROR:  deadlock detected
DETAIL:  Process 36 waits for ShareLock on transaction 761; blocked by process 34.
Process 34 waits for ShareLock on transaction 762; blocked by process 36.
HINT:  See server log for query details.
CONTEXT:  while updating tuple (0,1) in relation "products"
(A goes on)
UPDATE 1
A> COMMIT;
COMMIT
B> ROLLBACK;
ROLLBACK
```

There were enough copies of both books, and neither program did anything forbidden. Still Bob's order has failed. This note explains how that comes about, how often it happens, and what you do about it.

## A circle of waiting

Alice has locked book 10 and needs book 20. Bob has locked book 20 and needs book 10. She waits for him and he waits for her, and neither can finish, because a row lock is only given back at the end of the transaction. This is a **deadlock**.

A long wait alone is no deadlock. If Bob waits for Alice while she looks for her credit card, that is annoying, but it ends when she commits. Draw an arrow from everyone who waits to the one who is waited for. As long as the arrows lead to somebody who can work, all will be served. If they form a circle, nobody ever will. The circle can also have three members or more.

![Alice and Bob each lock one book and then wait for the other's book. Next to it the arrows of an ordinary wait, a circle of two and a circle of three](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/07_concurrency_control/02_deadlocks_circle.svg)

Four things must come together: a lock that only one can have, a transaction that holds one lock while it asks for the next, a rule that nobody's lock is taken away, and the circle. The first three are what makes locks useful. So one tries to avoid the circle, and accepts that sometimes a transaction must be sacrificed.

## How the database gets out

Somebody has to give up, and the database decides who. PostgreSQL lets a transaction wait for [one second](https://www.postgresql.org/docs/18/runtime-config-locks.html) (`deadlock_timeout`) before it looks for a circle, since most waits are over by then and the search costs time. So Bob got his answer above after a second. InnoDB in MySQL looks at once, and [prefers as its victim](https://dev.mysql.com/doc/refman/9.7/en/innodb-deadlock-detection.html) the transaction that has changed fewer rows. SQL Server [looks every five seconds](https://learn.microsoft.com/en-us/sql/relational-databases/sql-server-deadlocks-guide), more often once it has found something, and lets you say with `SET DEADLOCK_PRIORITY LOW` that a session should lose. Do not build on who is chosen. Every transaction must be able to lose.

| Database | Error | What is undone | Where to read about it |
|---|---|---|---|
| PostgreSQL | `40P01` | the whole transaction | server log |
| MySQL | 1213, SQLSTATE `40001` | the whole transaction | `SHOW ENGINE INNODB STATUS` |
| SQL Server | 1205 | the whole transaction | event `xml_deadlock_report` in the session `system_health` |

A **timeout** is something else. It says that a wait took too long, not that it was hopeless. The two errors differ in MySQL in a way that matters. Here Carol, in session `C`, waits for a row that Bob holds. The timeout is normally 50 seconds, and one second in her session:

<!-- run: mysql -->
```text
B> START TRANSACTION;
Query OK, 0 rows affected
B> UPDATE products SET stock = stock - 1 WHERE product_id = 20;
Query OK, 1 row affected
Rows matched: 1  Changed: 1  Warnings: 0
C> SET SESSION innodb_lock_wait_timeout = 1;
Query OK, 0 rows affected
C> START TRANSACTION;
Query OK, 0 rows affected
C> UPDATE products SET stock = stock - 1 WHERE product_id = 10;
Query OK, 1 row affected
Rows matched: 1  Changed: 1  Warnings: 0
C> UPDATE products SET stock = stock - 1 WHERE product_id = 20;
ERROR 1205 (HY000): Lock wait timeout exceeded; try restarting transaction
C> COMMIT;
Query OK, 0 rows affected
C> SELECT product_id, stock FROM products WHERE product_id IN (10, 20);
+------------+-------+
| product_id | stock |
+------------+-------+
|         10 |     4 |
|         20 |     8 |
+------------+-------+
2 rows in set
B> ROLLBACK;
Query OK, 0 rows affected
```

Only the last statement was undone. The transaction was still open, and the `COMMIT` has stored half an order: one book is gone from the stock, the other is not. After error 1205 a program has to send `ROLLBACK` itself.

## How likely is it?

Let $R$ other orders run at the same time, each with $L$ books out of $D$ in random order. How often does one of them get into a deadlock?

Take Alice and one other customer. Her basket contains about $L^2/2$ pairs of books. Both books of a pair are in his basket too with probability $(L/D)^2$, and in half of these cases he takes them in the opposite order. This makes $L^4/(4D^2)$ dangerous pairs. Now to the timing. If books are taken at an even pace, the two of a pair lie on average a third of the order's duration apart, with her and with him. The circle closes if he starts within a window as long as both distances together, two thirds of the duration, and in this time $2R/3$ others start. So Alice meets $RL^4/(6D^2)$ deadlocks. Each has two participants and one victim, which leaves

$$
P\approx\frac{R\thinspace L^4}{12\thinspace D^2}
$$

victims per order. With 20 orders at a time, 500 products and 4 books this is $20\cdot256/(12\cdot250{,}000)=0.0017$, one order in 586. With 8 books it is sixteen times as much, one in 37.

The program [`basket_order.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/07_concurrency_control/basket_order.py) sells such baskets through 20 connections. It looks for a circle after 5 ms already, so that the waiting second does not distort the count.

<!-- run: postgres varies: number -->
```console
$ python -m basket_order
books  orders      deadlocks          estimate       deadlocks
               as in the basket                  sorted by product
    2   10000              2                 1               0
    4   20000             24                34               0
    6   10000            101                86               0
    8    5000            294               137               0
   10    3000            598               200               0
```

The estimate is good as long as deadlocks are rare. With large baskets there are more than it says, because whoever waits holds the locks longer and so gets in the way of others.

![Deadlocks per 1,000 orders against the number of books in the basket, both on logarithmic scales. The measured points lie on the line of the estimate up to six books and above it from eight](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/07_concurrency_control/02_deadlocks_size.svg)

The fourth power explains why deadlocks seem to appear out of nowhere. Nobody notices when a transaction that used to lock four rows locks eight, because somebody has added a voucher and a few counters. The risk is now sixteen times as high. It also matters that customers do not choose at random. If everybody buys from the same 50 bestsellers, $D$ is 50 instead of 500, and the risk is a hundred times higher. And $R$ is the number of orders at one moment, so a transaction that takes twice as long doubles the risk for everybody.

## One order for everybody

The last column of the output is zero. There the program sorts every basket by product number before it takes the first book. If all transactions lock in ascending order, everyone who waits asks for a higher number than all the numbers they hold. Along a circle the numbers would have to rise with every step and still arrive where they began. So there is no circle.

In SQL you can take all locks at the beginning, whatever the order of the basket:

<!-- run: postgres -->
```text
A> BEGIN;
BEGIN
B> BEGIN;
BEGIN
A> SELECT product_id, stock FROM products WHERE product_id IN (10, 20) ORDER BY product_id FOR UPDATE;
 product_id | stock
------------+-------
         10 |     4
         20 |     7
(2 rows)
B> SELECT product_id, stock FROM products WHERE product_id IN (20, 10) ORDER BY product_id FOR UPDATE;
(B waits)
A> UPDATE products SET stock = stock - 1 WHERE product_id IN (10, 20);
UPDATE 2
A> COMMIT;
COMMIT
(B goes on)
 product_id | stock
------------+-------
         10 |     3
         20 |     6
(2 rows)
B> ROLLBACK;
ROLLBACK
```

The `ORDER BY` is necessary. A plain `UPDATE ... WHERE product_id IN (20, 10)` locks the rows in the order in which its plan finds them, and that can change with the next statistics.

The rule must hold for everything that touches these rows, also for the script that corrects the stock at night. If several tables are involved, the order of the tables belongs to the rule, for example orders first, then products. Foreign keys and triggers take locks that you do not see in your code. So the rule makes deadlocks rare, but you still need an answer for the rest.

## One row is enough, and so is none

A deadlock does not need two books. In MySQL two customers can manage with one. Each writes a line of an order and then lowers the stock of the same product:

<!-- run: mysql -->
```text
A> START TRANSACTION;
Query OK, 0 rows affected
B> START TRANSACTION;
Query OK, 0 rows affected
A> INSERT INTO order_items VALUES (102, 2, 20, 1, 2500);
Query OK, 1 row affected
B> INSERT INTO order_items VALUES (103, 2, 20, 1, 2500);
Query OK, 1 row affected
A> UPDATE products SET stock = stock - 1 WHERE product_id = 20;
(A waits)
B> UPDATE products SET stock = stock - 1 WHERE product_id = 20;
ERROR 1213 (40001): Deadlock found when trying to get lock; try restarting transaction
(A goes on)
Query OK, 1 row affected
Rows matched: 1  Changed: 1  Warnings: 0
A> COMMIT;
Query OK, 0 rows affected
```

The `INSERT` checks the foreign key and takes a shared lock on the product. Both can have it. Then each wants the exclusive lock, and each is stopped by the shared lock of the other. In PostgreSQL Bob would just wait for Alice's `COMMIT`, because there the foreign key takes a weaker lock that tolerates a change of the stock (see [lock modes](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/01_shared_vs_exclusive_locks.md)). But `SELECT ... FOR SHARE` followed by `UPDATE` leads into the same trap in both.

The cure is to take the strongest lock first. Lower the stock, then insert the line. The second customer then waits at the first statement and has nothing in hand that could hold up the other.

It even works with no row at all. Alice and Bob look for order 200, find nothing, and both create it:

```text
A> START TRANSACTION;
Query OK, 0 rows affected
B> START TRANSACTION;
Query OK, 0 rows affected
A> SELECT * FROM orders WHERE order_id = 200 FOR UPDATE;
Empty set
B> SELECT * FROM orders WHERE order_id = 200 FOR UPDATE;
Empty set
A> INSERT INTO orders VALUES (200, 1, '2025-01-14', 'open');
(A waits)
B> INSERT INTO orders VALUES (200, 2, '2025-01-14', 'open');
ERROR 1213 (40001): Deadlock found when trying to get lock; try restarting transaction
(A goes on)
Query OK, 1 row affected
A> COMMIT;
Query OK, 0 rows affected
```

Since there is no order 200, MySQL locks the gap in which it would lie. Such gap locks do not exclude each other. Their only purpose is to keep new rows out, and here each keeps out the row of the other. In PostgreSQL the search would lock nothing, and Bob's `INSERT` would wait and then fail because the number is taken. Leave out the search in either database, insert at once, and let the primary key decide.

## Start again

Whoever loses has done nothing wrong and may simply try again. The whole transaction has to be repeated, from the first reading on, because the numbers that it has read may have changed since. In Python a small loop is enough. Here two threads take the two books crosswise, and the barrier makes sure that they really collide the first time:

<!-- run: postgres -->
```python
import os, random, threading, time
import psycopg
from psycopg.errors import DeadlockDetected, SerializationFailure


def repeat(work, limit=5):
    for attempt in range(1, limit + 1):
        try:
            with psycopg.connect(os.environ["DATABASE_URL"]) as db:  # commits at the end of the block
                work(db, attempt)
            return attempt
        except (DeadlockDetected, SerializationFailure):  # everything has been rolled back
            if attempt == limit:
                raise
            time.sleep(random.uniform(0, 0.05 * 2**attempt))


both_have_one = threading.Barrier(2)
attempts = []


def buy(basket):
    def work(db, attempt):
        for product in basket:
            db.execute("UPDATE products SET stock = stock - 1 WHERE product_id = %s", [product])
            if attempt == 1 and product == basket[0]:
                both_have_one.wait()

    attempts.append(repeat(work))


customers = [threading.Thread(target=buy, args=[basket]) for basket in ([10, 20], [20, 10])]
for customer in customers:
    customer.start()
for customer in customers:
    customer.join()
print("attempts:", sorted(attempts))
with psycopg.connect(os.environ["DATABASE_URL"]) as db:
    print(db.execute("SELECT product_id, stock FROM products WHERE product_id < 30 ORDER BY product_id").fetchall())
```
```text
attempts: [1, 2]
[(10, 1), (20, 4)]
```

Three details matter. Only the two errors that mean "try again" are repeated; a violated constraint would fail the second time too. The number of attempts is limited. And the pause is random and grows, because two losers who start again at the same moment may collide again, over and over, busy but without progress. That is called a **livelock**.

Nothing in `work` may reach outside the database. A confirmation mail that was sent before the rollback cannot be called back, and the second attempt sends another. Write the mail as a row into a table of messages in the same transaction, and let a separate job send what has been committed. This pattern is known as an **outbox**.

## Busy in SQLite

SQLite knows only one lock per file, so the two books of the beginning cannot cause a deadlock there. Whoever writes first has everything. Its trouble begins when a transaction reads first and wants to write later. The program [`busy_or_deadlock.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/07_concurrency_control/busy_or_deadlock.py) tries four situations. Every connection in it is willing to wait for one second.

<!-- run: python varies: /\d\.\d s/ -->
```console
$ python -m busy_or_deadlock
B wants to write, but                          answer                 after
A is writing and commits after 0.3 s           goes on                0.3 s
both have read, and A has begun to write       SQLITE_BUSY            0.0 s
both have read, and A has written (WAL)        SQLITE_BUSY_SNAPSHOT   0.0 s
A and B have locked two files crosswise        SQLITE_BUSY            1.0 s
```

The first line is an ordinary wait. In the second, `A` can only finish when `B` has stopped reading, and `B` wants to write before it stops. That is a deadlock in the making, and SQLite refuses at once, without using the second. In the third, `A` has finished, and what `B` has read is out of date (see [isolation levels](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/05_serializable_vs_repeatable_read.md)). Waiting could not help here either. In both cases `B` must roll back and start again, or better, begin with `BEGIN IMMEDIATE`, which takes the right to write before the first reading.

The fourth line is a real deadlock, over two attached files. SQLite does not notice it. Both wait until their patience is used up, so set a timeout and open files in a fixed order. In general `database is locked` says only that somebody was in the way, not why.

MongoDB avoids the question. If two transactions change the same document, the second is refused at once with a `WriteConflict` instead of waiting, and the function `withTransaction` of the drivers [repeats it](https://www.mongodb.com/docs/manual/core/transactions-in-applications/).

## If it keeps happening

One deadlock in ten thousand orders is no reason to worry if the program repeats the order. If the number grows, more repetitions only add more load. Look for the two places in the code that lock in different orders. PostgreSQL counts deadlocks in `pg_stat_database` (most of these are from the experiment) and writes both statements of the circle into its log:

<!-- run: postgres varies: time /\[\d+\]/ /\b(process|Process|transaction) \d+/ /\| +\d+/ -->
```console
$ psql -c "SELECT datname, deadlocks FROM pg_stat_database WHERE datname = 'shop'"
 datname | deadlocks
---------+-----------
 shop    |      1021
(1 row)
$ grep -m1 -A4 "deadlock detected" postgres.log
2026-12-29 10:28:08.581 UTC [36] ERROR:  deadlock detected
2026-12-29 10:28:08.581 UTC [36] DETAIL:  Process 36 waits for ShareLock on transaction 761; blocked by process 34.
	Process 34 waits for ShareLock on transaction 762; blocked by process 36.
	Process 36: UPDATE products SET stock = stock - 1 WHERE product_id = 10;
	Process 34: UPDATE products SET stock = stock - 1 WHERE product_id = 20;
```

The statements that are named here are only the last ones, those that waited. The mistake is usually earlier, in the statement that took the first lock. In MySQL switch on `innodb_print_all_deadlocks`, or only the latest deadlock is kept. And look at the indexes there, since a statement without one [locks every row it passes](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/01_shared_vs_exclusive_locks.md). A missing index does not close a circle by itself, but it adds many rows to $L$.

## Questions

<details>
<summary>1. Alice waits for Bob, Bob waits for Carol, and Carol waits for the answer of the credit card company. Is this a deadlock?</summary>

No. The arrows end at Carol, and she is waiting for something outside the database. When the answer comes, she commits, then Bob goes on, then Alice. If it never comes, all three wait forever, and no search for circles will notice. For this you need a timeout, and the call should not be made inside the transaction.

</details>

<details>
<summary>2. The shop sells through 40 connections instead of 20, and baskets grow from 4 to 5 books. By what factor does the number of victims per order rise?</summary>

$R$ doubles and $L^4$ grows by $(5/4)^4=2.44$, so by about 4.9. With 500 products that is one order in 120 instead of one in 586.

</details>

<details>
<summary>3. Every transaction in your program changes exactly one row with one <code>UPDATE</code> and commits. Can there be a deadlock in PostgreSQL?</summary>

Not between these updates, because nobody holds a row while asking for another. It changes when an `UPDATE` finds several rows, or when a trigger changes a second table. Then a single statement collects several locks, one after the other.

</details>

<details>
<summary>4. Two functions move copies between products. One locks the source first and then the target, the other is written the same way. Why can they still block each other?</summary>

"Source first" is not an order of the rows. If one moves a copy from 10 to 20 and the other from 20 to 10, the first locks 10 and the second 20. The order must come from something that does not depend on the direction, such as the product number.

</details>
