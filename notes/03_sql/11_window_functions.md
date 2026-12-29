# Window Functions: Looking at the Neighbors

The owner of the bookshop has seen the [totals of January](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/10_aggregate_functions.md) and now wants a list of the orders after all. But beside each order she would like to see what share it has in the customer's total, how the sales have added up until then, and how many days have passed since the customer's last order.

A `GROUP BY` cannot give her that. It makes one row out of each group, and the single orders are gone. What is needed is a function that looks at other rows while the row itself stays. This is a **window function**. It looks through a window at a part of the table, and you say which part it is.

We work with the six orders of January that were not cancelled, one row per order:

<!-- run: sqlite -->
```sql
CREATE TABLE sales (order_id INTEGER PRIMARY KEY, name TEXT NOT NULL, order_date TEXT NOT NULL, cents INTEGER NOT NULL);
INSERT INTO sales VALUES
    (101, 'Alice', '2025-01-10', 5500), (102, 'Alice', '2025-01-12', 1500), (103, 'Bob', '2025-01-12', 5000),
    (104, 'Carol', '2025-01-13', 2500), (105, 'Bob', '2025-01-15', 3300), (106, 'Alice', '2025-01-15', 2500);
```

## A total beside every row

What does each customer spend altogether, and what share has this order?

```sql
SELECT order_id, name, cents,
       SUM(cents) OVER (PARTITION BY name) AS customer_total,
       ROUND(100.0 * cents / SUM(cents) OVER (PARTITION BY name), 1) AS percent
FROM sales
ORDER BY order_id;
```
```text
╭──────────┬───────┬───────┬────────────────┬─────────╮
│ order_id │ name  │ cents │ customer_total │ percent │
╞══════════╪═══════╪═══════╪════════════════╪═════════╡
│      101 │ Alice │  5500 │           9500 │    57.9 │
│      102 │ Alice │  1500 │           9500 │    15.8 │
│      103 │ Bob   │  5000 │           8300 │    60.2 │
│      104 │ Carol │  2500 │           2500 │   100.0 │
│      105 │ Bob   │  3300 │           8300 │    39.8 │
│      106 │ Alice │  2500 │           9500 │    26.3 │
╰──────────┴───────┴───────┴────────────────┴─────────╯
```

Six rows went in and six came out. `SUM` is the function that we know. The `OVER` turns it into a window function, and the brackets describe the window. `PARTITION BY name` means: from here you see only the rows with the same name. For each of Alice's orders these are her three orders, and the sum is 9500 each time. With empty brackets, `SUM(cents) OVER ()`, every row sees the whole table.

![The six orders. The window of order 102 contains the three orders of Alice, and their sum of 9500 is written beside the row. The window of order 103 contains the two orders of Bob with the sum 8300](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/03_sql/11_window_functions_partition.svg)

## A running total, and a jump

How had the sales added up after each order? For this the rows need an order, and `ORDER BY` inside the window gives them one:

```sql
SELECT order_id, order_date, cents,
       SUM(cents) OVER (ORDER BY order_date) AS total_so_far
FROM sales
ORDER BY order_id;
```
```text
╭──────────┬────────────┬───────┬──────────────╮
│ order_id │ order_date │ cents │ total_so_far │
╞══════════╪════════════╪═══════╪══════════════╡
│      101 │ 2025-01-10 │  5500 │         5500 │
│      102 │ 2025-01-12 │  1500 │        12000 │
│      103 │ 2025-01-12 │  5000 │        12000 │
│      104 │ 2025-01-13 │  2500 │        14500 │
│      105 │ 2025-01-15 │  3300 │        20300 │
│      106 │ 2025-01-15 │  2500 │        20300 │
╰──────────┴────────────┴───────┴──────────────╯
```

With an `ORDER BY` the window no longer contains everything, only the rows from the beginning up to the current one. But look at 12 January. After order 101 there were 5500 cents, and then the total jumps to 12000, for order 102 already, which cost only 1500. The same happens on the 15th.

The reason is what "up to the current row" means if you do not say it exactly. The part of the partition that the function sees is called the **frame**. By default it is `RANGE BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW`, and `RANGE` counts by *value*. All rows with the same date belong to the current one, even those that stand below it. `ROWS` counts rows:

```sql
SELECT order_id, order_date, cents,
       SUM(cents) OVER (ORDER BY order_date) AS by_range,
       SUM(cents) OVER (ORDER BY order_date, order_id
                        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS by_rows
FROM sales
ORDER BY order_id;
```
```text
╭──────────┬────────────┬───────┬──────────┬─────────╮
│ order_id │ order_date │ cents │ by_range │ by_rows │
╞══════════╪════════════╪═══════╪══════════╪═════════╡
│      101 │ 2025-01-10 │  5500 │     5500 │    5500 │
│      102 │ 2025-01-12 │  1500 │    12000 │    7000 │
│      103 │ 2025-01-12 │  5000 │    12000 │   12000 │
│      104 │ 2025-01-13 │  2500 │    14500 │   14500 │
│      105 │ 2025-01-15 │  3300 │    20300 │   17800 │
│      106 │ 2025-01-15 │  2500 │    20300 │   20300 │
╰──────────┴────────────┴───────┴──────────┴─────────╯
```

![The frame of order 102 twice. With RANGE it reaches down to the end of 12 January and includes order 103, sum 12000. With ROWS it ends at the row itself, sum 7000](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/03_sql/11_window_functions_frames.svg)

Neither is wrong. `RANGE` answers "what was the total at the end of that day", `ROWS` answers "what was the total after this order". The trouble is that the default gives the first answer to people who wanted the second, and that nobody notices as long as all dates in the test data are different.

The second `ORDER BY` also contains `order_id`. With `ROWS` the database has to put equal dates into *some* order, and without this tie-breaker it could be another one next time.

## First, second, third

Which orders were the largest? Three functions number the rows, and they differ only when two rows are equal:

```sql
SELECT order_id, cents,
       ROW_NUMBER() OVER (ORDER BY cents DESC) AS row_number,
       RANK()       OVER (ORDER BY cents DESC) AS rank,
       DENSE_RANK() OVER (ORDER BY cents DESC) AS dense_rank
FROM sales
ORDER BY cents DESC, order_id;
```
```text
╭──────────┬───────┬────────────┬──────┬────────────╮
│ order_id │ cents │ row_number │ rank │ dense_rank │
╞══════════╪═══════╪════════════╪══════╪════════════╡
│      101 │  5500 │          1 │    1 │          1 │
│      103 │  5000 │          2 │    2 │          2 │
│      105 │  3300 │          3 │    3 │          3 │
│      104 │  2500 │          4 │    4 │          4 │
│      106 │  2500 │          5 │    4 │          4 │
│      102 │  1500 │          6 │    6 │          5 │
╰──────────┴───────┴────────────┴──────┴────────────╯
```

Orders 104 and 106 both cost 2500. `ROW_NUMBER` gives them different numbers all the same, and which one gets the 4 is chance. `RANK` puts both in fourth place, and the next one is sixth, as in sports. `DENSE_RANK` leaves no gap, so its last number says how many different amounts there are. If the shop gives a present to the four largest orders, `RANK() <= 4` gives five presents, `ROW_NUMBER() <= 4` disappoints either Carol or Alice, and `LIMIT 4` does so too, without telling you.

There is also `NTILE(4)`, which divides the rows into four parts of as equal a size as possible, for instance for "the top quarter".

## Not in WHERE

Now the most common use of all: the latest order of each customer. Number the orders of every customer, the latest first, and keep number one:

```sql
SELECT * FROM sales
WHERE ROW_NUMBER() OVER (PARTITION BY name ORDER BY order_date DESC, order_id DESC) = 1;
```
```text
Parse error: misuse of window function ROW_NUMBER()
  SELECT * FROM sales WHERE ROW_NUMBER() OVER (PARTITION BY name ORDER BY order_
              error here ---^
```

