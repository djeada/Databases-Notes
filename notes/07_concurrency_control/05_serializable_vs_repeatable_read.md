# Serializable and Repeatable Read

Carol runs a reading group, and she lets Alice and Bob order on her account. The bookshop trusts her, but only so far: a customer may have at most two open orders. One is open already, number 104. Now Alice and Bob both order in the same second. The program counts the open orders, finds one, and so accepts another.

<!-- run: postgres -->
```sql
INSERT INTO orders VALUES (104, 3, '2025-01-13', 'open');
```

```text
A> BEGIN ISOLATION LEVEL REPEATABLE READ;
BEGIN
B> BEGIN ISOLATION LEVEL REPEATABLE READ;
BEGIN
A> SELECT count(*) FROM orders WHERE customer_id = 3 AND status = 'open';
 count
-------
     1
(1 row)
B> SELECT count(*) FROM orders WHERE customer_id = 3 AND status = 'open';
 count
-------
     1
(1 row)
A> INSERT INTO orders VALUES (105, 3, '2025-01-13', 'open');
INSERT 0 1
B> INSERT INTO orders VALUES (106, 3, '2025-01-13', 'open');
INSERT 0 1
A> COMMIT;
COMMIT
B> COMMIT;
COMMIT
A> SELECT count(*) FROM orders WHERE customer_id = 3 AND status = 'open';
 count
-------
     3
(1 row)
```

Carol has three open orders. Nobody has overwritten anything, nobody had to wait, there was no error, and the transactions ran at a level that is higher than the default of PostgreSQL. What does the level promise, if not this?

## Two different promises

REPEATABLE READ makes a promise to a single transaction: what you have read stays as it was until you are done. That promise was kept. Alice could have counted ten times and would always have found one.

SERIALIZABLE makes a promise about all transactions together: the result is one that could also have come about if they had run one after the other, in some order. Try it with the two orders. If Alice goes first, Bob counts two and is refused. If Bob goes first, Alice is refused. There is no order in which both succeed. So the result above is a **serialization anomaly**, and at the level SERIALIZABLE it must not happen.

This kind, in which two transactions read the same thing and then write *different* rows, is called **write skew**. If both had changed the same row, it would have been a [lost update](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/04_double_booking_problem.md), and the database would have had a chance to notice. Here it can only notice if it remembers what was read.

## Five accidents at four levels

Three more accidents are possible, all of them because a transaction sees the work of another too early or only partly. A **dirty read** gets a value that has not been committed and perhaps never will be. A transaction that reads a row twice may find that somebody has changed it in between; the books call this a **non-repeatable read**, and in the tables below it is the changed row. And if it repeats a search, there may be rows that were not there before, so-called **phantoms**.

