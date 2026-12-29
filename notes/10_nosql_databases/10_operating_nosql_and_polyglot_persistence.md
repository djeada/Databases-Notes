# Operating NoSQL and Polyglot Persistence

The bookshop keeps its orders and prices in PostgreSQL. The product pages are read from MongoDB, where each page is one document. On Tuesday the price of *Database Basics* goes up from 15 to 16 euros. The program writes the new price into PostgreSQL, and before it reaches MongoDB somebody restarts the server. From now on the page shows 15 euros and the invoice says 16. Nobody gets an error, today or later.

Using several databases side by side, each for what it does best, is called **polyglot persistence**. This note is about its price. How does a change reach the second store, how do you find out that it has not, and what else must be looked after? First of all, though, comes another question.

## Do you need a second database?

Often the first one can do the job if you let it:

| Wish | Try first in PostgreSQL |
| --- | --- |
| objects of different shapes | a column of type [`jsonb`](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/03_postgresql.md) |
| a page that needs six tables | the right [indexes](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/02_indexing_strategies.md), then a [materialized view](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/04_materialized_views.md) |
| search for words | its [full text search](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/10_specialized_index_structures.md) |
| more readers | a [replica](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/02_master_standby_replication.md) |
| the same answer again and again | a [cache](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/03_database_caching.md), which may forget everything at any time |
| reports over years | [partitions](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/10_partitioning_sharding_and_data_locality.md), a replica only for reports |

A second database pays off when you have measured that this is not enough. "The search takes four seconds with the best index" is a reason. "Our data are documents" is not.

One part of the price can be calculated in advance. Suppose each database is available for 0.999 of the time, and they fail independently. A page that needs both is then available for

$$
0.999\cdot 0.999\approx 0.998
$$

of the time. Instead of 8.8 hours per year it is down for 17.5. That can be avoided if the page still works without the second store, for example without the recommendations.

## Who is right?

If the same price stands in two places, one of them must be the **source**, and all others are copies. Only the source is asked when money is involved, and only the source is changed by the programs. A copy is never corrected by hand. It is made again from the source.

This rule answers many questions that come later. In our shop PostgreSQL is the source of the prices and orders:

<!-- run: postgres -->
```sql
SELECT product_id, title, price_cents FROM products WHERE product_id = 10;
```
```text
 product_id |      title      | price_cents
------------+-----------------+-------------
         10 | Database Basics |        1500
(1 row)
```

MongoDB holds a copy for the pages. It could be the other way round for other data: the reviews of the books might have their home in MongoDB. What matters is that for each fact there is exactly one home, and that everybody knows which.

## Writing twice

The obvious way is that the program writes to both. Its first weakness is the one from Tuesday: it can die between the two writes. If you swap the order, the copy knows a price that the source has never heard of. The second weakness needs no accident at all. Two employees change the same price at nearly the same time:

![Two programs write to both databases. A writes 16 euros to PostgreSQL, B writes 17 there and at once to MongoDB, and then the 16 of A arrives in MongoDB](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/10_nosql_databases/10_operating_nosql_and_polyglot_persistence_race.svg)

Both programs have done everything right, and PostgreSQL has 17 euros and MongoDB 16, for good.

