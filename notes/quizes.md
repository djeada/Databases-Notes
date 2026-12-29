# Database Review Quiz

Try to answer each question before you open it. The examples use the small bookshop of the notes: Alice, Bob and Carol, three books, and the tables `customers`, `products`, `orders` and `order_items`. SQL that does not run everywhere names its engine.

## Database Fundamentals

<details>
<summary>What does a database do for a shop that a spreadsheet does not?</summary>

Several people can change it at the same time without destroying each other's work, it refuses data that break its rules, and a confirmed order is still there after a power failure. The program that does this is the database management system, for example PostgreSQL. SQLite is one as well, although it has no server and keeps everything in a single file.

</details>

<details>
<summary>SQL is called declarative. What does this mean in practice?</summary>

You describe the result and not the way to it. `SELECT * FROM orders WHERE customer_id = 1` does not say whether to read the whole table or to use an index. The optimizer chooses from its statistics, so the same query can be answered in another way next year, when the table is a hundred times as large, and nobody has to change the program.

</details>

<details>
<summary>What is a schema? The word has two meanings.</summary>

1. The design of a database: its tables, columns, types, keys and rules.
2. A namespace inside a database. In PostgreSQL and SQL Server one database can hold several schemas, for example `public.orders` and `reporting.orders`. In MySQL `SCHEMA` is another word for `DATABASE`. In SQLite it is the name of an attached file.

</details>

<details>
<summary>Which kinds of databases are there, and for which work is each one made?</summary>

- **Relational** (PostgreSQL, MySQL, SQLite, SQL Server): facts that belong together and must change together, and questions that nobody has thought of before.
- **Document** (MongoDB): things that are loaded and saved as a whole.
- **Key-value** (Redis): values that are found by a known key.
- **Wide-column** (Cassandra): very much writing, for questions that are known beforehand.
- **Graph** (Neo4j): walks along many relationships.
- **Column store** (ClickHouse): sums over billions of rows.

Most shops need the first kind, and one of the others only when a measured number asks for it.

</details>

<details>
<summary>A table is changed while the shop is open, first its rows and then its structure. Which of the two is the risk?</summary>

The structure. Changing rows is everyday work and locks only these rows. `ALTER TABLE` needs a lock on the whole table, and some changes also rewrite every row, such as a new type for a column in PostgreSQL. Old versions of the program must go on working as well. So changes of the structure are planned as migrations in small steps.

</details>

## Relational Model and Design

<details>
<summary>Why is the relational model called relational?</summary>

After the mathematical term relation, a set of tuples, which SQL shows as a table with rows. It has nothing to do with the relationships between tables. SQL differs from the model in one point: a table without a key may contain the same row twice, a set may not.

</details>

<details>
<summary>What are entities, attributes and relationships in the bookshop?</summary>

Customers and books are entities, things that the shop keeps apart by a number. Name and price are attributes and become columns. "An order contains books" is a relationship. Because an order has several books and a book is in several orders, it becomes a table of its own, `order_items`, and has attributes itself, such as the quantity.

</details>

<details>
<summary>What is data independence?</summary>

The programs work with tables and columns, and not with files. So somebody can add an index, move a table to another disk or divide it into partitions, and the queries stay as they are. Only their speed changes. A view can give the same protection for the logical design: the tables behind it are cut differently, and the view still shows the old columns.

</details>

<details>
<summary>Name the operations of the relational algebra and their counterparts in SQL.</summary>

- **Selection** $\sigma$ keeps some rows: `WHERE`.
- **Projection** $\pi$ keeps some columns: the list after `SELECT`, with `DISTINCT`, since a set has no duplicates.
- **Join** $\bowtie$ combines rows that belong together: `JOIN ... ON`.
- **Union, intersection, difference:** `UNION`, `INTERSECT`, `EXCEPT`.
- **Rename** $\rho$: `AS`.

The optimizer uses their laws. A selection may be done before a join, for example, and then fewer rows have to be joined.

</details>

<details>
<summary>What goes wrong if every order repeats the email address of the customer?</summary>

- Alice changes her address, and only some of her rows are changed. Now there are two, and nobody knows which one is right.
- Carol has never ordered anything, so there is no place for her address.
- Bob's only order is deleted, and his address goes with it.

These are the anomalies of changing, inserting and deleting. Normalization avoids them by keeping each fact in one place.

</details>

<details>
<summary>What do the first three normal forms ask for?</summary>

- **1NF:** one value in each field, not a list such as `'10x2, 20x1'`.
- **2NF:** no column depends on a part of a composite key. In `order_items(order_id, line_number, ...)` the date of the order would.
- **3NF:** no column depends on another column that is not a key. In `orders` the name of the customer would, because it follows from `customer_id`.

`unit_price_cents` in `order_items` is no violation. The price at the time of the purchase is a different fact from the price today.

</details>

<details>
<summary>When is it right to store something twice on purpose?</summary>

When a measured page is too slow, an index does not help, and somebody says who keeps the copy up to date. A stored total of an order has to be changed in the same transaction as its lines, for example with `UPDATE orders SET total_cents = total_cents + 2500 ...`. If two programs read the total, calculate and write it back, one of the changes is lost.

</details>

## Keys and Constraints

<details>
<summary>What is the difference between a superkey, a candidate key and the primary key?</summary>

