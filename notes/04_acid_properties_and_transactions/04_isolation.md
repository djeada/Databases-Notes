# Isolation

*SQL Practice* costs 15 dollars. While Alice has its page open, a clerk of the bookshop opens a transaction, types 15 into the price field, which counts in cents, notices the mistake and rolls back. Did Alice see a book for 15 cents?

It depends on a setting. Here is MySQL at its lowest **isolation level**. Alice is session `A`, the clerk is session `B`:

<!-- run: mysql -->
```text
A> SET SESSION TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;
Query OK, 0 rows affected
B> START TRANSACTION;
Query OK, 0 rows affected
B> UPDATE products SET price_cents = 15 WHERE product_id = 10;
Query OK, 1 row affected
Rows matched: 1  Changed: 1  Warnings: 0
A> SELECT price_cents FROM products WHERE product_id = 10;
+-------------+
| price_cents |
+-------------+
|          15 |
+-------------+
1 row in set
B> ROLLBACK;
Query OK, 0 rows affected
A> SELECT price_cents FROM products WHERE product_id = 10;
+-------------+
| price_cents |
+-------------+
|        1500 |
+-------------+
1 row in set
```

She read a price that has never been valid. If her program had put it into the basket, the shop would have a real order with an imaginary price.

The promise of isolation is that transactions which run at the same time do not get in each other's way. In its full form it says: the result is the same as if they had run one after the other. The full form has a price, so databases offer it in several strengths. What you get without asking is seldom the strongest one, and this note shows what it leaves open.

## Three looks at one price

Let the clerk now make a proper change, from 15 to 16 dollars, and let Alice look three times: before the change, while it is not yet committed, and after the commit. This is PostgreSQL at its usual level, READ COMMITTED:

<!-- run: postgres -->
```text
A> BEGIN ISOLATION LEVEL READ COMMITTED;
BEGIN
A> SELECT price_cents FROM products WHERE product_id = 10;
 price_cents
-------------
        1500
(1 row)
B> BEGIN;
BEGIN
B> UPDATE products SET price_cents = 1600 WHERE product_id = 10;
UPDATE 1
A> SELECT price_cents FROM products WHERE product_id = 10;
 price_cents
-------------
        1500
(1 row)
B> COMMIT;
COMMIT
A> SELECT price_cents FROM products WHERE product_id = 10;
 price_cents
-------------
        1600
(1 row)
A> COMMIT;
COMMIT
```

The unfinished change stays invisible, the finished one appears in the middle of her transaction. One level higher, at REPEATABLE READ, it does not:

```sql
UPDATE products SET price_cents = 1500 WHERE product_id = 10;
```

```text
A> BEGIN ISOLATION LEVEL REPEATABLE READ;
BEGIN
A> SELECT price_cents FROM products WHERE product_id = 10;
 price_cents
-------------
        1500
(1 row)
B> UPDATE products SET price_cents = 1600 WHERE product_id = 10;
UPDATE 1
A> SELECT price_cents FROM products WHERE product_id = 10;
 price_cents
-------------
        1500
(1 row)
A> COMMIT;
COMMIT
A> SELECT price_cents FROM products WHERE product_id = 10;
 price_cents
-------------
        1600
(1 row)
```

