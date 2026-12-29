# Atomicity: All of It or Nothing

At two minutes past eleven the shop installs a new version of its program. The old process is asked to stop, takes too long, and is killed. At that instant it was selling a book to Bob. What is in the database now?

That depends on where it was. The program [`interrupted_checkout.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/04_acid_properties_and_transactions/interrupted_checkout.py) tries out every possibility. It makes the purchase in a process of its own, kills this process after a given step with a signal that it cannot catch, and counts what is left. First each statement stands alone, then the same statements stand between `BEGIN` and `COMMIT`:

<!-- run: postgres -->
```console
$ python -m interrupted_checkout
no transaction           stock  orders   items
  after nothing              5       0       0
  after taking the copy      4       0       0  <- half a purchase
  after writing the order    4       1       0  <- half a purchase
  after writing the item     4       1       1
one transaction          stock  orders   items
  after nothing              5       0       0
  after BEGIN                5       0       0
  after taking the copy      5       0       0
  after writing the order    5       0       0
  after writing the item     5       0       0
  after COMMIT               4       1       1
```

Without a transaction, two of the four places to die leave half a purchase behind. With a transaction there are six places, and none of them does. Up to the `COMMIT` nothing has happened, after it everything has. This is **atomicity**, from the Greek word for indivisible: whoever looks at the database from outside never finds a transaction in pieces.

Nobody had to clean up. The server noticed that the connection was gone and rolled back what was open. If the server itself dies, it does the same at its next start, which the note on [crash recovery](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/07_crash_recovery_in_databases.md) shows in detail.

Is it worth the trouble for a few milliseconds? Suppose the shop sells 2 books per second, and 15 ms pass between the first statement and the last. Then at any moment $2\cdot0.015=0.03$ purchases are under way on average, and that is also the average number of halves per kill. With five new versions a day this makes 0.15 halves a day and 55 a year, one a week. It is too rare to be found in a test and too frequent to be ignored. If the program also waits 1.5 seconds for the payment company between the statements, three purchases are always under way, and every new version breaks three of them.

## An error is not a rollback

A crash ends the transaction. An error does not, at least not everywhere. Here the program picks an order number that is already taken, does not look at the error, and goes on to the commit:

```text
A> BEGIN;
BEGIN
A> UPDATE products SET stock = stock - 1 WHERE product_id = 10;
UPDATE 1
A> INSERT INTO orders VALUES (103, 2, '2025-01-13');
ERROR:  duplicate key value violates unique constraint "orders_pkey"
DETAIL:  Key (order_id)=(103) already exists.
A> SELECT stock FROM products WHERE product_id = 10;
ERROR:  current transaction is aborted, commands ignored until end of transaction block
A> COMMIT;
ROLLBACK
A> SELECT stock FROM products WHERE product_id = 10;
 stock
-------
     5
(1 row)
```

After an error PostgreSQL refuses everything until the end of the transaction, and it answers the `COMMIT` with the word `ROLLBACK`. The stock is 5 again. The same statements in MySQL:

<!-- run: mysql -->
```text
A> START TRANSACTION;
Query OK, 0 rows affected
A> UPDATE products SET stock = stock - 1 WHERE product_id = 10;
Query OK, 1 row affected
Rows matched: 1  Changed: 1  Warnings: 0
A> INSERT INTO orders VALUES (103, 2, '2025-01-13', 'open');
ERROR 1062 (23000): Duplicate entry '103' for key 'orders.PRIMARY'
A> COMMIT;
Query OK, 0 rows affected
A> SELECT stock FROM products WHERE product_id = 10;
+-------+
| stock |
+-------+
|     4 |
+-------+
1 row in set
```

MySQL has undone the statement that failed, and only that. The transaction was still open, the program said `COMMIT`, and so the stock is 4 without an order. SQLite behaves in the same way. Neither of them is wrong: a transaction is what the program declares it to be, and here the program has declared that a purchase without an order is fine. The rule for every database is therefore that after any error the program sends `ROLLBACK`. Driver functions such as `with db.transaction()` do it, as long as you do not catch the exception inside the block.

A `WHERE` condition that finds nothing is not even an error. The [introduction](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/01_transactions_intro.md#the-program-decides-not-the-database) shows how the program must look at the number of changed rows and raise its own exception.

If one step is optional, for example a voucher that may have expired, set a **savepoint** in front of it. `ROLLBACK TO SAVEPOINT` takes back only what came after it, and in PostgreSQL it also ends the state in which everything is refused. The syntax is in the note on [transaction control](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/05_transaction_control_language_tcl.md).

## A single statement is atomic too

An `UPDATE` may change many rows and fail at the last one. The first two products can spare 5 copies, the third has none:

<!-- run: postgres -->
```sql
UPDATE products SET stock = stock - 5;
SELECT product_id, stock FROM products ORDER BY product_id;
```
```text
ERROR:  new row for relation "products" violates check constraint "products_stock_check"
DETAIL:  Failing row contains (30, History of Computing, 1800, -5).
 product_id | stock
------------+-------
         10 |     5
         20 |     8
         30 |     0
(3 rows)
```

Nothing has changed, although no `BEGIN` was involved. Not every storage engine can do this. MyISAM, which was the default of MySQL before InnoDB and still exists, has neither transactions nor an undo:

<!-- run: mysql -->
```sql
CREATE TABLE old_shelf (product_id INTEGER PRIMARY KEY, stock INTEGER CHECK (stock >= 0)) ENGINE = MyISAM;
INSERT INTO old_shelf VALUES (10, 5), (20, 8), (30, 0);
UPDATE old_shelf SET stock = stock - 5;
SELECT * FROM old_shelf;
```
```text
Query OK, 0 rows affected

Query OK, 3 rows affected
Records: 3  Duplicates: 0  Warnings: 0

ERROR 3819 (HY000): Check constraint 'old_shelf_chk_1' is violated.

+------------+-------+
| product_id | stock |
+------------+-------+
|         10 |     0 |
|         20 |     3 |
|         30 |     0 |
+------------+-------+
3 rows in set
```

The statement has failed, and two of the three rows are changed all the same. If you inherit an old MySQL database, look for such tables.

## Where the old values wait

To take something back, the database must still have it. There are two ways to keep it. PostgreSQL never overwrites a row. An `UPDATE` writes a new version next to the old one, and both carry the numbers of the transactions that wrote them (`xmin`) and replaced them (`xmax`). `ctid` is the place, page and position in the page:

<!-- run: postgres varies: /\b\d{3}\b/ -->
```sql
BEGIN;
UPDATE products SET stock = stock - 1 WHERE product_id = 20;
SELECT ctid, xmin, xmax, stock FROM products WHERE product_id = 20;
SELECT pg_current_xact_id() AS me \gset
ROLLBACK;
SELECT ctid, xmin, xmax, stock FROM products WHERE product_id = 20;
SELECT pg_xact_status(:'me');
```
```text
BEGIN
UPDATE 1
  ctid  | xmin | xmax | stock
--------+------+------+-------
 (0,23) |  788 |    0 |     7
(1 row)

ROLLBACK
 ctid  | xmin | xmax | stock
-------+------+------+-------
 (0,2) |  758 |  788 |     8
(1 row)

 pg_xact_status
----------------
 aborted
(1 row)
```

The old version still lies at its place. The rollback has not touched either of them. It has only noted that the transaction is `aborted`, and whoever finds a mark of this transaction on a row looks up that note and ignores the mark.

InnoDB, the engine of MySQL, does the opposite. It changes the row in its place and writes the old value into an **undo log**. A rollback reads this log backwards and changes everything back. SQLite puts copies of the old pages into a journal file. The difference can be measured. [`rollback_cost.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/04_acid_properties_and_transactions/rollback_cost.py) changes up to 500,000 rows and rolls back, first in PostgreSQL:

