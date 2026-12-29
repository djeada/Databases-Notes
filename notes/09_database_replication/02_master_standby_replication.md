# Primary and Standby

The bookshop has one database server that takes all orders. A second one follows it, so that the shop survives the death of the first. That is a promise about one bad Saturday, and most of the work lies in the days before it. The copy must have been made, it must have kept pace, somebody must know the commands, and the old server must not come back at the wrong moment and go on selling.

In this note we build a standby, take it away for a while, kill the primary, let the standby take over, and bring the dead server back. Everything runs on one computer. 127.0.0.1 is the first server and 127.0.0.2 the second. PostgreSQL says **primary** and **standby** where older texts say master and slave. How changes travel and how lag is measured is explained in the [introduction](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/01_intro_to_replication.md).

## Building the standby

The standby reads the whole log of the primary and with it every secret in the database. So it gets a login of its own, which may do this and nothing else:

<!-- run: postgres -->
```sql
CREATE ROLE replicator LOGIN REPLICATION PASSWORD 'secret';
SELECT name, setting FROM pg_settings
WHERE name IN ('wal_level', 'max_wal_senders', 'max_replication_slots', 'hot_standby');
```
```text
CREATE ROLE
         name          | setting
-----------------------+---------
 hot_standby           | on
 max_replication_slots | 10
 max_wal_senders       | 10
 wal_level             | replica
(4 rows)
```

These are the defaults of PostgreSQL 18, and they are enough. Between two real machines the primary also has to listen on the network (`listen_addresses`), and its file `pg_hba.conf` needs a line for the standby such as `hostssl replication replicator 10.0.0.12/32 scram-sha-256`. The word `hostssl` admits encrypted connections only, so `ssl` must be on; a standby that comes without encryption is turned away. The password belongs in the file `~/.pgpass` of the standby, not in a script.

One command makes the copy, a second one starts it:

```console
$ pg_basebackup --dbname="host=127.0.0.1 user=replicator application_name=standby1" \
>     --pgdata=standby --write-recovery-conf --create-slot --slot=standby1 --checkpoint=fast
$ pg_ctl start -w -D standby -l standby.log -o "-h 127.0.0.2 -k ''" | tail -1
server started
$ ls standby/standby.signal && grep -o -E "^primary_[a-z_]*|host=[0-9.]*|application_name=\w*|= 'standby1'" standby/postgresql.auto.conf
standby/standby.signal
primary_conninfo
host=127.0.0.1
application_name=standby1
primary_slot_name
= 'standby1'
$ psql -c "SELECT application_name, state, sync_state FROM pg_stat_replication"
 application_name |   state   | sync_state
------------------+-----------+------------
 standby1         | streaming | async
(1 row)
$ psql -h 127.0.0.2 -c "DELETE FROM orders"
ERROR:  cannot execute DELETE in a read-only transaction
```

`pg_basebackup` copies the running primary together with the log that is written meanwhile. Do not copy the files with `cp` or `rsync` instead; they would come from different moments. With `--checkpoint=fast` the copy begins at once. Without it, it waits for a gentle checkpoint, which took a minute and a half on this small database.

`--write-recovery-conf` turns the copy into a standby. It creates the empty file `standby.signal`, and it writes into `postgresql.auto.conf` how the primary is reached. As long as `standby.signal` exists, the server follows, answers questions and refuses every change.

## A slot, and what it costs

The primary throws old log files away when it no longer needs them for its own recovery. If the standby is switched off for an hour, a part that it has not read may be gone when it returns, and then it has to be built again from the beginning. The **replication slot** prevents that. It is a bookmark on the primary, and nothing after the bookmark is deleted. Let us switch off the standby and import a big catalog:

<!-- run: postgres varies: number -->
```console
$ pg_ctl stop -w -D standby | tail -1
server stopped
$ psql -qc "CREATE TABLE catalog AS SELECT i, repeat('x', 200) AS line FROM generate_series(1, 500000) i" -c "CHECKPOINT"
$ psql -c "SELECT slot_name, active, wal_status, pg_size_pretty(pg_wal_lsn_diff(pg_current_wal_lsn(), restart_lsn)) AS kept FROM pg_replication_slots"
 slot_name | active | wal_status |  kept
-----------+--------+------------+--------
 standby1  | f      | reserved   | 126 MB
(1 row)
```

