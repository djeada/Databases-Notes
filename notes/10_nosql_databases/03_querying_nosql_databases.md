# Querying NoSQL Databases

A customer wants to know which orders contain two copies of *SQL Practice*. In SQL that is a join with two conditions. In a document database it is one short filter, and the first one that comes to mind gives a wrong answer without a word of warning. This note is about asking documents: the filters and their traps, the pipeline that takes the place of `GROUP BY`, and joins, which exist here too. Most examples run in MongoDB. At the end you see why you cannot even ask such a question in some other databases.

These are the orders of the small bookshop as documents:

<!-- run: mongo -->
```javascript
db.orders.insertMany([
  {_id: 101, customer: {id: 1, name: "Alice"}, order_date: ISODate("2025-01-10"), status: "completed",
   items: [{product_id: 10, title: "Database Basics", quantity: 2, unit_price_cents: 1500},
           {product_id: 20, title: "SQL Practice", quantity: 1, unit_price_cents: 2500}]},
  {_id: 102, customer: {id: 1, name: "Alice"}, order_date: ISODate("2025-01-12"), status: "open",
   items: [{product_id: 10, title: "Database Basics", quantity: 1, unit_price_cents: 1500}]},
  {_id: 103, customer: {id: 2, name: "Bob"}, order_date: ISODate("2025-01-12"), status: "completed",
   items: [{product_id: 20, title: "SQL Practice", quantity: 2, unit_price_cents: 2500}]}
]).insertedIds;
```
```text
{ '0': 101, '1': 102, '2': 103 }
```

## A question is a document

A filter looks like the documents that it shall find. A dot leads into a nested document, and an operator such as `$gte` stands where a value would stand. Several fields are joined by "and".

```javascript
db.orders.find({"customer.name": "Alice", order_date: {$gte: ISODate("2025-01-11")}}, {status: 1, order_date: 1});
```
```text
[
  {
    _id: 102,
    order_date: ISODate('2025-01-12T00:00:00.000Z'),
    status: 'open'
  }
]
```

The second argument, the **projection**, chooses the fields. With `.sort({order_date: -1}).limit(20)` you get the newest twenty. For the pages after that do not use `.skip()`. It reads everything that it skips, and the note on [pagination](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/09_pagination_and_large_result_sets.md) shows the better way.

If the field is an array, the filter fits when *one* of the elements fits. So this finds all orders with *SQL Practice*, without a join:

```javascript
db.orders.find({"items.product_id": 20}, {_id: 1});
```
```text
[ { _id: 101 }, { _id: 103 } ]
```

## The wrong parcel

And now the question from the beginning, two copies of book 20:

```javascript
db.orders.find({"items.product_id": 20, "items.quantity": 2}, {_id: 1});
```
```text
[ { _id: 101 }, { _id: 103 } ]
```

Order 101 does not belong there. Alice has two copies of *Database Basics* and one of *SQL Practice*. But one of her lines has the product 20, and one of her lines has the quantity 2, and nobody has said that it must be the *same* line. `$elemMatch` says it:

```javascript
db.orders.find({items: {$elemMatch: {product_id: 20, quantity: 2}}}, {_id: 1});
```
```text
[ { _id: 103 } ]
```

SQL does not know this trap, because a join puts each line into a row of its own, and `WHERE` looks at one row at a time. Whenever two conditions concern the same array, think of `$elemMatch`. The mistake also likes to hide in ranges. `{"items.unit_price_cents": {$gt: 1600, $lt: 2000}}` finds order 101 as well, which has no line in this range, because one price is above 1600 and another is below 2000.

## Nothing found, nothing said

What happens if you misspell a field, or search a number as text?

```javascript
db.orders.find({custmer: 1}).toArray().length;
db.orders.find({"items.product_id": "20"}).toArray().length;
```
```text
0
0
```

