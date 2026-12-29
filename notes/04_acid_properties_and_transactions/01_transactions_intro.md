# Transactions: One Business Operation, One Unit of Work

Bob buys a copy of *Database Basics*. For the shop this is one event. For the database it is three statements: the first takes a copy from the stock, the second writes the order, the third writes what the order contains. Between the first and the last, the tables tell a story that is not true. A copy is gone, and nobody has bought it.

That state lasts only a few milliseconds. But other programs read during these milliseconds, and now and then a program dies in them. A **transaction** makes the three statements look like the single event that they are. This note shows what that means, where a transaction begins and ends, and how large it should be.

## A purchase that others can watch

The shop starts with 5 copies of product 10 on the shelf and 3 in orders. Whatever is sold, the two numbers must add up to 8. Here `A` is the program that sells, and `B` is a second connection that looks at the two numbers in between:

<!-- run: postgres -->
```text
B> SELECT stock, (SELECT sum(quantity) FROM order_items WHERE product_id = 10) AS sold FROM products WHERE product_id = 10;
 stock | sold
-------+------
     5 |    3
(1 row)
A> UPDATE products SET stock = stock - 1 WHERE product_id = 10;
UPDATE 1
B> SELECT stock, (SELECT sum(quantity) FROM order_items WHERE product_id = 10) AS sold FROM products WHERE product_id = 10;
 stock | sold
-------+------
     4 |    3
(1 row)
A> INSERT INTO orders (order_id, customer_id, order_date) VALUES (104, 2, '2025-01-13');
INSERT 0 1
A> INSERT INTO order_items VALUES (104, 1, 10, 1, 1500);
INSERT 0 1
B> SELECT stock, (SELECT sum(quantity) FROM order_items WHERE product_id = 10) AS sold FROM products WHERE product_id = 10;
 stock | sold
-------+------
     4 |    4
(1 row)
```

In the middle there were 4 and 3, which is 7. Had `B` been the job that counts the stock every evening, it would have reported a stolen book. Had the program of `A` stopped at that point, the book would be missing for good.

Now the same purchase again, for another customer, between `BEGIN` and `COMMIT`:

```text
A> BEGIN;
BEGIN
A> UPDATE products SET stock = stock - 1 WHERE product_id = 10;
UPDATE 1
A> INSERT INTO orders (order_id, customer_id, order_date) VALUES (105, 3, '2025-01-13');
INSERT 0 1
A> SELECT stock FROM products WHERE product_id = 10;
 stock
-------
     3
(1 row)
B> SELECT stock, (SELECT sum(quantity) FROM order_items WHERE product_id = 10) AS sold FROM products WHERE product_id = 10;
 stock | sold
-------+------
     4 |    4
(1 row)
A> INSERT INTO order_items VALUES (105, 1, 10, 1, 1500);
INSERT 0 1
A> COMMIT;
COMMIT
B> SELECT stock, (SELECT sum(quantity) FROM order_items WHERE product_id = 10) AS sold FROM products WHERE product_id = 10;
 stock | sold
-------+------
     3 |    5
(1 row)
```

`A` sees its own work at once, a stock of 3. `B` still sees 4 and 4, the state before the purchase, and after the `COMMIT` it sees 3 and 5, the state after it. There is no moment at which the sum is not 8. This is the first purchase again, done in both ways:

![Three statements of a purchase on a time axis. Without a transaction other sessions see two false states in between; with one they see only the state before and the state after](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/04_acid_properties_and_transactions/01_transactions_intro_views.svg)

`COMMIT` is the moment at which the purchase happens, for everybody at once. Until then the program can change its mind. `ROLLBACK` drops everything since `BEGIN`:

```text
A> BEGIN;
BEGIN
A> UPDATE products SET stock = stock - 1 WHERE product_id = 10;
UPDATE 1
A> ROLLBACK;
ROLLBACK
A> SELECT stock FROM products WHERE product_id = 10;
 stock
-------
     3
(1 row)
```

