# Consistency: The Rules That Data Must Obey

The shop wants to take 20% off its prices. A colleague types 120 by mistake, and the script runs against the database:

<!-- run: postgres -->
```sql
UPDATE products SET price_cents = price_cents * (100 - 120) / 100;
```
```text
ERROR:  new row for relation "products" violates check constraint "products_price_cents_check"
DETAIL:  Failing row contains (10, Database Basics, -300, 5).
```

No customer will ever see a negative price, because the table was told that there is no such thing. The colleague corrects the number but forgets that the discount was meant for one book only:

```sql
UPDATE products SET price_cents = price_cents * (100 - 20) / 100;
SELECT product_id, price_cents FROM products ORDER BY product_id;
```
```text
UPDATE 3
 product_id | price_cents
------------+-------------
         10 |        1200
         20 |        2000
         30 |        1440
(3 rows)
```

This time the database had no objection. 2,000 cents for *SQL Practice* is a perfectly good price, only not the one that the shop wanted. The C in ACID, **consistency**, lies between these two results. A transaction may not leave the data in a state that breaks a rule. But the database can only stand up for rules that it knows, and the rest is the work of the people who write the programs. This note is about where that border runs, and how to move it in your favor.

```sql
UPDATE products SET price_cents = CASE product_id WHEN 10 THEN 1500 WHEN 20 THEN 2500 ELSE 1800 END;
```

## A picture of all possible states

A condition that must always be true is called an **invariant**. For the book with the number 10 the shop has two of them. The stock is never negative, and no copy disappears: what is on the shelf and what is in orders adds up to the 8 copies that were delivered. Draw every imaginable state as a point, with the copies sold to the right and the stock upwards, and the invariants become a shape:

![A grid of states with the copies sold to the right and the stock upwards. The valid states lie on the line where both add up to 8. A purchase leaves the line with its first statement and returns to it with the last. Selling one copy twice leads to a point off the line](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/04_acid_properties_and_transactions/03_consistency_states.svg)

The rule `CHECK (stock >= 0)` cuts off everything below the axis. The other invariant is the line from top left to bottom right, and nothing in our tables mentions it. That is why the orange point is possible: if a [careless program](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/04_double_booking_problem.md) sells the last copy to two buyers, 9 copies of 8 are sold, the stock is 0, and no constraint objects.

A purchase is a step down along the line. It consists of two moves, one down and one to the right, and in between the data are off the line. So an invariant cannot always hold *inside* a transaction. It has to hold at the end.

Now it is easy to see what consistency is made of. Suppose that every program, started in a valid state and running alone, ends in a valid state. If transactions are isolated as if they ran one after the other, then the first one leads from a valid state to a valid state, the second one goes on from there, and so on. If one of them dies, atomicity makes sure that it has not moved at all. So the data are valid after any number of transactions. The database contributes the isolation and the atomicity, but the assumption at the beginning, that every program is correct on its own, comes from you. Constraints help you to keep it, and further below we shall see what happens if the isolation is missing.

## Rules that the database can keep

PostgreSQL lists the rules of a table when asked:

```sql
SELECT conname AS name, pg_get_constraintdef(oid) AS rule
FROM pg_constraint WHERE conrelid = 'order_items'::regclass AND contype <> 'n' ORDER BY contype;
```
```text
                name                |                           rule
------------------------------------+----------------------------------------------------------
 order_items_quantity_check         | CHECK ((quantity > 0))
 order_items_unit_price_cents_check | CHECK ((unit_price_cents >= 0))
 order_items_order_id_fkey          | FOREIGN KEY (order_id) REFERENCES orders(order_id)
 order_items_product_id_fkey        | FOREIGN KEY (product_id) REFERENCES products(product_id)
 order_items_pkey                   | PRIMARY KEY (order_id, line_number)
(5 rows)
```

