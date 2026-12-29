# Triggers: Code That Runs by Itself

"Since when does this book cost 16 dollars, and who has decided that?" Nobody in the shop can say. The table `products` knows the price of today and nothing about yesterday. There are two programs that change prices, and now and then somebody types an `UPDATE` by hand. You could ask all of them to write down every change. One of them will forget it.

All of them go through the database, though. A **trigger** is a piece of code that is tied to a table and runs whenever rows are inserted, changed or deleted, whoever does it. That makes it the right place for a history that must have no gaps. It is also code that nobody sees when reading the program. This note shows both sides.

## A history of prices

In PostgreSQL a trigger has two parts, a [function](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/07_stored_procedures_and_functions.md) that does the work and the trigger itself, which says when:

<!-- run: postgres -->
```sql
CREATE TABLE price_changes (
    change_id  INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    product_id INTEGER NOT NULL,
    old_cents  INTEGER NOT NULL,
    new_cents  INTEGER NOT NULL,
    changed_by TEXT NOT NULL DEFAULT current_user,
    changed_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE FUNCTION note_price_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO price_changes (product_id, old_cents, new_cents)
    VALUES (new.product_id, old.price_cents, new.price_cents);
    RETURN NULL;
END $$;

CREATE TRIGGER price_change AFTER UPDATE ON products
FOR EACH ROW WHEN (old.price_cents <> new.price_cents)
EXECUTE FUNCTION note_price_change();
```

`old` is the row as it was, `new` the row as it will be. `FOR EACH ROW` runs the function once for every row that the statement touches, and `WHEN` lets it run only if the price is really different. Now all books shall cost at least 18 dollars:

```sql
UPDATE products SET price_cents = greatest(price_cents, 1800);
SELECT product_id, old_cents, new_cents, changed_by FROM price_changes;
```
```text
UPDATE 3
 product_id | old_cents | new_cents | changed_by
------------+-----------+-----------+------------
         10 |      1500 |      1800 | shop
(1 row)
```

![The three rows of the UPDATE with their old and new price. For book 10 the price goes from 1500 to 1800 and the trigger writes a row into price_changes. For the other two old and new are equal, and nothing is written](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/03_sql/08_triggers_rows.svg)

The statement has changed three rows, as far as the database is concerned, and one price. The history contains the one. The program that sent the `UPDATE` knows nothing of all this; it got its `UPDATE 3` and nothing else.