A superkey identifies a row, perhaps with more columns than necessary, such as `(customer_id, email)`. A candidate key is one from which nothing can be left out. In `customers` there are two, `customer_id` and `email`. One of them is chosen as the primary key. The other one is still a rule and gets `UNIQUE` and `NOT NULL`.

</details>

<details>
<summary>What does a foreign key guarantee, and what does it not?</summary>

It guarantees that the customer of every order exists. An order for customer 99 is refused, and customer 1 cannot be deleted while there are orders of theirs. It does not guarantee that there is a customer at all, for the column may be `NULL` unless it is `NOT NULL`. It does not guarantee either that an order has at least one line. And in SQLite it does nothing until the connection has set `PRAGMA foreign_keys = ON`.

</details>

<details>
<summary>Is there always an index on a key?</summary>

PostgreSQL, MySQL and SQL Server create one for `PRIMARY KEY` and `UNIQUE`, since otherwise every insert would have to search the whole table. For the column of a foreign key only MySQL creates one. In PostgreSQL, SQLite and SQL Server deleting a customer then reads all orders to see whether one is left. With a million orders this is worth an index.

</details>

<details>
<summary>What can a unique index do in PostgreSQL that a unique constraint cannot?</summary>

It can hold for a part of the rows, or for an expression:

```sql
CREATE UNIQUE INDEX one_open_order ON orders (customer_id) WHERE status = 'open';
CREATE UNIQUE INDEX same_address ON customers (lower(email));
```

The first allows each customer one open order and any number of completed ones. The second treats `Alice@example.com` and `alice@example.com` as the same address.

</details>

<details>
<summary>The website checks whether an address is still free. Why does the table need <code>UNIQUE</code> as well?</summary>

Two visitors can check at the same moment. Both find nothing, and both insert. Only the database sees both rows. The check of the website is there for a friendly message, the constraint for the truth. The same holds for `CHECK (stock >= 0)`, whichever program or person changes the stock.

</details>

<details>
<summary>What do <code>CASCADE</code>, <code>SET NULL</code> and <code>RESTRICT</code> do when a customer is deleted?</summary>

- `ON DELETE CASCADE` deletes the rows that refer to them. This suits their settings, but hardly their orders.
- `ON DELETE SET NULL` keeps the rows without the reference, for example a review whose author is no longer known.
- `ON DELETE RESTRICT`, or no clause at all, refuses the deletion.

A single `RESTRICT` stops the whole command, and then the cascades of the other tables do not happen either.

</details>

<details>
<summary>How strictly does a column keep its type?</summary>

PostgreSQL refuses a word in an `INTEGER` column. MySQL refuses it too, unless the session has switched off the strict `sql_mode`. An ordinary SQLite table stores it, for there the type belongs to the value. `CHECK (stock >= 0)` does not help, because a text counts as larger than any number. Write `STRICT` behind the closing bracket of the table.

</details>

## SQL Basics

<details>
<summary>What are DDL, DML, DCL and TCL?</summary>

- **DDL** changes structures: `CREATE`, `ALTER`, `DROP`, `TRUNCATE`.
- **DML** works with rows: `SELECT`, `INSERT`, `UPDATE`, `DELETE`.
- **DCL** gives and takes rights: `GRANT`, `REVOKE`.
- **TCL** controls transactions: `COMMIT`, `ROLLBACK`, `SAVEPOINT`.

The groups matter in MySQL: a DDL command commits the open transaction without asking. In PostgreSQL and SQLite it can be rolled back.

</details>

<details>
<summary>What does <code>NULL</code> mean, and why does <code>phone = NULL</code> find nothing?</summary>

`NULL` means that the value is missing or not known. A comparison with it is neither true nor false but unknown, and `WHERE` keeps only what is true. So write `phone IS NULL`. For the same reason `phone <> '555-0101'` leaves out everybody without a phone. `IS DISTINCT FROM` counts `NULL` as different, in PostgreSQL and SQLite.

</details>

<details>
<summary>In which order are the parts of a <code>SELECT</code> evaluated, logically?</summary>

`FROM` and `JOIN`, `WHERE`, `GROUP BY`, `HAVING`, window functions, the list after `SELECT`, `DISTINCT`, `ORDER BY`, `LIMIT`. That explains many errors. A name given with `AS` cannot be used in `WHERE`, since it does not exist yet, but it can in `ORDER BY`. And `ROW_NUMBER()` in `WHERE` is refused. One needs a subquery around it.

</details>

<details>
<summary>What is the difference between <code>CHAR(10)</code> and <code>VARCHAR(10)</code>?</summary>

`CHAR(10)` is filled up with spaces to ten characters, `VARCHAR(10)` stores what was written, up to ten. In PostgreSQL there is no gain in speed from `CHAR`, and `TEXT` without a limit is just as good. SQLite ignores the number in both and stores a text of any length.

</details>

<details>
<summary>What is <code>CASE</code> good for? Show it with the stock of the books.</summary>

It returns a value that depends on conditions, and can stand wherever a value can:

```sql
SELECT title,
       CASE WHEN stock = 0 THEN 'sold out'
            WHEN stock < 6 THEN 'few left'
            ELSE 'in stock' END AS shown
FROM products ORDER BY product_id;
```