It takes back the changes of this transaction and no others. If a colleague has committed a new price in the meantime, the new price stays.

## The program decides, not the database

The database cannot know that a purchase without a copy is no purchase. This is a checkout in Python with the driver psycopg. The block `with db.transaction()` sends `BEGIN` at its start and `COMMIT` at its end, or `ROLLBACK` if an exception leaves it:

```python
import os
import psycopg

db = psycopg.connect(os.environ["DATABASE_URL"], autocommit=True)

def checkout(order_id, customer_id, product_id):
    with db.transaction():
        book = db.execute(
            """UPDATE products SET stock = stock - 1
               WHERE product_id = %s AND stock >= 1 RETURNING price_cents""",
            [product_id],
        ).fetchone()
        if book is None:
            raise LookupError("sold out")
        db.execute("INSERT INTO orders VALUES (%s, %s, '2025-01-14')", [order_id, customer_id])
        db.execute(
            "INSERT INTO order_items VALUES (%s, 1, %s, 1, %s)", [order_id, product_id, book[0]]
        )

for order in ([106, 1, 20], [107, 2, 30], [108, 99, 10]):
    try:
        checkout(*order)
        print(order, "confirmed")
    except (LookupError, psycopg.Error) as error:
        print(order, "refused:", str(error).splitlines()[0])

print(db.execute("SELECT product_id, stock FROM products ORDER BY product_id").fetchall())
print(db.execute("SELECT max(order_id) FROM orders").fetchone())
```
```text
[106, 1, 20] confirmed
[107, 2, 30] refused: sold out
[108, 99, 10] refused: insert or update on table "orders" violates foreign key constraint "orders_customer_id_fkey"
[(10, 3), (20, 7), (30, 0)]
(106,)
```

Order 106 went through. Order 107 is for the *History of Computing*, of which there is no copy. The `UPDATE` found no row, and for the database that is a perfectly successful statement that changed nothing. Without the `if`, the program would have gone on and written an order for a book that does not exist. So look at the number of changed rows after every statement that had to change something.

Order 108 names a customer 99 who is not in the table. Here the database itself objects, but only at the second statement, when the stock of product 10 had already gone down to 2. The exception left the block, the driver sent `ROLLBACK`, and the stock is 3 again. A program that catches the error inside the block and carries on defeats this. What each database does after an error is a subject of the note on [atomicity](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/02_atomicity.md).

## Four promises

What a transaction promises has been summed up in the word **ACID**. Each letter answers a different fear, and each has its own note:

| Letter | The fear | The promise |
|---|---|---|
| [Atomicity](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/02_atomicity.md) | The program dies between two statements | All changes of a transaction are kept, or none |
| [Consistency](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/03_consistency.md) | A mistake in a program writes nonsense | No commit breaks a rule that the database has been told |
| [Isolation](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/04_isolation.md) | Two customers want the last copy | Transactions disturb each other only as far as the isolation level allows |
| [Durability](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/05_durability.md) | The power fails after the confirmation | What has been committed survives a crash |

The small print matters. The second promise covers only rules that somebody has declared, and the third depends on a setting. In particular, `BEGIN` and `COMMIT` around a purchase do not prevent two customers from getting the same copy, if both programs first read the stock and then write a number that they have calculated. That accident has a [note of its own](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/04_double_booking_problem.md). The `UPDATE ... WHERE stock >= 1` of our checkout is safe against it.

## Where a transaction begins

Every statement runs in a transaction, whether you ask for one or not. Without `BEGIN` it gets one of its own that is committed at the end of the statement. This is called **autocommit**, and the clients `psql`, `mysql` and `sqlite3` work that way.

Many drivers do not. By the convention of Python's database interface, the first statement opens a transaction, and it stays open until the program calls `commit()`. Someone who does not know this loses work without any error:

