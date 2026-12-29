# Backup and Recovery Strategies

It is Tuesday morning in the bookshop. Bob has called, because he wants only the first of the two books that he ordered, and somebody types quickly:

```
DELETE FROM order_items WHERE line_number = 2;
```

The condition for Bob's order is missing. The database deletes the second line of *every* order since the shop was opened, half a million rows, and commits. The server has done nothing wrong. A replica would not help, because it repeats the deletion a moment later, and neither would the [crash recovery](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/07_crash_recovery_in_databases.md), because nothing has crashed. What we need is the database as it was one moment before this command.

In this note we get it back. We make the backups first, then the mistake, find the moment in the log, and stop the recovery just in front of it. With the measured sizes we can then calculate how much a shop can lose in the worst case and how long it will be closed.

## An old copy and all changes since

The idea fits in one sentence: keep a copy of the files, keep every change made after it, and you can produce the state at any later moment. PostgreSQL already writes a list of all changes, the write-ahead log. It only throws the old parts away when it does not need them any more. So we tell it to save each finished part first. The log is written in files of 16 MB, called segments, and `archive_command` is run for each of them:

<!-- run: postgres big varies: number time -->
```console
$ mkdir archive backup
$ psql -q -c "ALTER SYSTEM SET archive_mode = on" -c "ALTER SYSTEM SET summarize_wal = on" \
>   -c "ALTER SYSTEM SET archive_command = 'test ! -f $PWD/archive/%f && cp %p $PWD/archive/%f'"
$ pg_ctl restart --silent --log server.log
$ time pg_basebackup --checkpoint=fast --pgdata=backup/sunday
real	0m2.278s
user	0m0.043s
sys	0m0.223s
```

Here `%p` is the path of the segment and `%f` its name. The test in front of the copy matters. Without it, a second server that was configured with the same folder by mistake would overwrite the archive of the first. The command must fail in such a case, and PostgreSQL then keeps the segment and tries again. In real life the folder is on another machine.

The last line made the **base backup**, a copy of all files of the server while it was running. The shop stays open during the copy. The files are copied one after another, so the first ones are older than the last, and as they lie there they do not fit together. The log written during the copy repairs that, exactly as after a crash. This is why a base backup contains a piece of the log, and why it is worthless without it.

Now it is Monday. A thousand customers order two books each, and the open orders of last week are completed:

```sql
INSERT INTO orders SELECT 1000000 + n, n, '2026-01-05', 'open' FROM generate_series(1, 1000) AS n;
INSERT INTO order_items SELECT 1000000 + n, line, 10 * line, 1, 2999
FROM generate_series(1, 1000) AS n, generate_series(1, 2) AS line;
UPDATE orders SET status = 'completed' WHERE status = 'open' AND order_id <= 1000000;
```

In the evening we do not copy everything again. Since version 17 PostgreSQL can make an **incremental backup**, which contains only the pages that have changed since an earlier one. The setting `summarize_wal` from above lets the server keep a list of them:

```console
$ pg_basebackup --checkpoint=fast --incremental=backup/sunday/backup_manifest --pgdata=backup/monday
$ du -sm --exclude pg_wal backup/*
19	backup/monday
241	backup/sunday
```

That is 241 MB for the whole server and 19 MB for one day, although only a few thousand rows have changed, because a page is always copied as a whole.

## The mistake

On Tuesday Alice orders two books. Then comes the fatal command, and after it a new order from Bob, because the shop goes on:

```text
A> INSERT INTO orders VALUES (1001001, 1, '2026-01-06', 'open');
INSERT 0 1
A> INSERT INTO order_items VALUES (1001001, 1, 10, 1, 4599), (1001001, 2, 20, 1, 2999);
INSERT 0 2
A> SELECT count(*) AS lines, sum(quantity * unit_price_cents) / 100 AS revenue FROM order_items;
  lines  | revenue
---------+----------
 1822492 | 91797068
(1 row)
A> DELETE FROM order_items WHERE line_number = 2;
DELETE 501056
A> INSERT INTO orders VALUES (1001002, 2, '2026-01-06', 'open');
INSERT 0 1
A> INSERT INTO order_items VALUES (1001002, 1, 10, 1, 4599), (1001002, 2, 30, 1, 3999);
INSERT 0 2
```

