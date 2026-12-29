# Introduction to Replication

On Saturday at noon the disk of the bookshop's database server dies. The last backup is from the night, so the orders of the morning are gone, and until the evening nobody can buy a book. With a second server that had followed every change of the first, the shop could have gone on after a minute or two.

A second server is useful on quiet days as well, because it can answer some of the questions. But then Alice places an order, looks at the page "my orders", and is told that there are none. Her order is on the first server, and the page has asked the second.

Both stories turn on the same two things: how a change gets from one server to the other, and how far behind the other one is. In this note we make a copy, watch a change on its way, and measure the distance.

## A copy that follows

The program [`standby.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/09_database_replication/standby.py) makes a second PostgreSQL server out of the first. All addresses that begin with 127 belong to your own computer, so two of them can play two machines.

<!-- run: postgres varies: /0\/[0-9A-F]+/ /rel \S+/ /\d{4}-\S+ \S+ UTC/ -->
```console
$ python -m standby
standby1 runs on 127.0.0.2 and follows 127.0.0.1
$ psql -c "INSERT INTO orders VALUES (104, 1, '2026-03-14', 'open')"
INSERT 0 1
$ sleep 0.5; psql -h 127.0.0.2 -c "SELECT * FROM orders WHERE customer_id = 1"
 order_id | customer_id | order_date |  status
----------+-------------+------------+-----------
      101 |           1 | 2025-01-10 | completed
      102 |           1 | 2025-01-12 | open
      104 |           1 | 2026-03-14 | open
(3 rows)
```

The order was written on the first server, and half a second later the second one has it. PostgreSQL calls the first server the **primary** and the copy a **standby**. MySQL says source and replica, older texts say master and slave, and all of them mean the same: one server takes the changes, the others follow.

The program has done two things. It has copied the files of the primary, and it has started a server on the copy which asks the primary for everything that happened since. Neither half is enough alone. A copy without the following is out of date a second later, and a server that only follows does not have the orders of last year. The commands are explained in the note on [primary and standby](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/02_master_standby_replication.md).

## What travels

The primary does not send its tables again and again. Before PostgreSQL changes a table, it writes the change to its [write-ahead log](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/07_crash_recovery_in_databases.md), so that it can repeat it after a crash. This log is already what a copy needs: every change, in the right order. The primary sends the log, and the standby does what a server does after a crash. It repeats the changes, only that it never comes to an end.

Here is one order in the log:

```console
$ from=$(psql -Atc "SELECT pg_current_wal_lsn()")
> psql -qc "INSERT INTO orders VALUES (105, 2, '2026-03-14', 'open')"
> TZ=UTC pg_waldump --path=pgdata/pg_wal --start=$from 2>/dev/null | cut -c 1-18,70-79,98-
rmgr: Heap        0/03000350 desc: INSERT off: 5, flags: 0x00, blkref #0: rel 1663/16384/16406 blk 0
rmgr: Btree       0/03000398 desc: INSERT_LEAF off: 5, blkref #0: rel 1663/16384/16415 blk 1
rmgr: Heap        0/030003D8 desc: LOCK xmax: 762, off: 2, infobits: [LOCK_ONLY, KEYSHR_LOCK], flags: 0x00, blkref #0: rel 1663/16384/16385 blk 0
rmgr: Transaction 0/03000410 desc: COMMIT 2026-12-29 10:58:16.072553 UTC
```

These are four records: a row in place 5 of page 0 of a certain file, an entry in the index, a lock that keeps the customer from being deleted at this moment, and the commit. (`cut` has removed a few columns.) Nothing says "orders" or "Bob". This is **physical** replication. The standby becomes the same down to the last byte, with all databases, all indexes and all dead rows. It follows that both servers need the [same major version and the same hardware architecture](https://www.postgresql.org/docs/18/warm-standby.html#STANDBY-PLANNING), and that you cannot leave out a table.

The number such as 0/03000350 is the place of the record in the log, counted in bytes since the beginning. It is called **log sequence number**, or LSN, and it is the ruler with which we shall measure.

The same log can also be translated back into rows. PostgreSQL has to write a little more for this, so the server needs a setting and a restart. A **replication slot** marks the place up to which somebody has read:

```console
$ psql -qc "ALTER SYSTEM SET wal_level = logical" && pg_ctl restart -w -l postgres.log > restart.log
$ psql -Atqc "SELECT 'slot ' || slot_name FROM pg_create_logical_replication_slot('look', 'test_decoding')"
slot look
$ psql -qc "INSERT INTO orders VALUES (106, 3, '2026-03-14', 'open')"
$ psql -Atc "SELECT data FROM pg_logical_slot_get_changes('look', NULL, NULL)" | sed 's/[0-9]*$//'
BEGIN
table public.orders: INSERT: order_id[integer]:106 customer_id[integer]:3 order_date[date]:'2026-03-14' status[character varying]:'open'
COMMIT
$ psql -Atqc "SELECT pg_drop_replication_slot('look')"
```

This is **logical** replication. A row with names and values can go to another major version, to a server that wants only two of the tables, or to a search index. But only rows come along. PostgreSQL 18 sends [no `CREATE TABLE`, no `ALTER TABLE` and no sequences](https://www.postgresql.org/docs/18/logical-replication-restrictions.html); you have to change the schema on both sides yourself. MySQL's binary log also holds [rows by default](https://dev.mysql.com/doc/refman/9.7/en/replication-formats.html). Its older format, now deprecated, sends the SQL statements and lets the replica run them again. That is short, but a statement with `UUID()` or `RAND()` gives [another result there](https://dev.mysql.com/doc/refman/9.7/en/replication-rbr-safe-unsafe.html).

Use physical replication for a server that shall take over when the first one dies. Use logical replication if the other side is meant to be different.

## Five stations

A change passes five stations, and at each of them it can wait. It is in the log of the primary, then it is sent, written and flushed to the disk of the standby, and at last replayed, which means put into the tables where a query can see it. To look at a change on its way, we stop the last step. `A` is connected to the primary, `B` goes over to the standby.

```text
B> \c - - 127.0.0.2
You are now connected to database "shop" as user "shop" on host "127.0.0.2" at port "5432".
B> SELECT pg_wal_replay_pause();
 pg_wal_replay_pause
---------------------

(1 row)
A> INSERT INTO orders VALUES (107, 1, '2026-03-14', 'open');
INSERT 0 1
A> SELECT pg_sleep(0.5);
 pg_sleep
----------

(1 row)
A> SELECT pg_wal_lsn_diff(pg_current_wal_lsn(), sent_lsn) AS to_send, pg_wal_lsn_diff(sent_lsn, flush_lsn) AS to_disk, pg_wal_lsn_diff(flush_lsn, replay_lsn) > 0 AS to_replay FROM pg_stat_replication;
 to_send | to_disk | to_replay
---------+---------+-----------
       0 |       0 | t
(1 row)
B> SELECT count(*) FROM orders WHERE order_id = 107;
 count
-------
     0
(1 row)
B> SELECT pg_wal_replay_resume(), pg_sleep(0.5);
 pg_wal_replay_resume | pg_sleep
----------------------+----------
                      |
(1 row)
B> SELECT count(*) FROM orders WHERE order_id = 107;
 count
-------
     1
(1 row)
```

The view `pg_stat_replication` on the primary knows how far each standby has come. While the replay was stopped, order 107 was on the disk of the standby. If the primary had burned down at that moment, the order would have survived. And still nobody could see it there. *Safe* and *visible* are two different things, and "is the standby up to date?" is really two questions. How long a `COMMIT` waits for either of them is the subject of the note on [synchronous and asynchronous replication](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/04_synchronous_vs_asynchronous_replication.md). So far nothing waits: PostgreSQL and MySQL answer "committed" without asking the copy.

## How far behind?

The distance between the two servers is called **lag**. The program [`lag.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/09_database_replication/lag.py) writes 20 small deliveries per second to a table of stock movements, stops the replay for ten seconds, and later stops writing. Every two seconds it asks both servers.

