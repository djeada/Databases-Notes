# Performance Monitoring and Tuning

Thursday evening, eight o'clock. The phone rings, and somebody says that the shop is slow. You open a page with sixty curves, and every one of them has a peak somewhere. Which one do you look at?

The database keeps very exact books about itself, and most of what it writes down does not matter tonight. In this note we look at a running PostgreSQL server in three steps: who is doing what at this moment, what has changed within the last seconds, and which statement is behind it. Then we stage a bad evening and see that one of the most popular numbers of all, the cache hit ratio, is at its best while the shop is at its worst. At the end we calculate which alarms deserve to wake somebody up.

## Who is doing what?

The view `pg_stat_activity` has one row for each connection. Let us build a small disaster. `A` changes the stock of the bestseller and then goes for a coffee, with the transaction open. `B` wants to sell a copy. `C` is you.

<!-- run: postgres big varies: /\b\d{3,}\b/ / +/ -->
```text
A> BEGIN;
BEGIN
A> UPDATE products SET stock = 50 WHERE product_id = 1090;
UPDATE 1
B> UPDATE products SET stock = stock - 1 WHERE product_id = 1090;
(B waits)
C> SELECT pid, state, wait_event_type AS waits_for, pg_blocking_pids(pid) AS blocked_by, left(query, 34) AS query FROM pg_stat_activity WHERE state <> 'idle' AND pid <> pg_backend_pid() ORDER BY xact_start;
 pid |        state        | waits_for | blocked_by |               query
-----+---------------------+-----------+------------+------------------------------------
  35 | idle in transaction | Client    | {}         | UPDATE products SET stock = 50 WHE
  37 | active              | Lock      | {35}       | UPDATE products SET stock = stock
(2 rows)
A> ROLLBACK;
ROLLBACK
(B goes on)
UPDATE 1
```

Four columns answer most questions. `state` says `active` for a statement that is running, `idle` for a connection that has nothing to do, and `idle in transaction` for one that has begun something and is now silent. `waits_for` says what an active statement is waiting for. `Lock` is another transaction, `IO` is the disk, `Client` is the program at the other end, and an empty field means that it is calculating. `blocked_by` names the guilty one, and it leads us to the first row, which itself does nothing at all.

If ten sessions are active, look at the column `waits_for` before anything else. Ten locks are a case for the note on [locks](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/01_shared_vs_exclusive_locks.md), and no index in the world will help. Ten empty fields mean that the processor is busy, and then the question is with what. In the first case `pg_terminate_backend(pid)` ends the session that blocks the others. To make sure that nobody has to do this at night, set `idle_in_transaction_session_timeout`. It ends such sessions by itself after, say, a minute.

## Counters and their differences