![Timeline: a full backup on Sunday, an incremental one on Monday, the archived log from then on, and the DELETE on Tuesday. The recovery combines both backups and replays the log up to the moment before the DELETE](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/11_security_best_practices/01_backup_and_recovery_strategies_timeline.svg)

We want to go back to the point between Alice's order and the `DELETE`. Usually nobody knows the exact time. The log does. The deletion may be in the segment that is not finished yet, so we first ask the server to close it. Then we let `pg_waldump` print the archive and count the deleted rows for each transaction:

```console
$ psql -Atc "SELECT pg_walfile_name(pg_switch_wal())"; sleep 1
00000001000000000000001E
$ pg_waldump --path archive $(ls archive | grep -v backup | sed -n '1p;$p') > log.txt
$ grep -oP 'tx: +\K\d+(?=,.*desc: DELETE)' log.txt | sort | uniq -c | sort -rn | head -3
 501056 815
      9 773
      3 776
$ grep Transaction log.txt | tail -4 | cut -d , -f 2,5 | cut -c 1-80
 tx:        814, desc: COMMIT 2026-12-29 11:51:17.205503 CET
 tx:        815, desc: COMMIT 2026-12-29 11:51:18.391101 CET
 tx:        816, desc: COMMIT 2026-12-29 11:51:18.427112 CET
 tx:        817, desc: COMMIT 2026-12-29 11:51:18.431062 CET
```

There is no doubt about which transaction it was, and its `COMMIT` record gives the time as well.

## Back to the moment before

The program `pg_combinebackup` puts the full and the incremental backup together to a complete one, and `pg_verifybackup` compares every file with the checksum in the backup's list. The settings switch the archiving off, so that the new server does not write into the same archive, and tell it where the log is and where to stop:

```console
$ pg_combinebackup backup/sunday backup/monday --output=restored
$ pg_verifybackup restored
backup successfully verified
$ cat >> restored/postgresql.auto.conf <<END
> archive_mode = off
> restore_command = 'cp $PWD/archive/%f %p'
> recovery_target_xid = '$(grep -oP 'tx: +\K\d+(?=,.*desc: DELETE)' log.txt | tail -1)'
> recovery_target_inclusive = off
> END
$ touch restored/recovery.signal
$ pg_ctl start --silent --pgdata=restored --options="-p 5433 -k $PWD" --log restored.log
$ until grep -q pausing restored.log; do sleep 0.1; done
$ grep -E 'starting p|redo|consistent|stopping|pausing' restored.log | cut -d ' ' -f 5- | cut -c 1-110
LOG:  starting backup recovery with redo LSN 0/16000028, checkpoint LSN 0/16000080, on timeline ID 1
LOG:  starting point-in-time recovery to XID 815
LOG:  redo starts at 0/16000028
LOG:  completed backup recovery with redo LSN 0/16000028 and end LSN 0/16000120
LOG:  consistent recovery state reached at 0/16000120
LOG:  recovery stopping before commit of transaction 815, time 2026-12-29 11:51:18.391101+01
LOG:  pausing at the end of recovery
```