The primary keeps the log and will go on keeping it, for a standby that may never come back. A shop that writes 50 GB of log per hour and has 200 GB free stands still after four hours, because of a server that nobody uses. In this way a copy can kill its original. So watch `kept`, drop the slot of a standby that is gone for good, and set a limit:

```console
$ psql -qc "ALTER SYSTEM SET max_slot_wal_keep_size = '64MB'" -Atc "SELECT pg_reload_conf()"
t
$ psql -qc "INSERT INTO catalog SELECT i, repeat('x', 200) FROM generate_series(1, 100000) i" -c "CHECKPOINT"
$ psql -c "SELECT slot_name, wal_status, invalidation_reason FROM pg_replication_slots"
 slot_name | wal_status | invalidation_reason
-----------+------------+---------------------
 standby1  | lost       | wal_removed
(1 row)
$ pg_ctl start -w -D standby -l standby.log -o "-h 127.0.0.2 -k ''" | tail -1
server started
$ sleep 1; grep -o "FATAL.*" standby.log | tail -1
FATAL:  could not start WAL streaming: ERROR:  can no longer access replication slot "standby1"
```

Now the limit has been exceeded. The disk is safe, and the standby is lost: it can still answer questions, with data that no longer change, but it will never catch up. So choose the limit as large as the disk allows, and raise the alarm long before. 64 MB are only for this experiment. The older setting `wal_keep_size` keeps a fixed amount for everybody, without knowing who needs it. `max_wal_size` has nothing to do with standbys; it decides how often a checkpoint comes.

We build the standby again, this time with the program from the introduction, which runs the same commands.

```console
$ pg_ctl stop -w -D standby | tail -1; rm -r standby
server stopped
$ psql -Atqc "SELECT pg_drop_replication_slot('standby1')" -c "ALTER SYSTEM RESET max_slot_wal_keep_size" -c "SELECT pg_reload_conf()"
t
$ python -m standby
standby1 runs on 127.0.0.2 and follows 127.0.0.1
```

## Reports against replay

The standby may answer questions meanwhile, and long reports are tempting. But they can collide with the replay. Suppose that a report on the standby needs the old versions of some rows, while `VACUUM` on the primary has removed them. The standby is told to remove them too. It waits for the report, by default up to 30 seconds, and during this time it falls behind. Here we allow it only three seconds:

<!-- run: postgres -->
```console
$ psql -h 127.0.0.2 -Atqc "ALTER SYSTEM SET max_standby_streaming_delay = '3s'" -c "SELECT pg_reload_conf()"
t
```

```text
B> \c - - 127.0.0.2
You are now connected to database "shop" as user "shop" on host "127.0.0.2" at port "5432".
B> SELECT count(*), pg_sleep(20) FROM products;
(B waits)
A> UPDATE products SET stock = stock + 1;
UPDATE 3
A> VACUUM products;
VACUUM
A> SELECT pg_sleep(5);
(A waits)
(B goes on)
ERROR:  canceling statement due to conflict with recovery
DETAIL:  User query might have needed to see row versions that must be removed.
```

The report of `B` was cancelled. You have to choose. A long `max_standby_streaming_delay` lets reports finish and lets the standby grow old. A short one does the opposite. With `hot_standby_feedback = on` the standby tells the primary which rows it still needs. In a second trial with this setting the report got its answer, and `VACUUM` on the primary said "3 are dead but not yet removable". So the reports survive, but the primary cannot clean up its tables as long as the longest report runs, and they [grow](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/12_write_performance_vacuum_and_bloat.md). For a server that shall take over, keep the delay short, and give the reports a standby of their own.

## Saturday

The accident begins harmlessly. A cable fails, and the standby no longer hears anything. We play that by taking away the address of the primary from it. The shop has not noticed and confirms Alice's order 105. Then the power fails.

```console
$ psql -qc "INSERT INTO orders VALUES (104, 1, '2026-03-14', 'open')"; sleep 0.5
$ psql -h 127.0.0.2 -Atqc "ALTER SYSTEM SET primary_conninfo = ''" -c "SELECT pg_reload_conf()"; sleep 0.5
t
$ psql -c "INSERT INTO orders VALUES (105, 1, '2026-03-14', 'open')"
INSERT 0 1
$ pg_ctl stop -w -m immediate | tail -1
server stopped
```

