# TCL: BEGIN, COMMIT, ROLLBACK, and SAVEPOINT

A parcel arrives with a delivery note of four lines: 3 copies of book 10, 4 copies of book 20, 2 copies of a book with the number 99, and 6 copies of book 30. A script stores the lines one after the other. There is no book 99, so at the third line it stops with an error.

What now? If you correct the number and start the script again, the first two lines are stored twice. If you do not, the fourth is missing. The trouble is not the wrong number. It is that nobody can say how far the script has come.

The answer is to declare the four lines *one* step, which happens completely or not at all. Such a step is a **transaction**. This note shows the few statements that control it, `BEGIN`, `COMMIT`, `ROLLBACK` and `SAVEPOINT`, together called the **transaction control language**. What a transaction promises, and what it does not, is the subject of the [next chapter](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/01_transactions_intro.md).

## All or nothing

Between `BEGIN` and `COMMIT` everything is provisional. The connection sees its own changes, and nobody else does. `COMMIT` makes them valid all at once, `ROLLBACK` drops them:

<!-- run: postgres -->
```sql
CREATE TABLE parcels (
    line       INTEGER PRIMARY KEY,
    product_id INTEGER NOT NULL REFERENCES products (product_id),
    copies     INTEGER NOT NULL CHECK (copies > 0)
);

BEGIN;
INSERT INTO parcels VALUES (1, 10, 3);
INSERT INTO parcels VALUES (2, 20, 4);
SELECT count(*) FROM parcels;
ROLLBACK;
SELECT count(*) FROM parcels;
```
```text
CREATE TABLE
BEGIN
INSERT 0 1
INSERT 0 1
 count
-------
     2
(1 row)

ROLLBACK
 count
-------
     0
(1 row)
```

`BEGIN` may also be written `START TRANSACTION`; MySQL and PostgreSQL know both. There is no undo after a `COMMIT`, and a `ROLLBACK` takes back only this transaction, not the work that others have committed meanwhile.

