# Consistency, Transactions and Replication

Alice presses "buy", and the page says "Thank you for your order". One second later the power supply of the database server burns out. The shop has two more servers with copies of the data, and one of them takes over. Is Alice's order there?

In many NoSQL databases the answer is not a property of the product. It is a setting, and often you choose it anew for every single write and every single read. This note shows what the settings do. We let clients order books, kill the server in the middle, and count the confirmed orders that have disappeared. Then we look at one lost order in slow motion, and at Bob, who does not find his own review.

The database is MongoDB, because it has the most settings to look at. At the end you find the same choices in Cassandra, DynamoDB and Redis. Why nobody can have everything when servers cannot reach each other is the subject of the note on the [CAP theorem](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/06_cap_theorem.md).

## Three servers

A **replica set** is a group of MongoDB servers that hold the same data. One of them is the **primary** and takes all writes. It records each change in a list, the *oplog*, and the **secondaries** fetch the list and repeat it. If the primary falls silent, the others elect a new one, and a server needs the votes of a majority to win, here two of three. The program [`replica_set.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/10_nosql_databases/replica_set.py) adds two servers to the one that runs already, all on one computer. Server 3 is configured as if it stood in another building. It holds a copy and votes, but it never becomes primary.

<!-- run: mongo -->
```console
$ python -m replica_set add
$ python -m replica_set show
server 1   127.0.0.1:27017   PRIMARY
server 2   127.0.0.1:27018   SECONDARY
server 3   127.0.0.1:27019   SECONDARY
```

## The primary dies

How many servers must have an order before the shop says "thank you"? That is the **write concern**. With `w: 1` the primary confirms as soon as it has made the change itself. With `w: "majority"` it waits until two of the three servers have written the change to their journals on disk. This has been [the default](https://www.mongodb.com/docs/manual/reference/write-concern/) since version 5.0.

The program [`outage.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/10_nosql_databases/outage.py) lets eight clients insert orders as fast as they can. After three seconds it kills the primary with `kill -9`. The clients go on until the new primary has worked for three seconds. Then the dead server is started again, and the program looks for every order that was confirmed.

<!-- run: mongo varies: /\b[12]\b/ /(?<=confirmed orders ).*/ /(?<=of these missing ).*/ /(?<=longest pause ).*/ /(?<=orders per second ).*/ -->
```console
$ python -m outage 1
server 1 was killed, server 2 took over
confirmed orders   4,752
of these missing   1
errors             0
longest pause      11.3 s
orders per second  736 592 697 1 0 0 0 0 0 0 0 0 0 0 1101 909 502 214
```

<!-- run: mongo varies: /\b[12]\b/ /(?<=confirmed orders ).*/ /(?<=longest pause ).*/ /(?<=orders per second ).*/ -->
```console
$ python -m outage majority
server 2 was killed, server 1 took over
confirmed orders   5,204
of these missing   0
errors             0
longest pause      10.7 s
orders per second  381 385 572 0 0 0 0 0 0 0 0 0 0 567 1184 1058 1057
```

![Orders confirmed per second in both runs. The primary is killed after three seconds, then there are about eleven seconds without any order until the new primary works](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/10_nosql_databases/09_consistency_transactions_and_replication_outage.svg)

In the first run one confirmed order is gone. It existed on the primary alone when it died, because the secondaries fetch the changes a moment later. The size of the loss can be estimated: it is the rate of the orders times the lag of the copies. Here the clients sent about 700 orders per second, so one missing order corresponds to a lag of

$$
\frac{1}{700\text{ per second}}\approx 1.4\text{ ms} .
$$

How many are lost is a matter of luck. In eight runs on the same computer it was between 0 and 104. So a test in which nothing gets lost proves nothing. And the lag grows when a secondary is busy or far away. With a lag of two seconds the same shop loses 1,400 orders. In the second run nothing is missing, because an order counts as confirmed only when a second server has it, and the election makes sure that a server with all these orders wins.

