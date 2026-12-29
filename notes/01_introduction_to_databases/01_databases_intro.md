# Introduction to Databases

A small bookshop opens, with one laptop and three customers. Where do you write down the orders? In a list, of course. The shop makes a table in a spreadsheet and saves it as a plain text file, one line for each book in an order:

<!-- run: sqlite -->
```console
$ cat orders.csv
order_id,order_date,customer,email,title,price,copies
101,2025-01-10,Alice,alice@example.com,Database Basics,15.00,2
101,2025-01-10,Alice,alice@example.com,SQL Practice,25.00,1
102,2025-01-12,Alice,alice@example.com,Database Basics,15.00,1
103,2025-01-12,Bob,bob@example.com,SQL Practice,25.00,2
```

There is nothing wrong with that. Everybody can read such a file, and it takes a minute to begin. This note follows [the file](https://github.com/djeada/Databases-Notes/blob/main/examples/01_introduction_to_databases/orders.csv) through its first busy Monday, on which three things go wrong. Then the same Monday takes place once more, with a database. The three accidents explain better than any definition what a database is for.

You need not know any programming to follow. If you want to play along, you need Python for the first half. For the second half you need [SQLite](https://www.sqlite.org/download.html), a small free program, and the file [`shop.sql`](https://github.com/djeada/Databases-Notes/blob/main/examples/shop.sql). Start it with `sqlite3 shop.db` and type `.read shop.sql`, then `PRAGMA foreign_keys = ON;`, and the shop is there.

## Two people save

A program that works with a file does what you do with a spreadsheet. It opens the file and reads all of it, something is changed on the screen, and at the end all of it is saved. In Python these are two short functions:

```python
import csv

def load():
    with open("orders.csv", newline="") as file:
        return list(csv.DictReader(file))

def save(lines):
    with open("orders.csv", "w", newline="") as file:
        writer = csv.DictWriter(file, lines[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(lines)
```

On Monday morning the list is open in two places, at the till and in the office. Carol buys a book at the till, and the till saves. A little later Bob calls the office. He wants only one copy instead of two, and the office saves as well.

```python
till = load()
office = load()

carols_order = {"order_id": 104, "order_date": "2025-01-13", "customer": "Carol",
                "email": "carol@example.com", "title": "History of Computing", "price": "18.00", "copies": 1}
till.append(carols_order)
save(till)

office[-1]["copies"] = 1      # the last line in the office is Bob's
save(office)
```

```console
$ cat orders.csv
order_id,order_date,customer,email,title,price,copies
101,2025-01-10,Alice,alice@example.com,Database Basics,15.00,2
101,2025-01-10,Alice,alice@example.com,SQL Practice,25.00,1
102,2025-01-12,Alice,alice@example.com,Database Basics,15.00,1
103,2025-01-12,Bob,bob@example.com,SQL Practice,25.00,1
```

Bob's line is right. But where is Carol? She has paid, and her order does not exist. The office has saved the list as it was in the morning, with one change in it, and has written it over everything that had happened since. There was no error message at the till and none in the office. Somebody will notice when Carol calls and asks for her book.

You could say that this is bad luck, two people within a few minutes. The program [`many_clerks.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/01_introduction_to_databases/many_clerks.py) tries out how bad the luck is. Some clerks work side by side, and each of them takes 20 orders as fast as possible, first with such a file and then with a database:

<!-- run: sqlite varies: number -->
```console
$ python -m many_clerks
clerks  orders taken  in the file  in SQLite
     1            20           20         20
     2            40           20         40
     5           100           20        100
    10           200           21        200
```

![Orders taken and orders found afterwards for 1, 2, 5 and 10 clerks. The database holds all of them, up to 200. The file never holds many more than 20](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/01_introduction_to_databases/01_databases_intro_clerks.svg)

One clerk alone loses nothing. With ten clerks 200 orders are taken, and about 20 of them are left. The number hardly depends on how many people work. In each round all of them read the same list, each adds one line of their own, and the last one to save wins. So the file grows as if there were a single clerk. In a real shop people are slower, and it happens now and then instead of all the time. That is not better, because then nobody believes it.

## One customer, two addresses

We write Carol's order down again and go on. Alice calls about her order 102. By the way, she says, she has a new e-mail address. The clerk has the line of the order in front of him and corrects it.

<!-- run: sqlite -->
```python
lines = load()
lines.append(carols_order)
for line in lines:
    if line["order_id"] == "102":
        line["email"] = "alice@new.example"
save(lines)

for line in load():
    if line["customer"] == "Alice":
        print(line["order_id"], line["email"])
```
```text
101 alice@example.com
101 alice@example.com
102 alice@new.example
```

What is Alice's address? The file gives two answers. Both look good, and nothing in the file says which one is newer. Perhaps there are even two customers called Alice. The clerk knows better today, but he will not remember in a year.

This time the timing was not to blame, and it would have happened to a single person as well. The address was written down three times, and whoever changes it has to find all three places. The list invites the mistake.

## The book that disappeared

In the afternoon Carol cancels her order after all. The clerk deletes the line. That is the right thing to do, since there is no such order any more.

```python
lines = [line for line in load() if line["order_id"] != "104"]
save(lines)

titles = {line["title"] for line in lines}
customers = {line["customer"] for line in lines}
print(sorted(titles))
print(sorted(customers))
```
```text
['Database Basics', 'SQL Practice']
['Alice', 'Bob']
```

Now the next customer asks what *History of Computing* costs. The shop does not know. The only line with this book and its price has just been deleted, and Carol's address went with it. The other way round it does not work either. If the shop gets a new book in, there is no place for its price until somebody orders it.

![The file on Monday afternoon as a table. Alice's address stands in three lines and has two values, the title and price of two books stand twice, and the deleted line was the only place for Carol's address and the price of History of Computing](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/01_introduction_to_databases/01_databases_intro_file.svg)

## The same Monday with a database

The accidents have two causes. The first is that every program reads and writes the whole file. What the shop needs is somebody who keeps the list and takes small requests: add this line, change that number. The second is that one line contains facts about three different things, a customer, a book and an order. They should be apart.

A **database** does both. This is the shop in SQLite, with the same orders in four tables:

![The same facts in the four tables customers, products, orders and order_items. Each address and each price stands in one place only, and the orders refer to them by number](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/01_introduction_to_databases/01_databases_intro_tables.svg)

Every customer has a number and one line, and so has every book. An order says only "customer 1", and a line of an order says "book 10". Carol is there without an order, and so is *History of Computing*.

Nobody opens these tables like a file to edit them. People and programs send sentences to the database, in a language called **SQL**, and the database does the work. Here are the till, `A`, and the office, `B`, on Monday morning:

```text
A> INSERT INTO orders VALUES (104, 3, '2025-01-13', 'open');
A> INSERT INTO order_items VALUES (104, 1, 30, 1, 1800);
B> UPDATE order_items SET quantity = 1 WHERE order_id = 103;
B> SELECT order_id, product_id, quantity FROM order_items;
╭──────────┬────────────┬──────────╮
│ order_id │ product_id │ quantity │
╞══════════╪════════════╪══════════╡
│      101 │         10 │        2 │
│      101 │         20 │        1 │
│      102 │         10 │        1 │
│      103 │         20 │        1 │
│      104 │         30 │        1 │
╰──────────┴────────────┴──────────╯
```

Carol's order and Bob's change are both there. The office did not send a list. It sent the one thing that it wanted to have changed. (Carol's order took two sentences, and a real till would tie them together, so that both take effect or neither. Such a bundle is called a **transaction**.) The experiment above shows the same on a larger scale: in the last column no order is ever missing, however many clerks work at once.

Then Alice calls with her new address.

```sql
UPDATE customers SET email = 'alice@new.example' WHERE customer_id = 1;

SELECT orders.order_id, customers.name, customers.email
FROM orders JOIN customers ON customers.customer_id = orders.customer_id
WHERE customers.name = 'Alice';
```
```text
╭──────────┬───────┬───────────────────╮
│ order_id │ name  │       email       │
╞══════════╪═══════╪═══════════════════╡
│      101 │ Alice │ alice@new.example │
│      102 │ Alice │ alice@new.example │
╰──────────┴───────┴───────────────────╯
```

One row was changed, and every order shows the new address, because an order does not contain an address. It contains the number of a customer. `JOIN` looks the customer up for each order.

And in the afternoon Carol cancels.

```sql
DELETE FROM order_items WHERE order_id = 104;
DELETE FROM orders WHERE order_id = 104;

SELECT title, price_cents FROM products;
SELECT name, email FROM customers;
```
```text
╭──────────────────────┬─────────────╮
│        title         │ price_cents │
╞══════════════════════╪═════════════╡
│ Database Basics      │        1500 │
│ SQL Practice         │        2500 │
│ History of Computing │        1800 │
╰──────────────────────┴─────────────╯
╭───────┬───────────────────╮
│ name  │       email       │
╞═══════╪═══════════════════╡
│ Alice │ alice@new.example │
│ Bob   │ bob@example.com   │
│ Carol │ carol@example.com │
╰───────┴───────────────────╯
```

The order is gone, the book is still in the catalog, and Carol is still a customer. (Prices are stored in cents here, for reasons that you will find in the note on [data integrity](https://github.com/djeada/Databases-Notes/blob/main/notes/02_database_design/05_data_integrity.md).)

## It says no

A text file takes everything. A database can be told what makes sense, and then it refuses the rest. Somebody at the till is tired:

```sql
INSERT INTO orders VALUES (105, 99, '2025-01-13', 'open');
INSERT INTO customers VALUES (4, 'Robert', 'bob@example.com');
UPDATE order_items SET quantity = -2 WHERE order_id = 103;
UPDATE products SET title = NULL WHERE product_id = 10;
```
```text
Error: FOREIGN KEY constraint failed
Error: UNIQUE constraint failed: customers.email
Error: CHECK constraint failed: quantity > 0
Error: NOT NULL constraint failed: products.title
```

There is no customer 99. The address belongs to Bob already. Nobody can buy minus two books, and a book has a title. None of these rules is part of the program at the till. They were written down once, together with the tables, and hold for every program that will ever use them:

```sql
.schema customers
```
```text
CREATE TABLE customers (
    customer_id INTEGER PRIMARY KEY,
    name        VARCHAR(100) NOT NULL,
    email       VARCHAR(100) NOT NULL UNIQUE
);
```

`NOT NULL` means that something must be there, `UNIQUE` that no two rows may share it, and the `PRIMARY KEY` is the number by which all others refer to the row.

## The old list is an answer

Has the shop lost its handy list, with everything about an order in one line? Ask for it:

```sql
SELECT o.order_id, o.order_date, c.name AS customer, c.email, p.title,
       i.unit_price_cents / 100.0 AS price, i.quantity AS copies
FROM order_items AS i
JOIN orders AS o ON o.order_id = i.order_id
JOIN customers AS c ON c.customer_id = o.customer_id
JOIN products AS p ON p.product_id = i.product_id
ORDER BY o.order_id, i.line_number;
```
```text
╭──────────┬────────────┬──────────┬───────────────────┬─────────────────┬───────┬────────╮
│ order_id │ order_date │ customer │       email       │      title      │ price │ copies │
╞══════════╪════════════╪══════════╪═══════════════════╪═════════════════╪═══════╪════════╡
│      101 │ 2025-01-10 │ Alice    │ alice@new.example │ Database Basics │  15.0 │      2 │
│      101 │ 2025-01-10 │ Alice    │ alice@new.example │ SQL Practice    │  25.0 │      1 │
│      102 │ 2025-01-12 │ Alice    │ alice@new.example │ Database Basics │  15.0 │      1 │
│      103 │ 2025-01-12 │ Bob      │ bob@example.com   │ SQL Practice    │  25.0 │      1 │
╰──────────┴────────────┴──────────┴───────────────────┴─────────────────┴───────┴────────╯
```

This is the file from the beginning, with today's changes. Alice's address stands there three times, but only on your screen. It is stored once. The four tables hold the facts, and the list is one of the many questions that you can ask about them. Tomorrow somebody wants the list by book, or the sum of each month, and it will be another sentence and not another file.

## The words for all this

A **database** is an organized collection of data, here the four tables with their rows and rules. The program that looks after it is the **database management system**, DBMS for short. SQLite, PostgreSQL, MySQL, Oracle and MongoDB are such systems. In everyday language people say "our database is PostgreSQL" and mean both, and usually that does no harm.

A **table** describes things of one kind. A **row** stands for one of them, for example Alice, and a **column** for one property that they all have, for example the address. The description of all tables with their columns and rules is the **schema**. A question to the database is a **query**.

What does the system do for its keep? The rest of these notes follows this list:

| The shop needs | The system offers | More about it |
|---|---|---|
| an answer without writing a program | a query language | [SQL](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/01_intro_to_sql.md) |
| each fact in one place | tables that refer to each other | [data models](https://github.com/djeada/Databases-Notes/blob/main/notes/01_introduction_to_databases/04_data_models.md), [normalization](https://github.com/djeada/Databases-Notes/blob/main/notes/02_database_design/02_normalization.md) |
| no nonsense in the data | rules, called constraints | [data integrity](https://github.com/djeada/Databases-Notes/blob/main/notes/02_database_design/05_data_integrity.md) |
| a purchase completely or not at all, even if the power fails | transactions and a log | [transactions](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/01_transactions_intro.md) |
| many people at the same time | locks and several versions of a row | [double booking](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/04_double_booking_problem.md) |
| one order out of a million, at once | indexes | [indexes](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/05_indexing.md) |
| people who may see only a part | users and privileges | [privileges](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/04_data_control_language_dcl.md) |
| yesterday's state after a mistake | backups | [backup and recovery](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/01_backup_and_recovery_strategies.md) |

## When a file is enough

A database is one more thing to learn and to look after. If one person keeps a list that fits on two or three screens, a spreadsheet is the better tool, because everything is in sight. Files are also right for settings, for things that are only ever added at the end, such as a program's diary, and for handing data to somebody else. The step to a database is due when a second person or program writes into the list, or when you notice that you are correcting the same thing in two places.

The step can be small. SQLite needs no server and no administrator, and its whole database is one file that you can copy. Its authors [say](https://www.sqlite.org/whentouse.html) that it does not compete with the big database servers but with `fopen()`, the command by which a program opens a file. The big ones work differently, and how they do it is the subject of the note on [database systems](https://github.com/djeada/Databases-Notes/blob/main/notes/01_introduction_to_databases/03_database_management_systems_dbms_.md). There are also databases without tables, and the [next note](https://github.com/djeada/Databases-Notes/blob/main/notes/01_introduction_to_databases/02_types_of_databases.md) gives an overview.

And no database knows whether something is *true*. `alice@new.exmaple` is unique, it is not empty, and no mail will ever arrive there. The database also cannot tell a deliberate deletion from a mistaken one, so it does not replace a backup. And if you put everything into a single table, as in the file, you get two addresses for Alice in the most expensive system of the world. The separation into four tables was our work and not that of SQLite. How to find such tables is the subject of the note on [data models](https://github.com/djeada/Databases-Notes/blob/main/notes/01_introduction_to_databases/04_data_models.md).

## Questions

<details>
<summary>1. The shop puts the CSV file into a shared folder in the cloud, and everybody now edits it in an online spreadsheet that shows the changes of the others at once. Which of the three accidents does this prevent?</summary>

Only the first. An online spreadsheet does not save the whole list but sends each change by itself, as the till and the office did with SQL, so Carol's order stays. But Alice's address still stands in three lines, and the only line with a book can still be deleted. These two come from the arrangement of the list, and no way of saving can cure them.

</details>

<details>
<summary>2. In the experiment with two clerks, 40 orders are taken and a little more than 20 are found. Why not exactly 20, and could it be all 40?</summary>

An order survives if nobody saves an older list over it. If the two always read and save in the same rhythm, one order is lost in each round and 20 remain. Now and then one of them reads the file just after the other has saved, and then both orders are in it. If they never overlapped, all 40 would be there. That is the reason why such a program passes every test in which people take turns.

</details>

<details>
<summary>3. The price of a book stands in the table <code>products</code>, and there is also a column <code>unit_price_cents</code> in <code>order_items</code>. Isn't this a fact in two places again?</summary>

They are two facts that happen to have the same value. One is what the book costs today, the other is what this customer has paid. If the shop raises the price tomorrow, the first number changes, and the second must not, because the bill was paid. A useful test is the question whether a correction of one place would have to be repeated in the other. For Alice's address the answer was yes, here it is no.

</details>

<details>
<summary>4. Somebody proposes to delete order 103 from the table <code>orders</code> and forgets its lines in <code>order_items</code>. What would have happened in the file, and what does the database do?</summary>

In the file there is nothing to forget, since the order *is* its lines. In the database the lines would be left behind and point to an order that no longer exists. But the column was declared as a reference to `orders`, so the database refuses the deletion with "FOREIGN KEY constraint failed" until the lines are gone. In SQLite this check has to be switched on in every connection, with `PRAGMA foreign_keys = ON`. The examples here have done so.

</details>
