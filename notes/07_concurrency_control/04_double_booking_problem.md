# The Double-Booking Problem

The bookshop has one copy of *SQL Practice* left. Alice and Bob both have it on their screens, and both press "buy" in the same second. If the shop is unlucky, both get a confirmation, and one of them will get an apology tomorrow. The same accident sells one seat to two passengers and one hotel room to two families.

It happens because the program looks first and acts later, and the world changes in between. This note shows the accident in a real database, measures how often it happens, and compares four ways to prevent it. Usually one of them is a single line.

## Watching it happen

These are two connections to PostgreSQL, `A` for Alice and `B` for Bob. The program reads the stock, sees that there is a copy, and writes the new stock that it has calculated.

<!-- run: postgres -->
```sql
UPDATE products SET stock = 1 WHERE product_id = 20;
```
```text
UPDATE 1
```

```text
A> BEGIN;
BEGIN
B> BEGIN;
BEGIN
A> SELECT stock FROM products WHERE product_id = 20;
 stock
-------
     1
(1 row)
B> SELECT stock FROM products WHERE product_id = 20;
 stock
-------
     1
(1 row)
A> UPDATE products SET stock = 0 WHERE product_id = 20;
UPDATE 1
B> UPDATE products SET stock = 0 WHERE product_id = 20;
(B waits)
A> COMMIT;
COMMIT
(B goes on)
UPDATE 1
B> COMMIT;
COMMIT
A> SELECT stock FROM products WHERE product_id = 20;
 stock
-------
     0
(1 row)
```

Bob's `UPDATE` had to wait until Alice had committed, but then it went through. Both programs have seen a successful `UPDATE 1`, both send a confirmation, and the stock is 0. Nothing in the table shows that anything went wrong. This is called a **lost update**: Bob has overwritten Alice's change without knowing about it.

![Alice and Bob both read a stock of 1. Alice writes 0 and commits, Bob waits for her lock and then writes 0 as well](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/07_concurrency_control/04_double_booking_problem_race.svg)

Both programs used transactions, and it did not help. A transaction makes sure that all of its changes arrive or none, and that nobody sees them half done. It does not promise that what you read a moment ago is still true when you write. PostgreSQL works at the isolation level READ COMMITTED unless you ask for more, and there every statement sees the newest committed data. The number in the program's memory gets no such update.

## How often does it happen?

Between reading and writing there is a gap of $w$ seconds. Suppose that customers for this book arrive independently at a rate of $\lambda$ per second. Then the chance that somebody else reads the old number during the gap is

$$
P=1-e^{-\lambda w} .
$$

On a normal day two customers per minute buy the book, $\lambda=1/30$, and the program needs 50 ms between the two statements. That gives $1-e^{-0.05/30}=0.0017$, or about five accidents among 2,880 orders a day. No test with a single user will ever find this. On the day of a new release 20 customers per second want the book, and the chance is $1-e^{-1}=0.63$. If the program asks for the payment inside the gap and the customer needs a minute to find the credit card, two customers per minute are enough for $1-e^{-2}=0.86$.

![Probability that another customer reads the old stock, against the length of the gap, for one customer in 30 seconds, one per second and 20 per second](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/07_concurrency_control/04_double_booking_problem_gap.svg)

The gap can be made shorter, but not zero, and the number of customers is hopefully growing. So we need a rule that holds however unlucky the timing is.

## One statement

The simplest cure is to have no gap. Let the database do the looking and the acting in one statement:

```sql
UPDATE products SET stock = 1 WHERE product_id = 20;
```

```text
A> BEGIN;
BEGIN
B> BEGIN;
BEGIN
A> UPDATE products SET stock = stock - 1 WHERE product_id = 20 AND stock >= 1;
UPDATE 1
B> UPDATE products SET stock = stock - 1 WHERE product_id = 20 AND stock >= 1;
(B waits)
A> COMMIT;
COMMIT
(B goes on)
UPDATE 0
B> ROLLBACK;
ROLLBACK
```

An `UPDATE` locks the row that it changes, so Bob has to wait again. When Alice commits, PostgreSQL does not continue with the row that Bob's statement had found at first. It fetches the new version and checks the `WHERE` condition once more. Now `stock >= 1` is false, and the answer is `UPDATE 0`.

