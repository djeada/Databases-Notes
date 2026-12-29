# DML: Changing Rows and Counting Them

From today *Database Basics* costs 16 dollars instead of 15. That is one row in the table `products`, and one line of SQL:

<!-- run: postgres -->
```sql
BEGIN;
UPDATE products SET price_cents = 1600;
```
```text
BEGIN
UPDATE 3
```

`UPDATE 3`. Three books now cost 16 dollars, because the statement does not say which one is meant. The database has done exactly what it was told, and there is no error message. The only sign that something is wrong is the number 3. Fortunately there was a `BEGIN` before it, so nothing has been decided yet:

```sql
ROLLBACK;
UPDATE products SET price_cents = 1600 WHERE product_id = 10;
```
```text
ROLLBACK
UPDATE 1
```

This note is about the three statements that change rows, `INSERT`, `UPDATE` and `DELETE`. Together with `SELECT` they are called the **data manipulation language**, DML. Each of them picks a set of rows, changes the whole set at once, and answers with a number. Most accidents come from a set that is larger or smaller than its author believes, and the number shows it. The examples run in PostgreSQL, whose client prints the number after every statement. Between `BEGIN` and `COMMIT` or `ROLLBACK`, changes are only on trial; the note on [transaction control](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/05_transaction_control_language_tcl.md) tells the whole story.

## Look first, then change

