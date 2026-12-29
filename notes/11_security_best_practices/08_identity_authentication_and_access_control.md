# Identity, Authentication, and Access Control

On Monday morning the table with the order lines is gone. The server's log knows who dropped it: the user `shop`. That is the login of the website, of the script that changes the tables, of the nightly backup, of Emil, who keeps the books, and of the administrator. So everybody did it, or nobody.

Three questions are mixed up here, and a safe database answers each of them on its own. Who is knocking? How do we know that it is true? And what may this visitor do? The statements `GRANT` and `REVOKE` are explained in the note on [DCL](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/04_data_control_language_dcl.md). Here we use them to plan the rights for a whole shop. Then we look for the holes in the plan, because some of the rules have exceptions that nobody expects.

## One login for each job

Everything that works on its own gets its own login: the website, the reports, the backup, the changes of the tables. The tables themselves belong to a role that nobody can log in with. So no program that serves customers is the owner of anything:

<!-- run: postgres varies: /4096:\S+/ -->
```sql
CREATE ROLE shop_owner;
SELECT format('ALTER TABLE %I OWNER TO shop_owner', tablename) FROM pg_tables WHERE schemaname = 'public' \gexec
GRANT CREATE ON SCHEMA public TO shop_owner;

CREATE ROLE migrate LOGIN;
GRANT shop_owner TO migrate WITH INHERIT FALSE, SET TRUE;
ALTER ROLE migrate SET role = 'shop_owner';

CREATE ROLE web LOGIN;
GRANT SELECT ON customers, products, orders, order_items TO web;
GRANT INSERT ON customers, orders, order_items TO web;
GRANT UPDATE (stock) ON products TO web;
GRANT UPDATE (status) ON orders TO web;

CREATE ROLE backup LOGIN BYPASSRLS;
GRANT pg_read_all_data TO backup;
```

`migrate` is the login of the script that changes tables. The last of its three lines makes each session begin with `SET ROLE shop_owner`, so that everything it creates belongs to the common owner. `INHERIT FALSE` means that it has the owner's rights only in this role. If the setting is ever lost, the script stops with an error instead of leaving tables behind that belong to the wrong name. `pg_read_all_data` is one of the [roles that PostgreSQL brings along](https://www.postgresql.org/docs/18/predefined-roles.html).

The reports get a schema of their own, a separate room in the same database. In it there are only views that were made for Emil:

```sql
CREATE ROLE reports LOGIN;
CREATE SCHEMA reporting AUTHORIZATION shop_owner;
GRANT USAGE ON SCHEMA reporting TO reports;
ALTER DEFAULT PRIVILEGES FOR ROLE shop_owner IN SCHEMA reporting GRANT SELECT ON TABLES TO reports;
SET ROLE shop_owner;
CREATE VIEW reporting.daily_sales AS
SELECT order_date, count(DISTINCT order_id) AS orders, sum(quantity * unit_price_cents) AS cents
FROM orders JOIN order_items USING (order_id) GROUP BY order_date;
RESET ROLE;
```

