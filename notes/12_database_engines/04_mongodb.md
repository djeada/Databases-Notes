# MongoDB

The bookshop has stored a million orders in MongoDB, each as one document with its lines inside. A page asks for the orders of Alice. There are seven, and the server reads a million documents to find them. One line of code later it reads seven.

This note looks at MongoDB as a machine: what a document is on disk, how the server finds it, how you see what it did, who has to wait for whom, and which of the features that you read about are in the edition that you have. How to cut the data into documents is the subject of the note on [document modeling](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/05_document_modeling.md), and the language of the queries is explained in the note on [querying](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/03_querying_nosql_databases.md). Everything here ran on version 9.0.9 with the shell `mongosh`. The older shell `mongo`, whose commands `insert`, `update` and `remove` still stand in many tutorials, is no longer delivered with the server.

## A server to play with

The program is called `mongod`. Three commands give you a server that can do everything shown here, and leave no trace outside the folder:

```bash
mkdir data
mongod --dbpath data --bind_ip 127.0.0.1 --replSet shop --fork --logpath mongod.log
mongosh --eval 'rs.initiate()'
```

`--replSet` makes the server a set of replicas with a single member. That looks odd, but transactions and [change streams](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/10_operating_nosql_and_polyglot_persistence.md) exist only in a replica set, and one member is enough for them. `--bind_ip 127.0.0.1` keeps the server on this computer. Without a user and a password it must not be reachable from anywhere else.

A server holds databases, a database holds **collections**, and a collection holds documents. Nothing of this has to be created first. `mongosh shop` opens the database `shop`, and it begins to exist with its first document.

## What a document is

The shell shows documents like JSON, but the server stores **BSON**, a binary form. Python can show us one:

<!-- run: mongo -->
```python
import bson

line = {"product_id": 20, "quantity": 2}
print(bson.encode(line))
print(len(bson.encode(line)), "bytes")
```
```text
b'#\x00\x00\x00\x10product_id\x00\x14\x00\x00\x00\x10quantity\x00\x02\x00\x00\x00\x00'
35 bytes
```

The first four bytes are the length, `#` or 35. Then comes one byte for the type of each value (`\x10` is an integer of 32 bits), the name of the field, a zero byte, and the value. This has two consequences. The types are richer than in JSON: integers of 32 and 64 bits, decimal numbers for money, dates, binary data. And the names of the fields are stored in every single document. Here 18 of 35 bytes are names.

Now the million orders. The program [`mongo_shop.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/12_database_engines/mongo_shop.py) loads them:

```console
$ python -m mongo_shop
customers       50,000
products           500
orders       1,000,000
```

<!-- run: mongo varies: /(?<=(?:orage|index): ')\d+/ -->
```javascript
const size = db.orders.stats();
const megabytes = (bytes) => Math.round(bytes / 1e6) + " MB";
({average: size.avgObjSize, documents: megabytes(size.size), storage: megabytes(size.storageSize), _id_index: megabytes(size.totalIndexSize)});
```
```text
{
  average: 290,
  documents: '291 MB',
  storage: '75 MB',
  _id_index: '28 MB'
}
```

An order has 290 bytes on average, and together they are 291 MB. On disk they take only a quarter of that. The storage engine, **WiredTiger**, packs the documents into blocks of about 32 KB and [compresses](https://www.mongodb.com/docs/manual/core/wiredtiger/) each block, and nothing is easier to compress than the same field names a hundred times in a row. So short names save little on disk. In memory the documents are unpacked. WiredTiger keeps a cache of its own, by default half of the memory after 1 GB has been put aside, so 7.5 GB on a computer with 16 GB. If the documents and indexes in daily use fit into it, the server is fast. If not, each of them has to be fetched from the disk and unpacked again.

A change first goes into the cache and into the **journal**, the [write-ahead log](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/07_crash_recovery_in_databases.md). The journal is written to disk [every 100 ms](https://www.mongodb.com/docs/manual/core/journaling/), or at once if the client asks for it, and the default write concern of a replica set does. Every 60 seconds a checkpoint writes the changed documents to the data files. After a crash the server starts from the last checkpoint and repeats the journal.

## Seven out of a million

Every query can explain itself. The full answer of `explain` is long, so a small function picks out the steps of the plan and the three numbers that matter most:

```javascript
const work = (cursor) => {
  const plan = cursor.explain("executionStats"), steps = [];
  for (let step = plan.queryPlanner.winningPlan; step; step = step.inputStage) steps.unshift(step.stage);
  const done = plan.executionStats;
  return `${steps.join(" > ")}: ${done.totalKeysExamined} keys, ${done.totalDocsExamined} documents, ${done.nReturned} returned`;
};
work(db.orders.find({"customer.id": 1}));
db.orders.createIndex({"customer.id": 1});
work(db.orders.find({"customer.id": 1}));
```
```text
COLLSCAN: 0 keys, 1000000 documents, 7 returned
customer.id_1
IXSCAN > FETCH: 7 keys, 7 documents, 7 returned
```

`COLLSCAN` means that the server has read the whole collection. `IXSCAN` means that it has walked through an index, and `FETCH` that it has then fetched the documents. Each index is a [B-tree](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/06_btree_internals_and_page_splits.md) as in other databases, sorted by the field. Compare the numbers of keys and documents with the number returned. If they are about equal, the server does no useless work. If it examines a hundred documents for each one that it returns, an index is missing or does not fit.

Is that noticeable? The program [`mongo_lookups.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/12_database_engines/mongo_lookups.py) lets four clients search the orders of random customers while a fifth sells copies of *Database Basics*:

<!-- run: mongo varies: / *\d[\d.,]*/ -->
```console
$ python -m mongo_lookups
                 lookups per second    one sale
without index                   3.7     60.7 ms
with index                    426.7      7.3 ms
```

![Without the index a lookup examines a million documents, four clients manage four lookups per second and a sale takes 61 ms. With the index it is seven documents, 427 lookups and 7 ms](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/12_database_engines/04_mongodb_lookups.svg)

The index makes a lookup about a hundred times as fast. The scans also slow down the sale, although it needs one document in another collection and finds it by its `_id`. It is not waiting for a lock. All of them share the same processors and the same cache.

## Which fields, in which order?

The page shows only the newest three orders. With the index on the customer the server still has to fetch all seven and sort them. An index over two fields spares it that:

<!-- run: mongo -->
```javascript
const newest = db.orders.find({"customer.id": 1}).sort({order_date: -1}).limit(3);
work(newest);
db.orders.createIndex({"customer.id": 1, order_date: -1});
work(newest);
work(db.orders.find({"customer.id": 1}, {_id: 0, order_date: 1}));
```
```text
IXSCAN > FETCH > SORT: 7 keys, 7 documents, 3 returned
customer.id_1_order_date_-1
IXSCAN > FETCH > LIMIT: 3 keys, 3 documents, 3 returned
IXSCAN > PROJECTION_COVERED: 7 keys, 0 documents, 7 returned
```

Within one customer the entries are sorted by date, so the server reads three of them and stops. For seven orders this is a trifle, for a customer with 4,493 orders it is not. The rule for the order of the fields is the same as in SQL: first those that are compared for equality, then the one to sort by, then those with a range. Why this is so is explained in the note on [composite indexes](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/07_composite_indexes_and_column_order.md).

The last line shows a query that needs no document at all, because everything it asks for is in the index. `_id` must be switched off for this, since it is returned by default and is not part of the index.

Three further kinds are used often. An index on a field in an array, such as `items.product_id`, gets one entry for each element and finds the orders that contain a book. It cannot replace the documents as above. A **partial** index contains only the documents that meet a condition. A **TTL** index on a date deletes documents some time after it, for example sessions after an hour.

```javascript
db.orders.createIndex({"items.product_id": 1});
work(db.orders.find({"items.product_id": 20}));
db.orders.createIndex({order_date: 1}, {name: "all_dates"});
db.orders.createIndex({order_date: 1}, {name: "open_dates", partialFilterExpression: {status: "open"}});
const sizes = db.orders.stats().indexSizes;
sizes.all_dates > 40 * sizes.open_dates;
```
```text
items.product_id_1
IXSCAN > FETCH: 9287 keys, 9287 documents, 9287 returned
all_dates
open_dates

true
```