The first condition that is true decides. The answers here are "few left", "in stock" and "sold out". Without `ELSE` the rest becomes `NULL`.

</details>

<details>
<summary>How do <code>DELETE</code> without <code>WHERE</code> and <code>TRUNCATE</code> differ?</summary>

`DELETE` removes row by row, runs the row triggers and leaves dead rows behind in PostgreSQL. `TRUNCATE` replaces the file by an empty one, which takes the same short time for any size, but needs a lock on the whole table. In PostgreSQL it can be rolled back, in MySQL it commits at once. With `CASCADE` PostgreSQL also empties every table that refers to this one, whatever its foreign key says. SQLite has no `TRUNCATE`.

</details>

<details>
<summary>What is the difference between an upsert and "first look, then write"?</summary>

An upsert is one statement, so nobody can come in between:

```sql
INSERT INTO products VALUES (10, 'Database Basics', 1400, 3)
ON CONFLICT (product_id) DO UPDATE SET stock = products.stock + excluded.stock;
```

Book 10 had a stock of 5 and now has 8, and its price is still 1500, because only the stock was named. This is the form of PostgreSQL and SQLite. MySQL writes `ON DUPLICATE KEY UPDATE`.

</details>

<details>
<summary>What does a prepared statement with parameters do?</summary>

The program sends the command with a place for the value, and the value separately. So a value can never become a part of the command, and that is the protection against SQL injection. The server can also keep the plan and use it for the next value. A table name, a column or `DESC` cannot be a parameter. Take those from a fixed list in the program.

</details>

## Joins and Set Operations

<details>
<summary>Which rows does each kind of join keep, for the customers and their orders?</summary>

- `INNER JOIN`: 3 rows, two for Alice and one for Bob.
- `LEFT JOIN` from `customers`: 4 rows, Carol as well, with `NULL` in the columns of the order.
- `RIGHT JOIN`: the same with the tables exchanged.
- `FULL JOIN`: rows without a partner from both sides. MySQL does not have it.
- `CROSS JOIN`: every pair, here $3\cdot3=9$ rows.

</details>

<details>
<summary>A <code>LEFT JOIN</code> with <code>WHERE o.status = 'open'</code> loses Carol. Why, and what is the remedy?</summary>

For Carol `o.status` is `NULL`, the comparison is unknown, and `WHERE` removes the row. The condition belongs to the search for a partner:

```sql
SELECT c.name, o.order_id
FROM customers AS c
LEFT JOIN orders AS o ON o.customer_id = c.customer_id AND o.status = 'open'
ORDER BY c.customer_id;
```

Now Alice comes with order 102, and Bob and Carol with `NULL`.

</details>

<details>
<summary>What is a self join? Find pairs of orders that were placed on the same day.</summary>

The same table appears twice, under two names:

```sql
SELECT a.order_id, b.order_id AS other
FROM orders AS a
JOIN orders AS b ON b.order_date = a.order_date AND b.order_id > a.order_id;
```

The answer is 102 and 103. With `<>` instead of `>` the pair would come twice, and without the second condition every order would also be paired with itself.

</details>

<details>
<summary>A query joins orders with their lines and with their payments, and the sums are too high. What has happened?</summary>

Order 101 has two lines and was paid in two parts. The join makes $2\cdot2=4$ rows, so each line and each payment is counted twice. Add up each table by itself first, in a subquery with `GROUP BY order_id`, and join the results. `SUM(DISTINCT ...)` is no remedy, for it also throws away two parts of the same amount.

</details>

<details>
<summary>What do <code>UNION</code>, <code>UNION ALL</code>, <code>INTERSECT</code> and <code>EXCEPT</code> return?</summary>

- `UNION`: the rows of both queries, each different one once.
- `UNION ALL`: all rows of both, with duplicates. It is cheaper, because nothing has to be compared.
- `INTERSECT`: rows that are in both.
- `EXCEPT`: rows of the first that are not in the second. Oracle also calls it `MINUS`.

A join puts columns side by side, these put rows below each other. Both queries need the same number of columns, and it is the position that counts, not the name.

</details>

## Subqueries

<details>
<summary>What is the difference between a simple and a correlated subquery?</summary>

A simple one can be calculated by itself, for example the average price. A correlated one uses a column of the outer query:

```sql
SELECT p.title,
       (SELECT SUM(i.quantity) FROM order_items AS i
        WHERE i.product_id = p.product_id) AS sold
FROM products AS p ORDER BY p.product_id;
```

The result is 3, 3 and `NULL`. Logically it is calculated for each book. Whether the engine really does so shows the plan. PostgreSQL turns many `EXISTS` and `IN` into a join, but not this form.

</details>

<details>
<summary>Why can <code>NOT IN</code> return nothing at all, and what is safer?</summary>

If the list contains one `NULL`, "not in the list" is never true, because the unknown value could be the one. With `NOT EXISTS` this cannot happen:

```sql
SELECT c.name FROM customers AS c
WHERE NOT EXISTS (SELECT 1 FROM orders AS o WHERE o.customer_id = c.customer_id);
```

The answer is Carol.

</details>

<details>
<summary>A subquery contains a mistyped column, and the query deletes all rows without an error. How is this possible?</summary>