<!-- run: postgres varies: number -->
```console
$ python -m lag
               bytes that wait for              seconds since the
second      sending   disk there      replay    last replayed commit
     2            0            0           0        0.0
     4            0            0           0        0.0
     6            0            0           0        0.0   replay stops
     8            0            0  10,922,176        2.0
    10            0            0  21,836,104        4.0
    12            0            0  32,749,992        6.0
    14            0            0  43,672,168        8.0
    16            0            0  54,586,152       10.0   replay goes on
    18            0            0           0        0.0
    20            0            0           0        0.0
    22            0            0           0        0.1   no more writes
    24            0            0           0        2.1
    26            0            0           0        4.1
    28            0            0           0        6.1
    30            0            0           0        8.1
the replay of the backlog ran at 318 MB per second
```

![Lag in bytes and in seconds. Both grow while the replay is stopped. After the last write the bytes stay at 0, but the seconds grow again](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/09_database_replication/01_intro_to_replication_lag.svg)

Up to second 22 both rulers tell the same story. The primary writes 5.5 MB of log per second, so ten seconds are 55 MB. After that nobody writes any more, and the last column begins to grow although nothing is missing. It says how old the last replayed commit is, and on a quiet Sunday night that can be hours. An alarm on this number wakes you up for nothing. Bytes do not have this fault, but they do not say by themselves whether 50 MB are much. Divide them by the rate at which the primary writes: here 50 MB are 9 seconds, in a shop that writes 100 kB per second they are more than 8 minutes. If you want honest seconds, let a job write the current time into a small table every few seconds and read it on the standby.

