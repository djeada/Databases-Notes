# SQL Queries Quiz

Notes: [Introduction to SQL](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/01_intro_to_sql.md), [DDL: Building Tables That Refuse Nonsense](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/02_data_definition_language_ddl.md), [DML: Changing Rows and Counting Them](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/03_data_manipulation_language_dml.md), [DCL: Who May Do What](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/04_data_control_language_dcl.md), [Joins, Subqueries, and Views](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/06_joins_subqueries_and_views.md), [Stored Procedures and Functions](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/07_stored_procedures_and_functions.md), [Triggers: Code That Runs by Itself](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/08_triggers.md), [Hierarchical Data: Trees in Tables](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/09_hierarchical_data.md), [Aggregate Functions: Many Rows, One Number](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/10_aggregate_functions.md), [Window Functions: Looking at the Neighbors](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/11_window_functions.md)

Say what a query returns before you run it. All questions use the small bookshop: Alice (1) has the orders 101 and 102, Bob (2) has order 103, and Carol (3) has none. Only 102 is open. If a question names no database, the answer is the same in PostgreSQL, MySQL and SQLite.

#### Q. Which `order_count` does this query report for Carol, who has never ordered anything?

```sql
SELECT c.name, COUNT(*) AS order_count
FROM customers AS c
LEFT JOIN orders AS o ON o.customer_id = c.customer_id
GROUP BY c.customer_id, c.name;
```

* [ ] 0
* [x] 1
* [ ] `NULL`
* [ ] Carol does not appear

> **Explanation:** The left join keeps Carol with one row in which all columns of `orders` are `NULL`, and `COUNT(*)` counts rows. `COUNT(o.order_id)` counts only the rows in which there is an order, and gives 0. A report that was tested only with customers who have orders does not show the mistake.

#### Q. Every customer should appear, together with the open orders if there are any. This query returns only Alice. Which change is right?

```sql
SELECT c.name, o.order_id
FROM customers AS c
LEFT JOIN orders AS o ON o.customer_id = c.customer_id
WHERE o.status = 'open';
```

* [x] Move `o.status = 'open'` from `WHERE` into `ON`
* [ ] Add `OR o.order_id IS NULL` to the `WHERE`
* [ ] Move `o.status = 'open'` from `WHERE` into `HAVING`
* [ ] Write `c.customer_id IS NOT NULL` into the `WHERE`

> **Explanation:** `WHERE` is worked out after the join and throws away the rows that the `LEFT` has added, since `NULL = 'open'` is not true. In `ON` the condition decides which pairs fit, and all three customers stay. `OR o.order_id IS NULL` brings Carol back, but not Bob: he has an order, and it is not open.

#### Q. The shop has a list of people who want no mail, and one entry has no customer number. Who gets a card according to this query?

```sql
CREATE TABLE no_mail (customer_id INTEGER, email VARCHAR(100));
INSERT INTO no_mail VALUES (2, 'bob@example.com'), (NULL, 'someone@example.com');
SELECT name FROM customers
WHERE customer_id NOT IN (SELECT customer_id FROM no_mail);
```

* [ ] Alice and Carol
* [ ] Alice, Bob and Carol
* [x] Nobody
* [ ] Only Bob

> **Explanation:** For Alice the condition says "1 is not 2, and 1 is not the missing number". The second part is unknown, so the whole is unknown, and `WHERE` lets only true pass. One `NULL` in the list empties the result for everybody. `NOT EXISTS` looks for a row that fits, finds none, and returns Alice and Carol.

#### Q. Alice and Bob have a phone number, and Carol's is `NULL`. Alice's is `'555-0101'`. Whom does `SELECT name FROM customers WHERE phone <> '555-0101';` return?

* [x] Only Bob
* [ ] Only Carol
* [ ] Bob and Carol
* [ ] Nobody

> **Explanation:** Is Carol's number different from Alice's? Nobody knows, and a comparison with `NULL` gives unknown. She does not appear for `=` either, so two questions that seem to cover everybody miss her both times. Add `OR phone IS NULL` if she should be there.

