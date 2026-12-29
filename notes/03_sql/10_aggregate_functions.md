# Aggregate Functions: Many Rows, One Number

"How did January go?" asks the owner of the bookshop. She does not want to see the orders. She wants a number, or perhaps one line per customer. So far every query in this chapter has returned rows that are somewhere in a table, or pairs of them. Now many rows have to become one.

January had four more orders than we have seen so far. To have everything in one place, we make a [view](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/06_joins_subqueries_and_views.md#a-name-for-a-query) with one row per order:

<!-- run: sqlite -->
```sql
INSERT INTO orders VALUES
    (104, 3, '2025-01-13', 'completed'), (105, 2, '2025-01-15', 'completed'),
    (106, 1, '2025-01-15', 'open'), (107, 3, '2025-01-18', 'cancelled');
INSERT INTO order_items VALUES
    (104, 1, 20, 1, 2500), (105, 1, 30, 1, 1800), (105, 2, 10, 1, 1500),
    (106, 1, 20, 1, 2500), (107, 1, 10, 3, 1500);

CREATE VIEW january AS
SELECT o.order_id, c.name, o.order_date, o.status, SUM(i.quantity * i.unit_price_cents) AS cents
FROM orders AS o
JOIN customers AS c ON c.customer_id = o.customer_id
JOIN order_items AS i ON i.order_id = o.order_id
GROUP BY o.order_id, c.name;

SELECT * FROM january ORDER BY order_id;
```
```text
╭──────────┬───────┬────────────┬───────────┬───────╮
│ order_id │ name  │ order_date │  status   │ cents │
╞══════════╪═══════╪════════════╪═══════════╪═══════╡
│      101 │ Alice │ 2025-01-10 │ completed │  5500 │
│      102 │ Alice │ 2025-01-12 │ open      │  1500 │
│      103 │ Bob   │ 2025-01-12 │ completed │  5000 │
│      104 │ Carol │ 2025-01-13 │ completed │  2500 │
│      105 │ Bob   │ 2025-01-15 │ completed │  3300 │
│      106 │ Alice │ 2025-01-15 │ open      │  2500 │
│      107 │ Carol │ 2025-01-18 │ cancelled │  4500 │
╰──────────┴───────┴────────────┴───────────┴───────╯
```

An **aggregate function** takes the values of a column from all rows and makes one value of them. There are five that every database has:

```sql
SELECT COUNT(*), SUM(cents), AVG(cents), MIN(cents), MAX(cents) FROM january;
```
```text
╭──────────┬────────────┬────────────────────┬────────────┬────────────╮
│ COUNT(*) │ SUM(cents) │     AVG(cents)     │ MIN(cents) │ MAX(cents) │
╞══════════╪════════════╪════════════════════╪════════════╪════════════╡
│        7 │      24800 │ 3542.8571428571427 │       1500 │       5500 │
╰──────────┴────────────┴────────────────────┴────────────┴────────────╯
```

Seven rows went in and one came out: seven orders for 248 dollars together, 35.43 dollars on average, the smallest 15 and the largest 55 dollars. `MIN` and `MAX` also work for texts and dates, so `MAX(order_date)` is the day of the last order.

## One line for each customer

Who has bought how much? For this the rows are first sorted into groups, and then each group becomes one row. `GROUP BY` says what the rows of a group have in common. The cancelled order should not count, and the owner wants to see only customers who bought for at least 80 dollars:

```sql
SELECT name, COUNT(*) AS orders, SUM(cents) AS cents
FROM january
WHERE status <> 'cancelled'
GROUP BY name
HAVING SUM(cents) >= 8000
ORDER BY cents DESC;
```
```text
╭───────┬────────┬───────╮
│ name  │ orders │ cents │
╞═══════╪════════╪═══════╡
│ Alice │      3 │  9500 │
│ Bob   │      2 │  8300 │
╰───────┴────────┴───────╯
```

There are two filters here, and they work at different moments:

![The query in four steps. WHERE crosses out the cancelled order 107. GROUP BY puts the remaining six orders into three groups for Alice, Bob and Carol. Each group becomes one row with its number of orders and its sum. HAVING crosses out Carol, whose sum is 2500](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/03_sql/10_aggregate_functions_groups.svg)

`WHERE` tests single rows, before there are any groups. `HAVING` tests the finished groups. That is why a sum cannot stand in `WHERE`, and the database says so:

```sql
SELECT name FROM january WHERE SUM(cents) >= 8000 GROUP BY name;
```
```text
Parse error: misuse of aggregate: SUM()
  SELECT name FROM january WHERE SUM(cents) >= 8000 GROUP BY name;
                   error here ---^
```

A mistake without a message is to put a condition into the wrong one of the two. Compare "customers who bought for at least 30 dollars" with this:

```sql
SELECT name, SUM(cents) AS cents FROM january WHERE cents >= 3000 AND status <> 'cancelled' GROUP BY name;
```
```text
╭───────┬───────╮
│ name  │ cents │
╞═══════╪═══════╡
│ Alice │  5500 │
│ Bob   │  8300 │
╰───────┴───────╯
```

Alice's 5500 is not what she has spent. Her two small orders were removed before the addition. The query answers another question, namely how much each customer spent *in large orders*.

## The order of the groups

In the last answer Alice comes before Bob. That looks natural, and it is an accident. SQLite has sorted the rows in order to form the groups. If it finds an index that brings them in another order, it saves the sorting:

```sql
SELECT status, COUNT(*) FROM orders GROUP BY status;
CREATE INDEX orders_by_status ON orders (status DESC);
SELECT status, COUNT(*) FROM orders GROUP BY status;
```
```text
╭───────────┬──────────╮
│  status   │ COUNT(*) │
╞═══════════╪══════════╡
│ cancelled │        1 │
│ completed │        4 │
│ open      │        2 │
╰───────────┴──────────╯
╭───────────┬──────────╮
│  status   │ COUNT(*) │
╞═══════════╪══════════╡
│ open      │        2 │
│ completed │        4 │
│ cancelled │        1 │
╰───────────┴──────────╯
```

The same query, the same data, another order. PostgreSQL can form groups with a hash table, without any sorting, and then the order looks arbitrary from the beginning. (The view and the four orders are there as well.)

<!-- run: postgres -->
```sql
SELECT customer_id, COUNT(*) FROM orders GROUP BY customer_id;
```
```text
 customer_id | count
-------------+-------
           3 |     2
           2 |     2
           1 |     3
(3 rows)
```

So the rule from the [first note](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/01_intro_to_sql.md#the-first-rows-and-which-ones) holds for groups too: if the order matters, write `ORDER BY`.

## What may stand next to a sum?

The owner would like to see the number of an order beside each customer's total. Alice has three orders. Which number should appear in her row? PostgreSQL asks this question back:

```sql
SELECT name, order_id, SUM(cents) FROM january GROUP BY name;
```
```text
ERROR:  column "january.order_id" must appear in the GROUP BY clause or be used in an aggregate function
LINE 1: SELECT name, order_id, SUM(cents) FROM january GROUP BY name...
                     ^
```

MySQL refuses as well, with different words:

<!-- run: mysql -->
```sql
SELECT name, order_id, SUM(cents) FROM january GROUP BY name;
```
```text
ERROR 1055 (42000): Expression #2 of SELECT list is not in GROUP BY clause and contains nonaggregated column 'shop.january.order_id' which is not functionally dependent on columns in GROUP BY clause; this is incompatible with sql_mode=only_full_group_by
```

SQLite answers:

<!-- run: sqlite -->
```sql
SELECT name, order_id, SUM(cents) FROM january GROUP BY name;
```
```text
╭───────┬──────────┬────────────╮
│ name  │ order_id │ SUM(cents) │
╞═══════╪══════════╪════════════╡
│ Alice │      101 │       9500 │
│ Bob   │      103 │       8300 │
│ Carol │      104 │       7000 │
╰───────┴──────────┴────────────╯
```

It has taken the number from some row of the group. In the list Alice's order 101 stands beside 9500 cents, and somebody will look for an order of 95 dollars that does not exist. MySQL does the same if somebody has taken `ONLY_FULL_GROUP_BY` out of its setting `sql_mode`. So the rule is: a column in `SELECT` either stands in the `GROUP BY` or inside an aggregate function. The one exception is a column that is fixed by the group. If you group by the primary key of `orders`, there is only one status per group, and PostgreSQL and MySQL accept it.

SQLite has a [special rule](https://www.sqlite.org/lang_select.html#bare_columns_in_an_aggregate_query) that makes such "bare" columns useful. If there is exactly one `MIN` or `MAX` in the query, they come from the row with that value:

```sql
SELECT name, order_id, MAX(cents) FROM january WHERE status <> 'cancelled' GROUP BY name;
```
```text
╭───────┬──────────┬────────────╮
│ name  │ order_id │ MAX(cents) │
╞═══════╪══════════╪════════════╡
│ Alice │      101 │       5500 │
│ Bob   │      103 │       5000 │
│ Carol │      104 │       2500 │
╰───────┴──────────┴────────────╯
```

These three really are the largest orders. No other database promises that. The [next note](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/11_window_functions.md) shows a way that works everywhere.

## Counting what is there

Customers can rate a book with one to five stars or write only a comment. Then the stars are missing:

```sql
CREATE TABLE reviews (product_id INTEGER NOT NULL, customer_id INTEGER NOT NULL, stars INTEGER, comment TEXT);
INSERT INTO reviews VALUES
    (10, 1, 5, 'helped me a lot'), (10, 2, 4, NULL), (10, 3, NULL, 'arrived with a torn cover'), (20, 2, 5, NULL), (20, 3, 5, NULL);

SELECT product_id, COUNT(*) AS reviews, COUNT(stars) AS with_stars, COUNT(DISTINCT stars) AS different,
       SUM(stars) AS sum, AVG(stars) AS average, AVG(COALESCE(stars, 0)) AS with_zeros
FROM reviews GROUP BY product_id;
```
```text
╭────────────┬─────────┬────────────┬───────────┬─────┬─────────┬────────────╮
│ product_id │ reviews │ with_stars │ different │ sum │ average │ with_zeros │
╞════════════╪═════════╪════════════╪═══════════╪═════╪═════════╪════════════╡
│         10 │       3 │          2 │         2 │   9 │     4.5 │        3.0 │
│         20 │       2 │          2 │         1 │  10 │     5.0 │        5.0 │
╰────────────┴─────────┴────────────┴───────────┴─────┴─────────┴────────────╯
```

`COUNT(*)` counts rows. `COUNT(stars)` counts the rows in which `stars` is not `NULL`, and `COUNT(DISTINCT stars)` counts different values: book 20 was rated twice, both times with 5. All aggregate functions except `COUNT(*)` leave out the missing values, so the average of book 10 is $(5+4)/2=4.5$ and not $9/3=3$. If you replace `NULL` by 0 first, you turn "did not say" into "terrible". For stars this is wrong. For "cents spent" of a customer without orders it would be right. The database cannot know, only you can.

## A sum of nothing

What does a report show for a month without orders?

```sql
SELECT COUNT(*) AS orders, SUM(cents) AS cents FROM january WHERE order_date >= '2025-02-01';
```
```text
╭────────┬───────╮
│ orders │ cents │
╞════════╪═══════╡
│      0 │ NULL  │
╰────────┴───────╯
```

The number of orders is 0, the sum is `NULL`. If you calculate on with it, everything becomes `NULL`, so write `COALESCE(SUM(cents), 0)` here. With a `GROUP BY` even that does not help, because then there is no row at all:

```sql
SELECT order_date, COUNT(*) AS orders FROM january
WHERE order_date BETWEEN '2025-01-12' AND '2025-01-15'
GROUP BY order_date ORDER BY order_date;
```
```text
╭────────────┬────────╮
│ order_date │ orders │
╞════════════╪════════╡
│ 2025-01-12 │      2 │
│ 2025-01-13 │      1 │
│ 2025-01-15 │      2 │
╰────────────┴────────╯
```

On 14 January nobody bought anything, and the day is missing. Groups are formed from the rows that exist. In a chart, the line would run straight from the 13th to the 15th. If the empty days shall appear, they have to come from somewhere else, from a list of all days, to which the orders are joined with a `LEFT JOIN`. A [recursive query](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/09_hierarchical_data.md) can produce the list:

```sql
WITH RECURSIVE days AS (
    SELECT '2025-01-12' AS day
    UNION ALL
    SELECT date(day, '+1 day') FROM days WHERE day < '2025-01-15'
)
SELECT d.day, COUNT(j.order_id) AS orders, COALESCE(SUM(j.cents), 0) AS cents
FROM days AS d LEFT JOIN january AS j ON j.order_date = d.day
GROUP BY d.day ORDER BY d.day;
```
```text
╭────────────┬────────┬───────╮
│    day     │ orders │ cents │
╞════════════╪════════╪═══════╡
│ 2025-01-12 │      2 │  6500 │
│ 2025-01-13 │      1 │  2500 │
│ 2025-01-14 │      0 │     0 │
│ 2025-01-15 │      2 │  5800 │
╰────────────┴────────┴───────╯
```

Note the `COUNT(j.order_id)`. The 14th has one row, filled with `NULL`, and `COUNT(*)` would report one order.

## The average of averages

How large is an average order? One query computes it directly, the other from the averages of the customers, perhaps because those were already in another report:

```sql
SELECT AVG(cents) AS average_order FROM january WHERE status <> 'cancelled';

SELECT AVG(their_average) AS average_of_averages
FROM (SELECT AVG(cents) AS their_average FROM january WHERE status <> 'cancelled' GROUP BY name);
```
```text
╭────────────────────╮
│   average_order    │
╞════════════════════╡
│ 3383.3333333333335 │
╰────────────────────╯
╭─────────────────────╮
│ average_of_averages │
╞═════════════════════╡
│  3272.2222222222222 │
╰─────────────────────╯
```

![Three bars whose width is the number of orders and whose height is the average order: Alice 3 orders of 3167 cents, Bob 2 of 4150, Carol 1 of 2500. The areas are the sums. The average of all orders is at 3383, the average of the three heights at 3272](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/03_sql/10_aggregate_functions_average.svg)

In the second query Carol's single order weighs as much as Alice's three. The true average is the whole area divided by the whole width:

$$
\frac{3\cdot3166.67+2\cdot4150+1\cdot2500}{3+2+1}=\frac{20{,}300}{6}=3383.33
$$

Sums and counts can be added up again later, and so can minima and maxima be compared again. Averages and `COUNT(DISTINCT ...)` cannot. If you store results per day in order to add them up later, store the sum and the count, not the average.

## Several numbers in one pass

Which part of the orders was cancelled? `FILTER` gives a single aggregate a condition of its own:

```sql
SELECT COUNT(*) AS orders,
       COUNT(*) FILTER (WHERE status = 'cancelled') AS cancelled,
       COUNT(*) FILTER (WHERE status = 'cancelled') / COUNT(*) AS share,
       ROUND(100.0 * COUNT(*) FILTER (WHERE status = 'cancelled') / COUNT(*), 1) AS percent
FROM january;
```
```text
╭────────┬───────────┬───────┬─────────╮
│ orders │ cancelled │ share │ percent │
╞════════╪═══════════╪═══════╪═════════╡
│      7 │         1 │     0 │    14.3 │
╰────────┴───────────┴───────┴─────────╯
```

A share of 0, although one order of seven was cancelled. Both counts are integers, and [an integer divided by an integer](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/01_intro_to_sql.md#three-databases-three-answers) stays an integer in SQLite and PostgreSQL. The `100.0` cures that. MySQL divides with decimals but does not know `FILTER`. There, and everywhere, `SUM(CASE WHEN status = 'cancelled' THEN 1 ELSE 0 END)` does the same.

## Totals under the totals

A report often has a line for each group and one for everything at the bottom. PostgreSQL computes both at once with `ROLLUP`:

<!-- run: postgres -->
```sql
SELECT name, status, COUNT(*) AS orders, SUM(cents) AS cents
FROM january
GROUP BY ROLLUP (name, status)
ORDER BY name, status;
```
```text
 name  |  status   | orders | cents
-------+-----------+--------+-------
 Alice | completed |      1 |  5500
 Alice | open      |      2 |  4000
 Alice |           |      3 |  9500
 Bob   | completed |      2 |  8300
 Bob   |           |      2 |  8300
 Carol | cancelled |      1 |  4500
 Carol | completed |      1 |  2500
 Carol |           |      2 |  7000
       |           |      7 | 24800
(9 rows)
```

`ROLLUP (name, status)` groups by both columns, then by `name` alone, and then not at all. An empty place means "all of them". Be careful if a column can be `NULL` itself, for then the two look the same, and only the function `GROUPING(name)` can tell them apart. And do not add up this result, or every order counts three times. MySQL writes `GROUP BY name, status WITH ROLLUP`, SQLite does not have it.

## Texts in one row

Not only numbers can be put together. For the packing list, all titles of an order shall stand in one line. The standard name is `LISTAGG`; PostgreSQL and SQLite call it `string_agg`, MySQL `GROUP_CONCAT`:

```sql
SELECT i.order_id, string_agg(p.title, ', ' ORDER BY p.title) AS books
FROM order_items AS i JOIN products AS p ON p.product_id = i.product_id
GROUP BY i.order_id ORDER BY i.order_id LIMIT 2;
```
```text
 order_id |             books
----------+-------------------------------
      101 | Database Basics, SQL Practice
      102 | Database Basics
(2 rows)
```

The `ORDER BY` inside the brackets belongs to the list, the one at the end to the rows. In MySQL there is a surprise if the lists get long:

<!-- run: mysql -->
```sql
SELECT @@group_concat_max_len;
SET group_concat_max_len = 20;
SELECT GROUP_CONCAT(title ORDER BY title SEPARATOR ', ') AS books FROM products;
SHOW WARNINGS;
```
```text
+------------------------+
| @@group_concat_max_len |
+------------------------+
|                   1024 |
+------------------------+
1 row in set

Query OK, 0 rows affected

+----------------------+
| books                |
+----------------------+
| Database Basics, His |
+----------------------+
1 row in set, 1 warning

+---------+------+---------------------------------+
| Level   | Code | Message                         |
+---------+------+---------------------------------+
| Warning | 1260 | Row 2 was cut by GROUP_CONCAT() |
+---------+------+---------------------------------+
1 row in set
```

The list was cut after 20 characters, with no more than a warning that most programs never look at. By default this happens after 1,024.

## Before you believe a sum

Three questions find most wrong reports. For what does *one row* of the input stand? In `january` it is an order; after a join with the order lines it would be a line, and `COUNT(*)` would count lines. Has a join [multiplied the rows](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/06_joins_subqueries_and_views.md#the-money-that-was-counted-twice)? And which rows are not in the sum, because they were filtered out, missing or `NULL`? It helps to compute the grand total in a second, simpler way and compare.

What a `GROUP BY` cannot do is show an order *and* the customer's total in the same line, because the single orders are gone afterwards. For that there are [window functions](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/11_window_functions.md). And if a report over many millions of rows takes too long, a [materialized view](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/04_materialized_views.md) or a [column store](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/02_row_based_vs_column_based_databases.md) will help more than another way of writing the sum.

## Questions

<details>
<summary>1. <code>SELECT COUNT(*) FROM orders WHERE status = 'returned'</code> gives one row with a 0. What does the same query give with <code>GROUP BY status</code> at the end?</summary>

No row at all. Without `GROUP BY` all rows together are one group, and this group exists even if it is empty. With `GROUP BY` there is one group per status that occurs, and none occurs. A program that reads the first row of the answer will fail on the second version.

</details>

<details>
<summary>2. You want the books that all three customers have bought. How do you ask for that with <code>HAVING</code>?</summary>

Group the order lines by book and count the different customers:

```sql
SELECT i.product_id
FROM order_items AS i JOIN orders AS o ON o.order_id = i.order_id
GROUP BY i.product_id
HAVING COUNT(DISTINCT o.customer_id) = (SELECT COUNT(*) FROM customers);
```

`DISTINCT` is needed because Alice has bought book 10 twice. In January these are the books 10 and 20. But Carol's only copies of book 10 were in the cancelled order, and if that does not count, book 20 alone is left. The question did not say which was meant.

</details>

<details>
<summary>3. The number of different customers is stored per day: 40 on Monday, 35 on Tuesday. How many different customers were there on the two days?</summary>

Somewhere between 40 and 75. If all 35 of Tuesday were there on Monday too, it is 40; if nobody came twice, it is 75. The two numbers do not say. You have to count again from the orders, or store something per day that can be merged, for instance a [HyperLogLog](https://redis.io/docs/latest/develop/data-types/probabilistic/hyperloglogs/), which gives an approximate answer.

</details>

<details>
<summary>4. A book has the reviews 5, 5 and a review without stars; another has a single 5. Both have the average 5. The shop wants to show the best-rated books first. What is missing in the query?</summary>

The number of ratings. One happy friend of the author is enough for an average of 5. You could demand a minimum, `HAVING COUNT(stars) >= 10`, or show the count beside the average, or mix in a few imaginary average ratings, so that a book has to earn its distance from the middle. The aggregate function computes the average correctly in all cases. Whether the average is the right number is another question.

</details>
