# Normalization: Every Fact in One Place

Carol helps out in the bookshop and keeps a list of the orders. One line for each order, with the books and the copies in the last column:

<!-- run: sqlite -->
```sql
CREATE TABLE list (order_id INTEGER PRIMARY KEY, customer TEXT, books TEXT);
INSERT INTO list VALUES (101, 'Alice', '10x2, 20x1'), (102, 'Alice', '10x1'),
                        (103, 'Bob', '20x2'), (104, 'Carol', '20x10');
SELECT * FROM list WHERE books LIKE '%10%';
```
```text
╭──────────┬──────────┬────────────╮
│ order_id │ customer │   books    │
╞══════════╪══════════╪════════════╡
│      101 │ Alice    │ 10x2, 20x1 │
│      102 │ Alice    │ 10x1       │
│      104 │ Carol    │ 20x10      │
╰──────────┴──────────┴────────────╯
```

She wanted to know who has bought book 10. The last line is wrong. Order 104 does not contain book 10, it contains ten copies of book 20. The database cannot tell the difference, because for the database the column holds a piece of text and not books.

**Normalization** is the craft of cutting tables so that such things do not happen. It has a reputation of being dry theory, and it comes down to one question that you ask about every column: *what is this a fact about?* We take one bad table, watch it go wrong, find out why, and cut it. Then we check that nothing was lost by cutting, which is less obvious than it sounds.

## One value in each cell

The first repair is easy. If several books belong to an order, they need several rows. The other facts about the order come along:

```sql
CREATE TABLE sales (
    order_id INTEGER NOT NULL, product_id INTEGER NOT NULL, copies INTEGER NOT NULL, order_date TEXT NOT NULL,
    customer_id INTEGER NOT NULL, name TEXT NOT NULL, email TEXT NOT NULL, title TEXT NOT NULL,
    PRIMARY KEY (order_id, product_id)
);
INSERT INTO sales
SELECT order_id, product_id, quantity, order_date, customer_id, name, email, title
FROM order_items JOIN orders USING (order_id) JOIN customers USING (customer_id) JOIN products USING (product_id);
SELECT * FROM sales;
```
```text
╭──────────┬────────────┬────────┬────────────┬─────────────┬───────┬───────────────────┬─────────────────╮
│ order_id │ product_id │ copies │ order_date │ customer_id │ name  │       email       │      title      │
╞══════════╪════════════╪════════╪════════════╪═════════════╪═══════╪═══════════════════╪═════════════════╡
│      101 │         10 │      2 │ 2025-01-10 │           1 │ Alice │ alice@example.com │ Database Basics │
│      101 │         20 │      1 │ 2025-01-10 │           1 │ Alice │ alice@example.com │ SQL Practice    │
│      102 │         10 │      1 │ 2025-01-12 │           1 │ Alice │ alice@example.com │ Database Basics │
│      103 │         20 │      2 │ 2025-01-12 │           2 │ Bob   │ bob@example.com   │ SQL Practice    │
╰──────────┴────────────┴────────┴────────────┴─────────────┴───────┴───────────────────┴─────────────────╯
```

Now `WHERE product_id = 10` finds the right rows, and `sum(copies)` works. A table in which each cell holds one value, and in which each row can be recognized by a key, is in **first normal form**, 1NF for short.

What counts as one value depends on what you do with it. A date has a year, a month and a day in it and is one value all the same. A document with the settings of a customer can be one value, if the database only ever has to hand it back. As soon as you search in the middle of the cell, it is a list and wants to be rows.

## What goes wrong now

The new table answers every question. But it says that Alice has the address `alice@example.com` three times, and each time in a place of its own. Three things can happen:

```sql
BEGIN;
UPDATE sales SET email = 'alice@new.example' WHERE order_id = 102;
SELECT DISTINCT customer_id, name, email FROM sales WHERE customer_id = 1;
ROLLBACK;

INSERT INTO sales (product_id, title) VALUES (30, 'History of Computing');

BEGIN;
DELETE FROM sales WHERE order_id = 103;
SELECT DISTINCT customer_id, name, email FROM sales;
ROLLBACK;
```
```text
╭─────────────┬───────┬───────────────────╮
│ customer_id │ name  │       email       │
╞═════════════╪═══════╪═══════════════════╡
│           1 │ Alice │ alice@example.com │
│           1 │ Alice │ alice@new.example │
╰─────────────┴───────┴───────────────────╯
Error: NOT NULL constraint failed: sales.order_id
╭─────────────┬───────┬───────────────────╮
│ customer_id │ name  │       email       │
╞═════════════╪═══════╪═══════════════════╡
│           1 │ Alice │ alice@example.com │
╰─────────────┴───────┴───────────────────╯
```

