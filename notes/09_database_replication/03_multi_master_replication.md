# Several Primaries

The bookshop opens a second shop in Lisbon. Its programs talk to the database in Berlin, and every question takes 40 ms for the way there and back. A page that asks ten questions one after the other needs almost half a second for the road alone. A copy in Lisbon helps with reading, but every order still travels to Berlin.

So why not let both servers take orders? Each site writes to its own database, and the two send each other what has happened. This is called **multi-primary** or multi-master replication, or active-active. It works as long as the two sites touch different rows. In this note we let them touch the same ones, count the damage, and see what it costs to prevent it.

## Two sites that follow each other

The program [`two_sites.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/09_database_replication/two_sites.py) makes two independent PostgreSQL servers out of one. Berlin has the address 127.0.0.1, Lisbon 127.0.0.2. A table for stock movements is made first, so that both have it; we need it later.

<!-- run: postgres varies: time number -->
```console
$ psql -qc "CREATE TABLE movements (movement_id UUID PRIMARY KEY DEFAULT uuidv7(), product_id INTEGER NOT NULL, change INTEGER NOT NULL)" -c "INSERT INTO movements (product_id, change) VALUES (20, 1)"
$ python -m two_sites
Berlin runs on 127.0.0.1, Lisbon on 127.0.0.2
```

Each site publishes its changes and subscribes to those of the other. This is [logical replication](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/01_intro_to_replication.md), which sends rows, and not physical replication, whose copies cannot be written to. `A` works in Berlin and `B` in Lisbon:

```text
A> CREATE PUBLICATION berlin FOR ALL TABLES;
CREATE PUBLICATION
B> \c - - 127.0.0.2
You are now connected to database "shop" as user "shop" on host "127.0.0.2" at port "5432".
B> CREATE PUBLICATION lisbon FOR ALL TABLES;
CREATE PUBLICATION
B> CREATE SUBSCRIPTION from_berlin CONNECTION 'host=127.0.0.1 user=shop dbname=shop' PUBLICATION berlin WITH (copy_data = false, origin = none);
NOTICE:  created replication slot "from_berlin" on publisher
CREATE SUBSCRIPTION
A> CREATE SUBSCRIPTION from_lisbon CONNECTION 'host=127.0.0.2 user=shop dbname=shop' PUBLICATION lisbon WITH (copy_data = false, origin = none);
NOTICE:  created replication slot "from_lisbon" on publisher
CREATE SUBSCRIPTION
A> INSERT INTO orders VALUES (104, 3, '2026-03-14', 'open');
INSERT 0 1
B> INSERT INTO orders VALUES (105, 2, '2026-03-14', 'open');
INSERT 0 1
A> SELECT pg_sleep(0.5);
 pg_sleep
----------

(1 row)
A> SELECT * FROM orders WHERE order_id > 103;
 order_id | customer_id | order_date | status
----------+-------------+------------+--------
      104 |           3 | 2026-03-14 | open
      105 |           2 | 2026-03-14 | open
(2 rows)
B> SELECT * FROM orders WHERE order_id > 103;
 order_id | customer_id | order_date | status
----------+-------------+------------+--------
      105 |           2 | 2026-03-14 | open
      104 |           3 | 2026-03-14 | open
(2 rows)
```

Carol's order from Berlin and Bob's order from Lisbon are in both databases. The option `origin = none` asks the other side only for changes that were made there. Without it Berlin's order would come back from Lisbon, and go there again.

## One book, two prices

The two offices do not talk to each other much. At the same moment Berlin sets the price of *SQL Practice* to 24 euros and Lisbon sets it to 26. With `BEGIN` and `COMMIT` we make sure that neither change arrives before the other has been made.

```text
A> BEGIN;
BEGIN
B> BEGIN;
BEGIN
A> UPDATE products SET price_cents = 2400 WHERE product_id = 20;
UPDATE 1
B> UPDATE products SET price_cents = 2600 WHERE product_id = 20;
UPDATE 1
A> COMMIT;
COMMIT
B> COMMIT;
COMMIT
A> SELECT pg_sleep(0.5);
 pg_sleep
----------

(1 row)
A> SELECT price_cents FROM products WHERE product_id = 20;
 price_cents
-------------
        2600
(1 row)
B> SELECT price_cents FROM products WHERE product_id = 20;
 price_cents
-------------
        2400
(1 row)
```

Berlin has Lisbon's price, and Lisbon has Berlin's. Nobody got an error. Each site first carried out its own change and then the one that arrived, so the last word was a different one in each place. They stay different until somebody changes the price again.

![Two time lines. Berlin sets 2400 and Lisbon 2600 at almost the same time. The two messages cross on the road, and afterwards Berlin has 2600 and Lisbon has 2400](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/09_database_replication/03_multi_master_replication_crossing.svg)

With one server this cannot happen, because the second `UPDATE` would have waited for the lock of the first. A lock in Berlin is not known in Lisbon. PostgreSQL has noticed the matter, though:

```console
$ psql -c "SELECT subname, confl_update_origin_differs FROM pg_stat_subscription_stats"
   subname   | confl_update_origin_differs
-------------+-----------------------------
 from_lisbon |                           1
(1 row)
$ grep -o "conflict detected.*" postgres.log
conflict detected on relation "public.products": conflict=update_origin_differs
```

`update_origin_differs` means that a change arrived from outside for a row that somebody here has written last. PostgreSQL 18 [counts it and applies the change anyway](https://www.postgresql.org/docs/18/logical-replication-conflicts.html). (The setting `track_commit_timestamp` must be on.) The count is only a hint, since it also goes up when Lisbon changes the price an hour after Berlin, which is quite all right.

## How often does it happen?

Two changes cross if the second is made before the first has arrived. Let each site make $\lambda$ changes per second, spread evenly over $N$ titles, and let the road take $d$ seconds in one direction. A certain title is then changed $\lambda/N$ times per second at each site. Think of the very last change of a title. The two sites disagree afterwards if the other one has changed the same title less than $d$ seconds before, and for changes that come at random the probability of that is

$$
P=1-e^{-\lambda d/N} .
$$

[`conflicts.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/09_database_replication/conflicts.py) tries it. Both sites make 1000 changes per second to 500 titles, for five seconds, over roads of different length. Then it waits for the last change and compares.