Both answers are zero, and neither is an error. A field that no document has is a legal question, and the text "20" is never equal to the number 20. SQL would refuse the first and convert the second. If a search returns nothing, look at one complete document with `findOne()` before you believe it.

A missing field and a field with the value `null` are different things in the documents, but the filter treats them alike:

```javascript
db.customers.insertMany([
  {_id: 1, name: "Alice", phone: "555-0101"},
  {_id: 2, name: "Bob", phone: null},
  {_id: 3, name: "Carol"}
]).acknowledged;
const names = (filter) => db.customers.find(filter).map((customer) => customer.name).toArray().join(", ");
names({phone: null});
names({phone: {$type: "null"}});
names({phone: {$exists: false}});
names({phone: {$ne: "555-0101"}});
```
```text
true

Bob, Carol
Bob
Carol
Bob, Carol
```

`{phone: null}` finds Bob, who has told us that he has no telephone, and Carol, whom nobody has asked. `$type` and `$exists` tell them apart. The last line is a surprise in the other direction: `$ne` also returns documents without the field. In SQL `phone <> '555-0101'` leaves out both Bob and Carol, since a comparison with `NULL` is never true.

## A pipeline next to SQL

How much has each book earned? In SQL:

<!-- run: postgres -->
```sql
SELECT p.title, sum(i.quantity) AS copies, sum(i.quantity * i.unit_price_cents) AS cents
FROM orders AS o
JOIN order_items AS i USING (order_id)
JOIN products AS p USING (product_id)
WHERE o.status = 'completed'
GROUP BY p.title
ORDER BY cents DESC;
```
```text
      title      | copies | cents
-----------------+--------+-------
 SQL Practice    |      3 |  7500
 Database Basics |      2 |  3000
(2 rows)
```

`find` can only return documents, not calculate across them. For that there is the **aggregation pipeline**, a list of stages. The documents flow from one stage into the next, and each stage changes the stream:

<!-- run: mongo -->
```javascript
const revenue = [
  {$match: {status: "completed"}},
  {$unwind: "$items"},
  {$group: {
    _id: "$items.title",
    copies: {$sum: "$items.quantity"},
    cents: {$sum: {$multiply: ["$items.quantity", "$items.unit_price_cents"]}}
  }},
  {$sort: {cents: -1}}
];
db.orders.aggregate(revenue);
```
```text
[
  { _id: 'SQL Practice', copies: 3, cents: 7500 },
  { _id: 'Database Basics', copies: 2, cents: 3000 }
]
```

The same rows. To see what happens inside, cut the pipeline off after each stage and count what comes out:

```javascript
[0, 1, 2, 3, 4].map((stages) => db.orders.aggregate(revenue.slice(0, stages)).toArray().length);
```
```text
[ 3, 2, 3, 2, 2 ]
```

![The pipeline with its documents: three orders, two of them completed, unwound into three lines, grouped into two books and sorted by revenue](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/10_nosql_databases/03_querying_nosql_databases_pipeline.svg)

`$match` is the `WHERE` and leaves two of three orders. `$unwind` makes one document per line and so undoes the embedding. It is the join with `order_items`, for which no other collection has to be read. `$group` is `GROUP BY`, and its `_id` is what is grouped by. A second `$match` after `$group` would be `HAVING`. A name with a dollar sign, `"$items.title"`, means the value of this field, and without it the text itself. If you forget the dollar in `_id`, you get a single group with the name "items.title".

The order of the stages is up to you, and it matters. `$match` belongs at the beginning, because only there can it use an index and spare all later stages work. One trap comes from `$unwind`: an order whose array is empty disappears, as in an inner join. The option `preserveNullAndEmptyArrays: true` keeps it.

Is the pipeline easier or harder than SQL? One reads it from top to bottom, and it can be tested stage by stage. SQL is shorter, and the planner decides on the order of the joins for you. For reports that nobody has thought of yet most people are faster with SQL.

## Joins