First, somebody corrects the address in one order, and Alice has two (an **update anomaly**). Second, the shop has a new book, but it cannot be written down as long as nobody has ordered it (an **insertion anomaly**). Third, Bob's order is deleted, and Bob with it (a **deletion anomaly**). You may remember all three from the [file of the first note](https://github.com/djeada/Databases-Notes/blob/main/notes/01_introduction_to_databases/01_databases_intro.md). They have nothing to do with files. A real database with a primary key has them too, if the table is badly cut.

## What is a fact about what?

Take the column `email` and ask the question. The address in the first row is a fact about Alice. It is not a fact about book 10, and not about order 101. In other words, if two rows have the same `customer_id`, they must have the same `email`. One says that `customer_id` **determines** `email`, or that there is a **functional dependency**, and writes

$$
\text{customer} \to \text{email}.
$$

An arrow is a rule of the business, and a query can test whether the data obey it. Is there a customer with two addresses, or an order with two customers?

```sql
SELECT customer_id FROM sales GROUP BY customer_id HAVING count(DISTINCT email) > 1;
SELECT product_id FROM sales GROUP BY product_id HAVING count(DISTINCT copies) > 1;
```
```text
╭─────────────╮
│ customer_id │
╘═════════════╛
╭────────────╮
│ product_id │
╞════════════╡
│         10 │
│         20 │
╰────────────╯
```

The first query finds nothing. The second finds both books, for each was bought once in one copy and once in two. So the number of copies is not a fact about the book.

