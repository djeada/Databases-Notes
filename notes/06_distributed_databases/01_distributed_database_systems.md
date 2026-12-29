# Distributed Database Systems

The bookshop now runs on two servers. The orders are on the first, the stock on the second. Alice buys a copy of *SQL Practice*, and for that a row must be added on one machine and a number reduced on the other. On a single server these two changes were one transaction, and nobody had to think about it. Between the two machines there is now a cable, and each of them can fail while the other goes on.

A **distributed database** is one that lives on several computers and still behaves, as far as possible, like one. This note is about the words "as far as possible". We let an answer get lost, kill a program at the worst moment, and let two customers wait for each other where nobody can see it.

## Three separate decisions

There are good reasons for a second server. The data or the writes may be too much for one, the shop should survive a broken machine, or customers in Sydney should not wait for Frankfurt. Whatever the reason, three questions have to be answered, and they have little to do with each other.

*Where does a row live?* If the rows are divided, each server has less to do. This is sharding, with its own notes on [the rule](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/03_sharding.md) and on [the arrival of new servers](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/05_consistent_hashing.md).

*How many copies are there of it?* [Replication](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/01_intro_to_replication.md) keeps the shop alive when a machine dies, and lets more people read. It does not help with writing, since every copy has to repeat every write.

*Who decides?* If two servers know different things, or if both have to agree, there must be a rule for whose word counts. This is the hard question, and the rest of this note is mostly about it.

A large database gives an answer to each. Four shards with three copies each are twelve servers, or fewer larger ones, because one machine can hold the first copy of one shard and the second of another. Mostly every server has its own memory and its own disk, and then only messages connect them (*shared nothing*). In some systems all servers use one common storage (*shared disk*). Nothing has to be divided there, but the servers must agree before each change of a page, and the storage must not fail.

## No answer is also an answer

On one computer a function returns a result or an error. Over a network there is a third outcome, and it is the source of most of the trouble: nothing comes back.

![Three sequences between the program and the server. The request is lost, the answer is lost, or the server is slow. In all three the program sees the same silence, but only in the second and third has the order been written](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/06_distributed_databases/01_distributed_database_systems_silence.svg)

The program cannot tell these cases apart. After some seconds it stops waiting, but that is a decision and not a discovery. In particular, a timeout does not mean that nothing has happened.

What should it do then? Trying again seems natural. In [`lost_answer.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/06_distributed_databases/lost_answer.py) a program makes 200 purchases over a bad line. At one of ten `COMMIT`s the connection breaks, half of the time before the server gets the message and half of the time after it. The program connects again and repeats the purchase until it hears that it has worked:

<!-- run: postgres -->
```console
$ python -m lost_answer
purchases  errors seen  orders written
      200           24             213   plain
      200           26             200   with_key
```

The table `plain` holds more orders than there were purchases. Some customers have paid twice. We can calculate how many to expect. An attempt succeeds with probability 0.9, so a purchase needs $1/0.9=1.11$ attempts on average, and 200 purchases see $200\cdot0.11=22$ errors. In half of these cases the order had already been written, which makes about 11 too many.

The second table has one more rule. The program gives each purchase a number *before* the first attempt and sends the same number with each repetition. The column is `UNIQUE`, and the statement ends with `ON CONFLICT DO NOTHING`. Now a repetition does no harm, and there are exactly 200 orders. Such a number is called an **idempotency key**. It costs one column and one index, and it belongs in every request that is sent over a network and must not happen twice, above all into payments.

## All or nothing on two servers

Back to Alice. Suppose that the program simply commits on the first server and then on the second. If it dies in between, there is an order for a book that was never taken from the shelf. The other way round, a book is gone without an order. Neither way is safe, because after the first `COMMIT` there is no way back, and before it nobody knows whether the second will succeed.

So the servers need a state between "open" and "done". In that state a server says: I have checked everything, I have written it to my disk, I can commit it at any time, even after a crash, and I will no longer change my mind. In PostgreSQL this is [`PREPARE TRANSACTION`](https://www.postgresql.org/docs/18/sql-prepare-transaction.html), which we met in the note on [atomicity](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/02_atomicity.md). With it, one program can direct the others. It is called the **coordinator**, and it works in two phases:

1. It asks every server to prepare. If one of them refuses or does not answer, all are told to roll back.
2. If all have promised, it writes the word "commit" to its own disk. Then it tells everybody, and repeats that until everybody has done it.

This is **two-phase commit**. The purchase is decided at one single moment, when that word is on the disk of the coordinator. Before it, everything can be undone, and after it, nothing.

[`purchase.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/06_distributed_databases/purchase.py) is such a coordinator. We start two servers with the small shop, use the first for orders and the second for the stock, and let Alice buy:

```console
$ python -m shards 2 --small
shard 1 runs on 127.0.0.11
shard 2 runs on 127.0.0.12
$ python -m purchase 104
order-104 is complete
$ psql -h 127.0.0.11 -Atc "SELECT order_id, customer_id, status FROM orders WHERE order_id = 104"
104|1|open
$ psql -h 127.0.0.12 -Atc "SELECT stock FROM products WHERE product_id = 20"
7
```

