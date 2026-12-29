# Primary Keys, Other Keys, and What They Cost

A customer calls the bookshop because her address has changed, and says that her name is Sara Lopez. In a shop with 50,000 customers that is not enough, there are 37 of them. Two things single out one customer: the e-mail address, and the number that the shop has given her.

One of the two has to become the **primary key**, the one by which all other tables refer to the customer. The choice is made in a minute, before the first order. A million orders later it can hardly be taken back. This note explains the kinds of keys and then weighs the choice, in bytes and in rewritten rows.

## What is a key?

<!-- run: postgres big -->
```sql
SELECT count(*) AS customers, count(DISTINCT name) AS names, count(DISTINCT email) AS emails,
       count(DISTINCT customer_id) AS numbers
FROM customers;
SELECT name, count(*) FROM customers GROUP BY name ORDER BY count(*) DESC, name LIMIT 3;
```
```text
 customers | names | emails | numbers
-----------+-------+--------+---------
     50000 |  2503 |  50000 |   50000
(1 row)

    name     | count
-------------+-------
 Sara Lopez  |    37
 Elena Klein |    35
 Jan Fischer |    35
(3 rows)
```

A set of columns whose values together never occur twice is called a **superkey**. The number alone is one, and so is the number together with the name, although the name adds nothing. If no column can be left out, it is a **candidate key**. The customers have two of them, `customer_id` and `email`. One is chosen as the primary key, and the other is then called an **alternate key**.

A key is a promise about all future rows and not an observation about the present ones. If the shop had only the three customers Alice, Bob and Carol, the names would be different as well, but nobody would promise that this stays so. Only the shop knows which promises hold. The database can enforce them, once it has been told:

```sql
INSERT INTO customers VALUES (50001, 'Bob', 'bob@example.org');
INSERT INTO customers VALUES (50002, 'Bob', 'bob@example.com');
INSERT INTO customers VALUES (50001, 'Dave', 'dave@example.com');
```
```text
INSERT 0 1
ERROR:  duplicate key value violates unique constraint "customers_email_key"
DETAIL:  Key (email)=(bob@example.com) already exists.
ERROR:  duplicate key value violates unique constraint "customers_pkey"
DETAIL:  Key (customer_id)=(50001) already exists.
```

A second Bob is welcome. An address or a number that is already taken is not.

A key can have several columns and is then called **composite**. In `order_items` it is `(order_id, line_number)`. Every order has a line 1, and an order can have several lines, but line 1 of order 101 exists once.

![The tables customers, orders and order_items with a few rows, the kinds of keys in colors: the primary key of each table, the alternate key email, the foreign keys customer_id and order_id with arrows to the columns they refer to](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/05_storage_and_indexing/03_primary_key_vs_secondary_key_kinds.svg)

## The empty value

A primary key may not be `NULL`, since nobody could refer to such a row. A column that is only `UNIQUE` may be empty, and then a surprise follows. `NULL` means *unknown*, two unknown values do not count as equal, and so the column accepts any number of them:

```sql
CREATE TABLE members (
    member_id INTEGER PRIMARY KEY,
    card      VARCHAR(10) UNIQUE,
    locker    INTEGER UNIQUE NULLS NOT DISTINCT
);
INSERT INTO members VALUES (1, NULL, 7), (2, NULL, 8), (3, NULL, NULL);
INSERT INTO members VALUES (4, 'A-17', NULL);
```
```text
CREATE TABLE
INSERT 0 3
ERROR:  duplicate key value violates unique constraint "members_locker_key"
DETAIL:  Key (locker)=(null) already exists.
```

Three members without a card are no problem. For the locker the rule was changed with `NULLS NOT DISTINCT`, and the second empty value is refused. If a column is meant as a key, it should be declared `NOT NULL` too, as `email` is in the shop.

