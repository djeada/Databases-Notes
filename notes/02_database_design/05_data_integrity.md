# Data Integrity: Rules That Keep the Data True

At the end of the year the bookshop has sold 100,000 calendars at 19.99 dollars each. The bank says that 1,999,000 dollars have arrived. The database says:

<!-- run: postgres -->
```sql
CREATE TABLE calendars AS
SELECT 19.99::real AS price, 19.99::numeric(10, 2) AS exact_price, 1999 AS price_cents
FROM generate_series(1, 100000);

SELECT sum(price) AS database_says, sum(exact_price), sum(price_cents) FROM calendars;
```
```text
SELECT 100000
 database_says |    sum     |    sum
---------------+------------+-----------
 1.9998366e+06 | 1999000.00 | 199900000
(1 row)
```

`1.9998366e+06` is the computer's way of writing 1,999,836.60, and that is 836.60 dollars too much. Nobody has made a typing error. No rule was violated, there was no message, and each single price looks right when one prints it. The column had the wrong type.

**Data integrity** means that what is stored is true, or at least could be. The first protection are the rules that a table declares: `NOT NULL`, `UNIQUE`, `CHECK` and foreign keys. The note on [creating tables](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/02_data_definition_language_ddl.md) introduces them one by one, and the one on [consistency](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/03_consistency.md) shows how they work together. This note is about what gets past them. We go through money, time, text and gaps, look at a price that must not follow, decide what happens when a customer goes, and sort at the end which rule belongs where.

## Money

A computer stores a `real` or `double precision` number in the binary system, and there 0.1 has no end, just as one third has no end in ours. It is cut off somewhere. Most of the time the error is invisible, and sometimes it is not:

```sql
SELECT 0.1::float8 + 0.2::float8 AS sum,
       0.1::float8 + 0.2::float8 = 0.3::float8 AS equal,
       round(2.5::float8) AS rounded, round(2.5::numeric) AS rounded_exact;
```
```text
         sum         | equal | rounded | rounded_exact
---------------------+-------+---------+---------------
 0.30000000000000004 | f     |       2 |             3
(1 row)
```

