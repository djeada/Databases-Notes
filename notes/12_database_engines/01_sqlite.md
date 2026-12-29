# SQLite

Every December the bookshop has a stall at the Christmas market. There is no network there, only a laptop, and nobody at the stall is a database administrator. Before the market opens, the shop copies one file onto the laptop. The file holds the customers, the products and the orders. It answers SQL, it survives an empty battery in the middle of a sale, and nothing had to be installed or started. After the last evening it is copied back.

This is **SQLite**, and it is not a small PostgreSQL. In PostgreSQL or MySQL a server owns the files, and every program has to ask it. In SQLite there is no server. The database engine is a library of less than 2 MB that becomes part of your program, and your program opens the file itself. This one difference explains almost everything in this note: why it is so quick, why it asks for no password, why only one can write at a time, and why your program has to take care of some things that a server would do for all.

## Nobody to talk to

The program [`one_lookup.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/12_database_engines/one_lookup.py) asks 20,000 times for the title and the stock of a book, once with SQLite and once with PostgreSQL on the same computer:

<!-- run: sqlite varies: number -->
```console
$ python -m one_lookup
SQLite: 7.4 microseconds per question
```

<!-- run: postgres varies: number -->
```console
$ python -m one_lookup
PostgreSQL: 39.9 microseconds per question
```

PostgreSQL is not slower at finding the row. Both find it in memory in a few microseconds. But with a server the question has to travel to another process and the answer has to come back, and that takes longer than the work itself. If the server stands in another room, a trip takes about half a millisecond, and the ratio is no longer five or ten but more than fifty. That is why programs for servers have to be careful with [many small queries](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/08_connection_pooling_batching_and_n_plus_one.md), and programs for SQLite do not. The website of the project itself runs [about 200 statements for each page](https://www.sqlite.org/np1queryprob.html) and is quick.

The missing server is also missing as a guard. There are no users and no `GRANT`. Whoever may read the file may read all of it, so the protection is that of the operating system, or an encrypted disk.

The file itself is documented [down to the last byte](https://www.sqlite.org/fileformat2.html), and one that was written on a phone can be read on a server, whatever the processor. For the four tables of our shop it has seven pages of 4 kB. How tables and indexes lie in it is shown in the note on [storage on disk](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/01_how_tables_and_indexes_are_stored_on_disk.md).

## A word in the column for numbers

Somebody at the stall types a delivery into the table, in a hurry:

<!-- run: sqlite -->
```sql
INSERT INTO products VALUES (40, 'Compilers Primer', '1200', 'many');
SELECT product_id, title, price_cents, typeof(price_cents), stock, typeof(stock) FROM products;
SELECT title FROM products WHERE stock > 1000;
```
```text
╭────────────┬──────────────────────┬─────────────┬─────────────────────┬───────┬───────────────╮
│ product_id │        title         │ price_cents │ typeof(price_cents) │ stock │ typeof(stock) │
╞════════════╪══════════════════════╪═════════════╪═════════════════════╪═══════╪═══════════════╡
│         10 │ Database Basics      │        1500 │ integer             │     5 │ integer       │
│         20 │ SQL Practice         │        2500 │ integer             │     8 │ integer       │
│         30 │ History of Computing │        1800 │ integer             │     0 │ integer       │
│         40 │ Compilers Primer     │        1200 │ integer             │ many  │ text          │
╰────────────┴──────────────────────┴─────────────┴─────────────────────┴───────┴───────────────╯
╭──────────────────╮
│      title       │
╞══════════════════╡
│ Compilers Primer │
╰──────────────────╯
```

`stock` is declared as `INTEGER NOT NULL CHECK (stock >= 0)`, and the word "many" is in it. In SQLite the type belongs to the value and not to the column. A column only has a preference, called [affinity](https://www.sqlite.org/datatype3.html). The text `'1200'` looks like a number, so it was turned into one. The text `'many'` does not, so it was stored as it is.

Why did the `CHECK` not catch it? When SQLite compares a number with a text, the text is always the larger one. So `'many' >= 0` is true, and `'many' > 1000` too, and the book stands on the list of those of which there is plenty. It gets worse when somebody buys it:

```sql
UPDATE products SET stock = stock - 1 WHERE product_id = 40;
```
```text
Error: CHECK constraint failed: stock >= 0
```

In a calculation a text that does not begin with a number counts as 0. The result is $-1$, and now the `CHECK` strikes. The shop offers a book that nobody can buy.

Since version 3.37 a table can be declared [`STRICT`](https://www.sqlite.org/stricttables.html), and then it behaves as you would expect:

```sql
CREATE TABLE deliveries (
    product_id INTEGER PRIMARY KEY,
    copies     INTEGER NOT NULL CHECK (copies > 0),
    arrived    TEXT NOT NULL CHECK (arrived IS date(arrived))
) STRICT;
INSERT INTO deliveries VALUES (10, '25', '2025-12-06');
INSERT INTO deliveries VALUES (20, 'many', '2025-12-06');
INSERT INTO deliveries VALUES (20, 25, '2025-02-30');
SELECT * FROM deliveries;
```
```text
Error: cannot store TEXT value in INTEGER column deliveries.copies
Error: CHECK constraint failed: arrived IS date(arrived)
╭────────────┬────────┬────────────╮
│ product_id │ copies │  arrived   │
╞════════════╪════════╪════════════╡
│         10 │     25 │ 2025-12-06 │
╰────────────┴────────┴────────────╯
```

The third line shows another gap. SQLite has no type for dates. It keeps them as text, and an ordinary table accepts '2025-02-30' and "next Tuesday" alike. The function `date` turns February 30 into March 2, so the condition compares the text with what `date` makes of it, and only a real date in the usual form is equal to itself. A strict table does not know the word `DATE` at all. It allows only `INT`, `INTEGER`, `REAL`, `TEXT`, `BLOB` and `ANY`.

Write `STRICT` behind every new table. The old behavior remains the default, so that existing programs keep working. A table cannot be switched over later; you create a new one and copy the rows.

## The original goes aside

The battery can die at any moment, also while a page of the file is half written. So a change needs a second place. SQLite knows two ways to do this, and they are mirror images of each other. For the first we change a title and look at which file contains what. The setting `PERSIST` only means that the second file is left there after the commit, so that we can look into it:

```text
B> PRAGMA journal_mode = PERSIST;
╭──────────────╮
│ journal_mode │
╞══════════════╡
│ persist      │
╰──────────────╯
B> UPDATE products SET title = 'SQL at Night' WHERE product_id = 20;
```

```console
$ for f in shop.db*; do echo "$f: $(grep -aoE 'SQL (Practice|at Night)' $f)"; done
shop.db: SQL at Night
shop.db-journal: SQL Practice
```

The new title is in the database, and the old one is in the **rollback journal**. Before SQLite changes a page of the file, it copies the *original* page into the journal. Then it writes the new page into its place. The transaction is complete at the moment when the journal is deleted. If the battery dies before that, the next program that opens the file finds the journal and puts the old pages back, and the half-finished change has never happened.

This is what you get if you ask for nothing. For one person with a laptop it is good enough. The trouble begins when somebody else is reading:

```text
A> BEGIN;
A> SELECT stock FROM products WHERE product_id = 20;
╭───────╮
│ stock │
╞═══════╡
│     8 │
╰───────╯
B> UPDATE products SET stock = 7 WHERE product_id = 20;
Error: database is locked
A> COMMIT;
B> UPDATE products SET stock = 7 WHERE product_id = 20;
```

`B` cannot write into the file as long as `A` is reading from it, because there is only one version of each page, and that is the one in the file. If a report takes ten seconds, nothing can be sold for ten seconds.

## The new page goes aside

The other way is called **WAL**, write-ahead log. It is switched on once for each file, and then the same scene looks like this:

```text
B> PRAGMA journal_mode = WAL;
╭──────────────╮
│ journal_mode │
╞══════════════╡
│ wal          │
╰──────────────╯
A> BEGIN;
A> SELECT title FROM products WHERE product_id = 20;
╭──────────────╮
│    title     │
╞══════════════╡
│ SQL at Night │
╰──────────────╯
B> UPDATE products SET title = 'SQL Practice' WHERE product_id = 20;
A> SELECT title FROM products WHERE product_id = 20;
╭──────────────╮
│    title     │
╞══════════════╡
│ SQL at Night │
╰──────────────╯
```

```console
$ for f in shop.db shop.db-wal; do echo "$f: $(grep -aoE 'SQL (Practice|at Night)' $f)"; done
shop.db: SQL at Night
shop.db-wal: SQL Practice
```

`B` did not have to wait. The database still has the old page, and the *new* page stands in the file with the ending `-wal`. The transaction is complete when its last page in the log carries the mark of a commit. Readers look into the log first and then into the database. A reader that began earlier ignores what was added after it began, and so `A` goes on seeing the old title. A third file, `shop.db-shm`, is an index of the log in shared memory, so that nobody has to search it from the beginning.

![Two ways to change one page. With the rollback journal the old page is copied aside and the new one goes into the database. With the log the new page is appended to the log, and the database stays as it is until the checkpoint](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/12_database_engines/01_sqlite_journal.svg)

At some time the pages have to move from the log into the database. This is the **checkpoint**. It runs by itself when a commit has made the log [1,000 pages long](https://www.sqlite.org/wal.html), about 4 MB. But it must not overwrite a page that a reader still needs:

```text
B> PRAGMA wal_checkpoint;
╭──────┬─────┬──────────────╮
│ busy │ log │ checkpointed │
╞══════╪═════╪══════════════╡
│    0 │   1 │            0 │
╰──────┴─────┴──────────────╯
A> COMMIT;
B> PRAGMA wal_checkpoint;
╭──────┬─────┬──────────────╮
│ busy │ log │ checkpointed │
╞══════╪═════╪══════════════╡
│    0 │   1 │            1 │
╰──────┴─────┴──────────────╯
```

There is one page in the log. While `A` was reading, none could be moved, and after its `COMMIT` the page went over. A program that forgets to end its reading transaction makes the log grow without limit, just as a forgotten session does with [dead rows in PostgreSQL](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/12_write_performance_vacuum_and_bloat.md#the-transaction-that-stops-the-cleaning).

## What a commit costs

The two ways also differ in the price of a commit. The program [`sqlite_commit.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/12_database_engines/sqlite_commit.py) inserts 100 orders, each with a commit of its own, and lets `strace` count how often SQLite waits for the disk (see [durability](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/05_durability.md) for why it must):