In `DELETE FROM order_items WHERE order_id IN (SELECT order_id FROM customers)` the table `customers` has no `order_id`. SQL then looks outside and finds the column of `order_items`. So each row is compared with itself. Write the name of the table in front of each column in a subquery, `customers.order_id`, and you get an error in place of an empty table.

</details>

<details>
<summary>What is a recursive query for?</summary>

For chains of unknown length, such as categories inside categories. The first part finds the beginning, and the second is repeated with the rows found last, until nothing new comes:

```sql
WITH RECURSIVE days(day) AS (
    SELECT 1
    UNION ALL
    SELECT day + 1 FROM days WHERE day < 5
)
SELECT COUNT(*) FROM days;
```

The result is 5. If the data contain a cycle, `UNION ALL` never ends. `UNION` stops at rows that were there before, but only if no column, such as a counter of the depth, makes every row new.

</details>

## Aggregation and Window Functions

<details>
<summary>What is the difference between <code>WHERE</code> and <code>HAVING</code>?</summary>

`WHERE` chooses rows before they are grouped, `HAVING` chooses groups afterwards:

```sql
SELECT customer_id, COUNT(*) AS orders
FROM orders WHERE status <> 'cancelled'
GROUP BY customer_id HAVING COUNT(*) >= 2;
```

The result is customer 1 with 2 orders. A condition about single rows belongs in `WHERE`, where it can also use an index.

</details>

<details>
<summary>What do <code>COUNT(*)</code>, <code>COUNT(stars)</code> and <code>AVG(stars)</code> return for the values 5, 4 and <code>NULL</code>?</summary>

3, 2 and 4.5. `COUNT(*)` counts rows, all other aggregates leave out `NULL`. So the average is $9/2$ and not $9/3$. Over no rows at all `COUNT` gives 0 and `SUM` gives `NULL`. After a `LEFT JOIN` count a column of the right table, or Carol gets one order.

</details>

<details>
<summary>What does a window function do that <code>GROUP BY</code> cannot?</summary>

It keeps every row and puts the value of its group beside it:

```sql
SELECT order_id, customer_id,
       COUNT(*) OVER (PARTITION BY customer_id) AS orders_of_customer
FROM orders ORDER BY order_id;
```

There are still three rows, with 2, 2 and 1. With `GROUP BY` the order numbers would be gone.

</details>

<details>
<summary>Three orders cost 5500, 5500 and 1500 cents. What do <code>ROW_NUMBER</code>, <code>RANK</code> and <code>DENSE_RANK</code> give, the dearest first?</summary>

- `ROW_NUMBER`: 1, 2, 3. Which of the equal ones gets the 1 is left to chance, unless a further column decides.
- `RANK`: 1, 1, 3.
- `DENSE_RANK`: 1, 1, 2.

</details>

<details>
<summary>Why can a running total show the same value for two orders?</summary>

With `ORDER BY order_date` and no frame, the window reaches up to the last row with the same date. Two orders of 12 January therefore both get the total after both of them. Add a unique column, `ORDER BY order_date, order_id`, or write `ROWS UNBOUNDED PRECEDING`.

</details>

## Views, Procedures and Triggers

<details>
<summary>What is the difference between a view and a materialized view?</summary>

A view is a stored query. It is calculated at each use and is always up to date, but not faster than the query itself. A materialized view stores the result. It is quick and as old as its last refresh. PostgreSQL has it, with `REFRESH MATERIALIZED VIEW`. MySQL and SQLite do not, and there one uses an ordinary table with triggers or a nightly job.

</details>

<details>
<summary>How can a view protect data, and where is the gap in PostgreSQL?</summary>

Emil gets the right to read the view with name and city, but not the table with the addresses. A view uses the rights of its owner. That is what makes this work, and it is also the gap: the policies of row-level security are checked for the owner of the view too. With `security_invoker = true`, since version 15, the rights of the caller count.

</details>

<details>
<summary>When is a stored procedure worth it?</summary>

When a task needs many small statements and the program is far from the server: one journey instead of twenty. Or when a login should be able to do one thing, such as cancelling an order, but not change the table. It is not faster by itself, since the statements inside are planned like any others. The price is a part of the program that lives in the database and needs tests and versions too.

</details>

<details>
<summary>A trigger <code>AFTER UPDATE</code> writes into a log table, and the transaction is rolled back. What remains?</summary>

Nothing. "After" means after the change of the row and not after the commit, so the entry of the trigger disappears with the change. For the same reason a trigger should not send mail, for that cannot be taken back. Let it write a task into a table, and let a program send it after the commit.

</details>

<details>
<summary>What is a cursor, and when does a program need one?</summary>

It hands over a result in portions. A program that writes a million orders into a file would otherwise hold all of them in memory at once, with `psycopg` even before the first one is used. A server-side cursor fetches, say, 2,000 at a time. Inside the database a loop over a cursor is seldom right: one `UPDATE` for all rows is shorter and quicker.

</details>

## Transactions and Concurrency

<details>
<summary>What do the four letters of ACID promise at the checkout?</summary>

- **Atomicity:** the stock is reduced and the order is written, or neither.
- **Consistency:** the declared rules hold after the commit, for example `stock >= 0`. Rules that nobody has declared are not checked.
- **Isolation:** two customers at the same time do not disturb each other, as far as the isolation level promises it.
- **Durability:** a confirmed order survives a crash, because its log record was on the disk before the answer.

