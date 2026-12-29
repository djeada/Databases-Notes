# Data Models

Before there is a database there is a conversation. You ask the owner of the bookshop how the shop works, and she says:

> Our customers place orders. I know a customer by the e-mail address.
> An order lists books, and how many copies of each.
> Some customers want their letters in English, some in German. Most have never told us.

There is not a word about tables in this. And yet the tables of the whole shop are in these sentences, if you ask two or three more questions. This note goes the way from the sentences to the tables, and checks at the end whether the database really keeps to what the owner has said. After that it asks why it should be tables at all. The same facts can be arranged as a tree, and people did that for years, until a researcher at IBM explained what was wrong with it.

A description of the things in a business, of what is known about them and of how they belong together is called a **data model**.

## Things, and what we know about them

Take a pencil and mark the nouns. *Customer*, *order* and *book* are things that the shop wants to remember. In the language of modeling they are **entities**. Alice is a single one of them, an **instance** of the entity customer.

Other nouns are not things but facts about things. The *e-mail address* belongs to a customer, and *title* and *price* belong to a book. They are **attributes**. How do you tell the two apart? Ask whether the shop would want to know something more about it. About a book there is a lot to say, so it is an entity. About an e-mail address there is not, so it is an attribute. (In a company that sends newsletters the answer may be different. An address there can be confirmed, or blocked, or have a history.)

