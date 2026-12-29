# CRUD in SQL and in MongoDB

Alice orders *Database Basics* and *SQL Practice*. In the relational bookshop that is one row in `orders` and two in `order_items`. In a document database it is one document. Everything that follows is easy to translate: `INSERT` becomes `insertOne`, `SELECT` becomes `find`, `UPDATE` becomes `updateOne`, and `DELETE` becomes `deleteOne`. Create, read, update, delete, or **CRUD** for short.

What does not translate itself is what happens when something goes wrong. Who notices that customer 99 does not exist? What is left behind if a price increase stops in the middle? We do the same things in PostgreSQL and in MongoDB and look at the answers. MongoDB stands here for the document databases. Other families have other operations, which are the subject of the note on [querying](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/03_querying_nosql_databases.md).

## Create

The order in PostgreSQL:

<!-- run: postgres -->
```sql
BEGIN;
INSERT INTO orders VALUES (104, 1, '2025-01-13', 'open');
INSERT INTO order_items VALUES (104, 1, 10, 1, 1500), (104, 2, 20, 1, 2500);
COMMIT;
```

The transaction is necessary, because an order without its lines makes no sense. In MongoDB we first need some books. A **collection** takes the place of the table. It need not be declared, and it comes into being with the first document:

<!-- run: mongo -->
```javascript
db.products.insertMany([
  {_id: 10, title: "Database Basics", price_cents: 1500, stock: 5},
  {_id: 20, title: "SQL Practice", price_cents: 2500, stock: 8},
  {_id: 30, title: "History of Computing", price_cents: 1800, stock: 0}
]);
db.orders.insertOne({
  _id: 104,
  customer: {id: 1, name: "Alice"},
  order_date: ISODate("2025-01-13"),
  status: "open",
  items: [
    {product_id: 10, title: "Database Basics", quantity: 1, unit_price_cents: 1500},
    {product_id: 20, title: "SQL Practice", quantity: 1, unit_price_cents: 2500}
  ]
});
```
```text
{ acknowledged: true, insertedIds: { '0': 10, '1': 20, '2': 30 } }
{ acknowledged: true, insertedId: 104 }
```

The lines are an array inside the order. Here no transaction is needed, since a single document is always written as a whole or not at all. The field `_id` is the primary key. If you leave it out, the driver makes up a value.

Now three mistakes, first in PostgreSQL. A customer who does not exist, a stock that is no number, and a table with a typing error:

<!-- run: postgres -->
```sql
INSERT INTO orders VALUES (105, 99, '2025-01-13', 'open');
INSERT INTO products VALUES (40, 'Graph Theory', 2900, 'five');
INSERT INTO prodcts VALUES (50, 'Compilers', 3100, 4);
```
```text
ERROR:  insert or update on table "orders" violates foreign key constraint "orders_customer_id_fkey"
DETAIL:  Key (customer_id)=(99) is not present in table "customers".
ERROR:  invalid input syntax for type integer: "five"
LINE 1: ...ERT INTO products VALUES (40, 'Graph Theory', 2900, 'five');
                                                               ^
ERROR:  relation "prodcts" does not exist
LINE 1: INSERT INTO prodcts VALUES (50, 'Compilers', 3100, 4);
                    ^
```

The same in MongoDB:

<!-- run: mongo varies: /ObjectId\(.*?\)/ -->
```javascript
db.orders.insertOne({_id: 105, customer: {id: 99}, status: "open"});
db.products.insertOne({_id: 40, title: "Graph Theory", price_cents: 2900, stock: "five"});
db.prodcts.insertOne({title: "Compilers", price_cents: 3100, stock: 4});
show collections;
```
```text
{ acknowledged: true, insertedId: 105 }
{ acknowledged: true, insertedId: 40 }
{
  acknowledged: true,
  insertedId: ObjectId('6b339eecf3e189e83c93e2cb')
}
orders
prodcts
products
```