</details>

<details>
<summary>What does <code>ROLLBACK</code> not bring back?</summary>

Numbers taken from a sequence, so there are gaps in the order numbers. Mail that has been sent and money that a credit card company has moved. In MySQL also everything before a DDL command, which has committed in between, and changes of MyISAM tables. And of course nothing that was committed before. For that one needs a backup and the log.

</details>

<details>
<summary>What is the write-ahead log for?</summary>

A commit writes one short record to the end of the log and waits for the disk. The changed pages of the tables follow later. After a crash the server repeats the log from the last checkpoint. The same log feeds replicas and allows going back to any moment, if it is archived together with a base backup. PostgreSQL uses one log for all of this, MySQL a redo log and a binary log.

</details>

<details>
<summary>Which isolation level allows what?</summary>

By the standard, `READ UNCOMMITTED` allows dirty reads, `READ COMMITTED` does not, `REPEATABLE READ` also shows a row unchanged when it is read again, and `SERIALIZABLE` gives the result of some order one after the other. The engines differ. PostgreSQL never shows unconfirmed data. Its default is `READ COMMITTED`, that of MySQL `REPEATABLE READ`. Under the same name a lost update is refused in PostgreSQL and happens silently in MySQL.

</details>

<details>
<summary>Alice and Bob both read a stock of 5, calculate 4 and write it. What is wrong, and what are three remedies?</summary>

Two copies are sold, and the stock is 4 instead of 3, a lost update.

1. Let the database calculate: `UPDATE products SET stock = stock - 1 WHERE product_id = 20 AND stock > 0`, and look at the number of changed rows.
2. Lock when reading: `SELECT ... FOR UPDATE`.
3. Keep a version number and write only if it is unchanged: `... SET stock = 4, version = 2 WHERE product_id = 20 AND version = 1`.

</details>

<details>
<summary>What is a deadlock, and how is it avoided?</summary>

Alice's checkout holds book 10 and wants book 20, Bob's holds 20 and wants 10. The database notices the circle and ends one of them. PostgreSQL looks after a wait of one second, MySQL at once. If every checkout takes the books in the order of their numbers, there is no circle. The program that was ended has to repeat its whole transaction, beginning with the reading.

</details>

<details>
<summary>Do readers and writers wait for each other?</summary>

In PostgreSQL and in MySQL with InnoDB they do not: whoever reads gets the version of the row that was valid before. In SQL Server at the default level they do, until `READ_COMMITTED_SNAPSHOT` is switched on. `NOLOCK` avoids the waiting there by showing prices that may never be confirmed, and rows can be missing or come twice. In SQLite it depends on the file: with the rollback journal they wait, in WAL mode they do not.

</details>

<details>
<summary>Why should a transaction not wait for a person or another company?</summary>

It holds its locks until the end. If a sale of the bestseller asks the credit card company inside the transaction, 300 ms, then only three copies per second can be sold. An open transaction also keeps `VACUUM` in PostgreSQL from removing dead rows, in all tables. So reserve the copy in one short transaction, ask, and confirm it in a second one.

</details>

## Indexing and Performance

<details>
<summary>How does a database find one order among a million with a B-tree?</summary>

The tree is sorted, and one page holds some hundred entries. In PostgreSQL three pages lead from the root to the leaf, and a fourth one, in the table, holds the row. With a thousand times as many orders it is one or two pages more. Without an index all 6,370 or so pages of the table are read. What counts is the number of pages, not of rows.

</details>

<details>
<summary>Which kinds of index are there besides the B-tree?</summary>

- **Hash:** equality only.
- **GIN**, an inverted index: for each word or element of an array the rows that contain it. It serves full-text search, arrays and `jsonb`.
- **GiST:** places, ranges, and rules such as "no two bookings overlap".
- **BRIN:** the smallest and the largest value for each block of pages. It is tiny and good for tables that grow in the order of the date.

The names are those of PostgreSQL. MySQL and SQLite have full-text and R-tree indexes besides the B-tree.

</details>

<details>
<summary>What is a clustered index?</summary>

The table itself is a tree, sorted by a key, and its leaves hold the complete rows. In MySQL with InnoDB every table is built like this, by its primary key, and every other index contains that key in place of an address. So a long key, such as a UUID stored as text, makes all indexes larger. PostgreSQL keeps its rows in a heap without an order. In SQL Server one can choose.

</details>

<details>
<summary>In which order do the columns belong in an index for <code>WHERE customer_id = 1 ORDER BY order_date DESC LIMIT 3</code>?</summary>

`(customer_id, order_date)`. First the columns that are compared with `=`, then the one to sort by, then those with a range. The three newest orders of the customer are then neighbors at one end, and nothing has to be sorted. An index on `(order_date, customer_id)` would be sorted by the day, and the orders of one customer would be scattered over all of it.

</details>

<details>
<summary>Why does the database not use my index?</summary>

- The condition matches too many rows. 96% of the orders are completed, and reading the table is cheaper.
- The column is hidden in a function: `lower(email) = ...`. Build the index on `lower(email)`.
- The pattern begins with `%`.
- The table is small, or the statistics are old. `ANALYZE` renews them.

`EXPLAIN ANALYZE` shows what was done, and how many rows were expected and found.