Such numbers are made for measurements, where the last digit is unsure anyway. An amount of money is not measured but counted. So count it: store whole cents in an `INTEGER`, as this shop does, or use `NUMERIC(10, 2)`, which calculates in the decimal system. In SQLite only the first way is left. It accepts the word `DECIMAL(10, 2)`, but the type of a column is [only a preference](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/02_data_definition_language_ddl.md#the-type-is-the-first-rule) there, and 0.1 becomes a binary number all the same.

Exact types do not relieve you of one decision. Alice buys three books for 9.90 with 7 percent tax. The tax on one book is 0.693. Do you round for each book, or once at the end?

```sql
SELECT 3 * round(9.90 * 0.07, 2) AS each_book, round(3 * 9.90 * 0.07, 2) AS at_the_end;
```
```text
 each_book | at_the_end
-----------+------------
      2.07 |       2.08
(1 row)
```

Both are correct, and they differ by a cent. What matters is that the invoice, the accounts and the report all do the same. So this belongs into the [requirements](https://github.com/djeada/Databases-Notes/blob/main/notes/02_database_design/01_requirements_analysis.md), and the tax that was charged should be stored and not calculated again. If there is more than one currency, it needs a column too. "1500" alone says neither cents nor dollars.

## Time

On 10 January at half past eight in the evening Alice clicks on "order", in New York. The shop's accountant sits in Berlin. We store the moment in two types, and then each of them looks at the row:

```sql
CREATE TABLE clicks (without_zone TIMESTAMP, with_zone TIMESTAMPTZ);

SET timezone = 'America/New_York';
INSERT INTO clicks VALUES ('2025-01-10 20:30', '2025-01-10 20:30');
SELECT * FROM clicks;

SET timezone = 'Europe/Berlin';
SELECT *, with_zone::date AS day FROM clicks;
```
```text
CREATE TABLE
SET
INSERT 0 1
    without_zone     |       with_zone
---------------------+------------------------
 2025-01-10 20:30:00 | 2025-01-10 20:30:00-05
(1 row)

SET
    without_zone     |       with_zone        |    day
---------------------+------------------------+------------
 2025-01-10 20:30:00 | 2025-01-11 02:30:00+01 | 2025-01-11
(1 row)
```

`TIMESTAMP` has written down what the clock on the wall showed, and nobody can say later which wall. `TIMESTAMPTZ` has understood the moment. In spite of its name it does not store a zone. It converts to universal time (UTC) when storing, and to the zone of the reader when showing. For everything that *has happened*, an order, a payment, a log entry, this is the right type.

One question remains, and no type can answer it. On which day was the order? For Alice on the 10th, for the accountant on the 11th. In a monthly report such an order can move to another month. The shop has to decide whose day counts, and then write it into the query: `with_zone AT TIME ZONE 'America/New_York'`.

![Two time axes above each other, New York and Berlin, shifted by six hours. The click at 20:30 on 10 January in New York lies at 02:30 on 11 January in Berlin](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/02_database_design/05_data_integrity_zones.svg)

Days are not all equally long, either. When the clocks change in Berlin, an hour is missing in March and there is one too many in October:

```sql
SELECT timestamptz '2025-03-30 12:00' - timestamptz '2025-03-29 12:00' AS march,
       timestamptz '2025-10-26 12:00' - timestamptz '2025-10-25 12:00' AS october,
       timestamptz '2025-03-30 02:30' AS does_not_exist,
       date '2025-01-31' + interval '1 month' AS a_month_later;
```
```text
  march   |    october     |     does_not_exist     |    a_month_later
----------+----------------+------------------------+---------------------
 23:00:00 | 1 day 01:00:00 | 2025-03-30 03:30:00+02 | 2025-02-28 00:00:00
(1 row)
```

From noon to noon it is 23 hours in March and 25 in October. Half past two did not exist in the night to 30 March, and PostgreSQL makes half past three of it without a word. Whoever pays by the hour, or adds 24 hours to get to "tomorrow at the same time", will meet these cases twice a year.

For the *future* there is a different rule. The [reading evening](https://github.com/djeada/Databases-Notes/blob/main/notes/02_database_design/01_requirements_analysis.md) on 7 February begins at 19:00 in the shop, whatever happens. If the law about summer time changes before that, 19:00 stays and the moment moves. So store the local time together with the name of the zone, `Europe/Berlin`, and convert late.

## Text that looks the same

The addresses of the customers are `UNIQUE`. Here are two more customers whose address is new:

```sql
INSERT INTO customers VALUES (4, 'Alice', 'Alice@example.com'), (5, 'Alice', 'alice@example.com ');
INSERT INTO customers VALUES (6, 'René', E'ren\u00e9@example.com'), (7, 'René', E'rene\u0301@example.com');
SELECT customer_id, email, length(email) FROM customers WHERE customer_id NOT IN (2, 3);
```
```text
INSERT 0 2
INSERT 0 2
 customer_id |       email        | length
-------------+--------------------+--------
           1 | alice@example.com  |     17
           4 | Alice@example.com  |     17
           5 | alice@example.com  |     18
           6 | rené@example.com   |     16
           7 | rené@example.com   |     17
(5 rows)
```

Alice now has three accounts. One address has a capital letter, and one has a space at the end, which gives itself away only in the length. The two Renés are even more alike. In one address the é is a single character. In the other it is an e followed by an accent, which is how some computers write file names. To the eye they are the same, and to `UNIQUE` they are not.

Decide on one form, bring every text into that form when it comes in, and let the database refuse the rest:

```sql
DELETE FROM customers WHERE customer_id IN (4, 5, 7);
CREATE UNIQUE INDEX one_account ON customers (lower(trim(normalize(email))));
INSERT INTO customers VALUES (4, 'Alice', 'Alice@example.com');
```
```text
DELETE 3
CREATE INDEX
ERROR:  duplicate key value violates unique constraint "one_account"
DETAIL:  Key (lower(TRIM(BOTH FROM NORMALIZE(email))))=(alice@example.com) already exists.
```

Not everything that is made of digits is a number, by the way. The postcode `01069` becomes 1069 in an `INTEGER` column, and the zero does not come back. The test is simple: would you ever add two of them? If not, it is text. That goes for telephone numbers and ISBNs too.

A [key](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/03_primary_key_vs_secondary_key.md) should not be any of these. An address changes, a name is not unique, and an ISBN is sometimes printed wrongly. Give each row a number that means nothing, and put a `UNIQUE` beside it for what must not occur twice.

## A price that changes after the order

*Database Basics* gets more expensive, from 15 to 17 dollars. The accountant prints the invoice of order 101 again. There are two ways to calculate it:

```sql
UPDATE products SET price_cents = 1700 WHERE product_id = 10;

SELECT sum(i.quantity * p.price_cents) AS with_the_price_today,
       sum(i.quantity * i.unit_price_cents) AS with_the_price_then
FROM order_items AS i JOIN products AS p ON p.product_id = i.product_id
WHERE i.order_id = 101;
```
```text
UPDATE 1
 with_the_price_today | with_the_price_then
----------------------+---------------------
                 5900 |                5500
(1 row)
```

Alice paid 55 dollars, and an invoice for 59 would be a forgery. The price in the order line is not a copy of the price in `products`. It is a fact of its own: *on this day this customer paid this price*. The same holds for the delivery address on an invoice, for a rate of tax and for an exchange rate. For each value that you fetch from another table, ask whether an old document should change with it.

If one also wants to know what the book cost in March, without anybody having bought it, one needs a [history of prices](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/08_triggers.md#a-history-of-prices).

## What may be missing

`NULL` means that a value is not known, or does not apply. Many rules are friendly to it, and more friendly than one expects. A condition that comes out as "unknown" is [not regarded as violated](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/03_consistency.md). And a foreign key over two columns looks away as soon as one of them is empty:

```sql
ALTER TABLE orders ADD UNIQUE (order_id, order_date);
CREATE TABLE parcels (
    parcel_id  INTEGER PRIMARY KEY,
    order_id   INTEGER,
    order_date DATE,
    FOREIGN KEY (order_id, order_date) REFERENCES orders (order_id, order_date)
);
INSERT INTO parcels VALUES (1, 999, '2025-01-10');
INSERT INTO parcels VALUES (1, 999, NULL);
SELECT * FROM parcels;
```
```text
ALTER TABLE
CREATE TABLE
ERROR:  insert or update on table "parcels" violates foreign key constraint "parcels_order_id_order_date_fkey"
DETAIL:  Key (order_id, order_date)=(999, 2025-01-10) is not present in table "orders".
INSERT 0 1
 parcel_id | order_id | order_date
-----------+----------+------------
         1 |      999 |
(1 row)
```

There is no order 999. The first attempt was refused, and the second was let through because the date is missing. (`MATCH FULL` behind the reference would forbid the half-empty key.) So the good habit is to write `NOT NULL` everywhere and to leave it out only where you can say in one sentence what the gap means. "`cancelled_at` is empty as long as the order is valid" is such a sentence.

`NOT NULL` does not keep out the empty text `''`, though, nor `'unknown'` or `'-'`, which people type when a program insists. If a value may be missing, let it be missing honestly.

## When a customer goes

Carol wants her account deleted. What about the things that refer to her? A foreign key can be told what to do, and there are three answers. We give a different one to three tables:

```sql
CREATE TABLE settings (customer_id INTEGER PRIMARY KEY REFERENCES customers ON DELETE CASCADE, language TEXT);
CREATE TABLE reviews  (review_id INTEGER PRIMARY KEY, stars INTEGER,
                       customer_id INTEGER REFERENCES customers ON DELETE SET NULL);
INSERT INTO settings VALUES (1, 'en'), (3, 'de');
INSERT INTO reviews VALUES (1, 5, 1), (2, 4, 3);

DELETE FROM customers WHERE customer_id = 3;
DELETE FROM customers WHERE customer_id = 1;

SELECT * FROM settings;
SELECT * FROM reviews;
```
```text
CREATE TABLE
CREATE TABLE
INSERT 0 2
INSERT 0 2
DELETE 1
ERROR:  update or delete on table "customers" violates foreign key constraint "orders_customer_id_fkey" on table "orders"
DETAIL:  Key (customer_id)=(1) is still referenced from table "orders".
 customer_id | language
-------------+----------
           1 | en
(1 row)

 review_id | stars | customer_id
-----------+-------+-------------
         1 |     5 |           1
         2 |     4 |
(2 rows)
```

Carol is gone. Her settings have gone with her (`CASCADE`), and her review has stayed, without a name (`SET NULL`). Alice could not be deleted, because `orders` refers to her and has no special instruction. Then the deletion is refused, and it is refused as a whole: her settings and her review are still there.

![Before and after deleting Carol: the row in customers is gone, the row in settings is gone with it, the row in reviews has lost its customer number. Deleting Alice is refused because of her orders](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/02_database_design/05_data_integrity_deleting.svg)

Choose by the meaning. Settings are a part of the customer, and nobody misses them. A review is worth something without her. Orders have to be kept, often by law, and a `CASCADE` there would delete invoices from the accounts. If a customer with orders wants to be forgotten, one [removes the name and the address](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/10_auditing_compliance_and_data_governance.md) and keeps the row. `CASCADE` should never be the answer to an annoying error message.

## Deferred constraints check at a different boundary

The owner has said that every order lists at least one book. A foreign key demands that a line has an order, but not the other way round. Could one let the order point to its first line? Then neither of them can be stored first:

<!-- run: sqlite -->
```sql
CREATE TABLE baskets (
    order_id   INTEGER PRIMARY KEY,
    first_line INTEGER NOT NULL DEFAULT 1,
    FOREIGN KEY (order_id, first_line) REFERENCES basket_lines (order_id, line_number)
        DEFERRABLE INITIALLY DEFERRED
);
CREATE TABLE basket_lines (
    order_id    INTEGER NOT NULL REFERENCES baskets (order_id),
    line_number INTEGER NOT NULL,
    product_id  INTEGER NOT NULL REFERENCES products (product_id),
    PRIMARY KEY (order_id, line_number)
);

BEGIN;
INSERT INTO baskets (order_id) VALUES (201);
COMMIT;
ROLLBACK;

BEGIN;
INSERT INTO baskets (order_id) VALUES (202);
INSERT INTO basket_lines VALUES (202, 1, 10);
COMMIT;

DELETE FROM basket_lines WHERE order_id = 202;
SELECT order_id, count(*) AS lines FROM basket_lines GROUP BY order_id;
```
```text
Error: FOREIGN KEY constraint failed
Error: FOREIGN KEY constraint failed
╭──────────┬───────╮
│ order_id │ lines │
╞══════════╪═══════╡
│      202 │     1 │
╰──────────┴───────╯
```

`DEFERRABLE INITIALLY DEFERRED` moves the check from the end of the statement to the end of the transaction. In between, order 202 may be without a line for a moment. The empty order 201 fails at its `COMMIT`, and the only line of 202 cannot be deleted either. PostgreSQL knows the same words. MySQL does not, and checks foreign keys at once.

## Data from outside

The publisher sends a list with 5,000 titles, and it contains errors. The tempting way is to switch the rules off, load everything, and switch them on again:

```sql
PRAGMA foreign_keys = OFF;
INSERT INTO order_items VALUES (101, 9, 99, 1, 1800);
PRAGMA foreign_keys = ON;
SELECT count(*) AS lines_without_a_book FROM order_items
WHERE product_id NOT IN (SELECT product_id FROM products);
PRAGMA foreign_key_check;
```
```text
╭──────────────────────╮
│ lines_without_a_book │
╞══════════════════════╡
│                    1 │
╰──────────────────────╯
╭─────────────┬───────┬──────────┬──────╮
│    table    │ rowid │  parent  │ fkid │
╞═════════════╪═══════╪══════════╪══════╡
│ order_items │     5 │ products │    0 │
╰─────────────┴───────┴──────────┴──────╯
```

Switching on again does not check what came in meanwhile. The line for the unknown book 99 is there, and only `PRAGMA foreign_key_check` finds it. (Remember also that in SQLite the rule is off [in every new connection](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/01_sqlite.md) until the program switches it on.)

Better load the list into a table of its own without rules, where all columns are text. Look there for what does not fit, with ordinary queries: dates that are none, books that are unknown, addresses that occur twice. Then copy the good rows into the real tables with all rules switched on, and send the others back with a reason. Decide beforehand whether one bad line stops the whole list.

SQLite needs a second look for another reason. It has no type for dates, and it takes whatever comes:

```sql
INSERT INTO orders VALUES (104, 2, '9.1.2025', 'open'), (105, 2, '2025-1-9', 'open');
SELECT order_id, order_date FROM orders ORDER BY order_date;
SELECT order_id FROM orders WHERE date(order_date) IS NOT order_date;
```
```text
╭──────────┬────────────╮
│ order_id │ order_date │
╞══════════╪════════════╡
│      101 │ 2025-01-10 │
│      102 │ 2025-01-12 │
│      103 │ 2025-01-12 │
│      105 │ 2025-1-9   │
│      104 │ 9.1.2025   │
╰──────────┴────────────╯
╭──────────╮
│ order_id │
╞══════════╡
│      104 │
│      105 │
╰──────────╯
```

Both new orders are from 9 January, the oldest of all, and as texts they stand at the end. `CHECK (date(order_date) IS order_date)` in the table would have refused them.

## Which rule goes where?

| The rule | Its place |
|---|---|
| what kind of value it is | the type |
| there must be one | `NOT NULL` |
| something about one row, "the quantity is positive" | `CHECK` |
| not twice, also over several columns or only among the valid rows | `UNIQUE`, a [partial unique index](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/08_covering_partial_and_expression_indexes.md) |
| it exists in another table | `FOREIGN KEY` |
| only at the end of several steps | a deferred constraint |
| something about many rows, "at most 100 copies a week" | a transaction that [locks or is serializable](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/03_consistency.md) |
| something that a person must be asked about, "ten atlases, are you sure?" | the program |

Take the first line from above that fits. The higher a rule stands in this table, the fewer people have to remember it. The website may of course check the same things once more, because it can explain an error in friendlier words. But the website is not the only one who writes, and two of its processes can check at the same moment, both find the address free, and both store it. Only the database sees all.

And some errors no rule can find. That Alice's name is misspelled, or that somebody typed 12 instead of 21, are perfectly valid rows. The rules guarantee that the data *could* be true. For the rest it helps to compare now and then with the world outside: the cash with the sales, the shelf with the stock, the bank with the invoices. The 836.60 dollars were found in this way.

## Questions

<details>
<summary>1. A colleague stores prices as <code>double precision</code> and rounds to two digits whenever a sum is shown. The sums have always been right so far. Is that good enough?</summary>

With 100,000 prices of 19.99 the sum of double precision numbers is off by less than a millionth of a dollar, so rounding hides the error in the display. What rounding in the display does not help are comparisons. `WHERE total = 0.3` finds nothing if the total was made from 0.1 and 0.2, and "paid minus owed" leaves a rest of `5.5e-17` that counts as an open invoice. Everybody who writes a query has to remember to round. With cents nobody has to.

</details>

<details>
<summary>2. A report counts the orders of each day with <code>GROUP BY with_zone::date</code>. The evening report from New York and the morning report from Berlin differ, although nothing was sold in between. Why?</summary>

The conversion to a date uses the time zone of the connection. An order from 20:30 in New York counts for the 10th there and for the 11th in Berlin. The query does not say whose day it means, so each reader gets an answer of his own. Write the zone into the query, `(with_zone AT TIME ZONE 'America/New_York')::date`, and both get the same numbers.

</details>

<details>
<summary>3. The table <code>orders</code> has <code>ON DELETE CASCADE</code> to <code>customers</code>, and <code>order_items</code> has it to <code>orders</code>. Somebody deletes a customer who has 700 orders with 1,300 lines. What is reported, and what has happened?</summary>

`DELETE 1` is reported, for the one customer. In fact 2,000 more rows have disappeared, and with them the sales of these books from all reports of the past years. The message gives no hint of it. That is the reason why one uses `CASCADE` only for things that are really a part of the parent. The lines of an order are a part of the order. The order is not a part of the customer.

</details>

<details>
<summary>4. "An e-mail address must contain an @" is written as <code>CHECK (email LIKE '%@%')</code>. Which wrong addresses does this let through, and would you make the rule stricter?</summary>

`@`, `alice@`, `alice@@example.com` and every address with a typing error in it, and also `NULL`, if the column allows it. A stricter pattern catches a few more, but it also begins to refuse addresses that are unusual and valid. No pattern can find out whether the address belongs to Alice. The shop has to send a message to it and wait for the answer. A simple rule in the table against obvious nonsense, and a confirmation by mail for the truth, is a good division of work.

</details>
