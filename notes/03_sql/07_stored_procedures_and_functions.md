# Stored Procedures and Functions

Three programs in the bookshop work out what an order costs: the web page, the program that prints the invoices, and a script for the accounts. All three add up quantity times price. Last month the script had a mistake in it, and for a week the accounts and the invoices did not agree.

The rule "this is what an order costs" should exist once. One place for it is the database itself. A piece of SQL that is stored there under a name and can be called is a **stored routine**. There are two kinds: a **function** gives an answer and is used inside a query, a **procedure** does something and is called on its own. This note writes one of each and shows where they surprise their authors. The examples run in PostgreSQL. A few are repeated in MySQL, because it behaves differently in one important point.

## An answer with a name

<!-- run: postgres -->
```sql
CREATE FUNCTION order_total(p_order_id INTEGER) RETURNS BIGINT
LANGUAGE sql STABLE
RETURN (SELECT sum(quantity * unit_price_cents) FROM order_items WHERE order_id = p_order_id);

SELECT order_id, status, order_total(order_id) AS cents FROM orders ORDER BY order_id;
```
```text
CREATE FUNCTION
 order_id |  status   | cents
----------+-----------+-------
      101 | completed |  5500
      102 | open      |  1500
      103 | completed |  5000
(3 rows)
```

The function takes one argument, the **parameter** `p_order_id`, and returns a `BIGINT`, a large integer. Its body is an ordinary query in which the parameter stands like a value. (`STABLE` is a promise that we shall come to.) From now on every program can ask for `order_total(101)`, and if the rule changes, it is changed here.

What does it answer for an order that does not exist?

```sql
SELECT order_total(999) AS no_such_order, order_total(999) IS NULL AS missing;
```
```text
 no_such_order | missing
---------------+---------
               | t
(1 row)
```

`NULL`, because a sum over no rows is `NULL`. That is a good answer here. A `COALESCE(..., 0)` in the function would look tidier, but then a mistyped number would look like an order that costs nothing. Whatever you choose, write it down next to the function, because the callers will not read the code.

## Twelve thousand for everybody

Why does the parameter have the odd name `p_order_id`? A colleague finds it ugly and writes her own version:

```sql
CREATE FUNCTION order_total_2(order_id INTEGER) RETURNS BIGINT
LANGUAGE sql STABLE
RETURN (SELECT sum(quantity * unit_price_cents) FROM order_items WHERE order_id = order_id);

SELECT order_id, order_total_2(order_id) AS cents FROM orders ORDER BY order_id;
```
```text
CREATE FUNCTION
 order_id | cents
----------+-------
      101 | 12000
      102 | 12000
      103 | 12000
(3 rows)
```

Every order costs 120 dollars, which is the sum of all lines in the shop. `order_id` could be the column or the parameter, and in this language the column wins. So the condition compares the column with itself and is true for every line.

![The four order lines and the condition for the call with 101. With the name order_id each line is compared with itself and all four pass. With p_order_id only the two lines of order 101 pass](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/03_sql/07_stored_procedures_and_functions_names.svg)

There was no warning. In MySQL the same function gives 12,000 as well, for the opposite reason: there the parameter wins on both sides. So keep the two apart, with a prefix such as `p_`. PostgreSQL's second language, PL/pgSQL, which we use below, refuses the ambiguous name with an error.

## What a call costs

To see what functions do to the speed, the shop gets 100,000 more orders, each with one line:

```sql
INSERT INTO orders SELECT 1000 + n, 1 + n % 3, DATE '2025-02-01' + n / 1000, 'completed' FROM generate_series(1, 100000) AS n;
INSERT INTO order_items SELECT 1000 + n, 1, 10, 1, 1500 FROM generate_series(1, 100000) AS n;
CREATE INDEX orders_by_customer ON orders (customer_id);
VACUUM ANALYZE orders, order_items;
```