```console
$ python -m conflicts
one way   updates    share of titles with two prices
   (ms)               expected    found
      5     9,571         1.0%     2.0%
     20    10,001         3.9%     4.0%
     50     9,954         9.5%    11.2%
    100     9,885        17.9%    14.8%
    200     9,970        32.9%    31.2%
```

![Share of titles with two different prices against the time that the road takes, measured points and the curve of the formula](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/09_database_replication/03_multi_master_replication_conflicts.svg)

The formula describes it well. (The table comes from a run in which the servers kept up, with at least 9,500 of the 10,000 updates in every line.) With 500 titles, chance alone moves the last column by two or three points. If the disks are busy with other work, more is found than expected, because the time in which the servers are held up counts like a longer road.

One trap: both sites must stop at the same moment. When we let one go on for half a second longer, its last changes met nobody, and 16% were found where 33% were expected.

A real shop changes much less. Each change at one site meets a crossing one at the other with probability $2d\lambda/N$, since the other can be a little earlier or a little later. That makes $2\lambda^2d/N$ conflicts per second. With 2 changes per second at each site, 500 titles and 20 ms, it is $2\cdot4\cdot0.02/500=0.00032$ per second, or 28 per day.

And changes are not spread evenly. If half of all sales go to five bestsellers, the $1/N=0.002$ in the formula has to be replaced by the sum of the squared shares, here $5\cdot0.1^2+495\cdot0.00101^2\approx0.0505$. The 28 conflicts per day become 700, and they hit the books that matter.

## The last writer wins, somebody loses

The usual repair is a rule that both sites apply in the same way: the change with the later time wins. Then Berlin and Lisbon at least agree. But one of the two changes is silently thrown away although somebody has confirmed it, and "later" is decided by two clocks. If Lisbon's clock is 3 seconds ahead, Lisbon wins every conflict, and even a correction that Berlin makes 2 seconds later is lost. For the address of a customer this may be good enough. For a number that both sides count up or down it is wrong.