(The condition `contype <> 'n'` hides the `NOT NULL` rules, which PostgreSQL 18 also counts as constraints.) A `CHECK` looks at one row. `PRIMARY KEY` and `UNIQUE` compare a row with all others in the table, and a `FOREIGN KEY` with another table. These rules hold for every program, including the one that a colleague types by hand at midnight, and they hold when a hundred connections write at the same time. How to choose them is the subject of [data integrity](https://github.com/djeada/Databases-Notes/blob/main/notes/02_database_design/05_data_integrity.md).

Two of them have a hole that surprises people. The first is that a `CHECK` rejects a row only if its condition is *false*. A comparison with `NULL` is neither true nor false, so it passes:

```sql
CREATE TABLE vouchers (code TEXT PRIMARY KEY, cents INTEGER CHECK (cents > 0));
INSERT INTO vouchers VALUES ('SPRING', NULL);
INSERT INTO vouchers VALUES ('SUMMER', -500);
```
```text
CREATE TABLE
INSERT 0 1
ERROR:  new row for relation "vouchers" violates check constraint "vouchers_cents_check"
DETAIL:  Failing row contains (SUMMER, -500).
```

A voucher over an unknown amount has been accepted. If a value must be there, it takes `NOT NULL` as well.

The second hole is SQLite's. It reads the foreign keys in the table definition, but [checks them only](https://www.sqlite.org/foreignkeys.html) if the connection has asked for it. The command line client does not ask:

<!-- run: sqlite -->
```console
$ sqlite3 shop.db "INSERT INTO orders VALUES (104, 99, '2025-01-13', 'open')"
$ sqlite3 shop.db "PRAGMA foreign_key_check"
orders|104|customers|0
$ sqlite3 shop.db "PRAGMA foreign_keys = ON; INSERT INTO orders VALUES (105, 99, '2025-01-13', 'open')"
Error in 2nd command line argument: FOREIGN KEY constraint failed
```

The first command has stored an order of customer 99, who does not exist. `foreign_key_check` finds it: a row of `orders` with the internal number 104 points into `customers` and hits nothing. Only the third command, with the switch on, is refused. Every program that writes into an SQLite file has to turn the switch on in every connection.

## What do the rules cost?

Programmers sometimes leave out constraints in order to be fast. The program [`price_of_rules.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/04_acid_properties_and_transactions/price_of_rules.py) inserts 300,000 order lines into a table without any rule, then with one kind of rule after the other:

<!-- run: postgres varies: number -->
```console
$ python -m price_of_rules
and this rule too         seconds    more
no rules                     0.19    0.19
NOT NULL, CHECK              0.20    0.01
primary key                  0.53    0.33
reference to products        2.27    1.74
reference to orders          4.42    2.16
```

![Time for 300,000 rows as a stack: the rows themselves, NOT NULL and CHECK, the primary key, and the two foreign keys, which take by far the most](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/04_acid_properties_and_transactions/03_consistency_price.svg)

`NOT NULL` and `CHECK` look only at the row that is being written and cost next to nothing. The primary key has to be entered into an index. A foreign key makes PostgreSQL look up the other table for every single row, and lock the row there so that nobody deletes it in the meantime. That is 6 to 7 microseconds per row and key here. The full set of rules makes this import more than twenty times slower, and yet it comes to 15 microseconds per row, while a [commit](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/01_transactions_intro.md#how-large-should-a-transaction-be) on the same computer takes over 200. In a shop where every purchase is a transaction of its own you will not find the difference. In the first loading of a large database you will, and there it is usual to create the foreign keys after the data.

## A rule about several rows

The shop decides that no customer may have more than two open orders. That is a statement about a set of rows, and `CHECK` cannot look at other rows. A trigger can:

<!-- run: postgres -->
```sql
CREATE FUNCTION check_open_orders() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF (SELECT count(*) FROM orders WHERE customer_id = NEW.customer_id AND status = 'open') > 2 THEN
        RAISE EXCEPTION 'customer % already has two open orders', NEW.customer_id;
    END IF;
    RETURN NULL;
END $$;

CREATE TRIGGER two_open_orders AFTER INSERT OR UPDATE ON orders
    FOR EACH ROW EXECUTE FUNCTION check_open_orders();
```

Alice has one open order, number 102. She orders on her laptop and on her phone at the same moment:

```text
A> BEGIN;
BEGIN
B> BEGIN;
BEGIN
A> INSERT INTO orders VALUES (104, 1, '2025-01-13');
INSERT 0 1
B> INSERT INTO orders VALUES (105, 1, '2025-01-13');
INSERT 0 1
A> COMMIT;
COMMIT
B> COMMIT;
COMMIT
A> SELECT order_id FROM orders WHERE customer_id = 1 AND status = 'open';
 order_id
----------
      102
      104
      105
(3 rows)
```

Three open orders, and no error. Each trigger counted correctly what it could see, and it could not see the uncommitted order of the other session. Each transaction would have been right if it had been alone, but the isolation that our argument above relied on was missing. This accident is called write skew, and the note on [isolation levels](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/05_serializable_vs_repeatable_read.md) shows how SERIALIZABLE prevents it.

There is a cure inside the trigger, too. The two orders have something in common, the customer. If each of them must first lock Alice's row, the second one waits until the first is finished:

```sql
UPDATE orders SET status = 'cancelled' WHERE order_id IN (104, 105);
CREATE OR REPLACE FUNCTION check_open_orders() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    PERFORM 1 FROM customers WHERE customer_id = NEW.customer_id FOR NO KEY UPDATE;
    IF (SELECT count(*) FROM orders WHERE customer_id = NEW.customer_id AND status = 'open') > 2 THEN
        RAISE EXCEPTION 'customer % already has two open orders', NEW.customer_id;
    END IF;
    RETURN NULL;
END $$;
```

```text
A> BEGIN;
BEGIN
B> BEGIN;
BEGIN
A> INSERT INTO orders VALUES (106, 1, '2025-01-13');
INSERT 0 1
B> INSERT INTO orders VALUES (107, 1, '2025-01-13');
(B waits)
A> COMMIT;
COMMIT
(B goes on)
ERROR:  customer 1 already has two open orders
CONTEXT:  PL/pgSQL function check_open_orders() line 5 at RAISE
B> ROLLBACK;
ROLLBACK
```

`FOR NO KEY UPDATE` is the lock that an ordinary `UPDATE` of the row would take. It lets the check of the foreign key pass, which `FOR UPDATE` would block. Customers do not get in each other's way, since each has a row of their own.

So a trigger that counts or adds up is only safe together with a lock or with SERIALIZABLE. A test with one connection will not tell you that something is missing.

Some rules can only be checked when all statements have run, for example that every order has at least one item. For this case a constraint can be declared `DEFERRABLE INITIALLY DEFERRED`, and then it is checked at the commit. The note on [data integrity](https://github.com/djeada/Databases-Notes/blob/main/notes/02_database_design/05_data_integrity.md#deferred-constraints-check-at-a-different-boundary) has an example.

## A rule that comes too late

New rules meet old data. The shop wants to allow at most 100 copies per order line, but an import has already left a line with 500:

```sql
INSERT INTO order_items VALUES (103, 2, 10, 500, 1500);
ALTER TABLE order_items ADD CONSTRAINT not_too_many CHECK (quantity <= 100);
```
```text
INSERT 0 1
ERROR:  check constraint "not_too_many" of relation "order_items" is violated by some row
```

PostgreSQL has read the whole table and refuses to declare a rule that is not true. With `NOT VALID` it applies the rule to everything that is written from now on and leaves the old rows alone. Then you can repair them without hurry and confirm the rule at the end:

```sql
ALTER TABLE order_items ADD CONSTRAINT not_too_many CHECK (quantity <= 100) NOT VALID;
INSERT INTO order_items VALUES (103, 3, 10, 200, 1500);
SELECT * FROM order_items WHERE quantity > 100;
UPDATE order_items SET quantity = 5 WHERE order_id = 103 AND line_number = 2;
ALTER TABLE order_items VALIDATE CONSTRAINT not_too_many;
```
```text
ALTER TABLE
ERROR:  new row for relation "order_items" violates check constraint "not_too_many"
DETAIL:  Failing row contains (103, 3, 10, 200, 1500).
 order_id | line_number | product_id | quantity | unit_price_cents
----------+-------------+------------+----------+------------------
      103 |           2 |         10 |      500 |             1500
(1 row)

UPDATE 1
ALTER TABLE
```

On a large table this has another merit. The first command takes a moment and `VALIDATE` lets others go on writing, whereas an ordinary `ADD CONSTRAINT` [blocks the table](https://www.postgresql.org/docs/18/sql-altertable.html) while it reads everything.

## Rules that nobody enforces

The line in the picture, stock plus sales equals deliveries, is still not declared anywhere. One could write triggers for it, but every correction of the stock would have to go through them. Many shops choose another way. They do not prevent the violation, they look for it every night:

```sql
SELECT p.product_id, p.stock, coalesce(sum(i.quantity), 0) AS sold, d.delivered
FROM products p
JOIN (VALUES (10, 8), (20, 11), (30, 0)) AS d (product_id, delivered) USING (product_id)
LEFT JOIN order_items i USING (product_id)
GROUP BY p.product_id, p.stock, d.delivered
HAVING p.stock + coalesce(sum(i.quantity), 0) <> d.delivered;
```
```text
 product_id | stock | sold | delivered
------------+-------+------+-----------
         10 |     5 |    8 |         8
(1 row)
```

The query has found the import, which added five copies to an order and did not touch the stock. (In a real shop the deliveries are a table, not a list in the query.) Write such a query for every invariant that is not a constraint, and let a job run it and raise an alarm. It is far cheaper to learn about a broken rule the next morning than at the end of the year.

## Where the word means something else

If someone says that a distributed database is "eventually consistent", this has nothing to do with the C in ACID. The question there is whether several copies of the same data agree, and when. All copies can agree on a negative stock, and a valid database can have a copy that lags behind. That other consistency is described in the notes on the [CAP theorem](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/06_cap_theorem.md) and on [eventual consistency](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/07_eventual_consistency.md).

There is also a limit in the other direction. A constraint keeps the data in line with the rule, not the rule in line with the world. If returned books are allowed one day, `quantity > 0` becomes an obstacle, and someone will work around it with a wrong entry. Declare what is true for as long as the shop exists, such as "a price is not negative". Keep what the management may change next month, such as the discount of the week, in the program or in a table of settings.

## Questions

<details>
<summary>1. Can you state "at most two open orders per customer" with constraints alone, without a trigger or a lock?</summary>

Yes, by turning the count into a place. Give the table a column `slot` with `CHECK (slot IN (1, 2))` and create a unique index on `(customer_id, slot)` with the condition `WHERE status = 'open'`. A customer then has two places for open orders, and a third order finds none. If two sessions take the same place at once, the index stops the second one, as it does for any duplicate. The program has to look for a free place and try the other one after an error. The trick works for small fixed numbers.

</details>

<details>
<summary>2. Somebody proposes to drop the column <code>stock</code> and to calculate it whenever it is needed, as deliveries minus sales. What becomes of the two invariants?</summary>

The line in the picture is then true by definition, because a number that is stored only once cannot contradict itself. But the other rule gets harder. "Not negative" is now a statement about a sum over many rows, so a `CHECK` cannot see it any more, and two sessions that both add up first and sell afterwards can break it together. You exchange a rule that nobody enforces for one that needs a lock. Many shops keep the column and compare it with the sum at night.

</details>

<details>
<summary>3. The web form already checks that the email address contains an @ and that the quantity is positive. Why check it in the database again?</summary>

The form protects the honest user from typing errors. It does not see the import from the warehouse, the script for the discount, the second program that will be written next year, or a request that was not sent by the form at all. The check in the form is there for a friendly message, the constraint for the data. They cost little, so have both.

</details>

<details>
<summary>4. After a night with the trigger that locks the customer's row, a large customer with 40 employees complains that orders are slow. Why, and what can be done?</summary>

All 40 people order under one customer number, so each of their transactions waits for the row that the one before has locked, until its commit. Keep these transactions short and insert the order as late as possible in them, since the lock is taken at the `INSERT`. If that is not enough, ask whether the rule was meant for this customer in the first place. The two places from the first question would make them wait in the same way when they try for the same place.

</details>
