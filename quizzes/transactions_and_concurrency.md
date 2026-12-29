# Transactions and Concurrency Quiz

Notes: [TCL: BEGIN, COMMIT, ROLLBACK, and SAVEPOINT](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/05_transaction_control_language_tcl.md), [Transactions: One Business Operation, One Unit of Work](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/01_transactions_intro.md), [Atomicity: All of It or Nothing](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/02_atomicity.md), [Consistency: The Rules That Data Must Obey](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/03_consistency.md), [Isolation](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/04_isolation.md), [Durability: What "Your Order Is Confirmed" Is Worth](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/05_durability.md), [Shared and Exclusive Locks](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/01_shared_vs_exclusive_locks.md), [Deadlocks](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/02_deadlocks.md), [Two-Phase Locking](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/03_two_phase_locking.md), [The Double-Booking Problem](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/04_double_booking_problem.md), [Serializable and Repeatable Read](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/05_serializable_vs_repeatable_read.md)

Alice and Bob press "buy" in the same second. Say what ends up in the tables, who has to wait, and what a program must do after an error. The names of isolation levels mean different things in different databases, so each question says which database it is about.

#### Q. What has changed for book 10 after this transaction in PostgreSQL?

```sql
BEGIN;
UPDATE products SET stock = stock + 1 WHERE product_id = 10;
SAVEPOINT new_price;
UPDATE products SET price_cents = 2000 WHERE product_id = 10;
ROLLBACK TO SAVEPOINT new_price;
COMMIT;
```

* [x] The stock, but not the price
* [ ] The price, but not the stock
* [ ] Both the stock and the price
* [ ] Neither the stock nor the price

> **Explanation:** `ROLLBACK TO` takes back what came after the mark and leaves the transaction open, so the `COMMIT` stores the rest. A savepoint is a place to go back to and not a small commit. If the program had died before the `COMMIT`, the stock would be unchanged as well.

#### Q. A checkout in MySQL takes one copy of book 10 from a stock of 5. The `INSERT` of the order then fails because the number is taken. The program does not look at the error and sends `COMMIT`. What is stored?

* [ ] Stock 5, no order
* [x] Stock 4, no order
* [ ] Stock 5, one order
* [ ] Stock 4, one order

> **Explanation:** In MySQL and SQLite an error undoes only the statement that failed, and the transaction stays open. PostgreSQL refuses everything after the error and answers the `COMMIT` with `ROLLBACK`, so there the stock is 5. In every database the program should send `ROLLBACK` after an error.

#### Q. Inside a checkout `UPDATE products SET stock = stock - 1 WHERE product_id = 30 AND stock >= 1;` is answered with `UPDATE 0`. What does the program have to do?

* [x] Roll back and tell the customer that the book is sold out
* [ ] Nothing, the database has already rolled back
* [ ] Go on, a copy will be taken as soon as there is one
* [ ] Repeat the statement until it changes one row

> **Explanation:** For the database this was a success that changed nothing. Only the program knows that a purchase without a copy is no purchase, so it has to look at the number of rows. Without the check it writes an order for a book that nobody has.

#### Q. A purchase changes the stock of a book, then asks the credit card company, which takes 300 ms, and then commits. How many copies of this one book can the shop sell per second at most?

* [ ] About 30
* [ ] About 300
* [x] About 3
* [ ] As many as there are connections

> **Explanation:** The row is locked from the `UPDATE` to the `COMMIT`, and all buyers of this book stand in one line. The limit is one divided by the time the lock is held, $1 / 0.3 \approx 3$, however many processors and connections there are. Do slow work before or after the transaction. A `ROLLBACK` could not take back the charge anyway.

#### Q. An order and a row in the table `outbox` are written in one transaction. A second program sends the mail for each row and then marks the row as done. Which accident can still happen?

* [ ] An order stays without a mail for good
* [x] A mail is sent twice
* [ ] A mail is sent for an order that was rolled back
* [ ] An order is stored twice

> **Explanation:** The second program can die after sending and before marking, and then it sends again. In a test with 1,000 orders and many crashes, 26 mails came twice, and no order was without a mail. If the receiver is a program, send the order number along and let it ignore what it has already dealt with.

#### Q. In PostgreSQL a clerk has typed 15 cents instead of 1500 in a transaction that is still open. At which isolation level can Alice's page show the wrong price?

* [ ] At READ UNCOMMITTED only
* [ ] At READ UNCOMMITTED and READ COMMITTED
* [ ] At every level except SERIALIZABLE
* [x] At no level