The title in the orders is a copy. How many copies are on the shelf now stands only in `products`. A document database is said to need no joins, but it has one:

```javascript
db.products.insertMany([
  {_id: 10, title: "Database Basics", stock: 5},
  {_id: 20, title: "SQL Practice", stock: 8},
  {_id: 30, title: "History of Computing", stock: 0}
]).acknowledged;
db.orders.aggregate([
  {$match: {_id: 101}},
  {$lookup: {from: "products", localField: "items.product_id", foreignField: "_id", as: "books"}},
  {$project: {"books.title": 1, "books.stock": 1}}
]);
```
```text
true
[
  {
    _id: 101,
    books: [
      { title: 'Database Basics', stock: 5 },
      { title: 'SQL Practice', stock: 8 }
    ]
  }
]
```

`$lookup` is a left join. Each order gets a new array with all products whose `_id` occurs among its lines. If there is none, the array is empty and the order stays.

What does it cost? A naive join goes through all products for each order, which for $n$ orders and $m$ products makes $n\cdot m$ documents. We count for 2,000 orders and 500 books, in three ways. The books are searched by a field `number`, first without an index:

```javascript
db.books.insertMany(Array.from({length: 500}, (_, i) => ({_id: i, number: 10 * i, title: "Book " + i}))).acknowledged;
db.sales.insertMany(Array.from({length: 2000}, (_, i) => ({_id: i, product_id: 10 * (i % 500)}))).acknowledged;
const join = [{$lookup: {from: "books", localField: "product_id", foreignField: "number", as: "book"}}];
const cost = (options) => {
  const plan = db.sales.explain("executionStats").aggregate(join, options);
  const winner = plan.queryPlanner.winningPlan.queryPlan;
  return `${winner.strategy}: ${plan.executionStats.totalDocsExamined} documents`;
};
cost({});
cost({allowDiskUse: false});
db.books.createIndex({number: 1});
cost({});
```
```text
true
true


HashJoin: 2500 documents
NestedLoopJoin: 1002000 documents
number_1
IndexedLoopJoin: 4000 documents
```

The first way is better than expected. MongoDB reads both collections once, $2{,}000+500$ documents, and puts the books into a hash table in memory, as PostgreSQL does in a [hash join](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/07_execution_plans_statistics_and_cardinality.md). It may do so only if it is allowed to use the disk in case the memory is too small, and that is the default. Forbid it, and you get the naive join with $2{,}000+2{,}000\cdot500=1{,}002{,}000$ documents. With an index each order leads to one book: 2,000 orders and 2,000 books.

