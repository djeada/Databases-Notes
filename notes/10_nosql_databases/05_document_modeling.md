# Document Modeling

Alice opens the page "My orders". It shows seven orders with their dates, the titles of the books, quantities and prices. In the relational bookshop these facts lie in three tables, because [normalization](https://github.com/djeada/Databases-Notes/blob/main/notes/02_database_design/02_normalization.md) wants every fact stored in one place, and the page has to collect them. A document database allows you to store the page as it is read: one document per order, with everything in it.

So the main question of document modeling is not whether something *can* be put into a document. Nearly everything can. The question is where a document should end. This note measures what happens at both ends, when too little is inside and when too much is. The rule that comes out is to put together what is read together and changed together, and keep out what grows without limit or belongs to somebody else.

## One page, two shapes

An order from the big shop, as a document:

<!-- run: postgres big -->
```sql
SELECT count(*) AS orders FROM orders;
```
```text
 orders
---------
 1000000
(1 row)
```

<!-- run: mongo -->
```console
$ python -m big_shop csv
$ python -m load_shop csv documents
customers       50,000
products           500
orders       1,000,000
```

```javascript
db.orders.findOne({"customer.id": 1});
```
```text
{
  _id: 122249,
  customer: { id: 1, name: 'Alice' },
  order_date: ISODate('2023-07-16T00:00:00.000Z'),
  status: 'completed',
  items: [
    {
      product_id: 4620,
      title: 'Networks Atlas, Second Edition',
      quantity: 1,
      unit_price_cents: 2900
    }
  ]
}
```

The lines of the order are **embedded**: they are part of the document. The book and the customer are **referenced** by their numbers, `product_id` and `customer.id`, as with a foreign key. But the document also holds a copy of the title and of the name, so that the page needs nothing else.

PostgreSQL has the same million orders in tables. The program [`same_page.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/10_nosql_databases/same_page.py) does three jobs in both databases, with the same indexes, and counts how many rows or documents are fetched, how many pages of the cache are touched, and how large the answer is:

<!-- run: mongo varies: /(?<= )[\d,]+(?= +[\d,]+\Z)/ -->
```console
$ python -m same_page
                                             PostgreSQL                       MongoDB
                                rows     pages     bytes documents     pages     bytes
all orders of Alice               33        77       747         7         8     2,042
copies sold of one book        9,287     6,424         5     9,287     2,638        22
a new title for this book          1                         9,288
```

![Rows or documents fetched for the three jobs. The page needs 33 rows but 7 documents, the count needs the same number in both, and the new title changes one row but more than 9,000 documents](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/10_nosql_databases/05_document_modeling_jobs.svg)

For Alice's page the document wins clearly. Seven documents replace 7 orders, 13 lines and 13 titles, and instead of 77 pages only eight are touched, because each row in PostgreSQL lies somewhere else and has to be looked up through an index. The answer is larger, though. Every document carries the names of its fields, and `unit_price_cents` alone takes 16 letters in every line.

The second job asks across the orders: how many copies of *SQL Practice* have been sold? Now the documents have no advantage. The server has to open 9,287 orders and use one line of each. The third job turns the first one around. The title of the book is corrected. In the tables one row changes. Among the documents every order that contains the book holds a copy, and so 9,288 documents have to be written.

This is the trade in one table. Embedding makes the one question cheap that the document was built for. It does nothing for the others, and every copy has to be paid for when the original changes.

## Is the copy history or a shortcut?

Must the title in old orders be corrected at all? That depends on what the copy means, and it helps to decide this for every copied field and to write it down.

The *price* in an order is history. Alice paid 1,500 cents, and if the book costs 1,900 tomorrow, her order must still say 1,500. This is not even a copy but a fact of its own, which happens to have been equal to the price in the catalog on that day. The relational shop stores `unit_price_cents` in `order_items` for the same reason.

The *title* and the customer's *name* are shortcuts. The truth is in `products` and `customers`, and the copies follow it, at once or later. If the title appears on an invoice, it may be history as well: the invoice shows what was printed on that day. The tax office wants the old name, and the parcel service wants the new one.

The *average rating* of a book is a third kind, a result. It can be calculated again from the reviews at any time, and so it may be wrong for a while.

If two places disagree and nobody can say which one is right, the design is broken. So name the owner of each fact, and for each shortcut the way in which it is refreshed. The refresh itself is an `updateMany` as in the program above. It is not atomic, so it must be [repeatable](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/04_crud_in_sql_vs_nosql.md#many-documents-and-an-error-in-the-middle). If the copy lies in another system, it needs a [reliable messenger](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/10_operating_nosql_and_polyglot_persistence.md).

## A document that grows

Reviews are read together with the book. Shall we put them into the product, in an array? For ten reviews that is convenient. The program [`growing_document.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/10_nosql_databases/growing_document.py) shows what it costs to add one more review of 160 letters when there are many already, and compares it with a collection where each review is a document of its own:

<!-- run: mongo varies: number -->
```console
$ python -m growing_document
            place of                 journal  data files   write    read
reviews  the reviews  document bytes   bytes          KB      ms      ms
     10  product               2,125     667         148     1.5     0.7
     10  their own               237     659         140     2.1     1.2
  1,000  product             208,945     669         632     4.4     1.4
  1,000  their own               237     659         476     1.7     1.2
 10,000  product           2,098,945     670       2,740     8.1     5.0
 10,000  their own               237     659         204     1.6     1.0
 60,000  product          12,648,945     670      15,592    27.8    12.6
 60,000  their own               237     659         908     1.3     1.2
```

The journal receives the change alone, less than 700 bytes, no matter how large the product is. But the journal is only half of the story. At the next checkpoint, usually once per minute, the changed document goes to the data files, and WiredTiger, the storage engine of MongoDB, writes a document always as a whole. With 60,000 reviews that is 15 MB for a text of 160 letters. A review in its own collection costs between 100 KB and 1 MB at a checkpoint, for the last page of the collection and for the indexes. That sounds like much for one review as well, but it does not grow with their number, and the next hundred reviews share it. The server also has to load the whole document into memory to add something to it or to read the three newest reviews.

![What the server writes to its data files for one more review, against the number of reviews. For reviews inside the product it rises from 150 KB to 15 MB, for reviews in their own collection it stays below 1 MB](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/10_nosql_databases/05_document_modeling_growth.svg)

A little arithmetic shows why this is worse than it looks. Let a review have $s$ bytes. When review number $n$ arrives, about $s\cdot n$ bytes are written again, and until there are $n$ reviews the sum is

$$
s\cdot(1+2+\dots+n)\approx\frac{s\thinspace n^2}{2} .
$$

With $s=211$ and $n=10{,}000$ these are 10.5 GB, for reviews that take 2.1 MB in the end. If several reviews arrive between two checkpoints, they share one write, which makes the sum smaller, but the square remains.

At some point it stops altogether. A document may have [16 MB](https://www.mongodb.com/docs/manual/reference/limits/), exactly 16,777,216 bytes. We can calculate when the product is full. A review has 204 bytes here. In an array each element also gets one byte for its type and its position as a *text* with a zero byte at the end: "0", "1" and so on up to "9999" and beyond. That makes $206+d$ bytes for a position with $d$ digits. The first 10,000 reviews together with the head of the document take the 2,098,945 bytes of the table above, and all later ones have five digits:

$$
10{,}000+\frac{16{,}777{,}216-2{,}098{,}945}{211}=79{,}565.3
$$

So 79,565 reviews should fit, and the next one should not:

<!-- run: mongo -->
```python
import os
from growing_document import review
from pymongo import MongoClient

books = MongoClient(os.environ["MONGODB_URL"]).shop.full
books.insert_one({"_id": 10, "title": "Database Basics", "reviews": [review(n) for n in range(79_564)]})
for number in (79_565, 79_566):
    try:
        books.update_one({"_id": 10}, {"$push": {"reviews": review(number)}})
        print(f"review {number:,} has been added")
    except Exception as error:
        print(f"review {number:,}:", error.details["errmsg"])
```
```text
review 79,565 has been added
review 79,566: Plan executor error during update :: caused by :: Resulting document after update is larger than 16777216
```

From now on nobody can review this book. The most successful product of the shop is the first that breaks, and in a test with ten reviews nobody will have noticed. For a book 80,000 reviews are many. For the page views of a product, the messages of a chat or the readings of a sensor they are the work of a day or two.

## A few inside, all outside

The page of the book shows the three newest reviews and the average. So put exactly that into the product, and everything else into a collection of its own:

```javascript
db.products.updateOne({_id: 10}, {$set: {reviews: 0, stars: 0, newest: []}}).modifiedCount;
const addReview = (review) => {
  db.reviews.insertOne(review);
  db.products.updateOne({_id: review.product_id}, {
    $inc: {reviews: 1, stars: review.stars},
    $push: {newest: {$each: [review], $slice: -3}}
  });
};
for (const [customer, stars] of [["Alice", 5], ["Bob", 3], ["Carol", 4], ["Alice", 4], ["Bob", 5]])
  addReview({_id: db.reviews.countDocuments() + 1, product_id: 10, customer, stars});
db.products.findOne({_id: 10}, {title: 1, reviews: 1, stars: 1, newest: 1});
```
```text
1


{
  _id: 10,
  title: 'Database Basics',
  newest: [
    { _id: 3, product_id: 10, customer: 'Carol', stars: 4 },
    { _id: 4, product_id: 10, customer: 'Alice', stars: 4 },
    { _id: 5, product_id: 10, customer: 'Bob', stars: 5 }
  ],
  reviews: 5,
  stars: 21
}
```

`$slice: -3` cuts the array after each `$push`, so the product never grows beyond three reviews. The average is $21/5=4.2$ stars, and it is right without reading a single review. These are two writes, and the program may die between them. For a review that is no tragedy, since the numbers in the product can be calculated again from the collection. For money it would be one, and then both writes belong into a [transaction](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/04_crud_in_sql_vs_nosql.md#all-or-nothing).

A third form lies between the two, the **bucket**. Page views of a book are never read one by one, but by the day or the week. So collect a hundred of them in one document:

```javascript
for (let view = 1; view <= 250; view++)
  db.views.updateOne(
    {product_id: 10, count: {$lt: 100}},
    {$inc: {count: 1}, $push: {customers: view}},
    {upsert: true}
  ).modifiedCount;
db.views.find({}, {_id: 0, product_id: 1, count: 1});
```
```text
1
[
  { product_id: 10, count: 100 },
  { product_id: 10, count: 100 },
  { product_id: 10, count: 50 }
]
```

The filter looks for a bucket with room. If there is none, `upsert` starts a new one. 250 views have become three documents, and an index on `product_id` needs three entries instead of 250. The size of a bucket is a decision: here at most a hundred views are written again for each new one. Buckets by month, as one often sees them, have no such limit, and the month before Christmas will show it. For measurements over time MongoDB can do this by itself in [time series collections](https://www.mongodb.com/docs/manual/core/timeseries-collections/).

## The schema is still there

"Schemaless" means only that the *database* does not ask. Every program that reads `items[0].quantity` relies on a schema. In the note on [CRUD](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/04_crud_in_sql_vs_nosql.md) a book with a stock of "five" was accepted without a word and stopped a delivery later. A **validator** makes the database look:

```javascript
const book = {
  bsonType: "object",
  required: ["title", "price_cents", "stock"],
  properties: {
    title: {bsonType: "string"},
    price_cents: {bsonType: "int", minimum: 0},
    stock: {bsonType: "int", minimum: 0}
  }
};
db.products.insertOne({_id: 6000, title: "Graph Theory", price_cents: 2900, stock: "five"});
db.runCommand({collMod: "products", validator: {$jsonSchema: book}, validationLevel: "moderate"}).ok;
try {
  db.products.insertOne({_id: 6010, title: "Compilers", price_cents: 3100, stock: -1});
} catch (error) {
  print(error.message);
  error.errInfo.details.schemaRulesNotSatisfied[0].propertiesNotSatisfied[0].details;
}
```
```text
{ acknowledged: true, insertedId: 6000 }
1
Document failed validation
[
  {
    operatorName: 'minimum',
    specifiedAs: { minimum: 0 },
    reason: 'comparison failed',
    consideredValue: -1
  }
]
```

The negative stock is refused, with a reason. *Graph Theory* had been there before, and existing documents are not checked. You find them with the same schema turned around:

```javascript
db.products.find({$nor: [{$jsonSchema: book}]}, {title: 1, stock: 1});
```
```text
[ { _id: 6000, title: 'Graph Theory', stock: 'five' } ]
```

With the level [`moderate`](https://www.mongodb.com/docs/manual/core/schema-validation/specify-validation-level/) such old documents can still be changed even if they stay wrong. With `strict`, the default, every change of them must also repair them, and a harmless `$set` on the title would fail because of the stock. So begin with `moderate`, repair what the search finds, and switch to `strict`.

A validator sees one document at a time. It cannot check whether the product of an order exists or whether an e-mail address is used twice. For the second there is the unique index, for the first there is nothing.

## When the shape changes

The shop wants to greet customers by their first name, and so `name` shall become `first_name` and `last_name`. In a collection you can start tomorrow, because old and new documents may live side by side. But then every program must understand both. This is the usual order: first the programs learn to read both forms, then they write only the new one, then the old documents are converted, and at last the old form is removed from the code. The same steps for tables are described in the note on [live migrations](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/04_database_migration.md).

It is tempting to leave out the third step. A program could convert each customer when it changes the document anyway. How long would that take? Say that a customer is converted with his next order:

<!-- run: postgres -->
```sql
SELECT count(*) AS customers,
       count(*) FILTER (WHERE last < '2025-07-01' OR last IS NULL) AS not_seen_for_half_a_year,
       count(*) FILTER (WHERE last < '2025-01-01' OR last IS NULL) AS not_seen_for_a_year
FROM customers LEFT JOIN (SELECT customer_id, max(order_date) AS last FROM orders GROUP BY customer_id) AS seen
    USING (customer_id);
```
```text
 customers | not_seen_for_half_a_year | not_seen_for_a_year
-----------+--------------------------+---------------------
     50000 |                     5524 |                2684
(1 row)
```

After half a year every ninth customer still has the old form, and after a whole year one in twenty. The programs would have to carry both along forever. So let a job convert the rest. It needs no Python, because an update can contain a small pipeline that calculates with the fields of the document:

<!-- run: mongo -->
```javascript
db.customers.updateMany({name: {$exists: true}}, [
  {$set: {words: {$split: ["$name", " "]}}},
  {$set: {first_name: {$first: "$words"}, last_name: {$arrayElemAt: ["$words", 1]}}},
  {$unset: ["name", "words"]}
]).modifiedCount;
db.customers.find({_id: {$in: [1, 4]}});
```
```text
50000
[
  { _id: 1, email: 'alice@example.com', first_name: 'Alice' },
  {
    _id: 4,
    email: 'noah.brown.4@example.com',
    first_name: 'Noah',
    last_name: 'Brown'
  }
]
```

The filter `{name: {$exists: true}}` makes the job repeatable. If it is interrupted, it goes on where it stopped. Alice shows the usual surprise of such a job: she has never given a last name, and so the new field is missing in her document. Real names have more forms than any rule of two words, which is one more reason to look at the result before the old field is deleted.

## Where to put it

The measurements lead to a few questions for every pair of things. Does the smaller one belong to the larger one and die with it, like the lines of an order? Then embed it. Can there be thousands? Then it gets its own collection, and the larger one keeps at most the few that are always shown. Is it looked up by itself, or shared by many, like a publisher or a book? Then refer to it, and copy only the fields that the page needs and that hardly ever change.

If both sides have many of the other, as books and authors do, store the list of numbers on the side where it stays short. A book has three authors, and an author may have written three hundred books. An index on the array `author_ids` finds the books of an author as well.

And where must something be correct at every moment? What belongs together by a rule should be in one document, because there it changes in one step. The number of copies that are free and the number that are reserved are such a pair.

Sometimes the answers contradict each other for every shape that you try. The warehouse asks by book, the customer by order, the accountant by month, and all of them change the data. Then the facts have no natural owner, and that is precisely the situation for which tables were invented. If you see yourself building many copies with jobs that keep them in line, a join is cheaper.

## Questions

<details>
<summary>1. An online atlas stores each country with the list of its cities embedded. Is that dangerous?</summary>

Not because of growth: a country has thousands of cities, not millions, and new ones are rare. With 200 bytes per city, 10,000 cities take about 2 MB, far from the limit. But a page that shows only the name and the flag of the country should not carry 2 MB along. The server has to load the whole document even if the answer leaves the cities out. And if the cities are also searched by name across all countries, each hit opens a whole country. A collection of its own for the cities is the better choice, though for a different reason than size.

</details>

<details>
<summary>2. The shop puts the last three reviews into the product. Now Bob corrects the text of his review. What has to happen?</summary>

Two places may hold it, the collection of the reviews, which owns the text, and the copy in the product, if it is among the newest three. `updateOne({_id: 10, "newest._id": 5}, ...)` with `"newest.$.text"` changes the copy and matches nothing if the review has fallen out of the list. If Bob *deletes* his review, it is harder: a fourth review has to move up, and it must be read from the collection. Deleting is the case that designs with copies most often forget.

</details>

<details>
<summary>3. A product receives 600 reviews per hour, spread evenly, and has 10,000 of them embedded. How much does the server write to its data files per hour for them?</summary>

Not 600 times two megabytes. A checkpoint comes once per minute, and all ten reviews of that minute share it. So the document of 2.1 MB is written 60 times, which is at least 126 MB per hour for $600\cdot211$ bytes, or 127 kB, of new text. That is a factor of a thousand. On a set of three servers each of them does this.

</details>

<details>
<summary>4. For which of the three jobs in the table would a <a href="https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/08_covering_partial_and_expression_indexes.md">covering index</a> change the result, and for whom?</summary>

For the second. With an index on `(product_id, quantity)` PostgreSQL finds both numbers in the index and need not fetch the 9,287 rows at all. MongoDB cannot do the same: an index over fields of an array contains one entry per element, and [such an index cannot cover a query](https://www.mongodb.com/docs/manual/reference/limits/) on the array. The server must open the documents. Questions that go across the documents are the weak side of this shape, also with the best index.

</details>