> **Explanation:** Seeing data that nobody has committed is a dirty read. The standard allows it at READ UNCOMMITTED, and MySQL really shows the 15 cents there. PostgreSQL accepts the name of the level and treats it as READ COMMITTED.

#### Q. A daily report counts the orders with one query and adds up their value with a second one. The program puts `BEGIN` and `COMMIT` around both, at the default level of PostgreSQL. An order is committed in between. What does the report contain?

* [x] Only the sum includes the order
* [ ] Neither the count nor the sum includes the order
* [ ] Both the count and the sum include the order
* [ ] The second query fails with an error

> **Explanation:** At READ COMMITTED every statement gets a picture of its own, and a `BEGIN` changes nothing about that. `BEGIN ISOLATION LEVEL REPEATABLE READ` gives all statements the same picture. With 40 orders per second and 25 ms between the queries, the report is wrong in 63 percent of cases.

#### Q. Book 20 has a stock of 5. Alice's and Bob's programs both read the 5, both calculate 4 and both run `UPDATE products SET stock = 4 WHERE product_id = 20;`, at READ COMMITTED. What is the simplest cure?

* [ ] Put `BEGIN` and `COMMIT` around the two statements
* [ ] Add an index on `product_id` to make the gap shorter
* [ ] Read the stock again after the `UPDATE` and compare
* [x] Let the statement calculate: `SET stock = stock - 1`

> **Explanation:** Two copies are sold and one is counted, a lost update. Both programs may have used transactions, and it does not help, because the number in the program's memory gets no news. An `UPDATE` that calculates works with the newest version of the row. With `AND stock >= 1` it also says when the book is sold out.

#### Q. The lost update of the last copy is tried at REPEATABLE READ: two transactions read the stock, and both write the number that they have calculated. What happens?

* [ ] MySQL and PostgreSQL both refuse the second one
* [ ] MySQL and PostgreSQL both let it pass
* [x] PostgreSQL refuses it, MySQL lets it pass
* [ ] MySQL refuses it, PostgreSQL lets it pass

> **Explanation:** PostgreSQL ends the second transaction with "could not serialize access due to concurrent update". MySQL, where REPEATABLE READ is the default, reports success, and two customers get a confirmation. The name of a level says little until you know the database. The single `UPDATE` with a condition is safe in both.

#### Q. A customer may have at most two open orders, and Carol has one. Alice and Bob order for her in the same second, each program counts one open order and inserts another. In PostgreSQL at REPEATABLE READ both commits succeed, and Carol has three. What is this called?

* [ ] Dirty read
* [ ] Lost update
* [ ] Phantom read
* [x] Write skew

> **Explanation:** Both have read the same rows and then written different ones, so nobody has overwritten anything and nobody had to wait. REPEATABLE READ keeps its promise, that what you have read stays as it was. It says nothing about whether both transactions fit together.

#### Q. The same two orders for Carol run at SERIALIZABLE in PostgreSQL. What do the programs see?

* [ ] The second `SELECT` waits until the first has committed
* [x] One of the two gets the error `40001`
* [ ] Both get the error `40001`
* [ ] Both succeed, and the third order is removed later

> **Explanation:** PostgreSQL makes nobody wait. It remembers what each transaction has read, and if no order of the two explains the result, it refuses one of them, sometimes only at the `COMMIT`. The program has to repeat it. All transactions that touch these rows must run at this level, or the check does not see them.

#### Q. A transaction ends with the error `40001` or with a deadlock. What does the program have to repeat?

* [ ] The last statement, in the same transaction
* [ ] The last statement, in a new transaction
* [ ] Nothing, the database repeats it by itself
* [x] The whole transaction, from its first read on

> **Explanation:** The decision rests on numbers that may have changed since. A second attempt counts again, and perhaps finds that Carol has two open orders already. Limit the number of attempts, make the pause between them random, and send no mail from inside the transaction, or the customer gets it twice.

#### Q. In MySQL at REPEATABLE READ Alice looks at the open orders of Carol and sees one. Bob adds another one and commits. Alice now runs `UPDATE orders SET status = 'cancelled' WHERE customer_id = 3 AND status = 'open';`. How many orders does it change?

* [ ] None, the statement is refused
* [ ] One, the order that she has seen
* [x] Two, also the order of Bob
* [ ] One, the order that Bob has added

> **Explanation:** An ordinary `SELECT` in MySQL shows the state of the first reading, but `UPDATE`, `DELETE` and `SELECT ... FOR UPDATE` work on the newest state. PostgreSQL would change one and leave Bob's order open. If a decision depends on what you read, read it with `FOR UPDATE`.

