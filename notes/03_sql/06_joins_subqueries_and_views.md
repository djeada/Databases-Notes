# Joins, Subqueries, and Views

For its birthday the shop wants to thank its customers, all of them, with a card that says how many orders they have made and how much they have spent. The names are in `customers`, the orders in `orders`, the amounts in `order_items`. So the tables have to be combined.

The first attempt will forget Carol. The second will tell somebody an amount that is twice as high as it should be. Neither gives an error. This note explains how a combination of tables is worked out, so that you can say beforehand which rows will come out, and how often.

## Every pair that fits

Put every customer next to every order. Three customers and three orders make nine pairs. SQL calls that a `CROSS JOIN`, and next to each pair we ask whether the order belongs to the customer:

<!-- run: sqlite -->
```sql
SELECT c.name, c.customer_id AS customer, o.customer_id AS buyer, o.order_id,
       c.customer_id = o.customer_id AS fits
FROM customers AS c CROSS JOIN orders AS o;
```
```text
╭───────┬──────────┬───────┬──────────┬──────╮
│ name  │ customer │ buyer │ order_id │ fits │
╞═══════╪══════════╪═══════╪══════════╪══════╡
│ Alice │        1 │     1 │      101 │    1 │
│ Alice │        1 │     1 │      102 │    1 │
│ Alice │        1 │     2 │      103 │    0 │
│ Bob   │        2 │     1 │      101 │    0 │
│ Bob   │        2 │     1 │      102 │    0 │
│ Bob   │        2 │     2 │      103 │    1 │
│ Carol │        3 │     1 │      101 │    0 │
│ Carol │        3 │     1 │      102 │    0 │
│ Carol │        3 │     2 │      103 │    0 │
╰───────┴──────────┴───────┴──────────┴──────╯
```

Most pairs are nonsense. Alice has nothing to do with order 103. If you keep only the pairs that fit, you have a **join**:

```sql
SELECT c.name, o.order_id, o.order_date
FROM customers AS c
JOIN orders AS o ON o.customer_id = c.customer_id;
```
```text
╭───────┬──────────┬────────────╮
│ name  │ order_id │ order_date │
╞═══════╪══════════╪════════════╡
│ Alice │      101 │ 2025-01-10 │
│ Alice │      102 │ 2025-01-12 │
│ Bob   │      103 │ 2025-01-12 │
╰───────┴──────────┴────────────╯
```

That is all there is to it. A join returns one row for every *pair* that satisfies the condition after `ON`. (`c` and `o` are short names for the tables.) The database does not really go through all pairs, it has [faster ways](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/07_execution_plans_statistics_and_cardinality.md), but the result is the same. And two things follow at once. Alice appears twice, because she is in two pairs. Carol does not appear, because she is in none.