SQLite has an old fault here, which is kept because existing programs might rely on it. As its [documentation](https://www.sqlite.org/lang_createtable.html#the_primary_key) admits, a primary key may contain `NULL` there, unless the column is an `INTEGER PRIMARY KEY` or has its own `NOT NULL`, or the table is `STRICT` or `WITHOUT ROWID`:

<!-- run: sqlite -->
```sql
CREATE TABLE vouchers (code TEXT PRIMARY KEY, cents INTEGER);
INSERT INTO vouchers VALUES (NULL, 1000), (NULL, 2000);
SELECT count(*) AS vouchers_without_code FROM vouchers WHERE code IS NULL;
CREATE TABLE strict_vouchers (code TEXT PRIMARY KEY, cents INTEGER) STRICT;
INSERT INTO strict_vouchers VALUES (NULL, 1000);
```
```text
╭───────────────────────╮
│ vouchers_without_code │
╞═══════════════════════╡
│                     2 │
╰───────────────────────╯
Error: NOT NULL constraint failed: strict_vouchers.code
```

## The key that points somewhere else

A **foreign key** is a column that contains keys of another table. `orders.customer_id` says who has ordered, and because it was declared with `REFERENCES customers (customer_id)`, the database checks it from both sides:

<!-- run: postgres big -->
```sql
INSERT INTO orders VALUES (1000001, 60000, '2025-12-31', 'open');
DELETE FROM customers WHERE customer_id = 1;
```
```text
ERROR:  insert or update on table "orders" violates foreign key constraint "orders_customer_id_fkey"
DETAIL:  Key (customer_id)=(60000) is not present in table "customers".
ERROR:  update or delete on table "customers" violates foreign key constraint "orders_customer_id_fkey" on table "orders"
DETAIL:  Key (customer_id)=(1) is still referenced from table "orders".
```

There is no customer 60000, so nobody can have ordered under this number. And Alice cannot be deleted as long as she has orders. The target need not be the primary key. Any column that is declared unique will do, so `orders` could just as well refer to the e-mail address. (In SQLite nothing of this is checked until `PRAGMA foreign_keys = ON` has been said, in every connection anew.)

## Which keys come with an index?

To reject a second `bob@example.com` the database has to look for the first one, and reading 50,000 customers each time would be too slow. That is why every primary key and every `UNIQUE` gets an index. What about the foreign keys?

```sql
SELECT tablename, indexname, pg_size_pretty(pg_relation_size(indexname::regclass)) AS size
FROM pg_indexes WHERE schemaname = 'public' AND tablename <> 'members' ORDER BY tablename, indexname;
```
```text
  tablename  |      indexname      |  size
-------------+---------------------+---------
 customers   | customers_email_key | 3056 kB
 customers   | customers_pkey      | 1112 kB
 order_items | order_items_pkey    | 39 MB
 orders      | orders_pkey         | 21 MB
 products    | products_pkey       | 32 kB
(5 rows)
```

There is nothing for `orders.customer_id`. PostgreSQL has an index on the side that is referred to, the number of the customer, and none on the side that refers. A new order does not suffer, because it only has to look up its customer. The gap shows when a customer is deleted. Number 38 has registered and never ordered anything, and wants to be forgotten:

<!-- run: postgres big varies: /time=[\d.]+/ -->
```sql
BEGIN;
EXPLAIN (ANALYZE, COSTS OFF, SUMMARY OFF, BUFFERS OFF) DELETE FROM customers WHERE customer_id = 38;
ROLLBACK;
CREATE INDEX orders_customer ON orders (customer_id);
BEGIN;
EXPLAIN (ANALYZE, COSTS OFF, SUMMARY OFF, BUFFERS OFF) DELETE FROM customers WHERE customer_id = 38;
ROLLBACK;
```
```text
BEGIN
                                           QUERY PLAN
-------------------------------------------------------------------------------------------------
 Delete on customers (actual time=0.020..0.020 rows=0.00 loops=1)
   ->  Index Scan using customers_pkey on customers (actual time=0.012..0.013 rows=1.00 loops=1)
         Index Cond: (customer_id = 38)
         Index Searches: 1
 Trigger for constraint orders_customer_id_fkey: time=82.725 calls=1
(5 rows)

ROLLBACK
CREATE INDEX
BEGIN
                                           QUERY PLAN
-------------------------------------------------------------------------------------------------
 Delete on customers (actual time=0.030..0.030 rows=0.00 loops=1)
   ->  Index Scan using customers_pkey on customers (actual time=0.017..0.018 rows=1.00 loops=1)
         Index Cond: (customer_id = 38)
         Index Searches: 1
 Trigger for constraint orders_customer_id_fkey: time=0.372 calls=1
(5 rows)

ROLLBACK
```

The last line of the plan is the check of the foreign key. To make sure that no order points to customer 38, PostgreSQL has read all one million orders, for a single row. With an index the same check is over in a fraction of a millisecond. About 2,000 customers of the shop have never ordered. Deleting them all takes minutes without the index, and less than a second with it.

MySQL does not leave the decision to you. It [creates an index](https://dev.mysql.com/doc/refman/9.7/en/create-table-foreign-keys.html) on the columns of a foreign key if there is none that fits.

An index like `orders_customer` is called a **secondary index**. It is a way to the rows besides the primary key, and nothing is promised about its values, because a customer may have many orders. The expression *secondary key* is best avoided. Some books mean such an index by it, others an alternate key, and these are different things. A key is a rule about the data. An index is a structure that makes searching fast. How queries use it is the subject of the note on [indexes](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/05_indexing.md).

## What the choice costs in space

Now to the weighing. Whatever the customers have as primary key is written into every order, and once more into the index on that column. We build the table `orders` four times, and each time it refers to the customer in another way: by a number of 4 bytes, by a `bigint` of 8 bytes, by a UUID of 16 bytes and by the e-mail address, which has 28 letters on average.

<!-- run: postgres big -->
```sql
CREATE TABLE keys AS
SELECT customer_id AS number, customer_id::bigint AS big_number, md5(email)::uuid AS uuid, email FROM customers;

CREATE TABLE by_number AS SELECT order_id, number AS customer, order_date, status
FROM orders JOIN keys ON number = customer_id ORDER BY order_id;
CREATE TABLE by_big_number AS SELECT order_id, big_number AS customer, order_date, status
FROM orders JOIN keys ON number = customer_id ORDER BY order_id;
CREATE TABLE by_uuid AS SELECT order_id, uuid AS customer, order_date, status
FROM orders JOIN keys ON number = customer_id ORDER BY order_id;
CREATE TABLE by_email AS SELECT order_id, email AS customer, order_date, status
FROM orders JOIN keys ON number = customer_id ORDER BY order_id;

CREATE INDEX number_index ON by_number (customer);
CREATE INDEX big_number_index ON by_big_number (customer);
CREATE INDEX uuid_index ON by_uuid (customer);
CREATE INDEX email_index ON by_email (customer);

SELECT key, pg_relation_size('by_' || key) AS table_bytes, pg_relation_size(key || '_index') AS index_bytes
FROM unnest(ARRAY['number', 'big_number', 'uuid', 'email']) AS key;
```
```text
SELECT 50001
SELECT 1000000
SELECT 1000000
SELECT 1000000
SELECT 1000000
CREATE INDEX
CREATE INDEX
CREATE INDEX
CREATE INDEX
    key     | table_bytes | index_bytes
------------+-------------+-------------
 number     |    52428800 |     7962624
 big_number |    60293120 |     7962624
 uuid       |    68681728 |     8437760
 email      |    81788928 |     9347072
(4 rows)
```

Since there are a million orders, the megabytes are also the bytes per order. The table grows from 52 to 82, by roughly the additional length of the key, because every row is rounded up to a multiple of 8. The index hardly grows at all, which is a peculiarity of PostgreSQL. It writes each customer once, followed by the list of [all orders with that customer](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/06_btree_internals_and_page_splits.md).

InnoDB, the storage engine of MySQL, has no such lists. The same four tables, built with [these statements](https://github.com/djeada/Databases-Notes/blob/main/examples/05_storage_and_indexing/03_primary_key_vs_secondary_key.mysql.sql) from the first 250,000 orders, are enough to see it:

<!-- run: mysql big -->
```sql
SELECT table_name, data_length AS table_bytes, index_length AS index_bytes
FROM information_schema.tables WHERE table_name LIKE 'by\_%' ORDER BY data_length;
```
```text
+---------------+-------------+-------------+
| TABLE_NAME    | table_bytes | index_bytes |
+---------------+-------------+-------------+
| by_number     |    11026432 |     5783552 |
| by_big_number |    12075008 |     8929280 |
| by_uuid       |    14172160 |     9977856 |
| by_email      |    18366464 |    18432000 |
+---------------+-------------+-------------+
4 rows in set
```

![Bytes per order for the table and the index on the customer, with four kinds of keys, in PostgreSQL and MySQL: the e-mail address costs half as much again as the number in PostgreSQL and more than twice as much in MySQL](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/05_storage_and_indexing/03_primary_key_vs_secondary_key_cost.svg)

The key is repeated for each order. The index on the e-mail address is as large as the table, and altogether an order takes 147 bytes instead of 67. If the address were the primary key of `customers` itself, it would also stand in every secondary index of that table, for a reason explained in the note on [clustered tables](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/09_clustered_indexes_heap_tables_and_row_locality.md).

## What the choice costs when the key changes

A few megabytes would be no reason to give up a key that everybody understands. The better reason is that people change their e-mail address. If the address is only a column of `customers`, one row changes. If all orders refer to it, they have to follow. SQL has a rule for that, `ON UPDATE CASCADE`, which does the work without being asked. How much work is it? Alice has 7 orders. The best customer of the shop, number 47461, has 4,493 of them, and it is he who gets a new address:

<!-- run: postgres big varies: /\d+ [kM]B/ -->
```sql
ALTER TABLE keys ADD PRIMARY KEY (email);
ALTER TABLE by_email ADD FOREIGN KEY (customer) REFERENCES keys (email) ON UPDATE CASCADE;

VACUUM ANALYZE customers, keys, by_email;

SELECT number, count(*) AS orders, count(DISTINCT (by_email.ctid::text::point)[0]) AS pages
FROM by_email JOIN keys ON email = customer WHERE number IN (1, 47461) GROUP BY number ORDER BY number;

CHECKPOINT;
SELECT pg_current_wal_insert_lsn() AS start \gset
UPDATE customers SET email = 'new@example.org' WHERE customer_id = 47461;
SELECT pg_size_pretty(pg_wal_lsn_diff(pg_current_wal_insert_lsn(), :'start')) AS log_if_number_is_key;

CHECKPOINT;
SELECT pg_current_wal_insert_lsn() AS start \gset
UPDATE keys SET email = 'new@example.org' WHERE number = 47461;
SELECT pg_size_pretty(pg_wal_lsn_diff(pg_current_wal_insert_lsn(), :'start')) AS log_if_email_is_key;
```
```text
ALTER TABLE
ALTER TABLE
VACUUM
 number | orders | pages
--------+--------+-------
      1 |      7 |     7
  47461 |   4493 |  3638
(2 rows)

CHECKPOINT
UPDATE 1
 log_if_number_is_key
----------------------
 46 kB
(1 row)

CHECKPOINT
UPDATE 1
 log_if_email_is_key
---------------------
 37 MB
(1 row)
```

`UPDATE 1` stands there both times, but the second one has rewritten 4,493 orders as well, on 3,638 pages, more than a third of the table. The log, in which the database notes every change before it counts as done, grew by 37 MB instead of 46 kB. (This is close to the worst case, since right after a checkpoint PostgreSQL copies every page that it touches into the log as a whole.) Until the transaction ends, all these orders are locked too. And this is only the work inside one database. The old address also stands in last month's export, in the files of the accountant and in the links of old mails, and no `CASCADE` reaches them.

So the rule for a primary key is that it should be unique, never empty, short, and never have a reason to change. A key with a meaning in the real world, such as an e-mail address, a phone number or a tax number, is called a **natural key**. It may change, it may have been typed wrongly, and it may belong to somebody else tomorrow. A **surrogate key** is a number that the shop invents. It says nothing, and that is its merit, because what says nothing need not be corrected.

The natural key does not disappear. `email` keeps its `UNIQUE` and `NOT NULL`. If you invent a number and forget the alternate key, you get two customers with the same address, 50001 and 50002, and each of them is perfectly unique.

It would be wrong to add a number to every table by reflex, however. `order_items` has a good key in `(order_id, line_number)`, which is made of other keys and never changes. An additional `item_id` would need its own index of 39 MB, and the pair would still have to be unique.

## Which number?

The type `integer` ends at 2,147,483,647. For customers that is enough forever. A table that gets 100 rows per second reaches the end after

$$
\frac{2{,}147{,}483{,}647}{100\cdot86{,}400}\approx249\ \text{days} ,
$$

and from then on every `INSERT` fails. A `bigint` lasts more than four billion times as long and costs 8 MB per million orders in the table above. For anything that grows with the business it is the better choice from the beginning, because later the table and all that refer to it have to be rewritten.

The database hands out the numbers itself. PostgreSQL does so with `GENERATED ALWAYS AS IDENTITY`, MySQL with `AUTO_INCREMENT`, and in SQLite an `INTEGER PRIMARY KEY` is enough. Nobody should expect such numbers to be without gaps, or without repetition:

<!-- run: postgres big -->
```sql
CREATE TABLE coupons (
    coupon_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code      VARCHAR(20) NOT NULL UNIQUE
);
INSERT INTO coupons (code) VALUES ('SPRING') RETURNING coupon_id;
INSERT INTO coupons (code) VALUES ('SPRING') RETURNING coupon_id;
INSERT INTO coupons (code) VALUES ('SUMMER') RETURNING coupon_id;
```
```text
CREATE TABLE
 coupon_id
-----------
         1
(1 row)

INSERT 0 1
ERROR:  duplicate key value violates unique constraint "coupons_code_key"
DETAIL:  Key (code)=(SPRING) already exists.
 coupon_id
-----------
         3
(1 row)

INSERT 0 1
```

The failed attempt has used up number 2. PostgreSQL does [not take a number back](https://www.postgresql.org/docs/18/functions-sequence.html), because other transactions would have to wait until it is certain whether the number is needed. SQLite does the opposite. It takes the largest number in the table and adds one, and if the last row has been deleted, its number is given out again:

<!-- run: sqlite -->
```sql
CREATE TABLE coupons (coupon_id INTEGER PRIMARY KEY, code TEXT);
CREATE TABLE lasting_coupons (coupon_id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT);
INSERT INTO coupons (code) VALUES ('SPRING'), ('SUMMER');
INSERT INTO lasting_coupons (code) VALUES ('SPRING'), ('SUMMER');
DELETE FROM coupons WHERE code = 'SUMMER';
DELETE FROM lasting_coupons WHERE code = 'SUMMER';
INSERT INTO coupons (code) VALUES ('AUTUMN') RETURNING coupon_id;
INSERT INTO lasting_coupons (code) VALUES ('AUTUMN') RETURNING coupon_id AS lasting_coupon_id;
```
```text
╭───────────╮
│ coupon_id │
╞═══════════╡
│         2 │
╰───────────╯
╭───────────────────╮
│ lasting_coupon_id │
╞═══════════════════╡
│                 3 │
╰───────────────────╯
```

If number 2 is printed on a coupon that is already in somebody's pocket, that matters. The word `AUTOINCREMENT` prevents it, at the price of [a little extra work](https://www.sqlite.org/autoinc.html) for each new row.

A number that counts upward also tells everybody who sees it how business is going. Whoever orders on two Mondays and gets the numbers 812,400 and 818,900 knows how many orders came in between. A UUID gives nothing of that kind away, and it can be made on any machine without asking the database. The price is the 16 bytes seen above, and with the random kind also a badly filled index, which the note on [B-trees](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/06_btree_internals_and_page_splits.md) measures. A frequent compromise is a `bigint` as the primary key and a UUID as an alternate key, which is the only one that the outside world gets to see. The orders then carry 8 bytes, and only one table has to store the UUID.

## Questions

<details>
<summary>1. Which candidate keys does <code>order_items</code> have? Would <code>(order_id, product_id)</code> be one?</summary>

Certainly `(order_id, line_number)`. Whether `(order_id, product_id)` is a key depends on a rule of the shop. If the same book may stand on two lines of an order, for example once at the normal price and once with a discount, it is not. If the shop always adds up equal products, it is one, and it should be declared with `UNIQUE (order_id, product_id)`. Looking at the present data can only disprove a key and never prove it.

</details>

<details>
<summary>2. A customer who has changed her address wants to use her old one for a second account a year later, and somebody else has taken it in the meantime. What does that mean for the two designs?</summary>

With the number as the key nothing special happens. The address belongs to one row at a time, `UNIQUE` refuses the second account, and all old orders still point to the right person. With the address as the key it depends on whether every place was really changed at the time. A copy outside the database that still has the old address now points to a stranger. A key that is given to somebody else is worse than one that is lost, because nothing reports an error.

</details>

<details>
<summary>3. In the experiment with customer 38, would an index on <code>orders (order_date, customer_id)</code> have helped?</summary>

Hardly. The check asks for all orders of one customer. In this index the entries are sorted by date first, and the orders of a customer are scattered over the whole of it. The column of the foreign key has to come first. An index on `(customer_id, order_date)` would do, and it would serve the page *my orders* at the same time, so that a separate index on `customer_id` alone is not needed.

</details>

<details>
<summary>4. A country has a two-letter code such as <code>PL</code> or <code>FR</code>. Would you give the table <code>countries</code> a number as its primary key?</summary>

Here the natural key is good. The code takes three bytes in PostgreSQL, one less than an `integer`, it is maintained by a standard, and it changes very rarely. And whoever reads an order with the country `PL` need not look anything up, which often saves a join. The arguments against natural keys are arguments against long ones, changing ones and ones that belong to people. They do not hold for all.

</details>
