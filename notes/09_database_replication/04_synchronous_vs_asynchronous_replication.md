# Synchronous and Asynchronous Replication

"Thank you, your order has the number 104." Alice closes her laptop. A second later the bookshop's server burns down. A standby takes over, and the question is whether it knows order 104.

That depends on what the server did before it said thank you. If it only wrote the order to its own disk, the order may have burned. If it waited until the standby had it too, the order is safe, but Alice has waited a little longer, and the shop depends on two servers instead of one. The first way is called **asynchronous** replication, the second **synchronous**. In this note we look at what a commit waits for, how long that takes, and how much is lost if it does not wait.

## What a commit waits for

We start with the standby from the note on [primary and standby](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/02_master_standby_replication.md). `A` is connected to the primary, `B` to the standby.

<!-- run: postgres varies: time number -->
```console
$ python -m standby
standby1 runs on 127.0.0.2 and follows 127.0.0.1
```

```text
A> SHOW synchronous_commit;
 synchronous_commit
--------------------
 on
(1 row)
A> SELECT application_name, sync_state FROM pg_stat_replication;
 application_name | sync_state
------------------+------------
 standby1         | async
(1 row)
```

`synchronous_commit` is `on`, and still the standby is asynchronous. The setting is about how thorough to be, and it says nothing about standbys as long as nobody has named one. The name is that of the `application_name` in the standby's connection:

```text
A> ALTER SYSTEM SET synchronous_standby_names = 'standby1';
ALTER SYSTEM
A> SELECT pg_reload_conf(), pg_sleep(0.5);
 pg_reload_conf | pg_sleep
----------------+----------
 t              |
(1 row)
A> SELECT application_name, sync_state FROM pg_stat_replication;
 application_name | sync_state
------------------+------------
 standby1         | sync
(1 row)
```

