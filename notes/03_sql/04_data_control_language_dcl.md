# DCL: Who May Do What

Emil keeps the books of the bookshop, two afternoons a week. He needs the orders and the amounts. He does not need the customers' email addresses, and he must not change anything, not even by accident. So far everybody in the shop uses the same login, `shop`. It owns all tables, and whoever has its password can delete them.

You could write Emil a note with the things that he should not do. It is safer to give him a login that *cannot* do them. Then a forgotten [`WHERE`](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/03_data_manipulation_language_dml.md) on a Friday afternoon ends with an error message and not with a day's work for somebody else. Two statements are enough for this, `GRANT` and `REVOKE`, and together they are called the **data control language**, DCL. This note uses PostgreSQL. At the end you will find what is different in MySQL, and why SQLite has nothing of the kind.

## A login that can do nothing

PostgreSQL calls users **roles**, for a reason that we shall see soon. A new one may knock at the door, but all rooms are locked:

<!-- run: postgres -->
```sql
CREATE ROLE emil LOGIN;
```

```console
$ psql -U emil -c "SELECT count(*) FROM orders"
ERROR:  permission denied for table orders
```

Two questions have been answered here. "Is this Emil?" is **authentication**. On our practice server everybody who works on the same computer is believed. On a real one Emil needs a password, which he sets with `\password` in `psql`, and the server's configuration says from where he may connect. "May Emil do this?" is **authorization**, and that is the subject of this note. The error message shows that the second question is separate: he came in, and still he may not read.

In the examples that follow, SQL without a prompt is what the owner of the shop types. The lines with `psql -U emil` are Emil's.

## Exactly this, and nothing else

A grant names an action, a table and a role:

```sql
GRANT SELECT ON orders, order_items TO emil;
GRANT SELECT (customer_id, name) ON customers TO emil;
```

```console
$ psql -U emil -c "SELECT order_id, sum(quantity * unit_price_cents) AS cents FROM order_items GROUP BY order_id ORDER BY order_id"
 order_id | cents
----------+-------
      101 |  5500
      102 |  1500
      103 |  5000
(3 rows)
$ psql -U emil -c "UPDATE orders SET status = 'completed'"
ERROR:  permission denied for table orders
$ psql -U emil -c "SELECT name FROM customers WHERE customer_id = 1"
 name
-------
 Alice
(1 row)
$ psql -U emil -c "SELECT * FROM customers"
ERROR:  permission denied for table customers
```

He can add up the orders and change none of them. Of the customers he sees two columns. The star stands for all columns, including `email`, so it is refused as a whole. The message does not say which column was the problem, so remember this case when a query fails that "worked yesterday": perhaps the table has got a new column since then.

The most common actions are `SELECT`, `INSERT`, `UPDATE`, `DELETE` and, for functions, `EXECUTE`. Everything that has not been granted is forbidden.

## A right that is not enough

On Saturdays Emil counts the books on the shelf and corrects the stock. So he may change this one column:

```sql
GRANT UPDATE (stock) ON products TO emil;
```

```console
$ psql -U emil -c "UPDATE products SET stock = 9 WHERE product_id = 10"
ERROR:  permission denied for table products
$ psql -U emil -c "BEGIN; UPDATE products SET stock = 9; ROLLBACK"
BEGIN
UPDATE 3
ROLLBACK
```

The careful statement for one book is refused, and the one that ruins all three books is allowed. It looks absurd, but it follows from the rules. `WHERE product_id = 10` has to *read* a column, and reading is a right of its own. The second statement reads nothing. `stock = stock - 1` would be refused too, because it reads the old stock. Whoever may change rows must usually be able to read them:

```sql
GRANT SELECT ON products TO emil;
```

A similar surprise comes with numbers that are counted up. A column of the older type `SERIAL` takes its numbers from a separate object, a sequence, and `INSERT` on the table does not include the right to use it. The answer is then `permission denied for sequence`. With `GENERATED ALWAYS AS IDENTITY`, as in the [note on DDL](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/02_data_definition_language_ddl.md), no extra right is needed.

## Rights for a job, not for a person

Next year somebody else will do the books, and then all these grants have to be found and repeated. It is better to give them to the job. In PostgreSQL a job is a role like a user, only without `LOGIN`, and a role can be granted to another role. Hence the common name.

```sql
CREATE ROLE accounting;
GRANT SELECT ON orders, order_items, products TO accounting;
GRANT accounting TO emil;
```

Emil is now a member of `accounting` and has all rights of this role in addition to his own. His successor will need a single line.

## The right that would not go away

Emil's own right to read the orders is no longer needed, and the owner tidies up. Some months later he moves to the sales counter, leaves accounting, and should not see the orders any more:

```sql
REVOKE SELECT ON orders FROM emil;
SELECT has_table_privilege('emil', 'orders', 'SELECT') AS may_read;
REVOKE accounting FROM emil;
SELECT has_table_privilege('emil', 'orders', 'SELECT') AS may_read;
```
```text
REVOKE
 may_read
----------
 t
(1 row)

REVOKE ROLE
 may_read
----------
 f
(1 row)
```

After the first `REVOKE` he can still read, because the right also came through `accounting`. After the second he cannot. Then a colleague writes a small web page for the opening hours and the state of an order. She gets a "permission denied", looks for help on the internet, and finds a line that makes the message go away:

```sql
GRANT SELECT ON orders TO PUBLIC;
REVOKE SELECT ON orders FROM emil;
SELECT has_table_privilege('emil', 'orders', 'SELECT') AS may_read;
```
```text
GRANT
REVOKE
 may_read
----------
 t
(1 row)
```

`PUBLIC` is everybody, including roles that will be created next year. The `REVOKE` for Emil reports success and changes nothing.

![Three ways from Emil to the table orders: a grant to himself, one through the role accounting, one through PUBLIC. A table shows after each statement which of them are open and whether Emil may read](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/03_sql/04_data_control_language_dcl_paths.svg)

A `REVOKE` takes back one grant. It does not forbid anything, and there is no statement in PostgreSQL that does. A right exists as long as one way to it is open. So never check a revoke by its answer. Ask for the effect with `has_table_privilege`, or try it with the login in question, and look at the list of grants:

```sql
\dp orders
```
```text
                              Access privileges
 Schema |  Name  | Type  | Access privileges  | Column privileges | Policies
--------+--------+-------+--------------------+-------------------+----------
 public | orders | table | shop=arwdDxtm/shop+|                   |
        |        |       | accounting=r/shop +|                   |
        |        |       | =r/shop            |                   |
(1 row)
```

