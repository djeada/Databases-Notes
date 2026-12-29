# Transactions, Concurrency, and the Unit of Work

Carol orders two books. The program takes them from the stock, writes the lines and at last the order itself, just as it is convenient for the programmer. The database should refuse this, because a line must not refer to an order that does not exist yet. It works all the same.

An hour later two customers buy the same book at the same moment. Again there is no error. But this time a sale is missing, and nobody notices until the shelf is counted.

The first is the merit of the mapper's session, the second is a thing that it cannot know about. This note shows both, with [SQLAlchemy](https://docs.sqlalchemy.org/en/21/orm/session.html) and the classes and the printing engine of the [introduction](https://github.com/djeada/Databases-Notes/blob/main/notes/14_orm/01_introduction_to_orm.md).

## The program says what, the session decides when

A second connection, `db`, plays the rest of the world and looks into the table of orders from time to time:

<!-- run: postgres -->
```python
import os, psycopg
from datetime import date
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from shop import Customer, Order, OrderItem, Product
from watch import engine, quiet

db = psycopg.connect(os.environ["DATABASE_URL"], autocommit=True)
others_see = lambda: print("others see", db.execute("SELECT count(*) FROM orders").fetchone()[0], "orders")

session = Session(engine)
with quiet():
    practice, basics, carol = session.get(Product, 20), session.get(Product, 10), session.get(Customer, 3)

practice.stock -= 1
basics.stock -= 2
lines = [OrderItem(line_number=1, product=practice, quantity=1, unit_price_cents=2500),
         OrderItem(line_number=2, product=basics, quantity=2, unit_price_cents=1500)]
session.add(Order(order_id=104, customer=carol, order_date=date(2026, 3, 14), items=lines))
others_see()
print("I count", session.scalar(select(func.count()).select_from(Order)))
others_see()
session.commit()
others_see()
```
```text
others see 3 orders
    UPDATE products SET stock=3 WHERE products.product_id = 10
    UPDATE products SET stock=7 WHERE products.product_id = 20
    INSERT INTO orders (order_id, customer_id, order_date) VALUES (104, 3, '2026-03-14')
      RETURNING orders.status
    INSERT INTO order_items (order_id, line_number, product_id, quantity, unit_price_cents)
      VALUES (104, 1, 20, 1, 2500)
    INSERT INTO order_items (order_id, line_number, product_id, quantity, unit_price_cents)
      VALUES (104, 2, 10, 2, 1500)
    SELECT count(*) AS count_1
    FROM orders
I count 4
others see 3 orders
    COMMIT
others see 4 orders
```

Up to the first `others see` the program has changed two objects and made three, and not a single statement was sent. The session has only taken notes. This is the **unit of work**: a list of everything that is new, changed or deleted, which is carried out together.

Sending the list to the database is called a **flush**. Here it happened when the program counted the orders. Before each query the session flushes what is waiting, since otherwise the program would not find its own order in the answer. This is the **autoflush**. A flush is not a commit. The rows are in the database, but in an open transaction, so the program counts 4 orders and the others still see 3. Only `commit` makes them visible and lasting. `commit` flushes first, if something is left.

![On the left the five things in the order in which the program did them, on the right the five statements in the order in which the session sent them. The arrows cross: products come first and sorted by number, then the order, then its two lines](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/14_orm/05_transactions_concurrency_and_unit_of_work_order.svg)

The order of the statements is not the order of the program. The session knows from the foreign keys that an order must exist before its lines, and has turned them round. Within one table it goes by the primary key, book 10 before book 20, although the program took 20 first. The second habit is worth gold in a busy shop. If all programs lock the books in the same order, two of them cannot block each other for good, as the note on [deadlocks](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/02_deadlocks.md) explains. But it only holds within one flush. A program that flushes after every book has the old problem again.

## An error in the wrong place

Because the session writes later than the program, errors come later too. Carol gets a new address, which unfortunately belongs to Alice, and then the program looks for books that are sold out:

```python
with quiet():
    carol.email = "alice@example.com"
    try:
        session.scalars(select(Product).where(Product.stock == 0)).all()
    except Exception as error:
        print(type(error).__name__, str(error)[:42], "...")
        print("  ", str(error.orig).splitlines()[0])
    try:
        session.get(Product, 30)
    except Exception as error:
        print(type(error).__name__, str(error)[:84], "...")
    session.rollback()
    print(carol.email)
```
```text
IntegrityError (raised as a result of Query-invoked autof ...
   duplicate key value violates unique constraint "customers_email_key"
PendingRollbackError This Session's transaction has been rolled back due to a previous exception during f ...
carol@example.com
```