</details>

<details>
<summary>A query is slow. In which order do you look?</summary>

First measure which statement costs the most in total, for example with `pg_stat_statements`: one of 30 ms that runs 150 times per second is worse than a report of 300 ms. Then `EXPLAIN (ANALYZE, BUFFERS)`, and look for the step where many rows are read and few are left, or where the estimate is far from the truth. Then change one thing, usually an index or the query, and measure again. Do not forget the waiting: a query that waits for a lock does not become faster with an index.

</details>

<details>
<summary>What does an index cost?</summary>

Space, and work with every `INSERT` and `DELETE` and with many `UPDATE`s. A new order must be entered into every index of the table, each time at another place. In PostgreSQL a change of the stock can avoid this if no indexed column has changed and the page still has room (a HOT update). So drop indexes that nobody uses, but not one that enforces `UNIQUE`.

</details>

## Application Code and Caches

<details>
<summary>What is the N+1 problem?</summary>

A program fetches 100 orders with one query and then the name of the customer for each with another, 101 journeys to the server. Each is quick, so none is noticed as slow. With an ORM it happens at the dot in `order.customer.name`. The remedy is a join, or a second query with all numbers at once. Count the statements per page to find it.

</details>

<details>
<summary>How large should a connection pool be?</summary>

Small. Multiply the queries per second by the time that each one keeps a connection: 200 pages per second at 20 ms need 4 connections on average. The database cannot work on more queries at once than it has processor cores and disks for, and the others only wait inside it instead of outside. Multiply also by the number of web servers. Twenty with 50 connections each are 1,000, and PostgreSQL allows 100 by default.

</details>

<details>
<summary>What is wrong with <code>LIMIT 50 OFFSET 500000</code>?</summary>

The server reads 500,050 rows and throws nearly all of them away, also with an index. And if a new order arrives between two pages, one row appears twice. Remember the last row of the page and go on from there, in PostgreSQL with `WHERE (order_date, order_id) < ('2025-01-12', 103) ORDER BY order_date DESC, order_id DESC LIMIT 50`. The second column is needed because many orders have the same date.

</details>

<details>
<summary>In which order does a program change the price in the database and delete it from the cache?</summary>

First commit, then delete. The other way round a visitor can load the old price into the cache between the two steps, and it stays there. Even in the right order a slow reader can put an old value back, and the program can die in between. So every entry also gets a lifetime.

</details>

<details>
<summary>What happens when the cached page of the bestseller expires?</summary>

All visitors of this moment find nothing and ask the database for the same thing. With 60 visitors per second and a query of 0.2 seconds these are 12 identical queries, and with a slow one many more. Let one of them calculate while the others wait or get the old value a little longer.

</details>

<details>
<summary>Alice presses "Buy" twice because the page did not answer. How does she get only one parcel?</summary>

The program gives the purchase a key before the first attempt, and the table has a `UNIQUE` constraint on it. The second attempt then finds the first one and answers with the same order. Without the key nobody can tell a repetition from a second purchase. The same key helps when the connection breaks during a `COMMIT`.

</details>

## Security, Backups and Operations

<details>
<summary>A search box builds its SQL from pieces of text. What can a visitor do, and what is the remedy?</summary>

With `' UNION SELECT customer_id, email, 0 FROM customers --` they get all addresses in place of books. The remedy is a parameter for the value. Doubling apostrophes is not enough, since a number needs none. A login that may only read the table of the books keeps the damage small if somebody overlooks a place.

</details>

<details>
<summary>How does a shop store passwords?</summary>

Not at all. It stores the result of a slow function such as Argon2id or scrypt, with a random salt for each customer. Whoever steals the table then has to try each password for each customer, at some tries per second instead of millions. SHA-256 is too fast for this, and encryption can be undone by whoever finds the key.

</details>

<details>
<summary>Which rights does the login of the website need?</summary>

Those for its work: to read and write the rows of the shop's tables. It should not own the tables, for an owner can drop them and is not bound by row-level security. And never let it be a superuser, who can read files and start programs on the server. Give each program its own login, so that one can be locked without stopping the others.

</details>

<details>
<summary>Why is a replica no backup?</summary>

It repeats every mistake within a moment. After a wrong `DELETE` the rows are gone on both servers. A backup keeps an earlier state, at another place, and the database server must not be able to delete it. The other way round a backup is no replica: restoring 500 GB takes about an hour.

</details>

<details>
<summary>What is point-in-time recovery?</summary>

A base backup, plus all log files since then, replayed up to a chosen moment, such as just before the wrong `DELETE`. A nightly dump can only go back to the night. In PostgreSQL one sets `archive_command` and `archive_timeout`, in MySQL one keeps the binary log. Restore on a second server and copy the lost rows back, so that later orders are kept.

</details>

<details>
<summary>What are RPO and RTO?</summary>

The recovery point objective says how much work may be lost, the recovery time objective how long the shop may be closed. One backup per night means up to a day of orders. A log archive with a timeout of one minute means one minute. Both numbers are decided by the owner, because each step costs money. And only a drill shows whether they are kept: people often need as long as the machine.

</details>

<details>
<summary>How is a column renamed while the shop is open?</summary>