The database [works out a query in steps](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/01_intro_to_sql.md#how-a-query-is-worked-out). First comes `WHERE`, then `GROUP BY` and `HAVING`, and only after that, together with `SELECT`, the windows. When `WHERE` tests a row, the numbers do not exist yet. So compute them in an inner query and filter in the outer one:

```sql
WITH numbered AS (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY name ORDER BY order_date DESC, order_id DESC) AS n
    FROM sales
)
SELECT name, order_id, order_date, cents FROM numbered WHERE n = 1 ORDER BY name;
```
```text
╭───────┬──────────┬────────────┬───────╮
│ name  │ order_id │ order_date │ cents │
╞═══════╪══════════╪════════════╪═══════╡
│ Alice │      106 │ 2025-01-15 │  2500 │
│ Bob   │      105 │ 2025-01-15 │  3300 │
│ Carol │      104 │ 2025-01-13 │  2500 │
╰───────┴──────────┴────────────┴───────╯
```

With `n <= 3` it would be the last three. The order of the steps has a second consequence. A `WHERE` in the *same* query as the window removes rows that the window then does not see. A running total with `WHERE order_date >= '2025-01-13'` starts at 0 on the 13th, and the first days are missing from it.

## The row before

How long do customers wait until they come back, and do they buy more or less than the time before? `LAG` fetches a value from the previous row of the window, `LEAD` from the next one:

```sql
SELECT name, order_id, order_date,
       julianday(order_date) - julianday(LAG(order_date) OVER w) AS days_since,
       cents,
       cents - LAG(cents) OVER w AS change
FROM sales
WINDOW w AS (PARTITION BY name ORDER BY order_date, order_id)
ORDER BY name, order_date;
```
```text
╭───────┬──────────┬────────────┬────────────┬───────┬────────╮
│ name  │ order_id │ order_date │ days_since │ cents │ change │
╞═══════╪══════════╪════════════╪════════════╪═══════╪════════╡
│ Alice │      101 │ 2025-01-10 │ NULL       │  5500 │ NULL   │
│ Alice │      102 │ 2025-01-12 │        2.0 │  1500 │  -4000 │
│ Alice │      106 │ 2025-01-15 │        3.0 │  2500 │   1000 │
│ Bob   │      103 │ 2025-01-12 │ NULL       │  5000 │ NULL   │
│ Bob   │      105 │ 2025-01-15 │        3.0 │  3300 │  -1700 │
│ Carol │      104 │ 2025-01-13 │ NULL       │  2500 │ NULL   │
╰───────┴──────────┴────────────┴────────────┴───────┴────────╯
```

The first order of every customer has no row before it, and the result is `NULL`. `WINDOW w AS` gives a window a name if it is used several times. (`julianday` is SQLite's way to subtract dates. In PostgreSQL one simply writes the minus sign.)

`FIRST_VALUE` and `LAST_VALUE` fetch from the ends of the window. The second one has disappointed many people. "The last order of the customer" beside each order:

```sql
SELECT name, order_id,
       LAST_VALUE(order_id) OVER (PARTITION BY name ORDER BY order_date) AS last_order,
       LAST_VALUE(order_id) OVER (PARTITION BY name ORDER BY order_date
                                  ROWS BETWEEN CURRENT ROW AND UNBOUNDED FOLLOWING) AS really_last
FROM sales
ORDER BY name, order_id;
```
```text
╭───────┬──────────┬────────────┬─────────────╮
│ name  │ order_id │ last_order │ really_last │
╞═══════╪══════════╪════════════╪═════════════╡
│ Alice │      101 │        101 │         106 │
│ Alice │      102 │        102 │         106 │
│ Alice │      106 │        106 │         106 │
│ Bob   │      103 │        103 │         105 │
│ Bob   │      105 │        105 │         105 │
│ Carol │      104 │        104 │         104 │
╰───────┴──────────┴────────────┴─────────────╯
```

In the first column every order is its own last one. It is the default frame again. It ends at the current row, and the last value of a window that ends here is the one that is here. The second column has a frame that reaches to the end.

## The last three days

Sales go up and down, and so one likes to look at the average of the last three days. First the sales per day, then the average, in three ways:

```sql
WITH per_day AS (
    SELECT order_date, SUM(cents) AS cents FROM sales GROUP BY order_date
)
SELECT order_date, cents,
       ROUND(AVG(cents) OVER (ORDER BY order_date ROWS BETWEEN 2 PRECEDING AND CURRENT ROW)) AS three_rows,
       ROUND(AVG(cents) OVER (ORDER BY julianday(order_date) RANGE BETWEEN 2 PRECEDING AND CURRENT ROW)) AS three_days,
       ROUND(SUM(cents) OVER (ORDER BY julianday(order_date) RANGE BETWEEN 2 PRECEDING AND CURRENT ROW) / 3.0) AS with_empty_days
FROM per_day
ORDER BY order_date;
```
```text
╭────────────┬───────┬────────────┬────────────┬─────────────────╮
│ order_date │ cents │ three_rows │ three_days │ with_empty_days │
╞════════════╪═══════╪════════════╪════════════╪═════════════════╡
│ 2025-01-10 │  5500 │     5500.0 │     5500.0 │          1833.0 │
│ 2025-01-12 │  6500 │     6000.0 │     6000.0 │          4000.0 │
│ 2025-01-13 │  2500 │     4833.0 │     4500.0 │          3000.0 │
│ 2025-01-15 │  5800 │     4933.0 │     4150.0 │          2767.0 │
╰────────────┴───────┴────────────┴────────────┴─────────────────╯
```

Look at the 15th. `three_rows` takes the last three rows, but these are the 12th, 13th and 15th, for on the 14th [nothing was sold and there is no row](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/10_aggregate_functions.md#a-sum-of-nothing). So it looks at four days. `RANGE` with a distance goes by the date and takes the 13th to the 15th. It finds two rows there, however, and divides by two. Only the third column divides by three days, and it is the one that most people mean: $(2500+0+5800)/3=2767$ cents a day, and not 4933. In PostgreSQL the distance is written `RANGE BETWEEN INTERVAL '2 days' PRECEDING AND CURRENT ROW`. If you put the empty days into the table first, `ROWS` is right as well, and the query is easier to read.

(The first two days have no three days behind them. Whether such a beginning should be shown at all is up to you.)

## The latest order, a million times

On six rows everything is fast. The big shop has 50,000 customers and a million orders, and we want the latest order of each customer again. The oldest way does without windows. It looks for the latest *date* of each customer and joins it with the orders:

<!-- run: postgres big varies: /Time: \S+ ms/ -->
```sql
SET work_mem = '100MB';
SET max_parallel_workers_per_gather = 0;
CREATE INDEX latest_first ON orders (customer_id, order_date DESC, order_id DESC);
VACUUM ANALYZE orders;
```

```sql
SELECT count(DISTINCT customer_id) AS customers_with_orders FROM orders;

EXPLAIN (ANALYZE, COSTS OFF, TIMING OFF, BUFFERS OFF)
SELECT o.* FROM orders AS o
JOIN (SELECT customer_id, max(order_date) AS latest FROM orders GROUP BY customer_id) AS m
  ON m.customer_id = o.customer_id AND m.latest = o.order_date;
```
```text
 customers_with_orders
-----------------------
                 47957
(1 row)

                                            QUERY PLAN
---------------------------------------------------------------------------------------------------
 Hash Join (actual rows=48765.00 loops=1)
   Hash Cond: ((o.customer_id = orders.customer_id) AND (o.order_date = (max(orders.order_date))))
   ->  Seq Scan on orders o (actual rows=1000000.00 loops=1)
   ->  Hash (actual rows=47957.00 loops=1)
         Buckets: 65536  Batches: 1  Memory Usage: 2386kB
         ->  HashAggregate (actual rows=47957.00 loops=1)
               Group Key: orders.customer_id
               Batches: 1  Memory Usage: 3097kB
               ->  Seq Scan on orders (actual rows=1000000.00 loops=1)
 Planning Time: 1.379 ms
 Execution Time: 378.588 ms
(11 rows)
```

There are 47,957 customers with orders and 48,765 "latest" orders. Whoever ordered twice on the last day gets two rows. So this way reads the million orders twice, which is the smaller evil, and it gives a wrong answer unless you want the ties. The window function gives exactly one row per customer:

```sql
EXPLAIN (ANALYZE, COSTS OFF, TIMING OFF, BUFFERS OFF)
SELECT * FROM (
    SELECT o.*, row_number() OVER (PARTITION BY customer_id ORDER BY order_date DESC, order_id DESC) AS n
    FROM orders AS o
) AS numbered
WHERE n = 1;
```
```text
                                                  QUERY PLAN
---------------------------------------------------------------------------------------------------------------
 Subquery Scan on numbered (actual rows=47957.00 loops=1)
   Filter: (numbered.n = 1)
   ->  WindowAgg (actual rows=47957.00 loops=1)
         Window: w1 AS (PARTITION BY o.customer_id ORDER BY o.order_date, o.order_id ROWS UNBOUNDED PRECEDING)
         Run Condition: (row_number() OVER w1 <= 1)
         Storage: Memory  Maximum Storage: 17kB
         ->  Index Scan using latest_first on orders o (actual rows=1000000.00 loops=1)
               Index Searches: 1
 Planning Time: 0.134 ms
 Execution Time: 652.718 ms
(10 rows)
```

The index delivers the rows in the right order, so there is nothing to sort. But all million rows are still read, in order to keep one in twenty. The answer is now right, but it took even longer than the join, because following the index means jumping about in the table. (PostgreSQL's own `SELECT DISTINCT ON (customer_id) ...` is shorter to write and does the same work.) The third way goes through the customers and fetches for each one only the first entry from the index:

```sql
EXPLAIN (ANALYZE, COSTS OFF, TIMING OFF, BUFFERS OFF)
SELECT o.* FROM customers AS c
CROSS JOIN LATERAL (
    SELECT * FROM orders WHERE customer_id = c.customer_id
    ORDER BY order_date DESC, order_id DESC LIMIT 1
) AS o;
```
```text
                                     QUERY PLAN
------------------------------------------------------------------------------------
 Nested Loop (actual rows=47957.00 loops=1)
   ->  Seq Scan on customers c (actual rows=50000.00 loops=1)
   ->  Limit (actual rows=0.96 loops=50000)
         ->  Index Scan using latest_first on orders (actual rows=0.96 loops=50000)
               Index Cond: (customer_id = c.customer_id)
               Index Searches: 50000
 Planning Time: 0.277 ms
 Execution Time: 131.529 ms
(8 rows)
```

`LATERAL` allows the inner query to use the row of the outer one, like a loop. It makes 50,000 short visits to the index instead of one long walk.

![Rows read from orders: 2,000,000 for the join with the latest date, 1,000,000 for ROW_NUMBER, 47,957 for LATERAL. In time, ROW_NUMBER is the slowest and LATERAL by far the fastest](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/03_sql/11_window_functions_latest.svg)

This does not mean that `LATERAL` is always best. It lives from the index and from having many orders per customer. Without the index each of the 50,000 visits would read the whole table, and the window function with one sort is far better. For a few customers, or for one, the visits win clearly. How to read such plans is explained in the note on [execution plans](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/07_execution_plans_statistics_and_cardinality.md), and why the columns of the index stand in this order in the one on [composite indexes](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/07_composite_indexes_and_column_order.md).

## What to remember

Ask of each window: which rows does it contain, in what order, and where does the frame end? If the window has an `ORDER BY` and the function is a sum, an average or `LAST_VALUE`, write the frame down, even if the default would do. Give the order a tie-breaker. And use a plain `GROUP BY` where one row per group is all you need. It is easier to read, and the database has less to carry along, because a window function has to keep all rows and usually sort them.

## Questions

<details>
<summary>1. What does <code>COUNT(*) OVER ()</code> give in a query that ends with <code>LIMIT 10</code>, and why is it popular for web pages?</summary>

The number of all rows that the `WHERE` has let through, not 10, because `LIMIT` comes after the windows. So one query delivers a page and the text "1 to 10 of 2,318" at once. The price is that the database has to find all 2,318 rows although it shows ten. For large results it is better to do without the total, or to estimate it.

</details>

<details>
<summary>2. A report of monthly sales computes the growth with <code>cents - LAG(cents) OVER (ORDER BY month)</code>. In April the shop was closed. What does the report say about May?</summary>

It compares May with March and calls the difference the growth of a month, because there is no row for April. `LAG` goes back one row, not one month. Join the sales to a list of all months first, or fetch the month as well with `LAG(month)` and check that it is really the one before.

</details>

<details>
<summary>3. You need the total per customer, but only customers with at least two orders shall appear, with all their orders. Can <code>HAVING</code> do that?</summary>

Not in one step. `HAVING` needs `GROUP BY`, and then the single orders are gone. Compute `COUNT(*) OVER (PARTITION BY name) AS orders` and the sum in an inner query and write `WHERE orders >= 2` in the outer one. In the data of this note, Carol's order would disappear and the other five would stay.

</details>

<details>
<summary>4. How can you use <code>ROW_NUMBER</code> to delete duplicates from a table, for example customers who were imported twice with the same email?</summary>

Number the rows within each email, `ROW_NUMBER() OVER (PARTITION BY email ORDER BY customer_id)`, and delete the customers whose number is greater than 1, so that the oldest one stays. Look at the rows with a `SELECT` before you delete, and first move the orders of the duplicates to the customer who remains. Then add a `UNIQUE` constraint, or you will do it again next month.

</details>