The search for books complains about an email address. If you see such a message, do not look at the query that it names, but at the changes before it. If you want to have the error where it belongs, call `session.flush()` right after the change.

The second message is the other half of the lesson. In PostgreSQL a transaction [ends its useful life with the first error](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/02_atomicity.md), and so does the session until somebody says `rollback`. Afterwards everything since the last commit is forgotten, in the database and in the objects. Carol has her old address.

Nobody should have to remember this in every function. Give the job to a block that commits at its end and rolls back if an exception leaves it:

```python
session.close()
with quiet(), Session(engine) as session, session.begin():
    session.get(Customer, 3).email = "carol@bookworm.example"
```

## A step that is allowed to fail

Sometimes an error is expected and should not cost the whole order. A new customer orders without registering first. If the address is known already, the order shall go to the existing customer. Asking first and inserting later has a gap, in which somebody else can register. So we insert and let the database decide, but inside a **savepoint**:

```python
from sqlalchemy.exc import IntegrityError

def customer_for(session, number, name, email):
    try:
        with session.begin_nested():
            session.add(new := Customer(customer_id=number, name=name, email=email))
        return new
    except IntegrityError:
        return session.scalars(select(Customer).where(Customer.email == email)).one()

with Session(engine) as session, session.begin():
    buyer = customer_for(session, 4, "Bobby", "bob@example.com")
    session.add(Order(order_id=105, customer=buyer, order_date=date(2026, 3, 14)))
    print("the order goes to", buyer.name)
```
```text
    BEGIN
    SAVEPOINT sa_savepoint_1
    INSERT INTO customers (customer_id, name, email) VALUES (4, 'Bobby', 'bob@example.com')
    ROLLBACK TO SAVEPOINT sa_savepoint_1
    SELECT customers.customer_id, customers.name, customers.email
    FROM customers
    WHERE customers.email = 'bob@example.com'
the order goes to Bob
    INSERT INTO orders (order_id, customer_id, order_date) VALUES (105, 2, '2026-03-14')
      RETURNING orders.status
    COMMIT
```

`begin_nested` flushes at its end. The failed `INSERT` is undone back to the savepoint, and the transaction goes on. A savepoint is part of its transaction and no transaction of its own: if the order fails later, everything goes.

## Two sessions, one book

Now to the missing sale. Two requests of the web server handle two customers, each with its own session:

```python
db.execute("UPDATE products SET stock = 8 WHERE product_id = 20")
alice, bob = Session(engine), Session(engine)
with quiet():
    for_alice, for_bob = alice.get(Product, 20), bob.get(Product, 20)

for_alice.stock -= 1
alice.commit()
for_bob.stock -= 1
bob.commit()
print("stock:", db.execute("SELECT stock FROM products WHERE product_id = 20").fetchone()[0])
```
```text
    UPDATE products SET stock=7 WHERE products.product_id = 20
    COMMIT
    UPDATE products SET stock=7 WHERE products.product_id = 20
    COMMIT
stock: 7
```

Two copies are sold, and the stock has gone down by one. `for_bob.stock -= 1` looks like an instruction to the database, "one less". But it is Python. It takes the 8 that was loaded a moment ago, calculates 7, and the session sends `SET stock=7`. This is the **lost update**, which the note on [double booking](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/04_double_booking_problem.md) treats at length, together with a measured comparison of the cures. Here they are in the language of the mapper. The first two need one line each:

```python
alice.close(), bob.close()
with Session(engine) as session, session.begin():
    session.get(Product, 20).stock = Product.stock - 1                  # let the database calculate

with Session(engine) as session, session.begin():
    session.get(Product, 20, with_for_update=True).stock -= 1           # lock first
```
```text
    BEGIN
    SELECT products.product_id, products.title, products.price_cents, products.stock
    FROM products
    WHERE products.product_id = 20
    UPDATE products SET stock=(products.stock - 1) WHERE products.product_id = 20
    COMMIT
    BEGIN
    SELECT products.product_id, products.title, products.price_cents, products.stock
    FROM products
    WHERE products.product_id = 20 FOR UPDATE
    UPDATE products SET stock=5 WHERE products.product_id = 20
    COMMIT
```

`Product.stock`, on the class, is not a number but a piece of SQL. So the database calculates with the stock that it finds at that moment. (A stock below zero is stopped by the `CHECK` of the table.) The second way locks the row while reading, and whoever comes next waits until the commit.

## A version for each row