The SQL standard describes its four levels by these three accidents. READ UNCOMMITTED excludes none, READ COMMITTED the first, REPEATABLE READ the first two, and SERIALIZABLE all three and every other anomaly too. These are minimum demands, and a database may do better. What it really does is best found out by trying. The program [`anomalies.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/07_concurrency_control/anomalies.py) plays the steps of all five accidents with two clients at every level. In its table `yes` means that the accident happened. `no` means that the transaction kept seeing the old state, `waited` that a lock held up the second session, and `refused` that one of the two got an error.

```console
$ python -m anomalies
                  dirty read   changed row  phantom      lost update  write skew
READ UNCOMMITTED  no           yes          yes          yes          yes
READ COMMITTED    no           yes          yes          yes          yes
REPEATABLE READ   no           no           no           refused      yes
SERIALIZABLE      no           no           no           refused      refused
```

This is PostgreSQL. It has no dirty reads at any level, and its REPEATABLE READ is better than required, because it shows no phantoms and refuses lost updates. Only the write skew gets through. MySQL, whose default is REPEATABLE READ, does it differently:

<!-- run: mysql -->
```console
$ python -m anomalies
                  dirty read   changed row  phantom      lost update  write skew
READ UNCOMMITTED  yes          yes          yes          yes          yes
READ COMMITTED    no           yes          yes          yes          yes
REPEATABLE READ   no           no           no           yes          yes
SERIALIZABLE      waited       waited       waited       refused      refused
```

Here REPEATABLE READ lets a lost update pass without a word. SERIALIZABLE makes the second session wait, where PostgreSQL lets it work on. SQLite has only one level. In the first column `A` simply went on reading the old value. In the others the two got in each other's way, and one had to wait or was refused:

<!-- run: sqlite -->
```console
$ python -m anomalies
                  dirty read   changed row  phantom      lost update  write skew
(only one level)  no           waited       waited       refused      refused
```

![The three tables as a colored grid: PostgreSQL allows only write skew at REPEATABLE READ, MySQL also the lost update, and at SERIALIZABLE and in SQLite nothing gets through](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/07_concurrency_control/05_serializable_vs_repeatable_read_levels.svg)

So the name of a level in a configuration file tells you little until you know the database. In SQL Server, which was not run for this note, REPEATABLE READ keeps [shared locks on the rows that were read](https://learn.microsoft.com/en-us/sql/relational-databases/sql-server-transaction-locking-and-row-versioning-guide). They cannot change, but new ones can appear, so phantoms are possible. A view of the past is a separate level there, called SNAPSHOT. In Oracle even the level named SERIALIZABLE shows a view of the past and [refuses a change](https://docs.oracle.com/en/database/oracle/oracle-database/23/cncpt/data-concurrency-and-consistency.html) only if somebody else has changed the same row since. By this description it is what PostgreSQL calls REPEATABLE READ, and Carol's account would not be safe with it.

## SERIALIZABLE in PostgreSQL: run and check

Now the same steps at the higher level:

<!-- run: postgres -->
```sql
DELETE FROM orders WHERE order_id > 103;
INSERT INTO orders VALUES (104, 3, '2025-01-13', 'open');
```

```text
A> BEGIN ISOLATION LEVEL SERIALIZABLE;
BEGIN
B> BEGIN ISOLATION LEVEL SERIALIZABLE;
BEGIN
A> SELECT count(*) FROM orders WHERE customer_id = 3 AND status = 'open';
 count
-------
     1
(1 row)
B> SELECT count(*) FROM orders WHERE customer_id = 3 AND status = 'open';
 count
-------
     1
(1 row)
A> INSERT INTO orders VALUES (105, 3, '2025-01-13', 'open');
INSERT 0 1
B> INSERT INTO orders VALUES (106, 3, '2025-01-13', 'open');
INSERT 0 1
C> SELECT DISTINCT relation::regclass, locktype, mode FROM pg_locks WHERE mode = 'SIReadLock' AND relation = 'orders'::regclass;
 relation | locktype |    mode
----------+----------+------------
 orders   | relation | SIReadLock
(1 row)
A> COMMIT;
COMMIT
B> COMMIT;
ERROR:  could not serialize access due to read/write dependencies among transactions
DETAIL:  Reason code: Canceled on identification as a pivot, during commit attempt.
HINT:  The transaction might succeed if retried.
```

Again nobody waited, but Bob's `COMMIT` was refused. PostgreSQL has taken a note of what each transaction has read. These notes are the `SIReadLock` lines, and in spite of the name they block nobody. When somebody writes what another has read, an arrow is drawn. Alice counted before Bob's order was there, so in any order that explains the result she comes before Bob. Bob counted before Alice's order was there, so he comes before her. The arrows form a circle, and no order is left.

![Alice counts and inserts, Bob counts and inserts. One arrow says that Alice comes before Bob, the other that Bob comes before Alice](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/07_concurrency_control/05_serializable_vs_repeatable_read_arrows.svg)

Bob's program receives the error `40001`. It has to repeat the whole transaction and not only the `INSERT`. The second time it counts two open orders and tells him so. A loop for this, with a limited number of attempts, is in the note on [deadlocks](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/02_deadlocks.md).

The check has two limits. It only [watches transactions that run at this level](https://github.com/postgres/postgres/blob/REL_18_STABLE/src/backend/storage/lmgr/README-SSI). If Bob's transaction had run at READ COMMITTED, both orders would have been accepted again. And it is cautious. It does not search for a complete circle but is alarmed when a transaction has an arrow coming in and another going out. So it sometimes refuses transactions that would have done no harm.

## False alarms

How often is that? The program [`many_accounts.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/07_concurrency_control/many_accounts.py) lets 2,000 different customers order through 20 connections. Each transaction counts the open orders of its own customer and adds one, so nobody ever gets in the way of anybody else.