```python
careless = psycopg.connect(os.environ["DATABASE_URL"])  # no autocommit=True this time
print(careless.execute("UPDATE products SET stock = 50 WHERE product_id = 30").rowcount, "row changed")
careless.close()

print(db.execute("SELECT stock FROM products WHERE product_id = 30").fetchone())
```
```text
1 row changed
(0,)
```

The program has seen "1 row changed", but it hung up without a commit, and the server rolled the change back. Find out which of the two habits your driver has before you write the first line. The [note on transaction control](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/05_transaction_control_language_tcl.md) goes through the statements and through savepoints.

A transaction also belongs to one connection. If a program takes connections from a pool, all statements of the purchase must go through the same one, and it must be given back without an open transaction. Otherwise the next borrower continues somebody else's purchase.

## Reading can need a transaction too

The daily report counts the orders and then adds up their value. Between the two statements Alice buys a book for 25 dollars:

```text
A> SELECT count(*) AS orders FROM orders;
 orders
--------
      6
(1 row)
B> BEGIN;
BEGIN
B> INSERT INTO orders VALUES (109, 1, '2025-01-14');
INSERT 0 1
B> INSERT INTO order_items VALUES (109, 1, 20, 1, 2500);
INSERT 0 1
B> COMMIT;
COMMIT
A> SELECT sum(quantity * unit_price_cents) AS cents FROM order_items;
 cents
-------
 20000
(1 row)
```

The report now has the value of an order that it has not counted, so the average order is too large. Putting `BEGIN` and `COMMIT` around the two would change nothing in PostgreSQL, because at the usual level READ COMMITTED each statement looks at the newest committed data. A report asks for one picture for all its statements:

```text
A> BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
BEGIN
A> SELECT count(*) AS orders FROM orders;
 orders
--------
      7
(1 row)
B> BEGIN;
BEGIN
B> INSERT INTO orders VALUES (110, 1, '2025-01-14');
INSERT 0 1
B> INSERT INTO order_items VALUES (110, 1, 20, 1, 2500);
INSERT 0 1
B> COMMIT;
COMMIT
A> SELECT sum(quantity * unit_price_cents) AS cents FROM order_items;
 cents
-------
 20000
(1 row)
A> COMMIT;
COMMIT
```

The sum is the same as before, although order 110 has been committed. If the whole report fits into one statement, no transaction is needed, since in PostgreSQL a single statement always works on one picture.

## How large should a transaction be?