#### Q. A customer wants a book that is cheap or about SQL, and in any case it must be in stock. The books cost 1500, 2500 and 1800 cents, and *History of Computing* for 1800 is sold out. How many books does this query return?

```sql
SELECT title FROM products
WHERE price_cents < 2000 OR title LIKE '%SQL%' AND stock > 0;
```

* [ ] None
* [ ] One
* [ ] Two
* [x] Three

> **Explanation:** `AND` binds more tightly than `OR`, as multiplication does than addition. So the query asks for all cheap books, sold out or not, and besides for SQL books in stock. With brackets, `(price_cents < 2000 OR title LIKE '%SQL%') AND stock > 0`, it returns two.

#### Q. For a sale everything is to be 10 percent cheaper. What does this query show in PostgreSQL and SQLite for the book that costs 1500?

```sql
SELECT title, price_cents * (90 / 100) AS sale_cents
FROM products
WHERE product_id = 10;
```

* [x] 0
* [ ] 1350
* [ ] 1350.0
* [ ] 1500

> **Explanation:** Both numbers in the brackets are integers, and 90 divided by 100 is 0 with a remainder that is dropped. `price_cents * 90 / 100` multiplies first and gives 1350. MySQL divides with decimals and gives 1350 for both.

#### Q. What does MySQL 9 with its default settings return for `SELECT 'Order ' || 101;`?

* [ ] The text `Order 101`
* [ ] The text `Order `
* [x] The number 1
* [ ] A syntax error

> **Explanation:** In standard SQL, in PostgreSQL and in SQLite `||` joins two texts. In MySQL it means *or*, and "text or 101" is true, which is written as 1. The function `concat('Order ', 101)` works in all three.

#### Q. The orders 102 and 103 have the same date, the latest in the table. `SELECT order_id FROM orders ORDER BY order_date DESC LIMIT 1;` has always returned 102. After somebody has added an index on `order_date` it returns 103. What is wrong?

* [ ] The index was built before the last order arrived
* [ ] An index changes the meaning of `ORDER BY ... DESC`
* [ ] `LIMIT` is worked out before `ORDER BY` with an index
* [x] The query does not say which of the two comes first

> **Explanation:** Both answers are correct for this question. The database returns whichever row it meets first, and the index gives it another path. Add something that decides ties, `ORDER BY order_date DESC, order_id DESC`. Tests hardly find this mistake, because nothing random happens until the plan changes.

#### Q. The bookkeeper wants the customers with at least two orders that are not cancelled. Which query works in PostgreSQL and MySQL?

* [ ] `SELECT customer_id FROM orders WHERE status <> 'cancelled' AND COUNT(*) >= 2 GROUP BY customer_id;`
* [x] `SELECT customer_id FROM orders WHERE status <> 'cancelled' GROUP BY customer_id HAVING COUNT(*) >= 2;`
* [ ] `SELECT customer_id FROM orders GROUP BY customer_id HAVING COUNT(*) >= 2 AND status <> 'cancelled';`
* [ ] `SELECT customer_id FROM orders GROUP BY customer_id WHERE status <> 'cancelled' AND COUNT(*) >= 2;`

> **Explanation:** `WHERE` tests single rows before there are any groups, and `HAVING` tests the finished groups. A count does not exist yet when `WHERE` is worked out, and a group has no single status that `HAVING` could look at.

#### Q. Alice has bought for 5500, 1500 and 2500 cents. A report of the customers who spent at least 3000 cents shows her with 5500 instead of 9500. What is the cause?

```sql
SELECT name, SUM(cents) AS cents
FROM january
WHERE cents >= 3000
GROUP BY name;
```

* [x] Her two small orders were removed before the addition
* [ ] `SUM` counts each different amount only once per group
* [ ] `GROUP BY` keeps only the largest order of each customer
* [ ] `WHERE` is worked out after `SUM` and cuts the result

> **Explanation:** The condition belongs to the sum of a customer and not to a single order, so it has to be `HAVING SUM(cents) >= 3000`. As it stands, the query answers another question: how much did each customer spend in large orders? There is no error message, because this is a sensible question too.

#### Q. In February nobody has ordered anything yet. What does this query return?