That zero is the message "sold out", and the program has to read it. In Python it is `cursor.rowcount`, in Java the return value of `executeUpdate`. A program that ignores the number and sends the confirmation anyway has gained nothing. The order itself is inserted in the same transaction, after the check, so that a sold copy and its order appear together or not at all.

`stock = stock - 1` without the condition would be stopped too, but only because our table says `CHECK (stock >= 0)`:

```sql
UPDATE products SET stock = stock - 1 WHERE product_id = 20;
```
```text
ERROR:  new row for relation "products" violates check constraint "products_stock_check"
DETAIL:  Failing row contains (20, SQL Practice, 2500, -1).
```

Keep such a constraint in any case. It protects against programs that nobody has written yet. But note what it cannot do: the accident at the beginning wrote a perfectly legal 0.

## Lock first, then think

Sometimes the decision does not fit into a `WHERE` condition. Perhaps the price depends on what the customer has bought before, or five books of a parcel must all be there. Then tell the database at the moment of reading that you intend to write:

```sql
UPDATE products SET stock = 1 WHERE product_id = 20;
```

```text
A> BEGIN;
BEGIN
B> BEGIN;
BEGIN
A> SELECT stock FROM products WHERE product_id = 20 FOR UPDATE;
 stock
-------
     1
(1 row)
B> SELECT stock FROM products WHERE product_id = 20 FOR UPDATE;
(B waits)
A> UPDATE products SET stock = 0 WHERE product_id = 20;
UPDATE 1
A> COMMIT;
COMMIT
(B goes on)
 stock
-------
     0
(1 row)
B> ROLLBACK;
ROLLBACK
```

`FOR UPDATE` locks the row as an `UPDATE` would. Bob's `SELECT` waits, and when it answers, it shows the stock *after* Alice's purchase. In PostgreSQL and MySQL an ordinary `SELECT` without `FOR UPDATE` does not wait, so the shop window keeps working. For the same reason the lock only helps if *every* program that sells books asks for it.

The price is the waiting. While Alice's transaction is open, nobody else can buy this book. So do everything slow before the lock or after it, and never wait for a human being or another company's server while holding one. If several rows are needed, lock them in a fixed order, for example by `product_id`. Otherwise two customers with the same two books in their baskets can block each other for good, which is the subject of the note on [deadlocks](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/02_deadlocks.md).

## Write only if nothing has changed

The third way does not lock while thinking. Each row carries a version number, and whoever writes must name the version that the decision was based on:

```sql
ALTER TABLE products ADD COLUMN version INTEGER NOT NULL DEFAULT 0;
UPDATE products SET stock = 1 WHERE product_id = 20;
```

```text
A> SELECT stock, version FROM products WHERE product_id = 20;
 stock | version
-------+---------
     1 |       0
(1 row)
B> SELECT stock, version FROM products WHERE product_id = 20;
 stock | version
-------+---------
     1 |       0
(1 row)
A> UPDATE products SET stock = 0, version = 1 WHERE product_id = 20 AND version = 0;
UPDATE 1
B> UPDATE products SET stock = 0, version = 1 WHERE product_id = 20 AND version = 0;
UPDATE 0
B> SELECT stock, version FROM products WHERE product_id = 20;
 stock | version
-------+---------
     0 |       1
(1 row)
```

Bob's `UPDATE 0` means "somebody was faster". He reads again, sees the stock of 0 and learns that the book is gone. If there were copies left, he would try again with version 1. This is **optimistic** locking: one hopes that nothing happens and checks at the end. It needs no open transaction between reading and writing, so it is the natural choice when a person edits a form for ten minutes. If many customers want the same row, most attempts fail and are repeated, as we shall see.

## A room that is not in the table yet

The shop also rents out its reading room for evenings. A booking is a new row, and here the trap is deeper. Alice and Bob both want the room on 14 March, she from 18 to 20 o'clock and he from 19 to 21.

```sql
CREATE TABLE room_bookings (
    room_id     INTEGER NOT NULL,
    during      TSRANGE NOT NULL,
    customer_id INTEGER NOT NULL REFERENCES customers (customer_id)
);
```