How often does this happen? The program [`two_stores.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/10_nosql_databases/two_stores.py) lets 32 clients change 1,600 prices of 100 books. On the way to MongoDB each change needs up to 20 ms. In all rows but the first, a client dies with a probability of 5% before it is finished. At the end the program compares the two databases:

<!-- run: mongo varies: /(?<=one after the other ).*/ /(?<=inside the transaction ).*/ /\d+(?= +0\Z)/ -->
```console
$ python -m two_stores crash
                                    clients   relay     pages with
                                     killed  killed  a wrong price
one after the other                       0       0              2
one after the other                      93       0             11
MongoDB inside the transaction           93       0              5
outbox                                   93       8              0
```

In the first row nobody died, and still some pages show a wrong price, only because of the order of arrival. With the accidents there are more. How many should we expect? A wrong page is repaired by the next change of the same price. So only the *last* change of each book counts, and it is lost with a probability of 5%:

$$
100\text{ books}\cdot 0.05=5 .
$$

This also says when the damage is worst: not in the week with many changes, but afterwards, when nothing changes any more.

The third row sends the price to MongoDB before the transaction in PostgreSQL commits. The row lock then makes the second employee wait, and the race is gone. But a program that dies before the commit leaves behind a price that has never been valid. No clever order helps, because two databases do not share a transaction.

## The outbox

The last row of the table shows zero, although just as many clients have died. Its trick is not to write to the second store at all. The program writes the change into a table next to the prices, *in the same transaction*. This table is called an **outbox**:

<!-- run: postgres -->
```sql
CREATE TABLE outbox (id bigserial PRIMARY KEY, product_id int NOT NULL, price_cents int NOT NULL);
BEGIN;
UPDATE products SET price_cents = 1600 WHERE product_id = 10;
INSERT INTO outbox (product_id, price_cents) VALUES (10, 1600);
COMMIT;
SELECT * FROM outbox;
```
```text
CREATE TABLE
BEGIN
UPDATE 1
INSERT 0 1
COMMIT
 id | product_id | price_cents
----+------------+-------------
  1 |         10 |        1600
(1 row)
```

Either both rows are there or none. A second program, the **relay**, looks into the table every moment, carries the changes over, and deletes them after MongoDB has confirmed them:

<!-- run: mongo -->
```python
import os
import psycopg
from pymongo import MongoClient

pages = MongoClient(os.environ["MONGODB_URL"]).shop.pages
pages.insert_one({"_id": 10, "title": "Database Basics", "price_cents": 1500, "version": 0})

def relay(db):
    for number, product, price in db.execute("SELECT * FROM outbox ORDER BY id LIMIT 100").fetchall():
        pages.update_one(
            {"_id": product, "version": {"$lt": number}},
            {"$set": {"price_cents": price, "version": number}},
        )
        db.execute("DELETE FROM outbox WHERE id = %s", (number,))

with psycopg.connect("host=127.0.0.1 user=shop dbname=shop", autocommit=True) as db:
    relay(db)
    print(pages.find_one())
    print(db.execute("SELECT count(*) FROM outbox").fetchone())
```
```text
{'_id': 10, 'title': 'Database Basics', 'price_cents': 1600, 'version': 1}
(0,)
```

What if the relay dies between the update and the `DELETE`? Then the row is still there, and the change is carried over again. An outbox delivers each change **at least once**, never exactly once, and so the receiver has to bear repetitions. Here the `version` takes care of it. The number of the outbox row is stored in the document, and a change that is not newer than the document is ignored. "Set the price to 16" is harmless twice anyway. "Raise the price by 1" would not be, so put the new value into the outbox and not the step.

Two details make the order right. The `UPDATE` of the price comes first and locks the row, so two changes of the same book get their numbers in the order in which they take effect. And the relay deletes what it has done, instead of remembering the last number. Numbers are given out before the commit, so number 8 may become visible after number 9. A relay that has noted "done up to 9" would never see it.

The same pattern sends mails and other messages. That is described in the note on [atomicity](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/02_atomicity.md).

## Reading the log of the database

Every database already writes down each change, for its own recovery and for its replicas. You can read along and spare the outbox. For PostgreSQL there are tools such as Debezium, and the technique is called **change data capture**, see the note on [streaming](https://github.com/djeada/Databases-Notes/blob/main/notes/13_big_data/05_streaming_kafka_and_cdc.md). In MongoDB it is built in under the name of [change streams](https://www.mongodb.com/docs/manual/changeStreams/).

So suppose that a text has its home in MongoDB and has to reach the search engine. The reader gets one change and is then switched off. While it is away, two things happen:

```python
books = MongoClient(os.environ["MONGODB_URL"]).shop.books
books.insert_one({"_id": 10, "title": "Database Basics", "pages": 320})

with books.watch() as stream:
    books.update_one({"_id": 10}, {"$set": {"title": "Database Basics, Second Edition"}})
    change = stream.next()
    print(change["operationType"], change["documentKey"], change["updateDescription"]["updatedFields"])
    token = stream.resume_token

books.update_one({"_id": 10}, {"$set": {"pages": 352}})
books.delete_one({"_id": 10})

with books.watch(resume_after=token) as stream:
    for change in (stream.next(), stream.next()):
        print(change["operationType"], change["documentKey"], change.get("updateDescription", {}).get("updatedFields"))
```
```text
update {'_id': 10} {'title': 'Database Basics, Second Edition'}
update {'_id': 10} {'pages': 352}
delete {'_id': 10} None
```

Nothing has been missed, because each change carries a token, and a new reader can go on after it. The reader must store the token itself, and only *after* the change has arrived in the second store. If it dies in between, it gets the change again, so this too is "at least once".

The memory of the server is not endless. Its log, the oplog, has a fixed size, and the oldest entries are overwritten. If the reader stays away longer than the log reaches back, the server refuses the token, and the copy has to be made anew. An outbox has the opposite weakness: it forgets nothing, so it grows as long as the relay stands still.

A stream of changes tells you what has changed in the documents, not why. An outbox can hold a sentence of the business, such as "the order 101 was cancelled by the customer".

## How far behind?

The copy now always arrives at the right price, but later. How much later? Usually a few milliseconds, until the relay stands still, for example during an update. In this run 200 prices per second are changed, and the relay is off from second 3 to second 7. It can carry 600 changes per second:

<!-- run: mongo varies: / *\d+/ -->
```console
$ python -m two_stores pause
changes waiting, every half second:
   18   20   20   20   20   20   70  170  270  370  470  571
  670  770  871  670  320  120   21   20   20   20   20   20
```

![Changes waiting in the outbox: nothing for three seconds, then a rise to 800 during the pause, and two seconds after it the outbox is empty again](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/10_nosql_databases/10_operating_nosql_and_polyglot_persistence_waiting.svg)

The dashed line is a calculation. During the pause $4\text{ s}\cdot 200\text{ per second}=800$ changes pile up. Afterwards new ones keep coming, so the pile shrinks only by the difference of the two speeds:

$$
\frac{800}{600-200}=2\text{ s} .
$$

Look at the denominator. A relay that can carry only 250 per second would keep up on a normal day. But after the same pause it would need $800/50=16$ seconds, and after a night of eight hours 32 hours. Give the relay a good deal more speed than it needs.

Measure the age of the oldest row in the outbox, and let it wake somebody. Also write down what is allowed: "prices on the page are at most one minute old". Then everybody can judge whether a feature may read the copy. The cart may, the invoice may not.

## Trust, but compare

Even a good relay has bugs, and somebody will correct a document by hand one day. So a job should compare both sides regularly:

<!-- run: mongo -->
```python
def differences(db):
    prices = dict(db.execute("SELECT product_id, price_cents FROM products").fetchall())
    copies = {page["_id"]: page.get("price_cents") for page in pages.find()}
    return {product: (prices.get(product), copies.get(product))
            for product in sorted(prices.keys() | copies.keys())
            if prices.get(product) != copies.get(product)}

pages.update_one({"_id": 10}, {"$set": {"price_cents": 1}})
with psycopg.connect("host=127.0.0.1 user=shop dbname=shop", autocommit=True) as db:
    print(differences(db))
```
```text
{10: (1600, 1), 20: (2500, None), 30: (1800, None)}
```

It finds the document that has just been spoiled, and also two books that have never got a page. A change that is on its way looks like a difference as well, so check the suspects a second time a minute later. For large tables compare counts and checksums of ranges first, and look closer only where they differ.

The repair is the same as the first filling: read the source, write the copies. Try it out before you need it, and measure how long it takes. If a program loads 40,000 documents per second, a million orders take 25 seconds, but 500 million take three and a half hours. A copy that takes a day to rebuild is something you have to protect like a source.

## What has to be looked after

Every database that you add brings the same duties once more. They do not depend on its family:

| Duty | Question that somebody must be able to answer |
| --- | --- |
| access | Who may log in, from where, and is a password required at all? |
| updates | How is a new version installed, and who reads about security holes? |
| backups | When was the last one *restored*, and how long did it take? |
| watching | How full are disk and memory, how old are the replicas, what is slow? |
| schema | Which forms of the data are in there, and who converts the old ones? |
| people | Who can repair it at night? |

The first question is no joke. A `mongod` started without further settings accepts everybody who reaches it, and so does a Redis server on the same computer. They listen only to their own computer by default, and trouble begins when somebody changes that alone. See the notes on [hardening](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/11_database_hardening_and_patch_management.md) and on [monitoring](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/05_performance_monitoring_and_tuning.md).

What to watch differs from product to product. For MongoDB these lines are a start:

<!-- run: mongo varies: /\d[\d.]*/ -->
```javascript
const now = db.serverStatus(), cache = now.wiredTiger.cache;
({
  connections: now.connections.current,
  cache_used_percent: 100 * cache["bytes currently in the cache"] / cache["maximum bytes configured"],
  oplog_reaches_back_hours: db.getReplicationInfo().timeDiffHours,
  logged_as_slow_from_ms: db.getProfilingStatus().slowms
});
```
```text
{
  connections: 10,
  cache_used_percent: 3.0481047928333282,
  oplog_reaches_back_hours: 0.01,
  logged_as_slow_from_ms: 100
}
```

In Redis watch the used memory and the number of evicted keys, in Cassandra the size of the largest partitions and the compactions that are waiting, in a search engine the state of the shards. The notes on [Redis](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/10_redis.md), [Cassandra](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/11_cassandra.md) and [Elasticsearch](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/12_elasticsearch_and_opensearch.md) explain them.

Two duties become harder with several stores. The first is the **backup**. The backups of two databases are never from the same moment. If PostgreSQL is set back to last night, MongoDB still knows prices from this morning. Do not try to fit them together. Restore the source and rebuild the copies.

The second is **deleting**. If Carol asks you to delete her data, they must disappear from every store, including the caches, the search engine and the outbox. A deletion therefore has to go through the same relay as every other change, and the comparison must look for documents that no longer have a source, as above. What the law asks for is a subject of the note on [auditing and compliance](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/10_auditing_compliance_and_data_governance.md).

## Questions

<details>
<summary>1. The relay deletes the row from the outbox first and then writes to MongoDB. What changes?</summary>

If it dies in between, the change is lost for good. Now it is delivered *at most once*. The page keeps the old price until the next change of this book, as with writing twice. The order "deliver, then forget" is what makes the outbox safe, and repetitions are its price.

</details>

<details>
<summary>2. To be faster, you start two relays. Both read the oldest 100 rows. What can go wrong, and is the final price still right?</summary>

Both carry the same changes, which is wasteful but harmless. They can also overtake each other: one writes change 9 of a book, and then the other writes change 7. Without the version the old price would stay. With `version: {$lt: 7}` the update finds no document, and nothing happens. If they shall share the work, let each read with `FOR UPDATE SKIP LOCKED`, inside a transaction that ends with the `DELETE`.

</details>

<details>
<summary>3. After saving a new price, the employee is shown the product page and sees the old price. He saves again. What would you do?</summary>

The page reads the copy, which is a moment behind. Show him the page from the source after a change, or show the value that he has just entered. Making the relay faster only makes the case rarer. The same problem exists with replicas and is treated in the note on [eventual consistency](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/07_eventual_consistency.md).

</details>

<details>
<summary>4. The relay carries 300 changes per second, and 200 arrive. How long may it stand still if the copy shall have caught up ten minutes after the restart?</summary>

It gains 100 changes per second, so 60,000 in ten minutes. They pile up in $60{,}000/200=300$ seconds. The relay may stand still for five minutes. In general the time to catch up is the length of the pause times $200/(300-200)=2$.

</details>