<!-- run: postgres varies: number -->
```console
$ python -m many_accounts
isolation level    index    orders   attempts
REPEATABLE READ    no         2000       2000
SERIALIZABLE       no         2000      24242
REPEATABLE READ    yes        2000       2000
SERIALIZABLE       yes        2000       2386
```

Without an index PostgreSQL has to read the whole table to count the orders of one customer. Then its note says "has read `orders`", and every new order of anybody collides with it. Each transaction needs more than ten attempts on average. With an index on `customer_id` the note covers only one page of the index. This one has 62 such pages, so two customers still meet on the same page now and then, and about 15 percent of the attempts are wasted. At SERIALIZABLE an index is therefore needed for correct transactions to get through, and not only for speed. Short transactions help too, and so does `READ ONLY` for those that write nothing.

## SERIALIZABLE in MySQL: wait first

MySQL keeps the same promise with locks. At this level a `SELECT` inside a transaction also locks what it reads:

<!-- run: mysql -->
```sql
INSERT INTO orders VALUES (104, 3, '2025-01-13', 'open');
```

```text
A> SET SESSION TRANSACTION ISOLATION LEVEL SERIALIZABLE;
Query OK, 0 rows affected
B> SET SESSION TRANSACTION ISOLATION LEVEL SERIALIZABLE;
Query OK, 0 rows affected
A> START TRANSACTION;
Query OK, 0 rows affected
B> START TRANSACTION;
Query OK, 0 rows affected
A> SELECT count(*) FROM orders WHERE customer_id = 3 AND status = 'open';
+----------+
| count(*) |
+----------+
|        1 |
+----------+
1 row in set
B> SELECT count(*) FROM orders WHERE customer_id = 3 AND status = 'open';
+----------+
| count(*) |
+----------+
|        1 |
+----------+
1 row in set
C> SELECT index_name, lock_mode, lock_data FROM performance_schema.data_locks WHERE lock_type = 'RECORD' ORDER BY index_name, lock_data;
+-------------+---------------+------------------------+
| index_name  | lock_mode     | lock_data              |
+-------------+---------------+------------------------+
| customer_id | S             | 3, 104                 |
| customer_id | S             | 3, 104                 |
| customer_id | S             | supremum pseudo-record |
| customer_id | S             | supremum pseudo-record |
| PRIMARY     | S,REC_NOT_GAP | 104                    |
| PRIMARY     | S,REC_NOT_GAP | 104                    |
+-------------+---------------+------------------------+
6 rows in set
A> INSERT INTO orders VALUES (105, 3, '2025-01-13', 'open');
(A waits)
B> INSERT INTO orders VALUES (106, 3, '2025-01-13', 'open');
ERROR 1213 (40001): Deadlock found when trying to get lock; try restarting transaction
(A goes on)
Query OK, 1 row affected
A> COMMIT;
Query OK, 0 rows affected
```

Locking order 104 alone would not help, because the danger comes from orders that do not exist yet. So InnoDB also locks the gaps between the entries of the index on `customer_id`, which it has created for the foreign key. A lock on an entry together with the gap before it is called a **next-key lock**. The entries in the index are 1, 1, 2, 3, and behind them comes the `supremum`. A new order of customer 3 belongs into the last gap, and that one is locked, by both. So Alice waits for Bob and Bob for Alice. It is a deadlock, and one of them has to start again.

The result is the same as in PostgreSQL, but the way there differs. A long report at this level stops the sale in MySQL, because everything it has read stays locked. In PostgreSQL it stops nobody, but it may be refused at the end, after all its work.

## Two views at once in MySQL

At REPEATABLE READ MySQL has a surprise for programs that read first and write later. Alice wants to cancel all open orders of Carol. While she looks at them, Bob adds one:

```sql
DELETE FROM orders WHERE order_id > 104;
```

```text
A> SET SESSION TRANSACTION ISOLATION LEVEL REPEATABLE READ;
Query OK, 0 rows affected
A> START TRANSACTION;
Query OK, 0 rows affected
A> SELECT count(*) FROM orders WHERE customer_id = 3 AND status = 'open';
+----------+
| count(*) |
+----------+
|        1 |
+----------+
1 row in set
B> INSERT INTO orders VALUES (105, 3, '2025-01-13', 'open');
Query OK, 1 row affected
A> SELECT count(*) FROM orders WHERE customer_id = 3 AND status = 'open';
+----------+
| count(*) |
+----------+
|        1 |
+----------+
1 row in set
A> UPDATE orders SET status = 'cancelled' WHERE customer_id = 3 AND status = 'open';
Query OK, 2 rows affected
Rows matched: 2  Changed: 2  Warnings: 0
A> SELECT order_id, status FROM orders WHERE customer_id = 3;
+----------+-----------+
| order_id | status    |
+----------+-----------+
|      104 | cancelled |
|      105 | cancelled |
+----------+-----------+
2 rows in set
A> COMMIT;
Query OK, 0 rows affected
```