```sql
SELECT COUNT(*) AS orders, SUM(customer_id) AS total
FROM orders
WHERE order_date >= '2025-02-01';
```

* [ ] No row
* [ ] One row: 0 and 0
* [x] One row: 0 and `NULL`
* [ ] One row: `NULL` and `NULL`

> **Explanation:** Without a `GROUP BY` an aggregate always returns one row. The count of nothing is 0, the sum of nothing is `NULL`, and everything that is calculated with it becomes `NULL` as well. `COALESCE(SUM(...), 0)` cures that. With a `GROUP BY order_date` there would be no row at all, because groups are made from rows that exist.

#### Q. Three customers have reviewed book 10. Two gave 5 and 4 stars, the third wrote only a comment, and `stars` is `NULL`. What is `AVG(stars)`?

* [ ] 3
* [x] 4.5
* [ ] 9
* [ ] `NULL`

> **Explanation:** All aggregates except `COUNT(*)` leave out missing values, so the average is $(5 + 4) / 2 = 4.5$. `AVG(COALESCE(stars, 0))` gives 3 and turns "did not say" into "terrible". Which one is right depends on what the gap means, and the database cannot know that.

#### Q. Order 101 has two lines, for 3000 and 2500 cents, and was paid in two parts, 4000 and 1500 cents. What does `paid` show?

```sql
CREATE TABLE payments (payment_id INTEGER PRIMARY KEY, order_id INTEGER, cents INTEGER);
INSERT INTO payments VALUES (1, 101, 4000), (2, 101, 1500);
SELECT SUM(i.quantity * i.unit_price_cents) AS bought, SUM(p.cents) AS paid
FROM order_items AS i
JOIN payments AS p ON p.order_id = i.order_id
WHERE i.order_id = 101;
```

* [ ] 2750
* [ ] 5500
* [x] 11000
* [ ] 22000

> **Explanation:** Lines and payments have nothing to do with each other except the order, so every line is paired with every payment. That makes $2 \cdot 2 = 4$ rows, and each payment is counted twice, and so is each line. Add up both sides first, one row per order, and join afterwards.

#### Q. To repair a sum that a join has doubled, a colleague writes `SUM(DISTINCT p.cents)`. When is the result still wrong?

* [x] When an order was paid in two equal parts
* [ ] When an order was paid in a single part
* [ ] When an order has more lines than payments
* [ ] When an order has no payment at all yet

> **Explanation:** `DISTINCT` removes equal numbers, not repeated facts. Two payments of 2750 cents become one. The rows have to be told apart by what they are, not by their amount: add up the payments per order in a CTE or subquery and join the result.

#### Q. Every line of `order_items` with the orders of Carol should be deleted. Carol has no orders, and `customers` has no column `order_id`. What does this statement do?

```sql
DELETE FROM order_items
WHERE order_id IN (SELECT order_id FROM customers WHERE name = 'Carol');
```

* [ ] It fails, the column does not exist
* [ ] It deletes nothing
* [ ] It deletes one line
* [x] It deletes all four lines

> **Explanation:** A name that is not found in the inner table is looked up in the outer one. So each line compares its `order_id` with itself, and that is always true. Write the table in front of the column, `SELECT customers.order_id`, and the statement fails as it should. And look at the number of deleted rows before you commit.

#### Q. After `BEGIN` you raise the price of one book, forget the `WHERE`, and `psql` answers `UPDATE 3`. What do you do?

* [x] `ROLLBACK`, then the statement again with the `WHERE`
* [ ] The statement again with the `WHERE`, then `COMMIT`
* [ ] `COMMIT`, since the server has reported no error
* [ ] `VACUUM`, which brings the old versions back

> **Explanation:** For the database this was a success: all rows that you named have been changed. The number 3 is the only sign. Repeating the statement for one book leaves the other two with the wrong price. Write the `SELECT` with the same condition first, and compare the two numbers.

#### Q. Book 10 has a stock of 5 and costs 1500. A delivery brings 3 copies, and the note says 1400. What are stock and price in PostgreSQL and SQLite after this statement?

```sql
INSERT INTO products (product_id, title, price_cents, stock)
VALUES (10, 'Database Basics', 1400, 3)
ON CONFLICT (product_id) DO UPDATE
SET stock = products.stock + excluded.stock;
```