<!-- run: postgres varies: number -->
```console
$ python -m rollback_cost
rows changed      UPDATE    ROLLBACK
       1,000     0.004 s    0.0000 s
      10,000     0.034 s    0.0001 s
      50,000     0.184 s    0.0001 s
     100,000     0.393 s    0.0001 s
     200,000     0.758 s    0.0001 s
     500,000     1.989 s    0.0001 s
```

And in MySQL:

<!-- run: mysql varies: number -->
```console
$ python -m rollback_cost
rows changed      UPDATE    ROLLBACK
       1,000     0.006 s    0.0050 s
      10,000     0.056 s    0.0410 s
      50,000     0.273 s    0.2090 s
     100,000     0.534 s    0.3780 s
     200,000     1.121 s    0.7620 s
     500,000     2.653 s    1.8120 s
```

![Time of UPDATE and ROLLBACK against the number of changed rows. In MySQL both grow in proportion, in PostgreSQL the rollback takes less than a hundredth of a second for any number](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/04_acid_properties_and_transactions/02_atomicity_rollback.svg)

PostgreSQL forgets half a million changes in a moment, but the half million dead versions stay in the table until [vacuum](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/12_write_performance_vacuum_and_bloat.md) removes them. MySQL needs two thirds of the time again for the way back. So if a large change has been running for an hour, stopping it costs another forty minutes or more; the [manual](https://dev.mysql.com/doc/refman/9.7/en/innodb-recovery.html) warns that it can also be three or four times the hour. Killing the server does not help, because the undo log is worked through after the restart as well.

## What a rollback leaves behind

Some things are outside the transaction on purpose. The generators of automatic numbers are the best known example:

<!-- run: postgres -->
```sql
CREATE TABLE gifts (gift_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY, name TEXT);
INSERT INTO gifts (name) VALUES ('bookmark');
BEGIN;
INSERT INTO gifts (name) VALUES ('mug') RETURNING gift_id;
ROLLBACK;
INSERT INTO gifts (name) VALUES ('poster');
SELECT * FROM gifts;
```
```text
CREATE TABLE
INSERT 0 1
BEGIN
 gift_id
---------
       2
(1 row)

INSERT 0 1
ROLLBACK
INSERT 0 1
 gift_id |   name
---------+----------
       1 | bookmark
       3 | poster
(2 rows)
```

Number 2 is gone. If the generator could go back, every transaction would have to wait with its number until the one before had finished. So a gap in the numbers does not mean that a row has been lost, and if the tax office demands invoice numbers without gaps, they must come from an ordinary row that is locked and counted up in the same transaction.

Changes of the schema are part of the transaction in PostgreSQL and SQLite. In MySQL they are not, and they do something worse than staying outside:

<!-- run: mysql -->
```sql
START TRANSACTION;
UPDATE products SET stock = 100 WHERE product_id = 30;
CREATE TABLE gifts (gift_id INTEGER PRIMARY KEY, name VARCHAR(100));
ROLLBACK;
SELECT stock FROM products WHERE product_id = 30;
```
```text
Query OK, 0 rows affected

Query OK, 1 row affected
Rows matched: 1  Changed: 1  Warnings: 0

Query OK, 0 rows affected

Query OK, 0 rows affected

+-------+
| stock |
+-------+
|   100 |
+-------+
1 row in set
```

`CREATE TABLE` has [silently committed](https://dev.mysql.com/doc/refman/9.7/en/implicit-commit.html) everything before it, and nothing was left for the `ROLLBACK`.

## The mail that cannot be taken back

After the purchase Bob gets a confirmation by email. The mail server knows nothing of our transaction. Send the mail before the commit, and a crash in between leaves a mail for an order that does not exist. Send it afterwards, and a crash in between leaves an order without a mail. There is no third place for it.

But the *intention* to send a mail is just data. The **outbox** pattern writes it into a table, in the same transaction as the order. A second program goes through the table, sends each mail and then marks the row as done. The program [`notifications.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/04_acid_properties_and_transactions/notifications.py) confirms 1,000 orders in each of the three ways, and in front of every single step it crashes with a probability of 2%:

<!-- run: postgres -->
```console
$ python -m notifications
                 orders  without mail  mail without order  mail twice
mail_first          932             0                  11           0
commit_first        943            11                   0           0
outbox              932             0                   0          26
```

The number of orders is below 1,000 because some programs died before their commit, and those customers have seen an error. With the outbox no order is without a mail, and no mail is without an order. In exchange some customers get their mail twice, because the second program can crash after sending and before marking.

![The steps of the three ways with the interval in which a crash does harm: a mail without an order, an order without a mail, or a mail sent twice](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/04_acid_properties_and_transactions/02_atomicity_outbox.svg)

One dangerous interval always remains, and only its consequence can be chosen. A mail that comes twice is the least of the three evils. If the receiver is a program, for example the warehouse, it can do better. Send the order number along, and let the receiver remember which numbers it has already dealt with.

## Two databases

Vouchers are kept in a second database called `payments`, and an order that is paid with a voucher should change both or neither. **Two-phase commit** solves this with a question before the decision. In the first phase each database *prepares*: it writes everything to disk and promises that it can commit whatever may happen. If all of them have promised, the second phase tells them to commit. PostgreSQL supports this if `max_prepared_transactions` is raised from its default of 0.

<!-- run: postgres varies: /PID: \d+/ -->
```console
$ createdb payments
$ psql payments -qc "CREATE TABLE vouchers (customer_id INTEGER PRIMARY KEY, cents INTEGER NOT NULL)" \
>   -c "INSERT INTO vouchers VALUES (2, 6000)"
$ psql -qc "ALTER SYSTEM SET max_prepared_transactions = 10"
$ pg_ctl restart --silent --log server.log
$ psql payments -c "BEGIN" -c "UPDATE vouchers SET cents = cents - 2500 WHERE customer_id = 2" \
>   -c "PREPARE TRANSACTION 'order 105, voucher'"
BEGIN
UPDATE 1
PREPARE TRANSACTION
$ psql shop -c "BEGIN" -c "UPDATE products SET stock = stock - 1 WHERE product_id = 20" \
>   -c "INSERT INTO orders VALUES (105, 2, '2025-01-14')" -c "PREPARE TRANSACTION 'order 105, book'"
BEGIN
UPDATE 1
INSERT 0 1
PREPARE TRANSACTION
$ psql payments -c "COMMIT PREPARED 'order 105, voucher'"
COMMIT PREPARED
```

Now the program that directs all this dies, after it has told `payments` and before it has told `shop`. To make it worse, we also kill the database server and start it again:

```console
$ kill -9 $(head -1 $PGDATA/postmaster.pid); sleep 1
$ pg_ctl restart --silent --log server.log
pg_ctl: old server process (PID: 474) seems to be gone
starting server anyway
$ psql -c "SELECT gid, database FROM pg_prepared_xacts"
       gid       | database
-----------------+----------
 order 105, book | shop
(1 row)
$ psql -c "SET lock_timeout = '1s'" -c "UPDATE products SET stock = stock - 1 WHERE product_id = 20"
SET
ERROR:  canceling statement due to lock timeout
CONTEXT:  while updating tuple (0,2) in relation "products"
```

The promise has survived the crash. But so have the locks. Nobody can buy *SQL Practice* until someone decides, and the database `shop` must not decide by itself, because it does not know that `payments` has already committed. This is the price of two-phase commit. If the directing program disappears at the wrong moment, everybody waits for it.

```console
$ psql -c "COMMIT PREPARED 'order 105, book'"
COMMIT PREPARED
$ psql -Atc "SELECT stock FROM products WHERE product_id = 20"
7
$ pg_ctl stop --silent
```

The directing program therefore has to write its decision to disk before it announces it, so that it can finish the work after a restart. The [PostgreSQL manual](https://www.postgresql.org/docs/18/sql-prepare-transaction.html) advises against using this unless you are writing such a program. In a shop the usual answer is the outbox again. The order is committed as "waiting for payment", a message asks `payments` for the money, and if it refuses, the order is canceled. Canceling is a new business step that everybody can see, not a rollback, and for some time the order existed without its payment. This chain of steps and counter-steps is called a **saga**.

## Questions

<details>
<summary>1. The deployment script now waits until the old process has finished its current request before it kills it. Can the shop do without transactions?</summary>

No. A friendly stop removes one cause of death. The machine can still lose power, the operating system can kill the process because memory is short, the network can break, and the third statement can simply fail. The transaction covers all of these at once, including those that nobody has thought of.

</details>

<details>
<summary>2. In the experiment with the outbox, about how many mails should be sent twice, if every step fails with a probability of 2%?</summary>

A mail is sent twice if the crash comes after sending and before the end of the commit. That leaves two steps, the `UPDATE` and the `COMMIT`, so the probability is about 2 times 0.02, or 4%. For some 930 orders that would be 37. The run shows fewer, which is within the usual spread of such a random experiment.

</details>

<details>
<summary>3. A colleague deletes 40 million rows from a MySQL table in one transaction, gets nervous after 50 minutes and presses Ctrl-C. What will he see, and how should he have done it?</summary>

The statement stops, and InnoDB begins to bring the deleted rows back from the undo log. By the ratio measured above that takes at least half an hour, during which the rows stay locked. A deletion does not have to be atomic if the rows are independent of each other. In portions of some 10,000 rows, each with its own commit, he could have stopped at any moment and continued the next day.

</details>

<details>
<summary>4. A transaction updates the stock, then calls the payment company over the network, then inserts the order. The call has succeeded, the insert fails. What does the rollback achieve?</summary>

It restores the stock, and Bob has paid for nothing. The payment is outside the database and must be canceled with a call of its own, which can fail as well. It is better to commit an order with the status "waiting for payment" first and to use its number for the call. Then a trace of the attempt exists whatever happens, and a job that runs later can ask the payment company what became of it.

</details>