```console
$ python -m sqlite_commit
journal_mode  synchronous   waits for the disk   kilobytes written   (per commit)
DELETE        EXTRA                        5.0                16.5
DELETE        FULL                         4.0                16.5
DELETE        NORMAL                       3.0                16.5
DELETE        OFF                          0.0                16.5
WAL           FULL                         1.0                 4.0
WAL           NORMAL                       0.0                 4.0
```

The kilobytes can be calculated. An order changes two pages with the journal: the page of the table and page 1, which holds a counter of changes. Both are copied into the journal, each with 8 bytes in addition, behind a header of 512 bytes. Then both are written into the database:

$$
\frac{512+2\cdot(4096+8)+2\cdot4096}{1024}=16.5\text{ kB} .
$$

In the log it is one page with a header of 24 bytes, $4120/1024=4.0$ kB. The counter on page 1 is not needed, since the log itself shows that something has changed.

The setting `synchronous` decides how carefully SQLite waits. What can a power failure do?

| `journal_mode` | `synchronous` | after a power failure |
|---|---|---|
| `DELETE` | `EXTRA` | nothing is lost |
| `DELETE` | `FULL`, the default | nothing, but on some file systems the deleted journal can [come back and undo the last commit](https://www.sqlite.org/pragma.html#pragma_synchronous) |
| `DELETE` | `NORMAL` | as with `FULL`, and on old file systems the file can, very rarely, be damaged |
| `WAL` | `FULL` | nothing is lost |
| `WAL` | `NORMAL` | the file is in order, the last commits before the failure can be missing |
| any | `OFF` | the file can be damaged |

For the stall `WAL` with `FULL` is right. An order that has been paid must not disappear, and one wait per customer is nothing. For the settings of a program or the history of a browser `NORMAL` is enough, and commits then cost no wait at all. If only the program crashes and not the computer, nothing is lost in any row of the table. The other journal modes are variations. `TRUNCATE` and `PERSIST` avoid deleting the file, and `MEMORY` keeps the journal in memory, so that a crash in the middle of a change can ruin the database.

## One at the till

With WAL many can read while one writes. But only one can write, in the whole file, even if two programs change different tables. How bad is that? In [`sqlite_writers.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/12_database_engines/sqlite_writers.py) up to 16 processes sell books as fast as they can, each its own book, with `synchronous = FULL`:

<!-- run: sqlite varies: number -->
```console
$ python -m sqlite_writers
          short transactions             5 ms of work inside
writers   commits/s   longest wait       commits/s   longest wait
      1       2,888           0 ms             182           0 ms
      2       3,452       1,029 ms             183       1,030 ms
      4       1,884       1,230 ms             170       1,230 ms
      8       1,899       1,630 ms             178       1,631 ms
     16       1,277       2,331 ms             188       2,434 ms
```

![Commits per second against the number of connections. PostgreSQL rises from about 4,000 with one to about 20,000 with 64, SQLite begins near 3,000 and does not rise](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/12_database_engines/01_sqlite_writers.svg)

More writers do not sell more. In PostgreSQL the commits of many customers share one trip to the disk, and the server gets faster with the crowd. In SQLite each transaction has the file for itself until it is finished.

So the interesting number is how long a transaction holds the file. Call it $h$, and let $\lambda$ transactions per second arrive. Then the file is occupied for the share

$$
\rho=\lambda h
$$

of the time, and with this probability a new customer has to wait. A short transaction takes about half a millisecond on this disk. On the best day of the year the shop sells ten orders per second, which gives $\rho=10\cdot0.0005=0.005$. One customer in 200 waits, for half a millisecond. If the program does 5 ms of work inside the transaction, it is $\rho=0.055$. And if it waits inside the transaction for the card terminal, for 2 seconds, then $\rho=20$, and the shop cannot sell more than one book in two seconds, no matter how many tills it has. The limit of SQLite is hardly ever the number of orders. It is the program that holds the file while it does something else.

The column with the longest wait deserves a look as well. In a server the waiting sessions stand in a queue. Here there is nobody who could keep one. Whoever finds the file occupied [sleeps for a moment and tries again](https://www.sqlite.org/c3ref/busy_timeout.html), and if somebody else was faster, sleeps again. In a crowd an unlucky one can go on losing for seconds. How long it keeps trying is set with `busy_timeout`. The default of the library is 0, that is, an error at once, as `B` got it above. Python sets 5 seconds.

One more rule belongs to this. `BEGIN` alone does not reserve anything. It takes a picture with the first `SELECT` and asks for the right to write with the first change, and if somebody else has written in between, that request fails without any waiting. A transaction that reads and then writes should start with `BEGIN IMMEDIATE`, which asks at once. The four ways to run into `database is locked` are played through in the note on [deadlocks](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/02_deadlocks.md#busy-in-sqlite). (`BEGIN EXCLUSIVE` goes one step further. With the rollback journal it also keeps the readers out; with WAL it does the same as `IMMEDIATE`.)

## What the file knows and what it forgets

A server has a configuration, and it applies to everybody. Here some settings are stored in the file, and others belong to the connection and are forgotten when it is closed. We set four and ask with a new connection:

<!-- run: sqlite -->
```console
$ sqlite3 shop.db "PRAGMA journal_mode = WAL; PRAGMA busy_timeout = 5000; PRAGMA foreign_keys = ON; PRAGMA synchronous = NORMAL"
wal
5000
$ for p in journal_mode busy_timeout foreign_keys synchronous; do echo "$p $(sqlite3 shop.db "PRAGMA $p")"; done
journal_mode wal
busy_timeout 0
foreign_keys 0
synchronous 2
```

Only the journal mode has stayed (2 stands for `FULL`). The dangerous one is `foreign_keys`. It is off unless each connection switches it on, and then orders of customers who do not exist [are accepted](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/03_consistency.md#rules-that-nobody-enforces). So a program should have exactly one place where it opens the file:

```python
import sqlite3


def open_shop(path="shop.db"):
    db = sqlite3.connect(path, timeout=5, autocommit=True)
    db.execute("PRAGMA foreign_keys = ON")
    db.execute("PRAGMA synchronous = FULL")
    return db


db = open_shop()
print(db.execute('SELECT "titel" FROM products LIMIT 1').fetchone())
```
```text
('titel',)
```

The last line is one more trap. The column is called `title`, and the misspelled name should be an error. But SQLite takes a name in double quotes that fits no column [for a text](https://www.sqlite.org/quirks.html#double_quoted_string_literals_are_accepted). The command line client has refused this since version 3.41, the library in Python has not. Write names without quotes and texts in single quotes.

## The file comes home

After the market the file is copied back to the shop. That is easy as long as no program has it open. Suppose that the till is still running (it is our session `A`), and somebody copies the file:

```text
A> INSERT INTO orders VALUES (104, 3, '2025-12-13', 'open');
```

```console
$ cp shop.db stick.db
$ sqlite3 stick.db "SELECT count(*) AS orders FROM orders"
3
$ sqlite3 shop.db "VACUUM INTO 'backup.db'"
$ sqlite3 backup.db "SELECT count(*) AS orders FROM orders"
4
```

Order 104 is confirmed and safe, but it is in the log, and `cp` has copied only the database. No error, no warning, one order less. If a checkpoint runs during the copy, it can be worse, because the copy then contains [some pages from before and some from after](https://www.sqlite.org/howtocorrupt.html). `VACUUM INTO` is a statement like any other. It reads one consistent state and writes it into a new, compact file. The command `.backup` of the client does the same page by page. For the same reason never delete or rename a `-wal` or `-journal` file beside a database. It is not garbage, it is a part of the data.

## More than tables

SQLite can do much more than one expects from a file: window functions, recursive queries, `RIGHT JOIN` (since 3.39), generated columns, partial indexes, and about thirty functions for JSON. Some features come as **virtual tables**, which look like tables but are answered by code. The full-text search is one:

```sql
CREATE VIRTUAL TABLE book_search USING fts5(title, tokenize = 'porter');
INSERT INTO book_search (rowid, title) SELECT product_id, title FROM products;
SELECT rowid, title FROM book_search WHERE book_search MATCH 'databases OR computer';
```
```text
╭───────┬──────────────────────╮
│ rowid │        title         │
╞═══════╪══════════════════════╡
│    10 │ Database Basics      │
│    30 │ History of Computing │
╰───────┴──────────────────────╯
```

The search has found "Computing" for "computer" and "Database" for "databases", because the tokenizer `porter` cuts each word down to its stem. R-trees for maps work in the same way. JSON needs no virtual table. A JSON document is a text in an ordinary column, and [functions such as `json_extract`](https://github.com/djeada/Databases-Notes/blob/main/scripts/sqlite/json_functions.py) read from it.

A name that is not a file is useful in tests. `sqlite3.connect(":memory:")` opens a database that lives in memory and disappears with the connection, and an empty name opens a temporary file.

To look inside, `PRAGMA integrity_check` reads the whole file and reports damage, `.schema` shows the tables, and `EXPLAIN QUERY PLAN` before a query shows which index it uses.

## Where it ends

The size is not the problem. A file may grow to [281 terabytes](https://www.sqlite.org/limits.html), and the big shop of these notes, with its million orders, needs only 100 MB. The project itself gives [100,000 page views per day](https://www.sqlite.org/whentouse.html) as a careful estimate of what a website can do with it. The limits come from the missing server.

The file must lie on the computer where the program runs. On a network drive the locks of the file system are often unreliable, and WAL cannot work at all, because the index of the log is in shared memory. So as soon as two computers have to write, take a server. The same is true if different people may see different things, if a second copy has to take over when the first computer dies, or if many programs hold the file for long at the same time.

Changing a table is more laborious than in a server. `ALTER TABLE` can rename tables and columns, add and drop columns, and since 3.53 add and remove `NOT NULL` and `CHECK`. For everything else, such as another type or a new foreign key, one [creates a new table](https://www.sqlite.org/lang_altertable.html#making_other_kinds_of_table_schema_changes), copies the rows and renames it.

In all other cases the question should be turned around. A phone, a desktop program, a measuring device, a test, a report that is sent as a file, a small website on one machine: what would a server add there except the work of running it?

## Questions

<details>
<summary>1. The shop moves the file to a network drive, so that the laptop at the stall and the one in the shop can both sell from it. In tests it works. What will happen in December?</summary>

In tests one person clicks at a time. With two, everything depends on whether the network drive keeps file locks properly, and many do not. Then both write at the same time, each from its own picture of the pages, and the file is damaged. With WAL each laptop has its own shared memory and does not see the index of the other. Two tills need a server, or two files that are merged in the evening. For the second way give each stall its own range of order numbers.

</details>

<details>
<summary>2. The shop uses WAL and makes a report that reads for ten minutes in one transaction. Meanwhile ten orders per second come in, and each changes three pages. How large does the log get, and what does the report see?</summary>

$10\cdot600\cdot3=18{,}000$ pages of 4,120 bytes, 74 MB instead of the usual 4. The checkpoint cannot move pages past the point at which the report began. The report sees the state at its first `SELECT` and none of the 6,000 orders. After it has ended, the next checkpoint copies the pages, and the log is used again from the beginning. The file `-wal` keeps its size, though, until the last connection closes it or somebody runs `PRAGMA wal_checkpoint(TRUNCATE)`.

</details>

<details>
<summary>3. A team tests with SQLite in memory and runs PostgreSQL in the shop, "because it is all SQL". Name three mistakes that the tests cannot find.</summary>

A text in a number column: SQLite takes it, PostgreSQL gives an error. An order for a missing customer: without the `PRAGMA` SQLite takes that too. And everything that needs two connections at once, such as lost updates and deadlocks, because a database in memory normally has only one. The other direction hurts as well. `now() + interval '1 day'` is an error in SQLite, so some queries get two versions, and only one of them is tested. Tests should run on the engine that is used later.

</details>