Not with one command, since old programs still use the old name. Add the new column, let a trigger keep both equal, fill the old rows in small portions, switch the programs over, and drop the old column some days later. Set `lock_timeout` before each `ALTER TABLE` in PostgreSQL. Otherwise one forgotten transaction makes it wait, and everybody else behind it.

</details>

<details>
<summary>Why does a server at 90% feel so much worse than one at 80%?</summary>

Requests come at random moments and queue up. By the simple formula $R = S/(1-U)$ an answer takes 5 times as long as on an empty server at 80%, and 10 times at 90%. Plan for about 70% in the busiest hour. A full disk gives no such warning: PostgreSQL then refuses to write and stops.

</details>

## Distributed Databases

<details>
<summary>What is the difference between replication and sharding?</summary>

Replication keeps the same data on several servers. It helps with reading and when a server fails, but every server still has to do all the writing. Sharding puts different data on each server and divides the writing too. Then a question without the shard key has to go to all of them, and a transaction over two shards needs a protocol of its own.

</details>

<details>
<summary>What do asynchronous and synchronous replication cost?</summary>

Asynchronous: nothing at the commit, but if the primary burns down, the last confirmed orders are missing on the replica. Synchronous: each commit waits for a journey to the replica and back. In the same building that is hardly noticeable, from Frankfurt to Sydney at least 165 ms. In PostgreSQL every commit waits if the only synchronous replica is switched off.

</details>

<details>
<summary>What does the CAP theorem say, and what does it not say?</summary>

If the network between the servers is cut, a server that is alone can either refuse requests or risk a wrong answer. So it is a choice between consistency and availability, and only during the interruption. It is no choice of two out of three, for nobody can choose that cables never break. It also says nothing about the normal day, when the price of consistency is waiting time.

</details>

<details>
<summary>Three servers hold a copy. Why are two answers enough for reading and for writing?</summary>

Because $2 + 2 > 3$. Each group of two that is read has at least one server in common with the two that have confirmed the latest write. One server may fail. With five copies three are needed, and two may fail. Four copies need three as well and survive only one failure, so an even number brings nothing.

</details>

<details>
<summary>How are two databases changed together, and what is the simpler way?</summary>

With two-phase commit all prepare, and then a coordinator lets all commit. If it dies in between, the locks of the prepared transactions stay until somebody decides. It is simpler to change one database, and to write into the same transaction what the other one has to do, into a table called outbox. A second program carries it over, perhaps twice, so the receiver must recognize a repetition.

</details>

<details>
<summary>What is a hot spot?</summary>

One shard, partition or row that gets most of the work while the others are idle. If orders are divided by ranges of their number, all new ones go to the last server. A large library's orders all have the same `customer_id`. Remedies are another key, a hash, or a second part of the key such as the month. For a single row, like the stock of a bestseller, one divides it over several rows.

</details>

## Database Engines

<details>
<summary>When is SQLite enough, and when is it not?</summary>

It is enough if one program on one computer uses the data: an app, a device, a report, a small website. A lookup needs no journey to a server. It is not enough if several computers have to write, if people have different rights, or if a second server has to take over. Set `foreign_keys = ON` in each connection, WAL mode once for the file, and write `STRICT` behind each table.

</details>

<details>
<summary>What surprises somebody who comes from PostgreSQL to MySQL?</summary>

`CREATE TABLE` commits the open transaction. `email = 0` is true for every address that does not begin with a digit. An error inside a transaction undoes only its statement, and a `COMMIT` keeps the rest. Texts are compared without regard to capital letters. An `UPDATE` without a fitting index locks all rows that it passes. There is no partial index and no `RETURNING`.

</details>

<details>
<summary>What surprises somebody who comes from MySQL to PostgreSQL?</summary>

After an error the transaction accepts nothing more until the rollback. A foreign key creates no index. Each connection is a process, so many of them need a pool in front. A changed row leaves its old version behind, and `VACUUM` has to clean it up. And `ALTER TABLE` can be rolled back together with everything else.

</details>

<details>
<summary>What survives in Redis when the process is killed?</summary>

As delivered, only the last picture of the memory, which can be an hour old. With `appendonly yes` every change goes into a log, and all confirmed changes survived in the test of the notes. A power failure can still cost the last second, since the log is brought to the disk once per second. For a cache none of this matters, for orders it does.

</details>

<details>
<summary>In MongoDB, when does an order need a transaction, and when not?</summary>

Not if everything is in one document. A change of a single document is atomic, with all the lines inside it. If the stock in another collection must change too, it needs a transaction, and for that the server has to be part of a replica set, even if it is its only member. If most changes concern several documents, tables suit the data better.

</details>

<details>
<summary>How does one design a table in Cassandra?</summary>

From the question and not from the data. Each question gets its own table, and the partition key is what is asked for with `=`, for example `PRIMARY KEY ((customer_id), order_date)` for "the orders of a customer by date". A partition must not grow without limit. There are no joins, `INSERT` overwrites without a warning, and with two writes to the same cell the later time wins.

</details>

<details>
<summary>When does a column store such as ClickHouse pay off?</summary>

When sums over very many rows are asked for all the time. It reads only the columns of the question, and packed ones. For the sum of 10 billion lines the notes calculate 8 seconds against 9 minutes in PostgreSQL, for the 1.8 million of the bookshop 2 milliseconds against 100. It is bad at single rows, wants inserts in large portions, and its primary key does not prevent duplicates.

