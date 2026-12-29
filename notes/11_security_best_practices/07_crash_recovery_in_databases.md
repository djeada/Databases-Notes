# Crash Recovery and the Write-Ahead Log

A database server is killed in the middle of its work. It gets no warning and no chance to tidy up. Some of the changed pages were already on the disk, most were only in memory, and one customer's transaction was half done. A second later the server is started again, and all confirmed data are there, while the half transaction has left no trace.

This note shows how that is possible. We kill a PostgreSQL server ourselves, look at what is on the disk, and read the log from which it is repaired. After that we shall see why the *order* of the writes decides everything, how long a recovery takes, and what it cannot repair.

## The accident

First we restart the server so that its messages go to a file, and ask for a `CHECKPOINT`. This writes all changed pages to the disk and gives us a clean start:

<!-- run: postgres varies: time number lsn -->
```console
$ pg_ctl restart --silent --log server.log
$ psql -c "CREATE EXTENSION pageinspect" -c "CHECKPOINT"
CREATE EXTENSION
CHECKPOINT
```

Now two new customers register. Emil's transaction stays open, Dora's is committed:

<!-- run: postgres -->
```text
B> BEGIN;
BEGIN
B> INSERT INTO customers VALUES (5, 'Emil', 'emil@example.com');
INSERT 0 1
A> INSERT INTO customers VALUES (4, 'Dora', 'dora@example.com');
INSERT 0 1
```

Dora has been told that she is a customer. Where is she? We count how often her address appears in the file of the table, and then in the file of the log:

```console
$ grep -ao dora@example.com $PGDATA/$(psql -Atc "SELECT pg_relation_filepath('customers')") | wc -l
0
$ grep -ao dora@example.com $PGDATA/pg_wal/000000010000000000000001 | wc -l
2
$ grep -ao emil@example.com $PGDATA/pg_wal/000000010000000000000001 | wc -l
2
```

The table's file does not know her. The changed page is only in the memory of the server. But the **write-ahead log** has her address twice, once for the row and once for the index of addresses, and it has Emil's too, although nobody has confirmed him. At this moment we kill the server with signal 9, which ends a process at once, and start it again:

<!-- run: postgres varies: time number lsn /PID: \d+/ -->
```console
$ kill -9 $(head -1 $PGDATA/postmaster.pid); sleep 1
$ pg_ctl restart --silent --log server.log
pg_ctl: old server process (PID: 34) seems to be gone
starting server anyway
$ sed -n '/interrupted/,$p' server.log | cut -d ' ' -f 5- | cut -c 1-100
LOG:  database system was interrupted; last known up at 2026-12-29 10:42:56 UTC
LOG:  database system was not properly shut down; automatic recovery in progress
LOG:  redo starts at 0/1C45240
LOG:  invalid record length at 0/1C456F0: expected at least 24, got 0
LOG:  redo done at 0/1C456C8 system usage: CPU: user: 0.00 s, system: 0.00 s, elapsed: 0.00 s
LOG:  checkpoint starting: end-of-recovery immediate wait
LOG:  checkpoint complete: wrote 3 buffers (0.0%), wrote 3 SLRU buffers; 0 WAL file(s) added, 0 remo
LOG:  database system is ready to accept connections
$ psql -c "SELECT * FROM customers ORDER BY customer_id"
 customer_id | name  |       email
-------------+-------+-------------------
           1 | Alice | alice@example.com
           2 | Bob   | bob@example.com
           3 | Carol | carol@example.com
           4 | Dora  | dora@example.com
(4 rows)
```

Dora is there, Emil is not. The server has noticed that it had not been shut down properly, and between "redo starts" and "redo done" it has repaired itself. The message about the "invalid record length" is not an error. It is how the end of the log looks: the server reads record after record, until it finds something that is not one.

## Reading the log

PostgreSQL comes with a program that prints the log. We ask for the part that was replayed, from the start of the redo to its end, and cut off some columns:

<!-- run: postgres varies: time number lsn -->
```console
$ TZ=UTC pg_waldump --start $(grep -oP 'redo starts at \K\S+' server.log) \
>   --end $(grep -oP 'invalid record length at \K[^:]+' server.log) $PGDATA/pg_wal/000000010000000000000001 |
>   sed -E 's/rmgr: //; s/len .*\/ +([0-9]+), tx: +/\1 bytes, tx /; s/prev.*desc: //; s/, flags: 0x00//' | cut -c 1-116
XLOG        30 bytes, tx 0, lsn: 0/01C45240, CHECKPOINT_REDO wal_level replica
Standby     50 bytes, tx 0, lsn: 0/01C45260, RUNNING_XACTS nextXid 762 latestCompletedXid 761 oldestRunningXid 762
XLOG        114 bytes, tx 0, lsn: 0/01C45298, CHECKPOINT_ONLINE redo 0/1C45240; tli 1; prev tli 1; fpw true; wal_lev
Heap        310 bytes, tx 762, lsn: 0/01C45310, INSERT off: 4, blkref #0: rel 1663/16384/16385 blk 0 FPW
Btree       173 bytes, tx 762, lsn: 0/01C45448, INSERT_LEAF off: 4, blkref #0: rel 1663/16384/16391 blk 1 FPW
Btree       229 bytes, tx 762, lsn: 0/01C454F8, INSERT_LEAF off: 4, blkref #0: rel 1663/16384/16393 blk 1 FPW
Heap        81 bytes, tx 763, lsn: 0/01C455E0, INSERT off: 5, blkref #0: rel 1663/16384/16385 blk 0
Btree       64 bytes, tx 763, lsn: 0/01C45638, INSERT_LEAF off: 4, blkref #0: rel 1663/16384/16391 blk 1
Btree       80 bytes, tx 763, lsn: 0/01C45678, INSERT_LEAF off: 4, blkref #0: rel 1663/16384/16393 blk 1
Transaction 34 bytes, tx 763, lsn: 0/01C456C8, COMMIT 2026-12-29 10:42:56.509555 UTC
```

Each line is one **record**. It says which kind of file is concerned (`Heap` is a table, `Btree` an index), how long the record is, which transaction made the change, and where the record stands. This position is called **LSN**, log sequence number, and is simply the number of bytes since the beginning of the log, written in hexadecimal.

The first three records belong to our checkpoint. Then transaction 762, Emil, inserts a row into block 0 of the table and an entry into each of its two indexes. Transaction 763, Dora, does the same. At the end stands a `COMMIT` of 34 bytes. It is the only difference between the two customers. When this record had reached the disk, Dora got her answer. For Emil there is none.

![The replayed part of the log as a strip of records: the checkpoint, three records of Emil, three of Dora, and her commit record at the end](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/11_security_best_practices/07_crash_recovery_in_databases_log.svg)

The recovery goes through this list from left to right and repeats *every* change, Emil's as well. It does not have to find out first who has committed. Afterwards the page of the table looks like this:

```console
$ psql -c "SELECT lp AS place, t_xmin AS transaction, pg_xact_status(t_xmin::text::xid8) AS status,
>   encode(t_data, 'escape') AS row FROM heap_page_items(get_raw_page('customers', 0))"
 place | transaction |  status   |                     row
-------+-------------+-----------+---------------------------------------------
     1 |         757 | committed | \x01\000\000\000\rAlice%alice@example.com
     2 |         757 | committed | \x02\000\000\000        Bob!bob@example.com
     3 |         757 | committed | \x03\000\000\000\rCarol%carol@example.com
     4 |         762 | aborted   | \x05\000\000\000\x0BEmil#emil@example.com
     5 |         763 | committed | \x04\000\000\000\x0BDora#dora@example.com
(5 rows)
```

Emil's row has been restored and lies in the page. But for transaction 762 no commit was found, so it counts as `aborted`, and no query will ever show the row. [Vacuum](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/12_write_performance_vacuum_and_bloat.md) removes it some day. This works because PostgreSQL never overwrites an old row version, as described in the note on [atomicity](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/02_atomicity.md#where-the-old-values-wait).

What if the server is killed again during the recovery? Then it starts from the same checkpoint once more. Every page carries the LSN of the last record that changed it. If the page on the disk is already as new as the record, the record is skipped. So repeating the repair does no harm.

## The same accident in MySQL

InnoDB changes rows in place, so it cannot simply leave an unconfirmed change lying in the page. It needs a second step. We repeat the scene in MySQL and pick the interesting lines from its log:

<!-- run: mysql varies: number -->
```text
B> START TRANSACTION;
Query OK, 0 rows affected
B> INSERT INTO customers VALUES (5, 'Emil', 'emil@example.com');
Query OK, 1 row affected
A> INSERT INTO customers VALUES (4, 'Dora', 'dora@example.com');
Query OK, 1 row affected
```
```console
$ kill -9 $(cat mysqldata/*.pid); sleep 1
$ mysqld --no-defaults --daemonize --datadir=$PWD/mysqldata --socket=$PWD/new.sock \
>   --mysqlx=OFF --log-error=$PWD/new.log --log-error-verbosity=3
$ grep -E 'Starting crash|Applying a batch|committed .* internal|Rolling back|Rollback of trx' new.log | cut -d ' ' -f 5-
[InnoDB] Starting crash recovery.
[InnoDB] Applying a batch of 201 redo log records ...
[Server] Crash recovery finished in InnoDB engine. Successfully committed 1 internal transaction(s).
[InnoDB] Rolling back trx with id 1594, 1 rows to undo
[InnoDB] Rollback of trx with id 1594 completed
$ mysql -uroot -S new.sock shop -te "SELECT * FROM customers"
+-------------+-------+-------------------+
| customer_id | name  | email             |
+-------------+-------+-------------------+
|           1 | Alice | alice@example.com |
|           2 | Bob   | bob@example.com   |
|           3 | Carol | carol@example.com |
|           4 | Dora  | dora@example.com  |
+-------------+-------+-------------------+
$ mysqladmin -uroot -S new.sock shutdown
```