A plan like this should not be believed but tried. The program [`who_may.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/11_security_best_practices/who_may.py) logs in with each name, attempts the same nine things and rolls everything back:

```console
$ python -m who_may
                               web      reports  backup   migrate  shop
sell a book                    yes      -        -        yes      yes
read the email addresses       yes      -        yes      yes      yes
read the daily sales           -        yes      yes      yes      yes
read the stock and the prices  yes      -        yes      yes      yes
change a price                 -        -        -        yes      yes
delete an order line           -        -        -        yes      yes
add a column                   -        -        -        yes      yes
drop a table                   -        -        -        yes      yes
read a file of the server      -        -        -        -        yes
```

If the password of the website is stolen, the first column is what the thief can do. It is bad enough, because the addresses of all customers are in it, but no table can disappear and no price can change. `backup` cannot write anything, and yet its password is worth as much as the whole database. The last column is the administrator, a **superuser**, for whom no right is checked at all. The last line shows that this power does not end at the database. A superuser can read the server's files and start programs there, so no application should ever log in as one.

## Is it really the website?

Which proof the server asks for is written in the file `pg_hba.conf`. Each line says: for this kind of connection, this database, this user and this address, use this method. The server takes the *first* line that fits and does not look any further. Here is the file of our server after some work on it, with one line too many:

```console
$ cat > $PGDATA/pg_hba.conf <<END
> local  all   all                   trust
> host   shop  all      127.0.0.1/32  trust
> host   shop  web      127.0.0.1/32  scram-sha-256
> END
$ psql -q -c "ALTER ROLE web PASSWORD 'J4tq-Zw8n-Rk2v'"; pg_ctl reload --silent
$ psql "host=127.0.0.1 user=web password=wrong" -c "SELECT current_user"
 current_user
--------------
 web
(1 row)
```

The password is wrong, and the door is open. `trust` means that the server believes whatever name it is told. Somebody has added the second line to try something, and since then the stricter one below it is never reached. We remove it. (The first line is for users on the same computer, and we keep it for our experiments. A real server has `peer` there, which asks the operating system who it is.)

```console
$ sed -i '/host.*trust/d' $PGDATA/pg_hba.conf; pg_ctl reload --silent
$ psql "host=127.0.0.1 user=web password=wrong" -c "SELECT current_user" 2>&1 | grep -o 'FATAL.*'
FATAL:  password authentication failed for user "web"
$ psql "host=127.0.0.1 user=web password=J4tq-Zw8n-Rk2v" -Atc "SELECT current_user"
web
$ psql "host=127.0.0.1 user=migrate" -c "SELECT 1" 2>&1 | grep -o 'FATAL.*'
FATAL:  no pg_hba.conf entry for host "127.0.0.1", user "migrate", database "shop", no encryption
```

`migrate` has no line for the network at all and is turned away before any question about a password. So the file is a second fence: a stolen password is of no use from an address that is not listed. (We have sent the new password as a part of a statement, where it may be written into the log. `\password web` in `psql` computes the stored form first and sends only that.)

## What the thief of the hashes can do

The server does not store passwords. It stores something computed from them, and there are two kinds:

```sql
SET password_encryption = 'md5';
CREATE ROLE old_login LOGIN PASSWORD 'book';
SELECT rolname, left(rolpassword, 53) AS stored FROM pg_authid WHERE rolname IN ('web', 'old_login') ORDER BY 1;
SELECT 'md5' || md5('book' || 'old_login') AS computed;
RESET password_encryption;
```
```text
SET
WARNING:  setting an MD5-encrypted password
DETAIL:  MD5 password support is deprecated and will be removed in a future release of PostgreSQL.
HINT:  Refer to the PostgreSQL documentation for details about migrating to another password type.
CREATE ROLE
  rolname  |                        stored
-----------+-------------------------------------------------------
 old_login | md5bda8677535f57b42c6c87573fee847c4
 web       | SCRAM-SHA-256$4096:JRkSeoi3WsCwkLRETB0szA==$5ohdzNuIG
(2 rows)

              computed
-------------------------------------
 md5bda8677535f57b42c6c87573fee847c4
(1 row)

RESET
```

The old kind is one MD5 of the password and the name. Everybody can compute it, as the last line shows, and test a list of passwords against a stolen table. (PostgreSQL's documentation [adds](https://www.postgresql.org/docs/18/auth-password.html) that the method "provides no protection if an attacker manages to steal the password hash from the server".) SCRAM, the default since version 14, mixes in a random salt, which stands behind the `4096:`, and repeats the computation 4,096 times. For a login these repetitions take about a millisecond. A thief has to pay for them with every guess. How much is that? A program measures the speed of one processor core:

<!-- run: postgres varies: number -->
```console
$ python -m guess_speed
                                               md5   scram-sha-256
guesses per second                      12,180,245           1,028
a word from a list of 10 million       0.8 seconds       2.7 hours
8 random lower-case letters              2.4 hours       3.2 years
8 random letters and digits               104 days     3,367 years
4 random words out of 7,776              4.8 years    56,374 years
20 random letters and digits           9e+20 years     1e+25 years
```

The times follow from the number of possibilities. Eight random letters give $26^8=2.1\cdot10^{11}$ passwords, and on average half of them have to be tried. With 12.2 million guesses per second this takes

$$
\frac{26^8}{2\cdot12.2\cdot10^6}\approx8{,}600\ \mathrm{s}\approx2.4\ \mathrm{hours} .
$$

![Time to find a password from its stored hash on one core, on a logarithmic scale from a second to the age of the universe, for five kinds of passwords and both methods](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/11_security_best_practices/08_identity_authentication_and_access_control_guess.svg)

A thief with a thousand cores divides all of these times by a thousand, and graphics cards are faster still. So look at the first and the last line. A password from a list falls with either method. Twenty random characters hold with either method, and a program does not mind how long its password is. In between, SCRAM turns hours into years.

For people the American standards institute has written down [what helps and what does not](https://pages.nist.gov/800-63-4/sp800-63b.html). A password that is the only proof must have at least 15 characters and must not be on a list of known ones. Rules about digits and special characters are forbidden, and so is a change every three months, because people then write `Summer2026!`. A change is due when there is evidence that somebody else knows the password. Better still is a second proof, something that one has and not only knows. PostgreSQL does not ask for one itself. It can leave the whole question to [another service](https://www.postgresql.org/docs/18/auth-methods.html), such as the company's central login, or ask for a certificate.

## The table of next month

In four weeks the script creates a table for reviews and a view for Emil. Both logins should behave correctly without anybody thinking of them:

<!-- run: postgres -->
```console
$ psql -U migrate -q -c "CREATE TABLE reviews (product_id INTEGER REFERENCES products, stars INTEGER)" \
>   -c "CREATE VIEW reporting.stars AS SELECT product_id, avg(stars) AS stars FROM reviews GROUP BY product_id"
$ psql -U reports -c "SELECT * FROM reporting.stars" -c "SELECT * FROM reviews"
 product_id | stars
------------+-------
(0 rows)

ERROR:  permission denied for table reviews
```

The view can be read at once, because of the default that we have set for the schema `reporting`. The table is closed. Such a default is attached to the role that *creates* the object, which is why the statement above says `FOR ROLE shop_owner`. If somebody creates the next view by hand as the administrator, the default does not apply, and Emil's report is missing on Monday. That is one more reason to make changes only through the script.

## A function that may do more than its caller

Emil should be able to cancel an order, but not to write to the table `orders` in any other way. A function with `SECURITY DEFINER` runs with the rights of its owner, and it can check first who is asking:

```sql
SET ROLE shop_owner;
CREATE TABLE may_cancel (login TEXT PRIMARY KEY);
CREATE FUNCTION cancel_order(number INTEGER) RETURNS TEXT LANGUAGE plpgsql SECURITY DEFINER
SET search_path = public AS $$
BEGIN
    IF NOT EXISTS (SELECT FROM may_cancel WHERE login = session_user) THEN
        RETURN 'you may not do this';
    END IF;
    UPDATE orders SET status = 'cancelled' WHERE order_id = number;
    RETURN 'cancelled';
END $$;
```

The list is still empty, so nobody may cancel anything:

```text
C> \c - reports
You are now connected to database "shop" as user "reports".
C> SELECT cancel_order(103);
    cancel_order
---------------------
 you may not do this
(1 row)
C> CREATE TEMPORARY TABLE may_cancel AS SELECT 'reports' AS login;
SELECT 1
C> GRANT SELECT ON may_cancel TO PUBLIC;
GRANT
C> SELECT cancel_order(103);
 cancel_order
--------------
 cancelled
(1 row)
```

The visitor has brought his own list. The function asks for a table `may_cancel`, and PostgreSQL looks for a name first among the temporary tables of the session, even though the function sets its search path to `public`. This is [documented](https://www.postgresql.org/docs/18/sql-createfunction.html), but few people know it. The temporary schema has to be named, at the end:

```sql
ALTER FUNCTION cancel_order SET search_path = public, pg_temp;
REVOKE EXECUTE ON FUNCTION cancel_order FROM PUBLIC;
GRANT EXECUTE ON FUNCTION cancel_order TO reports;
```

```text
C> SELECT cancel_order(103);
    cancel_order
---------------------
 you may not do this
(1 row)
```

The second line is as important. A new function may be called by everybody, unless this is revoked. Write the three statements into the same transaction as the `CREATE FUNCTION`, and keep the function short, because every line of it runs with somebody else's power.

## What the report user still sees

`reports` may read two views. That sounds like almost nothing. Let us look around with this login:

```console
$ psql -U reports -c "\d customers" | head -7
                       Table "public.customers"
   Column    |          Type          | Collation | Nullable | Default
-------------+------------------------+-----------+----------+---------
 customer_id | integer                |           | not null |
 name        | character varying(100) |           | not null |
 email       | character varying(100) |           | not null |
Indexes:
$ psql -U reports -Atc "SELECT pg_get_viewdef('reporting.daily_sales'::regclass)" | head -1
 SELECT orders.order_date,
$ psql -U reports -Atc "SELECT string_agg(rolname, ' ' ORDER BY rolname) FROM pg_roles WHERE rolcanlogin"
backup migrate old_login reports shop web
$ psql -U reports postgres -Atc "SELECT 'connected to ' || current_database()"
connected to postgres
```

The contents are protected, but not the plan of the building. Every login sees the names of all tables and columns, the text of views and functions, and the names of the other logins. This is normal, and tools like `psql` depend on it. So a password must never stand in the text of a function. And two companies that must not know of each other should not share a server, because the list of logins is the same in all of its databases.

The last line shows that `reports` can also enter another database of the server. By default the role `PUBLIC`, that is everybody, may connect to every database and create temporary tables in it, and we have just seen what these are good for. Both can be taken back:

```sql
RESET ROLE;
REVOKE CONNECT, TEMPORARY ON DATABASE shop, postgres FROM PUBLIC;
GRANT CONNECT ON DATABASE shop TO web, reports, backup, migrate;
```

```console
$ psql -U reports postgres 2>&1 | grep -o 'FATAL.*'
FATAL:  permission denied for database "postgres"
```

How many connections a login may open and how long its statements may run can be limited as well. Which of these limits hold and which are only suggestions is tried out in the note on [settings](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/11_database_hardening_and_patch_management.md).

## Rows that belong to somebody

The website may read all orders, because it serves all customers. Whether Alice sees only her own depends on a condition that every query must contain, and one day somebody forgets it. **Row-level security** lets the database add the condition. The website says after the login whom it is serving, and a policy compares:

```sql
SET ROLE shop_owner;
CREATE VIEW order_dates AS SELECT order_id, customer_id, order_date FROM orders;
GRANT SELECT ON order_dates TO web;
ALTER TABLE orders ENABLE ROW LEVEL SECURITY;
CREATE POLICY own_orders ON orders TO web
    USING (customer_id = current_setting('shop.customer_id')::integer);
SELECT count(*) AS seen_by_the_owner FROM orders;
```
```text
SET
CREATE VIEW
GRANT
ALTER TABLE
CREATE POLICY
 seen_by_the_owner
-------------------
                 3
(1 row)
```

```text
B> \c - web
You are now connected to database "shop" as user "web".
B> SELECT * FROM orders;
ERROR:  unrecognized configuration parameter "shop.customer_id"
B> SET shop.customer_id = 1;
SET
B> SELECT * FROM orders;
 order_id | customer_id | order_date |  status
----------+-------------+------------+-----------
      101 |           1 | 2025-01-10 | completed
      102 |           1 | 2025-01-12 | open
(2 rows)
B> INSERT INTO orders VALUES (104, 2, '2025-01-14', 'open');
ERROR:  new row violates row-level security policy for table "orders"
B> SELECT * FROM order_dates;
 order_id | customer_id | order_date
----------+-------------+------------
      101 |           1 | 2025-01-10
      102 |           1 | 2025-01-12
      103 |           2 | 2025-01-12
(3 rows)
```

Without a customer there is an error and no row, which is the right way to fail. With Alice's number there are her two orders, and an order in Bob's name is refused.

But there are two surprises. The owner has counted three orders, although he has not told anybody whom he serves. Policies do not apply to the owner of the table. A shop whose website logs in as the owner can switch on row-level security, see no error, and be protected by nothing. And the view in the last query shows Bob's order to Alice. A view reads its tables with the rights of the *view's* owner, who is again `shop_owner`, and so the policy is not asked. Both can be changed:

```sql
ALTER TABLE orders FORCE ROW LEVEL SECURITY;
ALTER VIEW order_dates SET (security_invoker = true);
SELECT count(*) AS seen_by_the_owner FROM orders;
```
```text
ALTER TABLE
ALTER VIEW
 seen_by_the_owner
-------------------
                 0
(1 row)
```

```text
B> SELECT * FROM order_dates;
 order_id | customer_id | order_date
----------+-------------+------------
      101 |           1 | 2025-01-10
      102 |           1 | 2025-01-12
(2 rows)
B> INSERT INTO orders VALUES (103, 1, '2025-01-14', 'open');
ERROR:  duplicate key value violates unique constraint "orders_pkey"
```

Now the owner sees nothing, because no policy names him. The last answer is a small leak that remains. Alice cannot see order 103, but the primary key tells her that it exists. Superusers and roles with `BYPASSRLS` are still exempt, and the backup needs that. `pg_dump` with another login would lack rows, so it refuses to work:

```console
$ pg_dump -U backup --data-only --table=orders | grep -c 2025
3
$ pg_dump -U web --data-only --table=orders 2>&1 | grep -o 'ERROR.*'
ERROR:  query would be affected by row-level security policy for table "orders"
```

![Who sees which of the three orders, with the policy alone and after both corrections: at first the owner and the view show all three, afterwards only the administrator and the backup do](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/11_security_best_practices/08_identity_authentication_and_access_control_rows.svg)

Do not expect too much of it. The number of the customer comes from the website. If somebody can [inject SQL](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/06_sql_injection.md) there, he can also set it to 2. Row-level security catches the forgotten condition of an honest programmer. And with a [pool of connections](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/08_connection_pooling_batching_and_n_plus_one.md) the setting must not survive until the next customer. Set it inside the transaction with `set_config('shop.customer_id', '1', true)`, and it ends with the `COMMIT`.

## People come and go

People get logins under their own names, administrators too. A shared `admin` cannot be taken away from one person, and afterwards nobody knows who it was. Give the rights to roles for jobs and the roles to people. Then one line is enough when somebody leaves, plus the end of the [sessions that are still open](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/12_incident_response_and_disaster_recovery_drills.md).

Rights are quickly given and almost never returned. So look at the list several times a year, and ask for each line who still needs it:

```sql
SELECT r.rolname, r.rolcanlogin AS login, r.rolsuper AS super, r.rolbypassrls AS bypass,
       string_agg(g.rolname, ', ') AS member_of
FROM pg_roles AS r
LEFT JOIN pg_auth_members AS m ON m.member = r.oid
LEFT JOIN pg_roles AS g ON g.oid = m.roleid
WHERE r.rolname !~ '^pg_' GROUP BY r.oid, 1, 2, 3, 4 ORDER BY 1;
```
```text
  rolname   | login | super | bypass |    member_of
------------+-------+-------+--------+------------------
 backup     | t     | f     | t      | pg_read_all_data
 migrate    | t     | f     | f      | shop_owner
 old_login  | t     | f     | f      |
 reports    | t     | f     | f      |
 shop       | t     | t     | t      |
 shop_owner | f     | f     | f      |
 web        | t     | f     | f      |
(7 rows)
```

One line has no reason to exist any more. It is `old_login` with the password `book`, which we made for an experiment an hour ago and forgot. That is how it happens.

## Questions

<details>
<summary>1. The website has one login for all customers. How can the database's log ever say that it was Alice who changed an address?</summary>

By itself it cannot, because it sees only `web`. The website has to pass on the name, for example with the same setting that the policy uses, and whatever writes the log has to include it. A login in the database for each customer would be the other way. For ten employees this is sensible, for 50,000 customers it is not, since each of them would need connections of their own and the pool would lose its purpose.

</details>

<details>
<summary>2. In the file <code>pg_hba.conf</code> somebody wants to lock out one address and adds a line with the method <code>reject</code> at the end. Why does it have no effect?</summary>

Because the first line that fits decides. If an earlier line allows the whole network, the address is let in before the last line is reached. Exceptions must stand above the rule. It is worth trying each line after a change, also with a password that should *not* work.

</details>

<details>
<summary>3. Two bookshops share one table <code>orders</code> with a column for the shop, and a policy separates them. A unique constraint covers the voucher code alone. What can one shop learn about the other?</summary>

It can try codes. If a code is refused as a duplicate and is not among its own, the other shop uses it. This is the same leak as with order 103. The constraint should cover the shop and the code together, `UNIQUE (shop_id, code)`. Then each shop has its own codes, and the answer does not depend on the neighbor.

</details>