Alice keeps the old price until she commits, and the clerk did not have to wait for her. That is possible because an `UPDATE` in PostgreSQL does not overwrite the row. It writes a second version next to the first, and each version carries the number of the transaction that has made it. A reader has a **snapshot**, a note of which transactions were finished at a certain moment, and takes the version that belongs to it. MySQL does overwrite the row, but it [keeps notes](https://dev.mysql.com/doc/refman/9.7/en/innodb-multi-versioning.html) from which it can rebuild the old one for whoever still needs it.

The two levels differ only in when this note is made. At READ COMMITTED it is made anew for every statement, at REPEATABLE READ once, for the first statement of the transaction.

![Two versions of the price over time, and below them what Alice reads in three looks: 1500, 1600, 1600 at READ UNCOMMITTED, 1500, 1500, 1600 at READ COMMITTED, and 1500 three times at REPEATABLE READ](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/04_acid_properties_and_transactions/04_isolation_snapshots.svg)

## How likely is a wrong report?

At READ COMMITTED a single query always gets a consistent picture, but two queries get two pictures. The [introduction](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/01_transactions_intro.md) has a daily report that first counts the orders and then adds up their value. If an order comes in between, the numbers do not fit together.

How often does this happen? Say that orders arrive at random, $\lambda=40$ per second, and that $T=25$ ms lie between the two queries. Cut this time into $n$ tiny pieces. In each of them an order arrives with probability $\lambda T/n$, so none arrives in any of them with probability

$$
\left(1-\frac{\lambda T}{n}\right)^{n}\to e^{-\lambda T}=e^{-40\cdot0.025}=e^{-1}\approx0.37 .
$$

The report is wrong in the other $1-0.37=63$ percent of cases. The program [`torn_report.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/04_acid_properties_and_transactions/torn_report.py) tries it with 200 reports for each pause:

<!-- run: postgres varies: number -->
```console
$ python -m torn_report
pause (ms)   expected (%)   READ COMMITTED (%)   REPEATABLE READ (%)
         5             18                   20                     0
        10             33                   36                     0
        25             63                   58                     0
        50             86                   90                     0
       100             98                   98                     0
```

![Share of wrong reports against the pause between the two queries: the measured points at READ COMMITTED follow the curve, those at REPEATABLE READ lie at zero](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/04_acid_properties_and_transactions/04_isolation_report.svg)

The formula also explains why such errors survive every test. On the developer's machine, with one order per minute, the same report goes wrong once in 2,400 runs. On the evening of a sale it goes wrong almost every time.

## What a snapshot does not do

A snapshot is a picture, and a picture does not stop the world. Two accidents remain, and both begin with a decision based on it.

In the first, Alice and Bob both read a stock of 5. Each program calculates $5-1=4$ and writes the 4 back. Two books are sold and one is counted. This **lost update** happens at READ COMMITTED, and in MySQL also at REPEATABLE READ. The note on [double booking](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/04_double_booking_problem.md) compares four ways to prevent it. The simplest is to let the database do the arithmetic, `SET stock = stock - 1`.

In the second, the two do not even change the same row. Take a hospital with the rule that at least one doctor must be on call. Two are. Both look, each sees the other, and both sign off. Neither has touched the row of the other, and now nobody is on call. This is **write skew**, and in PostgreSQL and MySQL only SERIALIZABLE prevents it, the full form of the promise.

## The levels and their names

The SQL standard has four levels, ordered by what may still go wrong. Each row of this table also allows what the rows below it allow:

| Level | What can still happen |
|---|---|
| READ UNCOMMITTED | You read what is never committed (dirty read) |
| READ COMMITTED | A row changes between two reads (non-repeatable read) |
| REPEATABLE READ | A search finds new rows when repeated (phantom) |
| SERIALIZABLE | Nothing that could not happen one after the other |

This is a minimum, and most databases do better at some level. PostgreSQL has no dirty reads even if you ask for them, and no phantoms at REPEATABLE READ. The names therefore promise different things in different databases. The note on [isolation levels](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/05_serializable_vs_repeatable_read.md) tries out every accident at every level, and shows how SERIALIZABLE works and what it costs.

If you say nothing, you get READ COMMITTED in [PostgreSQL](https://www.postgresql.org/docs/18/transaction-iso.html), [Oracle](https://docs.oracle.com/en/database/oracle/oracle-database/23/cncpt/data-concurrency-and-consistency.html) and [SQL Server](https://learn.microsoft.com/en-us/sql/relational-databases/sql-server-transaction-locking-and-row-versioning-guide), and REPEATABLE READ in [MySQL](https://dev.mysql.com/doc/refman/9.7/en/innodb-transaction-isolation-levels.html). It is worth asking the database, since somebody may have changed it:

<!-- run: postgres -->
```sql
SHOW transaction_isolation;
```

```text
 transaction_isolation
-----------------------
 read committed
(1 row)
```

In MySQL the question is `SELECT @@transaction_isolation`. In PostgreSQL you choose the level with `BEGIN ISOLATION LEVEL ...`, as above. MySQL wants `SET TRANSACTION ISOLATION LEVEL ...` before `START TRANSACTION`, and it then counts for this one transaction.

MySQL also makes its snapshot at a moment that can surprise you. `START TRANSACTION` alone does not make one; the first `SELECT` does.

<!-- run: mysql -->
```text
C> START TRANSACTION;
Query OK, 0 rows affected
B> UPDATE products SET price_cents = 1600 WHERE product_id = 10;
Query OK, 1 row affected
Rows matched: 1  Changed: 1  Warnings: 0
C> SELECT price_cents FROM products WHERE product_id = 10;
+-------------+
| price_cents |
+-------------+
|        1600 |
+-------------+
1 row in set
C> COMMIT;
Query OK, 0 rows affected
C> START TRANSACTION WITH CONSISTENT SNAPSHOT;
Query OK, 0 rows affected
B> UPDATE products SET price_cents = 1700 WHERE product_id = 10;
Query OK, 1 row affected
Rows matched: 1  Changed: 1  Warnings: 0
C> SELECT price_cents FROM products WHERE product_id = 10;
+-------------+
| price_cents |
+-------------+
|        1600 |
+-------------+
1 row in set
C> COMMIT;
Query OK, 0 rows affected
```

SQLite has no levels to choose from. One connection writes at a time, and a transaction that has begun to read keeps its picture. With a write-ahead log (`PRAGMA journal_mode = WAL`), others may even commit in the meantime. A program that wants to write on the basis of such an old picture is [refused](https://www.sqlite.org/isolation.html) and has to begin again. The only way to see uncommitted data is to let several connections share one cache and to switch on `read_uncommitted`, which hardly any program does.

## Old versions cost space

As long as Alice's transaction is open, the database must keep every version that she could still ask for. In PostgreSQL you can watch this. Bob opens a snapshot and goes to lunch, and meanwhile all three prices are changed twice. Then `VACUUM` is to clear away the old versions:

<!-- run: postgres -->
```text
B> BEGIN ISOLATION LEVEL REPEATABLE READ;
BEGIN
B> SELECT price_cents FROM products WHERE product_id = 10;
 price_cents
-------------
        1600
(1 row)
A> UPDATE products SET price_cents = price_cents + 1;
UPDATE 3
A> UPDATE products SET price_cents = price_cents - 1;
UPDATE 3
```

<!-- run: postgres varies: /\d+ removed/ -->
```console
$ psql -c "VACUUM (VERBOSE) products" 2>&1 | grep ^tuples
tuples: 3 removed, 9 remain, 6 are dead but not yet removable
```

```text
B> COMMIT;
COMMIT
```

```console
$ psql -c "VACUUM (VERBOSE) products" 2>&1 | grep ^tuples
tuples: 6 removed, 3 remain, 0 are dead but not yet removable
```

There were three rows and nine versions, and six of them could not be removed until Bob was back. With three books it does not matter. In a shop that changes 100 rows per second, a snapshot that stays open for an hour holds back $100\cdot3{,}600=360{,}000$ old versions, in all tables and not only in those that it reads. So keep transactions short, and never wait for a person inside one.

## Trying it yourself

A program that runs alone never shows an isolation error, however often you test it. You need two connections and must decide the order of their steps yourself. This works in any language:

<!-- run: postgres -->
```python
import os
import psycopg

alice, bob = (psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) for _ in range(2))

def total(level):
    """Alice adds up all stocks in two queries, while Bob moves on to the next customer in between."""
    alice.execute(f"BEGIN ISOLATION LEVEL {level}")
    first = alice.execute("SELECT sum(stock) FROM products").fetchone()[0]
    bob.execute("UPDATE products SET stock = stock - 1 WHERE product_id = 20")
    second = alice.execute("SELECT sum(stock) FROM products").fetchone()[0]
    alice.execute("COMMIT")
    return first, second

for level in ("READ COMMITTED", "REPEATABLE READ"):
    print(level, *total(level))
```

```text
READ COMMITTED 13 12
REPEATABLE READ 12 12
```

A test like this belongs next to every piece of code that reads, decides and writes. It fails always or never, and not once in 2,400 runs.

## Questions

<details>
<summary>1. A report consists of a single long <code>SELECT</code> that runs for ten minutes at READ COMMITTED in PostgreSQL. Orders keep coming in. Is its result consistent?</summary>

Yes. The snapshot is made when the statement begins and is valid for all of it. The result is the state of ten minutes ago, but it is one state. Only a second statement would see another.

</details>

<details>
<summary>2. Orders arrive at 6 per minute, and two queries of a report lie 2 seconds apart. In what share of the reports do the numbers not fit together?</summary>

Here $\lambda T=0.1\cdot2=0.2$ and $1-e^{-0.2}\approx0.18$, so almost every fifth report. For small values the result is close to $\lambda T$ itself, which is enough for an estimate in your head.

</details>

<details>
<summary>3. A program reads the price at READ COMMITTED, shows it to Alice, and one minute later inserts the order with this price. Would REPEATABLE READ help?</summary>

It would guarantee that a second look shows the same price, and hide from the program that the clerk has changed it. Besides, the transaction would be open for a minute. It is better to show the price without a transaction and to compare it when ordering: `INSERT ... SELECT ... WHERE product_id = 10 AND price_cents = 1500`. If no row is inserted, the price has changed and Alice must be asked again.

</details>

<details>
<summary>4. Why does nobody simply use SERIALIZABLE for everything?</summary>

Some do, and it is a reasonable choice if the program is built for it. The database then either makes transactions wait or refuses some of them, so every transaction needs a loop that repeats it. For a page that shows one price, all this buys nothing.

</details>
