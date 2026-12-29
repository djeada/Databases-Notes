# DDL: Building Tables That Refuse Nonsense

The bookshop buys from two suppliers. A helpful colleague has made a small table for the deliveries, in an SQLite file, and has typed in January. Three parcels came: 5 copies, 7 copies and 1 copy, so 13 books. What does the database say?

<!-- run: sqlite -->
```sql
CREATE TABLE parcels (supplier TEXT, product_id INTEGER, copies INTEGER, arrived DATE);
INSERT INTO parcels VALUES ('Paper & Sons', 10, 'five', '2025-01-20');
INSERT INTO parcels VALUES ('Paper & Sons', 20, 7, 'yesterday');
INSERT INTO parcels VALUES ('paper and sons', 99, -1, '2025-02-30');
SELECT sum(copies) AS copies, min(arrived) AS first_day, max(arrived) AS last_day FROM parcels;
```
```text
╭────────┬────────────┬───────────╮
│ copies │ first_day  │ last_day  │
╞════════╪════════════╪═══════════╡
│    6.0 │ 2025-01-20 │ yesterday │
╰────────┴────────────┴───────────╯
```

Six copies, and the last parcel arrived on a day named "yesterday". There was no error, neither when the rows were written nor when they were read. "five" counted as 0 and a slip of the keyboard as minus one. There is no book number 99, no 30 February, and in the eyes of the computer there are two different suppliers.

You can clean this up by hand. But the table will be filled for years, by several people and programs, and none of them will be more careful than this colleague. So the better place for care is the moment when the table is made. A table definition is a list of promises about every row, and the database refuses each row that breaks one. The statements that make and change definitions, above all `CREATE`, `ALTER` and `DROP`, are called the **data definition language**, DDL.

## The type is the first rule

Here are the same table and the same rows in PostgreSQL:

<!-- run: postgres -->
```sql
CREATE TABLE parcels (supplier TEXT, product_id INTEGER, copies INTEGER, arrived DATE);
INSERT INTO parcels VALUES ('Paper & Sons', 10, 'five', '2025-01-20');
INSERT INTO parcels VALUES ('Paper & Sons', 20, 7, 'yesterday');
INSERT INTO parcels VALUES ('paper and sons', 99, -1, '2025-02-30');
```
```text
CREATE TABLE
ERROR:  invalid input syntax for type integer: "five"
LINE 1: INSERT INTO parcels VALUES ('Paper & Sons', 10, 'five', '202...
                                                        ^
INSERT 0 1
ERROR:  date/time field value out of range: "2025-02-30"
LINE 1: ...RT INTO parcels VALUES ('paper and sons', 99, -1, '2025-02-3...
                                                             ^
```