#### Q. Two colleagues edit the same book. Both have loaded version 1, and the first has already saved. What does the second one's statement do?

```sql
UPDATE products SET price_cents = 1700, version = version + 1
WHERE product_id = 10 AND version = 1;
```

* [ ] It overwrites the first change
* [ ] It waits until version 1 is back
* [ ] It fails with a constraint error
* [x] It changes no row

> **Explanation:** The row has version 2 now, so the condition fits nothing, and `UPDATE 0` means "somebody was faster". This is optimistic locking. It needs no open transaction while a person thinks, so it suits a form that is edited for ten minutes. The program has to look at the number of rows, or the change is lost without a word.

#### Q. PostgreSQL has just answered Bob's `COMMIT`, with its default settings. Where on the disk is his order at this moment?

* [x] In the write-ahead log
* [ ] In the file of the table `orders`
* [ ] In the log and in the file of the table
* [ ] Nowhere yet, only in memory

> **Explanation:** The server waits until the disk has the log and answers then. The page of the table is changed in memory and written some minutes later. After a crash the next start reads the log and repeats the change. One short piece at the end of a file is quicker than the scattered pages of a table and its indexes.

#### Q. PostgreSQL runs with `synchronous_commit = off` and `wal_writer_delay` at 200 ms. The shop confirms 20 orders per second, and the server crashes. What is the worst that can happen?

* [ ] The files are damaged and cannot be repaired
* [x] The last 12 confirmed orders are missing
* [ ] Some orders are there without their lines
* [ ] All orders since the last checkpoint are missing

> **Explanation:** The server answers before the log is on the disk, and the manual limits the loss to three times the delay, 600 ms, which makes $20 \cdot 0.6 = 12$ orders. What is left has no halves and no gaps. That is the difference to `fsync = off`, after which a power cut can damage the files beyond repair.

#### Q. A program sends `COMMIT` for an order, and the connection breaks before the answer arrives. How does the shop avoid both a lost order and a double one?

* [ ] It assumes a rollback and sends the order once more
* [ ] It assumes a commit and shows the confirmation
* [x] It sends the same request number again, which is `UNIQUE`
* [ ] It asks a replica whether the order exists

> **Explanation:** From the program's side "committed" and "not committed" look the same here. If the web page creates a random number for the request and the table has `UNIQUE` on it, the program may repeat as often as it likes, and a second attempt finds the order that exists. A replica may be behind, so "not found" there proves nothing.

#### Q. Two databases take part in a two-phase commit. `shop` has prepared, and the program that directs both dies before it announces the decision. What does `shop` do?

* [x] It keeps the locks and waits for the decision
* [ ] It commits, since it has already promised to
* [ ] It rolls back after a timeout
* [ ] It asks the other database what it has done

> **Explanation:** A prepared database has promised that it can do either, and it must not decide alone, because the other one may have committed already. The promise and the locks survive even a restart of the server. That is why most shops prefer an outbox and a counter-step, such as canceling the order.

#### Q. In PostgreSQL the office has changed the price of book 10 and has not committed yet. Bob opens the page of the book and then buys a copy, which changes `stock` in the same row. When does he have to wait?

* [ ] When he looks at the page and when he buys
* [ ] When he looks at the page, but not when he buys
* [x] When he buys, but not when he looks at the page
* [ ] Never, price and stock are different columns

> **Explanation:** An ordinary `SELECT` takes no lock on the row and gets the version that is right for it, here the old price. Two changes of one row exclude each other, whatever the columns. In PostgreSQL an `UPDATE` writes a new version of the whole row.

#### Q. The orders 101 and 103 are completed. One packer has locked order 101 with the query below and is still working on it. A second packer runs the same query in another transaction. What does she get?

```sql
SELECT order_id FROM orders
WHERE status = 'completed'
ORDER BY order_id
LIMIT 1
FOR UPDATE SKIP LOCKED;
```

* [ ] Order 101 as well
* [ ] An error, 101 is locked
* [ ] Nothing until 101 is free
* [x] Order 103

> **Explanation:** `SKIP LOCKED` leaves out rows that others have locked, so each worker gets a job of its own. If a packer's program dies, its transaction ends and the order is free again. `NOWAIT` would give the error. Never use `SKIP LOCKED` for a report, because it silently leaves out orders.

#### Q. In MySQL at its default level the office runs `UPDATE orders SET status = 'cancelled' WHERE order_date = '2025-01-10';` in an open transaction. There is no index on `order_date`, and only order 101 fits. Which orders can others change meanwhile?

* [ ] All of them except 101
* [ ] All of them, 101 included
* [x] None of them
* [ ] Only those of customers without an order on that day

