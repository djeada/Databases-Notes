# Indexing Strategies: Design for a Specific Query

The tables of the bookshop are finished on paper: customers, orders, the lines of each order, and products. Every fact has its place. Should there also be a list of indexes, before the first book has been sold and before anything can be slow?

One can wait with most of them. An index does not change what the tables mean, and no query has to be rewritten when one is added or removed. In this it differs from every other decision in the design. But some decisions about searching are made on the first day without anybody noticing, by the way in which keys and columns are defined, and those are hard to correct later. This note goes through them.

The examples run in SQLite on a large bookshop with 50,000 customers, 1,000,000 orders and 1,820,490 lines, defined exactly as in the [introduction to SQL](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/01_intro_to_sql.md). It has keys, but nobody has thought about indexes.

## Begin with the questions

A table can be designed from the facts alone. For an index you need to know what will be asked. For the shop, the [requirements](https://github.com/djeada/Databases-Notes/blob/main/notes/02_database_design/01_requirements_analysis.md) contain at least these questions:

1. Which customer logs in with this email address?
2. What is the state of this order, and what does it contain?
3. Which are the newest orders of this customer?
4. How many copies of this book have been sold?
5. Which open orders are the oldest?

Before adding anything, look at which of them are answered well already. `EXPLAIN QUERY PLAN` shows how SQLite would go about it, without doing it:

<!-- run: sqlite big -->
```sql
EXPLAIN QUERY PLAN SELECT * FROM customers WHERE email = 'alice@example.com';
EXPLAIN QUERY PLAN SELECT * FROM orders WHERE order_id = 123456;
EXPLAIN QUERY PLAN SELECT * FROM order_items WHERE order_id = 123456;
EXPLAIN QUERY PLAN SELECT * FROM orders WHERE customer_id = 1 ORDER BY order_date DESC LIMIT 20;
EXPLAIN QUERY PLAN SELECT sum(quantity) FROM order_items WHERE product_id = 20;
EXPLAIN QUERY PLAN SELECT * FROM orders WHERE status = 'open' ORDER BY order_date LIMIT 50;
```
```text
QUERY PLAN
`--SEARCH customers USING INDEX sqlite_autoindex_customers_1 (email=?)
QUERY PLAN
`--SEARCH orders USING INTEGER PRIMARY KEY (rowid=?)
QUERY PLAN
`--SEARCH order_items USING INDEX sqlite_autoindex_order_items_1 (order_id=?)
QUERY PLAN
|--SCAN orders
`--USE TEMP B-TREE FOR ORDER BY
QUERY PLAN
`--SCAN order_items
QUERY PLAN
|--SCAN orders
`--USE TEMP B-TREE FOR ORDER BY
```

`SEARCH` means that the server goes straight to the rows, and `SCAN` that it reads the whole table. The first three questions are fine. The rule that every email address is unique can only be checked with an index, so the database has made one, and it serves the login as well. The same is true of the primary keys.

The last three read everything. How much is that? SQLite can count the small steps in which it carries out a query:

```sql
.stats vmstep
SELECT status FROM orders WHERE order_id = 123456;
SELECT count(*) FROM (SELECT * FROM orders WHERE customer_id = 1 ORDER BY order_date DESC LIMIT 20);
```
```text
╭───────────╮
│  status   │
╞═══════════╡
│ completed │
╰───────────╯
VM-steps: 9
╭──────────╮
│ count(*) │
╞══════════╡
│        7 │
╰──────────╯
VM-steps: 3000137
```

Nine steps against three million, for seven orders. On the day of the opening nobody will notice, because three steps per order are nothing when there are only a hundred orders. The number grows with the shop.

![Steps for each question against the number of orders. With the keys alone, three questions grow in proportion to the table, up to millions of steps. With three more indexes they need between a hundred and twenty thousand steps](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/02_database_design/04_indexing_strategies_growth.svg)

On the left you see the shop as it was designed. The orders of a customer and the oldest open orders lie on the same line, because both read all orders. On the right are the same questions with the three indexes at which this note will arrive. The sold copies still grow, since every sale has to be added up, but they need 250 times fewer steps. The other two cannot grow much further, since they stop at 20 and 50 rows.

## The order inside a key

The lines of an order have the primary key `(order_id, line_number)`. As a rule it would make no difference to write it the other way round, since a pair that is unique in one order is unique in the other. For the search it makes all the difference. Here is the same table with the key turned around:

```sql
.stats off
CREATE TABLE turned_items (
    order_id    INTEGER NOT NULL,
    line_number INTEGER NOT NULL,
    product_id  INTEGER NOT NULL,
    PRIMARY KEY (line_number, order_id)
);
INSERT INTO turned_items SELECT order_id, line_number, product_id FROM order_items;
EXPLAIN QUERY PLAN SELECT * FROM turned_items WHERE order_id = 123456;
```
```text
QUERY PLAN
`--SCAN turned_items
```

The index behind the key is sorted by line number first: all first lines of all orders, then all second lines. The lines of one order are scattered over it, as people with the same first name are scattered over a telephone book. So the most frequent question of the table has lost its index, and all that happened was that two words changed places. (Some databases can jump from one line number to the next if there are only a few of them. The note on [column order](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/07_composite_indexes_and_column_order.md) shows how far that goes. It is a way out and not a plan.)

This decision comes up with every table that connects two others, such as books and their authors, or customers and the books on their wish lists. The key consists of both numbers, and whichever comes first can be searched for free. If the other direction is needed too, and it usually is, that takes a second index.

## Foreign keys

`orders.customer_id` refers to a customer. Many people assume that such a reference comes with an index. SQLite has a command that looks for references without one, and it finds two:

```sql
.lint fkey-indexes
```
```text
CREATE INDEX 'order_items_product_id' ON 'order_items'('product_id'); --> products(product_id)
CREATE INDEX 'orders_customer_id' ON 'orders'('customer_id'); --> customers(customer_id)
```

It even writes the commands that would help. Why should there be an index? The first reason is that these are just the columns by which one asks: the orders *of a customer*, the sales *of a book*. The second only shows when something is deleted. Suppose that somebody registered by mistake and never ordered anything:

```sql
INSERT INTO customers VALUES (50001, 'Dora', 'dora@example.com');
EXPLAIN QUERY PLAN DELETE FROM customers WHERE customer_id = 50001;
.stats vmstep
DELETE FROM customers WHERE customer_id = 50001;
.stats off
```
```text
QUERY PLAN
|--SEARCH customers USING INTEGER PRIMARY KEY (rowid=?)
`--SCAN orders
VM-steps: 3000016
```

To delete one row, the database has read a million orders. It has to make sure that none of them belongs to Dora. If a thousand old accounts are to be removed one night, that makes a thousand times a million. In a database with many users the matter is worse, since other people's work may have to wait during the deletion.

PostgreSQL behaves in the same way as SQLite and creates no index for a reference. MySQL does. This is its list for the same four tables, on which we have not created any index either:

<!-- run: mysql -->
```sql
SELECT table_name, index_name, column_name FROM information_schema.statistics
WHERE table_schema = DATABASE() ORDER BY table_name, index_name, seq_in_index;
```
```text
+-------------+-------------+-------------+
| TABLE_NAME  | INDEX_NAME  | COLUMN_NAME |
+-------------+-------------+-------------+
| customers   | email       | email       |
| customers   | PRIMARY     | customer_id |
| order_items | PRIMARY     | order_id    |
| order_items | PRIMARY     | line_number |
| order_items | product_id  | product_id  |
| orders      | customer_id | customer_id |
| orders      | PRIMARY     | order_id    |
| products    | PRIMARY     | product_id  |
+-------------+-------------+-------------+
8 rows in set
```

`customer_id` and `product_id` are there. A design that has been fast on MySQL can lose two important indexes when it moves to another system, without any error message.

So make it a habit to decide about an index for every foreign key. It need not have the reference alone. For the orders of a customer, newest first, `(customer_id, order_date)` is better, and it serves the reference as well, because the customer comes first:

<!-- run: sqlite big -->
```sql
CREATE INDEX orders_customer_date ON orders (customer_id, order_date);
.lint fkey-indexes
INSERT INTO customers VALUES (50001, 'Dora', 'dora@example.com');
.stats vmstep
DELETE FROM customers WHERE customer_id = 50001;
SELECT count(*) FROM (SELECT * FROM orders WHERE customer_id = 1 ORDER BY order_date DESC LIMIT 20);
.stats off
```
```text
CREATE INDEX 'order_items_product_id' ON 'order_items'('product_id'); --> products(product_id)
VM-steps: 19
╭──────────╮
│ count(*) │
╞══════════╡
│        7 │
╰──────────╯
VM-steps: 101
```

Nineteen steps for the deletion and about a hundred for Alice's orders, instead of three million each. The reference that remains on the list, from the lines to the products, will get its index below.

## Values that sort the way you ask

An index is a sorted list. It helps with "from … to" and "the newest" only if the values sort in the order that you have in mind. This is decided when the data type is chosen. A shop that keeps its dates as the text it prints on the invoice gets this order:

```sql
SELECT column1 AS "date" FROM (VALUES ('12.01.2025'), ('02.02.2025'), ('01.03.2025')) ORDER BY column1;
```
```text
╭────────────╮
│    date    │
╞════════════╡
│ 01.03.2025 │
│ 02.02.2025 │
│ 12.01.2025 │
╰────────────╯
```

March, February, January. No index on such a column can find the orders of a month. Written as `2025-01-12` the order of the text is the order of time, and that is why SQLite, which has no date type, uses this form. In PostgreSQL and MySQL take the type `date`. The same goes for numbers kept as text, where `'100'` comes before `'9'`, and for email addresses with changing capital letters.

The query has to do its part. These two ask for the same month, with an index on the date in place:

```sql
CREATE INDEX orders_date ON orders (order_date);
.stats vmstep
SELECT count(*) FROM orders WHERE substr(order_date, 1, 7) = '2025-06';
SELECT count(*) FROM orders WHERE order_date >= '2025-06-01' AND order_date < '2025-07-01';
.stats off
DROP INDEX orders_date;
```
```text
╭──────────╮
│ count(*) │
╞══════════╡
│    31155 │
╰──────────╯
VM-steps: 4031168
╭──────────╮
│ count(*) │
╞══════════╡
│    31155 │
╰──────────╯
VM-steps: 93480
```

The first cuts the month out of every date and compares it, for a million orders. The index is sorted by the date and knows nothing of what `substr` will return. The second says from where to where, and reads that stretch. Write the condition on the column itself, and if you often need a calculated value such as `lower(email)`, there are [indexes on expressions](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/08_covering_partial_and_expression_indexes.md).

## A help or a rule?

An ordinary index is a help. You can create it today, in a year, or never, and the answers stay the same. A unique index is a rule about the shop: no two accounts with the same email address. It belongs into the design from the beginning, because later it may be impossible. If the rule has not been enforced for a year, there will be duplicates, and then [the index cannot be created](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/11_index_maintenance_bloat_and_online_operations.md) until somebody has decided for every pair which of the two accounts is the right one.

So go through the tables and ask for each what must not occur twice. One review for each customer and book? One open shopping basket for each customer? Write it as `UNIQUE`, not as an index with a clever name, so that the next reader sees that it is a rule. And do not add an ordinary index on the same columns. The rule has already brought one.

## The list for the opening

Three indexes are left for the three questions that are not answered yet. Each has its question written beside it:

```sql
-- newest orders of a customer; reference to customers (created above as orders_customer_date)
-- sold copies of a book; reference to products
CREATE INDEX items_product ON order_items (product_id, quantity);
-- packing: the oldest open orders
CREATE INDEX orders_open ON orders (order_date) WHERE status = 'open';

EXPLAIN QUERY PLAN SELECT sum(quantity) FROM order_items WHERE product_id = 20;
EXPLAIN QUERY PLAN SELECT * FROM orders WHERE status = 'open' ORDER BY order_date LIMIT 50;
```
```text
QUERY PLAN
`--SEARCH order_items USING COVERING INDEX items_product (product_id=?)
QUERY PLAN
`--SCAN orders USING INDEX orders_open
```

The word `SCAN` in the last plan is no reason to worry. It is the small index that is read from its beginning, it contains nothing but open orders in the right order, and after fifty of them the server stops.

The comments are the most useful part of this list. In three years somebody will ask whether an index can go, and without knowing its question nobody will dare to answer.

What did we leave out? There is no index on the title of a book, since 500 books are read through in no time. There is none on the status alone, and none on the date of all orders, because no question on the list needs it. The evaluation at the end of the year does not count, since it reads most of the orders anyway, and an index [does not help with that](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/05_indexing.md). Each further index would have to be updated with every new order. What this costs, and how to weigh it against the questions, is worked out in the note on [indexes for a workload](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/02_indexing_strategies.md).

This list is a first guess. It rests on questions that somebody has imagined, and in the running shop others will come up. That is no harm. Leave the guesses about ordinary indexes open to change, and put the care into what cannot be changed so easily: the keys and their order, the references, the types and the rules.

## Questions

<details>
<summary>1. Customers may write one review for each book. The page of a book shows its reviews, newest first, and the account page shows the reviews of the customer. Which key and which indexes does the table <code>reviews (customer_id, product_id, written_on, stars)</code> need?</summary>

The key `(customer_id, product_id)` is the rule "one review for each book", and because the customer comes first it also serves the account page and the reference to the customers. A second index `(product_id, written_on)` serves the page of the book, in the right order, and the reference to the products. With the key turned around the second index would be on the customer. Then the page of the book would find its reviews with the key, but it would have to sort them.

</details>

<details>
<summary>2. On MySQL, somebody adds the index <code>(customer_id, order_date)</code> to the orders. What happens to the index that MySQL has made for the foreign key?</summary>

It disappears without a word, because the new one can do its work:

<!-- run: mysql -->
```sql
CREATE INDEX orders_customer_date ON orders (customer_id, order_date);
SELECT index_name, column_name FROM information_schema.statistics
WHERE table_schema = DATABASE() AND table_name = 'orders' ORDER BY index_name, seq_in_index;
DROP INDEX orders_customer_date ON orders;
```
```text
Query OK, 0 rows affected
Records: 0  Duplicates: 0  Warnings: 0

+----------------------+-------------+
| INDEX_NAME           | COLUMN_NAME |
+----------------------+-------------+
| orders_customer_date | customer_id |
| orders_customer_date | order_date  |
| PRIMARY              | order_id    |
+----------------------+-------------+
3 rows in set

ERROR 1553 (HY000): Cannot drop index 'orders_customer_date': needed in a foreign key constraint
```

This is right, since an index on the customer alone would be superfluous beside it. From now on the new index does two jobs, and MySQL refuses to drop it as long as no other one can take over the reference.

</details>

<details>
<summary>3. A price is stored as text, <code>'19.90'</code>. Which books cost between 9 and 20 euros, according to an index on this column?</summary>

None at all. As text, `'9'` is greater than `'20'`, so nothing lies between them. If the query converts the text to a number, the result is right, but then the index is of no use, as with the cut-out month. Store the price as a whole number of cents, and both problems are gone.

</details>

<details>
<summary>4. "We open with fifty customers. Let us add indexes when something gets slow." Is that wrong?</summary>

For ordinary indexes it is quite sensible, if somebody keeps an eye on it. Measuring real queries is better than guessing. It is wrong for everything that has to be right from the first row: unique rules, the order of the columns in a primary key, and data types that sort. An index for each foreign key costs hardly anything at this size and prevents the surprise that comes with the first big deletion.

</details>