There were 8 copies, and now there are 7 and an order.

## The coordinator dies

Now we kill the coordinator after both servers have promised and before it has decided:

```console
$ python -m purchase 105 --die-before-decision
both servers have promised, and the coordinator is dead
$ for n in 1 2; do psql -h 127.0.0.1$n -Atc "SELECT gid FROM pg_prepared_xacts"; done
order-105
order-105
```

Both servers have a transaction in their hands that belongs to nobody. Bob would like to buy the same book:

```console
$ psql -h 127.0.0.12 -c "SET lock_timeout = '2s'" -c "UPDATE products SET stock = stock - 1 WHERE product_id = 20"
SET
ERROR:  canceling statement due to lock timeout
CONTEXT:  while updating tuple (0,4) in relation "products"
```

He cannot, because the promise includes the lock on the row. If the server let him in, the last copy could be gone, and the promise would be broken. Restarting the server does not help either, since the promise is on the disk:

```console
$ python -m shards kill 2
$ python -m shards start 2
$ psql -h 127.0.0.12 -c "SET lock_timeout = '2s'" -c "UPDATE products SET stock = stock - 1 WHERE product_id = 20"
SET
ERROR:  canceling statement due to lock timeout
CONTEXT:  while updating tuple (0,4) in relation "products"
```

May the server decide for itself after a while? No. If it rolls back, the coordinator may already have written "commit", and the other server has the order. If it commits, the coordinator may have decided against it. The server is **in doubt**, and must wait until someone who knows comes back.

This someone is a new coordinator that reads the old one's log. Its rule is simple. If the log says "commit", commit. If it says nothing, the decision was never made, so nobody has committed, and rolling back is safe:

```console
$ python -m purchase --recover
127.0.0.11: ROLLBACK PREPARED 'order-105'
127.0.0.12: ROLLBACK PREPARED 'order-105'
$ python -m purchase 106 --die-after-decision
the decision is written down, and the coordinator is dead
$ python -m purchase --recover
127.0.0.11: COMMIT PREPARED 'order-106'
127.0.0.12: COMMIT PREPARED 'order-106'
$ psql -h 127.0.0.11 -Atc "SELECT order_id, customer_id, status FROM orders WHERE order_id > 103"
104|1|open
106|1|open
$ psql -h 127.0.0.12 -Atc "SELECT stock FROM products WHERE product_id = 20"
6
```

Order 105 has disappeared on both servers, and order 106, whose coordinator died just after deciding, exists on both. Three purchases, two orders, two books. There was never an order without its book. It only took long.

![Two timelines of coordinator, orders and stock. When everything works, the row in the stock is locked for a moment. When the coordinator dies between the promise and the decision, the lock remains until the recovery](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/06_distributed_databases/01_distributed_database_systems_doubt.svg)

## What it costs, and what big systems do

A purchase on one server needs one safe write to a disk. With two-phase commit each of the $n$ servers writes twice, once for the promise and once for the commit, and the coordinator writes once, which makes $2n+1$. For our two servers these are five instead of one.

Worse is the waiting. The row stays locked from the change until the second message arrives, so for at least one more trip $T$ to the servers and back. A single book can therefore be sold at most $1/T$ times per second. In one building with $T=0.5\thinspace\text{ms}$ nobody notices. Between Frankfurt and Sydney, where light needs [165 ms](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/04_synchronous_vs_asynchronous_replication.md) for both ways, that is 6 copies per second, for the whole world.

And everybody is needed. If each server works with probability 0.99, a purchase that needs two of them works with $0.99^2=0.98$. This is the difference between two-phase commit and **consensus**, two things that are often confused. Two-phase commit asks *all* servers, because each has a different part of the work. In consensus the servers hold *copies* of the same thing, and more than half are enough to decide. Three copies are up with probability [0.9997](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/03_multi_master_replication.md).

Big systems combine them. Every participant is not one server but a group of copies, and so is the coordinator with its log. If a machine dies, the others of its group know what it has promised, and the doubt lasts seconds and not until somebody is called at night. For our purchase the probability rises from 0.98 to $0.9997^2=0.9994$. Google's Spanner is documented [in this way](https://cloud.google.com/spanner/docs/whitepapers/life-of-reads-and-writes): each part of the data, called a split, is copied by the consensus protocol Paxos, and a write that touches several splits uses standard two-phase commit between them. CockroachDB [copies ranges](https://www.cockroachlabs.com/docs/stable/architecture/overview) with the protocol Raft and has [its own variant](https://www.cockroachlabs.com/docs/stable/architecture/transaction-layer) of the atomic commit on top.

If you write your own coordinator, for example with `PREPARE TRANSACTION`, then watch `pg_prepared_xacts`. A forgotten promise not only holds its locks. It also keeps `VACUUM` from cleaning up, and the manual warns that in the extreme case the database shuts down to protect itself. This is why the feature is off unless you set `max_prepared_transactions`.

Most shops avoid all this. The order is written with the state "waiting", a message about it in the same transaction, and the stock server follows a moment later. That is the outbox with its [saga](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/02_atomicity.md). It never blocks, but for a while everybody can see that the two servers disagree. Or one arranges the data so that things which change together live together, and the question does not arise.