`UPDATE` and `DELETE` choose their rows with a `WHERE` that works as it does in [`SELECT`](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/01_intro_to_sql.md#asking-for-the-right-rows). So write the `SELECT` first, look at the rows, and then turn the same condition into the change. And when the answer of the change comes, compare the numbers.

Zero is a number too:

```sql
UPDATE products SET price_cents = 1600 WHERE product_id = 11;
```
```text
UPDATE 0
```

There is no book 11. For the database that is a success, "all rows with the number 11 have been changed". For you it is probably a slip. Programs have to check this as well, because no exception will tell them.

If you want to see what has been changed and not only how much, ask for the rows. `RETURNING` turns the statement into a query for the rows that it has touched, and since version 18 PostgreSQL can show the state before and after. The publisher corrects the price to 17 dollars:

```sql
UPDATE products SET price_cents = 1700 WHERE product_id = 10
RETURNING title, old.price_cents AS before, new.price_cents AS after;
```
```text
      title      | before | after
-----------------+--------+-------
 Database Basics |   1600 |  1700
(1 row)

UPDATE 1
```

SQLite knows `RETURNING` too, without `old` and `new`; MySQL does not have it.

## Adding rows

Carol's friend Dana wants to become a customer, and two new books have arrived:

```sql
INSERT INTO customers (customer_id, name, email) VALUES (4, 'Dana', 'dana@example.com');
INSERT INTO products (product_id, title, price_cents, stock)
VALUES (40, 'Chess Puzzles', 1200, 4),
       (50, 'Gardening Atlas', 3900, 2);
INSERT INTO customers (customer_id, name, email) VALUES (5, 'Dan', 'dana@example.com');
```
```text
INSERT 0 1
INSERT 0 2
ERROR:  duplicate key value violates unique constraint "customers_email_key"
DETAIL:  Key (email)=(dana@example.com) already exists.
```

(The `0` before the number is a relic of old versions. Only the second number counts.) The last statement is refused by a rule of the table, since an email address may occur only once. If one of several rows in a statement breaks a rule, none of them is inserted.

The list of columns after the table name is not required, but write it. Without it the values are assigned by position, and when somebody adds a column in two years, the statement fails or, worse, puts a value into the wrong place.

The rows can also come from a query. This keeps the state of the shelf on a certain day:

```sql
CREATE TABLE stock_history (day DATE, product_id INTEGER, stock INTEGER, PRIMARY KEY (day, product_id));
INSERT INTO stock_history (day, product_id, stock)
SELECT DATE '2025-01-31', product_id, stock FROM products WHERE stock > 0;
```
```text
CREATE TABLE
INSERT 0 4
```

These are copies. If a book is sold tomorrow, the stock of 31 January stays as it was, and that is the point of a history. It is the same with the prices. Order 101 still says 1500 cents per copy, although the book has become more expensive:

```sql
SELECT i.order_id, i.unit_price_cents AS paid, p.price_cents AS price_today
FROM order_items AS i JOIN products AS p ON p.product_id = i.product_id
WHERE i.product_id = 10;
```
```text
 order_id | paid | price_today
----------+------+-------------
      101 | 1500 |        1700
      102 | 1500 |        1700
(2 rows)
```

## The right side sees the old row

In `SET stock = stock + 3` the word `stock` on the right means the value before the change. The database does the calculation, so no program has to read the number, add 3 and write it back, while [somebody else does the same](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/04_double_booking_problem.md). With several columns it holds for all of them: every right side is worked out on the old row. The shop notes where each book stands, and somebody has entered shelf and board the wrong way round. One statement swaps them:

```sql
CREATE TABLE places (product_id INTEGER PRIMARY KEY, shelf INTEGER, board INTEGER);
INSERT INTO places VALUES (10, 7, 2);
UPDATE places SET shelf = board, board = shelf RETURNING *;
```
```text
CREATE TABLE
INSERT 0 1
 product_id | shelf | board
------------+-------+-------
         10 |     2 |     7
(1 row)

UPDATE 1
```

MySQL does it differently:

<!-- run: mysql -->
```sql
CREATE TABLE places (product_id INTEGER PRIMARY KEY, shelf INTEGER, board INTEGER);
INSERT INTO places VALUES (10, 7, 2);
UPDATE places SET shelf = board, board = shelf;
SELECT * FROM places;
```
```text
Query OK, 0 rows affected

Query OK, 1 row affected

Query OK, 1 row affected
Rows matched: 1  Changed: 1  Warnings: 0

+------------+-------+-------+
| product_id | shelf | board |
+------------+-------+-------+
|         10 |     2 |     2 |
+------------+-------+-------+
1 row in set
```

It works through the assignments [from left to right](https://dev.mysql.com/doc/refman/9.7/en/update.html), and the second one already sees the new shelf. The 7 is lost.

Another line that looks harmless joins two assignments with `AND` instead of a comma. *SQL Practice* is to get a stock of 9 and a price of 2600:

```sql
UPDATE products SET stock = 9 AND price_cents = 2600 WHERE product_id = 20;
SELECT product_id, price_cents, stock FROM products WHERE product_id = 20;
```
```text
Query OK, 1 row affected
Rows matched: 1  Changed: 1  Warnings: 0

+------------+-------------+-------+
| product_id | price_cents | stock |
+------------+-------------+-------+
|         20 |        2500 |     0 |
+------------+-------------+-------+
1 row in set
```

The stock is 0. There is only one assignment here: `stock` becomes the result of the condition "9 and the price is 2600", and since the price is 2500, that is false, or 0. SQLite does the same. PostgreSQL refuses, because a truth value is not an integer.

The third trap is `CASE`, which chooses a value for each row. It is the right tool for a new price list, but whatever is not named gets `NULL`:

<!-- run: postgres -->
```sql
UPDATE products SET price_cents = CASE product_id WHEN 10 THEN 1700 WHEN 20 THEN 2700 END;
```
```text
ERROR:  null value in column "price_cents" of relation "products" violates not-null constraint
DETAIL:  Failing row contains (30, History of Computing, null, 0).
```

*History of Computing* was saved by its `NOT NULL`. Write `ELSE price_cents` at the end, or better, name the books in the `WHERE` as well.

## Choosing rows through another table

Alice calls and says that her orders have all arrived. Her name is in `customers`, the state in `orders`:

```sql
BEGIN;
UPDATE orders SET status = 'completed' FROM customers WHERE customers.name = 'Alice';
ROLLBACK;
```
```text
BEGIN
UPDATE 3
ROLLBACK
```

Alice has two orders, and three were changed. `FROM` brings in a second table, but nobody has said how the two belong together. So the row "Alice" fits every order, Bob's as well. The condition was missing:

```sql
UPDATE orders SET status = 'completed' FROM customers
WHERE customers.customer_id = orders.customer_id AND customers.name = 'Alice';
```
```text
UPDATE 2
```

`UPDATE ... FROM` exists in PostgreSQL and SQLite; MySQL writes the join directly after `UPDATE`. A subquery works everywhere, `WHERE customer_id IN (SELECT customer_id FROM customers WHERE name = 'Alice')`. But a subquery has a trap that is far worse. Carol has never ordered anything. We delete the lines of her orders, so nothing should happen:

```sql
BEGIN;
DELETE FROM order_items
WHERE order_id IN (SELECT order_id FROM customers WHERE name = 'Carol');
ROLLBACK;
```
```text
BEGIN
DELETE 4
ROLLBACK
```

All four lines are gone, those of Alice and of Bob. Run the inner query alone, and you get an error: `customers` has no column `order_id`. Inside the brackets, however, a name that is not found in the inner table is looked up outside, in `order_items`. This is a rule of the standard, and useful for [other queries](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/06_joins_subqueries_and_views.md). Here it means that every row is compared with itself.

![The four order lines. For each one the subquery returns the order number of the very same line, so the condition is true every time and all four are deleted](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/03_sql/03_data_manipulation_language_dml_subquery.svg)

Two habits protect you. Write the table in front of every column in a subquery; `SELECT customers.order_id` would have failed at once. And look at the number before the `COMMIT`.

## Insert, or update if it is there

A parcel arrives with 3 copies of book 10, which the shop has, and 6 copies of book 60, which is new. For the first an `UPDATE` is needed, for the second an `INSERT`. A program could look first and then decide, but between looking and writing another program may add the book. PostgreSQL and SQLite do both in one statement, for which the word **upsert** has been invented:

```sql
INSERT INTO products (product_id, title, price_cents, stock)
VALUES (10, 'Database Basics', 1500, 3),
       (60, 'Networks Primer', 2200, 6)
ON CONFLICT (product_id) DO UPDATE SET stock = products.stock + excluded.stock
RETURNING product_id, title, price_cents, stock;
```
```text
 product_id |      title      | price_cents | stock
------------+-----------------+-------------+-------
         10 | Database Basics |        1700 |     8
         60 | Networks Primer |        2200 |     6
(2 rows)

INSERT 0 2
```

![Two rows of the parcel. Book 10 meets an existing row, and 3 copies are added to its 5. Book 60 meets nothing and becomes a new row](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/03_sql/03_data_manipulation_language_dml_upsert.svg)

`ON CONFLICT` names the key that decides whether a row "is there", and there must be a primary key or a unique constraint on it. `excluded` is the row that could not be inserted. Everything that you do not mention stays as it is, so the price of book 10 is still today's 1700 and not the 1500 of the delivery note. `DO NOTHING` skips the rows that exist. In MySQL the ending is `AS new ON DUPLICATE KEY UPDATE stock = products.stock + new.stock`, and it reacts to *any* unique key of the table.

SQLite has an older statement that looks shorter, and it does something else:

<!-- run: sqlite -->
```sql
CREATE TABLE reviews (
    review_id  INTEGER PRIMARY KEY,
    product_id INTEGER NOT NULL REFERENCES products (product_id) ON DELETE CASCADE,
    stars      INTEGER NOT NULL
);
INSERT INTO products VALUES (40, 'Chess Puzzles', 1200, 4);
INSERT INTO reviews VALUES (1, 40, 5), (2, 40, 4);
INSERT OR REPLACE INTO products VALUES (40, 'Chess Puzzles', 1300, 4);
SELECT count(*) AS reviews_left FROM reviews;
```
```text
╭──────────────╮
│ reviews_left │
╞══════════════╡
│            0 │
╰──────────────╯
```

Somebody has changed a price, and the reviews of the book have disappeared. `REPLACE` *deletes* the old row and inserts a new one, and `ON DELETE CASCADE` has told the database to remove the reviews together with the book. MySQL has a `REPLACE` as well, and there it depends. In our test with version 9.7 the reviews stayed as long as the book kept its number. When the row that had to give way had another number, because the new one only had the same value in a `UNIQUE` column, its reviews were deleted.

## Removing rows

Dana has changed her mind, and Bob wants his account deleted as well:

<!-- run: postgres -->
```sql
DELETE FROM customers WHERE customer_id = 4;
DELETE FROM customers WHERE customer_id = 2;
```
```text
DELETE 1
ERROR:  update or delete on table "customers" violates foreign key constraint "orders_customer_id_fkey" on table "orders"
DETAIL:  Key (customer_id)=(2) is still referenced from table "orders".
```

Bob has an order, and an order without a customer must not exist. Whether such a deletion is refused, takes the orders with it, or leaves them without an owner is [decided with the foreign key](https://github.com/djeada/Databases-Notes/blob/main/notes/02_database_design/05_data_integrity.md). A shop usually wants none of these, since it has to keep its orders for the tax office. It removes the name and address from the row and keeps the number. In the same way an order that is not wanted any more is not deleted. It gets the status `cancelled`.

Deleted rows are gone at the `COMMIT`, and only a [backup](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/01_backup_and_recovery_strategies.md) brings them back.

## What a program has to do

People can look at `UPDATE 3` and be startled. A program must be told what to expect. In every driver there is a way to get the number, in Python `cursor.rowcount`. If exactly one row should change and the number is 0, then the book does not exist or, with a condition such as `stock >= 1`, is sold out. The program then stops and rolls back. If a rule was broken, the driver raises an exception, and that is worth a message to the user, not a second attempt. If the connection breaks during the `COMMIT`, the program does not know whether the change was made; the note on [durability](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/05_durability.md) shows how to find out. And values that come from users never belong into the text of the statement but are [passed as parameters](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/05_accessing_database_in_code.md#values-are-not-text).

People can get help from the client. MySQL has a safe mode that is meant for exactly the accident of the beginning:

<!-- run: mysql -->
```sql
SET SESSION sql_safe_updates = 1;
UPDATE products SET price_cents = 1600;
```
```text
Query OK, 0 rows affected

ERROR 1175 (HY000): You are using safe update mode and you tried to update a table without a WHERE that uses a KEY column.
```

It does not help against a `WHERE` with the wrong condition. `BEGIN`, look, compare the number, `COMMIT` helps against all of them. The price is that the changed rows stay locked while you look, so on a busy system look quickly. A change of a million rows needs [other precautions](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/12_write_performance_vacuum_and_bloat.md).

## Questions

<details>
<summary>1. All books become 10% more expensive, but a colleague is not sure whether her statement has gone through, and runs it again. What happens, and how would you write the statement so that a second run does no harm?</summary>

`SET price_cents = price_cents * 110 / 100` raises the prices by 21% in two runs, because the second starts from the result of the first. A statement that names the result can be repeated: write the new prices into a table `new_prices` first, look at them, and then set `price_cents = new_prices.price_cents`. Running this twice gives the same prices as running it once.

</details>

<details>
<summary>2. <code>UPDATE products SET stock = stock - 1 WHERE product_id = 30</code>: what does PostgreSQL answer, and what does it answer with <code>AND stock >= 1</code> at the end?</summary>

The stock of book 30 is 0. The first statement is refused with an error by the rule `CHECK (stock >= 0)`. The second one answers `UPDATE 0` and is a success. Both protect the shelf. The second is the usual way in a program, since "sold out" is nothing exceptional, and the rule in the table remains for those who forget the condition.

</details>

<details>
<summary>3. In MySQL a price is set to 1500 that is 1500 already. The client says "Rows matched: 1 Changed: 0". Why can that confuse a program that checks the number of rows?</summary>

MySQL [returns the number of rows](https://dev.mysql.com/doc/refman/9.7/en/update.html) that were really *changed*, here 0. A program that takes 0 for "the book does not exist" would report a missing book, although everything is as it should be. Try out which of the two numbers your driver passes on. PostgreSQL and SQLite count every row that the condition has found, whether the new value differs or not.

</details>

<details>
<summary>4. You want to move all rows older than a year from <code>orders</code> to <code>old_orders</code>, with an <code>INSERT ... SELECT</code> and a <code>DELETE</code> that have the same <code>WHERE</code>. What can go wrong between the two?</summary>

The second statement may see other rows than the first. If somebody changes a date or adds an old order in between, or if the condition contains `now()` and is run in separate transactions, a row may be deleted that has never been copied. One statement avoids that. In PostgreSQL: `WITH moved AS (DELETE FROM orders WHERE ... RETURNING *) INSERT INTO old_orders SELECT * FROM moved`. Whatever is deleted is copied, and both numbers must be equal.

</details>