![A grid with the customers as rows and the orders as columns. Three of the nine cells fit: Alice with 101 and 102, Bob with 103. Carol's row is empty; a LEFT JOIN adds a cell with NULL for her](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/03_sql/06_joins_subqueries_and_views_pairs.svg)

If you forget the condition, you get all pairs. In a shop with 50,000 customers and a million orders that would be $50{,}000\cdot1{,}000{,}000=5\cdot10^{10}$ rows. The old way of writing a join, `FROM customers, orders WHERE ...`, makes this mistake easy, so write `JOIN ... ON`.

## Carol without an order

All customers should get a card. A `LEFT JOIN` keeps every row of the table on the left. If no partner is found, the columns of the right table are filled with `NULL`:

```sql
SELECT c.name, o.order_id, o.status
FROM customers AS c
LEFT JOIN orders AS o ON o.customer_id = c.customer_id;
```
```text
╭───────┬──────────┬───────────╮
│ name  │ order_id │  status   │
╞═══════╪══════════╪═══════════╡
│ Alice │      101 │ completed │
│ Alice │      102 │ open      │
│ Bob   │      103 │ completed │
│ Carol │ NULL     │ NULL      │
╰───────┴──────────┴───────────╯
```

This `NULL` is not in any table. It only says "no partner". So `WHERE o.order_id IS NULL` after a left join finds the customers who have never ordered.

Now the shop wants to print the open orders on the card, for those who have one. The obvious thing is to add a condition at the end:

```sql
SELECT c.name, o.order_id, o.status
FROM customers AS c
LEFT JOIN orders AS o ON o.customer_id = c.customer_id
WHERE o.status = 'open';
```
```text
╭───────┬──────────┬────────╮
│ name  │ order_id │ status │
╞═══════╪══════════╪════════╡
│ Alice │      102 │ open   │
╰───────┴──────────┴────────╯
```

Bob and Carol have vanished, and the `LEFT` might as well not be there. The order of the steps explains it. First the join is worked out, with a row for Carol that has the status `NULL`. Then `WHERE` tests each row, and [`NULL = 'open'` is not true](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/01_intro_to_sql.md#values-that-are-missing). The condition belongs to the question which *pairs* fit, and so it belongs into the `ON`:

```sql
SELECT c.name, o.order_id, o.status
FROM customers AS c
LEFT JOIN orders AS o ON o.customer_id = c.customer_id AND o.status = 'open';
```
```text
╭───────┬──────────┬────────╮
│ name  │ order_id │ status │
╞═══════╪══════════╪════════╡
│ Alice │      102 │ open   │
│ Bob   │ NULL     │ NULL   │
│ Carol │ NULL     │ NULL   │
╰───────┴──────────┴────────╯
```

![Two ways for the same condition. In WHERE it is applied to the four rows of the finished join and crosses out three. In ON it is applied to the pairs, and customers without a pair get a row with NULL afterwards](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/03_sql/06_joins_subqueries_and_views_where.svg)

As a rule of thumb: after a `LEFT JOIN`, conditions on the right table go into `ON`, and conditions on the left table into `WHERE`. If the right table does stand in `WHERE`, it should be with `IS NULL`.

## The money that was counted twice

Alice has paid order 101 in two parts, 4000 and 1500 cents. Bob has paid at once. The bookkeeper wants to see for each order what was bought and what was paid:

```sql
CREATE TABLE payments (payment_id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL REFERENCES orders, cents INTEGER NOT NULL);
INSERT INTO payments VALUES (1, 101, 4000), (2, 101, 1500), (3, 103, 5000);

SELECT o.order_id, SUM(i.quantity * i.unit_price_cents) AS bought, SUM(p.cents) AS paid
FROM orders AS o
JOIN order_items AS i ON i.order_id = o.order_id
LEFT JOIN payments AS p ON p.order_id = o.order_id
GROUP BY o.order_id
ORDER BY o.order_id;
```
```text
╭──────────┬────────┬───────╮
│ order_id │ bought │ paid  │
╞══════════╪════════╪═══════╡
│      101 │  11000 │ 11000 │
│      102 │   1500 │ NULL  │
│      103 │   5000 │  5000 │
╰──────────┴────────┴───────╯
```

According to this, Alice has bought books for 110 dollars and has paid 110 dollars. Both numbers are wrong, and they even agree with each other. Look at the rows before they are added up:

```sql
SELECT o.order_id, i.line_number, i.quantity * i.unit_price_cents AS cents_of_line, p.payment_id, p.cents AS cents_paid
FROM orders AS o
JOIN order_items AS i ON i.order_id = o.order_id
LEFT JOIN payments AS p ON p.order_id = o.order_id
WHERE o.order_id = 101;
```
```text
╭──────────┬─────────────┬───────────────┬────────────┬────────────╮
│ order_id │ line_number │ cents_of_line │ payment_id │ cents_paid │
╞══════════╪═════════════╪═══════════════╪════════════╪════════════╡
│      101 │           1 │          3000 │          1 │       4000 │
│      101 │           1 │          3000 │          2 │       1500 │
│      101 │           2 │          2500 │          1 │       4000 │
│      101 │           2 │          2500 │          2 │       1500 │
╰──────────┴─────────────┴───────────────┴────────────┴────────────╯
```

The order has two lines and two payments. Lines and payments have nothing to do with each other, except that they belong to the same order, and so every line is paired with every payment. That makes $2\cdot2=4$ rows, each line occurs twice, and each payment occurs twice. With three lines and four payments the purchase would be counted four times and the payments three times.

![Two order lines and two payments of order 101 make four pairs. Adding up the rows of the join gives 11000 for both; adding up each table first gives 5500 and 5500](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/03_sql/06_joins_subqueries_and_views_twice.svg)

`DISTINCT` is no cure. `SUM(DISTINCT p.cents)` counts equal amounts only once, and then two payments of 2750 are one. The cure is to add up first and to join afterwards, when each side has only one row per order. A `WITH` gives an intermediate result a name for the rest of the statement, a so-called **common table expression** or CTE:

```sql
WITH bought AS (
    SELECT order_id, SUM(quantity * unit_price_cents) AS cents FROM order_items GROUP BY order_id
), paid AS (
    SELECT order_id, SUM(cents) AS cents FROM payments GROUP BY order_id
)
SELECT o.order_id, b.cents AS bought, COALESCE(p.cents, 0) AS paid
FROM orders AS o
LEFT JOIN bought AS b ON b.order_id = o.order_id
LEFT JOIN paid AS p ON p.order_id = o.order_id
ORDER BY o.order_id;
```
```text
╭──────────┬────────┬──────╮
│ order_id │ bought │ paid │
╞══════════╪════════╪══════╡
│      101 │   5500 │ 5500 │
│      102 │   1500 │    0 │
│      103 │   5000 │ 5000 │
╰──────────┴────────┴──────╯
```

So before every join, ask one question: how many partners can a row have at most? If you follow a foreign key to its table, from the order to its customer, it is one, and the number of rows cannot grow. In the other direction it can be many. One such "many" in a query is fine. With two independent ones, the sums are wrong.

The birthday cards can now be printed. They need the orders of each customer *counted* without counting lines, so the amounts are added up per order first:

```sql
WITH totals AS (
    SELECT order_id, SUM(quantity * unit_price_cents) AS cents FROM order_items GROUP BY order_id
)
SELECT c.name, COUNT(o.order_id) AS orders, COALESCE(SUM(t.cents), 0) AS cents
FROM customers AS c
LEFT JOIN orders AS o ON o.customer_id = c.customer_id
LEFT JOIN totals AS t ON t.order_id = o.order_id
GROUP BY c.customer_id, c.name
ORDER BY c.customer_id;
```
```text
╭───────┬────────┬───────╮
│ name  │ orders │ cents │
╞═══════╪════════╪═══════╡
│ Alice │      2 │  7000 │
│ Bob   │      1 │  5000 │
│ Carol │      0 │     0 │
╰───────┴────────┴───────╯
```

`COUNT(o.order_id)` counts the rows in which there is an order. `COUNT(*)` would give Carol a 1, for the row that says she has none.

## Is there one at all?

Often you do not want to see the partner, only whether it exists. Who has ordered something? With a join Alice comes out twice. `EXISTS` asks a question that can only be answered with yes or no:

```sql
SELECT c.name FROM customers AS c
WHERE EXISTS (SELECT 1 FROM orders AS o WHERE o.customer_id = c.customer_id);
```
```text
╭───────╮
│ name  │
╞═══════╡
│ Alice │
│ Bob   │
╰───────╯
```

A query inside another one is called a **subquery**. This one is **correlated**, because it uses `c.customer_id` from the row outside, and in thought it is worked out anew for each customer. What stands after its `SELECT` does not matter. `NOT EXISTS` gives the opposite, Carol.

For the opposite there is also `NOT IN`, and it has a trap that is worth knowing. The shop keeps a list of people who do not want any mail. One of them has written from an address that belongs to no customer, so there the number is missing:

```sql
CREATE TABLE no_mail (customer_id INTEGER, email TEXT);
INSERT INTO no_mail VALUES (2, 'bob@example.com'), (NULL, 'someone@example.com');
SELECT name FROM customers WHERE customer_id NOT IN (SELECT customer_id FROM no_mail);
```
```text
╭──────╮
│ name │
╘══════╛
```

Nobody gets a card. For Alice the condition says "1 is not 2, *and* 1 is not the missing number". The first is true, the second unknown, so together they are unknown, and she does not pass. A single `NULL` in the list is enough to empty the result for everybody. `NOT EXISTS` looks for a row that fits, finds none for Alice, and is done:

```sql
SELECT c.name FROM customers AS c
WHERE NOT EXISTS (SELECT 1 FROM no_mail AS n WHERE n.customer_id = c.customer_id);
```
```text
╭───────╮
│ name  │
╞═══════╡
│ Alice │
│ Carol │
╰───────╯
```

`IN` without `NOT` is harmless. For the opposite, get used to `NOT EXISTS`.

## A query as a value

A subquery that returns one row with one column can stand wherever a value can. Which books cost more than the average?

```sql
SELECT title, price_cents, (SELECT ROUND(AVG(price_cents)) FROM products) AS average
FROM products
WHERE price_cents > (SELECT AVG(price_cents) FROM products);
```
```text
╭──────────────┬─────────────┬─────────╮
│    title     │ price_cents │ average │
╞══════════════╪═════════════╪═════════╡
│ SQL Practice │        2500 │  1933.0 │
╰──────────────┴─────────────┴─────────╯
```

But are you sure that it is one row? Here somebody wants to show each customer with *the* order, and Alice has two:

```sql
SELECT c.name, (SELECT o.order_id FROM orders AS o WHERE o.customer_id = c.customer_id) AS the_order
FROM customers AS c;
```
```text
╭───────┬───────────╮
│ name  │ the_order │
╞═══════╪═══════════╡
│ Alice │       101 │
│ Bob   │       103 │
│ Carol │ NULL      │
╰───────┴───────────╯
```

SQLite takes the first one that it finds and says nothing. PostgreSQL refuses to guess:

<!-- run: postgres -->
```sql
SELECT c.name, (SELECT o.order_id FROM orders AS o WHERE o.customer_id = c.customer_id) AS the_order
FROM customers AS c;
```
```text
ERROR:  more than one row returned by a subquery used as an expression
```

That is a gift, but a late one, because the error comes only when the first customer orders for the second time. Say what you mean: `MAX(o.order_id)`, or `ORDER BY ... LIMIT 1`. The latest order for *each* customer is a question of its own, with [several answers](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/11_window_functions.md).

## Rows without a partner on both sides

Emil has counted the books on the shelf and has written a list. Books may be missing in his list or in the database. A `FULL JOIN` keeps the rows without a partner from both tables:

<!-- run: sqlite -->
```sql
CREATE TABLE counted (product_id INTEGER PRIMARY KEY, copies INTEGER);
INSERT INTO counted VALUES (10, 5), (20, 7), (40, 2);
SELECT p.product_id AS in_database, p.stock, c.product_id AS on_shelf, c.copies
FROM products AS p
FULL JOIN counted AS c ON c.product_id = p.product_id
WHERE p.stock IS DISTINCT FROM c.copies;
```
```text
╭─────────────┬───────┬──────────┬────────╮
│ in_database │ stock │ on_shelf │ copies │
╞═════════════╪═══════╪══════════╪════════╡
│          20 │     8 │       20 │      7 │
│          30 │     0 │ NULL     │ NULL   │
│ NULL        │ NULL  │       40 │      2 │
╰─────────────┴───────┴──────────┴────────╯
```

One copy of book 20 is missing, book 30 has not been counted, and book 40 stands on the shelf without being in the database. `IS DISTINCT FROM` is a "not equal" that treats `NULL` like a value, which is what we need here. MySQL has neither of the two. There one combines a left join with a second one in the other direction by `UNION ALL`. A `RIGHT JOIN` keeps the rows of the right table and is the same as a left join with the tables exchanged.

A table can also be joined with itself. Which books were bought together in one order?

```sql
SELECT a.product_id AS book, b.product_id AS together_with, a.order_id
FROM order_items AS a
JOIN order_items AS b ON b.order_id = a.order_id AND b.product_id > a.product_id;
```
```text
╭──────┬───────────────┬──────────╮
│ book │ together_with │ order_id │
╞══════╪═══════════════╪══════════╡
│   10 │            20 │      101 │
╰──────┴───────────────┴──────────╯
```

The two short names are necessary here, for they stand for two different rows of the same table. The `>` avoids pairs of a book with itself and avoids that each pair comes twice.

If both tables use the same column name, `USING (order_id)` is a shorter form of `ON`. There is an even shorter one, `NATURAL JOIN`, which picks *all* columns with equal names. Do not use it. Today it joins `orders` and `payments` by `order_id`. If somebody adds a column `status` to `payments` next year, it will also demand that the two states be equal, and the result changes although nobody has touched the query.

## A name for a query

The sum per order has now been written several times. A **view** stores the query under a name, and from then on it can be used like a table:

```sql
CREATE VIEW order_totals AS
SELECT order_id, SUM(quantity * unit_price_cents) AS total_cents
FROM order_items
GROUP BY order_id;

UPDATE order_items SET quantity = 3 WHERE order_id = 102;
SELECT * FROM order_totals ORDER BY order_id;
```
```text
╭──────────┬─────────────╮
│ order_id │ total_cents │
╞══════════╪═════════════╡
│      101 │        5500 │
│      102 │        4500 │
│      103 │        5000 │
╰──────────┴─────────────╯
```

Order 102 has the new total, because only the query is stored and not its result. Does it cost more to go through the view? Ask for one order, and look at the plan:

```sql
EXPLAIN QUERY PLAN SELECT total_cents FROM order_totals WHERE order_id = 103;
```
```text
QUERY PLAN
|--CO-ROUTINE order_totals
|  `--SEARCH order_items USING INDEX sqlite_autoindex_order_items_1 (order_id=?)
`--SCAN order_totals
```

The database has put the definition into the query and has pushed the condition through to the table. It does not add up all orders in order to throw away all but one. Such rewriting has limits, for example with window functions or `LIMIT` in the view. If a view is slow, look at the plan. A view that *does* store its result, and is then as old as its last refresh, is a [materialized view](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/04_materialized_views.md).

A view is good for a definition that should be the same everywhere, such as "the total of an order", and for showing somebody [only a part of the data](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/04_data_control_language_dcl.md#the-owner-has-no-limits). It is less good as a building block for views on views on views. Each level hides its joins, and in the end nobody sees any more why a sum is doubled.

Can one also write through a view? In PostgreSQL yes, if each of its rows is a row of one table. This has a comical side:

<!-- run: postgres -->
```sql
CREATE VIEW available AS SELECT product_id, title, stock FROM products WHERE stock > 0;
UPDATE available SET stock = 0 WHERE product_id = 10;
SELECT * FROM available;
```
```text
CREATE VIEW
UPDATE 1
 product_id |    title     | stock
------------+--------------+-------
         20 | SQL Practice |     8
(1 row)
```

The book has been changed out of the view. With `WITH CHECK OPTION` the view refuses changes that it could not show afterwards:

```sql
CREATE OR REPLACE VIEW available AS SELECT product_id, title, stock FROM products WHERE stock > 0
WITH CHECK OPTION;
UPDATE available SET stock = 0 WHERE product_id = 20;
```
```text
CREATE VIEW
ERROR:  new row violates check option for view "available"
DETAIL:  Failing row contains (20, SQL Practice, 2500, 0).
```

Totals cannot be changed in this way, for what should happen to the lines if somebody sets the total to 4000? In SQLite no view can be written to, unless a [trigger](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/08_triggers.md) says what is to be done.

## Before you trust a query

Three questions find most mistakes in joins. What does one row of the result stand for: a customer, an order, a line? How many rows should there be, roughly? And which rows would I miss, those without a partner or those with a `NULL`? Run the query for one order that you can check by hand, as we did with number 101. Then compare one total with a simple query on a single table: the sum of all order totals has to be the sum of all lines.

## Questions

<details>
<summary>1. <code>orders</code> is joined with <code>customers</code> and then with <code>order_items</code>. The table has 1,000,000 orders and 1,800,000 lines, and every order has at least one line. How many rows does the join have, and how many if you leave out the customers?</summary>

1,800,000 in both cases. Each order has exactly one customer, so this join adds columns but no rows. Each order has several lines, so the second join produces one row per line. If you now add up something that belongs to the order, such as a shipping fee, it is counted once per line, 1.8 times on average.

</details>

<details>
<summary>2. The query lists all customers and, with <code>LEFT JOIN orders AS o ... WHERE o.order_date >= '2025-01-11'</code>, their orders since 11 January. A colleague repairs it by adding <code>OR o.order_date IS NULL</code>. Is it right now?</summary>

Not quite. Carol, who has no order, is back. But take a customer whose only order is from 10 January, like Alice if she had only order 101. The join gives her a row with that date. It is neither recent nor `NULL`, so she is still missing. The date belongs into the `ON`.

</details>

<details>
<summary>3. For which data do <code>JOIN</code> with <code>DISTINCT</code> and <code>EXISTS</code> give different answers to the question "names of the customers who have ordered"?</summary>

If two customers have the same name. `SELECT DISTINCT c.name` merges them into one, `EXISTS` returns each customer separately. `DISTINCT` works on what is selected, not on what it stands for. With `SELECT DISTINCT c.customer_id, c.name` the answers agree, and `EXISTS` has the smaller work, because it can stop at the first order of each customer.

</details>

<details>
<summary>4. The view <code>order_totals</code> is used by ten programs. Now totals should not include cancelled orders. What speaks for changing the view, and what against?</summary>

For it: the rule is then in one place, and all ten programs agree. That is why the view exists. Against it: some of the ten may need the old meaning, such as the page that shows a customer her cancelled order, which would now lose its total. The programs do not notice the change, the numbers simply differ. A second view with a name that says what it contains, `completed_totals`, lets each program choose.

</details>
