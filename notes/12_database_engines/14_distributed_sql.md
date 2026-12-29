# Distributed SQL Databases

The bookshop now sells on both coasts of the United States and in Europe, and its PostgreSQL server stands in the east of the United States. Two things trouble the owner. A customer in Europe waits for every click until the question has crossed the ocean and the answer has come back. And if this one data center burns down, the shop is closed.

There are databases that promise to solve this without giving up SQL, transactions and foreign keys. To the program they look like one server, and in fact they are many, in several places. CockroachDB, YugabyteDB, TiDB and Google Spanner are of this kind. They keep the promise, but there is one thing they cannot change, the speed of light. This note measures what a commit costs in them, and shows why a book can then be sold only fifteen times a second.

## One table, many pieces

CockroachDB, which we use here, sorts each table by its primary key and cuts it into **ranges**. When a range [has grown too large](https://docs.cockroachlabs.com/docs/stable/architecture/distribution-layer), it is split. This is [sharding](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/03_sharding.md), except that the database does it by itself and also moves the pieces around. A program may connect to any server, and that server knows where each range is.

Of each range there are several copies on different servers, three at first. One of them is the **leader**. (The manual calls it the leaseholder.) All reads and writes of this range go through it, so there is no doubt about the current value. A write counts as committed when [more than half](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/03_multi_master_replication.md#more-than-half) of the copies have written it down. Why it must be more than half, and what happens otherwise, is explained in [the CAP theorem](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/06_cap_theorem.md#how-many-must-confirm).

So each commit asks two questions about distance. How far is it to the leader? And how far is it from the leader to the majority?

## What light allows

In glass fiber, light travels about 200,000 km per second. Between the east coast of the United States and western Europe lie at least 6,000 km:

$$
\frac{2\cdot 6{,}000\ \text{km}}{200{,}000\ \text{km/s}}=60\ \text{ms}
$$

for the way there and back, a **round trip**. No faster server helps. Inside one city the same calculation gives a fraction of a millisecond.

We need three regions for a measurement, and we have one computer. CockroachDB comes with a mode for that. `cockroach demo --global` starts nine servers, says that three of them are on each coast and three in Europe, and [holds back their messages](https://docs.cockroachlabs.com/docs/stable/cockroach-demo) as long as they would take in reality. The distances are simulated, and everything else is the real database.

Our table lives in `us-east1`, so its leader is there. How many copies it has and where they are follows from a promise that one demands in SQL:

<!-- run: no -->
```sql
ALTER DATABASE shop SURVIVE ZONE FAILURE;     -- 3 copies, a majority of them in the home region
ALTER DATABASE shop SURVIVE REGION FAILURE;   -- 5 copies, at most 2 of them in one region
```

With the first, a data center may fail, with the second a whole region. What does each cost? With three copies, two are a majority, and two are at home. With five copies it takes three, but [only two](https://docs.cockroachlabs.com/docs/stable/multiregion-survival-goals) are at home, so every commit has to hear from another region. We expect for one `INSERT`, in round trips:

| the promise | customer at home | customer far away |
|---|---:|---:|
| survives a zone | 0 | 1 |
| survives a region | 1 | 2 |

![Two time lines of an order from Europe. In both it travels 35 ms to the leader and 35 ms back. If the database only has to survive a zone, the copies nearby confirm at once. If it has to survive a region, the leader waits for another region in between, and the order takes twice as long](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/12_database_engines/14_distributed_sql_commit.svg)

The program [`regions.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/12_database_engines/regions.py) creates both databases, connects in each region and measures: one read, one `INSERT`, and one transaction that consists of a read, two inserts and the commit.

<!-- run: python varies: number -->
```console
$ python -m regions
milliseconds                       read   insert   transaction
survives a zone    us-east1           1        2             5
survives a zone    us-west1          73       80           282
survives a zone    europe-west1      68       72           280
survives a region  us-east1           4       72            72
survives a region  us-west1          69      138           344
survives a region  europe-west1      69      141           337
survives a zone    sales of one book per second:   295
survives a region  sales of one book per second:    16
```

One round trip is about 70 ms here, and the prediction holds. At home the first database answers in a few milliseconds and the second needs one round trip. From far away it is one and two.

The third column is the one that decides about the program. From Europe each statement of the transaction travels by itself: read, insert, insert, commit, four round trips, about 280 ms, and one more if the region has to survive. So an application that sends twenty small statements per page is unusable from far away, however good the database is. The advice from the note on [round trips](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/08_connection_pooling_batching_and_n_plus_one.md) becomes a condition here: one statement instead of ten, or a program that runs beside the leader and talks to the browser only once.

## One book, fifteen times a second

The last two lines of the output come from another experiment. Eight customers at home buy the same book as fast as they can. Each sale changes the same row, `stock = stock - 1`. The row is locked until the commit is confirmed, so the sales stand in a line, and if a commit takes the time $t$, then at most $1/t$ of them fit into a second. The way to the nearest other region and back takes about 65 ms:

$$
\frac{1}{0.065\ \text{s}}\approx 15\ \text{per second}.
$$

This is what was measured for the database that survives a region, 15 or 16 in each of our runs. More servers, more processor cores or more customers do not change it. The other number is not limited by the distance but by this computer, on which nine servers share four cores. In our runs it was between 46 and 365, depending on what else was going on.

Different books are no problem. A thousand sales of a thousand books wait side by side. But a bestseller, a counter, the balance of a large account, everything that many people change at once has to be [built differently](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/04_double_booking_problem.md) here, for example with the stock divided over ten rows.

## New orders and the last range

Another piece of advice turns around as well. On one server a growing number is a good primary key, because [new rows come to the end](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/06_btree_internals_and_page_splits.md#growing-keys-and-random-keys) of the tree and the pages stay full. What does the end mean if the table is cut into ranges? We take a table with a million orders in 8 ranges and ask the server where the next 400 would go, once with counted numbers and once with scattered ones:

<!-- run: python -->
```console
$ python -m key_ranges
new orders per range
counted up       0     0     0     0     0     0     0   400
scattered       54    42    45    55    60    49    53    42
```

With counted numbers all new orders fall into the last range, so they all go to its one leader. There may be a hundred servers, and 99 of them watch. When the range is full, it is split, and the crowd moves on to the new last one. The manual [advises against](https://docs.cockroachlabs.com/docs/stable/performance-best-practices-overview) keys that count up, and recommends random ones such as `gen_random_uuid()`. If the order of the numbers is needed, something that spreads the load belongs in front of it, such as the customer.

![Left: measured time of an insert for both promises from three regions, with lines at one and two round trips. Right: new orders in each of the 8 ranges, all in the last one with counted numbers and evenly spread with scattered numbers](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/12_database_engines/14_distributed_sql_measured.svg)

There is a price for that too. Neighbors in time are no longer neighbors in the table, so "the last hundred orders" has to ask all ranges.

## When a server dies

Now for what all this is done for. Three servers, one table, one customer after the other places an order. After two seconds we stop the server that leads the table, first with an orderly signal and then with `kill -9`. The orders go through one of the others.

<!-- run: python varies: number -->
```console
$ python -m lost_node
server 2          lost orders   unclear answers   longest pause
is switched off             0                 0           0.0 s
is killed                   0                 1           4.8 s
```

No confirmed order is lost, in both cases. If the server is switched off in an orderly way, as for an update, it hands over its ranges first, and nobody notices anything. So maintenance no longer needs a night shift.

After the crash the shop stood still for some seconds. The others first have to be sure that the leader is gone, and then agree on a new one. Nobody has to be woken up for it. With a primary and a standby one has to [build this oneself](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/02_master_standby_replication.md#who-decides).

The middle column deserves the most attention. One order was on its way at the moment of the crash, and the answer was `result is ambiguous`. It may have been stored or not, and the database honestly says that it does not know. This can happen with any server whose connection breaks, but here failures are part of everyday life. A program that simply repeats the `INSERT` may sell the book twice, and one that gives up may lose the order. The remedy is a key that the *program* chooses before the first attempt. Then it can repeat the order with `ON CONFLICT DO NOTHING`, as our test program does. More about this in [the note on database code](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/05_accessing_database_in_code.md#when-no-answer-comes).

A second error becomes a daily guest: [code 40001](https://docs.cockroachlabs.com/docs/stable/transaction-retry-error-reference), "restart transaction". Transactions run at the level `SERIALIZABLE` unless one asks for less, and if two of them get in each other's way, one has to [start again](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/05_serializable_vs_repeatable_read.md). The longer a transaction lasts, the more likely that is, and here they last longer. Every program needs a loop for it.

## Who needs this?

These systems speak the language of a well-known one. CockroachDB and YugabyteDB talk like PostgreSQL, and [TiDB](https://docs.pingcap.com/tidb/stable/overview/) like MySQL. But they only speak it. Of the PostgreSQL features, CockroachDB [lacks](https://docs.cockroachlabs.com/docs/stable/postgresql-compatibility) range types, for example, and with them the [exclusion constraint](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/04_double_booking_problem.md) against double bookings. So let the tests of your program run against the new system before you decide. Look at the license too. [YugabyteDB](https://docs.yugabyte.com/stable/faq/general/) is under Apache 2.0. CockroachDB is [free of charge](https://docs.cockroachlabs.com/docs/stable/licensing-faqs) for companies with less than 10 million dollars of revenue, which have to send usage data in return.

Then the question is which of the owner's two problems you have.

*The shop must not close if a data center burns down.* For that a [standby](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/04_synchronous_vs_asynchronous_replication.md) in another place is enough in many cases. It costs less, and the shop is open again after a few minutes. If those minutes are too expensive, or if not a single order may be lost, a distributed database is a good answer, and one round trip per commit is its fair price.

*The customers in Europe wait too long.* A distributed database alone does not help here. If the leader stays in the United States, the round trip stays too, as we have measured. It helps if the data can be divided, so that the orders of European customers have their leader in Europe. Then their commits are short, and only a question about all customers crosses the ocean. If everybody needs the same rows, such as the stock of one book, there is no place that is near to all of them.

*One server can no longer keep up with the writing.* That is the third reason, and the owner does not have this problem. Whether you do can be [calculated](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/07_choosing_database.md). A shop with a million orders in three years writes one every hundred seconds, on average. A single server commits thousands per second.

For the programs in this note the single file `cockroach` is enough. A server that stays starts with the [compose file](https://github.com/djeada/Databases-Notes/blob/main/scripts/cockroach/docker-compose.yml) in this repository. It has no password, so its ports are bound to `127.0.0.1` and can be reached from this computer only. Leave it like that.

## Questions

<details>
<summary>1. A database has five copies in three regions, 2 + 2 + 1, and survives the loss of a region. Could one have the same with three copies, one in each region?</summary>

Yes. Two of three are a majority, and if one region fails, two copies remain. But then the leader has no second copy at home. If its server is only restarted for an update, the lead has to move to another region, and all customers at home suddenly need a round trip for each read. With 2 + 2 + 1 it stays in the region. A commit takes one round trip in both cases.
</details>

<details>
<summary>2. Why does a transaction at home take about one round trip in the database that survives a region, although it contains two inserts and a commit?</summary>

Since the leader is close, it can send the writes to the other copies without waiting for the answers, and go on with the next statement. Only at the commit does it have to wait until all of them have been confirmed. From Europe that does not help, because there the program itself waits for the answer to each statement.
</details>

<details>
<summary>3. The bestseller can be sold 15 times per second. The owner divides its stock over 10 rows, and each buyer takes one of them at random. What is gained and what is lost?</summary>

Up to 150 sales per second are possible, if the buyers spread evenly. In exchange, "how many are left?" has become a sum over ten rows. And towards the end a buyer may find his row empty although there are books in another one. So the program has to try the others before it says "sold out".
</details>

<details>
<summary>4. A read in Europe takes 70 ms. Would it be allowed to simply read the copy that is in Europe?</summary>

Only if an old answer is acceptable. The copy may not yet know the latest commits, because the leader waits only for a majority and not for all. CockroachDB allows it if one asks for the state of a few seconds ago, with `AS OF SYSTEM TIME`. For the description of a book this is a very good bargain, for its stock at the moment of the purchase it is not.
</details>