* [ ] Stock 3, price 1400
* [ ] Stock 5, price 1500
* [ ] Stock 8, price 1400
* [x] Stock 8, price 1500

> **Explanation:** `excluded` is the row that could not be inserted, and `products` the one that is there: $5 + 3 = 8$. Columns that the `SET` does not mention stay as they are, so the price of the delivery note is ignored. Looking first and then deciding between `INSERT` and `UPDATE` leaves a gap for another program.

#### Q. In SQLite `reviews` refers to `products` with `ON DELETE CASCADE`. Somebody changes a price with `INSERT OR REPLACE INTO products VALUES (10, 'Database Basics', 1300, 5);`. What happens to the reviews of book 10?

* [ ] They stay, only the price has changed
* [x] They are deleted
* [ ] They stay, but without a book
* [ ] The statement fails because of them

> **Explanation:** `REPLACE` does not change the old row. It deletes it and inserts a new one, and the deletion takes the reviews along. An `UPDATE`, or an `ON CONFLICT ... DO UPDATE`, changes the row in its place.

#### Q. The shop has three books. PostgreSQL refuses `ALTER TABLE products ADD COLUMN isbn VARCHAR(17) NOT NULL;` because the old rows have no value. What does MySQL 9 do?

* [ ] It refuses as well, with an error
* [ ] It adds the column and allows `NULL`
* [x] It adds the column and stores `''` in it
* [ ] It adds the column and removes the rows

> **Explanation:** MySQL invents an empty text for each book, and the rule is satisfied. No query with `IS NULL` will ever find the books whose ISBN is missing. The way that says what is meant has three steps: add the column without the rule, fill it, then `SET NOT NULL`.

#### Q. In PostgreSQL `order_items` has a foreign key to `products`. What does `TRUNCATE products CASCADE;` do to `order_items`?

* [ ] It removes only the foreign key
* [x] It empties the whole table
* [ ] It sets `product_id` to `NULL`
* [ ] It deletes the table itself

> **Explanation:** `TRUNCATE ... CASCADE` empties every table that refers to the first one. `DROP TABLE products CASCADE` does something quite different: it removes the foreign key, and all order lines stay and point to books that no longer exist. Never add `CASCADE` just because a hint proposes it.

#### Q. A view is created with `CREATE VIEW order_totals AS SELECT order_id, SUM(quantity * unit_price_cents) AS total_cents FROM order_items GROUP BY order_id;`. Then the quantity in order 102 changes from 1 to 3. What does the view show for order 102?

* [ ] 1500 until the view is created again
* [ ] 1500 until the next refresh of the view
* [x] 4500 from now on
* [ ] 4500 after the next `ANALYZE`

> **Explanation:** An ordinary view is a query with a name. It stores no result, so it is never out of date, and it is not faster than the query either. A materialized view stores the result and shows the old total until it is refreshed.

#### Q. What do `RANK()` and `DENSE_RANK()` return for the order that cost 1500?

```sql
WITH t(order_id, cents) AS (
    SELECT 101, 5500 UNION ALL SELECT 104, 2500
    UNION ALL SELECT 106, 2500 UNION ALL SELECT 102, 1500
)
SELECT order_id,
       RANK()       OVER (ORDER BY cents DESC) AS place,
       DENSE_RANK() OVER (ORDER BY cents DESC) AS dense_place
FROM t;
```

* [ ] 3 and 3
* [ ] 3 and 4
* [x] 4 and 3
* [ ] 4 and 4

> **Explanation:** The two orders for 2500 share the second place. `RANK` leaves a gap after them, as in sports, and goes on with 4. `DENSE_RANK` leaves none, so its last number says how many different amounts there are. `ROW_NUMBER` would give the two equal orders different numbers, and which one comes first is chance.

#### Q. Three orders: number 101 on 10 January for 5500, number 102 on 12 January for 1500, number 103 on 12 January for 5000. What is `total_so_far` for order 102?

