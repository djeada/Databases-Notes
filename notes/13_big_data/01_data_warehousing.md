# Data Warehousing

On the last day of 2025 the owner of the bookshop prints a report: the turnover of each year, separately for books under 30 euros and for the others. On New Year's Day all prices go up by ten percent. In January she prints the report again, and the numbers of 2023 have changed. In that year, it now says, the shop took 1.7 million euros less with cheap books than it said two weeks ago. Nobody has sold a book in 2023 since.

No program has a bug. The report asks the database of the shop, which knows how the shop is today, for something that only a memory can tell. A **data warehouse** is such a memory. It is a second database, filled from the first, in which the past stays as it was and in which the tables are laid out for questions about many years instead of for single orders. In this note we build one from the big shop, let the prices change, and compare how much each of the two has to read for the same report.

## The report that changes the past

Here is the report, as a view on the tables of the shop. It counts only completed orders, since an open one may still be cancelled.

<!-- run: postgres big -->
```sql
SET max_parallel_workers_per_gather = 0;
CREATE VIEW turnover_by_class AS
SELECT extract(year FROM o.order_date) AS year,
       CASE WHEN p.price_cents < 3000 THEN 'under 30 euros' ELSE '30 euros and more' END AS price_class,
       sum(i.quantity * i.unit_price_cents) / 100 AS turnover
FROM order_items AS i JOIN orders AS o USING (order_id) JOIN products AS p USING (product_id)
WHERE o.status = 'completed'
GROUP BY 1, 2;

SELECT * FROM turnover_by_class WHERE price_class = 'under 30 euros' ORDER BY year;
```
```text
SET
CREATE VIEW
 year |  price_class   | turnover
------+----------------+----------
 2023 | under 30 euros |  5439859
 2024 | under 30 euros |  6906109
 2025 | under 30 euros |  7990620
(3 rows)
```

And now New Year's Day, inside a transaction that we take back at the end:

```sql
BEGIN;
UPDATE products SET price_cents = round(price_cents * 1.1);
SELECT * FROM turnover_by_class WHERE price_class = 'under 30 euros' ORDER BY year;
ROLLBACK;
```
```text
BEGIN
UPDATE 500
 year |  price_class   | turnover
------+----------------+----------
 2023 | under 30 euros |  3766029
 2024 | under 30 euros |  4775235
 2025 | under 30 euros |  5523393
(3 rows)

ROLLBACK
```

The turnover itself is right in both. `order_items` keeps the price that was paid, in the column `unit_price_cents`, and nobody has touched it. (A report that multiplied the copies with `products.price_cents` would be wrong twice.) But whether a book is cheap is looked up in `products`, and that table has only one price for each book, today's. Twenty-five books have crossed the line of 30 euros, among them the *Gardening Handbook in Depth*, one of the five that sell best, and they have taken their whole history with them.

![Turnover with books under 30 euros for 2023, 2024 and 2025, printed in December and again in January: in each year about 30 percent less, although no sale has changed](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/13_big_data/01_data_warehousing_past.svg)

For the shop this is as it should be. Its table answers the question of the customer who stands in front of the shelf. The old price could be kept in the shop too, but the same happens to titles, categories, customers who move and shelves that are renamed, and the programs of the shop have no use for any of it.

## What does one row mean?

A warehouse begins with one sentence: what is a row? This is called the **grain**. We choose *one line of one completed order*. It is the finest thing that the shop knows about its sales, and everything coarser can be added up from it. If we stored one row for each day, no question about single books could ever be answered.

Such a row holds what can be measured, the copies and the turnover, and keys for everything by which one wants to filter and group. It goes into the **fact table**. The descriptions behind the keys go into **dimension tables**. We build three of them, for the day, the customer and the book:

```sql
CREATE EXTENSION btree_gist;
CREATE SCHEMA star;

CREATE TABLE star.dim_date AS
SELECT day::date AS day, extract(year FROM day)::integer AS year, extract(month FROM day)::integer AS month,
       to_char(day, 'Dy') AS weekday, to_char(day, 'MM-DD') BETWEEN '12-01' AND '12-23' AS before_christmas
FROM generate_series(date '2023-01-01', date '2026-12-31', interval '1 day') AS day;

CREATE TABLE star.dim_customer AS
SELECT row_number() OVER (ORDER BY customer_id)::integer AS customer_key, customer_id,
       extract(year FROM min(order_date))::integer AS customer_since
FROM customers JOIN orders USING (customer_id) WHERE status = 'completed' GROUP BY customer_id;

CREATE TABLE star.dim_product (
    product_key INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    product_id  INTEGER NOT NULL,
    title       TEXT NOT NULL,
    topic       TEXT NOT NULL,
    price_cents INTEGER NOT NULL,
    price_class TEXT NOT NULL,
    valid       DATERANGE NOT NULL,
    UNIQUE (product_id, valid WITHOUT OVERLAPS)
);
```

