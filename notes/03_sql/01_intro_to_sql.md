# Introduction to SQL

The telephone rings in the bookshop. "Which books do you have there right now? The most expensive one first, please, it is for a present." You could walk along the shelf. Or you could ask the shop's database:

<!-- run: sqlite -->
```sql
SELECT title, price_cents
FROM products
WHERE stock > 0
ORDER BY price_cents DESC;
```
```text
╭─────────────────┬─────────────╮
│      title      │ price_cents │
╞═════════════════╪═════════════╡
│ SQL Practice    │        2500 │
│ Database Basics │        1500 │
╰─────────────────┴─────────────╯
```

The question is almost English: show title and price, from the products, where the stock is greater than zero, ordered by price, descending. It says what the answer should look like. It does not say how to find it, in which file to look, or how to sort. That is the idea of **SQL**, the Structured Query Language: you describe the result, and the database works out the way. A language of this kind is called *declarative*.

This note is about reading. You will learn how a query is worked out step by step, and you will meet half a dozen places where a query that looks right gives a wrong answer without any error message.

## The shop in four tables

A relational database keeps its data in **tables**. Each **row** of a table describes one thing, and each **column** one property of it. The shop needs four of them:

![The tables customers, orders, order_items and products with all their rows. Lines lead from Alice to orders 101 and 102, from Bob to order 103, from every order to its lines, and from every line to a book](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/03_sql/01_intro_to_sql_shop.svg)

Alice has the number 1 in the column `customer_id`. A column whose value identifies a row is the **primary key** of its table. Order 101 contains the same 1 in its own column `customer_id`, and that is how the database knows whose order it is. Such a pointer to a row of another table is a **foreign key**. Alice's name and address stand in one place only, however many books she orders. An order can contain several books, so its lines have a table of their own, `order_items`, and a line is identified by two columns together: line 2 *of order 101*.

Prices are whole numbers of cents, because computers count whole numbers exactly. `unit_price_cents` in a line looks like a copy of `price_cents`, but it is a fact of its own: what the customer paid on that day, whatever the book costs now.

