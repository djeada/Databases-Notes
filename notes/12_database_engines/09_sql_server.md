# Microsoft SQL Server

The bookshop has been bought by a larger company, and there everything runs on SQL Server. The programs are moved, the tests are green, and on the first Monday the shop stands still. Somebody in the accounts department has opened a report in the morning, and a price change waits for the end of the report. Behind the price change wait the customers. With PostgreSQL that had never happened.

SQL Server has much in common with the databases in the other notes: tables in pages of 8 kB, B-trees, a write-ahead log, SQL. This note is about four things that are different by default, and each of which has cost people a Monday. It ends with what the server can do that others cannot, and what it costs.

SQL Server cannot be run in the environment in which the examples of these notes are tested. Blocks in its dialect have therefore **not been run** here, and what they claim is taken from Microsoft's documentation. Where MySQL behaves in the same way, we let it show the effect.

## A report that stops the shop

Bob changes a price and has not confirmed it yet. Alice wants to read it. PostgreSQL shows her [the old version](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/03_postgresql.md#two-numbers-on-every-row), and nobody waits. SQL Server has the same default level, `READ COMMITTED`, but does something else. The reader takes a [shared lock](https://learn.microsoft.com/en-us/sql/t-sql/statements/set-transaction-isolation-level-transact-sql?view=sql-server-ver17), and while a row is locked for a change, she does not get it. MySQL also reads with locks if one asks for the level `SERIALIZABLE`, and there it looks like this. Bob is `A`:

<!-- run: mysql big -->
```text
B> SET SESSION TRANSACTION ISOLATION LEVEL SERIALIZABLE;
Query OK, 0 rows affected
A> BEGIN;
Query OK, 0 rows affected
A> UPDATE products SET price_cents = 2700 WHERE product_id = 20;
Query OK, 1 row affected
Rows matched: 1  Changed: 1  Warnings: 0
B> BEGIN;
Query OK, 0 rows affected
B> SELECT title, price_cents FROM products WHERE product_id = 20;
(B waits)
A> COMMIT;
Query OK, 0 rows affected
(B goes on)
+--------------+-------------+
| title        | price_cents |
+--------------+-------------+
| SQL Practice |        2700 |
+--------------+-------------+
1 row in set
B> COMMIT;
Query OK, 0 rows affected
```

The reader waits for the writer. The other way round it is the same: a writer waits as long as somebody is reading the row. In SQL Server the lock of a reader is usually released as soon as the next row is read, which makes the meeting shorter but does not avoid it. And if a statement collects [5,000 locks](https://learn.microsoft.com/en-us/sql/relational-databases/sql-server-transaction-locking-and-row-versioning-guide?view=sql-server-ver17) on a table, the server may exchange them for a single one on the whole table. That is how one update of many rows stops everybody.

Both levels are correct, for the standard only demands that nobody sees unconfirmed data. SQL Server can also do it with old versions, one only has to switch it on for each database:

<!-- run: no -->
```sql
-- not run here
ALTER DATABASE shop SET READ_COMMITTED_SNAPSHOT ON;

SELECT name, is_read_committed_snapshot_on FROM sys.databases;
```

![Two time lines. With locks, the reader waits from her question until the writer's commit and sees the new price. With row versions she gets the old price at once](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/12_database_engines/09_sql_server_reader.svg)

In Azure SQL Database this is [on by default](https://learn.microsoft.com/en-us/sql/t-sql/statements/set-transaction-isolation-level-transact-sql?view=sql-server-ver17), on a server of one's own it is not. So the same program can behave differently in the two places. Switching it on is right for most new systems. The old versions then take space and work. And an old program that relied on waiting must be looked at first, for example one that reads the stock, calculates, and writes it back. With versions both buyers see the old stock, and one sale [is lost](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/04_double_booking_problem.md).

In old code you will find another remedy, the word `NOLOCK` after nearly every table. The reader then ignores all locks. She no longer waits, but she reads prices that may never be confirmed, and rows [can appear or disappear](https://learn.microsoft.com/en-us/sql/t-sql/statements/set-transaction-isolation-level-transact-sql?view=sql-server-ver17) while she reads. For a rough count this may do. For a sum on an invoice it does not.

## A plan made for somebody else

On Tuesday the page with the sales of a book is slow, for all books. In the afternoon somebody restarts the server, and it is fast again. Nobody has changed anything.

Before a query runs, the server makes a [plan](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/07_execution_plans_statistics_and_cardinality.md). That costs time, so SQL Server keeps it and uses it again for the next customer with other values. It makes the plan for the values of the *first* one, which is called [parameter sniffing](https://learn.microsoft.com/en-us/sql/relational-databases/query-processing-architecture-guide?view=sql-server-ver17). As long as all values are alike, this is a good idea. But books are not alike:

<!-- run: mysql big -->
```sql
SELECT product_id, count(*) AS order_lines
FROM order_items WHERE product_id IN (160, 1090) GROUP BY product_id;
```
```text
+------------+-------------+
| product_id | order_lines |
+------------+-------------+
|        160 |         661 |
|       1090 |      110495 |
+------------+-------------+
2 rows in set
```

There are two ways to add up the sales. One goes through the index on `product_id` and fetches each row from the table, the other reads the whole table. The usual SQL Server table is [clustered](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/09_clustered_indexes_heap_tables_and_row_locality.md#sql-server-leaves-the-choice-to-you), as every MySQL table is, so we can count there how many pages the two ways touch. `pages()` is a small function that we have loaded beforehand and that returns the server's counter. We force each way with a hint:

<!-- run: mysql big varies: number -->
```sql
SET @before = pages();
SELECT sum(quantity) FROM order_items FORCE INDEX (product_id) WHERE product_id = 160;
SELECT pages() - @before AS rare_book_by_index;

SET @before = pages();
SELECT sum(quantity) FROM order_items FORCE INDEX (product_id) WHERE product_id = 1090;
SELECT pages() - @before AS bestseller_by_index;

SET @before = pages();
SELECT sum(quantity) FROM order_items IGNORE INDEX (product_id) WHERE product_id = 1090;
SELECT pages() - @before AS bestseller_by_table;
```
```text
Query OK, 0 rows affected

+---------------+
| sum(quantity) |
+---------------+
|           861 |
+---------------+
1 row in set

+--------------------+
| rare_book_by_index |
+--------------------+
|               2853 |
+--------------------+
1 row in set

Query OK, 0 rows affected

+---------------+
| sum(quantity) |
+---------------+
|        161198 |
+---------------+
1 row in set

+---------------------+
| bestseller_by_index |
+---------------------+
|              443757 |
+---------------------+
1 row in set

Query OK, 0 rows affected

+---------------+
| sum(quantity) |
+---------------+
|        161198 |
+---------------+
1 row in set

+---------------------+
| bestseller_by_table |
+---------------------+
|                5008 |
+---------------------+
1 row in set
```

For the rare book the index is the better way. For the bestseller it means going down the tree 110,495 times, three pages and a bit for the index each time, 444,000 pages in all. Reading the whole table takes 5,000. The factor is 89.

The line between them is easy to calculate. If each row costs 4 pages and the table has 5,000, the index pays up to $5{,}000/4=1{,}250$ rows. That is 0.07% of the 1.8 million. So "the index is used" is not good news in itself.

![Pages touched against the number of order lines of a book, both axes logarithmic. The way through the index grows with 4 pages per line, the way through the table is level at 5,000, and they cross at 1,250 lines. The rare book lies left of the crossing, the bestseller far to the right](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/12_database_engines/09_sql_server_plans.svg)

Now the Tuesday makes sense. During the night the plans had been thrown away. The first visitor in the morning looked at a rare book, the server made the plan with the index, and everybody who then asked for a bestseller had to use it. The restart threw the plan away once more, and this time a bestseller came first.

What to do? Look first. Since SQL Server 2022 the [Query Store](https://learn.microsoft.com/en-us/sql/relational-databases/performance/monitoring-performance-by-using-the-query-store?view=sql-server-ver17) is on for new databases. It records which plans a query has had and how long they took, and it can pin a good one. Newer versions also notice by themselves that a parameter is unevenly distributed, and [keep several plans](https://learn.microsoft.com/en-us/sql/relational-databases/performance/parameter-sensitive-plan-optimization?view=sql-server-ver17), at least for comparisons with `=`. For a single query one can demand a new plan each time:

<!-- run: no -->
```sql
-- not run here
SELECT sum(quantity) FROM dbo.order_items WHERE product_id = @product_id
OPTION (RECOMPILE);
```

Best of all is to make the difference disappear. An index on `(product_id) INCLUDE (quantity)` contains [everything the query needs](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/08_covering_partial_and_expression_indexes.md), and then it is right for both books.

## An error that does not stop

This script is to move an order into the archive. Can you see what is wrong with it?

<!-- run: no -->
```sql
-- not run here
BEGIN TRANSACTION;
INSERT INTO archive.orders SELECT * FROM dbo.orders WHERE order_id = 101;
DELETE FROM dbo.orders WHERE order_id = 101;
COMMIT;
GO
```

If the `INSERT` fails because the row is there already, the server reports an error and carries on. It deletes the order and confirms. By default [only the statement](https://learn.microsoft.com/en-us/sql/t-sql/statements/set-xact-abort-transact-sql?view=sql-server-ver17) that failed is undone, not the transaction. MySQL does the same, PostgreSQL [does not](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/02_atomicity.md#an-error-is-not-a-rollback). So every script with a transaction begins with `SET XACT_ABORT ON`, after which an error ends the transaction and undoes all of it:

<!-- run: no -->
```sql
-- not run here
SET XACT_ABORT ON;
BEGIN TRY
    BEGIN TRANSACTION;
    INSERT INTO archive.orders SELECT * FROM dbo.orders WHERE order_id = 101;
    DELETE FROM dbo.orders WHERE order_id = 101;
    COMMIT;
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0 ROLLBACK;
    THROW;
END CATCH;
GO
```

`THROW` passes the error on. Without it the caller believes that all went well.

`GO` is a trap of its own, because it [is not SQL](https://learn.microsoft.com/en-us/sql/t-sql/language-elements/sql-server-utilities-statements-go?view=sql-server-ver17). The server never sees it. It is a word for the tools `sqlcmd` and Management Studio, and it means "send what has come so far". A program that sends it to the server gets a syntax error. Variables end at each `GO`. And an error in one part does not keep the tool from sending the next one, unless it is told to stop, for instance with `sqlcmd -b`.

Finally, there are no transactions inside transactions, although it looks like it. A second `BEGIN TRANSACTION` only [counts up](https://learn.microsoft.com/en-us/sql/t-sql/language-elements/begin-transaction-transact-sql?view=sql-server-ver17), the `COMMIT` that belongs to it confirms nothing, and a `ROLLBACK` in a procedure called from far below undoes everything.

## Small things that differ

Two empty values are equal in one place. A `UNIQUE` column accepts [a single NULL](https://learn.microsoft.com/en-us/sql/relational-databases/tables/unique-constraints-and-check-constraints?view=sql-server-ver17), while PostgreSQL and MySQL accept any number. If only some customers have an email, one needs an index with `WHERE email IS NOT NULL`.

`'ALICE' = 'alice'` is usually true. Whether it is depends on the [collation](https://learn.microsoft.com/en-us/sql/relational-databases/collations/set-or-change-the-server-collation?view=sql-server-ver17), and the default for American English contains the letters `CI`, case-insensitive.

Every table can be clustered, by any column, or not at all. That is a choice which PostgreSQL and MySQL do not offer, and [the note on clustered tables](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/09_clustered_indexes_heap_tables_and_row_locality.md) says how to make it. When an index is built, its pages are [filled completely](https://learn.microsoft.com/en-us/sql/relational-databases/indexes/specify-fill-factor-for-an-index?view=sql-server-ver17) unless one asks for something else. `WITH (FILLFACTOR = 80)` leaves a fifth of each leaf page free for rows that will come in between, and makes the index a quarter larger.

## What it can do

Two things are built in for which others need an extension or a second system.

The first is a **columnstore index**. It keeps a table, or a copy of some columns, [column by column](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/02_row_based_vs_column_based_databases.md). The orders can stay in rows for the shop, and beside them the same data lie in columns for the reports, updated in the same transaction. The report from the beginning would then hardly disturb anybody.

The second is a table with a memory. With a **temporal table** the server [writes the old version](https://learn.microsoft.com/en-us/sql/relational-databases/tables/temporal-tables?view=sql-server-ver17) of each changed row into a second table, with the times from which and until which it was valid. "What did this book cost on the first of March?" is then one clause:

<!-- run: no -->
```sql
-- not run here
SELECT title, price_cents
FROM dbo.products FOR SYSTEM_TIME AS OF '2025-03-01'
WHERE product_id = 20;
```

It is not a backup. If the server is lost, the history is lost with it. As for backups, there is one more default to know. In the *full* recovery model, the default except in the free Express edition, the log is only cleared by [backing it up](https://learn.microsoft.com/en-us/sql/relational-databases/backup-restore/recovery-models-sql-server?view=sql-server-ver17). Whoever makes a full backup every night and never one of the log will find a full disk one day.

## What it costs

SQL Server is sold by the processor core, and the free edition has [limits](https://learn.microsoft.com/en-us/sql/sql-server/editions-and-components-of-sql-server-2025?view=sql-server-ver17):

| | Express | Standard | Enterprise |
|---|---:|---:|---:|
| processor cores | 4 | 32 | no limit |
| memory for pages | 1,410 MB | 256 GB | no limit |
| size of a database | 50 GB | 524 PB | 524 PB |

Is Express enough for the bookshop? Its largest table has 95 MB after three years, and with all others and the indexes it may be 250. At 83 MB per year, 50 GB last for 600 years, and the whole shop fits into the memory. For a small shop the answer is yes, then. For a company with a hundred times as much it is no, and it is the memory that ends first. The Developer editions can do everything and cost nothing, but [must not be used](https://learn.microsoft.com/en-us/sql/sql-server/editions-and-components-of-sql-server-2025?view=sql-server-ver17) in production.

So SQL Server is a good choice where a company already has it, along with the people who know it and the programs from Microsoft that go with it. For a new shop that starts from nothing, PostgreSQL does the same work, and the money for the licenses can buy a second server.

To try the examples, start the [official container](https://learn.microsoft.com/en-us/sql/linux/quickstart-install-connect-docker?view=sql-server-ver17). The script [`sql_docker_console.py`](https://github.com/djeada/Databases-Notes/blob/main/scripts/sqlserver/sql_docker_console.py) in this repository opens a console to it that keeps its session, so that transactions can be tried step by step.

## Questions

<details>
<summary>1. After switching on READ_COMMITTED_SNAPSHOT, nobody waits for reports any more. Do two customers who buy the same book still wait for each other?</summary>

Yes. Versions help readers only. Two writers of the same row still stand in a line, in SQL Server as in PostgreSQL and MySQL, because the second one has to know the result of the first.
</details>

<details>
<summary>2. A query is slow in the program and fast in Management Studio, with the same values. How can that be?</summary>

The two may use different plans. The program gets the one that was made for its first caller. In Management Studio the values are often typed into the query itself, or the session has other settings, and then the server makes a new plan that fits these values. So do not tune the query that you typed. Look into the Query Store for the plan that the program uses.
</details>

<details>
<summary>3. By how much does the crossing in the figure move if the table is ten times as large, with ten times as many lines for each book?</summary>

Reading the table then takes 50,000 pages, and a row through the index still about 4 or 5, because the tree grows by at most one level. So the crossing moves from 1,250 lines to about 12,500 or 10,000. The rare book now has 6,610 lines and stays on the left side. The share of the table at which the index stops paying remains the same, under a thousandth.
</details>