The stock is such a number. If both sites sell a copy and send the new value, "7 left" and "7 left", one sale vanishes. It is better to send "one less" and to add up. That is what `movements` is for. A new row never collides with another new row, because `uuidv7()` gives each its own key, and the order of arrival does not change a sum. There is one copy of *SQL Practice*, and both sites want to sell it:

```text
A> BEGIN;
BEGIN
B> BEGIN;
BEGIN
A> SELECT sum(change) AS in_stock FROM movements WHERE product_id = 20;
 in_stock
----------
        1
(1 row)
B> SELECT sum(change) AS in_stock FROM movements WHERE product_id = 20;
 in_stock
----------
        1
(1 row)
A> INSERT INTO movements (product_id, change) VALUES (20, -1);
INSERT 0 1
B> INSERT INTO movements (product_id, change) VALUES (20, -1);
INSERT 0 1
A> COMMIT;
COMMIT
B> COMMIT;
COMMIT
A> SELECT pg_sleep(0.5);
 pg_sleep
----------

(1 row)
A> SELECT sum(change) AS in_stock FROM movements WHERE product_id = 20;
 in_stock
----------
       -1
(1 row)
B> SELECT sum(change) AS in_stock FROM movements WHERE product_id = 20;
 in_stock
----------
       -1
(1 row)
```

No sale has been lost, and both sites agree that there is a stock of $-1$. This is the limit: rules for merging can make copies *equal*, but they cannot keep a promise such as "never below zero", because that needs to be checked before the sale, with the knowledge of both sides.

You can give each side its own share. Of 8 copies Berlin may sell 5 and Lisbon 3, each on its own and without asking. Only when one side has run out does it ask the other for more. Or you accept that sometimes a customer gets an apology, which for books is often the cheapest answer.

## Two orders with one number

Both sites give the next order the number 106:

```text
A> BEGIN;
BEGIN
B> BEGIN;
BEGIN
A> INSERT INTO orders VALUES (106, 1, '2026-03-14', 'open');
INSERT 0 1
B> INSERT INTO orders VALUES (106, 2, '2026-03-14', 'open');
INSERT 0 1
A> COMMIT;
COMMIT
B> COMMIT;
COMMIT
A> INSERT INTO orders VALUES (108, 3, '2026-03-14', 'open');
INSERT 0 1
```

```console
$ sleep 2; psql -h 127.0.0.2 -c "SELECT * FROM orders WHERE order_id > 105"
 order_id | customer_id | order_date | status
----------+-------------+------------+--------
      106 |           2 | 2026-03-14 | open
(1 row)
$ grep -o "ERROR:  conflict.*" postgres.log | tail -1
ERROR:  conflict detected on relation "public.orders": conflict=insert_exists
$ psql -c "SELECT subname, confl_insert_exists > 0 AS collided, apply_error_count > 0 AS failed FROM pg_stat_subscription_stats WHERE subname = 'from_lisbon'"
   subname   | collided | failed
-------------+----------+--------
 from_lisbon | t        | t
(1 row)
$ python -m two_sites stop; pg_ctl stop -m fast | tail -1
server stopped
```

This time the replication has stopped. The row from the other side cannot be inserted, so the subscription fails, tries again, and fails again. Everything behind it waits as well: Berlin's order 108 has not come to Lisbon, although nothing is wrong with it. Meanwhile each server keeps its log for a subscriber that does not get on. Somebody has to decide by hand which order gets a new number.

This is easy to avoid on the first day. Let one site take the odd numbers and the other the even ones (`INCREMENT BY 2`), make the site a part of the key, or use `uuidv7()`. A rule such as "every e-mail address only once" cannot be cured like that, since both sites can still accept the same new customer.

## Ask first, then commit

All of this came from confirming first and talking later. MySQL's Group Replication talks before the commit. A transaction runs on one server as usual. At `COMMIT` the server sends the list of changed rows to the group, which puts all transactions into one order. Every member then checks in this order whether an earlier transaction has touched the same rows without this one having seen it. All of them come to the same answer, so [the first one commits, and the other is rolled back everywhere](https://dev.mysql.com/doc/refman/9.7/en/group-replication-summary.html).