First the **redo** brings all pages to the state at the moment of the crash, with the changes of finished and unfinished transactions alike. Then the **undo** goes through the unfinished ones and takes them back with the help of the old values in the undo log. Dora's transaction is completed, Emil's row is removed. Most databases that change rows in place work like this. Textbooks describe the procedure under the name ARIES. SQLite in its normal mode does it the other way round. It saves the *old* pages in a journal file before it changes anything, and if it finds such a file when it opens a database, it [puts them back](https://www.sqlite.org/atomiccommit.html).

## Why the log must come first

The rule that gave the log its name says that a changed page may be written to the disk only after the log record of this change is there. To see what the rule is good for, one has to break it. That is hard to arrange with a real server, but easy with a small model.

The program [`toy_log.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/11_security_best_practices/toy_log.py) is a database with two pages, the stock and the number of sold copies. A purchase changes both. What has been written goes to the memory of the operating system, and only after a `sync` is it certain to be on the disk. If the machine crashes before that, any part of it may have arrived, in any order. The program goes through *every* moment for a crash and every combination of writes that have arrived, lets the recovery run, lets that crash too, and looks at the result:

<!-- run: python -->
```console
$ python -m toy_log
                     crashes   never happened   purchase kept   half a purchase   confirmed, but lost
no log                     9                3               3                 3                     0
log, but no wait          80                4              73                 3                     0
log first                 82                2              80                 0                     0
confirm too early         83                2              80                 0                     1
```

Without a log, three of nine crashes leave half a purchase, and nobody could tell which half is missing. In the second line there is a log, but the program does not wait for it before it writes the pages. It looks almost right, and 77 of 80 crashes end well. In the other three a page has overtaken the log, and the recovery has nothing to repair it with. Only the third line keeps the rule: write the log, `sync`, and then touch the pages. There is no bad ending left.

The last line also keeps the rule, but it tells the customer "confirmed" before the `sync`. The data are never damaged, yet one crash loses a confirmed purchase. This is what PostgreSQL does with `synchronous_commit = off`, and the note on [durability](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/05_durability.md) measures how much gets lost that way. So there are two reasons to wait for the disk. The first protects the data against contradictions, the second protects the promise.

## Pages that are written half

A page in PostgreSQL has 8,192 bytes, but a disk guarantees only smaller pieces, often 512 or 4,096. If the power fails in the middle, the page may consist of a new and an old half, and a record such as "insert a row at place 5" cannot repair that. PostgreSQL therefore writes the whole page into the log when it is changed for the first time after a checkpoint. In the list above these are the records marked `FPW`, full page write. The empty part of a page is left out, and since ours were nearly empty, the records are short. In a full table the difference is large. We change the same row three times and ask how much log it made:

<!-- run: postgres -->
```console
$ psql -qc "CREATE TABLE page_views AS SELECT n AS view_id, 10 AS product_id, 5 AS seconds
>   FROM generate_series(1, 100000) AS n" -c "CREATE INDEX ON page_views (view_id)" -c "VACUUM page_views" -c "CHECKPOINT"
$ for round in 1 2 3; do
>   psql -Atc "EXPLAIN (ANALYZE, WAL) UPDATE page_views SET seconds = seconds + 1 WHERE view_id = 1000" | grep -m 1 WAL
> done
  WAL: records=3 fpi=4 bytes=28422
  WAL: records=2 bytes=127
  WAL: records=1 bytes=71
```

The first change made 28,422 bytes for four pages (`fpi` stands for full page image), the third one 71 bytes, 400 times less. The setting `full_page_writes = off` saves this, and it is right only if the file system itself guarantees whole pages, as [ZFS does](https://www.postgresql.org/docs/18/wal-reliability.html). InnoDB solves the same problem in another way and writes each page twice, first to a separate area.

## How long does it take?

The server does not have to read the log from its beginning, only from the last checkpoint on, because everything before is in the tables. The program [`recovery_time.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/11_security_best_practices/recovery_time.py) forbids checkpoints, changes more and more rows, kills its own scratch server and reads the time from the server's log:

<!-- run: postgres varies: number -->
```console
$ python -m recovery_time
rows changed   log to replay   seconds
           0            0 MB      0.00
     400,000          111 MB      0.50
     800,000          194 MB      1.14
   1,600,000          369 MB      2.01
   3,200,000          708 MB      3.96
```

Twice as much log takes twice as long, at a speed of about $v=180$ MB per second. This is a friendly case, because the operating system still had all pages in its memory. If they have to be read from a slow disk one by one, it can be many times slower, so measure your own server.

How much log can pile up? PostgreSQL starts a checkpoint every $T=5$ minutes (`checkpoint_timeout`) and spreads its writing over 90% of the time until the next one, so as not to disturb the customers. A checkpoint counts only when it is complete. A crash shortly before that has to go back to the start of the one before, which was $1.9\thinspace T$ ago. If the shop writes $r=1.5$ MB of log per second, the worst case is

$$
t=\frac{1.9\thinspace T\thinspace r}{v}=\frac{1.9\cdot300\cdot1.5}{180}=4.75\ \mathrm{s} .
$$

![Left: the log that a crash would have to replay rises to 1.9 checkpoint intervals and falls back whenever a checkpoint is complete. Right: the measured recovery time grows in proportion to the log](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/11_security_best_practices/07_crash_recovery_in_databases_time.svg)

If more is written, a second limit comes into play. A checkpoint also starts when the log is about to exceed `max_wal_size`, 1 GB by default. Raising both limits makes daily work cheaper, because pages are written less often and there are fewer full page images. The price is a longer recovery. With 30 minutes between checkpoints and enough room for the log, the same shop would need up to $1.9\cdot1800\cdot1.5/180=28$ s. Calculate your own worst case, and then decide whether your customers can wait that long after a crash that may happen once a year.

If a recovery does take minutes, the server reports its progress in the log every 10 seconds. Do not lose patience and kill it, because then it starts from the beginning. And never delete files from `pg_wal` to make room or to help a server that does not start. They look like old log messages, but they contain the only copy of the latest data. The program `pg_resetwal` throws them away as well and is, in the words of its [manual page](https://www.postgresql.org/docs/18/app-pgresetwal.html), a last resort.

## What the log can and cannot do

A complete list of all changes, in order, is useful for more than repairs. Send it to a second server that replays it all the time, and you have a [replica](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/02_master_standby_replication.md). Keep it together with an old copy of the files, and you can go back to any moment in between, which is [point-in-time recovery](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/01_backup_and_recovery_strategies.md).

This also marks the limit of crash recovery. It uses the files and the log that lie on the disk. If the disk is gone, there is nothing to repair. If somebody has deleted a table and committed, the log repeats the deletion faithfully. And if the disk or the operating system has reported data as written that were not, the order that we have just examined is broken, and no database can restore it.

Our own experiment was gentle in this respect. `kill -9` destroys the memory of the database, but the operating system goes on and brings to the disk what it had received. A power cut destroys both. PostgreSQL is prepared for that as well, by the `sync` calls that the model contains and that `kill -9` does not put to the test.

## Questions

<details>
<summary>1. Emil's records were on the disk although he had not committed. Who wrote them there?</summary>

Dora did, at the latest. There is a single log for all transactions, and her commit had to bring everything to the disk up to and including her own `COMMIT` record. Emil's records stood before it. Without her, a background process would have written them a moment later. If the crash had come before that, the recovery would not have found his row at all, and the result would have been the same.

</details>

<details>
<summary>2. The recovery repeats all changes since the checkpoint, including those of transactions that were rolled back long before the crash. Is that not a waste?</summary>

It costs a little, and it makes the procedure simple. Later records build on the pages as they were after the earlier ones. If Emil's row is left out, Dora's row does not belong at place 5, and all following positions would be wrong. Whoever wants to skip changes has to understand them. Whoever repeats everything only has to copy.

</details>

<details>
<summary>3. A server writes 20 MB of log per second and replays 100 MB per second. Which of the two limits decides, and how long can the recovery take?</summary>

In 5 minutes the server would write 6 GB, far more than `max_wal_size` with its 1 GB, so the size decides, and a checkpoint begins at least every 50 seconds. In the worst case about 1 GB has to be replayed, which takes 10 seconds. The constant checkpoints are expensive, though, because after each of them every page that is changed goes into the log in full again. Such a server should get a larger `max_wal_size`. At 10 GB the recovery would take up to 100 seconds.

</details>

<details>
<summary>4. In the model, the second line fails in 3 of 80 cases. A colleague says that his program works like this and has never lost anything. What do you say?</summary>

That he has tested it with crashes of the program and not of the machine. As long as the operating system survives, it writes everything it has received, and the order does not matter. The three cases need a power cut within the few milliseconds in which a page has overtaken the log. That is rare, and when it happens, the damage is silent. The database starts normally and contains half a purchase.

</details>