The opposite mistake is worse. A standby can only compare what it has received with what it has replayed. If the cable is broken, both are equal, and it believes that it is up to date. So measure on the primary, and raise the alarm also when a standby is missing from `pg_stat_replication`.

## Where lag comes from, and how it ends

The three columns of bytes point to the cause. If bytes wait to be sent, the network is too slow for the log, or the connection is gone. If they wait for the disk, look at the disk of the standby. If they wait for the replay, the standby has too little power, or a long report keeps it from going on, or both compete for the same disk. PostgreSQL replays with one process, however many clients have written at the same time on the primary.

In the experiment the backlog of 55 MB was gone in a fraction of a second, since the pages were in memory and hardly anything else was going on. In general the standby has to work it off while new changes keep coming. Let the primary write $w$ bytes per second and the standby replay at most $r$. After an interruption of $D$ seconds the backlog is $wD$, and it shrinks by $r-w$ per second. So catching up takes

$$
T=\frac{wD}{r-w} .
$$

Suppose that the standby was away for an hour, and that it can replay 40 MB per second. If the primary writes 5 MB per second, $T=3600\cdot5/35\approx510$ s, less than nine minutes. If it writes 30 MB per second, $T=3600\cdot30/10=10{,}800$ s, three hours, in which every answer of the standby is out of date and a crash of the primary costs more than usual. At 40 MB per second it never catches up. So a standby that keeps pace on normal days is not enough. It needs a reserve.

## Reading your own orders