```text
A> BEGIN;
BEGIN
B> BEGIN;
BEGIN
A> SELECT * FROM room_bookings WHERE room_id = 1 AND during && '[2026-03-14 18:00, 2026-03-14 20:00)' FOR UPDATE;
 room_id | during | customer_id
---------+--------+-------------
(0 rows)
B> SELECT * FROM room_bookings WHERE room_id = 1 AND during && '[2026-03-14 19:00, 2026-03-14 21:00)' FOR UPDATE;
 room_id | during | customer_id
---------+--------+-------------
(0 rows)
A> INSERT INTO room_bookings VALUES (1, '[2026-03-14 18:00, 2026-03-14 20:00)', 1);
INSERT 0 1
B> INSERT INTO room_bookings VALUES (1, '[2026-03-14 19:00, 2026-03-14 21:00)', 2);
INSERT 0 1
A> COMMIT;
COMMIT
B> COMMIT;
COMMIT
```

Nobody waited. `FOR UPDATE` locks the rows that it finds, and it found none. An absence cannot be locked this way.

What helps is a constraint, because the database checks it against rows that other transactions are just inserting. For periods PostgreSQL has the exclusion constraint. This one says that no two rows may have the same room (`=`) and overlapping times (`&&`):

```sql
TRUNCATE room_bookings;
CREATE EXTENSION btree_gist;
ALTER TABLE room_bookings
    ADD CONSTRAINT one_group_at_a_time EXCLUDE USING gist (room_id WITH =, during WITH &&);
```

```text
A> BEGIN;
BEGIN
B> BEGIN;
BEGIN
A> INSERT INTO room_bookings VALUES (1, '[2026-03-14 18:00, 2026-03-14 20:00)', 1);
INSERT 0 1
B> INSERT INTO room_bookings VALUES (1, '[2026-03-14 19:00, 2026-03-14 21:00)', 2);
(B waits)
A> COMMIT;
COMMIT
(B goes on)
ERROR:  conflicting key value violates exclusion constraint "one_group_at_a_time"
DETAIL:  Key (room_id, during)=(1, ["2026-03-14 19:00:00","2026-03-14 21:00:00")) conflicts with existing key (room_id, during)=(1, ["2026-03-14 18:00:00","2026-03-14 20:00:00")).
B> ROLLBACK;
ROLLBACK
```

Bob waits because the database does not know yet whether Alice's row will stay. If she had rolled back, his booking would have gone through.

Few other databases can compare periods. But if the room is rented by the hour, or a seat belongs to one flight, an ordinary unique constraint does the same everywhere: one row per hour, and `UNIQUE (room_id, starts_at)`. A cancelled booking has to make room for a new one. In PostgreSQL, SQLite and SQL Server a unique index with a condition such as `WHERE status = 'confirmed'` allows for that; elsewhere move the cancelled bookings to another table.

## Leave it to the isolation level

At the level SERIALIZABLE the database promises that the result is the same as if the transactions had run one after the other. The program of the beginning then becomes correct without any lock in the code:

```sql
UPDATE products SET stock = 1 WHERE product_id = 20;
```

```text
A> BEGIN ISOLATION LEVEL SERIALIZABLE;
BEGIN
B> BEGIN ISOLATION LEVEL SERIALIZABLE;
BEGIN
A> SELECT stock FROM products WHERE product_id = 20;
 stock
-------
     1
(1 row)
B> SELECT stock FROM products WHERE product_id = 20;
 stock
-------
     1
(1 row)
A> UPDATE products SET stock = 0 WHERE product_id = 20;
UPDATE 1
B> UPDATE products SET stock = 0 WHERE product_id = 20;
(B waits)
A> COMMIT;
COMMIT
(B goes on)
ERROR:  could not serialize access due to concurrent update
B> ROLLBACK;
ROLLBACK
```

The promise is kept by refusing. Bob's program gets an error with the code 40001 and must start the whole transaction again, from the reading on. So every transaction needs a loop around it, and all transactions that touch the stock have to run at this level. What the levels promise, and how databases differ, is explained in the note on [isolation levels](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/05_serializable_vs_repeatable_read.md).