</details>

## SQL Practice Exercises

<details>
<summary>Which customers have never ordered anything?</summary>

Runs in PostgreSQL, MySQL and SQLite.

```sql
SELECT c.name
FROM customers AS c
LEFT JOIN orders AS o ON o.customer_id = c.customer_id
WHERE o.order_id IS NULL;
```

| name |
| --- |
| Carol |

Test a column that cannot be `NULL` in a real order, best its primary key.

</details>

<details>
<summary>What was the first order of each customer?</summary>

Runs in PostgreSQL, MySQL and SQLite.

```sql
SELECT customer_id, order_id, order_date
FROM (
    SELECT customer_id, order_id, order_date,
           ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY order_date, order_id) AS place
    FROM orders
) AS numbered
WHERE place = 1
ORDER BY customer_id;
```

| customer_id | order_id | order_date |
| ---: | ---: | --- |
| 1 | 101 | 2025-01-10 |
| 2 | 103 | 2025-01-12 |

`order_id` decides between two orders of the same day. A join with `MIN(order_date)` would show both. PostgreSQL has a short form, `SELECT DISTINCT ON (customer_id) ...`.

</details>

<details>
<summary>How many orders were completed and how many are open, for each day, in one row per day?</summary>

Runs in PostgreSQL, MySQL and SQLite.

```sql
SELECT order_date,
       SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) AS completed,
       SUM(CASE WHEN status = 'open' THEN 1 ELSE 0 END) AS still_open
FROM orders
GROUP BY order_date
ORDER BY order_date;
```

| order_date | completed | still_open |
| --- | ---: | ---: |
| 2025-01-10 | 1 | 0 |
| 2025-01-12 | 1 | 1 |

PostgreSQL and SQLite also know `COUNT(*) FILTER (WHERE status = 'open')`.

</details>

<details>
<summary>Recommend books to each customer: those bought by others who have bought one of the same books.</summary>

Runs in PostgreSQL, MySQL and SQLite.

```sql
WITH bought AS (
    SELECT DISTINCT o.customer_id, i.product_id
    FROM orders AS o JOIN order_items AS i ON i.order_id = o.order_id
)
SELECT DISTINCT me.customer_id, tip.product_id
FROM bought AS me
JOIN bought AS other ON other.product_id = me.product_id
                    AND other.customer_id <> me.customer_id
JOIN bought AS tip ON tip.customer_id = other.customer_id
WHERE NOT EXISTS (
    SELECT 1 FROM bought AS mine
    WHERE mine.customer_id = me.customer_id AND mine.product_id = tip.product_id
);
```

| customer_id | product_id |
| ---: | ---: |
| 2 | 10 |

Alice and Bob both have book 20, and Bob does not have book 10 yet. Alice already has everything that Bob has bought.

</details>

<details>
<summary>By how many percent did the sales change from month to month?</summary>

Runs in PostgreSQL and SQLite. In MySQL the values are written as `VALUES ROW('2025-10', 200000), ...`.

```sql
WITH monthly(month, cents) AS (
    VALUES ('2025-10', 200000), ('2025-11', 300000), ('2025-12', 270000)
)
SELECT month, cents,
       ROUND(100.0 * (cents - LAG(cents) OVER (ORDER BY month))
             / LAG(cents) OVER (ORDER BY month), 1) AS change_percent
FROM monthly
ORDER BY month;
```

| month | cents | change_percent |
| --- | ---: | ---: |
| 2025-10 | 200000 | NULL |
| 2025-11 | 300000 | 50.0 |
| 2025-12 | 270000 | -10.0 |

`LAG` takes the row before, not the month before. If a month without sales has no row, join to a complete list of months first. The `100.0` avoids a division of integers.

</details>

<details>
<summary>What has each order cost, and which share of the sales was it?</summary>

Runs in PostgreSQL, MySQL and SQLite.

```sql
SELECT order_id,
       SUM(quantity * unit_price_cents) AS total_cents,
       ROUND(100.0 * SUM(quantity * unit_price_cents)
             / SUM(SUM(quantity * unit_price_cents)) OVER (), 1) AS percent
FROM order_items
GROUP BY order_id
ORDER BY order_id;
```

| order_id | total_cents | percent |
| ---: | ---: | ---: |
| 101 | 5500 | 45.8 |
| 102 | 1500 | 12.5 |
| 103 | 5000 | 41.7 |

The inner `SUM` adds up the lines of one order. The outer one is a window function, which runs after the grouping and adds up all orders.

</details>

<details>
<summary>Which books do not have enough copies for the orders that are still open?</summary>

Runs in PostgreSQL, MySQL and SQLite. Before it, set the stock of book 10 to 0.

```sql
SELECT p.title, p.stock, SUM(i.quantity) AS wanted
FROM products AS p
JOIN order_items AS i ON i.product_id = p.product_id
JOIN orders AS o ON o.order_id = i.order_id AND o.status = 'open'
GROUP BY p.product_id, p.title, p.stock
HAVING SUM(i.quantity) > p.stock;
```

| title | stock | wanted |
| --- | ---: | ---: |
| Database Basics | 0 | 1 |

The condition compares a sum with a column, so it belongs in `HAVING`.

</details>