You can try everything on your own computer. The queries of this note run in SQLite, a database that needs no installation beyond a [small program](https://www.sqlite.org/download.html). Save the file [`shop.sql`](https://github.com/djeada/Databases-Notes/blob/main/examples/shop.sql) and start with `sqlite3 shop.db`. Then type `.read shop.sql`, and `.mode box` and `.nullvalue NULL` for output like the one here.

## How a query is worked out

A query has parts that are called **clauses**, each starting with a word such as `FROM` or `WHERE`. You write `SELECT` first, but it is easier to think in another order:

![The query of the beginning in four steps. FROM delivers three books, WHERE crosses out the one with stock 0, SELECT keeps two columns, ORDER BY turns the two rows around](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/03_sql/01_intro_to_sql_steps.svg)

`FROM` says which rows there are. `WHERE` tests each row on its own and lets it pass or not. `SELECT` builds the columns of the answer from the rows that are left. `ORDER BY` puts them in order. The result is again a table, called the **result set**, but it is not stored anywhere. The database may in fact take a shortcut, for example with an index. It only has to deliver the same result as these steps.

The order explains things that otherwise look like whims. `WHERE stock > 0` could use a column that is not in the answer, because at that moment all columns were still there. And if you invent a name for a column in `SELECT`, `WHERE` cannot know it yet, as we shall see at the end.

A query for *all* columns is written with a star, `SELECT * FROM orders`. That is handy when you look around. In a program name the columns that you need, because a table may get new ones.

## Asking for the right rows

The condition after `WHERE` is a calculation like any other, only that its result is true or false. SQLite writes 1 and 0 for that. So you can move a condition from `WHERE` to `SELECT` and look at it:

```sql
SELECT title,
       price_cents < 2000                    AS cheap,
       price_cents BETWEEN 1500 AND 1800     AS between_them,
       product_id IN (10, 20)                AS in_the_list,
       title LIKE '%Computing%'              AS has_the_word,
       price_cents < 2000 AND NOT stock > 0  AS cheap_and_gone
FROM products;
```
```text
╭──────────────────────┬───────┬──────────────┬─────────────┬──────────────┬────────────────╮
│        title         │ cheap │ between_them │ in_the_list │ has_the_word │ cheap_and_gone │
╞══════════════════════╪═══════╪══════════════╪═════════════╪══════════════╪════════════════╡
│ Database Basics      │     1 │            1 │           1 │            0 │              0 │
│ SQL Practice         │     0 │            0 │           1 │            0 │              0 │
│ History of Computing │     1 │            1 │           0 │            1 │              1 │
╰──────────────────────┴───────┴──────────────┴─────────────┴──────────────┴────────────────╯
```

This is the best tool when a query returns rows that you did not expect. `BETWEEN` includes both ends, so the book for exactly 1500 is in. `IN` compares with a list. In a `LIKE` pattern `%` stands for any number of characters and `_` for exactly one. "Not equal" is written `<>`. Text goes into single quotes. The word after `AS`, an **alias**, gives the calculated column a name.

If a condition has several parts, mind the brackets. A customer wants a book that is either cheap or about SQL, and in any case it must be in stock:

```sql
SELECT title, stock FROM products
WHERE price_cents < 2000 OR title LIKE '%SQL%' AND stock > 0;
```
```text
╭──────────────────────┬───────╮
│        title         │ stock │
╞══════════════════════╪═══════╡
│ Database Basics      │     5 │
│ SQL Practice         │     8 │
│ History of Computing │     0 │
╰──────────────────────┴───────╯
```

*History of Computing* is not in stock. `AND` binds more tightly than `OR`, as multiplication does than addition, so the query asked for all cheap books, and besides those for SQL books in stock. With `(price_cents < 2000 OR title LIKE '%SQL%') AND stock > 0` it does what the customer meant.

## Calculating with columns

For the summer sale everything is to be 10% cheaper. Two ways to write it, one row at a time:

```sql
SELECT title,
       price_cents * (90 / 100) AS first_try,
       price_cents * 90 / 100   AS second_try,
       price_cents / 100.0      AS regular_price
FROM products;
```
```text
╭──────────────────────┬───────────┬────────────┬───────────────╮
│        title         │ first_try │ second_try │ regular_price │
╞══════════════════════╪═══════════╪════════════╪═══════════════╡
│ Database Basics      │         0 │       1350 │          15.0 │
│ SQL Practice         │         0 │       2250 │          25.0 │
│ History of Computing │         0 │       1620 │          18.0 │
╰──────────────────────┴───────────┴────────────┴───────────────╯
```

In the first try the books are free. If both numbers are integers, SQLite and PostgreSQL divide like children who have not learned fractions: 90 divided by 100 is 0, remainder 90, and the remainder is dropped. The second try multiplies first and divides 135,000 by 100. Written with a decimal point, as in `100.0`, one of the numbers is no longer an integer, and the result has decimals.

## Values that are missing

The shop begins to collect telephone numbers. The table gets a new column, Alice and Bob give their numbers, and Carol has not been asked yet:

```sql
ALTER TABLE customers ADD COLUMN phone TEXT;
UPDATE customers SET phone = '555-0101' WHERE customer_id = 1;
UPDATE customers SET phone = '555-0102' WHERE customer_id = 2;
SELECT customer_id, name, phone FROM customers;
```
```text
╭─────────────┬───────┬──────────╮
│ customer_id │ name  │  phone   │
╞═════════════╪═══════╪══════════╡
│           1 │ Alice │ 555-0101 │
│           2 │ Bob   │ 555-0102 │
│           3 │ Carol │ NULL     │
╰─────────────┴───────┴──────────╯
```

`NULL` is not a value but the mark for a missing one. Somebody has called from 555-0101, that is Alice. Who are the customers with a different number?

```sql
SELECT name FROM customers WHERE phone <> '555-0101';
```
```text
╭──────╮
│ name │
╞══════╡
│ Bob  │
╰──────╯
```

Carol is not there. She is not among the customers *with* this number either, so two questions that seem to cover everybody miss her both times. The trick from above shows why:

```sql
SELECT name, phone = '555-0101' AS the_same, phone <> '555-0101' AS different FROM customers;
```
```text
╭───────┬──────────┬───────────╮
│ name  │ the_same │ different │
╞═══════╪══════════╪═══════════╡
│ Alice │        1 │         0 │
│ Bob   │        0 │         1 │
│ Carol │ NULL     │ NULL      │
╰───────┴──────────┴───────────╯
```

Is Carol's number different from Alice's? We do not know her number, so we do not know the answer, and SQL says so. A comparison with `NULL` gives neither true nor false but `NULL`, "unknown". And `WHERE` lets a row pass only if its condition is *true*.

Even `phone = NULL` is unknown for every row, also for Carol, and finds nobody. The question whether something is missing has its own words:

```sql
SELECT name FROM customers WHERE phone <> '555-0101' OR phone IS NULL;
```
```text
╭───────╮
│ name  │
╞═══════╡
│ Bob   │
│ Carol │
╰───────╯
```

So there are three truth values in SQL, and the tables for `AND` and `OR` have a third row:

![Truth tables of AND and OR for true, false and NULL. False AND NULL is false, true OR NULL is true, and all other combinations with NULL are NULL](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/03_sql/01_intro_to_sql_unknown.svg)

You need not learn them by heart. Read `NULL` as "could be true, could be false". If the result is the same in both cases, it is known, and otherwise it is `NULL`. For Carol the last query says `NULL OR true`, and that is true whatever her number is. `NOT NULL` is `NULL` again.

Calculations are infected in the same way: `NULL + 1` is `NULL`. The function `COALESCE(phone, 'please ask')` returns the first of its arguments that is not missing and so puts something readable in its place. This is good at the end, for display. If you write a made-up value into the table instead, a 0 or an empty text, nobody can later tell "unknown" from "none".

## The first rows, and which ones

What is the latest order? Sort by date, newest first, and take one row:

```sql
SELECT order_id, order_date FROM orders ORDER BY order_date DESC LIMIT 1;
```
```text
╭──────────┬────────────╮
│ order_id │ order_date │
╞══════════╪════════════╡
│      102 │ 2025-01-12 │
╰──────────┴────────────╯
```

A week later a colleague creates an index to make another query faster. An index is an access path; it adds no data and changes none. The same question again:

```sql
CREATE INDEX orders_by_date ON orders (order_date);
SELECT order_id, order_date FROM orders ORDER BY order_date DESC LIMIT 1;
```
```text
╭──────────┬────────────╮
│ order_id │ order_date │
╞══════════╪════════════╡
│      103 │ 2025-01-12 │
╰──────────┴────────────╯
```

Both answers are correct. There were two orders on 12 January, and we have not said which one comes first. The database gives whichever it meets first, and with the index it now walks along another path. Nothing random happens here, and so tests do not find such a fault. It appears one day because of a new index, a new version or more data.

So add something that decides ties, in the simplest case the primary key: `ORDER BY order_date DESC, order_id DESC`. And without any `ORDER BY` there is no first row at all. A table has no order, even if it seems to have one on the screen.

Duplicates are another thing that a result set does not avoid by itself. Who has ordered something?

```sql
SELECT customer_id FROM orders;
SELECT DISTINCT customer_id FROM orders;
```
```text
╭─────────────╮
│ customer_id │
╞═════════════╡
│           1 │
│           1 │
│           2 │
╰─────────────╯
╭─────────────╮
│ customer_id │
╞═════════════╡
│           1 │
│           2 │
╰─────────────╯
```

The first query returns one row per *order*, and Alice has two. `DISTINCT` removes repeated rows from the answer. Before you use it, ask where the repetition comes from. Often it is a sign that the rows are not what you think they are.

## Several tables at once

Most questions need more than one table. What did each order cost, and who gets the bill? The names are in `customers`, the dates in `orders`, the prices in `order_items`:

```sql
SELECT o.order_id, c.name, SUM(i.quantity * i.unit_price_cents) AS total_cents
FROM orders AS o
JOIN customers AS c ON c.customer_id = o.customer_id
JOIN order_items AS i ON i.order_id = o.order_id
GROUP BY o.order_id, c.name
ORDER BY o.order_id;
```
```text
╭──────────┬───────┬─────────────╮
│ order_id │ name  │ total_cents │
╞══════════╪═══════╪═════════════╡
│      101 │ Alice │        5500 │
│      102 │ Alice │        1500 │
│      103 │ Bob   │        5000 │
╰──────────┴───────┴─────────────╯
```

`JOIN` follows the lines of the first picture and puts rows together that belong together. `GROUP BY` makes one row out of all lines of an order, and `SUM` adds them up: $2\cdot1500+1\cdot2500=5500$ for order 101. Both deserve an explanation of their own, and get it in the notes on [joins](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/06_joins_subqueries_and_views.md) and on [aggregate functions](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/10_aggregate_functions.md). [Window functions](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/11_window_functions.md) can put such a total beside each single line without merging the lines.

## More than questions

SQL also builds the tables, changes the rows and decides who may do that. The statements are usually sorted into four families, and you will meet the abbreviations everywhere:

| Family | What it is for | Statements | Note |
|---|---|---|---|
| DDL, data definition | build and change tables | `CREATE`, `ALTER`, `DROP` | [02](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/02_data_definition_language_ddl.md) |
| DML, data manipulation | read and change rows | `SELECT`, `INSERT`, `UPDATE`, `DELETE` | [03](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/03_data_manipulation_language_dml.md) |
| DCL, data control | say who may do what | `GRANT`, `REVOKE` | [04](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/04_data_control_language_dcl.md) |
| TCL, transaction control | make several changes one | `BEGIN`, `COMMIT`, `ROLLBACK` | [05](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/05_transaction_control_language_tcl.md) |

Some books put `SELECT` into a family of its own. Nothing depends on that.

## Three databases, three answers

SQL is an international standard, and every product follows it with exceptions of its own. Here is one line of small calculations in SQLite, PostgreSQL and MySQL:

```sql
SELECT 5500 / 3 AS per_copy, 'alice' = 'Alice' AS same, 'Alice' LIKE 'a%' AS starts_with_a, 'Order ' || 101 AS label;
```
```text
╭──────────┬──────┬───────────────┬───────────╮
│ per_copy │ same │ starts_with_a │   label   │
╞══════════╪══════╪═══════════════╪═══════════╡
│     1833 │    0 │             1 │ Order 101 │
╰──────────┴──────┴───────────────┴───────────╯
```

<!-- run: postgres -->
```sql
SELECT 5500 / 3 AS per_copy, 'alice' = 'Alice' AS same, 'Alice' LIKE 'a%' AS starts_with_a, 'Order ' || 101 AS label;
```
```text
 per_copy | same | starts_with_a |   label
----------+------+---------------+-----------
     1833 | f    | f             | Order 101
(1 row)
```

<!-- run: mysql -->
```sql
SELECT 5500 / 3 AS per_copy, 'alice' = 'Alice' AS same, 'Alice' LIKE 'a%' AS starts_with_a, 'Order ' || 101 AS label;
```
```text
+-----------+------+---------------+-------+
| per_copy  | same | starts_with_a | label |
+-----------+------+---------------+-------+
| 1833.3333 |    1 |             1 |     1 |
+-----------+------+---------------+-------+
1 row in set, 2 warnings
```

No column is the same in all three. MySQL divides integers with decimals. By default it also ignores upper and lower case in every comparison of texts, PostgreSQL never does, and SQLite does it with `LIKE` but not with `=`. The operator `||` joins two texts in the standard, in SQLite and in PostgreSQL. In MySQL it means *or*, and "text or 101" is true. The function `concat('Order ', 101)` works everywhere.

Dates are a trap too, because SQLite has no type for them and keeps the text. A forgotten zero is enough:

<!-- run: sqlite -->
```sql
SELECT order_id FROM orders WHERE order_date > '2025-1-11';
```
```text
╭──────────╮
│ order_id │
╘══════════╛
```

<!-- run: postgres -->
```sql
SELECT order_id FROM orders WHERE order_date > '2025-1-11';
```
```text
 order_id
----------
      102
      103
(2 rows)
```

PostgreSQL knows that the column holds dates and reads the text as 11 January. SQLite compares character by character, and at the sixth `0` comes before `1`, so every day of our January is "smaller" than `2025-1-11`. Dates that are always written as `2025-01-11` sort correctly even as text.

Not even an error is certain. In PostgreSQL the name that you invent in `SELECT` does not exist yet when `WHERE` is worked out, and text in double quotes is not text but the name of a column:

```sql
SELECT title, price_cents / 100 AS dollars FROM products WHERE dollars > 20;
SELECT name FROM customers WHERE name = "Alice";
```
```text
ERROR:  column "dollars" does not exist
LINE 1: ... price_cents / 100 AS dollars FROM products WHERE dollars > ...
                                                             ^
ERROR:  column "Alice" does not exist
LINE 1: SELECT name FROM customers WHERE name = "Alice";
                                                ^
```

SQLite accepts both, the second [for the sake of an old version of MySQL](https://www.sqlite.org/quirks.html) that did so too. So learn the strict form: repeat the calculation in `WHERE`, use single quotes for text, and keep double quotes for names. Then your queries can move.

The other notes of this chapter use SQLite for reading and PostgreSQL where the subject is changing, permissions or procedures, which SQLite does not have or hardly has. If two databases differ in something that matters, the text says so.

One last thing before you put SQL into a program: never build a query by pasting what a user has typed into its text. Pass such values separately, as parameters. Why, and how, is shown in the note on [databases in code](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/05_accessing_database_in_code.md#values-are-not-text).

## Questions

<details>
<summary>1. The shop wants a list of all books whose title does not contain "SQL". Later there will be books whose title has not been entered and is NULL. Which books does <code>WHERE title NOT LIKE '%SQL%'</code> return?</summary>

Those with a title in which "SQL" does not occur. A missing title contains "SQL" or it does not, nobody knows, so the condition is `NULL` and the book is not listed. If the list is meant for checking the stock, that is precisely the book that should be on it: add `OR title IS NULL`. Better still, forbid a missing title when the table is created, as `shop.sql` does with `NOT NULL`.

</details>

<details>
<summary>2. A query shows ten orders per page with <code>ORDER BY order_date DESC LIMIT 10</code>, and the next page with <code>LIMIT 10 OFFSET 10</code>. A customer complains that one order appears on both pages and another on neither. Nobody has added or changed an order. How is that possible?</summary>

The two pages are two queries. If the border between the pages falls into a day with several orders, each query may arrange these orders differently, for example because the database chooses another plan for the second one. `ORDER BY order_date DESC, order_id DESC` leaves no choice. What to do about orders that arrive while somebody turns the pages is the subject of the note on [pagination](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/09_pagination_and_large_result_sets.md).

</details>

<details>
<summary>3. What does <code>SELECT title FROM products WHERE stock = 0 OR stock <> 0</code> return, and when would a book be missing?</summary>

With our table all three books. It looks as if the condition were always true, but for a stock of `NULL` it is `NULL OR NULL`, which is `NULL`. As soon as a stock may be missing, these books disappear from the list.

</details>

<details>
<summary>4. You want the average price per copy of order 101, which has 3 copies for 5500 cents. In which of the three databases does <code>5500 / 3</code> give 1833, and what would you write to get the same decimals in all of them?</summary>

SQLite and PostgreSQL give 1833, MySQL gives 1833.3333. Make one of the numbers a decimal and round to the places you want: `ROUND(5500 / 3.0, 2)` is 1833.33 in all three. For a price in cents you would round to whole cents, and then decide what happens to the missing cent, because $3\cdot1833=5499$.

</details>