## A deadlock that nobody sees

Locks on several servers have another surprise. Alice changes a row on server 1 and then one on server 2. Bob does it the other way round. Each has what the other needs. On one server PostgreSQL [notices such a circle](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/02_deadlocks.md) after one second and stops one of the two. Here is what happens on [our two servers](https://github.com/djeada/Databases-Notes/blob/main/examples/06_distributed_databases/far_deadlock.py):

```console
$ python -m far_deadlock
Alice: gave up after 5 seconds
Bob:   gave up after 5 seconds
$ python -m shards stop
```

Both waited until their own patience was at an end. Server 1 sees that Bob waits for Alice, and server 2 sees that Alice waits for Bob. Neither is unusual, and only both together make a circle. So with several servers, `lock_timeout` is not a luxury. Better still, all programs go through the servers in the same order, as they do with rows.

This is a small case of a general rule. On a distributed database nobody sees the whole. There is not even a common "now", because the clocks differ, and what follows from that is told in the note on [eventual consistency](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/07_eventual_consistency.md). If you look for the reason of a slow request, you need the logs of all servers that took part, and a common number in all of them to connect the lines. The name of the prepared transaction is a good start.

## Bringing rows together

Questions suffer too. As long as a question can be answered on each server and only sums travel, everything is well, and the note on [sharding](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/03_sharding.md) shows how that is done and where it goes wrong. Joins are the difficult case, because two rows can only be compared when they are in the same place.

Take the big shop with $L=1{,}820{,}490$ order lines and $S=500$ books, spread over $n=4$ servers, and suppose that we want to know the sales for each author. There are two ways. In a **broadcast**, every server gets all the books. Each book is already on one of them and must travel to the other three, so

$$
S(n-1)=500\cdot3=1{,}500
$$

rows travel. In a **shuffle**, both tables are divided anew by the number of the book, so that matching rows meet. A row is by chance already in the right place with probability $1/n$, and the others travel:

$$
(L+S)\left(1-\frac1n\right)=1{,}820{,}990\cdot\frac34=1{,}365{,}743 .
$$

So for a small table the broadcast is a thousand times cheaper. Where is the border? The broadcast wins as long as $S(n-1)<(L+S)(n-1)/n$, which is the same as

$$
S<\frac{L}{n-1} .
$$

For 4 servers the "small" table could have up to 600,000 rows, for 100 servers only 18,000. This is worth knowing when a query that ran well becomes slow after the cluster has grown. The best join is the third kind, where both tables are divided by the same column. Then nothing travels at all. That is why the lines of an order should live where the order lives.

## When one server is enough

Every section above is about a problem that one server does not have. It commits with one write, sees its deadlocks, and joins without a network. The big shop with its million orders, three years of business, is loaded in seconds by an ordinary computer.

So ask what is really missing. If reads are slow, look for a missing index, and then add a copy for reading. If the machine must not be a single point of failure, a primary with a standby is enough, and that is one decision out of the three and not all of them. If somebody has deleted the wrong rows, no number of copies helps, because each of them deletes the rows as well, a moment later. For that you need a [backup](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/01_backup_and_recovery_strategies.md). Only when the data or the writes do not fit on the largest sensible machine is it time to divide them, and then so that nearly every request is still answered by one server.

## Questions

<details>
<summary>1. The coordinator dies after the first of the two <code>COMMIT PREPARED</code> statements. The orders are committed and the stock is still in doubt. What does the recovery do?</summary>

The log says "commit", so it commits whatever it still finds in `pg_prepared_xacts`. On the first server there is nothing left to do, and on the second it completes the purchase. In the meantime one could see the order while the book was still on the shelf. Two-phase commit guarantees that both happen, but not that both become visible at the same moment.

</details>

<details>
<summary>2. The stock server is in doubt and the coordinator is gone. Could it simply ask the orders server?</summary>

Sometimes that helps. If the orders server has committed, the decision was "commit". If it has rolled back or never promised, the decision cannot have been "commit". But if it is also in doubt, neither knows more than the other, and both have to wait. The coordinator may have written its decision before it died. This is the case that we have produced, and it is why two-phase commit is called a blocking protocol.

</details>

<details>
<summary>3. Three shards have three copies each, and a shard works while two of its copies are up. How many servers may fail? How often is the whole database up, if each server is up 99% of the time?</summary>

One failure is always survived, and up to three are if they hit different shards. But two failures in the same shard are enough to stop it. Each shard is up with probability 0.999702, and all three with

```math
0.999702^3=0.99911 .
```

That is 8 hours per year in which something is missing, compared to 88 for a single server.

</details>

<details>
<summary>4. A colleague lets the server generate the idempotency key at the beginning of each request. What is wrong?</summary>

After a lost answer the program sends the request again, and the server generates a new key. The two orders have different keys and both are accepted. The key must describe the intention of the customer. So it is created once, before the first attempt, for example when the page with the "buy" button is shown. Then even a double click on the button is harmless.

</details>