Could one find all the arrows in this way and never talk to anybody? The program [`dependencies.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/02_database_design/dependencies.py) tries it. It tests all 56 pairs of columns, with the four lines above and with the 1.8 million lines of the big shop:

<!-- run: python big -->
```console
$ python -m dependencies
determines       order      date  customer      name     email      book     title    copies
order                          =         =         =         =         .         .         .
date                 .                   .         .         .         .         .         .
customer             .         .                   =         =         .         .         .
name                 .         .         x                   x         .         .         .
email                .         .         =         =                   .         .         .
book                 .         .         .         .         .                   =         .
title                .         .         .         .         .         =                   .
copies               .         .         .         .         .         .         .
12 rules in 4 lines, 10 are left in 1,820,490 lines
```

![A grid of the eight columns. Ten pairs hold in both shops, two only in the four lines: name determines customer and name determines email. The pair title determines book holds in both, although it is no rule](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/02_database_design/02_normalization_rules.svg)

In four lines a name belongs to one customer. In the big shop there are several people with the same name, and two rules are gone. So data can *disprove* an arrow, and more data disprove more of them. They can never prove one. Look at the pair from the title to the book. It holds in 1.8 million lines, and it is still not a rule of the shop. Next month a second edition may come out with the same title and another number. Whether an arrow is right is a question for the owner and not for the data.

## Cutting along the arrows

Here is what the owner confirms:

$$
\text{order} \to \text{date, customer} \qquad \text{customer} \to \text{name, email}
$$

$$
\text{book} \to \text{title} \qquad \text{order, book} \to \text{copies}
$$

![The table sales with its columns colored by what they are facts about: order, customer, book, and the pair of order and book. Repeated values are dark. Below, the four tables into which it is cut, one for each color](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/02_database_design/02_normalization_facts.svg)

The key of `sales` is the pair of order and book. Only the number of copies needs both. All other columns are determined by less than the key, or by something that is not the key at all, and these are exactly the columns with repetitions. The two cases have names:

* The date depends on the order alone, which is a *part* of the key. A table in 1NF without such cases is in **second normal form**, 2NF.
* The name depends on the customer, and the customer on the order. It is a detour over a column that is not a key. A table in 2NF without such detours is in **third normal form**, 3NF.

In practice you need not go through the forms one after the other. You make a table for each left side of an arrow, and put the right sides into it:

<!-- run: sqlite -->
```sql
CREATE TABLE people    (customer_id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL);
CREATE TABLE books     (product_id INTEGER PRIMARY KEY, title TEXT NOT NULL);
CREATE TABLE purchases (order_id INTEGER PRIMARY KEY, order_date TEXT NOT NULL,
                        customer_id INTEGER NOT NULL REFERENCES people (customer_id));
CREATE TABLE lines     (order_id INTEGER REFERENCES purchases (order_id),
                        product_id INTEGER REFERENCES books (product_id),
                        copies INTEGER NOT NULL, PRIMARY KEY (order_id, product_id));

INSERT INTO people    SELECT DISTINCT customer_id, name, email FROM sales;
INSERT INTO books     SELECT DISTINCT product_id, title FROM sales;
INSERT INTO purchases SELECT DISTINCT order_id, order_date, customer_id FROM sales;
INSERT INTO lines     SELECT order_id, product_id, copies FROM sales;
SELECT * FROM people;
SELECT * FROM purchases;
```
```text
╭─────────────┬───────┬───────────────────╮
│ customer_id │ name  │       email       │
╞═════════════╪═══════╪═══════════════════╡
│           1 │ Alice │ alice@example.com │
│           2 │ Bob   │ bob@example.com   │
╰─────────────┴───────┴───────────────────╯
╭──────────┬────────────┬─────────────╮
│ order_id │ order_date │ customer_id │
╞══════════╪════════════╪═════════════╡
│      101 │ 2025-01-10 │           1 │
│      102 │ 2025-01-12 │           1 │
│      103 │ 2025-01-12 │           2 │
╰──────────┴────────────┴─────────────╯
```

Alice's address stands in one place. To change it is one row, a book without buyers is welcome in `books`, and Bob stays in `people` when his order is deleted. The three anomalies are gone, and not because the programs have become more careful. There is simply no second place any more.

Something useful has happened along the way. An arrow has become a primary key. `customer_id` can occur only once in `people`, and so a customer *cannot* have two addresses. In `sales` this was a hope, and now it is a rule that the database checks. If the old table had already contained two addresses for Alice, the first `INSERT` would have failed, and somebody would have had to decide which one is right.

## Is it still the same?

We have thrown away a table and kept four. If it was done well, a join gives us back exactly the old rows. That can be checked. `EXCEPT` shows the rows of one query that the other does not have:

```sql
CREATE VIEW joined AS
SELECT order_id, product_id, copies, order_date, customer_id, name, email, title
FROM lines JOIN purchases USING (order_id) JOIN people USING (customer_id) JOIN books USING (product_id);

SELECT (SELECT count(*) FROM joined) AS rows_joined,
       (SELECT count(*) FROM (SELECT * FROM sales EXCEPT SELECT * FROM joined)) AS missing,
       (SELECT count(*) FROM (SELECT * FROM joined EXCEPT SELECT * FROM sales)) AS surplus;
```
```text
╭─────────────┬─────────┬─────────╮
│ rows_joined │ missing │ surplus │
╞═════════════╪═════════╪═════════╡
│           4 │       0 │       0 │
╰─────────────┴─────────┴─────────╯
```

Nothing missing, nothing added. A cut with this property is called **lossless**. It is not a matter of course. Carol has a simpler idea with two tables: which customer has placed which order, and which customer has bought which book. All columns are there, every row is correct, and the two are tied together by the customer:

```sql
CREATE TABLE placed AS SELECT DISTINCT order_id, customer_id FROM sales;
CREATE TABLE bought AS SELECT DISTINCT customer_id, product_id, copies FROM sales;

SELECT order_id, name, title, copies,
       iif((order_id, product_id, copies) IN (SELECT order_id, product_id, copies FROM sales), '', 'never') AS happened
FROM placed JOIN bought USING (customer_id) JOIN people USING (customer_id) JOIN books USING (product_id)
ORDER BY order_id, title, copies DESC;
```
```text
╭──────────┬───────┬─────────────────┬────────┬──────────╮
│ order_id │ name  │      title      │ copies │ happened │
╞══════════╪═══════╪═════════════════╪════════╪══════════╡
│      101 │ Alice │ Database Basics │      2 │          │
│      101 │ Alice │ Database Basics │      1 │ never    │
│      101 │ Alice │ SQL Practice    │      1 │          │
│      102 │ Alice │ Database Basics │      2 │ never    │
│      102 │ Alice │ Database Basics │      1 │          │
│      102 │ Alice │ SQL Practice    │      1 │ never    │
│      103 │ Bob   │ SQL Practice    │      2 │          │
╰──────────┴───────┴─────────────────┴────────┴──────────╯
```

Seven rows instead of four. Each of Alice's two orders has been combined with each of her three purchases, and three of these combinations never happened. And yet no row was lost, there are too many. What has been lost is the knowledge which are the right ones.

![Left: Alice's two orders and her three purchases, connected by the customer number, give six pairs, of which three are real. Right: the same with the order number, which leaves three](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/02_database_design/02_normalization_surplus.svg)

When is a cut in two parts safe? The columns that both parts have in common must be a key of at least one of them. `purchases` and `people` share `customer_id`, and that is the key of `people`, so each order finds one person. `placed` and `bought` share it too, but there it is a key of neither.

## The same number is not the same fact

The shop's real table [`order_items`](https://github.com/djeada/Databases-Notes/blob/main/notes/01_introduction_to_databases/04_data_models.md) has a price, and `products` has a price too. Isn't that a repetition? It is not. One is the price today, and the other is what Alice paid on 10 January. When the price goes up, the first changes and the second must not. Two columns with the same content are redundant only if they must be the same *forever*. Whoever "normalizes" the old price away changes all old invoices. The note on [data integrity](https://github.com/djeada/Databases-Notes/blob/main/notes/02_database_design/05_data_integrity.md#a-price-that-changes-after-the-order) shows this with numbers.

## A table that is still not right

Can a table be in third normal form and still repeat a fact? It takes two keys that overlap. The shop offers advice. Each adviser knows one topic, and each customer has one adviser per topic:

```sql
CREATE TABLE advice (
    customer TEXT, topic TEXT, adviser TEXT NOT NULL,
    PRIMARY KEY (customer, topic)
);
INSERT INTO advice VALUES ('Alice', 'SQL', 'Lee'), ('Alice', 'History', 'Rao'), ('Bob', 'SQL', 'Lee');
UPDATE advice SET topic = 'Travel' WHERE customer = 'Bob' AND adviser = 'Lee';
SELECT adviser, group_concat(topic, ' and ') AS topics FROM advice GROUP BY adviser;
```
```text
╭─────────┬────────────────╮
│ adviser │     topics     │
╞═════════╪════════════════╡
│ Lee     │ SQL and Travel │
│ Rao     │ History        │
╰─────────┴────────────────╯
```

Lee now has two topics, against the rule, and no error came. The arrow from the adviser to the topic starts at something that is not a key. 3NF lets this pass, since `topic` is itself part of a key. **Boyce-Codd normal form**, BCNF, does not: whatever stands on the left side of an arrow must be a key of the table, or contain one. So we cut again, and the arrow becomes a key as before:

```sql
CREATE TABLE advisers (adviser TEXT PRIMARY KEY, topic TEXT NOT NULL);
CREATE TABLE advised  (customer TEXT, adviser TEXT REFERENCES advisers (adviser), PRIMARY KEY (customer, adviser));
INSERT INTO advisers VALUES ('Lee', 'SQL'), ('Rao', 'History'), ('Chen', 'SQL');
INSERT INTO advised VALUES ('Alice', 'Lee'), ('Alice', 'Rao'), ('Bob', 'Lee');

INSERT INTO advised VALUES ('Alice', 'Chen');
SELECT customer, topic, group_concat(adviser, ' and ') AS has
FROM advised JOIN advisers USING (adviser) GROUP BY customer, topic;
```
```text
╭──────────┬─────────┬──────────────╮
│ customer │  topic  │     has      │
╞══════════╪═════════╪══════════════╡
│ Alice    │ History │ Rao          │
│ Alice    │ SQL     │ Chen and Lee │
│ Bob      │ SQL     │ Lee          │
╰──────────┴─────────┴──────────────╯
```

Lee has one topic now. But Alice has two advisers for SQL, and this was the other rule! In the old table the primary key took care of it. Now the customer stands in one table and the topic in the other, and no key can see both. The cut is lossless, and still something has gone: a rule that the database was able to check. The cut does not **preserve the dependencies**, as the books put it.

There is a way to have both. Leave the topic in the table, and let a foreign key over two columns guarantee that it is the right one:

```sql
CREATE UNIQUE INDEX adviser_and_topic ON advisers (adviser, topic);
CREATE TABLE advice_checked (
    customer TEXT, topic TEXT, adviser TEXT NOT NULL,
    PRIMARY KEY (customer, topic),
    FOREIGN KEY (adviser, topic) REFERENCES advisers (adviser, topic)
);
INSERT INTO advice_checked VALUES ('Alice', 'SQL', 'Lee'), ('Alice', 'History', 'Rao'), ('Bob', 'SQL', 'Lee');
INSERT INTO advice_checked VALUES ('Alice', 'SQL', 'Chen');
UPDATE advice_checked SET topic = 'Travel' WHERE customer = 'Bob';
```
```text
Error: UNIQUE constraint failed: advice_checked.customer, advice_checked.topic
Error: FOREIGN KEY constraint failed
```

The topic is repeated in each row, and it cannot be wrong. This is the first example of a repetition that is allowed because somebody watches over it. The [next note](https://github.com/djeada/Databases-Notes/blob/main/notes/02_database_design/03_denormalization.md) is about such cases.

## Two lists in one table

One more kind of repetition has nothing to do with arrows. Alice reads English and German, and she likes History, Computing and Travel. The two lists have nothing to do with each other. If they are put into one table `(customer, language, subject)`, every language needs a row with every subject, or else it would look as if she read about Travel in German only. That makes $2\cdot3=6$ rows, and when she learns French, three more. In two tables there are $2+3=5$ rows, and French is one more. A table without such mixed lists is in **fourth normal form**.

The condition is that the lists are really independent. If Alice reads History in German and Computing in English, then the pairs are the fact. Cut apart, they would invent pairs, like Carol's two tables.

The books know further forms. **Fifth normal form** asks whether a table of triples, such as supplier, book and branch, can be put together from its three tables of pairs. That is only right if every triple that the pairs allow is really meant. **Sixth normal form** keeps only one fact besides the key in each table, which is sometimes useful if every fact has its own history with dates. You will rarely need them, and the question is always the same one: does the join of the parts say exactly what the whole said?

## How far to go

| Form | It forbids | In our example |
|---|---|---|
| 1NF | several values in a cell | `10x2, 20x1` |
| 2NF | a column that depends on a part of the key | the date of the order in each line |
| 3NF | a column that depends on another column outside the key | the name of the customer in each order |
| BCNF | every arrow that does not start at a key | the topic of the adviser |
| 4NF | two independent lists in one table | languages and subjects |

Each form includes those above it. For the tables of a shop, 3NF is the place to start, and most tables that reach it are in BCNF as well. If one is not, look at which rule would be lost before you cut.

There is no command that normalizes a table. The database does not know that `email` belongs to the customer. You have to say it, and the way to say it is a key. Normalized tables also do not protect from everything. If two programs read the stock at the same moment and both write back one less, a copy [is sold twice](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/04_double_booking_problem.md), in the best-cut table of the world. And speed is sometimes a reason to go back a step, on purpose and with open eyes.

## Questions

<details>
<summary>1. A table <code>deliveries (order_id, postcode, city, delivered_on)</code> has the key <code>order_id</code>. In which form is it, and is it worth cutting?</summary>

If a postcode always belongs to one city, there is an arrow from the postcode to the city, and the postcode is not a key. So the table is in 2NF, since a key of one column has no parts, but not in 3NF. The clean cut would be a table of postcodes. Ask the owner first, though. In many countries one postcode covers several places, and then the arrow is simply wrong. And even where it holds, the address on a delivery is what was printed on the parcel. If a town changes its name later, the old delivery should perhaps not change with it.

</details>

<details>
<summary>2. You find an old table <code>sales</code> in which customer 1 has two addresses. You run <code>INSERT INTO people SELECT DISTINCT customer_id, name, email FROM sales</code>. What happens, and what would you do?</summary>

`DISTINCT` keeps both rows, because they differ, and the second one violates the primary key. The whole statement fails. This is good, for there is a question here that a query cannot answer: which address is right? Usually the one of the latest order, which you can select with a [window function](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/11_window_functions.md). Write down the rows that you have decided against, so that somebody can check them.

</details>

<details>
<summary>3. Carol's cut into <code>placed</code> and <code>bought</code> gave three surplus rows. How many would it be for a customer with 10 orders of 2 different books each?</summary>

The customer has 10 orders and 20 purchases (if no two are alike), and the join combines all of them: $10\cdot20=200$ rows. Of these 20 are real, and 180 never happened. The number of false rows grows with the square of the number of orders, while the number of true ones only grows in step with it. That is why such a mistake passes with test data and is noticed only when a report shows ten times the sales.

</details>
