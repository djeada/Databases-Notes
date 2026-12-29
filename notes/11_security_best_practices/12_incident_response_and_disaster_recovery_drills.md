# Incident Response and Disaster Recovery Drills

For two years the bookshop has made a backup every night, and every morning the log has said that it finished without an error. Then the server breaks. The backup is loaded into a new one, all orders are there, and the shop still does not work. Nobody had ever tried it.

A **drill** is this day, but on purpose, on a different server, and with a cup of coffee. How backups are made is the subject of the note on [backup and recovery](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/01_backup_and_recovery_strategies.md). Here we use them. We shall restore a dump that has forgotten something, destroy a shop that is taking orders and measure what is lost, look at a failure that no error message reports, and lock out an intruder. At the end we ask how much a successful drill proves.

## The backup without the shop

The web shop has its own user in the database, who may read and write orders and nothing else. Every night somebody runs `pg_dump`:

<!-- run: postgres varies: number -->
```console
$ psql -c "CREATE ROLE webshop LOGIN" -c "GRANT SELECT, INSERT ON orders, order_items TO webshop"
CREATE ROLE
GRANT
$ pg_dump --format=custom --file=night.dump
```

For the drill we need a new, empty server, because that is what we shall have on the bad day:

```console
$ initdb --pgdata=new --username=shop --auth=trust > /dev/null
$ pg_ctl start --silent --pgdata=new --options="-p 5433 -k $PWD" --log new.log
$ createdb -p 5433 shop
$ pg_restore -p 5433 --dbname=shop night.dump
pg_restore: error: could not execute query: ERROR:  role "webshop" does not exist
Command was: GRANT SELECT,INSERT ON TABLE public.order_items TO webshop;


pg_restore: error: could not execute query: ERROR:  role "webshop" does not exist
Command was: GRANT SELECT,INSERT ON TABLE public.orders TO webshop;


pg_restore: warning: errors ignored on restore: 2
```

A dump contains one database. The users belong to the whole server, so they are not in it. All orders have been restored, as a count shows, but the web shop cannot use them:

```console
$ psql -p 5433 -Atc "SELECT count(*) FROM orders"
3
$ psql -p 5433 -U webshop -Atc "SELECT count(*) FROM orders" 2>&1 | grep -o 'FATAL.*'
FATAL:  role "webshop" does not exist
```

The messages of `pg_restore` were there, but on the bad day somebody reads them for the first time. If the test had been made on the old server, where the user exists, it would have passed. The repair takes one line in the nightly script. `pg_dumpall --globals-only` writes the users and their rights (and the hashes of their passwords, so the file must be protected):

```console
$ pg_dumpall --globals-only > users.sql; grep webshop users.sql
CREATE ROLE webshop;
ALTER ROLE webshop WITH NOSUPERUSER INHERIT NOCREATEROLE NOCREATEDB LOGIN NOREPLICATION NOBYPASSRLS;
$ pg_ctl stop --silent --pgdata=new
```

Such gaps are typical. What is missing is seldom the data. It is a user, an extension that is not installed on the new machine, a line in the configuration, or the key with which the backup was encrypted.

## A complete drill