The third cure costs a column. Each row carries a number that is raised with every change, and the mapper does everything else. It needs one more line in the class:

```python
db.execute("ALTER TABLE products ADD COLUMN version INTEGER NOT NULL DEFAULT 1")

from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

class NewBase(DeclarativeBase):
    pass

class Book(NewBase):
    __tablename__ = "products"
    product_id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str]
    stock: Mapped[int]
    version: Mapped[int] = mapped_column()
    __mapper_args__ = {"version_id_col": version}

alice, bob = Session(engine), Session(engine)
with quiet():
    for_alice, for_bob = alice.get(Book, 20), bob.get(Book, 20)
for_alice.stock -= 1
alice.commit()
for_bob.stock -= 1
try:
    bob.commit()
except Exception as error:
    print(type(error).__name__, error)
```
```text
    UPDATE products SET stock=4, version=2 WHERE products.product_id = 20 AND products.version =
      1
    COMMIT
    UPDATE products SET stock=4, version=2 WHERE products.product_id = 20 AND products.version =
      1
    ROLLBACK
StaleDataError UPDATE statement on table 'products' expected to update 1 row(s); 0 were matched.
```

The `UPDATE` now names the version that Bob's session has read. Alice was faster, the row has a new version, and the statement finds nothing. The mapper looks at the number of changed rows, sees 0 instead of 1 and raises `StaleDataError`. This is **optimistic locking**. Nobody waits, and a conflict is noticed at the end.

