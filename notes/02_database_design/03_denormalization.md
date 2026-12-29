# Denormalization: Storing Something Twice on Purpose

The shop's tables are in good order. Each fact stands in one place, just as the [previous note](https://github.com/djeada/Databases-Notes/blob/main/notes/02_database_design/02_normalization.md) demands. Then a colleague says: "To show one order we have to join four tables. Joins are slow. Let us put everything into one table, as it used to be."

The other colleague says that this is forbidden. Neither of them has measured anything.

Storing a fact or a result a second time, on purpose, to read it faster, is called **denormalization**. It is not forbidden. It is a trade: you read less and in return you have to look after a copy. This note measures both sides with the big shop, a million orders with 1.8 million lines, and then shows what "looking after" means, because that is where it usually goes wrong.

## Are joins slow?

The program [`copies.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/02_database_design/copies.py) puts three questions to PostgreSQL. First it asks the normalized tables, with the indexes that belong to them. Then it stores something twice and asks again. It counts pages, the blocks of 8 kB in which PostgreSQL reads. Unlike a time, this number does not depend on what else the computer is doing.

For the first and third question the copy is one flat table with all columns of all four tables. For the second it is a column in `orders` with the total of the order, and an index on it.

<!-- run: postgres big -->
```console
$ python -m copies
pages for                  every fact once   with a copy
the page of one order                   16             4
the ten largest orders              16,578            13
one book on one day                 18,060             4

rows for a new title                     1       110,495
megabytes of the tables                144           256
```

![Pages for three questions on a logarithmic axis. For the page of one order 16 with joins and 4 with a copy. For the ten largest orders 16,578 against 13. For one book on one day 18,060 against 4](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/02_database_design/03_denormalization_pages.svg)

The first line is the page of an order, with the name of the customer and the titles of the books. This is the question that started the quarrel. Joining four tables costs 16 pages, and the flat table 4. That is four times as much, and still nothing at all. Both answers take less than a millisecond, and the way from the server to the browser takes many times longer. A join is slow when it has to put a lot of rows together. For a handful of rows that are found through a key it is not.

The other two lines are different. *Which are the ten largest orders?* The size of an order is not written down anywhere. PostgreSQL has to add up all 1.8 million lines to find out which ten to show. With the total in the row of the order, and an index on it, the ten largest are the last ten entries of the index.

*How many copies of our best seller were sold on 16 December?* The number of the book is in `order_items`, and the day is in `orders`. An index can only cover columns of one table. So PostgreSQL collects 110,495 lines of the book on the one side and 2,067 orders of the day on the other, and brings them together to find 226 lines that belong to both. When the day stands beside the book, one index over both columns leads straight to them.

This gives a rule that is more useful than "joins are slow". A copy pays when you want to **search, sort or add up** by something that no single table contains. It rarely pays for merely showing things.

## The price

The last two lines of the output are the other side. The flat table is larger than the four tables that it was made from, 256 MB instead of 144, since every line carries the name, the address and the title with it. And when the best seller gets a new title, one row has to be changed in `products` and 110,495 in the flat table.

Whether the trade is good depends on how often each side happens. Say that a page of the website asks for a stored total 10,000 times a day, and each time saves 16,565 pages. An order changes perhaps three times in its life, and each time one more row has to be written. There is nothing to discuss. If on the other hand the director looks at the ten largest orders once a month, then it is one second a month, and a copy that has to be right all the time is a poor bargain.

Before you decide for a copy, look at two cheaper things. Is there an [index](https://github.com/djeada/Databases-Notes/blob/main/notes/02_database_design/04_indexing_strategies.md) missing? And does the query read more than it needs? Both help without a second truth.

## The copy goes wrong

Suppose the total is worth it. The program has left its new column behind, and we go on with it. The last order of the year is still open:

```sql
SELECT o.order_id, c.name, o.status, i.quantity, i.unit_price_cents, o.total_cents
FROM orders AS o JOIN customers AS c USING (customer_id) JOIN order_items AS i USING (order_id)
WHERE o.order_id = 1000000;
```
```text
 order_id |    name    | status | quantity | unit_price_cents | total_cents
----------+------------+--------+----------+------------------+-------------
  1000000 | Luca Silva | open   |        1 |             2400 |        2400
(1 row)
```

The order lines remain the **source of truth**. The total is derived from them, and if the two disagree, the lines are right. From now on every program that changes a line has to change the total as well. Of course both belong into one [transaction](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/01_transactions_intro.md), so that never only one of them is saved. This is not hard to write. Let us see whether it is enough.

Luca adds a book on his telephone (session A), and at the same moment somebody in the shop adds another one for him (session B). Both programs do as they should: add the line, calculate the total anew, commit.

```text
A> BEGIN;
BEGIN
A> INSERT INTO order_items VALUES (1000000, 2, 20, 1, 2500);
INSERT 0 1
B> BEGIN;
BEGIN
B> INSERT INTO order_items VALUES (1000000, 3, 30, 1, 1800);
INSERT 0 1
A> UPDATE orders SET total_cents = (SELECT sum(quantity * unit_price_cents) FROM order_items WHERE order_id = 1000000) WHERE order_id = 1000000;
UPDATE 1
B> UPDATE orders SET total_cents = (SELECT sum(quantity * unit_price_cents) FROM order_items WHERE order_id = 1000000) WHERE order_id = 1000000;
(B waits)
A> COMMIT;
COMMIT
(B goes on)
UPDATE 1
B> COMMIT;
COMMIT
```

Everything was confirmed. Now compare all the totals with their lines:

```sql
SELECT order_id, total_cents AS stored, sum(quantity * unit_price_cents) AS real
FROM orders LEFT JOIN order_items USING (order_id)
GROUP BY order_id
HAVING total_cents <> coalesce(sum(quantity * unit_price_cents), 0);
```
```text
 order_id | stored | real
----------+--------+------
  1000000 |   4200 | 6700
(1 row)
```

A million orders are right, and one is 25 dollars too low. When B began to add up, A had not committed yet, and so B could not see A's line. B then waited for the row of the order, and when it was free, wrote the sum that it had calculated from what it knew: $2{,}400+1{,}800=4{,}200$. The real sum is $2{,}400+2{,}500+1{,}800=6{,}700$.

![A timeline with two sessions. A adds a line of 2500, B adds a line of 1800. A stores the total 4900. B's total is calculated without A's line, waits for the lock, and overwrites 4900 with 4200. The real total is 6700](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/02_database_design/03_denormalization_race.svg)

This is the danger of every copy. No statement has failed, and no message appears. The two simply drift apart, a little every week, until a customer complains.

There are two good remedies. One is to add only the difference and leave the adding to the database, as in `total_cents = total_cents + 1800`. An `UPDATE` always works with the latest version of the row, so nothing is lost. The other is to lock the row of the order *before* touching its lines, with `SELECT ... FOR UPDATE`. Then the second program waits at the beginning and sees everything when its turn comes. The note on [double booking](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/04_double_booking_problem.md) compares both.

Whichever you take, do it everywhere. A line can be added, changed, deleted, or moved to another order, in which case two totals change. There is the website, the program in the shop, the import on Sunday, and the colleague who corrects something by hand. One way to catch all of them is a [trigger](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/08_triggers.md), which runs inside the database whoever makes the change.

## Copies that cannot be wrong

Best of all is a copy that the database itself keeps equal. There are more of these than one would think.

Two of them help with our second and third question. A value that follows from *the same row*, such as the price of a line, can be a **generated column**. The day of the order in each line is a copy from another table, and a **foreign key over two columns** can guard it. Here is a new table for the lines in the small shop, with both:

<!-- run: sqlite -->
```sql
CREATE UNIQUE INDEX order_and_day ON orders (order_id, order_date);

CREATE TABLE lines (
    order_id         INTEGER NOT NULL,
    line_number      INTEGER NOT NULL,
    order_date       DATE NOT NULL,
    quantity         INTEGER NOT NULL,
    unit_price_cents INTEGER NOT NULL,
    line_cents       INTEGER GENERATED ALWAYS AS (quantity * unit_price_cents) STORED,
    PRIMARY KEY (order_id, line_number),
    FOREIGN KEY (order_id, order_date) REFERENCES orders (order_id, order_date) ON UPDATE CASCADE
);
INSERT INTO lines SELECT order_id, line_number, order_date, quantity, unit_price_cents
FROM order_items JOIN orders USING (order_id);
```

Now try to spoil them. We write a wrong sum into a line, then a wrong day, and at last we correct the day in the order itself:

```sql
UPDATE lines SET line_cents = 1;
UPDATE lines SET order_date = '2025-02-01' WHERE order_id = 101;
UPDATE orders SET order_date = '2025-01-11' WHERE order_id = 101;
SELECT * FROM lines;
```
```text
Parse error: cannot UPDATE generated column "line_cents"
Error: FOREIGN KEY constraint failed
╭──────────┬─────────────┬────────────┬──────────┬──────────────────┬────────────╮
│ order_id │ line_number │ order_date │ quantity │ unit_price_cents │ line_cents │
╞══════════╪═════════════╪════════════╪══════════╪══════════════════╪════════════╡
│      101 │           1 │ 2025-01-11 │        2 │             1500 │       3000 │
│      101 │           2 │ 2025-01-11 │        1 │             2500 │       2500 │
│      102 │           1 │ 2025-01-12 │        1 │             1500 │       1500 │
│      103 │           1 │ 2025-01-12 │        2 │             2500 │       5000 │
╰──────────┴─────────────┴────────────┴──────────┴──────────────────┴────────────╯
```

The first two are refused. The third has changed the day in `orders`, and `ON UPDATE CASCADE` has carried it to both lines of the order. One pays with an additional index and some work at each change, and in return nobody has to remember anything.

An index is itself such a copy, by the way. It holds the values of its columns a second time, in another order, and the database keeps it correct at every change. That is why it is always the first thing to try.

## Copies that may be old

Not every copy has to be right this second. The list of the best sellers on the front page may be an hour old, and the sales of last month do not change any more. Then the question is how old it may become, and who renews it.

A **materialized view** is a query whose result is stored, and which is [calculated anew on command](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/04_materialized_views.md). A **cache** beside the database keeps results for some minutes and [forgets them then](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/03_database_caching.md). A separate database for reports is filled during the night and has [flat tables by design](https://github.com/djeada/Databases-Notes/blob/main/notes/13_big_data/01_data_warehousing.md). In all three cases the drift is limited, because the copy is thrown away from time to time and built from the source. A total that has never been checked since 2023 has no such limit.

If a copy is kept up to date by messages, "order 1000000: plus 1800", remember that a message can arrive twice. "The total is now 6700" does no harm the second time, "plus 1800" does.

Some systems are built on copies. A [document](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/05_document_modeling.md) contains the lines of the order and the titles of the books, and in [Cassandra](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/07_wide_column_modeling.md) one makes a table for each question. The advantages and the duties are the same as here. Only the foreign keys that could help are missing.

## What is not a copy

`order_items` has a `unit_price_cents`, and `products` has a price as well. It looks like denormalization and is not. The line says what the book cost *then*, and nobody may "correct" it when the price changes. The same is true of the address on an invoice that has been sent. Ask what should happen to the second value when the first one changes. If it has to follow, it is a copy. If it must not follow, it is [a fact of its own](https://github.com/djeada/Databases-Notes/blob/main/notes/02_database_design/05_data_integrity.md#a-price-that-changes-after-the-order).

## If you do it

Write five things beside the definition of the column, in the database itself if you like (`COMMENT ON COLUMN`): which question it is for, where the truth stands, who keeps it up to date, how old it may be, and with which query one checks and repairs it. For our total, the check is the query from above that compared it with the lines. Let it run every night. If it finds a row, do not only repair it. Somewhere there is a program that does not know about the copy.

And ask the first question again after a year. Sometimes the page for which the column was made no longer exists, and every order is still paying for it.

## Questions

<details>
<summary>1. The shop wants to show the number of copies sold beside each book. It is requested 50,000 times a day, and there are 1,700 new order lines per day. Calculate, store or something in between?</summary>

Calculating means adding up up to 110,495 lines at each request, for a number that hardly changes. A column `sold` in `products` would be right at every moment. But then all orders of the best seller must change the same row, and they [wait for each other](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/08_triggers.md#the-row-that-everybody-waits-for). Nobody will notice if the number is ten minutes old. So let one query calculate all 500 numbers every ten minutes and store them. That is 144 runs a day instead of 50,000.

</details>

<details>
<summary>2. In the race both sessions did everything inside a transaction. Why did that not help?</summary>

A transaction promises that its own changes come together or not at all. It does not promise that nothing happens beside it. Both sessions kept this promise: each line was saved together with a total. But B's total rested on a sum in which A's line was missing. With the isolation level [`REPEATABLE READ`](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/05_serializable_vs_repeatable_read.md), PostgreSQL would have refused B's `UPDATE` with an error, and the program could have started again.

</details>

<details>
<summary>3. Instead of <code>total_cents</code> somebody proposes a column <code>number_of_lines</code> in <code>orders</code>, "to show it in the list". Which of the three kinds of questions is this, and what do you advise?</summary>

It is only for showing. The list has perhaps 20 orders, and counting the lines of 20 orders through the primary key costs a few dozen pages. So the column saves very little and has to be maintained at each change. It would be different if somebody wanted to *search* by it, "all orders with more than four lines". Then it would be the case of the ten largest orders again.

</details>

<details>
<summary>4. The nightly check finds 12 orders with a wrong total. A colleague repairs them with one <code>UPDATE</code> and closes the ticket. What is missing?</summary>

The cause. Look at what the twelve have in common: were they changed by the same program, on the same day, by two people at once? Without that there will be twelve others next week. It is also worth asking who has used the wrong totals in the meantime. If invoices were sent, a correct column does not bring them back.

</details>
