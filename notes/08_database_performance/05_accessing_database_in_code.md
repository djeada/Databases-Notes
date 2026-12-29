# Accessing Databases in Code

Alice orders a book. She presses "Buy", a wheel turns, and after a while the page reports that something went wrong. She presses again, and this time it works. Three days later two parcels arrive, and the bookshop has charged her card twice.

Every SQL statement of the shop was correct. The fault lies in the few lines of the program around them, which decide where a transaction begins, what happens after an error, and what to do if no answer comes at all. This note follows Alice's order through these lines. The examples use Python with [`psycopg`](https://www.psycopg.org/psycopg3/docs/), and the questions are the same in every language.

## Values are not text

A driver is the library that speaks with the database. It opens a connection, sends statements, and turns the rows of the answer into objects of the language:

<!-- run: postgres -->
```python
import os, psycopg

db = psycopg.connect(os.environ["DATABASE_URL"], autocommit=True)
print(db.execute("SELECT title, stock FROM products WHERE product_id = %s", [20]).fetchone())
print(db.execute("SELECT title, stock FROM products WHERE product_id = %s", [99]).fetchone())
```
```text
('SQL Practice', 8)
None
```

The address of the database, with its password, comes from outside the program and never belongs in the source code. If there is no such product, `fetchone` returns `None`, and the program has to be ready for that.

The `%s` marks the place of a value. It looks like Python's formatting of text, but the value is not put into the text. Statement and value travel separately, and the database puts them together after it has understood the statement. Here is what happens if the program builds the text itself and a customer searches for a book on Conway's Game of Life:

```python
wanted = "Conway's Game of Life"
try:
    db.execute(f"SELECT product_id FROM products WHERE title = '{wanted}'")
except psycopg.errors.SyntaxError as error:
    print(error)
print(db.execute("SELECT product_id FROM products WHERE title = %s", [wanted]).fetchall())
```
```text
syntax error at or near "s"
LINE 1: ...CT product_id FROM products WHERE title = 'Conway's Game of ...
                                                             ^
[]
```

The apostrophe ended the text too early, and the rest of the title was read as SQL. An honest customer gets an error message. A dishonest one writes SQL that does something, and that is [SQL injection](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/06_sql_injection.md). Do not try to repair this by doubling apostrophes. Keep values out of the text, always, and the question does not arise.

A placeholder can only stand for a value, not for the name of a column. This has a nasty consequence, because the wrong attempt does not always fail:

```python
query = "SELECT title, price_cents FROM products ORDER BY %s"
for title, price in db.execute(query, ["price_cents"]):
    print(price, title)
```
```text
1500 Database Basics
2500 SQL Practice
1800 History of Computing
```

These books are not sorted by price. The database was asked to sort by the constant text `'price_cents'`, which is the same for all rows, and did so. If a visitor may choose the order, translate the choice into a piece of SQL that you have written yourself:

```python
ORDERS = {"price": "price_cents, product_id", "title": "title, product_id"}

def list_products(order):
    return db.execute(f"SELECT title, price_cents FROM products ORDER BY {ORDERS[order]}").fetchall()

for title, price in list_products("price"):
    print(price, title)
```
```text
1500 Database Basics
1800 History of Computing
2500 SQL Practice
```

Whatever the visitor sends, only one of these two texts can reach the database. Anything else is a `KeyError`.

## Where does the transaction begin?

An order changes three tables. The stock goes down, the order is written, and so is its line. Either all of this happens or none of it, so it belongs in one [transaction](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/01_transactions_intro.md):

```python
class SoldOut(Exception):
    pass

db.execute("CREATE SEQUENCE order_numbers START 104")

def place_order(db, customer_id, product_id, quantity):
    with db.transaction():
        order_id = db.execute("SELECT nextval('order_numbers')").fetchone()[0]
        db.execute("INSERT INTO orders VALUES (%s, %s, current_date, 'open')", [order_id, customer_id])
        product = db.execute("""
            UPDATE products SET stock = stock - %s
            WHERE product_id = %s AND stock >= %s
            RETURNING price_cents""", [quantity, product_id, quantity]).fetchone()
        if product is None:
            raise SoldOut(product_id)
        db.execute("INSERT INTO order_items VALUES (%s, 1, %s, %s, %s)",
                   [order_id, product_id, quantity, product[0]])
    return order_id

print("order", place_order(db, 1, 20, 1))
try:
    place_order(db, 1, 30, 1)
except SoldOut as error:
    print("sold out:", error)
print(db.execute("SELECT count(*) FROM orders").fetchone()[0], "orders")
```
```text
order 104
sold out: 30
4 orders
```

