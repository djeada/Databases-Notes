# Introduction to NoSQL Databases

When Alice opens her order 101, the page of the bookshop needs her name, the date, two titles, two quantities and two prices. In the relational database of the shop these are in four tables:

<!-- run: postgres -->
```sql
SELECT o.order_id, c.name, o.order_date, o.status, p.title, i.quantity, i.unit_price_cents
FROM orders AS o
JOIN customers AS c USING (customer_id)
JOIN order_items AS i USING (order_id)
JOIN products AS p USING (product_id)
WHERE o.order_id = 101;
```
```text
 order_id | name  | order_date |  status   |      title      | quantity | unit_price_cents
----------+-------+------------+-----------+-----------------+----------+------------------
      101 | Alice | 2025-01-10 | completed | Database Basics |        2 |             1500
      101 | Alice | 2025-01-10 | completed | SQL Practice    |        1 |             2500
(2 rows)
```

The database has collected six rows from four places, one order, one customer, two lines and two books, and it does so for every visitor again. The program then puts them together into one thing, the order. Would it not be simpler to store this one thing?

That is the idea from which a large part of the **NoSQL** databases has grown. The name stands for no particular technique. It is a collective name for databases that do not use tables with rows and SQL as their foundation. This page shows with one example what you gain and what you pay, and where to read on.

## The order as one thing

In MongoDB, a document database, the same order looks like this:

<!-- run: mongo -->
```javascript
db.orders.insertOne({
  _id: 101,
  customer: {id: 1, name: "Alice"},
  order_date: ISODate("2025-01-10"),
  status: "completed",
  items: [
    {product_id: 10, title: "Database Basics", quantity: 2, unit_price_cents: 1500},
    {product_id: 20, title: "SQL Practice", quantity: 1, unit_price_cents: 2500}
  ]
}).acknowledged;
db.orders.findOne({_id: 101}).items.map((item) => `${item.quantity} x ${item.title}`);
```
```text
true
[ '2 x Database Basics', '1 x SQL Practice' ]
```

One reading from one place, and the program has everything it needs. And if the order lies on one of a hundred servers, its number is enough to find the right one, because nothing has to be gathered from the others.

![Left: the order page collects six rows from four tables. Right: it reads one document that contains all of them](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/10_nosql_databases/01_nosql_databases_intro_page.svg)

## The price

The document answers *one* question very well, the one for which it was made. The next day somebody in the shop asks how many copies of each book have been sold. In the tables this is just another query, although nobody has thought of it before:

<!-- run: postgres -->
```sql
SELECT p.title, sum(i.quantity) AS copies
FROM order_items AS i
JOIN products AS p USING (product_id)
GROUP BY p.title
ORDER BY copies DESC, p.title;
```
```text
      title      | copies
-----------------+--------
 Database Basics |      3
 SQL Practice    |      3
(2 rows)
```

With documents all orders have to be opened, since the lines lie inside of them. MongoDB can do that in the server. A simpler store, which only knows keys and values, cannot, and there your program has to read everything.

The second part of the price is the copies. The title *SQL Practice* now stands in every order in which it occurs. If the publisher corrects a typing error in it, one row changes in the tables, but in the documents every one of these orders. Sometimes that is an advantage: an invoice should show what was bought at that time. Often it is just work, and if some of the copies are forgotten, the data contradict themselves.

So the choice is about when you decide. Tables are cut by the nature of the data, and the questions may come later. In most NoSQL databases you cut the data by the questions, and these should be known.

## Four families

The databases under this name differ from each other as much as from SQL:

| Family | It stores | Typical question | Read on |
| --- | --- | --- | --- |
| key-value | a value under a key | the cart with this number | [key-value modeling](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/06_key_value_modeling.md) |
| document | nested objects | the order with all its lines | [document modeling](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/05_document_modeling.md) |
| wide-column | sorted rows, divided by a key | the latest page views of this book | [wide-column modeling](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/07_wide_column_modeling.md) |
| graph | nodes and the lines between them | how two customers are connected | [graph modeling](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/08_graph_modeling.md) |

The note on the [types of NoSQL databases](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/02_types_of_nosql_databases.md) puts the same order into all four and compares what they can do with it.

## What does not follow from the name

You will hear that NoSQL databases have no schema, no transactions and no reliable reads, or that only they can grow beyond one server. As general statements these are wrong.

A schema always exists, because the program expects certain fields. The question is only whether the database checks it, and MongoDB can do so [if you ask it to](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/05_document_modeling.md#the-schema-is-still-there). Several of these databases offer [transactions](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/04_crud_in_sql_vs_nosql.md#all-or-nothing). Whether you may read an old value is often a [setting for each request](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/09_consistency_transactions_and_replication.md), and what is impossible when the network fails is impossible for [every distributed database](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/06_cap_theorem.md), with SQL or without. And there are [SQL databases](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/14_distributed_sql.md) that spread over many servers.

So look at the single product and its settings, never at the group.

## You can have some of it without changing

A relational database can hand out the order as one thing too. PostgreSQL builds it from the tables:

```sql
SELECT jsonb_pretty(jsonb_build_object(
  'order_id', o.order_id,
  'customer', c.name,
  'items', (SELECT jsonb_agg(jsonb_build_object('title', p.title, 'quantity', i.quantity) ORDER BY p.title)
            FROM order_items AS i JOIN products AS p USING (product_id)
            WHERE i.order_id = o.order_id)
)) AS "order"
FROM orders AS o JOIN customers AS c USING (customer_id)
WHERE o.order_id = 101;
```
```text
                  order
-----------------------------------------
 {                                      +
     "items": [                         +
         {                              +
             "title": "Database Basics",+
             "quantity": 2              +
         },                             +
         {                              +
             "title": "SQL Practice",   +
             "quantity": 1              +
         }                              +
     ],                                 +
     "customer": "Alice",               +
     "order_id": 101                    +
 }
(1 row)
```

It can also store such objects in a column of the type `jsonb` and index the fields in them. For most applications a relational database is therefore a good beginning. Leave it, or add a second one, when you can name the question that it answers too slowly or the amount of data that it cannot hold, and have measured both. The note on [choosing a database](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/07_choosing_database.md) goes through this decision, and the one on [several databases side by side](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/10_operating_nosql_and_polyglot_persistence.md) shows what a second one costs.

## Questions

<details>
<summary>1. The order as a document contains the name "Alice". What should happen to it when she marries and changes her name?</summary>

That is a question for the shop, not for the database. If the document is meant as an invoice, the old name stays, because it was right on that day. If the page should always show the current name, the document should hold only the number of the customer, or all her orders have to be changed along with her name. With tables you get the current name automatically, and have to store the old one on purpose if you need it.

</details>

<details>
<summary>2. The order page needs six rows from four tables. Is that slow?</summary>

Not by itself. With indexes on the keys each row is found in a few steps, and pages that are used often are in memory already. A join over so few rows usually takes less than a millisecond. The document wins clearly when the parts would lie on different servers, or when a page has to collect hundreds of rows. Measure before you change the database for this reason.

</details>

<details>
<summary>3. A team chooses a document database "because we do not know our data yet". Is that a good reason?</summary>

Only half. New fields can be added without a migration, and that is pleasant in the beginning. But the documents are cut for certain questions, and not knowing the data usually means not knowing the questions. Tables are more forgiving here, since every new question can be asked with a new join.

</details>