`-m immediate` is as close as we come to pulling the plug: the server stops without saying goodbye to anybody. The standby does not take over by itself. It waits, politely and forever, until somebody promotes it:

```console
$ psql -h 127.0.0.2 -Atc "SELECT pg_is_in_recovery()"
t
$ psql -h 127.0.0.2 -Atc "SELECT pg_promote()"
t
$ psql -h 127.0.0.2 -c "INSERT INTO orders VALUES (106, 2, '2026-03-14', 'open')" -c "SELECT * FROM orders WHERE order_id > 103"
INSERT 0 1
 order_id | customer_id | order_date | status
----------+-------------+------------+--------
      104 |           1 | 2026-03-14 | open
      106 |           2 | 2026-03-14 | open
(2 rows)
```

The shop is open again, and Bob has order 106. Order 105 is missing. Alice has a confirmation for an order that this server has never heard of. PostgreSQL has made no mistake here; without further settings it confirms an order as soon as the *first* server has it. What it costs to promise more is the subject of the note on [synchronous replication](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/04_synchronous_vs_asynchronous_replication.md). If there are several standbys, promote the one that has received most. `pg_last_wal_receive_lsn()` tells you which one that is.

The programs still have to find the new primary. The libraries built on libpq accept several addresses and can look for the server that takes changes. No configuration has to be changed on that Saturday:

```console
$ psql "host=127.0.0.1,127.0.0.2 target_session_attrs=read-write" -Atc "SELECT inet_server_addr()"
127.0.0.2
```

Others use a proxy, a virtual address or a DNS entry that is moved. Whatever it is, somebody has to move it, and it has to be tested before.

## The dead server returns

An hour later the power is back, and the old primary starts, as servers do. It finds its data in order and knows nothing of the past hour. A program with an old address sends it an order of Carol:

```console
$ pg_ctl restart -w -l postgres.log 2>&1 | tail -1
server started
$ psql -c "INSERT INTO orders VALUES (106, 3, '2026-03-14', 'open')"
INSERT 0 1
$ for server in 127.0.0.1 127.0.0.2; do psql -h $server -c "SELECT * FROM orders WHERE order_id > 103"; done
 order_id | customer_id | order_date | status
----------+-------------+------------+--------
      104 |           1 | 2026-03-14 | open
      105 |           1 | 2026-03-14 | open
      106 |           3 | 2026-03-14 | open
(3 rows)

 order_id | customer_id | order_date | status
----------+-------------+------------+--------
      104 |           1 | 2026-03-14 | open
      106 |           2 | 2026-03-14 | open
(2 rows)
```

There are two primaries, and there are two orders with the number 106. Each server is in perfect order for itself, and nobody gets an error. This is called **split brain**, and every minute makes it harder to repair, because two histories cannot be joined by a program that does not know what they mean.

![Two servers and time. Until the cable fails both have the same history. Then server 1 gets order 105 and later Carol's order 106, while server 2 is promoted and gets Bob's order 106. pg_rewind throws away the part that only server 1 has](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/09_database_replication/02_master_standby_replication_fork.svg)

So the first step of every takeover is to make sure that the old primary is silent, *before* the new one is promoted. This is called **fencing**. Switch off the machine through its remote control, take away its network or its disk, or stop the virtual machine. "It does not answer, so it is dead" is not enough, since a server behind a broken cable does not answer either and goes on selling on the other side.

## Rewinding the old primary

The old server is needed again as the new standby. It cannot simply follow, because its log contains things that the new primary's does not. PostgreSQL gives each history a number, the **timeline**, and a promotion begins a new one. `pg_rewind` looks for the point at which the timelines parted, and replaces every page that has changed since then by the page of the new primary:

<!-- run: postgres varies: lsn -->
```console
$ pg_ctl stop -w -m fast | tail -1
server stopped
$ pg_rewind --target-pgdata=pgdata --source-server="host=127.0.0.2 user=shop dbname=shop application_name=server1" --write-recovery-conf
pg_rewind: servers diverged at WAL location 0/E00AC00 on timeline 1
pg_rewind: rewinding from last common checkpoint at 0/D000080 on timeline 1
pg_rewind: Done!
$ psql -h 127.0.0.2 -c "SELECT * FROM pg_create_physical_replication_slot('standby1')"
 slot_name | lsn
-----------+-----
 standby1  |
(1 row)
$ pg_ctl start -w -l postgres.log -o "-h 127.0.0.1 -k $PGHOST" | tail -1; sleep 1
server started
$ psql -c "SELECT pg_is_in_recovery()" -c "SELECT * FROM orders WHERE order_id > 103"
 pg_is_in_recovery
-------------------
 t
(1 row)

 order_id | customer_id | order_date | status
----------+-------------+------------+--------
      104 |           1 | 2026-03-14 | open
      106 |           2 | 2026-03-14 | open
(2 rows)
$ psql -h 127.0.0.2 -c "SELECT application_name, state FROM pg_stat_replication" -c "SELECT slot_name, active FROM pg_replication_slots"
 application_name |   state
------------------+-----------
 server1          | streaming
(1 row)

 slot_name | active
-----------+--------
 standby1  | t
(1 row)
```

Server 1 is a standby now, and server 2 the primary. Most pages did not have to be copied, which counts when the database has 500 GB. The orders 105 and Carol's 106 are gone for good. If somebody might want them, copy the folder *before* the rewind, start the copy apart from the network, and compare the tables.

Two details are easy to miss. `pg_rewind` works only if the server has kept track of all changed pages. The checksums that PostgreSQL 18 switches on by default do that; older clusters need `wal_log_hints = on`, set before the accident. And it copies the configuration of the new primary, including the name of a slot that exists only on the server that has died. In a first attempt without the third command the old server started, showed the right orders, and did not follow at all. A new slot holds nothing yet, as the empty `lsn` shows. It begins to keep the log with the first connection, or at once if you give `true` as a second argument.

A planned change of roles is much gentler. Stop the primary properly. It waits until the standbys that are connected have received everything, so nothing is lost, and after `pg_promote()` on the other side it can follow without a rewind. Practise this on an ordinary Tuesday, because then you know that the address, the slot and the passwords are right in both directions.

<!-- run: postgres -->
```console
$ pg_ctl stop -w -m fast | tail -1; pg_ctl stop -w -m fast -D standby | tail -1
server stopped
server stopped
```

## Who decides?

At three in the morning nobody reads the alarm. Can the standby promote itself when it has not heard from the primary for a while? With two servers it cannot know whether the other one is dead or the cable is. If it takes over in the second case, we have two primaries. If both keep still, the shop is closed.