## Two hundred customers, one hundred copies

How do the methods compare when it gets crowded? The program [`double_booking.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/07_concurrency_control/double_booking.py) lets 200 customers buy at the same time through 20 connections. There are 100 copies, and the program needs 5 ms for its own work between reading and writing.

<!-- run: postgres varies: number -->
```console
$ python -m double_booking
method            confirmed  stock left  attempts  seconds
read_then_write         200          89       200     0.07
one_statement           100           0       200     0.07
lock_first              100           0       200     0.60
compare_version         100           0      2093     0.57
serializable            100           0      1978     0.67
```

The first line is the program from the beginning. It has confirmed all 200 orders for 100 copies, and it still believes that most of the copies are there, because up to twenty customers at a time read the same number and wrote the same result.

The other four sell exactly 100 copies, at different prices. With one statement the row is locked only for an instant, and the 5 ms of work happen before that, side by side. `lock_first` puts the work inside the lock, so the purchases queue up, and 100 of them take at least $100\cdot5\text{ ms}=0.5$ s. The last two have no queue. But of up to twenty customers who start from the same number only one succeeds, and the others have worked their 5 ms for nothing. So again one copy is sold every 5 ms, as in the queue, with ten times as many attempts.

This is the worst case, one row that everybody wants. With 500 books and customers who want different ones, conflicts are rare, and the four methods take about the same time.

![Sold copies and attempts of the five methods: only the first sells more than there is, and the last two need about 2,000 attempts for 200 customers](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/07_concurrency_control/04_double_booking_problem_methods.svg)

## The same shop on MySQL

MySQL starts transactions at the level REPEATABLE READ, which sounds safer than PostgreSQL's default. For this problem it is not:

<!-- run: mysql -->
```sql
UPDATE products SET stock = 1 WHERE product_id = 20;
```

```text
A> START TRANSACTION;
Query OK, 0 rows affected
B> START TRANSACTION;
Query OK, 0 rows affected
A> SELECT stock FROM products WHERE product_id = 20;
+-------+
| stock |
+-------+
|     1 |
+-------+
1 row in set
B> SELECT stock FROM products WHERE product_id = 20;
+-------+
| stock |
+-------+
|     1 |
+-------+
1 row in set
A> UPDATE products SET stock = 0 WHERE product_id = 20;
Query OK, 1 row affected
Rows matched: 1  Changed: 1  Warnings: 0
B> UPDATE products SET stock = 0 WHERE product_id = 20;
(B waits)
A> COMMIT;
Query OK, 0 rows affected
(B goes on)
Query OK, 0 rows affected
Rows matched: 1  Changed: 0  Warnings: 0
B> SELECT stock FROM products WHERE product_id = 20;
+-------+
| stock |
+-------+
|     1 |
+-------+
1 row in set
B> COMMIT;
Query OK, 0 rows affected
```

There is no error. Bob's `SELECT` even goes on showing 1 after his own `UPDATE`, since the row already contained the 0 that he wanted to write. MySQL reports `Changed: 0`, and his snapshot still holds the old value. In PostgreSQL the same steps at REPEATABLE READ end with "could not serialize access due to concurrent update".

The cures are the same as before. The single statement with `stock >= 1` and `SELECT ... FOR UPDATE` work in MySQL as they do in PostgreSQL. SQLite allows only one writer at a time in the whole database. There `BEGIN IMMEDIATE` makes a transaction take that place before it reads, and a second one waits as long as its timeout allows. In SQL Server a reader announces its intention with the hint `WITH (UPDLOCK)` after the table name, which was not run for this note.

## When paying takes ten minutes

A customer who has put the last copy into the basket needs time to pay. A lock is the wrong tool for this, because it lives only as long as the transaction and stops everybody else. What the customer needs is a reservation, and that is a row like any other:

<!-- run: postgres varies: time -->
```sql
CREATE TABLE reservations (
    reservation_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    product_id     INTEGER NOT NULL REFERENCES products (product_id),
    customer_id    INTEGER NOT NULL REFERENCES customers (customer_id),
    expires_at     TIMESTAMPTZ NOT NULL
);

BEGIN;
UPDATE products SET stock = stock - 1 WHERE product_id = 10 AND stock >= 1;
INSERT INTO reservations (product_id, customer_id, expires_at)
    VALUES (10, 1, now() + interval '10 minutes') RETURNING reservation_id, expires_at;
COMMIT;
```
```text
CREATE TABLE
BEGIN
UPDATE 1
 reservation_id |          expires_at
----------------+-------------------------------
              1 | 2026-12-29 10:15:07.226928+00
(1 row)

INSERT 0 1
COMMIT
```

When the payment arrives, the program turns the reservation into an order, but only if it is still there:

```sql
DELETE FROM reservations WHERE reservation_id = 1 AND expires_at > now() RETURNING product_id, customer_id;
```
```text
 product_id | customer_id
------------+-------------
         10 |           1
(1 row)

DELETE 1
```

One row means that the copy is Alice's, and the order is inserted in the same transaction. No row means that she was too late and gets her money back. A small job runs every minute and returns the copies of expired reservations to the stock:

```sql
WITH expired AS (
    DELETE FROM reservations WHERE expires_at <= now() RETURNING product_id
)
UPDATE products SET stock = stock + returned.copies
FROM (SELECT product_id, count(*) AS copies FROM expired GROUP BY product_id) AS returned
WHERE products.product_id = returned.product_id;
```
```text
UPDATE 0
```

The payment and the cleaning job cannot both get the same reservation, since only one `DELETE` can remove a row. It is the first cure again, one statement that looks and acts.

A related accident has a single customer. Alice presses "buy" twice, or her phone repeats a request that got no answer. No stock check can notice that, because both orders are valid. Let the page create a random number when it is loaded, send it along with the order, and store it in a column with a `UNIQUE` constraint. The second request then fails, and the program shows the order that already exists.

## Which one?

Start with the single statement. It is the shortest, the fastest, and hard to get wrong. If the thing being sold is a row that does not exist yet, use a constraint, because nothing else in this list protects an absence except SERIALIZABLE. If the decision needs several steps in the program, lock first and keep the transaction short. If a human being thinks between reading and writing, compare versions. SERIALIZABLE is the choice when the rules are so entangled that you cannot say which row to lock, provided that every transaction can be repeated.

All of this protects one database. If the stock is in one system and the payment in another, no lock covers both, and the reservation with its expiry date is the part of this note that still works.

## Questions

<details>
<summary>1. A colleague moves the check into the application: a lock in the Python program makes sure that only one thread at a time sells a book. Is the shop safe?</summary>

Only as long as there is a single process that sells books. With a second server, or a script that corrects the stock at night, the lock in one program's memory means nothing to the other. The database is the only place that all of them pass through.

</details>

<details>
<summary>2. An order contains 2 copies of product 10 and 1 copy of product 20. How do you sell it with single statements?</summary>

One `UPDATE` per product in one transaction, `stock = stock - 2 ... AND stock >= 2` for the first and `stock = stock - 1 ... AND stock >= 1` for the second. If either answers with 0 rows, roll back, and the copies of the other product return to the shelf. Go through the products in the order of their numbers in every order. Otherwise a customer with 10 and 20 and another with 20 and 10 can wait for each other.

</details>

<details>
<summary>3. The table of the experiment shows 0.07 s for one statement and 0.6 s for locking first. What would they be with 50 ms of work instead of 5 ms?</summary>

With the lock, the 100 purchases follow each other, so at least $100\cdot0.05=5$ s. With one statement the work is done by 20 connections side by side before any lock is taken. The 200 customers are ten rounds of 50 ms, about 0.5 s. The difference between the two is not the lock itself but what happens while it is held.

</details>

<details>
<summary>4. Why does comparing the stock itself, <code>UPDATE ... SET stock = 4 WHERE product_id = 20 AND stock = 5</code>, work here without a version column, and when would it fail?</summary>

If the stock is still 5, writing 4 is right, no matter what has happened in between. For a counter that is enough. It fails if the same value can return with a different meaning. Suppose that the decision also depended on the price, and somebody changed the price while one copy was sold and another returned. The stock is 5 again, and the condition notices nothing. A version number only ever goes up, so it notices every change of the row.

</details>