The pause is the same in both. A secondary waits [ten seconds](https://www.mongodb.com/docs/manual/replication/) without a sign of life before it asks for an election. The time can be shortened (`electionTimeoutMillis`), but then a short disturbance of the network is enough to change the primary. And why are there no errors? The driver noticed the broken connection, waited for the new primary and sent the insert once more. This **retryable write** carries a number, so the servers recognize an order that had arrived before the crash and do not insert it twice. The driver does this [once](https://www.mongodb.com/docs/manual/core/retryable-writes/) and only for changes of single documents. An `updateMany` that breaks off is your problem.

Waiting for the majority costs time, as the figure shows. On one computer the three servers share a disk, so do not take the ratio for more than it is. In a real set the price is one round trip to the nearest secondary and one write to its disk. How to calculate it is explained in the note on [synchronous replication](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/04_synchronous_vs_asynchronous_replication.md).

## One lost order in slow motion

The program was too fast to see anything. So we let the power fail in the building of servers 2 and 3, and now only server 1 is left:

<!-- run: mongo -->
```javascript
db.orders.insertOne({_id: 104, customer: "Alice"}, {writeConcern: {w: "majority"}});
```
```text
{ acknowledged: true, insertedId: 104 }
```

```console
$ python -m replica_set kill 2 3
```

In the next seconds Bob and Carol order. Bob's order is written with `w: 1`, Carol's with `w: "majority"` and a time limit of one second:

```javascript
db.orders.insertOne({_id: 105, customer: "Bob"}, {writeConcern: {w: 1}});
try {
  db.orders.insertOne({_id: 106, customer: "Carol"}, {writeConcern: {w: "majority", wtimeout: 1000}});
} catch (error) { error.message; }
db.orders.find();
```
```text
{ acknowledged: true, insertedId: 105 }
waiting for replication timed out
[
  { _id: 104, customer: 'Alice' },
  { _id: 105, customer: 'Bob' },
  { _id: 106, customer: 'Carol' }
]
```

Bob gets his confirmation. Carol gets an error, and yet her order is there. A write concern that is not reached in time does not undo anything. The error means "I do not know whether this will last", and the shop has to look later instead of telling her that the order has failed.

The reader has a choice as well, the **read concern**. The search above used the default, `local`, which shows what this one server has. Here are the same search and two stricter ones:

```javascript
db.orders.find().readConcern("local").toArray().length;
db.orders.find().readConcern("majority");
try {
  db.orders.find().readConcern("linearizable").maxTimeMS(1000).toArray();
} catch (error) { error.message; }
```
```text
3
[ { _id: 104, customer: 'Alice' } ]
operation exceeded time limit
```

`majority` shows only what a majority has confirmed and what no accident can take away any more. Bob and Carol are not in it. `linearizable` goes further. The primary first makes sure that it still is the primary, and for that it needs an answer from a second server. There is none, so the read waits until its time is over. An answer would have been easy to give, but nobody could have vouched for it.

After ten seconds without the others server 1 gives up its role, and then nothing can be written at all. We do not wait for that. The power fails in the first building too, and the servers 2 and 3 come back earlier:

```console
$ python -m replica_set kill 1
$ python -m replica_set start 2 3
$ python -m replica_set wait 2
$ python -m replica_set show
server 1   127.0.0.1:27017   no answer
server 2   127.0.0.1:27018   PRIMARY
server 3   127.0.0.1:27019   SECONDARY
```

Server 2 has been elected with the vote of server 3. The shop goes on, and Alice orders another book. Then server 1 is repaired:

```javascript
db.orders.insertOne({_id: 107, customer: "Alice"});
```
```text
{ acknowledged: true, insertedId: 107 }
```

```console
$ python -m replica_set start 1
$ python -m replica_set follow 1
$ python -m replica_set show
server 1   127.0.0.1:27017   SECONDARY
server 2   127.0.0.1:27018   PRIMARY
server 3   127.0.0.1:27019   SECONDARY
```

```javascript
db.orders.find();
```
```text
[ { _id: 104, customer: 'Alice' }, { _id: 107, customer: 'Alice' } ]
```

The orders 105 and 106 have vanished. When server 1 came back, it compared its oplog with that of the new primary. After order 104 the two lists differ, and there can be only one history. So it went back to the last common point and followed the new one. This is called a **rollback**. The changes that it took back lie in a file, which the server has written into its data folder:

```python
import bson, glob

for name in glob.glob("mongodata/rollback/*-*/*.bson"):
    orders = bson.decode_all(open(name, "rb").read())
    print(*sorted(orders, key=lambda order: order["_id"]), sep="\n")
```
```text
{'_id': 105, 'customer': 'Bob'}
{'_id': 106, 'customer': 'Carol'}
```

![Orders on the three servers over time. Orders 105 and 106 exist only on server 1, which loses them when it returns and takes over order 107 from server 2](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/10_nosql_databases/09_consistency_transactions_and_replication_rollback.svg)

Nobody reads such a file by himself. If you use `w: 1` for anything that matters, somebody has to watch for the folder `rollback` and decide what to do with its contents. It is simpler to keep the default.

## Bob does not find his review

Secondaries may answer reads too. This is the **read preference**, and its default is `primary`. If a server in Bob's town holds a copy, reading there is faster, but the copy may lag behind. The program [`own_writes.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/10_nosql_databases/own_writes.py) writes a review to the primary, asks a secondary for it at once, and does so 1,000 times:

<!-- run: mongo varies: /(?<=w: 1 ).*/ /(?<=w: majority ).*/ -->
```console
$ python -m replica_set wait 2
$ python -m own_writes
w: 1                               1000 of 1000 reviews not found
w: majority                         420 of 1000 reviews not found
majority in a causal session          0 of 1000 reviews not found
$ python -m replica_set stop 1 2 3
```

With `w: 1` the read is nearly always faster than the copy. With `w: "majority"` one of the two secondaries has the review, but the driver picks one of them at random. In half of the cases it asks the other one, and that one is often not quite as far yet.

In the third line the write and the read belong to one **causally consistent session**. With each answer the server sends the time of the oplog, the client passes it on with the next request, and the secondary waits until it has got that far. So Bob always finds his review. The guarantee needs the read concern and the write concern [`majority`](https://www.mongodb.com/docs/manual/core/read-isolation-consistency-recency/) and holds only inside the session. If Bob writes with his phone and then opens the page on his computer, that is another session, unless the shop passes on the time itself. The usual way out is cheaper: read from the primary whatever a customer has just changed, and from the secondaries what may be a little old.

## Transactions

A change of one document is atomic in MongoDB, with everything that the document contains. For several documents there are transactions, and what they protect is shown in the note on [the same change in SQL and MongoDB](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/04_crud_in_sql_vs_nosql.md). Whether several customers can get in each other's way belongs to the note on [isolation levels](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/05_serializable_vs_repeatable_read.md). Here only two things matter, because they have to do with the servers.

The write concern belongs to the commit, not to the single statements. A transaction that commits with `w: 1` can be rolled back as Bob's order was, all of it together.

If the primary dies during a transaction, there are two cases, and the error carries a label that tells them apart. `TransientTransactionError` means that nothing has happened, and the whole transaction can be repeated from its first read. `UnknownTransactionCommitResult` means that the commit was sent and no answer came. Then only the *commit* may be sent again, not the transaction, since the order may exist already. The function `withTransaction` of the drivers [does both](https://www.mongodb.com/docs/manual/core/transactions-in-applications/). It may therefore run your code several times, so nothing in it may send an e-mail or charge a card.

The same uncertainty exists without any transaction, whenever an answer gets lost between the server and the browser. The cure is a name for the order that the *customer's* side chooses. If the page creates the `_id` when it is loaded, a second "buy" fails with a duplicate key, and the shop knows that the first one has worked.

## The same choices elsewhere

| System | Who has to confirm a write | What a read may ask for |
|---|---|---|
| MongoDB | `w: 1`, a number, or `majority` (default) | `local` (default), `majority`, `linearizable`, `snapshot`; primary or secondaries |
| [Cassandra](https://cassandra.apache.org/doc/latest/cassandra/architecture/dynamo.html) | `ONE`, `QUORUM`, `ALL` and others, per statement | the same levels, per statement |
| [DynamoDB](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/HowItWorks.ReadConsistency.html) | no choice in a single region | eventually consistent (default), or strongly consistent at twice the price, but not from global secondary indexes |
| [Redis](https://redis.io/docs/latest/commands/wait/) | the master alone; `WAIT` asks afterwards how many replicas have the change | whatever the server that you ask has |
| PostgreSQL | [`synchronous_commit`](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/04_synchronous_vs_asynchronous_replication.md), per transaction | the primary, or a standby that may lag |

Cassandra has no primary. Any replica takes writes, and the client says how many of the $N$ replicas must answer a write ($W$) and a read ($R$). If

$$
W+R>N ,
$$

the two groups have at least one replica in common, and the read meets the newest confirmed value. With three replicas and `QUORUM` for both this is $2+2=4>3$, so one server is in both groups. With `ONE` for both it is $1+1=2$, and right after the write the chance of asking the one server that has it is only $1/3$. If two clients change the same value at the same time, [the later timestamp wins](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/07_eventual_consistency.md) and the other change disappears, whatever the levels were.

About `WAIT` the documentation of Redis says openly that it [does not make Redis a strongly consistent store](https://redis.io/docs/latest/commands/wait/). A write that has reached a replica is likely to survive, because the best replica is promoted if possible, but nobody promises it. In MongoDB the election is built so that a server without the confirmed changes cannot win.

## Choose for each operation

The bookshop does not need one answer for everything. Orders, payments and stock get `majority`, and they are read from the primary. A page view that is counted for the statistics may be lost, and `w: 1` is good enough for it. The reviews and the lists of recommended books can come from a secondary nearby, as long as the page of the author of a review does not. A report for the accountant must not contain orders that are taken back later, so it reads with `majority` or with `snapshot`, which shows one moment for the whole report.

Do not choose the strongest setting everywhere out of fear, since each `linearizable` read waits for a second server. But weaken a setting only where you can say what happens if the promise is broken. "Eventually consistent" is no such answer. "A review may appear up to one minute late for others" is one, and it can be measured.

None of these settings replaces a backup. A `deleteMany` with the wrong condition is confirmed by the majority in a few milliseconds, and then it is gone everywhere.

## Questions

<details>
<summary>1. The shop adds a fourth server that holds data and votes. How many failures does the set survive now?</summary>

Still one. The majority of four is three, so with two servers down nobody can be elected and no write with `majority` is confirmed. With three servers the majority is two, which also allows one failure. The fourth server makes every confirmation slower, since three servers must have the change instead of two. Only a fifth raises the number of failures to two.

</details>

<details>
<summary>2. To save money a shop uses two servers with data and an <em>arbiter</em>, which votes but has no data. What does this mean for <code>w: "majority"</code>?</summary>

The majority of three voters is two, and only two servers have data. As soon as one of them fails, an order with `majority` can no longer be confirmed, although the arbiter's vote keeps a primary in office. For this reason MongoDB changes the default to `w: 1` [in exactly this case](https://www.mongodb.com/docs/manual/reference/write-concern/), and then orders can be lost again. The arbiter saves a disk and costs the guarantee.

</details>

<details>
<summary>3. Carol's order ended with "waiting for replication timed out". A programmer catches the error and inserts the order again with a new <code>_id</code>. What can happen?</summary>

Carol may get two parcels. The first order was on the primary, and if the secondaries come back in time, it will be confirmed after all. The program must repeat the *same* order with the same `_id`. A duplicate key error then says that it exists, and a read with `majority` says whether it will last.

</details>

<details>
<summary>4. In the slow example server 1 was read with <code>local</code> and showed the orders 105 and 106, which later disappeared. Would it have helped to read from a secondary?</summary>

The secondaries were down. But also in general a secondary with `local` may show changes that are taken back later: it has the change, perhaps no majority does, and the server that wins the next election may be another one. Which server you ask and what you demand from the answer are two independent settings. Only the read concern `majority` excludes changes that can still be rolled back.

</details>