Only 15,000 orders are open, and the index over them takes less than a fortieth of the space of the full one. The server uses it only for queries that contain `status: "open"` themselves. Unique indexes work as in SQL. Only for missing fields there is a surprise, see question 2. For [text, places on a map and unknown field names](https://www.mongodb.com/docs/manual/indexes/) there are special kinds.

## When the index is the slower way

An index on the status looks useful for the list of open orders. But the same index will now be used for all queries about the status:

<!-- run: mongo varies: /\d+(?= ms)/ -->
```javascript
db.orders.createIndex({status: 1});
db.orders.find({status: "completed"}).explain().queryPlanner.rejectedPlans;
const timed = (cursor) => work(cursor) + ", " + cursor.explain("executionStats").executionStats.executionTimeMillis + " ms";
timed(db.orders.find({status: "open"}));
timed(db.orders.find({status: "completed"}));
timed(db.orders.find({status: "completed"}).hint({$natural: 1}));
```
```text
status_1
[]

IXSCAN > FETCH: 14966 keys, 14966 documents, 14966 returned, 31 ms
IXSCAN > FETCH: 955369 keys, 955369 documents, 955369 returned, 6306 ms
COLLSCAN: 0 keys, 1000000 documents, 955369 returned, 4186 ms
```

`hint({$natural: 1})` forbids the index, and the query becomes faster. Several runs gave between one and a half and three and a half times, depending on what was in the cache. Nearly all orders are completed. Reading the collection from beginning to end is cheaper than jumping to 955,369 documents one after the other through an index. PostgreSQL knows from its statistics how many rows to expect and would have read the table here. MongoDB mostly chooses differently. It lets the possible plans [race against each other](https://www.mongodb.com/docs/manual/core/query-plans/) for a short time, takes the winner, and remembers it. Here only one index fitted, so there was no race, and the scan was not even considered.

So do not index a field that has only a few values, except partially, for the rare one. And look at the plan with real amounts of data, because on a hundred documents every plan is good.

## Who waits for whom?

A search does not lock what it reads, in MongoDB as in PostgreSQL. What about a change that has to search? We remove all indexes. A transaction puts a note on all orders of Bob, and has to go through the million documents for that. Before it commits, others change an order of somebody else and one of Bob's:

```javascript
db.orders.dropIndexes().ok;
const session = db.getMongo().startSession(), inside = session.getDatabase("shop");
session.startTransaction();
inside.orders.updateMany({"customer.id": 2}, {$set: {note: "call Bob"}}).modifiedCount;
const wrap = (id) => db.runCommand({
  update: "orders", updates: [{q: {_id: id}, u: {$set: {gift: true}}}], maxTimeMS: 1000
}).nModified;
wrap(1);
try { wrap(369479); } catch (error) { error.codeName; }
session.commitTransaction();
wrap(369479);
```
```text
1


9

1
MaxTimeMSExpired

1
```

The transaction has read a million documents and changed nine, and only these nine are taken. Order 1 can be changed at once. Order 369479 belongs to Bob, and whoever wants it has to wait until the transaction ends, here in vain for one second. WiredTiger controls access document by document.

This is a difference to MySQL. There an `UPDATE` without an index [locks every row that it has looked at](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/01_shared_vs_exclusive_locks.md#what-exactly-is-locked), and a missing index can stop the whole shop or lead to deadlocks. In MongoDB a missing index costs time, and a transaction that takes long holds its documents long. But it does not lock more documents, and it is no cause of deadlocks by itself.

What two transactions do to each other when both want the *same* document is a subject of its own. One of them is told `WriteConflict` and has to start again, as the note on [isolation levels](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/05_serializable_vs_repeatable_read.md#mongodb) shows. How far you get without a transaction, with one update of one document, is described in the note on [changing data](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/04_crud_in_sql_vs_nosql.md).

## The commands, old and new

Many tutorials and answers on the web were written for the old shell. This is what the commands are called now:

| Task | Now | In old texts |
| --- | --- | --- |
| add | `insertOne`, `insertMany` | `insert`, `save` |
| change some fields | `updateOne`, `updateMany` with `$set`, `$inc`, `$push` | `update`, with `{multi: true}` |
| replace all but `_id` | `replaceOne` | `update` without `$set` |
| change and get the document | `findOneAndUpdate` | `findAndModify` |
| delete | `deleteOne`, `deleteMany` | `remove` |
| count | `countDocuments`, `estimatedDocumentCount` | `count` |
| new index | `createIndex` | `ensureIndex` |

The new names say how many documents are meant, and that is a real gain. The old `update` changed one document if you forgot `multi`, and the old `remove` deleted all that fitted if you forgot `justOne`.

In the shell, `show dbs`, `show collections` and `db.orders.stats()` give an overview, and `db.currentOp()` shows what is running at the moment.

## Which MongoDB do you have?

There are three, and an article does not always say which one it describes.

**Community** is free of charge. Everything in this note runs on it. Its source code is public, but since October 2018 it has been under the [Server Side Public License](https://www.mongodb.com/legal/licensing/community-edition). Whoever offers MongoDB itself as a service to others must publish the code of the whole service. The Open Source Initiative [does not count it as open source](https://opensource.org/blog/the-sspl-is-not-an-open-source-license). For a shop that uses it as its database this changes nothing. The drivers are under the Apache license.

**Enterprise** has to be paid for and [adds](https://www.mongodb.com/docs/manual/administration/upgrade-community-to-enterprise/) auditing, encryption of the files, logging in through Kerberos, LDAP or OpenID Connect, and a storage engine that keeps [everything in memory](https://www.mongodb.com/docs/manual/core/inmemory/). In the Community edition WiredTiger is the only engine.

**Atlas** is the service in the cloud, run by the company MongoDB. Backups, new versions and failed servers are its work.

Search is the feature that is most often mixed up. A text index with the operator `$text` is part of every server. It finds words, also with other endings. The stages `$search` and `$vectorSearch`, with rankings, typing errors and similar meanings, began as a feature of Atlas. You can run them on [your own servers](https://www.mongodb.com/docs/manual/text-search/) by now, but they need a second program next to `mongod`, called `mongot`. A plain `mongod` refuses them.

## More than one server

One server is enough to learn, but not for a shop that may not stand still. A **replica set** of three servers holds the same data three times, and if the first one fails, the others elect a new one within about ten seconds. What a client may lose or read in the meantime depends on two settings, which the note on [consistency and replication](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/09_consistency_transactions_and_replication.md) tries out with a killed server.

If the data no longer fit on one server, a **sharded cluster** spreads the documents over several replica sets by the value of a chosen field, the shard key. The clients then talk to a program called `mongos`, which knows where each part lies. A query without the shard key has to ask all of them. The choice of this field decides whether the cluster is worth its trouble, see the note on [sharding](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/03_sharding.md).

For backups, `mongodump` writes the documents into files and `mongorestore` loads them again. While others go on writing, the dump shows different collections at different moments, unless you add [`--oplog`](https://www.mongodb.com/docs/database-tools/mongodump/), which also saves the changes made in the meantime. The manual recommends the pair for small databases. For large ones it advises [snapshots of the file system](https://www.mongodb.com/docs/manual/core/backups/), and for a sharded cluster you need a tool that coordinates all the shards.

## When is it a good choice?

It is a good choice when a document is what your program loads and saves as a whole, such as an order, an article, a form with its answers, or a device with its settings, and when these things differ too much from each other for a table. It is also a good choice when the data will grow beyond one server and have a natural key to divide them by.

It is a poor choice when most questions run across all things, such as accounts, stock and reports, or when nearly every change concerns several documents. Transactions and `$lookup` exist for the exceptions. If they become the rule, tables do the same with less work. And if you already run PostgreSQL and need documents for one part only, try its [`jsonb`](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/03_postgresql.md) first, because a second database has to be [looked after](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/10_operating_nosql_and_polyglot_persistence.md) as well.

## Questions

<details>
<summary>1. A query examines 9,287 keys and 9,287 documents and returns 12. The index is used. Is all well?</summary>

No. The index finds the 9,287 orders with this book, and then each one is fetched to test a second condition, which only 12 meet. An index over both fields would examine about 12 keys and 12 documents. That the plan says `IXSCAN` tells you only that some index has been used, not that it fits. Compare the examined documents with the returned ones.

</details>

<details>
<summary>2. The shop creates a unique index on the email of the customers. The first customer without an email can be saved, the second cannot. Why, and what helps?</summary>

An index stores `null` for a [missing field](https://www.mongodb.com/docs/manual/core/index-unique/), and two times `null` is a duplicate. In PostgreSQL several rows with `NULL` are allowed. A partial unique index solves it, since it contains only the documents that have an email:

<!-- run: mongo -->
```javascript
db.people.createIndex({email: 1}, {unique: true, partialFilterExpression: {email: {$type: "string"}}});
db.people.insertMany([{_id: 1}, {_id: 2}, {_id: 3, email: "bob@example.com"}]).acknowledged;
try { db.people.insertOne({_id: 4, email: "bob@example.com"}); } catch (error) { error.codeName ?? error.code; }
```
```text
email_1
true
11000
```

</details>

<details>
<summary>3. Sessions have a TTL index of one hour. May the program rely on the fact that a session it finds is still valid?</summary>

No. A task in the background deletes the expired documents [every 60 seconds](https://www.mongodb.com/docs/manual/core/index-ttl/), and it may fall behind when there is much to delete. The program must compare the date itself. The index keeps the collection small, it does not enforce the rule.

</details>

<details>
<summary>4. The first query of this note became fast with one index. Why not create an index on every field?</summary>

Each index has to be changed with each insert, and with each update of its field. It also takes memory: the index on the customers of a million orders is only 7 MB, but the one on `_id` is 28 MB, and even a dozen small ones take more of the cache than all the orders take on disk. Create an index for a query that you have, look with `explain` whether it is used, and drop those that no query needs. The stage `$indexStats` counts how often each one has been used.

</details>