The second source are counters. `pg_stat_database` counts the transactions, the pages found in memory (`blks_hit`) and the pages fetched from outside (`blks_read`) since the statistics were last reset, perhaps for months. A total like 5,356,716 says nothing. What we want is the change within a second. So read the counters twice and subtract. Every monitoring program does this, and so does [`rush_hour.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/11_security_best_practices/rush_hour.py), with a line for each second.

At the same time the program plays our bad evening. Eight clients open pages of orders, 480 times per second together. From second 6 on, a new version of the website is running. In three of ten pages it also counts the customer's orders, and there is no index for that. At second 12 the old version is brought back. At second 16 somebody goes for a coffee, as `A` did above, and returns at second 20.

<!-- run: postgres big varies: /[\d.]+%|-/ number / +/ -->
```console
$ psql -qc "ALTER SYSTEM SET shared_preload_libraries = 'pg_stat_statements'"
$ pg_ctl restart --silent --log=restart.log
$ psql -qc "CREATE EXTENSION pg_stat_statements"
$ python -m rush_hour
second   commits   pages per commit   hit ratio   working   waiting for a lock
     0       661                  7      71.28%       0.1                  0.0
     1       595                  7      73.82%       0.1                  0.0
     2       639                  6      73.63%       0.1                  0.0
     3       656                  6      76.98%       0.1                  0.0
     4       590                  6      78.79%       0.0                  0.0
     5       633                  6      79.86%       0.1                  0.0
     6       247                988      99.91%       6.8                  0.0
     7       256              1,077      99.91%       6.5                  0.0
     8       307              1,273      99.93%       7.0                  0.0
     9       179              1,217      99.93%       7.1                  0.0
    10       206              1,337      99.94%       7.2                  0.0
    11       147              1,134      99.94%       7.2                  0.0
    12       628                159      99.38%       1.1                  0.0
    13       614                  6      84.80%       0.1                  0.0
    14       613                  6      86.13%       0.0                  0.0
    15       659                  6      86.09%       0.0                  0.0
    16       177                  6      85.96%       0.0                  5.5
    17        25                  1      91.67%       0.0                  7.9
    18        21                  0           -       0.0                  8.0
    19        93                  8      91.56%       0.0                  8.0
    20       585                  6      85.98%       0.0                  0.0
    21       601                  7      84.34%       0.1                  0.0
    22       608                  6      84.60%       0.1                  0.0
    23       635                  7      85.82%       0.1                  0.0
```

![Four curves over 24 seconds. During the new version the commits fall by half or more, the pages per commit rise from less than 10 to over 1,000, seven sessions are working and the hit ratio rises to 99.9 percent. During the coffee break the commits fall to almost nothing and eight sessions wait for a lock](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/11_security_best_practices/05_performance_monitoring_and_tuning_evening.svg)

Both times the shop is slow, and both times the commits fall. But the two illnesses look quite different. With the new version nearly all clients are *working*, and each commit costs a thousand pages and more instead of less than ten. During the coffee nobody works. The processor is idle, the disk is idle, and all clients are waiting for a lock. (The 21 commits per second that remain are those of the monitor itself.) An alarm on the load of the processor would have noticed the first and slept through the second.

This gives an order in which to read the curves. Begin with what the customer notices, here the commits per second. In a real shop measure the time and the errors of the pages, and measure them [as percentiles](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/11_benchmarking_load_testing_and_capacity.md#average-median-tail). Then ask whether the sessions are working or waiting. Only then look for the reason.

## The beautiful 99%

Look at the column with the hit ratio, the share of the pages that were found in memory:

$$
\frac{\text{hits}}{\text{hits}+\text{reads}} .
$$

It is on every list of important numbers, often with the advice that it should be above 99%. On our evening it was well below that as long as the shop was well. Only while the new version was ruining it did it reach 99.9%. After the repair it became "worse" again.

There is no mistake in this. The new statement reads the whole table `orders` for each count, 6,384 pages, all from memory. Every one is a hit. An honest page for an order needs 8 pages, and now and then one of them comes from the disk. The more useless pages a server turns over in its memory, the better the ratio looks. We can see it for each statement separately:

<!-- run: postgres big varies: number / +/ -->
```sql
SELECT sum(calls) AS calls, round(sum(shared_blks_hit + shared_blks_read) / sum(calls)) AS pages_per_call,
       round(100.0 * sum(shared_blks_hit) / sum(shared_blks_hit + shared_blks_read), 1) AS hit_ratio,
       round((sum(total_exec_time) / sum(calls))::numeric, 2) AS ms, left(query, 46) AS query
FROM pg_stat_statements WHERE query LIKE '%FROM orders%' AND calls > 50
GROUP BY query ORDER BY pages_per_call DESC;
```
```text
 calls | pages_per_call | hit_ratio |  ms   |                     query
-------+----------------+-----------+-------+------------------------------------------------
   414 |           6384 |     100.0 | 94.84 | SELECT count(*) FROM orders WHERE customer_id
  9197 |              8 |      80.3 |  0.06 | SELECT * FROM orders JOIN order_items USING (o
(2 rows)
```

The statement with the perfect ratio is the one that must go. A hit is cheaper than a read, but it is not free. Seven clients who read pages from memory at full speed keep all the processors busy with it. So look at the absolute numbers. `blks_read` per second tells you how much the disk has to do, and pages per call tells you which statement is wasteful. With an index the count is a matter of a few pages:

```sql
CREATE INDEX orders_customer ON orders (customer_id);
VACUUM orders;
EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, TIMING OFF, SUMMARY OFF) SELECT count(*) FROM orders WHERE customer_id = 1;
```
```text
CREATE INDEX
VACUUM
                                    QUERY PLAN
----------------------------------------------------------------------------------
 Aggregate (actual rows=1.00 loops=1)
   Buffers: shared hit=1 read=3
   ->  Index Only Scan using orders_customer on orders (actual rows=7.00 loops=1)
         Index Cond: (customer_id = 1)
         Heap Fetches: 0
         Index Searches: 1
         Buffers: shared hit=1 read=3
 Planning:
   Buffers: shared hit=22
(9 rows)
```

The ratio does have one use: as a change against last week, with the same statements. If it falls from 99 to 95%, the disk gets five times as much to do, because the misses have grown from 1 to 5%. Then the data have outgrown the memory. And a miss need not be a visit to the disk. PostgreSQL also counts a page as read if it came from the file cache of the operating system.

Who reads what is shown in more detail by [`pg_stat_io`](https://www.postgresql.org/docs/18/monitoring-stats.html#MONITORING-PG-STAT-IO-VIEW), divided by the kind of process and the occasion:

```sql
SELECT backend_type, context, reads, hits, writes FROM pg_stat_io
WHERE object = 'relation' AND backend_type = 'client backend' AND context IN ('normal', 'bulkread')
ORDER BY context;
```
```text
  backend_type  | context  | reads |  hits   | writes
----------------+----------+-------+---------+--------
 client backend | bulkread |   873 | 2645527 |      0
 client backend | normal   | 15371 | 3539587 |      4
(2 rows)
```

`bulkread` are the scans of large tables, and this is the interesting line. More than a third of all pages were visited by our few hundred counts. If the numbers here grow from day to day, somebody is reading whole tables.

## Finding the statement

If the sessions are working, `pg_stat_statements` names the culprit. How to read it, and why one sorts by the total time and not by the slowest, is described in the note on [slow queries](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/01_query_optimization_techniques.md#which-statement). For watching a server the same applies as to all counters: only the difference counts. The totals of six months hide what began an hour ago. So store a copy of the view every few minutes with the time beside it. Then you can ask on Friday what was different on Thursday at eight, and this is the question that is always asked.

Most of the time the answer is a change that somebody has made. In our example it was a new version of the website, and the curves bend at the second in which it started. So draw such moments into the curves as vertical lines: a new version, a new index, a changed setting, the start of the nightly job. No other measure saves so much time.

For a quick look without any tools there is [`postgres_health_check.sql`](https://github.com/djeada/Databases-Notes/blob/main/scripts/security/postgres_health_check.sql). It shows connections, long transactions, waiting sessions, the largest tables and the indexes that nobody uses, and it changes nothing.

## Turning the knobs

Tuning means to many people changing the settings of the server. After what we have seen this comes last. No setting would have saved the evening. Where a setting is the reason, there is a counter that says so, and here is an example. The monthly report sorts more than its `work_mem` of 4 MB allows, and has to use files:

<!-- run: postgres big -->
```sql
SET max_parallel_workers_per_gather = 0;
EXPLAIN (ANALYZE, COSTS OFF, TIMING OFF, SUMMARY OFF, BUFFERS OFF)
SELECT order_id FROM orders ORDER BY order_date, customer_id;
SET work_mem = '100MB';
EXPLAIN (ANALYZE, COSTS OFF, TIMING OFF, SUMMARY OFF, BUFFERS OFF)
SELECT order_id FROM orders ORDER BY order_date, customer_id;
```
```text
SET
                        QUERY PLAN
-----------------------------------------------------------
 Sort (actual rows=1000000.00 loops=1)
   Sort Key: order_date, customer_id
   Sort Method: external merge  Disk: 21616kB
   ->  Seq Scan on orders (actual rows=1000000.00 loops=1)
(4 rows)

SET
                        QUERY PLAN
-----------------------------------------------------------
 Sort (actual rows=1000000.00 loops=1)
   Sort Key: order_date, customer_id
   Sort Method: quicksort  Memory: 55827kB
   ->  Seq Scan on orders (actual rows=1000000.00 loops=1)
(4 rows)
```

On a whole server this shows up in `temp_bytes` of `pg_stat_database`, and with `log_temp_files = 0` each such file appears in the log together with its statement. So should `work_mem` be 100 MB? It applies to *each* sort and each hash table of each session. With 200 connections and two of them per statement that could be

$$
200\cdot2\cdot100\ \text{MB}=40\ \text{GB},
$$

and a server that runs out of memory is worse off than one that writes files. So give it to the one who needs it, with `ALTER ROLE report SET work_mem = '100MB'`, and leave the others at 4 MB.

This is a pattern for all settings. Find the number that shows the problem, change *one* thing, repeat the same work and look at the same number. Write down what you changed and why, or remove it again if it did not help. The larger settings for the memory are treated in the note on [PostgreSQL](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/03_postgresql.md#looking-inside), and the distance of the checkpoints in the one on [write performance](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/12_write_performance_vacuum_and_bloat.md).

## When may a machine wake somebody?

Suppose we watch 50 numbers, once a minute, and for each we choose a limit that is exceeded by pure chance only once in a thousand times. That sounds careful. In a day this makes

$$
50\cdot1440\cdot0.001=72\ \text{false alarms} .
$$

If there is a real incident once a month, 1 of 2,161 alarms is real. After three nights nobody gets up any more, and this is the most dangerous state of all, because now the real one is ignored as well.

The first remedy is to wake somebody only for what the customer notices. Few such numbers are needed, and a busy processor is not among them. If pages are quick, let it be busy. For a shop there is one particularly good number, the time since the last order. If orders come independently of each other, $\lambda$ per hour on average, then the probability that none comes for the time $t$ is

$$
e^{-\lambda t} .
$$

On a good evening with 100 orders per hour, 10 minutes without one have the probability $e^{-16.7}$, about 1 in 18 million. Something is broken. At four in the morning with 5 per hour the same silence has the probability $e^{-0.83}=0.43$ and is normal. A fixed limit in minutes is therefore wrong either in the evening or at night. The right limit is the *expected number* of orders that have failed to come. Let us wake somebody at 14. This happens by chance after one order in $e^{14}=1.2$ million. With 1,100 orders per day that is one false alarm in three years. In the evening the alarm comes after 8 minutes, and at night after almost three hours. That is acceptable, because at night little is lost.

![Probability that no order comes, on a logarithmic axis, against the minutes of silence. With 100 orders per hour the line reaches one in a million after 8 minutes, with 5 per hour only after almost three hours](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/11_security_best_practices/05_performance_monitoring_and_tuning_silence.svg)

The second number is the share of pages that fail or are too slow. Say first what you promise, for example that 99.9% of the pages come without an error within 300 ms, over 30 days. This is a **service-level objective**, and the remaining 0.1% is a budget that may be spent. It is worth 43 minutes of total failure per month. Now an alarm can be defined by how fast the budget is running out. Google's [workbook for site reliability](https://sre.google/workbook/alerting-on-slos/) suggests waking somebody if 2% of it are used up in one hour. The month has 720 hours, so that is $0.02\cdot720=14.4$ times the permitted speed, or 1.44% of the pages in the last hour. If everything fails, this limit is reached after $0.0144\cdot60$ minutes, which is 52 seconds. If 3% of the pages fail, it takes 29 minutes. If 1% fail, nobody is woken, but the budget is gone after three days, and this belongs on somebody's desk in the morning.

That leaves the dangers that no customer notices before it is too late. For these, do not measure the state but the time that is left:

| what | wake somebody | on the desk in the morning |
| --- | --- | --- |
| the shop | no order when 14 were expected, or 14.4 times the permitted failures | failures above the permitted speed for three days |
| [disk](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/03_capacity_planning.md) | full in less than 4 hours at the present speed | full in less than three weeks |
| log archive, [replica](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/01_intro_to_replication.md) | the disk is filling because of it | failing for an hour |
| [backup](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/01_backup_and_recovery_strategies.md) | never | the last good one is older than a day |
| [transaction numbers](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/12_write_performance_vacuum_and_bloat.md) | never | the oldest is 400 million transactions old |
| processor, hit ratio, dead rows, long queries | never | never, but in the curves |

For every alarm in the middle column there should be a page of text: what it means, what to look at first, and what one may do without asking. If nobody can say what to do, it is not an alarm. And after every night with an alarm ask whether it was worth it. If not, change it the next day.

One more thing is easily forgotten. The monitor must not run on the machine that it watches, and somebody has to notice when the monitor itself is silent.

## The watcher's own rights

A monitoring program needs no superuser. PostgreSQL has a role for it, and `GRANT pg_monitor TO watcher` is enough to read all statistics. But remember that the texts of the statements contain what the customers have entered, if the application puts the values into the text. `pg_stat_statements` replaces them with `$1`. `pg_stat_activity` and the log of slow statements show them as they are. So treat this data [like the tables themselves](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/08_identity_authentication_and_access_control.md).

## Questions

<details>
<summary>1. A server has a hit ratio of 99.0% at 10,000 pages per second. A year later it is 99.5% at 60,000 pages per second. Is it better off?</summary>

The disk had to deliver 100 pages per second and now 300. In spite of the better ratio it has three times as much work, and the processor six times. Whether the shop has six times as many customers, or a statement has become wasteful, is shown by the pages per transaction.

</details>

<details>
<summary>2. The shop is slow. The processor is at 5%, the disk is quiet, and 90 of 100 connections are <code>active</code>. Where do you look?</summary>

At `wait_event_type`. Sessions that are active and use no processor are waiting for something, most likely for a lock. `pg_blocking_pids` leads to the session at the front of the queue. It is probably `idle in transaction`, or it is a change of the schema that is itself waiting for a long query.

</details>

<details>
<summary>3. A small shop has 40 orders per day, evenly over 16 hours. After how many hours of silence does the alarm with the limit 14 come, and is it useful?</summary>

There are 2.5 per hour, so it comes after 5.6 hours. This is too late to be useful. With a limit of 7 it would be 2.8 hours, and a false alarm would come once in $e^7\approx1{,}100$ orders, so about once a month. A small shop does not have enough events to learn from. It needs an artificial customer, a program that opens a page and puts a book into the basket every minute.

</details>

<details>
<summary>4. Your colleague proposes an alarm for "processor above 90% for 5 minutes". What do you say?</summary>

Ask what the person who is woken should do. If the pages are quick, there is nothing to do, and the nightly report will ring every night. If the pages are slow, the alarm for the pages comes anyway, and it comes in the coffee case too, when the processor is idle. The number belongs in the curves, where it helps to find the reason, and into the [capacity plan](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/03_capacity_planning.md).

</details>