So for all orders at once the join without an index read the least. For a single order the index is better, since then only one book is read instead of 500. The documentation advises to [index the foreign field](https://www.mongodb.com/docs/manual/reference/operator/aggregation/lookup/), and that is right for pages that show a few documents. If you need `$lookup` in every second query, however, your data want to be tables, or the [documents have been cut in the wrong places](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/05_document_modeling.md).

The method `explain` shows for every query how many documents it has looked at. How to read it, and which index helps which filter, is explained in the note on [MongoDB](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/04_mongodb.md).

## When the customer writes the filter

A filter is not a text that is put together, and so SQL injection cannot happen. Something similar can. The login page sends JSON, and the program puts the values into the filter as they are. Here is an attacker who does not know the password. (A real program compares a [hash](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/09_encryption_secrets_and_key_management.md) of the password, but the same hole exists in every search field.)

```python
import json, os
from pymongo import MongoClient

db = MongoClient(os.environ["MONGODB_URL"]).shop
db.accounts.insert_one({"_id": "alice", "password": "correct horse"})

def login(body):
    request = json.loads(body)
    return db.accounts.find_one({"_id": request["user"], "password": request["password"]}) is not None

print(login('{"user": "alice", "password": "guess"}'))
print(login('{"user": "alice", "password": {"$ne": ""}}'))
```
```text
False
True
```

The attacker has sent not a text but a little document, "not equal to nothing", and that is true for every password. The remedy is to insist on the type before the value reaches the filter:

```python
def login(body):
    request = json.loads(body)
    user, password = request["user"], request["password"]
    if not (isinstance(user, str) and isinstance(password, str)):
        return False
    return db.accounts.find_one({"_id": user, "password": password}) is not None

print(login('{"user": "alice", "password": {"$ne": ""}}'))
print(login('{"user": "alice", "password": "correct horse"}'))
```
```text
False
True
```

The same care is needed if customers choose the field to sort by. Compare it with a list of allowed names. And never pass a whole filter from the browser on to the database.

## Where you cannot ask

All this works because MongoDB can look into the documents. Other databases cannot, and there the question must be known before the data are stored. Here is Alice's cart in Redis, a store that finds values by their keys:

<!-- run: redis -->
```text
redis> HSET cart:1 10 2 20 1
(integer) 2
redis> HSET cart:2 20 3
(integer) 1
redis> HGETALL cart:1
1) "10"
2) "2"
3) "20"
4) "1"
```

Whoever knows the key gets the cart at once. "Which carts contain the book 20?" is not a command. You can visit every key and look into each cart in your program, or you can keep a second structure that answers this question, and change it together with the cart:

```text
redis> SADD carts_with:20 1 2
(integer) 2
redis> SMEMBERS carts_with:20
1) "1"
2) "2"
```

The other families lie between these two. Cassandra finds rows by a partition key and lets you choose a range within the partition; for anything else you store the same data again in another order, see [wide-column modeling](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/07_wide_column_modeling.md). Neo4j begins at a node and follows its relationships, which is the subject of [graph modeling](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/08_graph_modeling.md). The more a database lets you ask, the less you must know beforehand. The less it lets you ask, the more surely each question that it allows is a fast one.

## Questions

<details>
<summary>1. How do you find the orders that do <em>not</em> contain the book 20, and what does <code>{"items.product_id": {"&#36;ne": 20}}</code> return?</summary>

The filter with `$ne` is right here: it returns the orders in which no line has the product 20, that is 102. Negation turns the rule around. While `=` asks whether *one* element fits, `$ne` asks that *none* does. If you want the orders that contain at least one *other* book than 20, that is a different question, and it needs `{items: {$elemMatch: {product_id: {$ne: 20}}}}`, which finds 101 and 102.

</details>

<details>
<summary>2. A colleague puts <code>&#36;unwind</code> before <code>&#36;match</code> in the revenue pipeline. Does the result change? Does the work?</summary>

The result is the same, because the status is the same for all lines of an order. The work grows: first all orders are taken apart, and then most of the pieces may be thrown away. In simple cases the optimizer of MongoDB moves the `$match` to the front by itself. If the condition concerns the lines, for example the product, two filters are needed: one before `$unwind` to skip the orders without this book, with the help of an index, and one after it to drop the other lines of the same order.

</details>

<details>
<summary>3. The join of 2,000 sales with 500 books read 2,500 documents without an index and 4,000 with one. For how many sales is the index the better way?</summary>

With $n$ sales the hash join reads $n+500$ documents, and the index leads to $2n$. The two are equal at $n=500$, the number of the books. For fewer sales the index is better, for more the hash join. In general the hash join reads each collection once, so it wins when nearly everything is needed, and the index wins when only little is. In our example the planner took the index as soon as there was one, although the hash join would have read less.

</details>

<details>
<summary>4. Why would the attack with <code>{"&#36;ne": ""}</code> not work against a login form that is sent as an ordinary web form, <code>user=alice&amp;password=guess</code>?</summary>

There all values arrive as text, and a text is never an operator. But do not rely on it. Some web frameworks turn `password[$ne]=` in a form into exactly such a nested value. Only the check of the type in the program is safe, whatever the request looks like.

</details>