Each line reads "who = what / given by whom". The letters are `r` for read, `a` for append, that is `INSERT`, `w` for write, that is `UPDATE`, `d` for `DELETE` and [some more](https://www.postgresql.org/docs/18/ddl-priv.html). The line that begins with `=` has no name in front: it is `PUBLIC`.

```sql
REVOKE SELECT ON orders FROM PUBLIC;
```

## The table of next week

The owner makes a table for vouchers. May the accounting role read it?

```sql
CREATE TABLE vouchers (code TEXT PRIMARY KEY, cents INTEGER NOT NULL);
SELECT has_table_privilege('accounting', 'vouchers', 'SELECT') AS may_read;
```
```text
CREATE TABLE
 may_read
----------
 f
(1 row)
```

No. A grant is for the tables that exist at that moment. That is also true for the convenient `GRANT SELECT ON ALL TABLES IN SCHEMA public`, whose "all" means all of today. For the future there is a second statement:

```sql
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO accounting;
CREATE TABLE refunds (order_id INTEGER REFERENCES orders (order_id), cents INTEGER NOT NULL);
SELECT has_table_privilege('accounting', 'vouchers', 'SELECT') AS vouchers,
       has_table_privilege('accounting', 'refunds', 'SELECT') AS refunds;
```
```text
ALTER DEFAULT PRIVILEGES
CREATE TABLE
 vouchers | refunds
----------+---------
 f        | t
(1 row)
```

It holds for tables that come later and leaves the old ones alone. There is one more condition, which is easily overlooked: it applies only to tables that are created *by the role that has given the order*. If a deployment script creates its tables with another login, that login needs its own default.

Is it a good idea at all? Think of the opposite case. A table with salaries is created next month, and accounting can read it from its first second without anybody having decided so. For a role that only reads the public catalogue the default is convenient. For everything else it is safer to write the grants next to the `CREATE TABLE`.

## The owner has no limits

Whoever creates a table owns it, and the owner may read, change and drop it without any grant. A superuser is not checked at all. So the most useful grant in a shop is often a missing one: the web program must not log in as the owner. It needs a role of its own, which can do what a checkout does.

```sql
CREATE ROLE web LOGIN;
GRANT SELECT ON customers, products TO web;
GRANT UPDATE (stock) ON products TO web;
GRANT SELECT, INSERT ON orders, order_items TO web;
```

```console
$ psql -U web -c "UPDATE products SET stock = stock - 1 WHERE product_id = 10 AND stock >= 1"
UPDATE 1
$ psql -U web -c "UPDATE products SET price_cents = 1 WHERE product_id = 10"
ERROR:  permission denied for table products
$ psql -U web -c "DROP TABLE orders"
ERROR:  must be owner of table orders
```

If an attacker finds a hole in the web program, this list is what he can do. It is much shorter than what `shop` can do. Three logins are a good start: the owner, used only for changes to the tables, one for the program, and one for reports. How to plan such roles for a whole company, with the people who come and go, is the subject of the note on [identity and access control](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/08_identity_authentication_and_access_control.md).

A [view](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/06_joins_subqueries_and_views.md) lets somebody see a result without seeing the tables, because it reads them with the rights of *its* owner:

```sql
CREATE VIEW sales_per_book AS
SELECT product_id, sum(quantity) AS copies FROM order_items GROUP BY product_id;
GRANT SELECT ON sales_per_book TO emil;
REVOKE SELECT ON order_items FROM emil;
```

```console
$ psql -U emil -c "SELECT * FROM sales_per_book ORDER BY product_id"
 product_id | copies
------------+--------
         10 |      3
         20 |      3
(2 rows)
$ psql -U emil -c "SELECT * FROM order_items"
ERROR:  permission denied for table order_items
```

He gets the sums and not the single orders. This is useful when you want it, and a hole when you do not think of it: anybody who may read the view sees what is in it, whatever the tables say. With `WITH (security_invoker = true)` the view uses the rights of the person who asks.

## What a table grant cannot say

The role `web` may read `orders`, all of them, since the program serves all customers. Whether Alice may see order 103, which is Bob's, is a question about a row, and no `GRANT SELECT` answers it. The program has to add the condition `customer_id = 1`, and this 1 must come from Alice's login, never from the address of the page, where she could type a 2. PostgreSQL can also check this itself with policies for rows, which are part of the note on [access control](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/08_identity_authentication_and_access_control.md).

A grant also says nothing about what happens to the data afterwards. If Emil may read the customers, he may also copy them.

## MySQL and SQLite

In MySQL an account has two parts, a name and the place from which it connects, so `emil@localhost` and `emil@'%'` are two accounts with separate rights. Grants can be given for a whole database at once. Then somebody wants an exception:

<!-- run: mysql -->
```sql
CREATE USER emil@localhost;
GRANT SELECT ON shop.* TO emil@localhost;
REVOKE SELECT ON shop.customers FROM emil@localhost;
SHOW GRANTS FOR emil@localhost;
```
```text
Query OK, 0 rows affected

Query OK, 0 rows affected

ERROR 1147 (42000): There is no such grant defined for user 'emil' on host 'localhost' on table 'customers'

+------------------------------------------------+
| Grants for emil@localhost                      |
+------------------------------------------------+
| GRANT USAGE ON *.* TO `emil`@`localhost`       |
| GRANT SELECT ON `shop`.* TO `emil`@`localhost` |
+------------------------------------------------+
2 rows in set
```

"All tables of `shop`" is one grant, and nothing can be cut out of it. MySQL at least says so, where PostgreSQL would have reported a silent success. The cure is the same in both: grant the tables that are needed one by one.

SQLite has no roles and no `GRANT`:

<!-- run: sqlite -->
```sql
GRANT SELECT ON orders TO emil;
```
```text
Parse error: near "GRANT": syntax error
  GRANT SELECT ON orders TO emil;
  ^--- error here
```

The database is a file, and whoever can read the file can read everything in it. The rights of the operating system decide.

## Questions

<details>
<summary>1. Emil leaves, and <code>DROP ROLE emil</code> answers that the role "cannot be dropped because some objects depend on it". What are these objects, and what do you do?</summary>

They are the grants to him, and tables if he has created any. `REASSIGN OWNED BY emil TO shop` hands his tables over, `DROP OWNED BY emil` then removes his remaining rights, and after that the role can go. The order matters: `DROP OWNED` alone would also drop the tables that belong to him. If all his rights had come through `accounting`, there would be nothing to clean up.

</details>

<details>
<summary>2. A role has <code>INSERT</code> on a table but not <code>SELECT</code>. Is that ever useful?</summary>

Yes, for everything that is only written down, such as a log of price changes or the messages of a contact form. The program can add entries and cannot read what others have written, nor change it afterwards. Note that `INSERT ... RETURNING` needs the right to read as well, and so does `ON CONFLICT DO UPDATE`, which looks at the existing row.

</details>

<details>
<summary>3. <code>GRANT SELECT ON orders TO emil WITH GRANT OPTION</code> allows Emil to pass the right on. He gives it to Fatima. What should happen to her right when his is revoked?</summary>

PostgreSQL refuses the plain `REVOKE` and says that dependent privileges exist. With `CASCADE` it takes both away. Neither is pleasant, because the owner may not even know Fatima. If only the owner hands out rights, and only to roles for jobs, the question does not arise.

</details>

<details>
<summary>4. The web program fails with "permission denied for table reviews", one minute after a new version has gone live. The new table was created by the script of the new version. What are two ways to prevent this next time?</summary>

Write the `GRANT` into the same script, directly after `CREATE TABLE`, so that the table and its rights arrive together. Or let the owner set `ALTER DEFAULT PRIVILEGES` once, and make sure that the script runs with the same role that has set it. And run the tests with the login of the web program, not with the owner's. With the owner's login such a fault can never show up.

</details>