A purchase is as large as the event: all that must be true together, and nothing else. An import of 10,000 customers has no such natural size. The rows are independent of each other, so it could be one transaction or 10,000. The program [`import_batches.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/04_acid_properties_and_transactions/import_batches.py) tries five sizes and also asks PostgreSQL how often it had to force its log onto the disk:

<!-- run: postgres varies: number -->
```console
$ python -m import_batches
rows per transaction   commits  log flushes  seconds
                   1    10,000       10,000     2.88
                  10     1,000        1,002     0.78
                 100       100          100     0.55
               1,000        10           10     0.53
              10,000         1            1     0.54
```

Each commit makes one trip to the disk, because the promise of durability is worth nothing before the data are really there. If a row costs the time $r$ and a commit the time $c$, then $N$ rows in transactions of $b$ rows need

$$
T = N\left(r+\frac{c}{b}\right) .
$$

From the last line, 0.54 s for 10,000 rows, we get $r=54$ microseconds. The first line then gives $c=288-54=234$ microseconds, more than four times as much as the row itself. For $b=10$ the formula predicts $10{,}000\cdot(54+23.4)$ microseconds, or 0.77 s, which is close to what was measured. The curve is flat from 100 rows on. A transaction with all 10,000 rows is hardly faster than one with 1,000, but if it fails at the last row, everything has to be done again.

![Seconds for importing 10,000 rows against the rows per transaction: 3 s for single rows, 0.8 s for ten, and nearly constant from 100 rows on](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/04_acid_properties_and_transactions/01_transactions_intro_batches.svg)

So a few hundred to a few thousand rows are a good size for an import. It is then no longer all or nothing: after a failure some batches are in the table and others are not. The program needs to know where to continue, and the safest place for that number is a small table which is updated in the same transaction as the batch.

What really hurts is not a transaction with many rows but one that lasts long. It keeps the rows that it has changed locked, and in PostgreSQL it prevents the cleaning of old row versions in the whole database. The worst kind does nothing at all. It waits, because the program is asking another server or a human being, or has forgotten the commit. PostgreSQL can hang up on such a session. The limit is off by default, and half a second is only for this demonstration:

<!-- run: postgres -->
```text
C> SET idle_in_transaction_session_timeout = '500ms';
SET
C> BEGIN;
BEGIN
C> UPDATE products SET price_cents = 1600 WHERE product_id = 10;
UPDATE 1
A> SELECT pg_sleep(1);
 pg_sleep
----------

(1 row)
C> COMMIT;
FATAL:  terminating connection due to idle-in-transaction timeout
server closed the connection unexpectedly
	This probably means the server terminated abnormally
	before or while processing the request.
connection to server was lost
A> SELECT price_cents FROM products WHERE product_id = 10;
 price_cents
-------------
        1500
(1 row)
```

The new price is not there. For a web shop a limit of some seconds is reasonable, together with an alarm, because behind every such line in the server's log there is a program that should be repaired.

## Where the promise ends

A transaction covers the changes in one database. It does not take back an email, a charge on a credit card or a file that has been written, and it does not reach into a second database. How to live with that is part of the note on [atomicity](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/02_atomicity.md).

There is also one moment that no transaction can make safe for the program. It sends `COMMIT`, and the connection breaks before the answer arrives. The purchase may have been committed or not, and the program cannot tell. Simply trying again may sell the book twice. The note on [durability](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/05_durability.md) shows how to find out.

## Questions

<details>
<summary>1. A colleague wants to keep the transaction open from the moment when Bob puts the book into his basket until he has paid, so that nobody can take it away from him. What do you answer?</summary>

It would work, and it would stop the shop. The row of the book stays locked while Bob looks for his credit card, so every other buyer of this book waits. If he closes his laptop, they wait until somebody notices. Make the reservation a committed row of its own with an expiry time, as described for the [double booking](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/04_double_booking_problem.md#when-paying-takes-ten-minutes). Then all transactions are short.

</details>

<details>
<summary>2. On an old hard disk a commit takes 8 ms instead of 0.23 ms. How many rows per transaction do you need so that the commits add no more than 10% to the time of the rows?</summary>

The commit's share per row is c/b, and it may be at most a tenth of r = 54 microseconds, that is 5.4. So b must be at least 8,000/5.4, about 1,480 rows. With single rows the same import would need 10,000 times 8 ms, 80 seconds instead of half a second.

</details>

<details>
<summary>3. The function <code>checkout</code> takes a connection from the pool for the stock and, through a helper function, a second one for the order. Each of the two uses a transaction. What can go wrong?</summary>

There are two transactions now, and nothing ties them together. The first can roll back after the second has committed, which leaves an order without a copy, or the other way round. They cannot see each other's uncommitted changes either, and if both touch the same row, the second waits for the first while the first waits for the helper function to return. The database sees only one waiting session and cannot recognize the deadlock.

</details>

<details>
<summary>4. An import of a million customers in batches of 1,000 breaks off, and you do not know where. The file has no numbers, but the email addresses are unique. How can you simply start again from the beginning?</summary>

Let the unique constraint recognize what is already there. In PostgreSQL and SQLite the statement `INSERT ... ON CONFLICT (email) DO NOTHING` skips rows that exist. The second run goes through the first batches without changing anything and continues where the first one stopped. It is a good habit to write imports so that running them twice does no harm.

</details>