> **Explanation:** InnoDB locks every index entry that the statement looks at, and without an index on the date that is the whole primary key. With an index the other orders are free. In PostgreSQL only changed rows are locked, so a missing index makes the statement slow but does not stop the shop.

#### Q. In PostgreSQL session A has read `products` and forgotten to commit. B runs `ALTER TABLE products ADD COLUMN isbn TEXT;` and waits. Now C runs a simple `SELECT` on the table. What happens?

* [x] C waits, since B is ahead of it in the line
* [ ] C reads at once, since A and C only read
* [ ] C gets an error, since the table is being changed
* [ ] C reads at once and sees the new column

> **Explanation:** C would get along with A, but requests for a lock form a line, and `ALTER TABLE` needs a lock that does not even tolerate reading. A command of a few milliseconds stops the whole shop in this way. Set `lock_timeout` for such commands and try again later.

#### Q. Alice and Bob have the books 10 and 20 in their baskets, in a different order. Each checkout locks the books in the order of the basket, and now and then one of them ends in a deadlock. Which change makes this circle impossible?

* [ ] A longer `lock_timeout`, so that both can finish
* [x] Every checkout locks the books by `product_id`
* [ ] One savepoint before each book in the basket
* [ ] Every checkout runs at READ COMMITTED

> **Explanation:** If all lock in ascending order, everyone who waits asks for a higher number than those they hold, and then the waits cannot form a circle. A timeout ends the wait but not the cause. Keep the loop that repeats a transaction all the same, since foreign keys and triggers take locks that you do not see.

#### Q. The number of deadlocks per order is about $R L^4 / (12 D^2)$, with $R$ other orders at the same time, $L$ books in each and $D$ books in the shop. A new version locks eight rows per order instead of four. How does the risk change?

* [ ] It stays the same
* [ ] It doubles
* [ ] It becomes four times as high
* [x] It becomes sixteen times as high

> **Explanation:** The fourth power gives $2^4 = 16$. With 20 orders at a time and 500 books, that is one victim in 586 orders with 4 books and one in 37 with 8. So deadlocks seem to come out of nowhere when somebody adds a voucher and a few counters to the transaction.

#### Q. What happens when a lock wait in PostgreSQL has lasted as long as `deadlock_timeout`, one second by default?

* [ ] The server ends the waiting transaction
* [ ] The server ends the transaction with the lock
* [x] The server looks for a circle of waits
* [ ] The waiting statement fails with an error

> **Explanation:** Most waits are over by then, and the search costs time. If there is no circle, the wait simply goes on. To limit the wait itself there is `lock_timeout`. MySQL looks for a circle at once, and SQLite does not look at all across two files.

#### Q. In MySQL a transaction has sold one book and then waits for a second one until the error 1205 comes, "Lock wait timeout exceeded". The program catches the error and sends `COMMIT`. What is stored?

* [ ] Nothing, the error has undone the transaction
* [x] The sale of the first book
* [ ] The sale of both books
* [ ] The sale of the second book

> **Explanation:** By default a timeout undoes only the statement that has waited, and the transaction is still open. A deadlock, error 1213, undoes all of it. So after 1205 the program must send `ROLLBACK` itself, or half an order is saved.

#### Q. Ten copies lie in two places, five in each. Bob reads the storeroom with a shared lock and gives the lock back. Alice moves three copies to the shelf. Then Bob reads the shelf and counts $5 + 8 = 13$. Which rule has he broken?

* [x] Whoever has given back a lock may take no other
* [ ] Whoever writes needs an exclusive lock
* [ ] Whoever reads must lock the rows in a fixed order
* [ ] Whoever reads must take all locks before the first row

> **Explanation:** This is two-phase locking: first a transaction collects locks, then it returns them, and never the other way round. If all follow it, the result is one that could have come about one after the other. A `BEGIN` before the first read is enough, because the database keeps row locks until the end of the transaction.

#### Q. Which kind of two-phase locking cannot take part in a deadlock?

* [ ] Basic, which returns locks as soon as it has the last one
* [x] Conservative, which takes all locks at the beginning
* [ ] Strict, which keeps exclusive locks until the end
* [ ] Rigorous, which keeps all locks until the end

> **Explanation:** A deadlock needs somebody who holds a lock and waits for another. Only the conservative form never does both. The others can form a circle, although they guarantee a correct result. One `SELECT ... FOR UPDATE` with an `ORDER BY` over all rows at the start of the transaction comes close to it.