She sees one order, cancels two, and then sees both. Ordinary `SELECT` statements show the state at the first reading. `UPDATE`, `DELETE` and `SELECT ... FOR UPDATE` always work on the newest state, since one cannot change the past. PostgreSQL answers the same steps with `UPDATE 1` and leaves Bob's order open. If the row itself had been changed in the meantime, it would refuse the `UPDATE`.

The manual of MySQL [advises against mixing](https://dev.mysql.com/doc/refman/9.7/en/innodb-transaction-isolation-levels.html) the two kinds in one transaction. If a decision depends on what you read, read it with `FOR UPDATE`.

## A row that stands for the rule

You do not need the highest level to protect Carol's account. All that is missing is a place where Alice and Bob must meet. Her own row in `customers` will do: whoever wants to order for her locks this row first, then counts, then inserts. But mind the level:

<!-- run: postgres -->
```sql
DELETE FROM orders WHERE order_id > 104;
```

```text
A> BEGIN ISOLATION LEVEL REPEATABLE READ;
BEGIN
B> BEGIN ISOLATION LEVEL REPEATABLE READ;
BEGIN
A> SELECT name FROM customers WHERE customer_id = 3 FOR UPDATE;
 name
-------
 Carol
(1 row)
B> SELECT name FROM customers WHERE customer_id = 3 FOR UPDATE;
(B waits)
A> INSERT INTO orders VALUES (105, 3, '2025-01-13', 'open');
INSERT 0 1
A> COMMIT;
COMMIT
(B goes on)
 name
-------
 Carol
(1 row)
B> SELECT count(*) FROM orders WHERE customer_id = 3 AND status = 'open';
 count
-------
     1
(1 row)
B> ROLLBACK;
ROLLBACK
```

Bob has waited politely, and yet he counts one and not two. His view was fixed when his first statement began, before the waiting. At READ COMMITTED every statement gets a fresh view, and the same steps show him two. So here the *lower* level is right. In MySQL this trap does not exist, because the view is only made at the first ordinary `SELECT`, which comes after the waiting.

If the customer's row had a column with the number of open orders, a single `UPDATE ... SET open_orders = open_orders + 1 WHERE customer_id = 3 AND open_orders < 2` would do the whole work at any level. The rule must then be kept by everything that opens or closes an order.

## MongoDB

MongoDB has no levels with these names. A change of one document always happens in one step, and most rules can be kept that way. For more than one document there are transactions, which need a replica set. With the read concern `snapshot` they show a view of the past, and so they have the same weakness:

<!-- run: mongo -->
```javascript
db.orders.insertOne({_id: 104, customer_id: 3, status: "open"});
db.customers.insertOne({_id: 3, name: "Carol", open_orders: 1});
```

```text
A> s = db.getMongo().startSession(); a = s.getDatabase("shop"); s.startTransaction({readConcern: {level: "snapshot"}});
B> s = db.getMongo().startSession(); b = s.getDatabase("shop"); s.startTransaction({readConcern: {level: "snapshot"}});
A> a.orders.countDocuments({customer_id: 3, status: "open"});
1
B> b.orders.countDocuments({customer_id: 3, status: "open"});
1
A> a.orders.insertOne({_id: 105, customer_id: 3, status: "open"});
{ acknowledged: true, insertedId: 105 }
B> b.orders.insertOne({_id: 106, customer_id: 3, status: "open"});
{ acknowledged: true, insertedId: 106 }
A> s.commitTransaction();
B> s.commitTransaction();
A> db.orders.countDocuments({customer_id: 3, status: "open"});
3
```

There is no higher level to switch to. The cure is again a common place, here the document of the customer. The two surplus orders are deleted first:

```javascript
db.orders.deleteMany({_id: {$gt: 104}});
```

```text
A> s.startTransaction(); a.customers.updateOne({_id: 3, open_orders: {$lt: 2}}, {$inc: {open_orders: 1}}).modifiedCount;
1
B> s.startTransaction(); try { b.customers.updateOne({_id: 3, open_orders: {$lt: 2}}, {$inc: {open_orders: 1}}); } catch (error) { print(error.codeName, error.errorLabels); };
WriteConflict [ 'TransientTransactionError' ]
A> s.commitTransaction();
```

Bob is refused at once instead of having to wait. The program [`mongo_races.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/07_concurrency_control/mongo_races.py) shows this and the other races of this chapter, first in a careless and then in a careful version:

<!-- run: mongo varies: /\d+(?= documents too many)/ -->
```console
$ python -m mongo_races
race                  careless                              careful
two sales from 5      stock 4                               stock 3 with $inc
                                                            matched 1 and 0 with a version
one evening           2 bookings                            1 booking, 1 refused by a unique index
300 upserts, 8 times  912 documents too many                0 too many with a unique index
failure in a move     9 of 10 copies left                   10 of 10 with a transaction
write conflict        TransientTransactionError             attempt 2 reads 4, not 5, and succeeds
```

"Update or insert" (`upsert`) deserves attention. It looks like one step, but without a unique index several connections can insert the same document at the same time. The last line shows how the driver's `with_transaction` repeats a refused transaction as a whole, with a fresh reading.

## Which level?

If a rule concerns one row, or can be written as a constraint, no level is needed for it; the ways to do that are in the note on [double booking](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/04_double_booking_problem.md). A report that runs several queries and whose numbers must fit together needs REPEATABLE READ. If a rule spans several rows and there is one obvious row that stands for it, lock that row at READ COMMITTED and keep the transaction short.

SERIALIZABLE is for the rest, when many rules overlap and you can no longer say which rows they depend on. It costs a loop around every transaction, indexes for every search, and the discipline that all writers use it. In return you need to think about each transaction only as if it were alone.

## Questions

<details>
<summary>1. The rule is changed: a customer may have only <em>one</em> open order. Do you still need SERIALIZABLE or a lock?</summary>

No. Now it is a rule about uniqueness, and an index can enforce it at every level. In PostgreSQL and SQLite this is a partial index, `CREATE UNIQUE INDEX one_open ON orders (customer_id) WHERE status = 'open'`. MySQL has no partial indexes, but it can index an expression that is `NULL` for all other orders, and `NULL` may occur any number of times:

<!-- run: mysql -->
```sql
CREATE UNIQUE INDEX one_open ON orders ((CASE WHEN status = 'open' THEN customer_id END));
INSERT INTO orders VALUES (106, 3, '2025-01-14', 'open');
INSERT INTO orders VALUES (107, 3, '2025-01-14', 'open');
```

```text
Query OK, 5 rows affected
Records: 5  Duplicates: 0  Warnings: 0

Query OK, 1 row affected

ERROR 1062 (23000): Duplicate entry '3' for key 'orders.one_open'
```

A limit of two cannot be written in this way.

</details>

<details>
<summary>2. A transaction in PostgreSQL at SERIALIZABLE counts Carol's open orders, finds two, and tells Bob "not possible". Then it ends with <code>ROLLBACK</code>. Was the answer reliable?</summary>

Only after a successful `COMMIT` does the database vouch for what was read. Before that the transaction could still have been refused, and its count could belong to a state that no order explains. So commit even if nothing was written, and give the answer afterwards.

</details>

<details>
<summary>3. At REPEATABLE READ in MySQL a program reads a stock of 1, and another customer buys the last copy. Then the program runs <code>UPDATE products SET stock = stock - 1 WHERE product_id = 20 AND stock &gt;= 1</code>. What happens?</summary>

The `UPDATE` works on the newest state, finds a stock of 0 and changes no row. The program must look at this number. If it reads the stock again instead, it still sees the 1 of its snapshot.

</details>

<details>
<summary>4. Why does the lost update get through in MySQL at REPEATABLE READ, while PostgreSQL refuses it?</summary>

In both, Bob's `UPDATE` waits for Alice's commit and then meets a row that is newer than his view. PostgreSQL takes this as a sign that his decision is out of date and gives an error. MySQL applies the change to the newest version and says nothing. The first behavior needs a loop for repeating, the second a program that reads with `FOR UPDATE`.

</details>