![Alice and Bob both read a stock with version 1. Alice writes version 2. Bob's update asks for version 1, finds no row and is rolled back, then he reads again and succeeds](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/14_orm/05_transactions_concurrency_and_unit_of_work_version.svg)

Noticing is not repairing. Bob's stock must be read again and his decision be made again, since the last copy may be gone. So the repetition surrounds the whole unit of work, with a new session each time, and not only the `commit`:

```python
from sqlalchemy.orm.exc import StaleDataError

def sell(book_id, copies, tries=3):
    for attempt in range(1, tries + 1):
        try:
            with Session(engine) as session, session.begin():
                book = session.get(Book, book_id)
                if book.stock < copies:
                    return "sold out"
                if attempt == 1:             # somebody else is faster, once
                    db.execute("UPDATE products SET stock = stock - 1, version = version + 1 WHERE product_id = 20")
                book.stock -= copies
            return f"sold at attempt {attempt}"
        except StaleDataError:
            pass
    raise RuntimeError("too many conflicts")

with quiet():
    bob.close(), alice.close()
    print(sell(20, 1))
```
```text
sold at attempt 2
```

The protection has a condition that is easily forgotten: *everybody* who changes the row must raise the version. The mapper does. A script in SQL, a second program or a statement typed by hand does not, unless its author thinks of it:

```python
with quiet(), Session(engine) as session, session.begin():
    book = session.get(Book, 20)
    print("stock and version:", book.stock, book.version)
    db.execute("UPDATE products SET stock = stock - 1 WHERE product_id = 20")      # a script
    book.stock -= 1
print("stock and version:", *db.execute("SELECT stock, version FROM products WHERE product_id = 20").fetchone())
```
```text
stock and version: 2 4
stock and version: 1 5
```

Two sales, one copy less, no error. A trigger that raises the version in the database closes the hole. PostgreSQL can also do without a column of your own, because each row carries the number of the transaction that wrote it in the hidden column `xmin`, and [SQLAlchemy can use it as the version](https://docs.sqlalchemy.org/en/21/orm/versioning.html#server-side-version-counters).

## When a person thinks for ten minutes

Somebody in the office opens the form of a book, goes to lunch, and saves in the afternoon. Between the two there is no session and no transaction, and there must not be one. When the form is saved, a new session loads the book as it is *now*, with the newest version, and the check above would find nothing wrong.

So the version has to make the journey to the browser and back. Put it into the form as a hidden field and compare it when the form returns:

```python
def save_form(form):
    with Session(engine) as session, session.begin():
        book = session.get(Book, form["product_id"])
        if book.version != form["version"]:
            return f"changed by somebody else, now: {book.title}, {book.stock} copies"
        book.title = form["title"]
        return "saved"

with quiet():
    print(save_form({"product_id": 20, "version": 1, "title": "SQL Practice, Second Edition"}))
```
```text
changed by somebody else, now: SQL Practice, 1 copies
```

Both checks are needed. This one covers the ten minutes in front of the screen, and `version_id_col` covers the milliseconds between reading and writing in `save_form`. What to do with a conflict is not a technical question. Show both versions to the person. Do not overwrite, and do not throw away what somebody has typed.

## A thousand objects

The session is made for a handful of objects. How does it do with a thousand new customers? The program [`bulk.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/14_orm/bulk.py) counts the round trips to a database that is 1 ms away:

<!-- run: postgres varies: /\d+\.\d\d s/ / [2-9] / -->
```console
$ python -m bulk
             round trips   1 ms away
commit_each        3,001      6.23 s
flush_each         1,003      2.93 s
add_all                6      0.24 s
insert_rows            6      0.07 s
```

`commit_each` sends `BEGIN`, `INSERT` and `COMMIT` for every customer. `flush_each` saves the two around it, but still waits for each answer; this is what happens when somebody calls `flush` in a loop, or a query that triggers it. `add_all` hands over all objects and commits once. The session puts them into one batch, and a handful of round trips is enough. `insert_rows` gives a list of dictionaries to `session.execute(insert(Customer), ...)` and makes no objects at all. It needs the same few journeys and less work in Python. For really large loads there is `COPY`, which is compared with batches of all sizes in the note on [round trips](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/08_connection_pooling_batching_and_n_plus_one.md).

Changing many rows is even simpler, because they need not travel at all:

<!-- run: postgres -->
```python
from sqlalchemy import update

with Session(engine) as session, session.begin():
    for book in session.scalars(select(Product)):
        book.price_cents += 100

with Session(engine) as session, session.begin():
    session.execute(update(Product).values(price_cents=Product.price_cents + 100))
```
```text
    BEGIN
    SELECT products.product_id, products.title, products.price_cents, products.stock
    FROM products
    UPDATE products SET price_cents=1600 WHERE products.product_id = 10
    UPDATE products SET price_cents=2600 WHERE products.product_id = 20
    UPDATE products SET price_cents=1900 WHERE products.product_id = 30
    COMMIT
    BEGIN
    UPDATE products SET price_cents=(products.price_cents + 100)
    COMMIT
```

With objects it is one `UPDATE` per book, written from numbers that may be old. The single statement is shorter and faster, and it is correct even if somebody changes a price at the same time.

## Where the unit ends

One session for one task: a request, a job, an import file. It begins late and ends early, and nothing slow happens in between. A session that charges a credit card between its first query and its commit holds a connection and perhaps a lock for as long as the bank thinks. Where such work belongs, and why an order needs a number that makes a second click harmless, is told in the note on [accessing a database in code](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/05_accessing_database_in_code.md). A mail or a message to another system cannot be part of the unit at all, since no rollback brings it back. Write the intention to send it into a table instead, with the same commit, as in the section on the [outbox](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/02_atomicity.md#the-mail-that-cannot-be-taken-back).

And a session [belongs to one thread](https://docs.sqlalchemy.org/en/21/orm/session_basics.html#is-the-session-thread-safe-is-asyncsession-safe-to-share-in-concurrent-tasks). It is a list of notes about one transaction, and two threads that write into it at the same time get the notes of both mixed up.

## Questions

<details>
<summary>1. A program calls <code>session.flush()</code> and then dies. What is in the database?</summary>

Nothing of it. The statements had been executed, but the transaction was still open. When the connection breaks, the database rolls it back. The flush has made the rows visible to the program's own queries and to nobody else.

</details>

<details>
<summary>2. <code>book.stock -= 1</code> loses a sale if two sessions do it. Would it help to call <code>session.refresh(book)</code> directly before?</summary>

It makes the gap smaller and does not close it. Between the refresh and the flush there is still a moment in which another session can commit. Only `refresh(book, with_for_update=True)` closes it, because it also takes the lock.

</details>

<details>
<summary>3. The table of products has a version column. Alice's program changes the price of a book, Bob's program sells a copy at the same time. Is the <code>StaleDataError</code> for one of them justified?</summary>

Strictly speaking it is not, since the two changes do not touch each other, and without the version column both would have survived. The version belongs to the row and not to the column, so it also reports conflicts that are none. For rows that are changed all the time by different people, that is a reason to keep the busy number, here the stock, out of the comparison and change it with an expression, or to put it into a table of its own.

</details>

<details>
<summary>4. A nightly job loads all open orders, sets each to <code>completed</code> and commits once at the end. After a year it needs an hour and often fails with <code>StaleDataError</code>. What do you propose?</summary>

One `update(Order).where(Order.status == "open").values(status="completed")`. It needs no objects, and the condition is checked by the database when it changes the row. If something has to be calculated in Python for each order, work in portions of some hundred with a commit after each. Then a conflict costs one portion and not the night.

</details>
