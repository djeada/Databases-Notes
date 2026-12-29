# Durability: What "Your Order Is Confirmed" Is Worth

Bob has clicked "buy". The shop answers "your order is confirmed", and one second later somebody in the server room stumbles over the power cable. When the server is back, Bob's order is there. **Durability** is the promise behind this: once the database has answered a `COMMIT`, a crash does not take the transaction away again.

It sounds like nothing special. Data are written to a disk, and disks remember. But everything between the program and the disk is built to be fast, and it is fast because it puts things off. This note shows what the database does before it says yes, what this costs, what is lost if you ask it to be less careful, and which misfortunes the promise does not cover at all.

## The moment before the answer

A program that writes to a file hands its data to the operating system. The operating system says "done", keeps them in memory, and brings them to the disk when it finds the time, perhaps half a minute later. If the power fails before that, they are gone. A program that wants to be sure has to call `fsync` or its relative `fdatasync`, which returns only when the disk has reported that the data have arrived.

We can watch PostgreSQL do this. The tool `strace` lists the calls that a program makes to the operating system. PostgreSQL can run as a single process that reads statements from its input, which keeps the list short. It inserts an order, answers with its prompt, and then shuts down properly:

<!-- run: postgres varies: number -->
```console
$ pg_ctl stop --silent
$ echo "INSERT INTO orders VALUES (104, 2, '2025-01-13')" |
>   strace -y -o calls.txt postgres --single -D $PGDATA shop > /dev/null 2>&1
$ grep -E '(pwrite64|sync)\(.*/(pg_wal/0|base/)|"backend> "' calls.txt | sed -E 's|<.*/pgdata/|<|; s|"\\.*"\.*|...|'
pwrite64(50<pg_wal/000000010000000000000001>, ..., 16384, 12476416) = 16384
fdatasync(50<pg_wal/000000010000000000000001>) = 0
write(1</dev/null>, "backend> ", 9)     = 9
pwrite64(8<base/16384/1249>, ..., 8192, 131072) = 8192
pwrite64(41<base/16384/16385>, ..., 8192, 0) = 8192
pwrite64(34<base/16384/16406>, ..., 8192, 0) = 8192
pwrite64(35<base/16384/16415>, ..., 8192, 8192) = 8192
fsync(8<base/16384/1249>) = 0
fsync(34<base/16384/16406>) = 0
fsync(41<base/16384/16385>) = 0
fsync(35<base/16384/16415>) = 0
pwrite64(50<pg_wal/000000010000000000000001>, ..., 8192, 12484608) = 8192
fdatasync(50<pg_wal/000000010000000000000001>) = 0
$ pg_ctl restart --silent --log server.log 2> /dev/null
$ psql -Atc "SELECT pg_relation_filepath('orders')"
base/16384/16406
```

The first two lines are the commit. PostgreSQL writes to a file in `pg_wal`, the **write-ahead log**, and waits in `fdatasync` until the disk has it. The third line is the answer to the client. Only then, here because of the shutdown and otherwise some minutes later, does it write to the files in `base`, where the tables are. The last command names the one that belongs to `orders`.

So at the moment of the confirmation the table on the disk does *not* contain the order. The log does, and that is enough. If the machine dies between the third and the fourth line, the next start reads the log and repeats the change in the table, as the note on [crash recovery](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/07_crash_recovery_in_databases.md) shows. The detour has a simple reason. One order touches pages in the table, in its index and perhaps in others, scattered over the disk. In the log the same change is one short piece at the end of one file, and only this one has to be waited for.

## What the waiting costs

The wait is not long, but it has to happen for every commit. PostgreSQL comes with a program that measures it on your disk:

<!-- run: postgres varies: number -->
```console
$ pg_test_fsync --secs-per-test 1 --filename $PGDATA/test | grep -A 4 "one 8kB"
Compare file sync methods using one 8kB write:
(in "wal_sync_method" preference order, except fdatasync is Linux's default)
        open_datasync                      8436.469 ops/sec     119 usecs/op
        fdatasync                          6358.364 ops/sec     157 usecs/op
        fsync                              5271.629 ops/sec     190 usecs/op
```