Every entity needs something by which one can recognize it, a **key**. For the customer the owner uses the e-mail address. That is good for people, but addresses change, as we have seen in the [first note](https://github.com/djeada/Databases-Notes/blob/main/notes/01_introduction_to_databases/01_databases_intro.md). So the tables use a number that means nothing and never changes, and the address must merely be different for each customer.

## How many?

Now the verbs. A customer *places* an order, and an order *lists* books. These are **relationships**, and about each of them there are two questions to ask, one from each side. How many at most? And must there be one at all?

| Question | Answer of the owner |
|---|---|
| How many orders can a customer have? | As many as she likes. A new customer has none. |
| How many customers has an order? | Exactly one. |
| How many books does an order list? | At least one, usually several. |
| In how many orders can a book occur? | In many. A new book in none. |
| How many settings for letters has a customer? | One, or none if she has never told us. |

This is called the **cardinality** of a relationship. People get it wrong more often than anything else in a model, because they ask from one side only. "An order lists many books" is true and does not tell you that a book also occurs in many orders. Exactly this makes the difference in a moment.

The upper half of the picture shows the answers as an **entity-relationship diagram**, or ER diagram. The marks at the end of a line say how many there can be. The three toes, called a crow's foot, mean "many", the bar means "one" and the circle "none".

![Above: settings, customer, order and book with lines between them. A customer places none or many orders, an order lists one or many books, a book is listed in none or many orders. Below: the same as five tables. Between orders and products stands a new table, order_items, with the quantity and the price](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/01_introduction_to_databases/04_data_models_drawing.svg)

## From the drawing to tables

The lower half shows the tables. There are three kinds of relationship, and each has its own way into them.

**One to many.** A customer has many orders, and an order has one customer. Where do we write it down? In the row of the customer there is no room for a number of orders that nobody knows. In the row of the order there is, because it is always exactly one. So the many point to the one: `orders` gets a column `customer_id`.

**Many to many.** An order lists several books, and a book occurs in several orders. Now there is no room on either side. The way out is a table of its own for the relationship, with one row for each pair of an order and a book: `order_items`. It turns out that there is more to say about this pair. How many copies? At which price? These facts belong neither to the order nor to the book, and only here do they find their place.

**One to one.** A customer has one row of settings at most. The settings table uses the number of the customer as its own key. A key cannot occur twice, and so there cannot be a second row.

Here are the two most interesting tables as the shop's SQLite database describes them, and the new one:

<!-- run: sqlite -->
```sql
SELECT sql FROM sqlite_schema WHERE name IN ('orders', 'order_items');

CREATE TABLE settings (
    customer_id INTEGER PRIMARY KEY REFERENCES customers (customer_id),
    language    TEXT NOT NULL
);
INSERT INTO settings VALUES (1, 'en');
```
```text
╭─────────────────────────────────────────────────────────────────────────╮
│                                   sql                                   │
╞═════════════════════════════════════════════════════════════════════════╡
│ CREATE TABLE orders (                                                   │
│     order_id    INTEGER PRIMARY KEY,                                    │
│     customer_id INTEGER NOT NULL REFERENCES customers (customer_id),    │
│     order_date  DATE NOT NULL,                                          │
│     status      VARCHAR(20) NOT NULL DEFAULT 'open'                     │
│         CHECK (status IN ('open', 'completed', 'cancelled'))            │
│ )                                                                       │
├─────────────────────────────────────────────────────────────────────────┤
│ CREATE TABLE order_items (                                              │
│     order_id         INTEGER NOT NULL REFERENCES orders (order_id),     │
│     line_number      INTEGER NOT NULL,                                  │
│     product_id       INTEGER NOT NULL REFERENCES products (product_id), │
│     quantity         INTEGER NOT NULL CHECK (quantity > 0),             │
│     unit_price_cents INTEGER NOT NULL CHECK (unit_price_cents >= 0),    │
│     PRIMARY KEY (order_id, line_number)                                 │
│ )                                                                       │
╰─────────────────────────────────────────────────────────────────────────╯
```

`REFERENCES` makes a column a **foreign key**: its value must exist in the other table. `NOT NULL` means that there must be a value. Together they say "exactly one". All these words are explained in the note on [creating tables](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/02_data_definition_language_ddl.md).

## Does the database keep to it?

A drawing can promise a lot. Whether the tables keep the promise can be tested, by trying to store what the owner has ruled out. A second row of settings for Alice, an order of a customer that does not exist, an order without a customer, and an order for a book that the shop has never had:

```sql
INSERT INTO settings VALUES (1, 'de');
INSERT INTO orders VALUES (104, 9, '2025-01-13', 'open');
INSERT INTO orders VALUES (104, NULL, '2025-01-13', 'open');
INSERT INTO order_items VALUES (101, 3, 99, 1, 1800);
```
```text
Error: UNIQUE constraint failed: settings.customer_id
Error: FOREIGN KEY constraint failed
Error: NOT NULL constraint failed: orders.customer_id
Error: FOREIGN KEY constraint failed
```

Four errors, as it should be. And what must be allowed? A customer without orders and settings, a book that nobody has bought:

```sql
SELECT c.name, count(DISTINCT o.order_id) AS orders, s.language
FROM customers AS c
LEFT JOIN orders AS o ON o.customer_id = c.customer_id
LEFT JOIN settings AS s ON s.customer_id = c.customer_id
GROUP BY c.customer_id;
```
```text
╭───────┬────────┬──────────╮
│ name  │ orders │ language │
╞═══════╪════════╪══════════╡
│ Alice │      2 │ en       │
│ Bob   │      1 │ NULL     │
│ Carol │      0 │ NULL     │
╰───────┴────────┴──────────╯
```

Carol has no order and Bob no language, and both are welcome. Now two last attempts. An order that lists no book at all, and an order that lists the same book on two lines:

```sql
INSERT INTO orders VALUES (104, 3, '2025-01-13', 'open');
INSERT INTO order_items VALUES (101, 3, 10, 1, 1500);
SELECT o.order_id, count(i.product_id) AS lines, count(DISTINCT i.product_id) AS books
FROM orders AS o LEFT JOIN order_items AS i ON i.order_id = o.order_id
GROUP BY o.order_id;
```
```text
╭──────────┬───────┬───────╮
│ order_id │ lines │ books │
╞══════════╪═══════╪═══════╡
│      101 │     3 │     2 │
│      102 │     1 │     1 │
│      103 │     1 │     1 │
│      104 │     0 │     0 │
╰──────────┴───────┴───────╯
```

Both went through. Order 104 is empty, although the owner has said "at least one". Look at the lower drawing again: there the line from `orders` to `order_items` ends in a circle. A foreign key can demand that a line belongs to an order. It cannot demand that an order has a line. The note on [data integrity](https://github.com/djeada/Databases-Notes/blob/main/notes/02_database_design/05_data_integrity.md#deferred-constraints-check-at-a-different-boundary) shows how this rule can be stated all the same.

The second case is not an error at all, as long as nobody has said what should happen. Perhaps the shop wants it, for two copies as a gift and one without wrapping. Perhaps not, and then `UNIQUE (order_id, product_id)` forbids it. The database cannot know, and you should not guess it from four rows. You have to ask. Asking is such a big part of the work that it has [a note of its own](https://github.com/djeada/Databases-Notes/blob/main/notes/02_database_design/01_requirements_analysis.md).

## Three drawings of the same shop

We have made decisions of two kinds, and a third is still to come. They have names, which you will meet in books:

| Model | What it settles | In our shop |
|---|---|---|
| conceptual | what is true in the business | an order belongs to one customer |
| logical | how tables, or something else, express that | a column `customer_id` with a foreign key |
| physical | how it lies in the files | an index on `customer_id`, so that Alice's orders are found quickly |

The order matters. The first can be discussed with the owner of the shop, and it changes when the business changes. The last can be [changed on any afternoon](https://github.com/djeada/Databases-Notes/blob/main/notes/02_database_design/04_indexing_strategies.md) without anybody noticing except by the speed. Do not let a question of speed decide what an order is.

## The same facts as a tree

Why tables? In the 1960s, when the first database systems were built, a different arrangement seemed natural. A customer has orders, an order has lines. That is a tree, so one stores a tree. IBM's system IMS works like this, and its [manual](https://www.ibm.com/docs/en/ims/15.5.0?topic=database-hierarchy-examples) still explains it with a clinic: at the top the patient, below the patient the illnesses, below each illness the treatments.

But the shop can draw two trees.

![Left: the customers on top, with their orders and the books in them. The book titles are repeated, and History of Computing is missing. Right: the books on top, with their orders and customers. Alice is repeated three times, and Carol is missing](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/01_introduction_to_databases/04_data_models_trees.svg)

Each has its disadvantages in plain sight. On the left *Database Basics* occurs twice, and there is no place for a book that nobody has bought. On the right Alice occurs three times, and Carol, who has bought nothing, has vanished. But there is something worse, and it shows when a program asks. This one looks for the buyers of a book:

<!-- run: python -->
```python
customers_on_top = {
    "Alice": {101: {"Database Basics": 2, "SQL Practice": 1}, 102: {"Database Basics": 1}},
    "Bob": {103: {"SQL Practice": 2}},
    "Carol": {},
}


def buyers(tree, title):
    return [name for name, orders in tree.items() if any(title in books for books in orders.values())]


print(buyers(customers_on_top, "SQL Practice"))
```
```text
['Alice', 'Bob']
```

Now somebody turns the tree around, because the publisher asks for sales figures all the time and it is too slow. The facts are the same. The program is the same too:

```python
books_on_top = {
    "Database Basics": {101: {"Alice": 2}, 102: {"Alice": 1}},
    "SQL Practice": {101: {"Alice": 1}, 103: {"Bob": 2}},
    "History of Computing": {},
}

print(buyers(books_on_top, "SQL Practice"))
```
```text
[]
```

"Nobody". There is not even an error message. The program knew not only what it wanted but also the way to it, from the customer over the order to the book, and this way no longer exists.

That was the point of an article by Edgar Codd in June 1970. He takes a few facts about parts and projects, shows five different trees for them, and observes that a program written for one of them must fail on at least three of the others. His article begins with the sentence:

> Future users of large data banks must be protected from having to know how the data is organized in the machine (the internal representation).
>
> E. F. Codd, [A Relational Model of Data for Large Shared Data Banks](https://www.engineering.upenn.edu/~zives/03f/cis550/codd.pdf), Communications of the ACM 13(6), 1970

His proposal was the table. A table has no top and no bottom. It says what is true, and not from where one has to come. And a question to tables says what is wanted and names no way. To find the way is the job of the machine, which is what the [planner](https://github.com/djeada/Databases-Notes/blob/main/notes/01_introduction_to_databases/03_database_management_systems_dbms_.md#which-way) does today.

## How long are the ways?

How bad is the wrong tree? The program [`paths.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/01_introduction_to_databases/paths.py) takes a million orders of the shop, arranges them in both trees, and counts how many records it meets before it knows the answer to two questions. In the last line every record exists once, and the records are tied together by numbers with an index:

<!-- run: python big -->
```console
$ python -m paths
                           what is in order 500,000?   who has bought book 20?
tree, customers on top                       275,662                 2,870,490
tree, books on top                         1,820,990                     9,288
every record once                                  5                    27,862
```

![The counts on a logarithmic axis. For the contents of an order both trees need hundreds of thousands of records and the linked records five. For the buyers of a book the tree with the books on top needs 9,288, the linked records 27,862 and the other tree almost three million](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/01_introduction_to_databases/04_data_models_paths.svg)

The tree with the books on top is the best of all for the question about a book. Order, customer and number of copies lie together in one record, so 9,287 sales mean 9,287 records and one for the book. The tables need three for each sale, the line, the order and the customer:

$$
1+3\cdot9{,}287=27{,}862 .
$$

So a tree beats the tables if you come from the right side, and that is no small thing. From the wrong side it is hopeless. With the contents of the order even the left tree was the wrong one. It would have been quick if we had known the customer, but a parcel on the packing table has only a number. The linked records do well with both questions, and nobody had to foresee them.

There was also an attempt to have the best of both, the **network model**. In a system such as [IDMS](https://en.wikipedia.org/wiki/IDMS) each record exists once and carries pointers to its neighbors, so that one can go from the order to its lines and also from the book to its lines. The records on the way are as few as in the last line of the table. But the program still had to walk from pointer to pointer by itself, and if somebody changed the chains, it had to be rewritten. With tables the ways are as short, and nobody has to know them.

## What has come back

The trees have returned. A **document**, as in MongoDB, is a small tree, and `{order: 101, items: [...]}` is the left picture from the middle down. That is a good choice if your program always comes from the top, and now you know the question to ask first: is there somebody who will come from the other side? The note on [document modeling](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/05_document_modeling.md) weighs this for each part of an order.

The network has returned as well, in the form of [graph databases](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/08_graph_modeling.md). They store things and the arrows between them, but this time with a language that describes the path, so that the program does not walk by itself. [Wide-column stores](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/07_wide_column_modeling.md) go in the opposite direction and build a table for each question, with copies in all of them.

And there are the objects of a programming language, in which a customer has a list of orders, an order has a customer, and a printed book and an audio book are two kinds of the same thing. **Object databases** store such objects as they are. More often one leaves the data in tables and lets a library translate between the two, an [object-relational mapper](https://github.com/djeada/Databases-Notes/blob/main/notes/14_orm/01_introduction_to_orm.md).

And if the thing itself is a tree, such as the departments of a shop with their subdepartments? Then a table can hold it too. Each row names its parent, and [a query can follow them](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/09_hierarchical_data.md) down to the last leaf.

## Questions

<details>
<summary>1. A library lends books. "A book can be borrowed by a member." The librarian says it is one to many, because a member can have several books at home, and a book can be with one member only. Which question has nobody asked?</summary>

Whether the library wants to know who had the book before. At a given moment a book is with one member, but over the years it is with many, and then the relationship is many to many. It needs a table `loans` with the dates of borrowing and returning. And there is a second trap in the word "book". The library may own three copies of the same title. A member borrows a copy, not a title, so there are two entities.

</details>

<details>
<summary>2. Why is the quantity not stored in <code>products</code>, although it is a number of books?</summary>

Because it is a fact about a pair. "Two copies" is true for *Database Basics* in order 101, and one copy is true for the same book in order 102. In the row of the book there is room for one number only. A good test for the place of an attribute is to say the sentence in full: "the quantity of *which book* in *which order*?" All that you had to name belongs to the key of the table.

</details>

<details>
<summary>3. Each employee has one desk and each desk belongs to one employee. Two tables or one?</summary>

It depends on the "none". If every employee always has a desk and nobody needs to know anything about empty desks, one table is enough, with the desk as a column. If there are desks without an employee, their location and size have to stand somewhere, and then two tables are right. The desk number goes into the row of the employee, with `UNIQUE`, so that no two people get the same one.

</details>

<details>
<summary>4. The tree with the books on top needs 9,288 records and the tables 27,862. Why does one not simply keep both trees and always use the better one?</summary>

One can, and big systems do it. Then every order has to be written into both, a new address of a customer has to be changed in thousands of places, and if one of the writes is lost, the two trees tell different stories. That is a price that you pay every day, for a question that may be asked once a month. Tables with an index are quick enough for both in most cases. When it does pay is the subject of the note on [denormalization](https://github.com/djeada/Databases-Notes/blob/main/notes/02_database_design/03_denormalization.md).

</details>