The empty file `recovery.signal` puts the server into recovery. (Before version 12 there was a file `recovery.conf` with the settings. Today's server refuses to start if it finds one.) `recovery_target_inclusive = off` means *before* this transaction and not after it. If you know only the time, use `recovery_target_time` instead. The target must lie after the end of the base backup, because before that the files do not fit together.

The server has replayed everything up to the commit of the `DELETE`, has stopped there, and waits. In this state it can be read, so that we can look whether the moment is right:

```console
$ psql -p 5433 -c "SELECT count(*) AS lines, sum(quantity * unit_price_cents) / 100 AS revenue FROM order_items" \
>   -c "SELECT max(order_id) AS last_order FROM orders"
  lines  | revenue
---------+----------
 1822492 | 91797068
(1 row)

 last_order
------------
    1001001
(1 row)
```

The numbers are those from before the accident, to the last cent, and Alice's order of this morning is there too.

There are now two servers. In the old one half a million rows are missing, and in the new one Bob's last order. If the new server took over, his order would be lost. So we let the shop run and fetch only what was deleted:

```console
$ psql -p 5433 -c "COPY (SELECT * FROM order_items WHERE line_number = 2) TO STDOUT" | psql -c "COPY order_items FROM STDIN"
COPY 501056
$ psql -c "SELECT count(*) AS lines, sum(quantity * unit_price_cents) / 100 AS revenue FROM order_items"
  lines  | revenue
---------+----------
 1822494 | 91797154
(1 row)
$ pg_ctl stop --silent --pgdata=restored
```

Every line is back, and Bob's order has survived. This was the friendly case, since deleted rows can simply be inserted again. After a wrong `UPDATE`, other changes may already have been made on top, and then somebody has to decide row by row. If the old server is beyond repair, one calls `pg_wal_replay_resume()` in the new one. It ends the recovery, opens for writing, and begins a new **timeline**. Its log files get a new number in front, so that they cannot be confused with those of the abandoned history.

## How much can be lost?

Suppose that the building burns down, with the server. All that is left is the archive. How many minutes of orders are missing? This is called the **recovery point objective**, RPO, when somebody has decided how many it may be.

A segment reaches the archive only when it is full. If the shop writes $r=1.5$ MB of log per second, this takes $16/1.5\approx11$ seconds, and no more than that is lost. But at night, with $r=0.005$ MB per second, the same 16 MB take

$$
\frac{16}{0.005}=3{,}200\ \mathrm{s}\approx53\ \mathrm{minutes} .
$$

The quiet shop loses more time than the busy one. The setting `archive_timeout = 60` closes a segment after one minute even if it is not full. The file is still 16 MB long, so this can produce up to $1{,}440\cdot16$ MB, or 23 GB a day. To lose less than a few seconds, one lets the program [`pg_receivewal`](https://www.postgresql.org/docs/18/app-pgreceivewal.html) on another machine fetch the log as it is written, instead of waiting for whole segments. To lose nothing at all, every commit has to [wait for a second machine](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/04_synchronous_vs_asynchronous_replication.md).

All this holds only while the archiving works. If it fails, the server keeps all segments in `pg_wal` until the disk is full, and then it stops. So watch it:

```console
$ psql -c "SELECT archived_count, failed_count, last_archived_wal FROM pg_stat_archiver"
 archived_count | failed_count |    last_archived_wal
----------------+--------------+--------------------------
             24 |            0 | 000000010000000000000028
(1 row)
```

## How long does it take?

The other number is the **recovery time objective**, RTO: how long may the shop be closed? A restore has two parts. The files must be copied back, and the log must be replayed. For a database of $S=500$ GB, a connection to the backup of $B=200$ MB per second, and $W=130$ GB of log per day, which is what 1.5 MB per second add up to, a server that replays $v=180$ MB per second needs

$$
T=\frac{S}{B}+\frac{W\thinspace d}{v}=\frac{500{,}000}{200}+\frac{130{,}000\thinspace d}{180}\approx2{,}500+720\thinspace d\ \ \mathrm{seconds} ,
$$

where $d$ is the age of the last backup in days. Right after the backup this is 42 minutes. Seven days later it is 126 minutes, and most of the time goes into the log.

![Restore time against the days since the full backup: with a weekly full backup alone it rises from 42 to 126 minutes, with daily incremental backups only to 66](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/11_security_best_practices/01_backup_and_recovery_strategies_time.svg)

This is what incremental backups are for. If each day changes 5% of the pages, the additional backup is 25 GB and takes 2 minutes to copy instead of 12 minutes to replay. Even at the end of the week the restore then takes little more than an hour, provided that `pg_combinebackup` reads from the backup machine and writes directly to the new disk. They are not needed to go back to a certain moment, and they have a price. Each one depends on all earlier ones, and if one is damaged, those after it are lost as well. One can also base each of them on the full backup, which is then called a differential backup. They grow from day to day, but a restore needs only two parts.

The method is still young. With version 18.7, in November 2026, the developers corrected several faults that could damage such backups. They wrote that [existing incremental backups should not be trusted](https://www.postgresql.org/docs/18/release-18-7.html) and that a new full backup should be made after the update. The old way, a full backup and the log, was not affected. So whoever saves time with increments should restore one now and then and look at the result.

The replay speed was measured in the note on crash recovery with files in memory, so your server may be much slower. And the formula contains only the machine's part. Somebody has to notice the accident, find the password of the archive, and decide. How long that takes shows only a [drill](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/12_incident_response_and_disaster_recovery_drills.md).

The backups themselves need space. Four weeks with one full backup each, the log of 28 days, and 24 incremental backups make $4\cdot500+28\cdot130+24\cdot25=6{,}240$ GB, more than twelve times the database. More than half of it is log. Compression helps a lot, and many shops keep the log only for the last week or two.

## The dump, a different kind of copy

`pg_dump` does not copy files. It reads the rows and writes the commands that create them again:

```console
$ time pg_dump --format=custom --file=backup/shop.dump
real	0m5.912s
user	0m4.063s
sys	0m0.099s
$ du -sm backup/shop.dump; createdb copy
15	backup/shop.dump
$ time pg_restore --dbname=copy backup/shop.dump
real	0m6.272s
user	0m0.259s
sys	0m0.035s
```

Our dump is only 15 MB, since it is compressed and contains no indexes, only the commands to build them. That is also why restoring it takes much longer than copying the files, which took about two seconds. For large databases the difference grows to hours. In exchange a dump can do things that a base backup cannot. It can be read by a newer version of PostgreSQL and on another kind of processor, and one can take a single table out of it with `pg_restore --table=order_items`. It shows the state of a single moment, the one when it began, but it cannot be combined with the log. With a dump every night, our accident on Tuesday morning would have cost everything since midnight.

So a shop of some size has both: base backups and the log for accidents, and now and then a dump for a move or for the archive. How a dump helps with a new version is shown in the note on [migration](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/04_database_migration.md).

## The same in MySQL

MySQL has the same two parts under other names. The copy can be made with `mysqldump`, and the changes are in the **binary log**, which is on by default. The option `--single-transaction` reads all tables of InnoDB as of one moment without locking them, and `--source-data=2` writes the position in the log at that moment into the dump. We dump the small shop, repeat the accident, and restore into a database called `copy`:

<!-- run: mysql varies: number time -->
```console
$ mysqldump -uroot --single-transaction --source-data=2 --set-gtid-purged=OFF shop > shop.sql
$ mysql -uroot shop -e "INSERT INTO orders VALUES (105, 1, '2026-01-06', 'open');
>   DELETE FROM order_items; INSERT INTO orders VALUES (106, 2, '2026-01-06', 'open')"
$ grep -oP 'SOURCE_LOG_POS=\K\d+' shop.sql | tee start
3482
$ mysqlbinlog mysqldata/binlog.000001 | awk '/^# at/ {at = $3} /\tGTID\t/ {begin = at} /Delete_rows/ {print begin; exit}' | tee stop
3781
$ mysql -uroot -e "CREATE DATABASE copy"; mysql -uroot copy < shop.sql
$ mysqlbinlog --start-position=$(cat start) --stop-position=$(cat stop) --skip-gtids --rewrite-db='shop->copy' \
>   mysqldata/binlog.000001 | mysql -uroot
$ mysql -uroot -te "SELECT 'shop' AS name, (SELECT count(*) FROM shop.order_items) AS order_lines, (SELECT max(order_id) FROM shop.orders) AS last_order
>   UNION ALL SELECT 'copy', (SELECT count(*) FROM copy.order_items), (SELECT max(order_id) FROM copy.orders)"
+------+-------------+------------+
| name | order_lines | last_order |
+------+-------------+------------+
| shop |           0 |        106 |
| copy |           4 |        105 |
+------+-------------+------------+
```

The copy has all order lines and also order 105, which was made after the dump. It ends exactly before the `DELETE`.

## A place that the accident cannot reach

A backup on the same disk dies with the disk, and one in the same building burns with it. An old rule asks for three copies, on two kinds of storage, one of them somewhere else. Today a second thought is as important. An attacker who takes over the database server, or an administrator with a wrong script, must not be able to delete the backups as well. So the server may be allowed to add files to the archive, but not to change or remove them, and the old files are deleted by a different account.

Some things are easily forgotten because they are not in the database at all. A base backup contains the configuration files only if they lie in the data folder, and changes to them are never in the log. If the backups are encrypted, and they should be, because they contain all customers, the [key](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/09_encryption_secrets_and_key_management.md) must not be stored only on the server that has burned down.

A snapshot of the storage, as LVM, ZFS or a cloud disk offers it, is another way to a base backup. It takes seconds. For the database it looks like a crash at that moment, and [it recovers from it](https://www.postgresql.org/docs/18/backup-file.html), provided that the snapshot contains the data *and* the log at exactly the same instant. With two disks that is not guaranteed. And as long as a snapshot stays on the same storage, it is not a backup.

You need not write the scripts yourself. PostgreSQL keeps no record of which backup belongs to which, and does not delete old ones. [pgBackRest](https://pgbackrest.org/) and [Barman](https://docs.pgbarman.org/) do this, and pgBackRest can also take the backup from a replica to spare the main server.

## Questions

<details>
<summary>1. The DELETE was in the transaction 815. Why did we not simply set the time of its commit as the target?</summary>

It would have worked, with one risk. Times are recorded for each commit, and on a busy server several transactions may commit in the same millisecond. A time chosen a little too late includes the accident, and one a little too early loses good orders. The number of the transaction says exactly what is meant. If the target turns out to be wrong, one starts again from the backup, because a recovery can only go forward.

</details>

<details>
<summary>2. The full backup is from Sunday, and nobody made an incremental one on Monday. Can the shop still go back to Tuesday morning?</summary>

Yes. The base backup from Sunday and all log segments since are sufficient. The recovery only takes longer, because it has to replay the whole Monday. If on the other hand a single segment from Monday is missing, everything after it is out of reach, however many later segments there are. An incremental backup from Monday evening would have helped here, because the replay would begin after the gap.

</details>

<details>
<summary>3. A shop makes a dump every night at 3:00, which takes one hour. What are the worst cases for the loss and for the time?</summary>

The dump shows the state at 3:00. If the server burns down at 3:59 on the next night, while the new dump is still being written, the last usable one is almost 25 hours old. The time is that of the restore, with all indexes and checks. In our experiment it was of the same order as the dump itself. For a real shop there is only one way to know it, namely to do it.

</details>

<details>
<summary>4. The managers ask for "no data loss and at most five minutes". The database has 500 GB. Is that possible with backups?</summary>

No. Copying alone takes 42 minutes at 200 MB per second, and the archive may lag behind. For these numbers the shop needs a second server that is running already and that confirms every commit. But this server also repeats every wrong `DELETE` faithfully. So it needs the replica for a broken machine and the backup for a broken table, and the managers have to give two pairs of numbers, one for each case.

</details>