A third party helps, and usually it is a small store such as etcd that runs on three or five machines and answers only while [more than half](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/06_cap_theorem.md) of them agree. [Patroni](https://patroni.readthedocs.io/en/latest/) works that way. (It was not run for this note.) The primary holds a lock there that expires after 30 seconds, and [renews it about every 10 seconds](https://patroni.readthedocs.io/en/latest/watchdog.html). If it cannot, it stops its own PostgreSQL. When the lock has expired, the standbys choose the best of them, and that one takes the lock and is promoted. A watchdog, a device that resets the machine when nobody calms it in time, covers the case that Patroni itself hangs, so the old primary is silent before the new one speaks.

This also tells you how long it takes. The primary has renewed the lock at most 10 seconds before it dies, so it takes between 20 and 30 seconds until the lock expires. The election, the promotion and the new connections need a few more. With a lock of 10 seconds the shop would open sooner, but then ten seconds of network trouble are enough for a takeover that nobody needed.

Two terms help in such decisions. The **recovery time objective** says how long the shop may be closed, the **recovery point objective** how much confirmed work may be lost. They are independent. Patroni improves the first and does nothing for the second, since order 105 is just as lost when a program does the promoting.

## The same in MySQL

MySQL calls the two servers source and replica. It numbers its transactions instead of measuring bytes: each gets a **GTID**, made of the identity of the server and a running number. A replica then does not need a position. It says which transactions it has, and gets the others. We start a second, empty server and connect it:

<!-- run: mysql varies: /[0-9a-f-]{36}/ -->
```sql
CREATE USER repl IDENTIFIED BY 'secret';
GRANT REPLICATION SLAVE ON *.* TO repl;
INSERT INTO orders VALUES (104, 1, '2026-03-14', 'open');
```

```console
$ python -m mysql_servers 1
server 2 runs on 127.0.0.2
$ mysql -u root -h 127.0.0.2 -e "
>     CHANGE REPLICATION SOURCE TO SOURCE_HOST = '127.0.0.1', SOURCE_USER = 'repl', SOURCE_PASSWORD = 'secret',
>         GET_SOURCE_PUBLIC_KEY = 1, SOURCE_AUTO_POSITION = 1;
>     SET GLOBAL super_read_only = ON; START REPLICA"
$ have=$(mysql -u root -N -e "SELECT @@global.gtid_executed"); echo $have
> mysql -u root -h 127.0.0.2 -t -e "SELECT WAIT_FOR_EXECUTED_GTID_SET('$have', 5) AS timed_out; SELECT * FROM shop.orders WHERE order_id > 102"
765768e5-0376-11f2-92ce-2ad1998df420:1-12
+-----------+
| timed_out |
+-----------+
|         0 |
+-----------+
+----------+-------------+------------+-----------+
| order_id | customer_id | order_date | status    |
+----------+-------------+------------+-----------+
|      103 |           2 | 2025-01-12 | completed |
|      104 |           1 | 2026-03-14 | open      |
+----------+-------------+------------+-----------+
```

The replica was empty and has fetched every transaction since the first. That works because the binary log of this young server is complete. For an old one you begin with a dump or a clone, which brings along the list of the transactions that it contains. A MySQL replica is an ordinary server that would take changes from anybody, so `super_read_only` is not a decoration. Forget it, and someone will write there.

After an accident the numbers say exactly what is missing. We stop the replica, add an order at the source, and subtract:

```console
$ mysql -u root -h 127.0.0.2 -e "STOP REPLICA"
$ mysql -u root shop -e "INSERT INTO orders VALUES (105, 1, '2026-03-14', 'open')"
$ all=$(mysql -u root -N -e "SELECT @@global.gtid_executed")
> mysql -u root -h 127.0.0.2 -t -e "SELECT GTID_SUBTRACT('$all', @@global.gtid_executed) AS missing"
+-----------------------------------------+
| missing                                 |
+-----------------------------------------+
| 765768e5-0376-11f2-92ce-2ad1998df420:13 |
+-----------------------------------------+
$ python -m mysql_servers stop 2
```

One transaction, and its number. `mysqlbinlog` prints what is in it, if the disk of the old source can still be read.

## Questions

<details>
<summary>1. The monitoring shows a standby with state "streaming" and 0 bytes of lag. What else would you check before you rely on it for Saturday?</summary>

Whether it can really take over. Are its settings and its hardware good enough for the full load? Does `pg_hba.conf` on it let the applications in? Does it have a password file with which the old primary could follow it later? Do the programs find it, and is a second standby there, so that the shop is not without a copy after the takeover? The only convincing check is a planned change of roles.

</details>

<details>
<summary>2. A shop writes 6 GB of log per hour, and the disk of the primary has 300 GB free. Somebody takes the standby away on Friday at 18:00 and forgets its slot. When does the shop stop, and what do you set <code>max_slot_wal_keep_size</code> to?</summary>

After $300/6=50$ hours, on Sunday at 20:00, when nobody is looking. A limit of about 200 GB leaves room for other needs of the disk and still lets a standby return after 33 hours. An alarm at 50 GB comes after eight hours, early enough to do something about it.

</details>

<details>
<summary>3. Why is it not enough that the new primary knows that it is the only one?</summary>

Because the danger comes from the other side. The old primary does not know that it has been replaced, and the programs that still reach it get their orders confirmed. Something has to act on the old server or on the way to it: its power, its network, or a lock that it must renew in order to go on.

</details>

<details>
<summary>4. A second standby gets its log from the first one instead of the primary, to save traffic. What happens to it when the first standby is promoted, and what when the first standby dies?</summary>

If the first is promoted, the second follows it onto the new timeline, because `recovery_target_timeline` is `latest` by default. If the first dies, the second hears nothing any more, although the primary is alive. It has to be told a new address in `primary_conninfo`, and its slot must exist there. In a chain every link can break. Also, the primary does not see the second standby at all, neither in `pg_stat_replication` nor for synchronous replication.

</details>