The block `with db.transaction()` commits at its end. If an exception leaves it, it rolls back, and this is why the second attempt left no order without a book behind, although the row had already been inserted. There were three orders before, and now there are four.

Two details deserve attention. The check for enough stock is part of the `UPDATE`, so that no second customer can slip in between a check and the change. The note on [double booking](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/04_double_booking_problem.md) tells that story. And the program looks at the answer. An `UPDATE` that finds no row is not an error for the database. If nobody asks how many rows were changed, the shop sells a book that it does not have.

What happens without such a block depends on a setting that many programmers have never looked up. In the calls above `autocommit=True` means that each statement outside a block is a transaction of its own. The default in `psycopg` is the opposite. The first statement, even a `SELECT`, [silently opens a transaction](https://www.psycopg.org/psycopg3/docs/basic/transactions.html), and it stays open until the program says `commit`:

```python
forgetful = psycopg.connect(os.environ["DATABASE_URL"])
forgetful.execute("UPDATE products SET stock = stock + 100 WHERE product_id = 30")
print("inside: ", forgetful.execute("SELECT stock FROM products WHERE product_id = 30").fetchone()[0])
forgetful.close()
print("outside:", db.execute("SELECT stock FROM products WHERE product_id = 30").fetchone()[0])
```
```text
inside:  100
outside: 0
```

The delivery of 100 books was visible to the program that recorded it, and to nobody else. When the connection was closed, it vanished without a message. The combination used in this note avoids both surprises: autocommit for the connection, and an explicit block wherever several statements belong together.

## What does not belong inside

While a transaction is open, it keeps the locks on all rows that it has changed. Suppose that the shop charges the card inside `place_order`, between the `UPDATE` and the end of the block, and that the payment provider takes two seconds. For these two seconds nobody else can buy the same book. The bestseller can be sold at most

$$
\frac{3600\text{ s}}{2\text{ s}}=1800
$$

times per hour, no matter how many servers the shop has. If the block contains only the statements and takes 5 ms, the limit is 720,000.

![Three customers buy the same book. With the payment inside the transaction each has to wait until the one before has paid, with the payment outside they pay at the same time](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/08_database_performance/05_accessing_database_in_code_lock.svg)

So the work is cut into two short transactions with the slow part between them. The first reserves the book and writes the order as `open`. Then comes the payment, without any transaction. The second marks the order as `completed`, or cancels it and returns the book to the shelf. The price is that a program can die in the middle, and then an open order remains. A job has to look for open orders that are too old and ask the payment provider what became of them.

The same rule holds for sending an email, calling another service, and waiting for a person to press a button. A transaction that waits for lunch to end also stops the [vacuum](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/12_write_performance_vacuum_and_bloat.md) from cleaning up, once it has written something.

## Which errors deserve a second try?

Each error of the database carries a code of five characters, the SQLSTATE, which is meant for programs. The text of the message is meant for people and may change. There are four groups, and each asks for a different reaction.

| SQLSTATE | What happened | What the program does |
| --- | --- | --- |
| `23505`, `23514` | a value exists already, or violates a check | tells the user, trying again changes nothing |
| `40001`, `40P01` | another transaction was in the way | repeats the whole transaction |
| `57014`, `55P03` | the statement or a lock took too long | gives up, or tries once more later |
| none, or `08...` | the connection is gone | does not know whether the work was done |

The second group is the friendly one. In a [serialization failure](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/05_serializable_vs_repeatable_read.md) or a [deadlock](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/02_deadlocks.md) the database has undone everything, and a second try will probably succeed. It has to start from the beginning. What the first try has read is out of date, so repeating only the last statement would build on old numbers.

```python
import random, time
from psycopg.errors import DeadlockDetected, SerializationFailure

def with_retry(work, tries=4):
    for number in range(1, tries + 1):
        try:
            with db.transaction():
                return work(number)
        except (SerializationFailure, DeadlockDetected) as error:
            print(f"try {number}: {error.sqlstate} {error.diag.message_primary}")
            if number == tries:
                raise
            time.sleep(random.uniform(0, 0.05 * 2**number))

other = psycopg.connect(os.environ["DATABASE_URL"], autocommit=True)

def delivery(number):
    db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
    stock = db.execute("SELECT stock FROM products WHERE product_id = 10").fetchone()[0]
    if number == 1:      # Bob buys a copy at just this moment
        other.execute("UPDATE products SET stock = stock - 1 WHERE product_id = 10")
    db.execute("UPDATE products SET stock = %s WHERE product_id = 10", [stock + 20])
    return stock + 20

print("new stock:", with_retry(delivery))
```
```text
try 1: 40001 could not serialize access due to concurrent update
new stock: 24
```

Twenty copies of a book are delivered. The first try had read a stock of 5 and would have written 25. The second read 4 and wrote 24, so Bob's copy is not forgotten.

The pause before the next try is random, and its upper limit doubles each time. If two transactions have disturbed each other and both wait exactly 100 ms, they meet again. The number of tries is limited because a crowded database does not recover if everybody asks it several times. Limits multiply, too. If the browser, the web server and this function each try four times, one click can become $4^3=64$ transactions. Let one place do the repeating.

## When no answer comes

Now to Alice's two parcels. Her first order did not fail. The program sent `COMMIT`, the database carried it out, and then the network broke before the answer arrived. Seen from the program, this looks just like a failure before the `COMMIT`.

![The shop sends COMMIT, the database commits, and the answer is lost. The shop reports an error, Alice presses again, and a second order is written](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/08_database_performance/05_accessing_database_in_code_lost.svg)

We can stage it. This function closes the connection at the worst moment, after sending `COMMIT` and before reading the answer:

```python
def order_with_lost_answer(place, *order):
    fragile = psycopg.connect(os.environ["DATABASE_URL"], autocommit=True)
    fragile.execute("BEGIN")             # so that the block in place_order does not commit yet
    place(fragile, *order)
    fragile.pgconn.send_query(b"COMMIT")
    fragile.close()                      # the network breaks
    time.sleep(0.2)
    print("no answer from the database")

def orders_of_alice():
    query = "SELECT count(*) FROM orders WHERE customer_id = 1 AND order_date = current_date"
    return db.execute(query).fetchone()[0]

before = orders_of_alice()
order_with_lost_answer(place_order, 1, 20, 1)
place_order(db, 1, 20, 1)                # Alice presses again
print("new orders:", orders_of_alice() - before)
```
```text
no answer from the database
new orders: 2
```

No setting of the database removes this uncertainty, because an answer can always get lost. But the program can make the question harmless. When the page with the button is built, it receives a random number that belongs to this one purchase. Pressing twice sends the same number twice. The shop stores it in the same transaction as the order, in a column that allows each value only once:

```python
import uuid

db.execute("CREATE TABLE purchases (purchase UUID PRIMARY KEY, order_id INTEGER NOT NULL)")

def place_order_once(db, purchase, *order):
    with db.transaction():
        new = db.execute("""
            INSERT INTO purchases VALUES (%s, 0)
            ON CONFLICT DO NOTHING RETURNING purchase""", [purchase]).fetchone()
        if new:
            order_id = place_order(db, *order)
            db.execute("UPDATE purchases SET order_id = %s WHERE purchase = %s", [order_id, purchase])
            return order_id
    return db.execute("SELECT order_id FROM purchases WHERE purchase = %s", [purchase]).fetchone()[0]

before, purchase = orders_of_alice(), uuid.uuid4()
order_with_lost_answer(place_order_once, purchase, 1, 20, 1)
print("second click: order", place_order_once(db, purchase, 1, 20, 1))
print("new orders:", orders_of_alice() - before)
```
```text
no answer from the database
second click: order 108
new orders: 1
```

The second click finds the number already there and returns the order of the first. If both arrive at the same moment, the second `INSERT` waits until the first transaction has ended, and then sees its row. Such a number is called an **idempotency key**. An operation is idempotent if doing it twice has the same effect as doing it once.

Many payment providers accept such a key as well, and the shop should send one with every charge. For its own part the shop could have used any value that identifies the purchase, but not the content of the order. Alice may want to buy the same book twice.

## How long to wait

By default PostgreSQL lets a statement run and wait for a lock without limit. A web page has no use for an answer after a minute, so give each connection its limits when it is opened. A name helps whoever looks at the database later:

```python
checkout = psycopg.connect(
    os.environ["DATABASE_URL"], autocommit=True, connect_timeout=2, application_name="checkout",
    options="-c statement_timeout=3s -c lock_timeout=200ms",
)
with other.transaction():
    other.execute("UPDATE products SET stock = stock - 1 WHERE product_id = 20")
    try:
        checkout.execute("UPDATE products SET stock = stock - 1 WHERE product_id = 20")
    except psycopg.errors.LockNotAvailable as error:
        print(error.sqlstate, error.diag.message_primary)
```
```text
55P03 canceling statement due to lock timeout
```

The limits should be nested, the inner ones shorter than the outer ones. If the web server gives up after 5 s, a statement gets 3 s, so that the program still has time to roll back and to show a sensible page. The other way round, the user has long left, and the database goes on working for nobody. Closing the browser or even the connection does not stop a running query. PostgreSQL [does not check](https://www.postgresql.org/docs/18/runtime-config-connection.html) by default whether its client is still there, and notices it only when it wants to send something.

With the name we find the connections of the checkout and see what they are doing:

```sql
SELECT application_name, state, left(query, 40) AS query
FROM pg_stat_activity
WHERE application_name = 'checkout';
```
```text
 application_name | state |                  query
------------------+-------+------------------------------------------
 checkout         | idle  | UPDATE products SET stock = stock - 1 WH
(1 row)
```

`idle` means that the connection waits for work. `idle in transaction` is the one to look for. It belongs to a program that has opened a transaction and is doing something else.

Two warnings about the log of the application. Write down the statement, its duration, the number of rows and the SQLSTATE, but not the values, because they are names, addresses and sometimes worse. And if a connection has failed, throw it away. Whether half an answer is still on its way is not something that the next request should find out.

## Which database, and as whom?

A larger shop has [replicas](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/02_master_standby_replication.md), copies of the database that answer reading queries. They follow the original with a short delay. If the program writes Alice's order to the original and then shows her list of orders from a replica, the order can be missing, and Alice presses "Buy" a third time. After writing, let the same customer read from the original for a few seconds, or wait until the replica has caught up.

The user under which the program logs in should be able to do what the program does and no more. The shop reads and writes rows, so it needs no right to drop tables. Changes of the schema run under [another user](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/08_identity_authentication_and_access_control.md), at another time.

How many connections the program should keep open, and how to avoid sending a hundred queries for one page, is explained in the note on [pools and round trips](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/08_connection_pooling_batching_and_n_plus_one.md), and reading results that do not fit into memory in the one on [large results](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/09_pagination_and_large_result_sets.md). An [object-relational mapper](https://github.com/djeada/Databases-Notes/blob/main/notes/14_orm/01_introduction_to_orm.md) writes much of the code of this note for you. It does not answer the questions: where the transaction begins, what is repeated, and how long to wait remain your decision.

## Questions

<details>
<summary>1. A colleague writes <code>db.execute("SELECT * FROM orders WHERE customer_id = " + str(int(customer_id)))</code> and says that this is safe. Is he right?</summary>

Against injection yes, because `int` lets nothing but a number pass. The pattern is still a trap. The next person copies the line for a text and forgets the check, and nobody can see from the outside which lines are safe. For the statistics of the database, it also makes a difference whether one statement ran a thousand times or a thousand similar ones, although `pg_stat_statements` puts them together. A placeholder costs nothing.

</details>

<details>
<summary>2. In <code>place_order</code> two customers order the last copy at the same time. Which of them gets a <code>SoldOut</code>, and when?</summary>

The one whose `UPDATE` comes second. It waits for the lock on the product until the first transaction has committed, then checks the condition again with the new stock of 0, and finds no row. If the first transaction rolls back instead, the second one gets the book.

</details>

<details>
<summary>3. Why is the purchase number stored in the same transaction as the order, and not before it?</summary>

Because then the two can never contradict each other. If the number were committed first and the program died before the order, the second click would find the number and report an order that does not exist. If it were committed after the order, a crash in between would allow a second order.

</details>

<details>
<summary>4. A report runs into <code>statement_timeout</code> after 3 s, and the program repeats it four times. What does the user get, and what does the database get?</summary>

The user gets the same error after 12 s, because nothing has changed that would make the query faster. The database has worked 12 s for nothing, at a time when it was perhaps already busy, and may slow down others so much that they run into their limits too. Repeat only what failed because of somebody else.

</details>