The books get a number of their own, `product_key`, and a period in which the row is true. We shall need both in a moment. Between the shop and this table stands a small translation, which also decides once and for all what "under 30 euros" means and to which topic a book belongs:

```sql
CREATE VIEW star.products_now AS
SELECT product_id, title,
       CASE split_part(title, ' ', 1) WHEN 'Database' THEN 'Databases' ELSE split_part(title, ' ', 1) END AS topic,
       price_cents,
       CASE WHEN price_cents < 3000 THEN 'under 30 euros' ELSE '30 euros and more' END AS price_class
FROM products;

INSERT INTO star.dim_product (product_id, title, topic, price_cents, price_class, valid)
SELECT *, '[2023-01-01,)' FROM star.products_now;
ANALYZE;

CREATE VIEW star.completed_sales AS
SELECT o.order_date AS day, p.product_key, c.customer_key, i.order_id, i.line_number, i.quantity,
       i.quantity * i.unit_price_cents AS turnover_cents
FROM orders AS o JOIN order_items AS i USING (order_id)
JOIN star.dim_product AS p ON p.product_id = i.product_id AND o.order_date <@ p.valid
JOIN star.dim_customer AS c USING (customer_id)
WHERE o.status = 'completed';

CREATE TABLE star.fact_sales AS SELECT * FROM star.completed_sales ORDER BY order_id, line_number;
VACUUM ANALYZE;

SELECT relname, reltuples::integer AS rows, relpages AS pages FROM pg_class
WHERE relnamespace = 'star'::regnamespace AND relkind = 'r' ORDER BY relpages;
SELECT * FROM star.fact_sales WHERE order_id = 500000;
```
```text
CREATE VIEW
INSERT 0 500
ANALYZE
CREATE VIEW
SELECT 1739335
VACUUM
   relname    |  rows   | pages
--------------+---------+-------
 dim_product  |     500 |     7
 dim_date     |    1461 |    10
 dim_customer |   47956 |   260
 fact_sales   | 1739335 | 12800
(4 rows)

    day     | product_key | customer_key | order_id | line_number | quantity | turnover_cents
------------+-------------+--------------+----------+-------------+----------+----------------
 2024-10-09 |         141 |        12588 |   500000 |           1 |        1 |           5290
 2024-10-09 |         129 |        12588 |   500000 |           2 |        1 |           2490
(2 rows)
```

The fact table is long and narrow, the dimensions are short and may be as wide as they like. If one draws the fact table in the middle and the dimensions around it, the picture has rays, and so it is called a **star schema**.

Every report now has the same form: join the dimensions that it mentions, filter and group by their columns, add up the facts. The calendar shows why a table of days is worth having, though a database can calculate the year by itself. It is the place for what only the shop knows about a day:

```sql
SELECT d.before_christmas, count(DISTINCT d.day) AS days,
       sum(f.turnover_cents) / 100 / count(DISTINCT d.day) AS turnover_per_day
FROM star.fact_sales AS f JOIN star.dim_date AS d USING (day)
WHERE d.year = 2024 GROUP BY d.before_christmas;
```
```text
 before_christmas | days | turnover_per_day
------------------+------+------------------
 f                |  343 |            76130
 t                |   23 |           159298
(2 rows)
```

Holidays, sales and the day on which the website was down belong there too.