This computer has a simple SSD, and `fdatasync`, which PostgreSQL uses on Linux, takes 157 microseconds. A single connection that commits after every row cannot get beyond $1/0.000157=6{,}400$ commits per second. A hard disk with 7,200 revolutions per minute is much slower, because the end of the log passes under its head once per revolution. This takes $60/7200$ s, or 8.3 ms, and allows 120 commits per second.

That is the limit for *one* connection. If many customers order at the same time, their commits can travel together. While the disk is busy with one trip, the next commits line up in the log, and the following trip takes all of them. This is called **group commit** and happens by itself. The program [`commit_speed.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/04_acid_properties_and_transactions/commit_speed.py) lets more and more connections insert single rows for two seconds each and divides the number of commits by the number of trips:

```console
$ python -m commit_speed
synchronous_commit   connections   commits per flush  commits per second
on                             1                 1.0               3,914
on                             2                 1.0               3,491
on                             4                 2.0               6,407
on                             8                 4.0               9,447
on                            16                 6.0              12,847
on                            32                 9.0              17,068
on                            64                11.2              20,847
off                            1             4,559.0              22,829
off                           16             8,524.1              47,478
```

![Commits per second against the number of connections. With one or two connections each commit has its own trip to the disk; with 64 a trip carries 11 commits, and the speed is five times as high](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/04_acid_properties_and_transactions/05_durability_group.svg)

With 64 connections one trip carries 11 commits on average, and the server confirms more than 20,000 orders per second on a disk that can be asked 6,400 times. All of them are safe. So before you give up durability for speed, look at whether the program commits too often from a single connection. Usually [larger transactions](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/01_transactions_intro.md#how-large-should-a-transaction-be) solve the problem without any risk.

## Answering first and writing later

The last two lines of the table belong to the setting `synchronous_commit = off`. PostgreSQL then answers at once, and a process in the background takes the log to the disk about every 200 ms. The speed is impressive. But what does it mean for Bob?

The program [`lost_commits.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/04_acid_properties_and_transactions/lost_commits.py) finds out. It starts a server of its own, orders as fast as it can and writes down every order that has been confirmed. After a moment it kills all processes of the server with `kill -9`, starts the server again and looks for the orders. It does this twenty times with each setting:

```console
$ python -m lost_commits 20
synchronous_commit   crashes  confirmed    lost   lost in milliseconds, each crash
on                        20     20,624       0   0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
off                       20    142,871  24,340   30 53 207 247 111 18 177 78 40 157 19 79 56 198 129 129 177 97 71 122
```

![Twenty crashes with synchronous_commit off, sorted by how many milliseconds of confirmed orders were lost: from 18 up to 247, with 110 on average](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/04_acid_properties_and_transactions/05_durability_lost.svg)