```sql
WITH sales(order_id, order_date, cents) AS (
    SELECT 101, '2025-01-10', 5500 UNION ALL
    SELECT 102, '2025-01-12', 1500 UNION ALL
    SELECT 103, '2025-01-12', 5000
)
SELECT order_id, SUM(cents) OVER (ORDER BY order_date) AS total_so_far
FROM sales
ORDER BY order_id;
```

* [ ] 1500
* [ ] 5500
* [ ] 7000
* [x] 12000

> **Explanation:** Without a frame, "up to the current row" goes by value: all rows with the same date belong to it, also order 103. The query answers "what was the total at the end of that day". For the total after each order write `ORDER BY order_date, order_id ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW`, and the answer is 7000.

#### Q. `LAST_VALUE(order_id) OVER (PARTITION BY customer_id ORDER BY order_date, order_id)` shows for every order its own number and not the customer's last one. Why?

* [x] The window ends at the current row by default
* [ ] `LAST_VALUE` ignores the `PARTITION BY`
* [ ] `ORDER BY` in a window always sorts downwards
* [ ] `LAST_VALUE` needs a `GROUP BY` in addition

> **Explanation:** The last value of a window that ends here is the one that is here. Extend the frame with `ROWS BETWEEN CURRENT ROW AND UNBOUNDED FOLLOWING`, or turn the order around and take `FIRST_VALUE`.

#### Q. You want the latest order of each customer. Why does `WHERE ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY order_date DESC) = 1` fail?

* [ ] `ROW_NUMBER` cannot be compared with a constant
* [ ] A window needs the same columns in `GROUP BY`
* [ ] `PARTITION BY` is allowed only for partitioned tables
* [x] `WHERE` is worked out before the windows

> **Explanation:** When `WHERE` tests a row, the numbers do not exist yet. They come after `WHERE`, `GROUP BY` and `HAVING`, together with `SELECT`. Number the rows in a CTE or a subquery and filter in the query around it.

#### Q. A table has one row per day with sales. On 14 January nothing was sold, and there is no row. Which days go into the value of 15 January with `AVG(cents) OVER (ORDER BY order_date ROWS BETWEEN 2 PRECEDING AND CURRENT ROW)`?

* [ ] 13 and 15 January
* [ ] 13, 14 and 15 January
* [x] 12, 13 and 15 January
* [ ] All days up to 15 January

> **Explanation:** `ROWS` counts rows and knows nothing about dates, so it takes the last three rows that exist. With 12 January for 6500, 13 January for 2500 and 15 January for 5800 that gives 4933 cents, while the true average of the last three days is $(2500 + 0 + 5800) / 3 = 2767$. Put the empty days into the table first.

#### Q. The owner wants every order in the list and beside it the total of its customer. Which expression keeps all rows?

* [ ] `SUM(cents)` with `GROUP BY customer_id`
* [x] `SUM(cents) OVER (PARTITION BY customer_id)`
* [ ] `SUM(cents) OVER (ORDER BY customer_id)`
* [ ] `SUM(cents)` with `GROUP BY customer_id, order_id`

> **Explanation:** A window function looks at other rows and leaves the row itself in place. `GROUP BY customer_id` makes one row per customer, and grouping by the order as well gives only the order's own amount. With `ORDER BY` instead of `PARTITION BY` the sum runs on from customer to customer.

#### Q. Categories form a tree with `parent_id INTEGER REFERENCES categories (category_id)` and `CHECK (parent_id <> category_id)`. Which mistake is still possible?

* [ ] A category below one that does not exist
* [ ] A category directly below itself
* [x] Two categories, each below the other
* [ ] None, the two rules exclude all of them

> **Explanation:** Each of the two has a parent that exists and is another category, so both rules are satisfied. No way leads there from the root any more, and the whole branch disappears from the shop without an error. A trigger can check that the moved category does not lie on the way from its new parent up to the root.

#### Q. A cycle has got into the category tree. A recursive query walks down it with `UNION` instead of `UNION ALL` and also returns `depth + 1` in each round. Does it come to an end in PostgreSQL and SQLite?

* [ ] Yes, `UNION` throws away rows that were found before
* [x] No, with a new `depth` every row is a new one
* [ ] Yes, both stop after 1,000 rounds with an error
* [ ] No, `UNION` is ignored in a recursive query