A **data type** says which values a column can hold and what one can do with them. An `INTEGER` can be added, a `DATE` knows how long February is. In PostgreSQL and MySQL the type is checked for every value. (That PostgreSQL has accepted `'yesterday'` is no mistake. It is one of a few [special words](https://www.postgresql.org/docs/18/datatype-datetime.html#DATATYPE-DATETIME-SPECIAL-VALUES) that it turns into a real date.) In SQLite the type of an ordinary column is [only a preference](https://www.sqlite.org/datatype3.html): it converts what looks like a number and stores the rest as it is. If you write `STRICT` behind the closing bracket of the table, SQLite checks too, although it still has no type for dates.

A type can also be too helpful. Somebody has counted half a box:

```sql
INSERT INTO parcels VALUES ('Paper & Sons', 10, 4.5, '2025-01-21');
SELECT copies FROM parcels WHERE arrived = '2025-01-21';
```
```text
INSERT 0 1
 copies
--------
      5
(1 row)
```

The number was rounded without a word. So choose types by what the column means, not by how the first values look:

| Property | Type | Reason |
|---|---|---|
| copies in a parcel | `INTEGER` | whole things that one counts |
| price | `INTEGER` in cents, or `NUMERIC(10,2)` | exact; `REAL` would store 0.1 only approximately |
| telephone number, postal code | `TEXT` | `0049...` is not the number 49, and nobody adds them up |
| day of delivery | `DATE` | knows the calendar and can be compared |
| moment of an order | `TIMESTAMPTZ` | a moment in the whole world, not a clock on one wall |

## More rules than the type

An integer can still be negative, and 99 is a fine integer. The other promises are called **constraints**. This is the table that the shop should have had, with a second one for the suppliers:

```sql
DROP TABLE parcels;

CREATE TABLE suppliers (
    supplier_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name        TEXT NOT NULL UNIQUE
);

CREATE TABLE deliveries (
    delivery_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    supplier_id INTEGER NOT NULL REFERENCES suppliers (supplier_id),
    product_id  INTEGER NOT NULL REFERENCES products (product_id),
    arrived     DATE NOT NULL,
    copies      INTEGER NOT NULL CHECK (copies > 0),
    damaged     INTEGER NOT NULL DEFAULT 0,
    CONSTRAINT damaged_among_copies CHECK (damaged BETWEEN 0 AND copies),
    CONSTRAINT one_parcel_a_day UNIQUE (supplier_id, product_id, arrived)
);

INSERT INTO suppliers (name) VALUES ('Paper & Sons'), ('Northern Books');
```

Read it line by line. `PRIMARY KEY` makes a column the name of its row, unique and never missing, and `GENERATED ALWAYS AS IDENTITY` lets the database count the numbers up. `NOT NULL` demands a value. `REFERENCES` makes a foreign key: the number must exist in the other table. `CHECK` takes any condition about the row, also one that compares two of its columns. `UNIQUE` compares a row with all others. `DEFAULT` is not a rule but a value for those who do not mention the column. (In SQLite the foreign key is checked only if each connection first says `PRAGMA foreign_keys = ON`. The SQLite examples of this chapter have done so.)

Now the January list again, first a good row and then six slips:

```sql
INSERT INTO deliveries (supplier_id, product_id, arrived, copies) VALUES (1, 10, '2025-01-20', 5);
INSERT INTO deliveries (supplier_id, product_id, arrived, copies) VALUES (1, 99, '2025-01-20', 7);
INSERT INTO deliveries (supplier_id, product_id, arrived, copies) VALUES (1, 20, '2025-01-20', -1);
INSERT INTO deliveries (supplier_id, product_id, arrived, copies) VALUES (1, 20, NULL, 7);
INSERT INTO deliveries (supplier_id, product_id, arrived, copies) VALUES (1, 10, '2025-01-20', 5);
INSERT INTO deliveries (supplier_id, product_id, arrived, copies, damaged) VALUES (2, 20, '2025-01-22', 7, 9);
INSERT INTO deliveries (supplier_id, product_id, arrived, copies, damaged) VALUES (2, 20, '2025-01-22', 7, NULL);
```
```text
INSERT 0 1
ERROR:  insert or update on table "deliveries" violates foreign key constraint "deliveries_product_id_fkey"
DETAIL:  Key (product_id)=(99) is not present in table "products".
ERROR:  new row for relation "deliveries" violates check constraint "damaged_among_copies"
DETAIL:  Failing row contains (3, 1, 20, 2025-01-20, -1, 0).
ERROR:  null value in column "arrived" of relation "deliveries" violates not-null constraint
DETAIL:  Failing row contains (4, 1, 20, null, 7, 0).
ERROR:  duplicate key value violates unique constraint "one_parcel_a_day"
DETAIL:  Key (supplier_id, product_id, arrived)=(1, 10, 2025-01-20) already exists.
ERROR:  new row for relation "deliveries" violates check constraint "damaged_among_copies"
DETAIL:  Failing row contains (6, 2, 20, 2025-01-22, 7, 9).
ERROR:  null value in column "damaged" of relation "deliveries" violates not-null constraint
DETAIL:  Failing row contains (7, 2, 20, 2025-01-22, 7, null).
```

![The seven rows as a table. The first is accepted with the default 0 for damaged. In each other row the cell that breaks a rule is red, with the name of the rule beside it](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/03_sql/02_data_definition_language_ddl_rules.svg)

The error names the rule. PostgreSQL makes up names such as `deliveries_copies_check`, but one that you have chosen yourself can tell the colleague at the counter what is wrong. Only one rule is reported, even if a row breaks two: the parcel with -1 copies also failed because 0 damaged books are more than -1. The last line is a small trap. A default is used if the column is *not mentioned*. Whoever writes `NULL` has mentioned it.

The refused rows were already numbered, as the first figure in each "Failing row" shows, and these numbers are not given out again. The next delivery will be number 8. An identity makes numbers that differ, not numbers without gaps, so do not use it to count parcels or to number invoices.

These rules know one row, or compare it with others by equality. "Not more than 100 copies a week" is beyond them. What to do about such rules, and how to decide between all the possibilities, is the subject of the notes on [data integrity](https://github.com/djeada/Databases-Notes/blob/main/notes/02_database_design/05_data_integrity.md) and on [consistency](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/03_consistency.md).

## What does the table look like now?

You will often work with tables that somebody else has made. Ask the database, not an old drawing. In `psql` the command is `\d`:

```sql
\d deliveries
```
```text
                          Table "public.deliveries"
   Column    |  Type   | Collation | Nullable |           Default
-------------+---------+-----------+----------+------------------------------
 delivery_id | integer |           | not null | generated always as identity
 supplier_id | integer |           | not null |
 product_id  | integer |           | not null |
 arrived     | date    |           | not null |
 copies      | integer |           | not null |
 damaged     | integer |           | not null | 0
Indexes:
    "deliveries_pkey" PRIMARY KEY, btree (delivery_id)
    "one_parcel_a_day" UNIQUE CONSTRAINT, btree (supplier_id, product_id, arrived)
Check constraints:
    "damaged_among_copies" CHECK (damaged >= 0 AND damaged <= copies)
    "deliveries_copies_check" CHECK (copies > 0)
Foreign-key constraints:
    "deliveries_product_id_fkey" FOREIGN KEY (product_id) REFERENCES products(product_id)
    "deliveries_supplier_id_fkey" FOREIGN KEY (supplier_id) REFERENCES suppliers(supplier_id)
```

`sqlite3` has `.schema deliveries`, and MySQL `SHOW CREATE TABLE deliveries`. The word **schema** means just this, the description of all tables. In PostgreSQL and SQL Server it has a second meaning, a named drawer for tables inside a database. `public` in the first line is such a drawer, and the full name of the table is `public.deliveries`.

## Changing a table that is full

An empty table can be made in any way you like. A full one has a past. The publishers now want the ISBN of each book, and the shop has three books:

```sql
ALTER TABLE products ADD COLUMN isbn TEXT NOT NULL;
```
```text
ERROR:  column "isbn" of relation "products" contains null values
```

PostgreSQL is right. What should be in the column for the three books that exist? A rule holds for old rows too, so they have to be put in order first, and the new column comes in three steps: allow gaps, fill them, forbid gaps.

```sql
ALTER TABLE products ADD COLUMN isbn TEXT;
UPDATE products SET isbn = '978-0-00-0000' || product_id || '-0';
ALTER TABLE products ALTER COLUMN isbn SET NOT NULL;
SELECT product_id, title, isbn FROM products;
```
```text
ALTER TABLE
UPDATE 3
ALTER TABLE
 product_id |        title         |       isbn
------------+----------------------+-------------------
         10 | Database Basics      | 978-0-00-000010-0
         20 | SQL Practice         | 978-0-00-000020-0
         30 | History of Computing | 978-0-00-000030-0
(3 rows)
```

MySQL answers the same first question differently:

<!-- run: mysql -->
```sql
ALTER TABLE products ADD COLUMN isbn VARCHAR(17) NOT NULL;
SELECT product_id, title, isbn, isbn = '' AS empty_text FROM products;
```
```text
Query OK, 0 rows affected
Records: 0  Duplicates: 0  Warnings: 0

+------------+----------------------+------+------------+
| product_id | title                | isbn | empty_text |
+------------+----------------------+------+------------+
|         10 | Database Basics      |      |          1 |
|         20 | SQL Practice         |      |          1 |
|         30 | History of Computing |      |          1 |
+------------+----------------------+------+------------+
3 rows in set
```

It has invented an empty text for every book, and the rule is satisfied. No later query with `IS NULL` will find the books whose ISBN still has to be looked up. If you see such columns in an old MySQL database, that is probably where they come from. SQLite refuses, as PostgreSQL does.

`ALTER TABLE` can do much more: rename a column, drop it, change its type, add a constraint. The question is always the same. Do the existing rows fit, and do the existing programs? `RENAME COLUMN title TO name` takes an instant, and in the next instant every program that asks for `title` fails. While such a statement runs, it also locks the table, for an instant or for as long as it takes to look at every row. How a shop changes its tables while customers are buying is told in the note on [database migration](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/04_database_migration.md), and the tools for it in the one on [schema migrations](https://github.com/djeada/Databases-Notes/blob/main/notes/14_orm/03_schema_migrations.md).

SQLite could not change much about a column for a long time. Its [documentation](https://www.sqlite.org/lang_altertable.html#otheralter) describes the way round: make a new table, copy the rows, drop the old one and rename the new one, all in one transaction.

## Can it be taken back?

A colleague types `DROP COLUMN` and names the wrong one. In PostgreSQL that is bearable if she has written `BEGIN` first:

<!-- run: postgres -->
```sql
BEGIN;
ALTER TABLE products DROP COLUMN price_cents;
SELECT * FROM products WHERE product_id = 10;
ROLLBACK;
SELECT * FROM products WHERE product_id = 10;
```
```text
BEGIN
ALTER TABLE
 product_id |      title      | stock |       isbn
------------+-----------------+-------+-------------------
         10 | Database Basics |     5 | 978-0-00-000010-0
(1 row)

ROLLBACK
 product_id |      title      | price_cents | stock |       isbn
------------+-----------------+-------------+-------+-------------------
         10 | Database Basics |        1500 |     5 | 978-0-00-000010-0
(1 row)
```

The change of the structure is part of the transaction, like a change of a row. In SQLite this works too. So a change in five steps either happens completely or not at all. In MySQL it is not only impossible, it also has a side effect on others. Here she tries out a price list, creates a table for notes on the way, and then changes her mind:

<!-- run: mysql -->
```sql
START TRANSACTION;
UPDATE products SET price_cents = 0;
CREATE TABLE remarks (remark TEXT);
ROLLBACK;
SELECT product_id, title, price_cents FROM products;
```
```text
Query OK, 0 rows affected

Query OK, 3 rows affected
Rows matched: 3  Changed: 3  Warnings: 0

Query OK, 0 rows affected

Query OK, 0 rows affected

+------------+----------------------+-------------+
| product_id | title                | price_cents |
+------------+----------------------+-------------+
|         10 | Database Basics      |           0 |
|         20 | SQL Practice         |           0 |
|         30 | History of Computing |           0 |
+------------+----------------------+-------------+
3 rows in set
```

The `ROLLBACK` has reported success, and all books are free. In MySQL most DDL statements [end the open transaction with a commit](https://dev.mysql.com/doc/refman/9.7/en/implicit-commit.html) before they begin. When the `ROLLBACK` came, there was nothing left to roll back.

![The same four statements in PostgreSQL and MySQL. In PostgreSQL one transaction covers them all and the price is 1500 again. In MySQL the CREATE TABLE commits the new prices, and the price stays 0](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/03_sql/02_data_definition_language_ddl_commit.svg)

So on MySQL never put DDL between the statements of a transaction, and make the backup before the change.

## Three ways to get rid of things

`DELETE FROM deliveries` removes rows, all or those named after `WHERE`. `TRUNCATE deliveries` empties the table at once without looking at the rows; SQLite does not have it. `DROP TABLE deliveries` removes the table itself, with its rows, rules and indexes. All three stop if another table refers to the victim:

<!-- run: postgres -->
```sql
DROP TABLE products;
TRUNCATE products;
```
```text
ERROR:  cannot drop table products because other objects depend on it
DETAIL:  constraint order_items_product_id_fkey on table order_items depends on table products
constraint deliveries_product_id_fkey on table deliveries depends on table products
HINT:  Use DROP ... CASCADE to drop the dependent objects too.
ERROR:  cannot truncate a table referenced in a foreign key constraint
DETAIL:  Table "order_items" references "products".
HINT:  Truncate table "order_items" at the same time, or use TRUNCATE ... CASCADE.
```

The hint offers the word `CASCADE`, and that word means two very different things. We try both and take them back:

```sql
BEGIN;
DROP TABLE products CASCADE;
SELECT count(*) AS order_lines FROM order_items;
ROLLBACK;

BEGIN;
TRUNCATE products CASCADE;
SELECT count(*) AS order_lines FROM order_items;
ROLLBACK;
```
```text
BEGIN
NOTICE:  drop cascades to 2 other objects
DETAIL:  drop cascades to constraint order_items_product_id_fkey on table order_items
drop cascades to constraint deliveries_product_id_fkey on table deliveries
DROP TABLE
 order_lines
-------------
           4
(1 row)

ROLLBACK
BEGIN
NOTICE:  truncate cascades to table "order_items"
NOTICE:  truncate cascades to table "deliveries"
TRUNCATE TABLE
 order_lines
-------------
           0
(1 row)

ROLLBACK
```

`DROP ... CASCADE` has removed the *rule* that ties the order lines to the books. The four lines are still there and point to books that no longer exist. `TRUNCATE ... CASCADE` has emptied the *table* `order_items`, every line of every order. Read the `NOTICE` before you commit, and never add `CASCADE` just because a hint has proposed it.

## Other things that can be created

An index is made with `CREATE INDEX` and does not change what the data mean, only how fast they are found. Which ones a shop needs is discussed under [indexing strategies](https://github.com/djeada/Databases-Notes/blob/main/notes/02_database_design/04_indexing_strategies.md). A view, `CREATE VIEW`, gives a query a name and is introduced together with the [joins](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/06_joins_subqueries_and_views.md). Functions and triggers have [notes](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/07_stored_procedures_and_functions.md) of [their own](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/08_triggers.md).

A word on names. Write them in lower case with underscores. PostgreSQL turns `OrderItems` into `orderitems` unless it stands in double quotes, and then it needs the quotes forever after. A table called `order` needs them too, because `ORDER` is a word of the language. `orders` does not.

## Questions

<details>
<summary>1. The table of deliveries refuses the pair (Paper & Sons, book 10, 20 January) if it comes a second time. When is this rule wrong?</summary>

When the supplier really sends two parcels with the same book on one day. The database cannot know which it is, a slip or a second parcel, so this is a question for the shop and not for SQL. If it can happen, the constraint has to go, and something else must tell the parcels apart, for example the number on the delivery note, which is then a better `UNIQUE` column.

</details>

<details>
<summary>2. You add <code>CHECK (price_cents >= 1600)</code> to <code>products</code>, in PostgreSQL. What happens?</summary>

The statement fails, because the first book costs 1500 cents. A new constraint is checked against all rows that exist. PostgreSQL can postpone that: with `NOT VALID` at the end, the rule holds for every row that is inserted or updated from now on, and `VALIDATE CONSTRAINT` checks the old ones later. Note that until then any update of the book for 1500 fails, even one that only changes its stock.

</details>

<details>
<summary>3. A script for a new version contains three <code>ALTER TABLE</code> statements, and the second fails. What do you find in the database, in PostgreSQL and in MySQL?</summary>

In PostgreSQL that depends on you. With `BEGIN` and `COMMIT` around the three, the database is unchanged, and the script can be corrected and started again. Without them the first change is there. In MySQL the first change is there in any case, since each DDL statement is committed by itself. The script must then be written so that it can go on in the middle, for example by asking `information_schema.columns` first what exists.

</details>

<details>
<summary>4. Why does the shop store the price of a book in <code>products</code> with <code>NOT NULL</code>, although new books are often entered before the price is known?</summary>

Because every query that adds up or compares prices would otherwise have to deal with the unknown ones, and most authors of queries will forget it. But if the books really come first and the prices later, forbidding `NULL` makes people type 0 or 1, and that is worse. Then allow the gap and add a rule that says what the gap means, for instance `CHECK (price_cents IS NOT NULL OR stock = 0)`: no price, no copies on the shelf.

</details>