Without `BEGIN`, every statement is a small transaction of its own and is committed at once. This mode is called **autocommit**. That is why the script at the beginning left two lines behind. Watch out in programs: many [database drivers](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/01_transactions_intro.md#where-a-transaction-begins) start a transaction by themselves, and then the work is lost if the `COMMIT` is missing.

## When one line fails

With one transaction for the whole parcel the wrong line brings everything down. After an error PostgreSQL even refuses to do anything else until the transaction ends. This is what you want for a purchase. For a delivery note you might prefer to store the good lines, put the bad one aside, and call the supplier. For that there is the **savepoint**, a mark inside the transaction to which you can return:

```sql
BEGIN;
INSERT INTO parcels VALUES (1, 10, 3);
INSERT INTO parcels VALUES (2, 20, 4);
SAVEPOINT before_line_3;
INSERT INTO parcels VALUES (3, 99, 2);
INSERT INTO parcels VALUES (4, 30, 6);
ROLLBACK TO SAVEPOINT before_line_3;
INSERT INTO parcels VALUES (4, 30, 6);
COMMIT;
SELECT * FROM parcels;
```
```text
BEGIN
INSERT 0 1
INSERT 0 1
SAVEPOINT
ERROR:  insert or update on table "parcels" violates foreign key constraint "parcels_product_id_fkey"
DETAIL:  Key (product_id)=(99) is not present in table "products".
ERROR:  current transaction is aborted, commands ignored until end of transaction block
ROLLBACK
INSERT 0 1
COMMIT
 line | product_id | copies
------+------------+--------
    1 |         10 |      3
    2 |         20 |      4
    4 |         30 |      6
(3 rows)
```

The first attempt at line 4 was refused, although there is nothing wrong with it: the transaction was in the failed state. `ROLLBACK TO` took back everything after the mark, and with it the failure. Lines 1 and 2 were before the mark and stayed. Then line 4 went through.

![The rows of the table after each statement. Lines 1 and 2 are stored, line 3 fails and line 4 is refused, the return to the savepoint leaves lines 1 and 2, and line 4 is added before the commit](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/03_sql/05_transaction_control_language_tcl_savepoint.svg)

A savepoint is a place to go back to, not a small commit. Nothing is safe until the outer `COMMIT`. If the program ends before it, lines 1 and 2 are gone as well. `RELEASE SAVEPOINT` removes a mark that is no longer needed, and the work after it stays part of the transaction.

MySQL and SQLite have the same statements. There an error undoes only the statement that failed, and the transaction can go on without a savepoint. That is convenient here and [dangerous elsewhere](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/02_atomicity.md#an-error-is-not-a-rollback), because a program that overlooks the error commits a part. A savepoint is still useful in them for taking back *several* statements.

## A transaction in a transaction

A function in your program begins a transaction, calls a helper function, and the helper begins a transaction too. The helper commits, and later something goes wrong outside and the program rolls back. Here is that story, one statement after the other, first in PostgreSQL:

```sql
BEGIN;
UPDATE products SET stock = 100 WHERE product_id = 10;
BEGIN;
UPDATE products SET stock = 100 WHERE product_id = 20;
COMMIT;
UPDATE products SET stock = 100 WHERE product_id = 30;
ROLLBACK;
SELECT product_id, stock FROM products ORDER BY product_id;
```
```text
BEGIN
UPDATE 1
WARNING:  there is already a transaction in progress
BEGIN
UPDATE 1
COMMIT
UPDATE 1
WARNING:  there is no transaction in progress
ROLLBACK
 product_id | stock
------------+-------
         10 |   100
         20 |   100
         30 |   100
(3 rows)
```

The program has said `ROLLBACK`, and all three changes are there. Transactions cannot be nested in SQL. The second `BEGIN` did nothing except give a warning, the `COMMIT` of the helper ended the only transaction there was, and the third `UPDATE` ran in autocommit. The final `ROLLBACK` had nothing to do. MySQL answers without a warning, and it even commits earlier:

<!-- run: mysql -->
```sql
START TRANSACTION;
UPDATE products SET stock = 100 WHERE product_id = 10;
START TRANSACTION;
UPDATE products SET stock = 100 WHERE product_id = 20;
ROLLBACK;
SELECT product_id, stock FROM products ORDER BY product_id;
```
```text
Query OK, 0 rows affected

Query OK, 1 row affected
Rows matched: 1  Changed: 1  Warnings: 0

Query OK, 0 rows affected

Query OK, 1 row affected
Rows matched: 1  Changed: 1  Warnings: 0

Query OK, 0 rows affected

+------------+-------+
| product_id | stock |
+------------+-------+
|         10 |   100 |
|         20 |     8 |
|         30 |     0 |
+------------+-------+
3 rows in set
```

The second `START TRANSACTION` has [committed the first change](https://dev.mysql.com/doc/refman/9.7/en/implicit-commit.html). Creating or altering a table does the [same](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/02_data_definition_language_ddl.md#can-it-be-taken-back). SQLite is the strictest of the three:

<!-- run: sqlite -->
```sql
BEGIN;
UPDATE products SET stock = 100 WHERE product_id = 10;
BEGIN;
ROLLBACK;
SELECT product_id, stock FROM products ORDER BY product_id;
```
```text
Error: cannot start a transaction within a transaction
╭────────────┬───────╮
│ product_id │ stock │
╞════════════╪═══════╡
│         10 │     5 │
│         20 │     8 │
│         30 │     0 │
╰────────────┴───────╯
```

So agree on one place in the program that begins and ends the transaction, usually the function that handles the whole request, and let the helpers only do their work. Some drivers make nesting possible by turning an inner transaction into a savepoint. In psycopg, `with db.transaction()` inside another one does this. Then an error in the helper takes back the helper's work only, and the outer block still decides about everything.

## What a savepoint costs

A real delivery note may have 10,000 lines, 20 of them with a wrong number. The program [`import_lines.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/03_sql/import_lines.py) stores the good ones in three ways: with a transaction for each line, with a single transaction and a savepoint for each line, and by first loading all lines into a temporary table and then copying those whose book exists with a single `INSERT ... SELECT`.

<!-- run: postgres varies: /\d+\.\d\d/ -->
```console
$ python -m import_lines
method                    stored  transaction numbers  seconds
transaction_per_line       9,980               10,000    10.54
savepoint_per_line         9,980               10,001     7.19
check_with_a_query         9,980                    1     0.15
```

All three store the same 9,980 lines. A transaction per line waits 9,980 times until the disk has everything, and if the program dies in the middle, the parcel is half there. Savepoints avoid both. But they are not free, since the server gets three statements for each line instead of one. It also gives each savepoint a transaction number of its own as soon as something is written after it, and these numbers have to be [cleaned up](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/12_write_performance_vacuum_and_bloat.md) one day.

The third way wins by a wide margin because it does not wait for errors. It asks which lines are good, for all of them at once. The same query with `NOT EXISTS` gives the list for the supplier. So use savepoints where you cannot know beforehand what will fail, and where there are dozens and not thousands.

## A rule that is checked at the end

Usually a rule is checked by each statement. Sometimes a state in the middle has to break it. The shop shows its books in a fixed order, and two of them are to change places:

<!-- run: postgres -->
```sql
CREATE TABLE window_places (
    place      INTEGER UNIQUE DEFERRABLE INITIALLY DEFERRED,
    product_id INTEGER PRIMARY KEY
);
INSERT INTO window_places VALUES (1, 10), (2, 20);

BEGIN;
UPDATE window_places SET place = 2 WHERE product_id = 10;
UPDATE window_places SET place = 1 WHERE product_id = 20;
COMMIT;
SELECT * FROM window_places ORDER BY place;
```
```text
CREATE TABLE
INSERT 0 2
BEGIN
UPDATE 1
UPDATE 1
COMMIT
 place | product_id
-------+------------
     1 |         20
     2 |         10
(2 rows)
```

After the first `UPDATE` both books stood in place 2. An ordinary `UNIQUE` would have refused that. This one is `DEFERRED` and waits for the `COMMIT`. The other side of the coin is that now the `COMMIT` can fail:

```sql
BEGIN;
UPDATE window_places SET place = 2 WHERE product_id = 20;
COMMIT;
SELECT * FROM window_places ORDER BY place;
```
```text
BEGIN
UPDATE 1
ERROR:  duplicate key value violates unique constraint "window_places_place_key"
DETAIL:  Key (place)=(2) already exists.
 place | product_id
-------+------------
     1 |         20
     2 |         10
(2 rows)
```

`UPDATE 1` was a success, and the transaction was lost all the same. A program has done its work only when the `COMMIT` has come back without an error. SQLite can defer foreign keys, and MySQL checks everything at once.

## Settings that belong to one transaction

`BEGIN` can carry instructions. `READ ONLY` makes sure that a report changes nothing:

```sql
BEGIN READ ONLY;
UPDATE products SET stock = 0;
ROLLBACK;
```
```text
BEGIN
ERROR:  cannot execute UPDATE in a read-only transaction
ROLLBACK
```

`BEGIN ISOLATION LEVEL REPEATABLE READ` gives all statements of the transaction the same picture of the data. Which level protects against what is explained under [isolation](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/04_isolation.md).

One thing is the same for the whole transaction without being asked, and that is the time:

```sql
BEGIN;
SELECT now() AS at_the_beginning \gset
SELECT pg_sleep(1);
SELECT now() = :'at_the_beginning' AS same_time,
       clock_timestamp() - now() > '1 second' AS clock_went_on;
COMMIT;
```
```text
BEGIN
 pg_sleep
----------

(1 row)

 same_time | clock_went_on
-----------+---------------
 t         | t
(1 row)

COMMIT
```

(`\gset` keeps the result in a variable of `psql`.) In PostgreSQL `now()` is the moment at which the transaction *began*. So all lines of a parcel carry exactly the same time, which is handy. But in a transaction that runs for an hour, the last row looks an hour older than it is. `clock_timestamp()` gives the real time. In MySQL `NOW()` is the time of the statement.

## Keep it short

While a transaction is open, the rows that it has changed are locked, and whoever wants to change them has to wait. So do the slow things before the `BEGIN`: read the file, check the numbers, ask the user. Do not send an email in the middle, since no `ROLLBACK` brings it back. After an error send `ROLLBACK`, also when the program is going to give up, because the connection may go back into a pool with the transaction still open.

Some errors mean "try again". When two transactions block each other, the database [ends one of them](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/02_deadlocks.md), and that one has to start again from its `BEGIN`, not from the last statement, since what it has read may be out of date. And if the connection breaks during the `COMMIT`, only a second look at the data can tell [whether it went through](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/05_durability.md#did-it-go-through).

## Questions

<details>
<summary>1. Another script does not store the lines but raises the stock directly, with <code>UPDATE products SET stock = stock + 4 WHERE product_id = 20</code> for line 2 and the same for the others. Would it stop at line 3, with the book 99?</summary>

No. The database would answer `UPDATE 0` and go on, and at the end one line would be missing without any message. The error in this note comes from the foreign key of `parcels`. With an `UPDATE` the script has to look at the number of rows itself and roll back if it is not 1.

</details>

<details>
<summary>2. A transaction changes the price of one book, sets a savepoint, changes the stock of 1,000 books, returns to the savepoint and commits an hour later. Who has to wait in this hour?</summary>

Whoever wants to change the first book, in every database. The 1,000 books are a different matter. PostgreSQL gives back the locks that were taken after the savepoint, so others can change these books at once. MySQL [keeps the locks](https://dev.mysql.com/doc/refman/9.7/en/savepoint.html) until the transaction ends, although it has undone the changes, and everybody waits for the hour.

</details>

<details>
<summary>3. You type <code>BEGIN</code>, an <code>UPDATE</code>, see "UPDATE 3" instead of 1, and close the window in shock. What has happened to the rows?</summary>

Nothing. The server notices that the connection is gone and rolls the transaction back. The same happens if your computer crashes. It would be different if you had left the window open and gone home: then the three rows stay locked all night, and the first purchase of one of these books waits for you.

</details>

<details>
<summary>4. An order number may occur only once, and the constraint is deferred. A program inserts an order, gets no error, sends the customer a confirmation, and then commits. What is wrong with that?</summary>

A number that is already taken is noticed only at the `COMMIT`, and then the confirmation is on its way for an order that does not exist. The same is true without a deferred constraint, only more rarely, because a commit can also fail when the connection breaks or the server stops. The confirmation belongs after the successful `COMMIT`.

</details>