From now on every commit waits for `standby1`. How far the standby must have come is decided by `synchronous_commit`, which has [five values](https://www.postgresql.org/docs/18/runtime-config-wal.html#GUC-SYNCHRONOUS-COMMIT):

| `synchronous_commit` | `COMMIT` returns when the change is | the order survives |
|---|---|---|
| `off` | in the memory of the primary | not even a crash of the primary, for a fraction of a second |
| `local` | on the disk of the primary | a crash of the primary, but not the loss of its disk |
| `remote_write` | also handed to the operating system of the standby | the loss of the primary, if the standby's machine keeps running |
| `on` | also on the disk of the standby | the loss of either server |
| `remote_apply` | also visible in the tables of the standby | the same |

The last two differ in what a reader sees. We stop the replay on the standby, so that the log arrives there but is not carried out:

```text
B> \c - - 127.0.0.2
You are now connected to database "shop" as user "shop" on host "127.0.0.2" at port "5432".
B> SELECT pg_wal_replay_pause();
 pg_wal_replay_pause
---------------------

(1 row)
A> INSERT INTO orders VALUES (104, 1, '2026-03-14', 'open');
INSERT 0 1
B> SELECT * FROM orders WHERE order_id >= 104;
 order_id | customer_id | order_date | status
----------+-------------+------------+--------
(0 rows)
A> SET synchronous_commit = remote_apply;
SET
A> INSERT INTO orders VALUES (105, 1, '2026-03-14', 'open');
(A waits)
B> SELECT pg_wal_replay_resume();
 pg_wal_replay_resume
----------------------

(1 row)
(A goes on)
INSERT 0 1
B> SELECT * FROM orders WHERE order_id >= 104;
 order_id | customer_id | order_date | status
----------+-------------+------------+--------
      104 |           1 | 2026-03-14 | open
      105 |           1 | 2026-03-14 | open
(2 rows)
```

Order 104 was confirmed and safe, and a customer who asked the standby did not find it. Order 105 was confirmed only when the standby could show it. So synchronous replication with `on` does not mean that you can read your own writes on the standby. The [introduction](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/01_intro_to_replication.md) shows other ways to get there.

## What it costs

A commit is a short journey. The primary writes the log to its disk, which takes a time $f_1$. Then the log goes to the standby, the standby works on it, and the answer comes back.

![A commit as a journey between two servers. After its own disk write the primary could return with local. The log travels to the standby, which hands it to the system, flushes and replays it, and answers each time](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/09_database_replication/04_synchronous_vs_asynchronous_replication_journey.svg)

Let $r$ be the time for the way there and back, $f_2$ the time for the disk of the standby, and $a$ the time for the replay. The commit takes

$$
T_{\text{local}}=f_1,\qquad T_{\text{write}}=f_1+r,\qquad T_{\text{on}}=f_1+r+f_2,\qquad T_{\text{apply}}=f_1+r+f_2+a .
$$

On a fast disk $f_1$, $f_2$ and $a$ are fractions of a millisecond, and then only $r$ counts. [`commit_times.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/09_database_replication/commit_times.py) puts the standby at the end of a slow road, changes the length of the road, and measures.

<!-- run: postgres varies: number -->
```console
$ python -m commit_times
median commit time in ms
round trip           off         local  remote_write            on  remote_apply
      0 ms          0.13          0.40          0.69          0.89          0.99
      2 ms          0.12          0.37          2.77          3.00          3.13
     10 ms          0.12          0.39         11.06         11.33         11.35
     20 ms          0.11          0.36         21.34         21.74         21.52
     40 ms          0.17          0.42         41.30         41.42         41.98
     80 ms          0.17          0.51         81.64         82.43         81.82

commits per second at a round trip of 20 ms, synchronous_commit = on
1 client                   42
20 clients, 20 titles     862
20 clients, one title      44
```

![Commit time against the round trip for local, remote_write, on and remote_apply. Local stays flat, the three others lie almost on one line that rises with the round trip](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/09_database_replication/04_synchronous_vs_asynchronous_replication_commit.svg)

The first line of the first table shows the small times. Without any road the disk of the primary takes 0.40 ms, asking the standby adds 0.3 ms, its disk another 0.2 ms, and the replay 0.1 ms. At 20 ms these differences drown: `remote_write`, `on` and `remote_apply` all take the 20 ms of the road and between 1 and 2 ms more. So with a distant standby there is hardly a reason to choose `remote_write`, since it is less safe than `on` and saves almost nothing. `local` does not care about the road at all.

Distance sets the bill, and no hardware makes it smaller. Light in glass fiber covers 200,000 km per second. A second building 20 km away costs at least 0.2 ms for both ways. From Frankfurt to Sydney it is 16,500 km as the crow flies, so 165 ms for each commit at the very least. The standby that a commit waits for should be near, but not in the same building. The one on the other side of the world can follow asynchronously.

## One client and many

If a commit takes $T$, one client that places one order after the other gets at most $1/T$ per second. But the clients wait at the same time, and one answer from the standby confirms everything that has arrived before. So twenty clients manage about twenty times as many. That is the second table, and its last row shows the exception. If all of them sell the same book, they need the same row, and PostgreSQL [keeps the lock](https://www.postgresql.org/docs/18/warm-standby.html#SYNCHRONOUS-REPLICATION-PERFORMANCE) until the standby has answered. They stand in line, and twenty clients are no faster than one.

So a bestseller can be sold at most $1/T$ times per second, however many servers you buy. At 20 ms that is fewer than 50. The way out is to divide the stock into several rows, so that the customers stand in several lines. More about such rows is in the note on [double booking](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/04_double_booking_problem.md).

## What can be lost

If a commit does not wait, everything that the primary has confirmed and the standby has not received burns with the primary. With $q$ orders per second and a lag of $L$ seconds that is about

$$
\text{lost orders}=qL .
$$

On a quiet day the lag is a few milliseconds, and a crash costs less than one order. But accidents like to happen under load. [`burst.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/09_database_replication/burst.py) lets 40 orders per second arrive, on a road that carries 8 MB per second. After one second somebody imports a price list, whose log fills the road. The experiment runs twice, with an asynchronous standby and with a synchronous one.

```console
$ python -m burst
              asynchronous            synchronous
second    only here    lost by a    customer  customers
               (ms)    crash now  waits (ms)    waiting
  0.25           15            0          12          1
  0.50           13            0          13          1
  0.75           15            0          13          1
  1.00          876            0        1146          1
  1.25         2170            9        2138         10
  1.50         1919           19        1885         20
  1.75         1670           29        1636         30
  2.00         1421           38        1388         39
  2.25         1170           47        1138         49
  2.50          922           57         885         59
  2.75          672           67         636         68
  3.00          422           76         385         78
  3.25          170           85         156         88
  3.50           14            0          12          1
  3.75           14            0          12          1
  4.00           14            0          12          1
  4.25           14            0          11          1
  4.50           15            0          11          1
  4.75           14            0          12          1
```

![Left: with an asynchronous standby the number of orders that a crash would destroy grows to 85 during the import and then drops to 0. Right: with a synchronous standby the number of customers who wait follows the same curve](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/09_database_replication/04_synchronous_vs_asynchronous_replication_burst.svg)

The import begins at second 1 and writes in a moment what the road needs two seconds to carry. The orders stand behind it in the log, like cars behind a truck. An order placed at second 1.25 exists for 2170 ms on the primary alone. If the primary burns at second 3.25, the lag is about 2.15 seconds, the formula says $40\cdot2.15=86$ orders, and 85 were counted. When the last part of the import has arrived, all of them are safe at once.

Now read the two columns on the right. The waiting times and the number of waiting customers are almost the same numbers. The road is equally full in both cases. Without waiting the shop carries the risk, and nobody notices it until the crash. With waiting the customers notice it at once. Neither makes the road wider. An import that writes in small portions, or at night, helps both.

## When the standby is gone

A commit that waits for a standby waits for as long as it takes. Let us stop the standby while Alice orders:

<!-- run: postgres varies: time /^ +\d+ / -->
```console
$ psql -qc "ALTER SYSTEM SET synchronous_standby_names = 'standby1'" -Atc "SELECT pg_reload_conf()"
t
$ sleep 1; python -m standby stop
```

```text
A> INSERT INTO orders VALUES (106, 1, '2026-03-14', 'open');
(A waits)
C> SELECT state, wait_event, query FROM pg_stat_activity WHERE wait_event = 'SyncRep';
 state  | wait_event |                           query
--------+------------+-----------------------------------------------------------
 active | SyncRep    | INSERT INTO orders VALUES (106, 1, '2026-03-14', 'open');
(1 row)
C> SELECT count(*) FROM orders WHERE order_id = 106;
 count
-------
     0
(1 row)
C> SELECT pg_cancel_backend(pid) FROM pg_stat_activity WHERE wait_event = 'SyncRep';
 pg_cancel_backend
-------------------
 t
(1 row)
(A goes on)
WARNING:  canceling wait for synchronous replication due to user request
DETAIL:  The transaction has already committed locally, but might not have been replicated to the standby.
INSERT 0 1
C> SELECT count(*) FROM orders WHERE order_id = 106;
 count
-------
     1
(1 row)
```

There is no timeout. The primary is in perfect health, and the shop is closed, because the *other* server is down. When the administrator (`C`) cancels the waiting command, something odd happens. The order is not undone. It had been on the disk of the primary all the time, nobody could see it, and now it is there. The warning says it: committed here, perhaps not there.

This also tells you what a program knows when its connection breaks during a `COMMIT`: nothing. The order may exist or not. If the program simply tries again, Alice may get two books. Give every order an identity that the program chooses before it sends it, so that the second attempt meets a `UNIQUE` constraint.

When the standby comes back, the waiting commits go on by themselves:

```text
A> INSERT INTO orders VALUES (107, 1, '2026-03-14', 'open');
(A waits)
```

```console
$ python -m standby start; sleep 1
$ psql -c "SELECT count(*) FROM orders WHERE order_id = 107"
 count
-------
     1
(1 row)
$ python -m standby stop
```

## Two standbys, one answer

So the wish for safety has made the shop less available. Let each server be up 99% of the time, independently of the others. A shop with one server can sell 99% of the time and is closed for 88 hours per year. If it needs two servers for every sale, both must be up, $0.99^2=0.9801$, and it is closed for 174 hours.

The cure is a second standby and the demand that *any one* of the two must answer:

```text
synchronous_standby_names = 'ANY 1 (standby1, standby2)'
```

Now the primary must be up and at least one of the standbys: $0.99\cdot(1-0.01^2)=0.989901$. That is 88.5 hours, only 52 minutes more than with a single server, and every confirmed order is in two places. In a trial an order went through while one standby was stopped, and waited when both were. `ANY 1` also takes the faster answer each time, so one slow disk does not slow down the shop. `FIRST 1 (standby1, standby2)` waits for `standby1` as long as it is connected, and for the second only if the first is missing. `ANY 2 (standby1, standby2, standby3)` survives the loss of two servers without losing an order. With one of the three stopped, orders went through in our trial, and with two stopped they waited.

With `ANY 1` the order is on one of the two standbys, but not on a certain one. When the primary dies, you must promote the one that has received more, and you must ask *both* to know which one that is.

Some people write a script that empties `synchronous_standby_names` when the standby is down, so that the shop goes on. That is a decision and not a trick. From that moment on a second accident costs orders, so somebody should get a message.

## Not every commit is worth it

The setting belongs to the transaction and not to the server. An order is worth the round trip. The note that Alice has looked at a book is not:

```text
BEGIN;
SET LOCAL synchronous_commit = local;
INSERT INTO page_views VALUES (1, 20, now());
COMMIT;
```

With `off` it would not even wait for the disk of the primary. After a crash the last views would be missing, up to about [three times `wal_writer_delay`](https://www.postgresql.org/docs/18/runtime-config-wal.html#GUC-SYNCHRONOUS-COMMIT), which is 0.6 seconds by default, but nothing would be damaged. That is different from `fsync = off`, which can destroy the whole database.

## Other systems promise something else

MySQL calls its version **semisynchronous**. The source waits until a replica has [written the transaction to its relay log and flushed it](https://dev.mysql.com/doc/refman/9.7/en/replication-semisync.html), which corresponds to `on`. But it has a timeout, by default 10 seconds. We set it to two, and pull the plug of the replica:

<!-- run: mysql varies: /\d+\.\d+ sec/ -->
```console
$ python -m mysql_servers 1
server 2 runs on 127.0.0.2
$ mysql -u root -e "
>     CREATE USER repl IDENTIFIED BY 'secret'; GRANT REPLICATION SLAVE ON *.* TO repl;
>     INSTALL PLUGIN rpl_semi_sync_source SONAME 'semisync_source.so';
>     SET GLOBAL rpl_semi_sync_source_enabled = ON, GLOBAL rpl_semi_sync_source_timeout = 2000"
$ mysql -u root -h 127.0.0.2 -e "
>     INSTALL PLUGIN rpl_semi_sync_replica SONAME 'semisync_replica.so';
>     SET GLOBAL rpl_semi_sync_replica_enabled = ON;
>     CHANGE REPLICATION SOURCE TO SOURCE_HOST = '127.0.0.1', SOURCE_USER = 'repl', SOURCE_PASSWORD = 'secret',
>         GET_SOURCE_PUBLIC_KEY = 1, SOURCE_AUTO_POSITION = 1;
>     START REPLICA"
$ sleep 2; mysql -u root shop -vvv -e "INSERT INTO orders VALUES (104, 1, '2026-03-14', 'open')" | grep OK
Query OK, 1 row affected (0.002 sec)
$ mysql -u root -N -e "SHOW STATUS LIKE 'Rpl_semi_sync_source_status'"
Rpl_semi_sync_source_status	ON
$ python -m mysql_servers kill 2
$ mysql -u root shop -vvv -e "INSERT INTO orders VALUES (105, 1, '2026-03-14', 'open')" | grep OK
Query OK, 1 row affected (2.001 sec)
$ mysql -u root -N -e "SHOW STATUS LIKE 'Rpl_semi_sync_source_status'"
Rpl_semi_sync_source_status	OFF
```

Order 105 waited two seconds and was then confirmed, although no replica has it. From then on the source is asynchronous, until a replica has caught up. No customer is told, and no error appears. PostgreSQL stops the shop to keep its promise, and MySQL drops the promise to keep the shop open. Both are sensible, but you must know which one you have, and in MySQL you must watch this status.

SQL Server's availability groups behave like MySQL here. (They were not run for this note.) A synchronous secondary [confirms when the log is on its disk](https://learn.microsoft.com/en-us/sql/database-engine/availability-groups/windows/availability-modes-always-on-availability-groups), and if it does not answer in time, the primary goes on without it. `REQUIRED_SYNCHRONIZED_SECONDARIES_TO_COMMIT = 1` makes it insist. So before you trust the word "synchronous" in any product, ask three questions. How far has the change come on the other side when the commit returns? What happens when the other side does not answer? And who tells me?

## What waiting does not solve

Synchronous replication protects confirmed orders against the loss of a machine, and nothing else. It copies a forgotten `WHERE` just as faithfully, so you still need [backups](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/01_backup_and_recovery_strategies.md). It does not decide who takes over, and it does not keep the old primary from coming back; that remains the work of [failover and fencing](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/02_master_standby_replication.md). And it says nothing about two sites that both write. If they are to agree before each commit, they need [a group with a majority](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/03_multi_master_replication.md).

For the bookshop I would take three servers: a primary and two standbys in buildings a few kilometers apart, with `ANY 1` and `on` for orders and payments, and `local` for everything that can be collected again. It costs half a millisecond per order, and the shop survives any single accident without breaking its word to Alice.

## Questions

<details>
<summary>1. The shop takes 25 orders per second at 30 euros on average. The asynchronous standby is usually 0.2 seconds behind, but during the nightly export 90 seconds. What does a crash cost in each case?</summary>

Usually $25\cdot0.2=5$ orders or 150 euros. During the export $25\cdot90=2250$ orders or 67,500 euros, if as many orders arrive at that hour. The average lag is of no use for this decision; you need the worst one. A synchronous standby alone would not solve it either, since the customers of that hour would then wait up to 90 seconds. The export has to become smaller, or the road wider.

</details>

<details>
<summary>2. A round trip takes 30 ms and <code>synchronous_commit</code> is <code>on</code>. A program inserts 1000 order lines, each in its own transaction. How long does it take, and what are two ways to make it faster without giving up safety?</summary>

About $1000\cdot30$ ms, or 30 seconds, plus the disks. If all lines are inserted in one transaction, only one commit waits, so the waiting shrinks to 30 ms. If they have to be separate, send them over 20 connections at the same time, which brings the time to about 1.5 seconds, as long as they do not need the same rows.

</details>

<details>
<summary>3. With <code>ANY 1 (standby1, standby2)</code> the primary dies. Standby 1 answers, standby 2 is unreachable. May you promote standby 1?</summary>

Not without a risk. The last orders may be only on standby 2, since either of them was enough for a confirmation. You can wait for standby 2, or accept a possible loss in order to open the shop. If you want to be able to promote whichever is left, every commit has to wait for both (`ANY 2`), and then one dead standby stops the shop.

</details>

<details>
<summary>4. During the cancelled wait order 106 was on the disk of the primary, and nobody could see it. Why does PostgreSQL hide it, instead of showing it at once?</summary>

If others could see it, they would act on it. The warehouse might send the book, and a report might count it. If the primary then burned and the standby took over, the order would never have existed there, although others had already relied on it. By hiding it until the standby has answered, PostgreSQL makes sure that everything anybody has seen also survives the failover. After the cancellation this no longer holds, hence the warning.

</details>