[`mysql_group.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/09_database_replication/mysql_group.py) starts three servers that may all be written to. We make *SQL Practice* scarce again, and Alice begins to buy the last copy on the first server:

<!-- run: mysql varies: number -->
```console
$ python -m mysql_group
127.0.0.1, 127.0.0.2 and 127.0.0.3 form a group
$ mysql -u root -t -e "SELECT member_host, member_state, member_role FROM performance_schema.replication_group_members"
+-------------+--------------+-------------+
| member_host | member_state | member_role |
+-------------+--------------+-------------+
| 127.0.0.1   | ONLINE       | PRIMARY     |
| 127.0.0.2   | ONLINE       | PRIMARY     |
| 127.0.0.3   | ONLINE       | PRIMARY     |
+-------------+--------------+-------------+
```

```text
A> UPDATE products SET stock = 1 WHERE product_id = 20;
Query OK, 1 row affected
Rows matched: 1  Changed: 1  Warnings: 0
A> START TRANSACTION;
Query OK, 0 rows affected
A> UPDATE products SET stock = stock - 1 WHERE product_id = 20 AND stock >= 1;
Query OK, 1 row affected
Rows matched: 1  Changed: 1  Warnings: 0
```

Before she commits, Bob buys it on the second server:

```console
$ mysql -u root -h 127.0.0.2 shop -vv -e "UPDATE products SET stock = stock - 1 WHERE product_id = 20 AND stock >= 1" | grep -E "OK|Rows"
Query OK, 1 row affected
Rows matched: 1  Changed: 1  Warnings: 0
```

```text
A> COMMIT;
ERROR 1180 (HY000): Got error 149 - 'Lock deadlock; Retry transaction' during COMMIT
```

```console
$ sleep 1; for server in 1 2 3; do mysql -u root -h 127.0.0.$server shop -N -e "SELECT @@report_host, stock FROM products WHERE product_id = 20"; done
127.0.0.1	0
127.0.0.2	0
127.0.0.3	0
```

Bob did not have to wait for Alice's lock, because his server does not know it. Alice got an error, and there are 0 copies everywhere and not $-1$. If the two commits cross on the network, as they did in an earlier trial, the loser gets error 3101 instead: "Plugin instructed the server to rollback the current transaction". In both cases the program must be ready to repeat the [whole transaction](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/01_transactions_intro.md), even when only `COMMIT` has failed.

The price is time. No commit can be confirmed before the group has agreed, so with servers in Berlin and Lisbon each one waits for the road. The ten questions of a page have become fast, and the order has not. And a server that has not yet applied Bob's purchase can still show the old stock, unless you ask for more with [`group_replication_consistency`](https://dev.mysql.com/doc/refman/9.7/en/group-replication-configuring-consistency-guarantees.html).

## More than half

What does the group do when members are missing? We pull the plug of the third server, and then of the second:

```console
$ python -m mysql_servers kill 3
$ sleep 8; mysql -u root -t -e "SELECT member_host, member_state FROM performance_schema.replication_group_members"
+-------------+--------------+
| member_host | member_state |
+-------------+--------------+
| 127.0.0.1   | ONLINE       |
| 127.0.0.2   | ONLINE       |
+-------------+--------------+
$ python -m mysql_servers kill 2
$ sleep 8; mysql -u root -t -e "SELECT member_host, member_state FROM performance_schema.replication_group_members"
+-------------+--------------+
| member_host | member_state |
+-------------+--------------+
| 127.0.0.1   | ONLINE       |
| 127.0.0.2   | UNREACHABLE  |
+-------------+--------------+
$ timeout 3 mysql -u root shop -e "UPDATE products SET stock = 7 WHERE product_id = 20" || echo "no answer after 3 seconds"
no answer after 3 seconds
$ grep -o "This server is not able.*block all updates" server1.log
This server is not able to reach a majority of members in the group. This server will now block all updates
$ python -m mysql_servers kill 1
```

After the first accident two of three were left. That is more than half, so they went on as a group of two. After the second accident one of *two* was left. One is not more than half of two, so it stopped. It cannot know whether the other is dead or sells books behind a broken cable.

Note what was counted: not the three servers of the beginning, but the members of the last group. A server that is stopped properly says goodbye, and the group is [counted anew](https://dev.mysql.com/doc/refman/9.7/en/group-replication-network-partitioning.html). In a second trial with `stop` instead of `kill` the last server went on alone.

Galera, the cluster for MariaDB, works on the same two ideas. It has a [certification of the changed rows](https://mariadb.com/docs/galera-cluster/galera-architecture/certification-based-replication) at commit, and a part of the cluster stays open only if it has [strictly more than half of the weight](https://mariadb.com/docs/galera-cluster/galera-architecture/quorum-control-with-weighted-votes) of the last open one, not counting nodes that have left properly. So if two of three nodes crash one after the other, the last one stops as well. (Galera was not run for this note.)

## How many servers?

Suppose that each server works with probability $p=0.99$, so it is out of order for 88 hours per year, and that the failures have nothing to do with each other. A group of $n$ goes on while more than half are up. For three servers this means that all three work, or exactly two:

$$
p^3+3p^2(1-p)=0.970299+0.029403=0.999702 .
$$

The rest, 0.000298, is 2.6 hours per year instead of 88. With five servers three must work, and the same sum gives 0.99999, or 5 minutes per year.

![Hours per year without a majority for 1 to 7 servers, on a logarithmic scale. 2 servers are worse than 1, and 4 are worse than 3](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/09_database_replication/03_multi_master_replication_majority.svg)

An even number is a waste. More than half of four is three, so four servers survive one failure, just as three do, and there is one more that can fail. Two are worse than one, as both are needed. And if you put two servers in Berlin and one in Lisbon, the loss of Berlin stops everything; for two cities you need a third place, if only for a vote. The formula also assumes that failures are independent. A bad update that is installed on all five on the same evening breaks that. The theory is in the note on the [CAP theorem](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/06_cap_theorem.md).

## What to choose

Several primaries do not make writing faster. Every site carries out all changes, its own and those of the others. They give you short ways, and you pay with conflicts or with waiting.

Often there is a simpler division. Each row has a natural home. Lisbon's customers order in Lisbon, so Lisbon's server is the only one that writes their orders, and Berlin has a copy to read. With one writer per row there are no conflicts, and the logical replication of the beginning does the job well. When a customer moves, his rows get a new home, in one careful step.

If any site must be able to change any row, and the promises must hold, take a system that agrees before the commit, and accept the waiting. Group Replication and Galera are two, and [distributed SQL databases](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/14_distributed_sql.md) divide the rows among many small groups. If a site must go on alone while the line is down, conflicts will come. Then design the data for them: new rows instead of changed ones, keys that cannot collide, shares of the stock, and a person who looks at the rest.

## Questions

<details>
<summary>1. A colleague resolves the price conflict by running <code>UPDATE products SET price_cents = 2500</code> for the book in Berlin and, to be safe, the same in Lisbon. Does that help, and what would you do instead?</summary>

Both sites have 2500 afterwards, because even if the two updates cross, they carry the same value. It helps for this one row, if nobody else changes the price at the same moment. One update at one site would do the same, since it travels to the other. But next week the same thing happens again. Prices should have one home, for example Berlin, and Lisbon asks there for a change.

</details>

<details>
<summary>2. Five servers stand in two data centers, three in one and two in the other. The line between them breaks. Then one of the three crashes. Who can sell at each moment?</summary>

After the break the three have more than half of five and go on. The two have not, and stop. The three form a new group of three. When one of them crashes, two of three are left, which is again more than half, and they go on. If the crash had come at the same moment as the break, two of five would have been left on each side, and nobody could sell.

</details>

<details>
<summary>3. Lisbon should sell up to 3 copies of a book without asking. Write the check, and say why it is safe although Berlin does not know of it.</summary>

Keep one row per site and title with the number that this site may still sell, for example in a table `shares (site, product_id, copies)`. The sale is `UPDATE shares SET copies = copies - 1 WHERE site = 'Lisbon' AND product_id = 20 AND copies > 0`. Only Lisbon writes this row, so the ordinary lock of one server protects it. The sum of all shares was the stock at the beginning, and no share goes below 0, so the total cannot either. Moving copies from one share to another needs both sides: the giver subtracts first, and the receiver adds when the message has arrived.

</details>