What did all orders cost together? Once with the function, once with a join. `EXPLAIN ANALYZE` runs the query and shows [how it was done](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/07_execution_plans_statistics_and_cardinality.md):

<!-- run: postgres varies: /actual time=\S+/ /Time: \S+ ms/ /shared hit=\d\d\b/ -->
```sql
EXPLAIN (ANALYZE, COSTS OFF)
SELECT sum(order_total(order_id)) FROM orders;

EXPLAIN (ANALYZE, COSTS OFF)
SELECT sum(i.quantity * i.unit_price_cents) FROM orders AS o JOIN order_items AS i ON i.order_id = o.order_id;
```
```text
                                 QUERY PLAN
-----------------------------------------------------------------------------
 Aggregate (actual time=2186.441..2186.441 rows=1.00 loops=1)
   Buffers: shared hit=300664
   ->  Seq Scan on orders (actual time=0.005..28.576 rows=100003.00 loops=1)
         Buffers: shared hit=637
 Planning:
   Buffers: shared hit=22
 Planning Time: 0.138 ms
 Execution Time: 2186.454 ms
(8 rows)

                                        QUERY PLAN
-------------------------------------------------------------------------------------------
 Aggregate (actual time=110.155..110.156 rows=1.00 loops=1)
   Buffers: shared hit=1274
   ->  Hash Join (actual time=40.761..99.736 rows=100004.00 loops=1)
         Hash Cond: (i.order_id = o.order_id)
         Buffers: shared hit=1274
         ->  Seq Scan on order_items i (actual time=0.005..7.064 rows=100004.00 loops=1)
               Buffers: shared hit=637
         ->  Hash (actual time=40.667..40.668 rows=100003.00 loops=1)
               Buckets: 131072  Batches: 1  Memory Usage: 4540kB
               Buffers: shared hit=637
               ->  Seq Scan on orders o (actual time=0.005..13.087 rows=100003.00 loops=1)
                     Buffers: shared hit=637
 Planning:
   Buffers: shared hit=33
 Planning Time: 0.218 ms
 Execution Time: 110.186 ms
(16 rows)
```

`Buffers` counts the pages of 8 kB that were looked at. The join reads each of the two tables once. The function reads about 300,000 pages, because it is called once for each row and each time looks for the lines of one order, three pages per call. The optimizer cannot help. For it the function is a closed box, and the plan does not even show what happens inside. For a page with one order that does not matter. In a report over all orders, write the join.

Sometimes a function is called far more often than its author thinks. This one tells which customer is logged in; the web program has stored the number in a setting:

<!-- run: postgres varies: /actual time=\S+/ /Time: \S+ ms/ -->
```sql
CREATE FUNCTION this_customer() RETURNS INTEGER LANGUAGE plpgsql
AS $$ BEGIN RETURN current_setting('shop.customer'); END $$;

SET track_functions = 'pl';
SET shop.customer = '99';
EXPLAIN (ANALYZE, COSTS OFF, BUFFERS OFF) SELECT * FROM orders WHERE customer_id = this_customer();
SELECT pg_stat_force_next_flush();
SELECT funcname, calls FROM pg_stat_user_functions;
```
```text
CREATE FUNCTION
SET
SET
                             QUERY PLAN
---------------------------------------------------------------------
 Seq Scan on orders (actual time=176.639..176.640 rows=0.00 loops=1)
   Filter: (customer_id = this_customer())
   Rows Removed by Filter: 100003
 Planning Time: 0.061 ms
 Execution Time: 176.663 ms
(5 rows)

 pg_stat_force_next_flush
--------------------------

(1 row)

   funcname    | calls
---------------+--------
 this_customer | 100003
(1 row)
```

There is an index on `customer_id`, and it was not used. The function was called 100,003 times, once per order, and returned 99 every time. PostgreSQL has to assume that it might return something else at each call, because the author has not said anything else. A promise changes that:

```sql
ALTER FUNCTION this_customer STABLE;
SELECT pg_stat_reset_single_function_counters('this_customer'::regproc);
EXPLAIN (ANALYZE, COSTS OFF, BUFFERS OFF) SELECT * FROM orders WHERE customer_id = this_customer();
SELECT pg_stat_force_next_flush();
SELECT funcname, calls FROM pg_stat_user_functions;
```
```text
ALTER FUNCTION
 pg_stat_reset_single_function_counters
----------------------------------------

(1 row)

                                         QUERY PLAN
--------------------------------------------------------------------------------------------
 Index Scan using orders_by_customer on orders (actual time=0.053..0.054 rows=0.00 loops=1)
   Index Cond: (customer_id = this_customer())
   Index Searches: 1
 Planning Time: 0.129 ms
 Execution Time: 0.062 ms
(5 rows)

 pg_stat_force_next_flush
--------------------------

(1 row)

   funcname    | calls
---------------+-------
 this_customer |     2
(1 row)
```

Two calls, one by the planner for its estimate and one for the index. There are [three such labels](https://www.postgresql.org/docs/18/xfunc-volatility.html). `VOLATILE` is the default and promises nothing. `STABLE` says that within one statement the same arguments give the same answer, which is true for everything that only reads tables. `IMMUTABLE` says "always and forever", as for a pure calculation. PostgreSQL believes you without checking. A function that reads a table and calls itself `IMMUTABLE` can put old answers into an index, where they stay.

![Pages read for the sum of all orders and number of calls for one search, on logarithmic scales: the function reads over 200 times as many pages as the join, and without the label STABLE it is called 100,003 times instead of 2](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/03_sql/07_stored_procedures_and_functions_calls.svg)

## A function that returns rows

A function can also return a table and then stands in `FROM`. It is like a view with a parameter:

<!-- run: postgres -->
```sql
CREATE FUNCTION orders_of(p_customer_id INTEGER) RETURNS TABLE (order_id INTEGER, order_date DATE, cents BIGINT)
LANGUAGE sql STABLE
BEGIN ATOMIC
    SELECT o.order_id, o.order_date, sum(i.quantity * i.unit_price_cents)
    FROM orders AS o JOIN order_items AS i ON i.order_id = o.order_id
    WHERE o.customer_id = p_customer_id
    GROUP BY o.order_id;
END;

SELECT * FROM orders_of(2) WHERE cents > 1500;
```
```text
CREATE FUNCTION
 order_id | order_date | cents
----------+------------+-------
      103 | 2025-01-12 |  5000
(1 row)
```

Such functions, if they are written in plain SQL and `STABLE`, are not closed boxes. PostgreSQL puts their query into yours, as it does with a view, and optimizes both together.

## A purchase in one call

Now a routine that does something. A sale takes three statements and a decision. PL/pgSQL adds variables, `IF`, loops and errors to SQL:

```sql
CREATE PROCEDURE sell(p_order_id INTEGER, p_customer_id INTEGER, p_product_id INTEGER)
LANGUAGE plpgsql AS $$
DECLARE
    price INTEGER;
BEGIN
    UPDATE products SET stock = stock - 1 WHERE product_id = p_product_id AND stock >= 1
    RETURNING price_cents INTO price;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'book % is sold out or does not exist', p_product_id;
    END IF;
    INSERT INTO orders VALUES (p_order_id, p_customer_id, '2025-01-13');
    INSERT INTO order_items VALUES (p_order_id, 1, p_product_id, 1, price);
END $$;

CALL sell(104, 3, 10);
CALL sell(105, 3, 30);
CALL sell(105, 99, 10);
SELECT product_id, stock FROM products ORDER BY product_id;
```
```text
CREATE PROCEDURE
CALL
ERROR:  book 30 is sold out or does not exist
CONTEXT:  PL/pgSQL function sell(integer,integer,integer) line 8 at RAISE
ERROR:  insert or update on table "orders" violates foreign key constraint "orders_customer_id_fkey"
DETAIL:  Key (customer_id)=(99) is not present in table "customers".
CONTEXT:  SQL statement "INSERT INTO orders VALUES (p_order_id, p_customer_id, '2025-01-13')"
PL/pgSQL function sell(integer,integer,integer) line 10 at SQL statement
 product_id | stock
------------+-------
         10 |     4
         20 |     8
         30 |     0
(3 rows)
```

Carol has bought book 10, and the stock went from 5 to 4. Book 30 is sold out: the `UPDATE` found no row, `FOUND` was false, and the procedure has made an error out of it. Without this `IF` it would have written an order for a book that is not there. The third call names a customer 99. The error came at the first `INSERT`, after the stock had already been lowered, and yet the stock is still 4. The whole `CALL` is one statement, and a statement happens [completely or not at all](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/02_atomicity.md#a-single-statement-is-atomic-too).

In MySQL that is not so. The same procedure, the same call with customer 99:

<!-- run: mysql -->
```sql
DELIMITER //
CREATE PROCEDURE sell(p_order_id INTEGER, p_customer_id INTEGER, p_product_id INTEGER)
BEGIN
    UPDATE products SET stock = stock - 1 WHERE product_id = p_product_id AND stock >= 1;
    IF ROW_COUNT() = 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'sold out or does not exist';
    END IF;
    INSERT INTO orders VALUES (p_order_id, p_customer_id, '2025-01-13', 'open');
    INSERT INTO order_items
        SELECT p_order_id, 1, product_id, 1, price_cents FROM products WHERE product_id = p_product_id;
END //
DELIMITER ;

CALL sell(105, 99, 10);
SELECT product_id, stock FROM products ORDER BY product_id;
```
```text
Query OK, 0 rows affected

ERROR 1452 (23000): Cannot add or update a child row: a foreign key constraint fails (`shop`.`orders`, CONSTRAINT `orders_ibfk_1` FOREIGN KEY (`customer_id`) REFERENCES `customers` (`customer_id`))

+------------+-------+
| product_id | stock |
+------------+-------+
|         10 |     4 |
|         20 |     8 |
|         30 |     0 |
+------------+-------+
3 rows in set
```

The order was refused, and one copy of book 10 has disappeared from the stock. In MySQL a `CALL` is not one unit. Each statement inside it is committed by itself, if no transaction is open. So the procedure must take care of that, with a transaction and a handler that rolls back and passes the error on:

```sql
DROP PROCEDURE sell;
DELIMITER //
CREATE PROCEDURE sell(p_order_id INTEGER, p_customer_id INTEGER, p_product_id INTEGER)
BEGIN
    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;
    START TRANSACTION;
    UPDATE products SET stock = stock - 1 WHERE product_id = p_product_id AND stock >= 1;
    INSERT INTO orders VALUES (p_order_id, p_customer_id, '2025-01-13', 'open');
    INSERT INTO order_items
        SELECT p_order_id, 1, product_id, 1, price_cents FROM products WHERE product_id = p_product_id;
    COMMIT;
END //
DELIMITER ;

CALL sell(105, 99, 10);
SELECT product_id, stock FROM products WHERE product_id = 10;
```
```text
Query OK, 0 rows affected

Query OK, 0 rows affected

ERROR 1452 (23000): Cannot add or update a child row: a foreign key constraint fails (`shop`.`orders`, CONSTRAINT `orders_ibfk_1` FOREIGN KEY (`customer_id`) REFERENCES `customers` (`customer_id`))

+------------+-------+
| product_id | stock |
+------------+-------+
|         10 |     4 |
+------------+-------+
1 row in set
```

Now the stock stays at 4, the value that the first version had left behind. (`DELIMITER` only tells the client that a semicolon does not end the procedure. The check for sold-out books is left out here to keep it short.) The price of this solution is that the procedure can no longer be part of a larger transaction, since its `START TRANSACTION` would [commit what came before](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/05_transaction_control_language_tcl.md#a-transaction-in-a-transaction).

## Who commits?

The `BEGIN` and `END` in PL/pgSQL only hold the code together, like brackets. They have nothing to do with the `BEGIN` of a transaction. The caller decides whether the sale is committed. In PostgreSQL a procedure may contain a `COMMIT`, a function never. This is useful for long cleaning jobs that should not lock a million rows until the end. Here open orders from before this year are cancelled, a batch at a time:

<!-- run: postgres -->
```sql
INSERT INTO orders VALUES (90, 3, '2024-11-30', 'open');
CREATE PROCEDURE cancel_old_orders(p_batch INTEGER) LANGUAGE plpgsql AS $$
BEGIN
    LOOP
        UPDATE orders SET status = 'cancelled' WHERE order_id IN
            (SELECT order_id FROM orders WHERE status = 'open' AND order_date < '2025-01-01' LIMIT p_batch);
        EXIT WHEN NOT FOUND;
        COMMIT;
    END LOOP;
END $$;

BEGIN;
CALL cancel_old_orders(100);
ROLLBACK;
CALL cancel_old_orders(100);
```
```text
INSERT 0 1
CREATE PROCEDURE
BEGIN
ERROR:  invalid transaction termination
CONTEXT:  PL/pgSQL function cancel_old_orders(integer) line 7 at COMMIT
ROLLBACK
CALL
```

The first call fails, because the procedure must not end a transaction that somebody else has begun. Many drivers open one without being asked, and then such a procedure works in `psql` and not in the program.

## A door with a guard

Emil from [accounting](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/04_data_control_language_dcl.md) may not change orders. But he should be able to mark one as completed when the money has arrived. A routine runs with the rights of the person who calls it, unless it is marked `SECURITY DEFINER`. Then it runs with the rights of its owner:

```sql
CREATE ROLE emil LOGIN;
CREATE PROCEDURE mark_as_paid(p_order_id INTEGER)
LANGUAGE sql SECURITY DEFINER SET search_path = public, pg_temp AS $$
    UPDATE orders SET status = 'completed' WHERE order_id = p_order_id AND status = 'open';
$$;
```

```console
$ psql -U emil -c "UPDATE orders SET status = 'completed'"
ERROR:  permission denied for table orders
$ psql -U emil -c "CALL mark_as_paid(102)"
CALL
```

Emil got through the door although nobody has granted him anything. PostgreSQL allows *everybody* to execute a new routine. With `SECURITY DEFINER` that is rarely what you want, so take the right away from `PUBLIC` and give it to a role:

```sql
REVOKE EXECUTE ON PROCEDURE mark_as_paid FROM PUBLIC;
GRANT EXECUTE ON PROCEDURE mark_as_paid TO emil;
```

The fixed `search_path` is the second precaution. The body is looked up at every call, and without the setting Emil could create a temporary table `orders` of his own. The routine would then change that one, with the owner's rights, and report success. And if a routine builds a statement from text with `EXECUTE`, all the dangers of [pasted values](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/05_accessing_database_in_code.md#values-are-not-text) return, now with the owner's rights.

## The new version that nobody calls

Order numbers are getting large, so `order_total` shall accept a `BIGINT` and, while we are at it, return 0 instead of `NULL`. There is `CREATE OR REPLACE`:

```sql
CREATE OR REPLACE FUNCTION order_total(p_order_id BIGINT) RETURNS BIGINT
LANGUAGE sql STABLE
RETURN (SELECT coalesce(sum(quantity * unit_price_cents), 0) FROM order_items WHERE order_id = p_order_id);

SELECT order_total(999) AS no_such_order;
\df order_total
```
```text
CREATE FUNCTION
 no_such_order
---------------

(1 row)

                          List of functions
 Schema |    Name     | Result data type | Argument data types | Type
--------+-------------+------------------+---------------------+------
 public | order_total | bigint           | p_order_id bigint   | func
 public | order_total | bigint           | p_order_id integer  | func
(2 rows)
```

Still nothing in the answer. In PostgreSQL a function is identified by its name *and* the types of its arguments. There are two now, and for the integer 999 the old one fits better. This is called **overloading** and is sometimes useful, but not here. The way to change an interface is to drop the old version explicitly, `DROP FUNCTION order_total(INTEGER)`, in the same transaction.

Routines are part of the program, although they live in the database. Keep their source in version control with the [migrations](https://github.com/djeada/Databases-Notes/blob/main/notes/14_orm/03_schema_migrations.md), test them, and think of the moment in which the old program meets the new routine.

## In other databases

SQL Server has procedures and functions in its own language, T-SQL, and calls procedures with [`EXEC`](https://learn.microsoft.com/en-us/sql/t-sql/language-elements/execute-transact-sql). SQLite has neither, because it has no server on which they could run. Instead the program can lend it a function of its own:

<!-- run: sqlite -->
```python
import sqlite3

db = sqlite3.connect("shop.db")
db.create_function("dollars", 1, lambda cents: f"{cents // 100}.{cents % 100:02d} dollars", deterministic=True)
for row in db.execute("SELECT title, dollars(price_cents) FROM products"):
    print(row)
```
```text
('Database Basics', '15.00 dollars')
('SQL Practice', '25.00 dollars')
('History of Computing', '18.00 dollars')
```

This function exists only in this one connection. Another program that opens the same file does not know it.

## When is it worth it?

A routine is worth it when several programs need the same rule and at least one of them is not under your control, when a door with a guard is needed, or when a job would otherwise send thousands of small statements over a [slow network](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/08_connection_pooling_batching_and_n_plus_one.md). It is not faster merely because it is "stored": the same query takes the same plan. If there is one program, the rule is at home in its code, where the tests and the tools are better. And if the routine only wraps one query without parameters, a [view](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/06_joins_subqueries_and_views.md) does the same and stays open for the optimizer.

## Questions

<details>
<summary>1. A report calls <code>order_total(order_id)</code> for the 40 orders of one day, another one for all 100,003 orders of the year. For which of them would you replace the function by a join?</summary>

For the second. A call looks at three pages, so 40 calls cost 120 pages, which nobody will notice, and the rule stays in one place. For all orders it is 300,000 pages against 1,300. If the rule is needed there as well, put it into a view with one row per order, and let both the report and the function read the view.

</details>

<details>
<summary>2. The procedure <code>sell</code> first reads the stock into a variable, then checks it with <code>IF</code>, then writes the new value. Is that as good as the version in this note?</summary>

Not if two customers buy at the same time. Both calls can read a stock of 1 and both go on. That the code runs inside the database does not change this; the two calls are still two transactions. The version here lets one `UPDATE` check and change the row. More about it in the note on [double booking](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/04_double_booking_problem.md).

</details>

<details>
<summary>3. <code>order_total</code> is marked <code>IMMUTABLE</code>, and somebody creates an index on <code>orders (order_total(order_id))</code> in order to find expensive orders quickly. What happens when a line is added to an order?</summary>

Nothing, and that is the problem. The index on `orders` is updated when the row in `orders` changes, but the new line is in `order_items`. The index goes on saying what the order cost before, and a search for orders over 100 dollars misses it. With the honest label `STABLE`, PostgreSQL refuses to build such an index in the first place.

</details>

<details>
<summary>4. Why does the MySQL version use <code>RESIGNAL</code> after the <code>ROLLBACK</code>?</summary>

A handler that only rolls back has dealt with the error as far as MySQL is concerned, and the `CALL` reports success. The program would show a confirmation for an order that does not exist. `RESIGNAL` passes the original error on to the caller.

</details>