We could go on and divide the dimensions into smaller tables, a table of topics to which the books point. That is a **snowflake schema**. It avoids writing "Gardening" fifty times, saves a few hundred bytes next to a table of 105 MB, and costs every report another join. The [normal forms](https://github.com/djeada/Databases-Notes/blob/main/notes/02_database_design/02_normalization.md) protect tables that many programs change. This one is written by a single program, once a day.

What we have left out also matters. Name and email address of the customers have stayed in the shop. No report needs them, and what has not been copied [cannot be stolen and need not be deleted](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/10_auditing_compliance_and_data_governance.md).

## Two rows for one book

Now the prices go up for good. The next nightly load compares the books of the shop with the rows that are valid at the moment. Where something differs, it ends the validity of the old row and adds a new one:

```sql
UPDATE products SET price_cents = round(price_cents * 1.1);

BEGIN;
UPDATE star.dim_product AS d SET valid = daterange(lower(d.valid), '2026-01-01')
FROM star.products_now AS p
WHERE p.product_id = d.product_id AND upper_inf(d.valid)
  AND (p.title, p.topic, p.price_cents) IS DISTINCT FROM (d.title, d.topic, d.price_cents);

INSERT INTO star.dim_product (product_id, title, topic, price_cents, price_class, valid)
SELECT p.*, '[2026-01-01,)' FROM star.products_now AS p
WHERE NOT EXISTS (SELECT 1 FROM star.dim_product AS d WHERE d.product_id = p.product_id AND upper_inf(d.valid));
COMMIT;

SELECT product_key, title, price_cents, price_class, valid
FROM star.dim_product WHERE product_id = 2250 ORDER BY product_key;
```
```text
UPDATE 500
BEGIN
UPDATE 500
INSERT 0 500
COMMIT
 product_key |            title            | price_cents |    price_class    |          valid
-------------+-----------------------------+-------------+-------------------+-------------------------
         225 | Gardening Handbook in Depth |        2999 | under 30 euros    | [2023-01-01,2026-01-01)
         832 | Gardening Handbook in Depth |        3299 | 30 euros and more | [2026-01-01,)
(2 rows)
```

Both statements only do something where the two sides differ, so the load can be run a second time without harm. On 2 January Alice buys the *Gardening Handbook in Depth* and pays the new price:

```sql
INSERT INTO orders VALUES (1000001, 1, '2026-01-02', 'completed');
INSERT INTO order_items VALUES (1000001, 1, 2250, 1, 3299);
INSERT INTO star.fact_sales SELECT * FROM star.completed_sales WHERE day >= '2026-01-01';

SELECT f.day, f.order_id, f.product_key, p.price_class
FROM star.fact_sales AS f JOIN star.dim_product AS p USING (product_key)
WHERE p.product_id = 2250 AND f.day IN ('2025-12-20', '2026-01-02') ORDER BY order_id DESC LIMIT 3;
```
```text
INSERT 0 1
INSERT 0 1
INSERT 0 1
    day     | order_id | product_key |    price_class
------------+----------+-------------+-------------------
 2026-01-02 |  1000001 |         832 | 30 euros and more
 2025-12-20 |   984801 |         225 | under 30 euros
 2025-12-20 |   984799 |         225 | under 30 euros
(3 rows)
```

The new sale points to the new row, the old sales go on pointing to the old one. That is why the book needed a number of its own in the warehouse. The shop's `product_id` says which book it is, the `product_key` says which book *at which time*. The textbooks call such a thing a **slowly changing dimension**, and this way of handling it type 2. Type 1 is to overwrite the old value, as the shop does.

![The two rows of the Gardening Handbook on a time axis, 29.99 euros until the end of 2025 and 32.99 euros from 2026 on, and above them the sales, each pointing to the row that was valid on its day](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/13_big_data/01_data_warehousing_versions.svg)

Here is the owner's report once more. The column `as_it_was` uses the row to which the sale points. The column `as_it_is` goes from there over the `product_id` to the row that is valid today:

```sql
SELECT d.year,
       sum(f.turnover_cents) FILTER (WHERE sold.price_class = 'under 30 euros') / 100 AS as_it_was,
       sum(f.turnover_cents) FILTER (WHERE today.price_class = 'under 30 euros') / 100 AS as_it_is
FROM star.fact_sales AS f JOIN star.dim_date AS d USING (day)
JOIN star.dim_product AS sold USING (product_key)
JOIN star.dim_product AS today ON today.product_id = sold.product_id AND upper_inf(today.valid)
WHERE d.year < 2026 GROUP BY d.year ORDER BY d.year;
```
```text
 year | as_it_was | as_it_is
------+-----------+----------
 2023 |   5439859 |  3766029
 2024 |   6906109 |  4775235
 2025 |   7990620 |  5523393
(3 rows)
```

The first column gives the numbers of December, today and in ten years. The second gives those of January. It is not wrong, it answers another question: how did the books that are cheap *today* sell in the past? Somebody who plans which books to reprint may want exactly that. The shop can only answer the second question, the warehouse both.

Not every change deserves a new row. A corrected typing error in a title should disappear from the old reports as well, so there one overwrites. And a value that changes every day, such as the stock, would add 500 rows each night. It belongs into a fact table of its own, one row per book and day. With such a table one more care is needed: copies *sold* on Monday and Tuesday can be added, copies *in stock* on Monday and Tuesday cannot.

## One sale, counted twice

The two rows for one book are also a trap. Somebody writes the join in the way that has always been right in the shop, with the `product_id`:

```sql
SELECT 'fact table alone' AS source, count(*) AS rows, sum(f.turnover_cents) / 100 AS turnover
FROM star.fact_sales AS f
UNION ALL
SELECT 'joined by product_id', count(*), sum(f.turnover_cents) / 100
FROM star.fact_sales AS f JOIN star.dim_product AS k USING (product_key)
JOIN star.dim_product AS p ON p.product_id = k.product_id;
```
```text
        source        |  rows   | turnover
----------------------+---------+-----------
 fact table alone     | 1739336 |  87636674
 joined by product_id | 3478672 | 175273349
(2 rows)
```

Twice as many rows and twice the turnover, without an error. Each sale has met both rows of its book. This is known as a **fan-out**, and it happens whenever the join finds more than one partner for a fact. Here everything has doubled, and somebody would notice. If only ten books had changed their price, the sum would be a few percent too high, and it would go into the annual report.

Two habits protect against it. Let the database refuse what must not exist: the line `UNIQUE (product_id, valid WITHOUT OVERLAPS)`, which PostgreSQL has [since version 18](https://www.postgresql.org/docs/18/sql-createtable.html), makes sure that a book never has two rows for the same day.

```sql
INSERT INTO star.dim_product (product_id, title, topic, price_cents, price_class, valid)
VALUES (2250, 'Gardening Handbook in Depth', 'Gardening', 3500, '30 euros and more', '[2026-06-01,)');
```
```text
ERROR:  conflicting key value violates exclusion constraint "dim_product_product_id_valid_key"
DETAIL:  Key (product_id, valid)=(2250, [2026-06-01,)) conflicts with existing key (product_id, valid)=(2250, [2026-01-01,)).
```

And compare each report once with the sum over the fact table alone. The joins with dimensions may drop nothing and add nothing. Averages and numbers of customers have a trap of their own, since they cannot be [added up from smaller parts](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/04_materialized_views.md#how-fine-should-it-be) at all.

## What the report has to read

People often say that a star schema is faster. Let us look. The program [`two_layouts.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/13_big_data/two_layouts.py) asks for the owner's report four times: from the tables of the shop and from the star, and each of them stored once by rows in PostgreSQL and once by columns in Parquet files.

```console
$ python -m two_layouts
megabytes read      by rows   by columns
the shop's tables     147.7         13.1
the star              105.9          4.3
```

Look at the first column first. Stored by rows, the star saves the table `orders`, because each line now carries its own date. That makes 106 MB in place of 148, a pleasant but small gain. The fact table still has to be read from the first page to the last.

Now the second column. Storing the shop's own tables by columns saves a factor of eleven at once, for the reasons that the note on [row and column storage](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/02_row_based_vs_column_based_databases.md) works out. And here the star is worth another factor of three. The shop's tables can only be joined with the order number, which is different in every order and can hardly be compressed, and which has to be read from both tables. The star needs only the day, the product key and the turnover. The columns do the saving, and the star makes sure that few of them are needed.

![Megabytes read for the same report: 148 from the shop's tables by rows, 106 from the star by rows, 13 from the shop's tables by columns, 4.3 from the star by columns](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/13_big_data/01_data_warehousing_layouts.svg)

## On the way in

In our example everything happened inside one PostgreSQL. Usually the warehouse is another system on another machine, and the data have to travel. One can translate them on the way, which is called **ETL** for extract, transform, load. Or one copies the tables of the shop as they are and translates them afterwards inside the warehouse, with views like the two above. This is **ELT**, and it has one great merit: the raw copy stays. When the owner decides next year that "cheap" means under 25 euros, the tables can be built anew from it. With ETL the old values are gone, unless somebody has kept the files.

In both cases the load runs every night, and one night it will break off in the middle, or run twice, or miss an order that was completed late. What to do about that is the subject of the note on [data pipelines](https://github.com/djeada/Databases-Notes/blob/main/notes/13_big_data/06_data_pipelines_orchestration_and_quality.md). Until the next night the warehouse shows the shop of yesterday. For the turnover of 2023 that does not matter. The question whether there is a copy left on the shelf still belongs to the shop.

## When does it pay?

The history is worth keeping from the first day, because it cannot be recovered later. For that a table with periods inside the shop's own database is enough. The second database is a question of size, and we can calculate it. The shop's report reads $147.7/1.82=81$ bytes for each order line, the star in columns $4.3/1.74=2.5$. With a disk that delivers 1 GB per second:

| order lines | from the shop's tables | star in columns |
|---:|---:|---:|
| 1.8 million | 0.15 s | 0.004 s |
| 100 million | 8 s | 0.25 s |
| 10 billion | 14 min | 25 s |
| 1 trillion | 23 h | 42 min |

Our shop is in the first line, and with 600,000 order lines a year it will stay there. It needs no second system. If the same reports are asked for again and again, [stored sums](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/04_materialized_views.md) help more than any warehouse. At a hundred million lines a report starts to hurt, less because of the eight seconds than because its 8 GB push the pages of the current orders out of the memory. Then a [replica](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/02_master_standby_replication.md) for the reports is the smallest step, and a nightly copy into Parquet files, read with DuckDB on one computer, the next. A column store with a server around it, such as [ClickHouse](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/13_clickhouse.md), carries the ten billion of the third line, still on one machine.

Only in the last line does one computer become too slow. A hundred of them would read the 2.5 TB in 25 seconds, but nobody wants to own a hundred computers for one report. This is where rented warehouses come from, such as BigQuery, Redshift or Snowflake. They keep the data on shared storage ([BigQuery](https://docs.cloud.google.com/bigquery/docs/storage_overview), [Snowflake](https://docs.snowflake.com/en/user-guide/intro-key-concepts)) and lend you the computers while you need them, in [Redshift's serverless form](https://docs.aws.amazon.com/redshift/latest/mgmt/serverless-billing.html) by the second, but at least for a minute. The notes on [Amazon's](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/06_aws_services.md), [Google's](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/08_gcp_services.md) and [Microsoft's](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/15_azure_services.md) services say what they take off your hands and what a query costs. A smaller company may rent one too, because it has nobody who wants to look after a server. That is a good reason, but it is a different one, and the grain, the periods and the nightly load remain its own work.

## Questions

<details>
<summary>1. In February it turns out that the new prices had been in force since 28 December already. What has to be corrected in the star, and what happens if you forget one half of it?</summary>

The periods first: the old rows end on 28 December, the new ones begin there. Then the sales from 28 to 31 December have to be given the `product_key` of the new rows, because a report joins with the key and never looks at the period again. If you only change the dimension, everything looks tidy, and the sales of those four days are still reported in the old class. The easiest way is to delete the facts of these days and load them again, since the load looks up the right row by the date.

</details>

<details>
<summary>2. <code>dim_customer</code> was filled in December. In January a new customer buys a book. What does the load above do with her order?</summary>

It leaves it out, silently. The inner join finds no partner for her, and the turnover of January is too small. The load must bring the dimensions up to date before the facts. For the cases that slip through nevertheless one puts a row "unknown customer" with the key 0 into the dimension and uses a `LEFT JOIN` with `coalesce(customer_key, 0)`. The sale is then counted, and a report on unknown customers shows how much there is to repair.

</details>

<details>
<summary>3. The shop begins to charge 4.90 euros for the delivery of an order. Somebody adds a column <code>delivery_cents</code> to <code>fact_sales</code>. What will the owner see?</summary>

An order with three lines has three rows, and each of them says 490. The sum is too high by the average number of lines, a factor of 1.8. The cost belongs to an order and not to a line, so it does not fit the grain. Either it gets a fact table of its own with one row for each order, or it is divided among the lines, for instance in proportion to their price. In that case write down the rule, since somebody will ask why a book has cost 1.63 euros of delivery.

</details>

<details>
<summary>4. A chain sells 40 million order lines a year and wants to compare five years. Its reports run on the shop's database. What do you suggest?</summary>

That is 200 million lines, 16 GB for each report from the shop's tables and half a gigabyte from a star in columns. One computer reads the latter in half a second. A nightly load into Parquet files or a small column store is enough, and a cluster would be more work than help. The history of prices should be recorded from today on, before the next change, even if the rest is built only in summer.

</details>