Now for the larger exercise. The program [`restore_drill.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/11_security_best_practices/restore_drill.py) starts a shop of its own with 300,000 old orders, makes a base backup and archives the log. Then customers order for nine seconds, up to a hundred times per second, and the program writes down which orders were confirmed. In the middle of this the server is killed and its whole data folder is deleted. From now on the time is running:

<!-- run: postgres varies: number -->
```console
$ python -m restore_drill
copy the files                       0.2 s
replay the log                       2.1 s
no order is missing in between       yes
every order has its lines            yes
the web shop can log in and sell     yes
tables and indexes fit together      yes
time for the checks                  1.0 s

confirmed orders                     917
of these in the restored shop        846
lost: the orders of the last         1.5 s
```

The four questions in the middle are the core of the drill. "The server starts" is not among them, because a server can start and be useless. The program asks instead whether the numbers of the new orders have no gap, whether each order has its lines, whether the web shop itself can log in and sell a book, and whether the tables and indexes fit together, which the program [`pg_amcheck`](https://www.postgresql.org/docs/18/app-pgamcheck.html) finds out. For your own shop you will find better questions. Good ones have an answer that you know in advance from somewhere else, such as yesterday's revenue from the accounting.

The last lines compare the shop with the list of confirmed orders. Some are lost, because the last piece of the log had not reached the archive yet. In this experiment the archive is closed every two seconds, so it can never be much more than that, and on average it is half of it. With a setting of one minute, one drill may show 5 seconds and the next one 55. What you may promise is the 60, and not the number that you happened to measure.

## The gap that nobody reports

Before we trust these checks, we should see one of them fail. We repeat the drill, but this time one file in the middle of the archive has disappeared, as if somebody had cleaned up:

```console
$ python -m restore_drill --gap
copy the files                       0.1 s
replay the log                       3.0 s
no order is missing in between       yes
every order has its lines            yes
the web shop can log in and sell     yes
tables and indexes fit together      yes
time for the checks                  0.9 s

confirmed orders                     670
of these in the restored shop         57
lost: the orders of the last         8.4 s
```

All four answers are "yes", and the server has opened without complaint. PostgreSQL asks for the next file of the log, does not get it, and concludes that this is the end of the archive, because a normal recovery ends in just this way. It opens the shop as it was 8.4 seconds before the crash instead of 1.5. On a real server these can be days.

Only the last line shows it. A drill must therefore always answer the question *how old is the newest order?*, and compare the answer with a clock or a list that does not come from the backup. The data that were restored are in perfect order. They just end too early.

## What the clock shows

Our program needed a few seconds. For a database of 500 GB with a backup of the day before we calculated 54 minutes in the note on backups, and the managers have promised to be back after an hour. Is that enough? Suppose that the server fails at 10:02. After 7 minutes the first customers call. It takes 15 minutes to find the person who may decide to restore, and to agree that nothing else helps. Then come the 54 minutes. The checks take 10 minutes, and 5 more pass until the shop uses the new address:

$$
7+15+54+10+5=91\ \mathrm{minutes} .
$$

![The 91 minutes from 10:02 to 11:33: notice 7, decide 15, restore 54, check 10, switch over 5; the promised hour ends during the restore](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/11_security_best_practices/12_incident_response_and_disaster_recovery_drills_clock.svg)

The machine alone would have kept the promise. The other 37 minutes appear in no configuration file, and only a drill with real people measures them. They are also the cheapest ones to save. An alarm finds the failure in one minute, and a written rule such as "after ten minutes without the database the person on duty may decide alone" costs nothing.

The same holds for a [replica](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/02_master_standby_replication.md). It may take over in 20 seconds, but if somebody has to change an address by hand and needs 45 minutes to find out where, the shop was closed for 45 minutes.

## A stolen password

Not every emergency is a broken disk. One morning the password of the web shop is found in a public code repository. Session B below is a stranger who has already used it. The obvious reaction is to change the password, and then to forbid the user to log in at all:

```text
B> \c - webshop
You are now connected to database "shop" as user "webshop".
A> ALTER ROLE webshop PASSWORD 'a new one';
ALTER ROLE
A> ALTER ROLE webshop NOLOGIN;
ALTER ROLE
B> SELECT count(*) FROM orders;
 count
-------
     3
(1 row)
```

The stranger goes on reading. PostgreSQL checks the password and the permission to log in only at the beginning of a connection, and an open one can last for weeks. The sessions have to be ended as well:

```text
A> SELECT usename, state, query FROM pg_stat_activity WHERE usename = 'webshop';
 usename | state |            query
---------+-------+------------------------------
 webshop | idle  | SELECT count(*) FROM orders;
(1 row)
A> SELECT count(pg_terminate_backend(pid)) AS ended FROM pg_stat_activity WHERE usename = 'webshop';
 ended
-------
     1
(1 row)
B> SELECT count(*) FROM orders;
FATAL:  terminating connection due to administrator command
server closed the connection unexpectedly
	This probably means the server terminated abnormally
	before or while processing the request.
connection to server was lost
```

The order of the steps matters. First lock the user, then end the sessions, because otherwise the stranger connects again at once. Look at `pg_stat_activity` before you end them and keep the result, since it shows the address of the visitor and disappears with the connection. For the same reason copy the server's log to another place before anybody "cleans up".

Then comes the slow part. What did the stranger do? The write-ahead log contains every change with its time, and `pg_waldump` can show it, but it contains nothing about reading. Whether the customers' addresses were copied can only be answered if somebody has switched on the [logging of access](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/10_auditing_compliance_and_data_governance.md) beforehand. Did the stranger leave something behind, such as a new user, a changed function, or a trigger? And how did the password get into the repository? If this is not found, the new one will follow it.

A drill for this case is simple: replace the password of the web shop on an ordinary Tuesday, with the shop running. Whoever has never done it will find out on that day which forgotten program uses the same password.

## How much does a success prove?

The shop has made one drill per month for a year, and all twelve succeeded. How likely is it that the restore fails when it matters? Suppose that it fails with probability $p$ each time, independently. Twelve successes in a row have the probability $(1-p)^{12}$. If $p$ were so large that this is below 5%, we would hardly have seen them. The limit is where

$$
(1-p)^{12}=0.05,\qquad p=1-0.05^{1/12}\approx0.22 .
$$

So twelve successful drills are still compatible with a restore that fails every fifth time. For a larger number $n$ the result is close to $3/n$, because $\ln0.05\approx-3$.

![The failure rate that cannot be ruled out falls with the number of successful drills: 95% after one, 22% after twelve, 0.82% after 365](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/11_security_best_practices/12_incident_response_and_disaster_recovery_drills_proof.svg)

To get below one percent, about 300 successes are needed. No team does this by hand, but a computer does. A script that restores last night's backup every night on a spare machine, asks its questions, and sends an alarm if one answer is wrong, reaches this number within a year. It also finds a broken backup after one day and not after a month. The drills with people are still needed two or three times a year, for the 37 minutes that no script can shorten.

## Rules for the day

A drill must not cause the disaster that it is meant to prevent. The restored server belongs into a separate network without a way out. It believes that it is the real shop. If it can reach the world, it sends all [waiting messages](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/02_atomicity.md) a second time and may charge customers again. It also contains the data of all customers, so it needs the same protection as the original and is deleted afterwards.

Let someone lead the restore who has *not* set up the backup, and give that person only the written instructions. Every question that they have to ask is a missing sentence. The instructions must be readable when the server is down, and so must the password of the archive and the key of the backup. If they are stored in the system that has just burned, the drill will show it.

Some situations are better played at a table, for an hour, with the people who would be involved. An intruder has deleted the replica *and* the backups, because the same administrator account could reach both. The only person with the key is on an airplane. The damage began three weeks ago with a faulty program, and the shop has gone on selling since then. Who decides whether it is closed? Who tells the customers, and is there a legal deadline for it? Nobody has to touch a server to find out that there is no answer.

Write down what happened and when, and what was missing. Each point gets a name and a date, and the next drill begins with this list.

## Questions

<details>
<summary>1. In the drill with the gap all four checks passed. Which fifth check would have found the fault without a list of confirmed orders?</summary>

One can compare the restored server with the archive itself. The last file that was replayed must be the last file in the archive. After the gap there were more files, and they were never read. In a shop with steady business a simple rule also works: the newest order must not be older than a few minutes before the crash. At four o'clock in the morning this rule gives false alarms, so it is a good second check and not a good only one.

</details>

<details>
<summary>2. The nightly restore takes 54 minutes. A colleague proposes to restore only the smallest table each night, to save time. What does this check, and what not?</summary>

It checks that the backup exists, that the password and the key work, and that the script runs. These are frequent faults, so it is better than nothing. It does not notice a damaged large file, a missing piece of the log, or a restore that has grown from one hour to three because the shop has grown. A good compromise is the small test every night and the full one every week.

</details>

<details>
<summary>3. Why is it not enough to test the restore on the server from which the backup comes?</summary>

Because everything that the backup has forgotten is still there. In our first example it was the user `webshop`. It could also be an extension, a file with a key, or a network rule. A new machine is honest, as it contains only what the backup and the instructions bring.

</details>

<details>
<summary>4. After 100 nightly restores without a failure, one fails. The cause is found, a full disk on the spare machine. May you count on from 100?</summary>

For the question whether last night's backup is good, yes, because the fault was in the test and not in the backup. But look at it once more. On the bad day the new machine also needs enough free space, for the database and for the log, and nobody had checked that. The drill has found a real weakness, only a different one from what it was looking for. After the repair the procedure is a new one, and a careful person starts counting again.

</details>