#### Q. The reading room is free on 14 March. Alice and Bob both run `SELECT * FROM room_bookings WHERE ... FOR UPDATE` in PostgreSQL, find no booking, and both insert one. Why did the lock not help?

* [x] `FOR UPDATE` locks the rows it finds, and it found none
* [ ] `FOR UPDATE` locks a row only against being read
* [ ] `FOR UPDATE` works only at the level SERIALIZABLE
* [ ] `FOR UPDATE` gives the lock back after each statement

> **Explanation:** An absence cannot be locked in this way. A constraint can protect it, because it is checked against rows that others are just inserting: `UNIQUE (room_id, starts_at)` for whole hours, or an `EXCLUDE` constraint in PostgreSQL for periods that must not overlap.

#### Q. At SERIALIZABLE in PostgreSQL 2,000 customers order through 20 connections. Each transaction counts the open orders of its own customer and adds one. Without an index on `customer_id` this takes 24,242 attempts, with an index 2,386. Why?

* [ ] Without an index each transaction locks the whole table for writing
* [ ] Without an index the count is slow, and transactions time out
* [x] Without an index each transaction counts as a reader of all orders
* [ ] Without an index PostgreSQL falls back to REPEATABLE READ

> **Explanation:** The server remembers what has been read. If that is the whole table, every new order of anybody else collides with it, and transactions are refused that would have done no harm. With the index it remembers one page of the index. So at this level an index decides whether the work gets through at all.

#### Q. All books cost something before this runs in MySQL. What do they cost afterwards?

```sql
START TRANSACTION;
UPDATE products SET price_cents = 0;
CREATE TABLE remarks (remark TEXT);
ROLLBACK;
```

* [ ] What they cost before
* [x] Nothing, all prices are 0
* [ ] What they cost before, and `remarks` is gone
* [ ] Nothing, but only until the next restart

> **Explanation:** In MySQL most statements that change a table definition commit the open transaction first, without a warning. When the `ROLLBACK` came, there was nothing left to take back, and it reported success. In PostgreSQL and SQLite the new table belongs to the transaction, and both changes disappear.

#### Q. A function begins a transaction and calls a helper that begins and commits one of its own. Later the function rolls back. In PostgreSQL the server gets these statements. Which books have a stock of 100 at the end?

```sql
BEGIN;
UPDATE products SET stock = 100 WHERE product_id = 10;
BEGIN;
UPDATE products SET stock = 100 WHERE product_id = 20;
COMMIT;
UPDATE products SET stock = 100 WHERE product_id = 30;
ROLLBACK;
```

* [ ] None
* [ ] Only 20
* [ ] 10 and 20
* [x] 10, 20 and 30

> **Explanation:** SQL knows no transaction inside a transaction. The second `BEGIN` only gives a warning, the `COMMIT` of the helper ends the one transaction there is, the third `UPDATE` runs alone, and the `ROLLBACK` finds nothing to do. Let one place in the program begin and end the transaction, and use savepoints inside.

#### Q. An `UPDATE` of 500,000 rows has taken two seconds and is rolled back. How long does the `ROLLBACK` take?

* [ ] An instant in PostgreSQL and in MySQL
* [x] An instant in PostgreSQL, about as long again in MySQL
* [ ] About as long again in PostgreSQL, an instant in MySQL
* [ ] About as long again in both, or longer

> **Explanation:** PostgreSQL has written new versions next to the old ones and only notes that the transaction is aborted. That took 0.0001 s, and vacuum has to clear away the dead versions later. InnoDB has changed the rows in place and works backwards through its undo log, which took 1.8 s. Killing the server does not save this time.

#### Q. A table for vouchers has the column `cents INTEGER CHECK (cents > 0)`. Which of these values can be stored in it?

* [ ] 0
* [ ] -500
* [x] `NULL`
* [ ] Neither 0 nor -500 nor `NULL`

> **Explanation:** A `CHECK` refuses a row only if its condition is false. `NULL > 0` is unknown, and that passes in PostgreSQL, MySQL and SQLite. If a value must be there, the column needs `NOT NULL` as well.

#### Q. A customer puts the last copy into the basket and needs ten minutes to pay. How does the shop keep the copy for this customer?

* [x] With a row in `reservations` that has an expiry time
* [ ] With `SELECT ... FOR UPDATE` until the payment arrives
* [ ] With a transaction at SERIALIZABLE for ten minutes
* [ ] With a version number that is compared after paying

> **Explanation:** A lock lives as long as the transaction, stops everybody else, and is gone if the connection breaks. A reservation is a row like any other: the stock goes down at once, and a small job returns the copies of expired reservations. Comparing versions would tell the customer only after paying that the book is gone.