With the normal setting not one of 20,624 confirmed orders is missing. Without the wait, every single crash has cost some, about 1,200 on average. What was lost is always the last stretch before the crash, here 110 ms on average. The manual [guarantees](https://www.postgresql.org/docs/18/wal-async-commit.html) no more than three times `wal_writer_delay`, that is 600 ms. For a shop with 20 orders per second this means two lost orders per crash on average, and twelve in the worst case.

What remains is in order, though. The log is replayed up to its last complete record, so there are no halves and no gaps, only a slightly earlier state. That makes the setting usable for data where the last half second does not matter, such as the counter of page views. It can be chosen for each transaction:

```sql
BEGIN;
SET LOCAL synchronous_commit = off;
INSERT INTO visits (customer_id) VALUES (2);
COMMIT;
```

The rule for the choice is short. Has somebody outside the database been told something that depends on this commit? Bob has read a confirmation, so his order must wait for the disk. Nobody has been told that the counter now stands at 4,711.

Next to this setting there is another one, `fsync = off`, which looks as if it did the same. It does not. Without `fsync` PostgreSQL never waits for the disk, and the operating system may write the table before the log. After a power cut the files can contradict each other in any way. The [manual](https://www.postgresql.org/docs/18/runtime-config-wal.html) speaks of unrecoverable corruption, so this is only for databases that you can throw away, for example in tests.

## Other databases

Every database has such a switch, and they differ in how it is set when you install it. The right column says what a power cut can take away after the confirmation:

| Database | Setting and default | Lost with the default |
|---|---|---|
| PostgreSQL 18 | `synchronous_commit = on` | nothing |
| MySQL 9.7 | [`innodb_flush_log_at_trx_commit = 1`](https://dev.mysql.com/doc/refman/9.7/en/innodb-parameters.html), `sync_binlog = 1` | nothing; with 0 or 2 about a second |
| SQLite | [`synchronous = FULL`](https://www.sqlite.org/pragma.html#pragma_synchronous) | perhaps the last transaction; nothing with `EXTRA`, or with `FULL` in WAL mode |
| MongoDB 9.0 | write concern [`majority`](https://www.mongodb.com/docs/manual/reference/write-concern/) | nothing; with `w: 1` [about 100 ms](https://www.mongodb.com/docs/manual/core/journaling/) |
| Redis 8 | [`appendonly no`](https://redis.io/docs/latest/operate/oss_and_stack/management/persistence/), only snapshots | everything since the last snapshot, up to an hour |

Redis is the one to remember. A fresh installation writes a snapshot after an hour if a single key has changed, and earlier only if many have. With `appendonly yes` it keeps a log and syncs it every second, and only with `appendfsync always` does it wait before it answers. As a cache it needs none of this, but orders must not live in a Redis with default settings.

## When the disk is not honest

The chain ends at the disk, and the database has to believe what the disk says. Many drives have a small memory of their own, and some report data as written when they have only reached this memory. The [PostgreSQL manual](https://www.postgresql.org/docs/18/wal-reliability.html) warns that many SSDs behave like this. Server drives have capacitors that keep them alive long enough to empty the memory after a power cut. A result of `pg_test_fsync` that is too good to be true is a warning: a hard disk that claims 5,000 `fsync` per second does not turn that fast. The same goes for virtual machines and network storage, where the answer may come from a cache on the way.

Our experiment with `kill -9` does not test this part. It kills the database, but the operating system lives on and still writes what it has been given. To test the whole chain, you have to pull the plug of a machine that writes, and compare afterwards with a list that was kept on *another* machine.

## Did it go through?

Durability helps the server to remember. The program has another problem. It sends `COMMIT`, and the connection breaks before the answer comes. Was that before or after the commit? Here is a program that hangs up at the worst moment, once directly after sending `COMMIT` and once directly before:

<!-- run: postgres varies: /^\d+/ -->
```python
import os, time
import psycopg

def order(order_id, send_commit):
    phone = psycopg.connect(os.environ["DATABASE_URL"])
    phone.execute("INSERT INTO orders VALUES (%s, 2, '2025-01-14')", [order_id])
    (transaction,) = phone.execute("SELECT pg_current_xact_id()::text").fetchone()
    if send_commit:
        phone.pgconn.send_query(b"COMMIT")
    phone.pgconn.finish()  # the connection breaks, nobody has read an answer
    return transaction

db = psycopg.connect(os.environ["DATABASE_URL"], autocommit=True)
for transaction in order(105, send_commit=True), order(106, send_commit=False):
    time.sleep(0.1)
    print(transaction, *db.execute("SELECT pg_xact_status(%s::text::xid8)", [transaction]).fetchone())
```
```text
254242 committed
254243 aborted
```

From the program's side both cases look the same: an exception, "connection lost". PostgreSQL can tell them apart if the program has asked for the number of its transaction beforehand. A way that works in every database is to give the order a number *before* the first attempt, for example a random UUID that the web page creates, and to store it in a column with a `UNIQUE` constraint:

<!-- run: postgres -->
```sql
ALTER TABLE orders ADD COLUMN request UUID UNIQUE;
INSERT INTO orders VALUES (107, 2, '2025-01-14', 'open', '9f1c5a34-0d1e-4d52-8f0e-3b6f5e1c2a77');
INSERT INTO orders VALUES (108, 2, '2025-01-14', 'open', '9f1c5a34-0d1e-4d52-8f0e-3b6f5e1c2a77')
    ON CONFLICT (request) DO NOTHING;
SELECT order_id FROM orders WHERE request = '9f1c5a34-0d1e-4d52-8f0e-3b6f5e1c2a77';
```
```text
ALTER TABLE
INSERT 0 1
INSERT 0 0
 order_id
----------
      107
(1 row)
```

Now the program may repeat the order as often as it likes. The second attempt inserts nothing, and the `SELECT` answers with the order that exists. Ask the primary server, not a replica. A replica may be behind, and "not found" there proves nothing.

## What durability does not cover

The promise is about crashes. The table shows what else can happen to a server, and who is responsible:

| What happens | What is lost | What helps |
|---|---|---|
| The program or the database dies | nothing that was confirmed | the log |
| The power fails | nothing, if the disk is honest | the log and `fsync` |
| The disk breaks | everything on it | a second copy: mirrored disks, a replica |
| The building burns | all copies in it | a copy in another place |
| Somebody deletes the orders | the orders, on every copy | a backup from before |

How much a second copy helps can be calculated. Suppose that a disk breaks within a year with a probability of 1%. Two disks hold the same data, and a broken one is replaced within a day. Data are lost if one of the two breaks and the other one follows on that very day. The probability is $2\cdot0.01\cdot0.01/365=5.5\cdot10^{-7}$ per year, 18,000 times smaller than with one disk. But the calculation multiplies, and that is only allowed if the two failures have nothing to do with each other. Two disks from the same box, on the same power supply, under the same leaking roof do have something to do with each other. So distance counts for more than number.

A replica that receives the log a moment later may miss the last commits when the primary server disappears. If this is not acceptable, the commit must wait for the replica as well, which is the subject of [synchronous replication](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/04_synchronous_vs_asynchronous_replication.md).

Against the last line of the table no replica helps. Deleting is a transaction like any other, and the database protects it with the same care as Bob's order. For the way back you need a [backup and an archive of the log](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/01_backup_and_recovery_strategies.md).

## Questions

<details>
<summary>1. A night job inserts 100,000 rows with one commit each and takes 20 seconds. A colleague proposes <code>synchronous_commit = off</code>. What do you propose?</summary>

Put 1,000 rows into one transaction. There are then 100 trips to the disk instead of 100,000, which makes the job faster than the switch would, and everything that is reported as committed is safe. The switch would also leave the job in doubt after a crash: its own list says that row 80,000 is done, while the table ends at row 78,000.

</details>

<details>
<summary>2. Why does the speed in the table of <code>commit_speed.py</code> not rise from one connection to two, but clearly from four on?</summary>

With two connections one commit is usually on its way to the disk while the other one arrives too late for this trip and needs the next. Each trip still carries one commit. From four connections on, several commits arrive during one trip and wait together for the next one, so the trips get fuller. The number of trips per second is limited, the number of passengers is not.

</details>

<details>
<summary>3. A shop runs its database with <code>fsync = off</code>, but on two servers in different cities, with synchronous replication. Is that safe?</summary>

It survives the loss of one city. But an event that hits both, such as a faulty update of the operating system that is installed everywhere in the same night, can damage both copies at once, and neither may be able to start. And after every power cut at one site the copy there has to be thrown away and rebuilt, because nobody can say whether it is intact. The replica does not replace the honest write, it adds to it.

</details>

<details>
<summary>4. The shop sends the confirmation by email from a program that reads new orders on a replica. Can a customer get a confirmation for an order that is lost later?</summary>

Yes. If the primary server is lost for good and another replica takes over which had received less of the log, the order is missing there although the mail has been sent. The mail was a promise to someone outside, and it was given on the word of a single copy. Send it only for orders that are on as many copies as you want to be able to lose, plus one.

</details>