How often does Alice miss her own order? [`read_your_writes.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/09_database_replication/read_your_writes.py) places 400 orders, waits a moment after each, and looks for it on a standby. One standby is next door. The other is at the end of a road of 2 ms, which is the time that light needs for 400 km of glass fiber, at 200,000 km per second.

```console
$ python -m read_your_writes
orders out of 400 that the standby does not know yet
pause (ms)   next door   400 km away
      0          256           400
    0.1          164           400
    0.2           82           400
    0.5            4           399
      1           25           393
      2            6           357
    2.5           17           222
      3            0             3
      5            0             2
     10            0             1
position           0             0
  waited      0.5 ms        2.5 ms
```

![Share of orders that the standby does not know yet, against the pause between writing and reading, for a standby next door and one 400 km away](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/09_database_replication/01_intro_to_replication_reading.svg)

A program that asks immediately misses most of its orders, even next door. After a millisecond the near standby knows nearly all of them, the distant one almost none. And no pause is safe. A few orders come late even after several milliseconds, because some other work got in between, and during a backlog all of them are late.

There are better ways than hoping. The simplest is not to ask. The program knows the order that it has just written, or gets it back with `INSERT ... RETURNING`, and can show it. The second is to send every question that must be current to the primary, for example the questions of customers who have written something in the last minute, and only the rest to the standby. The third is exact. After the commit, ask the primary for the position in its log, and let the standby answer only when it has replayed that far:

```text
SELECT pg_current_wal_flush_lsn();        -- on the primary, after the commit
SELECT pg_last_wal_replay_lsn() >= $1;    -- on the standby, with that position, until it says true
```

The last two lines of the output come from this method. No order was missing, and the wait was about as long as the road. PostgreSQL 19 has a command for the second line, [`WAIT FOR LSN`](https://www.postgresql.org/docs/19/sql-wait.html), and MySQL has the function `WAIT_FOR_EXECUTED_GTID_SET`.

If there are several standbys, a customer can also travel back in time. The first page comes from a standby that has the order, the next page from one that has not. Keep each customer on the same standby, or take the position along. The promises "you see your own writes" and "you never go back" have names, which are explained in the note on [eventual consistency](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/07_eventual_consistency.md).

## What copies do not give you

Copies do not make writing faster, since every server has to carry out every change. Let a server manage $c$ operations per second, and let the shop need $R$ reads and $W$ writes per second. Then each of $n$ servers has room for $c-W$ reads, and we need

$$
n\ge\frac{R}{c-W} .
$$

With $c=10{,}000$, $R=30{,}000$ and $W=2{,}000$ four servers are enough. With $W=8{,}000$ we need 15, and with $W=10{,}000$ no number of copies helps. The data must be divided then, so that each server gets only a part of the writes. That is [sharding](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/03_sharding.md).

They are no way back either. If somebody forgets the `WHERE` in a `DELETE`, the standby deletes the same rows a millisecond later. Replication protects against the loss of a machine, not against a wrong command. For that you need a [backup and the log since then](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/01_backup_and_recovery_strategies.md).

And they do not take over by themselves. When the first server dies, the copy goes on waiting for it. Somebody has to decide that it takes over, and make sure that the old one stays silent. The note on [primary and standby](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/02_master_standby_replication.md) goes through it step by step. If both shall write all the time, read about [several primaries](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/03_multi_master_replication.md) first, because that is harder than it sounds.

It helps to give every copy one job. The standby that shall take over has to be close and must not be busy with anything else. The one for the monthly reports may be an hour behind. The one in another city is there for the day when the building burns.

<!-- run: postgres -->
```console
$ python -m standby stop && pg_ctl stop -m fast > stop.log
```

## Questions

<details>
<summary>1. On the standby, received and replayed position are equal, and still an order from an hour ago is missing. What has happened, and which number would have told you?</summary>

The connection to the primary has been broken for at least an hour. The standby has replayed everything that it has received, and it cannot know what it has not received. On the primary the standby is missing from `pg_stat_replication`, or, if it has a replication slot, the distance between `pg_current_wal_lsn()` and the `restart_lsn` of the slot has grown for an hour.

</details>

<details>
<summary>2. Why can you not make the copy with <code>cp -r</code> while the server is running?</summary>

Copying takes minutes, and the files change meanwhile. The file of `orders` may come from 12:00 and the file of its index from 12:03, so the index points to rows that the copy does not have. A base backup is also made of files from different moments. But it notes the position in the log at which it began, and the standby replays all changes from there. When it has passed the position at which the copying ended, every file has reached the same state. Before that it lets nobody in.

</details>

<details>
<summary>3. The import of the new catalog writes 60 GB of log between 2 and 3 o'clock at night. The standby can replay 10 MB per second, and for the rest of the night the primary writes 1 MB per second. When is the standby up to date again?</summary>

From 2 to 3 o'clock 60,000 MB arrive and at most 36,000 MB are replayed, so 24,000 MB are left. After that the backlog shrinks by 9 MB per second, which takes $24000/9\approx2667$ s, or 44 minutes. At about 3:45 the reports can start. The network is a condition of its own: 60 GB in an hour are 17 MB per second.

</details>

<details>
<summary>4. You want to move from PostgreSQL 17 to 18 with a downtime of a few seconds. Which kind of replication helps, and what do you have to do by hand?</summary>

Logical replication, because a physical standby must have the same major version. Create the schema on the new server, let it copy the tables and follow the changes, and switch the application over when the lag is 0. You have to set the sequences to a value beyond the largest number in use, since PostgreSQL 17 does not send them, and nobody may change the schema in the meantime. Every table needs a primary key, so that an `UPDATE` finds its row on the other side.

</details>