> **Explanation:** `UNION` ends the circle only if the whole row is the same as an earlier one, and here the depth is different each time. Leave the depth out, or carry the visited nodes along, as PostgreSQL does with its `CYCLE` clause. The limit of 1,000 rounds exists in MySQL.

#### Q. A branch with 1,365 categories moves to another parent. How many rows have to be written if the tree is stored with `parent_id`, and how many with paths such as `/1/2/4/`?

* [x] 1 with `parent_id`, 1,365 with paths
* [ ] 1,365 with `parent_id`, 1 with paths
* [ ] 1 with `parent_id`, 1 with paths
* [ ] 1,365 with `parent_id`, 1,365 with paths

> **Explanation:** Only the top of the branch gets another parent. A path contains the whole way from the root, so it changes for every category below. In return "everything below Computing" is a simple search for paths that begin with `/1/2/`. Keep `parent_id` as the truth and the path as a copy that can be built again.

#### Q. In PostgreSQL a trigger `AFTER UPDATE` writes every new price into `price_changes`. A colleague changes three prices in a transaction and then sends `ROLLBACK`. What does `price_changes` contain?

* [ ] Three entries with the new prices
* [ ] Three entries, marked as rolled back
* [x] No entry of this transaction
* [ ] One entry for the whole statement

> **Explanation:** `AFTER` means after the change of the row, not after the commit. The trigger belongs to the same transaction and is rolled back with it. For a history of prices that is right. For a record of attempts that failed it is the wrong tool, and a trigger that sends an email cannot take it back.

#### Q. In PostgreSQL Emil may change one column: `GRANT UPDATE (stock) ON products TO emil;`. He has no other right on the table. Which statement is refused?

* [ ] `UPDATE products SET stock = 9;`
* [ ] Both statements are refused
* [ ] Neither statement is refused
* [x] `UPDATE products SET stock = 9 WHERE product_id = 10;`

> **Explanation:** It looks absurd: the careful statement fails, and the one that ruins the whole table is allowed. `WHERE product_id = 10` has to read a column, and reading is a right of its own. Whoever may change rows usually needs `SELECT` as well.

#### Q. In PostgreSQL the owner runs `REVOKE SELECT ON orders FROM emil;` and gets the answer `REVOKE`. Emil can still read the table. What is the likely reason?

* [ ] The change takes effect after the next login
* [x] He has the right through a role or through `PUBLIC`
* [ ] `REVOKE` holds only for tables created later
* [ ] `REVOKE` needs a `COMMIT`, even without `BEGIN`

> **Explanation:** A `REVOKE` takes back one grant and forbids nothing. As long as one other way is open, the right exists. So check the effect and not the answer: `SELECT has_table_privilege('emil', 'orders', 'SELECT');`.

#### Q. In PostgreSQL this function is meant to return the total of one order. What does `SELECT total_of(103);` return? The lines of all orders together cost 12,000 cents, those of order 103 cost 5,000.

```sql
CREATE FUNCTION total_of(order_id INTEGER) RETURNS BIGINT
LANGUAGE sql STABLE
RETURN (SELECT sum(quantity * unit_price_cents)
        FROM order_items WHERE order_id = order_id);
```

* [ ] 5,000
* [x] 12,000
* [ ] `NULL`
* [ ] An error, the name is ambiguous

> **Explanation:** `order_id` could be the column or the parameter, and in a function in the language SQL the column wins. The condition compares the column with itself and is true for every line. Give parameters a prefix, `p_order_id`. PL/pgSQL refuses the ambiguous name with an error.

#### Q. A nightly job stores one row per customer and month. Next year the average order of the whole shop is to be computed from these rows. What does the job have to store?

* [ ] The average order of the customer in this month
* [ ] The average order, with as many decimals as possible
* [x] The sum and the number of the orders
* [ ] The smallest and the largest order

> **Explanation:** In an average of averages a customer with one order weighs as much as a customer with three. For January that gives 3272 cents, while the true average is $20300 / 6 = 3383$. Sums and counts can be added up again later. Averages and `COUNT(DISTINCT ...)` cannot.