Everything is accepted. The third command has even created a new collection with the misspelled name, and the book in it will never be found by the shop. That is the other side of the freedom to store any document. You can take a part of it back: MongoDB checks types and required fields if you attach a [validator](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/05_document_modeling.md#the-schema-is-still-there) to the collection, and it can keep values unique through an index. But it has no foreign keys. Whether customer 99 exists is a question that every program has to ask by itself. Keep the wrong stock in mind, we shall meet it again.

## Read

`find` takes a document as a pattern and returns all documents that match it. The second argument names the fields that you want.

```javascript
db.orders.find({"customer.id": 1, status: "open"}, {items: 1});
```
```text
[
  {
    _id: 104,
    items: [
      {
        product_id: 10,
        title: 'Database Basics',
        quantity: 1,
        unit_price_cents: 1500
      },
      {
        product_id: 20,
        title: 'SQL Practice',
        quantity: 1,
        unit_price_cents: 2500
      }
    ]
  }
]
```

In SQL the same page needs a join of `orders`, `order_items` and `products`. How much one saves with that, and at what price, is measured in the note on [document modeling](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/05_document_modeling.md). The language of the patterns, with its traps, and the joins that MongoDB has as well are explained in the note on [querying](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/03_querying_nosql_databases.md).

## Update

A sale takes one copy from the shelf, but only if there is one. SQL puts the condition into `WHERE` and answers with the number of changed rows. MongoDB does the same with a filter and an **update operator**:

<!-- run: postgres -->
```sql
UPDATE products SET stock = stock - 1 WHERE product_id = 10 AND stock >= 1;
UPDATE products SET stock = stock - 1 WHERE product_id = 30 AND stock >= 1;
```
```text
UPDATE 1
UPDATE 0
```

<!-- run: mongo -->
```javascript
db.products.updateOne({_id: 10, stock: {$gte: 1}}, {$inc: {stock: -1}});
db.products.updateOne({_id: 30, stock: {$gte: 1}}, {$inc: {stock: -1}}).matchedCount;
```
```text
{
  acknowledged: true,
  insertedId: null,
  matchedCount: 1,
  modifiedCount: 1,
  upsertedCount: 0
}
0
```

`matchedCount: 0` is the message "sold out", as `UPDATE 0` is in SQL. Searching and changing are one step for the document, so two customers cannot both get the last copy. The other ways to protect it, and what happens without them, are in the note on [double booking](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/04_double_booking_problem.md).

Besides `$inc` there is `$set` to write a value, `$unset` to remove a field, `$push` to append to an array and `$pull` to take something out of it. While her order is open, Alice adds a third book. In SQL that is an `INSERT` into another table, here it is an update of the order, and the condition on the status comes for free:

```javascript
db.orders.updateOne(
  {_id: 104, status: "open"},
  {$push: {items: {product_id: 30, title: "History of Computing", quantity: 1, unit_price_cents: 1800}}}
).modifiedCount;
```
```text
1
```

In PostgreSQL the condition would concern a row of another table, and somebody could complete the order between the check and the insert. It takes a lock on the order to exclude that.

Two traps wait for people who come from SQL. The first is the word *One*. `UPDATE` changes all rows that match, `updateOne` changes the first one that it finds. For all of them there is `updateMany`.

The second is the difference between changing and replacing. `updateOne` insists on operators, but `replaceOne` takes a whole document, and what is not in it is gone:

```javascript
try { db.products.updateOne({_id: 20}, {price_cents: 2600}); } catch (error) { error.message; }
db.products.replaceOne({_id: 20}, {price_cents: 2600}).modifiedCount;
db.products.findOne({_id: 20});
```
```text
Update document requires atomic operators
1
{ _id: 20, price_cents: 2600 }
```

*SQL Practice* has lost its title and its stock. Replacing is right for a program that has read the whole document, owns it, and writes all of it back. If somebody else may have changed the document in the meantime, compare a version number in the filter. We repair the book:

```javascript
db.products.updateOne({_id: 20}, {$set: {title: "SQL Practice", price_cents: 2500, stock: 8}}).modifiedCount;
```
```text
1
```

"Insert it, or change it if it exists" is `INSERT ... ON CONFLICT (product_id) DO UPDATE` in PostgreSQL and `updateOne` with the option `{upsert: true}` in MongoDB. PostgreSQL insists on a unique constraint for this. MongoDB does not, and without a unique index on the searched field two connections can both insert. The note on [isolation levels](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/05_serializable_vs_repeatable_read.md#mongodb) shows 912 surplus documents from this race. `UPDATE ... RETURNING` corresponds to `findOneAndUpdate` with `{returnDocument: "after"}`.

## Many documents, and an error in the middle

A delivery arrives, ten copies of each book:

```javascript
try { db.products.updateMany({}, {$inc: {stock: 10}}); } catch (error) { error.message; }
db.products.find({}, {stock: 1});
```
```text
Plan executor error during update :: caused by :: Cannot apply $inc to a value of non-numeric type. {_id: 40} has the field 'stock' of non-numeric type string
[
  { _id: 10, stock: 14 },
  { _id: 20, stock: 18 },
  { _id: 30, stock: 10 },
  { _id: 40, stock: 'five' }
]
```

Here is the wrong stock again. Nothing can be added to the word "five", so the command fails. But the first three books have been changed before, and they stay changed. If you correct the error and repeat the command, they get another ten copies that nobody has delivered.

PostgreSQL does not let the word into the table, so we need another error. Five copies of each book have been damaged by water, but of one book there are none:

<!-- run: postgres -->
```sql
UPDATE products SET stock = stock - 5;
SELECT product_id, stock FROM products ORDER BY product_id;
```
```text
ERROR:  new row for relation "products" violates check constraint "products_stock_check"
DETAIL:  Failing row contains (30, History of Computing, 1800, -5).
 product_id | stock
------------+-------
         10 |     4
         20 |     8
         30 |     0
(3 rows)
```

In SQL a statement is atomic, no matter how many rows it touches. In MongoDB [a document is atomic](https://www.mongodb.com/docs/manual/core/write-operations-atomicity/), and `updateMany` is a series of independent changes. This is visible even when nothing fails. The program [`half_done.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/10_nosql_databases/half_done.py) raises the price of 40,000 books in one command. Meanwhile a second connection counts how many books have the new price. The eleven numbers are the counts at the start, after each tenth of the time, and at the end:

<!-- run: mongo varies: /(?<=   0 ).*(?= 40000)/ -->
```console
$ python -m half_done
MongoDB, updateMany
         0   3180   7101  11225  15483  19635  23796  27989  31894  35784  40000
MongoDB, updateMany in a transaction
         0      0      0      0      0      0      0      0      0      0  40000
PostgreSQL, UPDATE
         0      0      0      0      0      0      0      0      0      0  40000
```

![Share of the 40,000 books with the new price, as a second connection sees it. With updateMany it rises step by step, in a transaction and in PostgreSQL it jumps from none to all at the end](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/10_nosql_databases/04_crud_in_sql_vs_nosql_half.svg)

While `updateMany` is at work, some customers see old prices and others new ones, and a report that runs at this moment adds up a mixture that never was true. If the server or the program dies, the mixture stays.

## All or nothing

The second line of the experiment shows the remedy. MongoDB has transactions over several documents, and also over several collections, provided that the server belongs to a [replica set](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/09_consistency_transactions_and_replication.md). A set of one server is enough. Let us sell the third book of Alice's order properly, a copy from the shelf and a new status, and let the program fail between the two:

<!-- run: mongo -->
```javascript
const complete = (shop) => {
  shop.products.updateOne({_id: 10}, {$inc: {stock: -1}});
  throw new Error("the program has crashed");
  shop.orders.updateOne({_id: 104}, {$set: {status: "completed"}});
};
db.products.findOne({_id: 10}).stock;
try { complete(db); } catch (error) { error.message; }
db.products.findOne({_id: 10}).stock;
```
```text
14
the program has crashed
13
```

One copy has disappeared from the shelf, and the order knows nothing about it. The same function inside a transaction:

```javascript
const session = db.getMongo().startSession();
try { session.withTransaction(() => complete(session.getDatabase("shop"))); } catch (error) { error.message; }
db.products.findOne({_id: 10}).stock;
```
```text
the program has crashed
13
```

This time the copy is back on the shelf. All commands inside must go through the `session`. A command that uses `db` by mistake runs outside the transaction and is not undone, and there is no warning.

So why not put every `updateMany` into a transaction? The price increase with 40,000 books went well. With 100,000 books it never ends on this small server, which has a cache of 256 MB:

<!-- run: mongo -->
```console
$ python -m big_transaction
attempt 1: WriteConflict, TransientTransactionError
attempt 2: WriteConflict, TransientTransactionError
attempt 3: WriteConflict, TransientTransactionError
books with the new price: 0
```

All changes of an open transaction have to stay in memory. When they fill too much of the cache, the server aborts the largest one. It adds the label that means "temporary, please try again", and `withTransaction` obeys and fails again, until it gives up after two minutes. Besides, a transaction may last [one minute](https://www.mongodb.com/docs/manual/core/transactions-production-consideration/) unless the server is configured differently. Transactions in MongoDB are made for a handful of documents.

For long lists make the command repeatable instead. Give each delivery a number, and let the change leave a mark:

```javascript
db.products.updateOne({_id: 40}, {$set: {stock: 5}});
db.products.updateMany({deliveries: {$ne: 7}}, {$inc: {stock: 10}, $push: {deliveries: 7}}).modifiedCount;
db.products.updateMany({deliveries: {$ne: 7}}, {$inc: {stock: 10}, $push: {deliveries: 7}}).modifiedCount;
```
```text
{
  acknowledged: true,
  insertedId: null,
  matchedCount: 1,
  modifiedCount: 1,
  upsertedCount: 0
}
4
0
```

The change and its mark are in the same document, so they arrive together. After a failure the same command goes on where it has stopped, and a second run finds nothing to do.

## Delete

Can the shop delete a book that somebody has ordered?

<!-- run: postgres -->
```sql
DELETE FROM products WHERE product_id = 10;
```
```text
ERROR:  update or delete on table "products" violates foreign key constraint "order_items_product_id_fkey" on table "order_items"
DETAIL:  Key (product_id)=(10) is still referenced from table "order_items".
```

<!-- run: mongo -->
```javascript
db.products.deleteOne({_id: 10});
db.orders.find({"items.product_id": 10}, {"items.$": 1});
```
```text
{ acknowledged: true, deletedCount: 1 }
[
  {
    _id: 104,
    items: [
      {
        product_id: 10,
        title: 'Database Basics',
        quantity: 1,
        unit_price_cents: 1500
      }
    ]
  }
]
```

PostgreSQL refuses, because an order refers to the book. With `ON DELETE CASCADE` in the definition of the foreign key it would delete the order lines as well, which is right for the lines of a deleted order and a disaster for the orders of a deleted book. MongoDB deletes the book and leaves a number that points to nothing. The order can still be read, because it carries a copy of the title. A design with copies survives this better than one that only refers.

Often one should not delete at all but mark the row, with a date in `deleted_at`. In MongoDB you simply begin to write the new field. In SQL an `ALTER TABLE` comes first, which for an empty column takes PostgreSQL only an instant. The real work is the same in both: from now on every query has to leave out the marked ones, and somebody will forget it.

## Side by side

| | PostgreSQL | MongoDB |
|---|---|---|
| Insert | `INSERT INTO products VALUES (...)` | `db.products.insertOne({...})`, `insertMany([...])` |
| Read | `SELECT title FROM products WHERE stock >= 1` | `db.products.find({stock: {$gte: 1}}, {title: 1})` |
| Change all | `UPDATE products SET stock = stock + 10` | `db.products.updateMany({}, {$inc: {stock: 10}})` |
| Change and return | `UPDATE ... RETURNING *` | `findOneAndUpdate(..., {returnDocument: "after"})` |
| Insert or change | `INSERT ... ON CONFLICT (...) DO UPDATE` | `updateOne(..., {upsert: true})` and a unique index |
| Delete | `DELETE FROM products WHERE product_id = 10` | `db.products.deleteOne({_id: 10})` |
| Answer | number of rows, or an error | `matchedCount`, `modifiedCount`, `deletedCount` |
| Atomic without a transaction | the statement | each document |
| Refuses by itself | wrong types, unknown tables and columns, what constraints forbid | a second document with the same `_id` |

The document database has less to say about your data, and so your programs have to say more. That is a fair exchange if one program owns the data and an order is always handled as a whole. If five programs in three languages write to the same data, the rules belong into the database, and tables are the better place for them.

## Questions

<details>
<summary>1. <code>updateOne</code> answers <code>matchedCount: 1, modifiedCount: 0</code>. What has happened, and is it an error?</summary>

The document was found, but it already had the new value, for example a price of 2500 that was set to 2500. That is not an error. A program that wants to know whether its condition was met must look at `matchedCount`. If it looks at `modifiedCount`, it may report "not found" for a document that is just as it should be.

</details>

<details>
<summary>2. An order has 60 lines. In SQL that is one row and 60 more. Why can another customer never see an order with 30 lines, neither in PostgreSQL nor in MongoDB?</summary>

In PostgreSQL because the lines are inserted in one transaction, and others see its rows only after the commit. Without `BEGIN` they could see the order without lines for a moment. In MongoDB because all lines are in one document, which is replaced as a whole. The boundary of the document does the work of the transaction, and this is an important reason to draw it around things that must agree with each other.

</details>

<details>
<summary>3. A colleague wants to make the price increase safe: he reads all books, calculates the new prices in Python and writes each book back with <code>replaceOne</code>. What is worse now?</summary>

Between reading and writing a customer may buy a copy. The program then writes the old stock back and the sale is lost, although it has touched the price only. `$inc` on the price would leave all other fields alone. The increase also is no more atomic than before, and it takes one round trip per book.

</details>

<details>
<summary>4. In the repeatable delivery every book carries a list of its deliveries. Why not keep a separate collection with the numbers of the deliveries that are done?</summary>

Then the stock and the mark would be in two documents, and the program could fail between the two writes. Either the mark is missing and the books are counted twice, or it is there and some books were never counted. With both in one document this cannot happen. The price is an array that grows with every delivery. If the deliveries come in order, one field with the last number is enough: `{last_delivery: {$lt: 7}}`.

</details>