`changed_by` holds the database user. If the web program uses one login for all colleagues, that will always be `web`. The program would have to say who is behind it, for instance through a setting as in the [note on functions](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/07_stored_procedures_and_functions.md#what-a-call-costs).

## After the row, not after the commit

The word `AFTER` is easily misunderstood. It means after the change of the row. The trigger still runs inside the statement and inside the transaction:

```sql
BEGIN;
UPDATE products SET price_cents = 1;
SELECT count(*) FROM price_changes;
ROLLBACK;
SELECT count(*) FROM price_changes;
```
```text
BEGIN
UPDATE 3
 count
-------
     4
(1 row)

ROLLBACK
 count
-------
     1
(1 row)
```

With the prices, the three entries have disappeared as well. For a price history that is right, since a price that was taken back was never valid. But it means that no trigger can record failed or abandoned attempts, for the record is rolled back with them. And if a trigger sends an email, the mail goes out even if the change does not stay. Let the trigger write a row into a table of messages instead, and let another program [send them after the commit](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/02_atomicity.md#the-mail-that-cannot-be-taken-back).

The bond holds in the other direction too. If the trigger fails, for example because the disk of the history is full, the price cannot be changed.

## Before the row: to correct and to forbid

A `BEFORE` trigger sees the row before it is written. It may change `new`, or raise an error. This is how a rule can be enforced that compares the old state with the new one, which a `CHECK` cannot do. A completed order must not become open again:

```sql
CREATE FUNCTION keep_completed() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF old.status = 'completed' AND new.status = 'open' THEN
        RAISE EXCEPTION 'order % is completed and cannot be opened again', old.order_id;
    END IF;
    RETURN new;
END $$;
CREATE TRIGGER keep_completed BEFORE UPDATE ON orders FOR EACH ROW EXECUTE FUNCTION keep_completed();

UPDATE orders SET status = 'open' WHERE order_id = 101;
```
```text
CREATE FUNCTION
CREATE TRIGGER
ERROR:  order 101 is completed and cannot be opened again
CONTEXT:  PL/pgSQL function keep_completed() line 4 at RAISE
```

A `BEFORE` trigger in PostgreSQL has to return the row that is to be written. If it returns `NULL`, the row is skipped, without any message. A colleague copies the function in order to protect books that are still in stock, and changes `UPDATE` to `DELETE`:

```sql
CREATE FUNCTION keep_stock() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF old.stock > 0 THEN
        RAISE EXCEPTION 'there are still % copies of book %', old.stock, old.product_id;
    END IF;
    RETURN new;
END $$;
CREATE TRIGGER keep_stock BEFORE DELETE ON products FOR EACH ROW EXECUTE FUNCTION keep_stock();

DELETE FROM products WHERE product_id = 10;
DELETE FROM products WHERE product_id = 30;
SELECT product_id, stock FROM products WHERE product_id = 30;
```
```text
CREATE FUNCTION
CREATE TRIGGER
ERROR:  there are still 5 copies of book 10
CONTEXT:  PL/pgSQL function keep_stock() line 4 at RAISE
DELETE 0
 product_id | stock
------------+-------
         30 |     0
(1 row)
```

Book 30 has no copies and no orders. Nothing speaks against deleting it, and yet the answer is `DELETE 0`, and the book is still there. In a `DELETE` there is no new row, so `new` is `NULL`, and `RETURN new` means "skip this row". It has to be `RETURN old` here. Nobody who looks at the `DELETE` alone will ever find out why it does not work. So if a statement in your database does something odd, look at `\d products` first. At the end it lists the triggers.

## What a trigger does not see

The shop wants to keep deleted reviews. In MySQL a trigger can be a single statement:

<!-- run: mysql -->
```sql
CREATE TABLE reviews (
    review_id  INTEGER PRIMARY KEY,
    product_id INTEGER NOT NULL,
    stars      INTEGER NOT NULL,
    FOREIGN KEY (product_id) REFERENCES products (product_id) ON DELETE CASCADE
);
CREATE TABLE deleted_reviews (review_id INTEGER, stars INTEGER);
CREATE TRIGGER keep_review AFTER DELETE ON reviews FOR EACH ROW
    INSERT INTO deleted_reviews VALUES (old.review_id, old.stars);
INSERT INTO reviews VALUES (1, 30, 5), (2, 30, 2);

DELETE FROM reviews WHERE review_id = 1;
DELETE FROM products WHERE product_id = 30;
SELECT count(*) AS reviews_left FROM reviews;
SELECT * FROM deleted_reviews;
```
```text
Query OK, 0 rows affected

Query OK, 0 rows affected

Query OK, 0 rows affected

Query OK, 2 rows affected
Records: 2  Duplicates: 0  Warnings: 0

Query OK, 1 row affected

Query OK, 1 row affected

+--------------+
| reviews_left |
+--------------+
|            0 |
+--------------+
1 row in set

+-----------+-------+
| review_id | stars |
+-----------+-------+
|         1 |     5 |
+-----------+-------+
1 row in set
```

Both reviews are gone, and only the first one is in the archive. The second was removed by the foreign key, together with its book, and in MySQL [such deletions do not activate triggers](https://dev.mysql.com/doc/refman/9.7/en/create-trigger.html) unless the server is configured for it. In PostgreSQL and SQLite they do. But these two have gaps of their own. In PostgreSQL `TRUNCATE` empties a table without calling the row triggers. In SQLite `INSERT OR REPLACE` deletes the old row, and its delete trigger is silent unless [`recursive_triggers`](https://www.sqlite.org/pragma.html#pragma_recursive_triggers) is switched on. And the owner of a PostgreSQL table can [switch its triggers off](https://www.postgresql.org/docs/18/sql-altertable.html). If you rely on a history without gaps, try each of these ways once with your own database.

## The row that everybody waits for

The shop's front page shows how many orders there were today. Counting takes time, so a trigger keeps the number up to date:

<!-- run: postgres -->
```sql
CREATE TABLE orders_per_day (day DATE PRIMARY KEY, orders INTEGER NOT NULL);
INSERT INTO orders_per_day SELECT order_date, count(*) FROM orders GROUP BY order_date;

CREATE FUNCTION count_order() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO orders_per_day VALUES (new.order_date, 1)
    ON CONFLICT (day) DO UPDATE SET orders = orders_per_day.orders + 1;
    RETURN NULL;
END $$;
CREATE TRIGGER count_order AFTER INSERT ON orders FOR EACH ROW EXECUTE FUNCTION count_order();
```

Alice and Bob buy different books at the same moment. They have nothing to do with each other:

```text
A> BEGIN;
BEGIN
A> INSERT INTO orders VALUES (104, 1, '2025-01-12');
INSERT 0 1
B> INSERT INTO orders VALUES (105, 2, '2025-01-12');
(B waits)
A> COMMIT;
COMMIT
(B goes on)
INSERT 0 1
B> SELECT * FROM orders_per_day ORDER BY day;
    day     | orders
------------+--------
 2025-01-10 |      1
 2025-01-12 |      4
(2 rows)
```

Bob had to wait for Alice. Both orders change the counter of 12 January, and a changed row is [locked until the commit](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/01_shared_vs_exclusive_locks.md). If a purchase takes 20 ms from the first order row to the commit, the shop can now sell at most 50 orders a second, however many processors it has. Nobody has written this limit into a program. It came with a small trigger for the front page. If you need such counters on a busy table, collect single rows and add them up later, or compute the number [now and then](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/04_materialized_views.md).

## The price of one call per row

A row trigger runs once per row. For a sale the shop changes the prices of 100,000 books, and `EXPLAIN ANALYZE` lists the triggers with their time:

<!-- run: postgres varies: /time=\S+/ -->
```sql
INSERT INTO products SELECT 1000 + n, 'Book ' || n, 2000, 0 FROM generate_series(1, 100000) AS n;

BEGIN;
EXPLAIN (ANALYZE, COSTS OFF, BUFFERS OFF, SUMMARY OFF) UPDATE products SET price_cents = price_cents - 100 WHERE product_id > 1000;
ROLLBACK;
```
```text
INSERT 0 100000
BEGIN
                                  QUERY PLAN
-------------------------------------------------------------------------------
 Update on products (actual time=662.016..662.017 rows=0.00 loops=1)
   ->  Seq Scan on products (actual time=0.028..20.338 rows=100000.00 loops=1)
         Filter: (product_id > 1000)
         Rows Removed by Filter: 3
 Trigger price_change: time=1515.714 calls=100000
(5 rows)

ROLLBACK
```

There is another kind that runs once per *statement*. It gets the changed rows as two tables, whose names one can choose, and joins them:

```sql
DROP TRIGGER price_change ON products;

CREATE FUNCTION note_price_changes() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO price_changes (product_id, old_cents, new_cents)
    SELECT n.product_id, o.price_cents, n.price_cents
    FROM old_rows AS o JOIN new_rows AS n ON n.product_id = o.product_id
    WHERE n.price_cents <> o.price_cents;
    RETURN NULL;
END $$;
CREATE TRIGGER price_changes AFTER UPDATE ON products
REFERENCING OLD TABLE AS old_rows NEW TABLE AS new_rows
FOR EACH STATEMENT EXECUTE FUNCTION note_price_changes();

BEGIN;
EXPLAIN (ANALYZE, COSTS OFF, BUFFERS OFF, SUMMARY OFF) UPDATE products SET price_cents = price_cents - 100 WHERE product_id > 1000;
SELECT count(*) FROM price_changes;
ROLLBACK;
```
```text
DROP TRIGGER
CREATE FUNCTION
CREATE TRIGGER
BEGIN
                                  QUERY PLAN
-------------------------------------------------------------------------------
 Update on products (actual time=844.806..844.807 rows=0.00 loops=1)
   ->  Seq Scan on products (actual time=0.015..56.457 rows=100000.00 loops=1)
         Filter: (product_id > 1000)
         Rows Removed by Filter: 3
 Trigger price_changes: time=542.025 calls=1
(5 rows)

 count
--------
 100001
(1 row)

ROLLBACK
```

![Time of the UPDATE itself and of the trigger, once with 100,000 calls and once with a single call. With one call per row the trigger takes longer than the UPDATE itself, with one call per statement it takes less](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/03_sql/08_triggers_cost.svg)

The same 100,000 entries were written (the one before them is from the 18 dollars at the beginning), but with one `INSERT` instead of 100,000, and in about a third of the time. In SQL Server this is the only kind. There the two tables are called [`deleted` and `inserted`](https://learn.microsoft.com/en-us/sql/relational-databases/triggers/use-the-inserted-and-deleted-tables), and the classic mistake is a trigger that reads one value from them and forgets that a statement [may have changed many rows](https://learn.microsoft.com/en-us/sql/relational-databases/triggers/create-dml-triggers-to-handle-multiple-rows-of-data).

## A trigger that calls itself

A trigger may change other tables, whose triggers then run as well. It can also hit its own table again. This one is meant to lower the price whenever something about a book changes:

```sql
CREATE FUNCTION a_bit_cheaper() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    UPDATE products SET price_cents = price_cents - 1 WHERE product_id = new.product_id;
    RETURN NULL;
END $$;
CREATE TRIGGER a_bit_cheaper AFTER UPDATE ON products FOR EACH ROW EXECUTE FUNCTION a_bit_cheaper();

\set SHOW_CONTEXT never
UPDATE products SET stock = 9 WHERE product_id = 20;
DROP TRIGGER a_bit_cheaper ON products;
```
```text
CREATE FUNCTION
CREATE TRIGGER
ERROR:  stack depth limit exceeded
HINT:  Increase the configuration parameter "max_stack_depth" (currently 2048kB), after ensuring the platform's stack depth limit is adequate.
DROP TRIGGER
```

The change of the price is a change too, so the trigger calls itself until the memory for it is used up. (The hint to increase the limit is no help here. `SHOW_CONTEXT` only hides the list of the several hundred calls.) A trigger that wants to alter its *own* row should be a `BEFORE` trigger and set `new.price_cents`, without any `UPDATE`. MySQL refuses a trigger that writes to its own table right away. If several triggers wait for the same event, PostgreSQL runs them in the alphabetical order of their names, MySQL in the order in which they were created. A result that depends on that is a riddle for your successor.

## Writing to a view

In SQLite [no view can be changed](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/06_joins_subqueries_and_views.md#a-name-for-a-query). An `INSTEAD OF` trigger can say what a change of the view should mean:

<!-- run: sqlite -->
```sql
CREATE VIEW price_list AS SELECT product_id, title, price_cents / 100.0 AS dollars FROM products;
UPDATE price_list SET dollars = 16 WHERE product_id = 10;

CREATE TRIGGER change_price_list INSTEAD OF UPDATE OF dollars ON price_list
BEGIN
    UPDATE products SET price_cents = CAST(round(new.dollars * 100) AS INTEGER) WHERE product_id = old.product_id;
END;
UPDATE price_list SET dollars = 16 WHERE product_id = 10;
SELECT * FROM price_list;
```
```text
Parse error: cannot modify price_list because it is a view
╭────────────┬──────────────────────┬─────────╮
│ product_id │        title         │ dollars │
╞════════════╪══════════════════════╪═════════╡
│         10 │ Database Basics      │    16.0 │
│         20 │ SQL Practice         │    25.0 │
│         30 │ History of Computing │    18.0 │
╰────────────┴──────────────────────┴─────────╯
```

The staff can work with dollars, and the table keeps its cents. SQLite writes the body directly into the trigger and has only row triggers. PostgreSQL and [SQL Server](https://learn.microsoft.com/en-us/sql/t-sql/statements/create-trigger-transact-sql) have `INSTEAD OF` as well, MySQL does not.

## Is there something simpler?

Before you write a trigger, look for a declaration that does the same. A value that must not be negative is a `CHECK`. A time of creation is a `DEFAULT`. A total of quantity times price in the same row is a generated column. All of these are visible in the table definition, cost next to nothing, and have no order in which they run. A trigger is worth it for what they cannot do: a history, a comparison of old and new, an entry in another table that must never be forgotten.

If you use one, keep it short, let it do database work only, and write into the table's documentation that it exists. When you load a million rows into a table, think of it beforehand.

## Questions

<details>
<summary>1. A price is changed from 1500 to 1600 and, in the same transaction, back to 1500. What is in the history after the commit, and is that right?</summary>

Two rows, 1500 to 1600 and 1600 to 1500, with the same time, since `now()` is the beginning of the transaction. No customer has ever seen the price of 1600, so for the question "what did it cost at noon" they are superfluous. For the question "what has the program done" they are right. If only the committed result counts, read the history accordingly: per book and transaction take the first old price and the last new one, and leave out the pairs in which the two are equal.

</details>

<details>
<summary>2. The column <code>phone</code> may be missing. A trigger should record changes of it with <code>WHEN (old.phone <> new.phone)</code>. Which changes does it miss?</summary>

The first number that a customer gives, and the deletion of a number. In both cases one side is `NULL`, the comparison is unknown, and the trigger does not run. `WHEN (old.phone IS DISTINCT FROM new.phone)` treats a missing value like any other and catches all changes.

</details>

<details>
<summary>3. Instead of the counter per day, somebody proposes a trigger that keeps the stock in <code>products</code> correct whenever a line is added to <code>order_items</code>. Does it have the same problem with waiting?</summary>

Yes, but smaller. Purchases of the same book wait for each other, purchases of different books do not. And these purchases have to wait anyway, since somebody must decide who gets the last copy. A second danger is new, though. Two orders with the same two books in different order lock the rows crosswise, and one of them ends in a [deadlock](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/02_deadlocks.md). With a trigger, the order of the locks is the order in which the program inserts the lines, which is easy to overlook.

</details>

<details>
<summary>4. After restoring a backup into a test database, the price history has twice as many rows. What could have happened?</summary>

The rows of `products` and `price_changes` were loaded while the triggers were active, and some step of the restore updated prices, so that the trigger wrote its own rows besides those from the backup. `pg_dump` avoids this by creating the triggers after the data. Homemade import scripts often do not. Load into tables without triggers, or switch them off for the session that imports.

</details>
