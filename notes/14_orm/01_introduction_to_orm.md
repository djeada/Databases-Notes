# Introduction to Object-Relational Mapping

Alice opens the page of her order number 101 in the bookshop. It should show her name and a line for each book. In the database this order is spread over four tables, and one query brings the parts together:

<!-- run: postgres -->
```python
import os, psycopg

db = psycopg.connect(os.environ["DATABASE_URL"], autocommit=True)
for row in db.execute("""
        SELECT order_id, name, quantity, title
        FROM orders JOIN customers USING (customer_id)
             JOIN order_items USING (order_id) JOIN products USING (product_id)
        WHERE order_id = 101 ORDER BY line_number"""):
    print(row)
```
```text
(101, 'Alice', 2, 'Database Basics')
(101, 'Alice', 1, 'SQL Practice')
```

This is correct, but it is not an order. It is a table with two rows, in which Alice appears twice. The program would rather have one thing called `order`, with a customer who has a name, and with a list of items. So somebody writes a loop that takes the rows apart and puts such an object together. Later the customer changes the order, and somebody writes the way back: which of the four tables has changed, in which row, in which column?

An **object-relational mapper**, ORM for short, is a library that does this translation in both directions. This note shows how it works by looking over its shoulder. We print every statement that it sends, and most of the surprises that people have with these libraries are then easy to explain. The examples use [SQLAlchemy](https://docs.sqlalchemy.org/en/21/orm/) 2.1.10 for Python.

## Numbers here, references there

The two worlds connect things in different ways. A row in `order_items` belongs to an order because it contains the same number, 101. An object belongs to another because one holds a reference to the other, and following a reference needs no search.

![On the left the rows of order 101 in four tables, tied together by equal numbers. On the right the same order as objects: one order that points to its customer and to a list of two items, each of which points to its product](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/14_orm/01_introduction_to_orm_worlds.svg)

The mapper has to know which class belongs to which table, and which reference to which number. We tell it once. This is the file [`shop.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/14_orm/shop.py), which the other notes of this chapter import:

```python
from datetime import date

from sqlalchemy import CheckConstraint, ForeignKey, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Customer(Base):
    __tablename__ = "customers"
    customer_id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(100), unique=True)
    orders: Mapped[list["Order"]] = relationship(back_populates="customer")


class Product(Base):
    __tablename__ = "products"
    product_id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    price_cents: Mapped[int] = mapped_column(CheckConstraint("price_cents >= 0"))
    stock: Mapped[int] = mapped_column(CheckConstraint("stock >= 0"))


class Order(Base):
    __tablename__ = "orders"
    order_id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.customer_id"))
    order_date: Mapped[date]
    status: Mapped[str] = mapped_column(String(20), server_default="open")
    customer: Mapped[Customer] = relationship(back_populates="orders")
    items: Mapped[list["OrderItem"]] = relationship(back_populates="order", order_by="OrderItem.line_number")


class OrderItem(Base):
    __tablename__ = "order_items"
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.order_id"), primary_key=True)
    line_number: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.product_id"))
    quantity: Mapped[int]
    unit_price_cents: Mapped[int]
    order: Mapped[Order] = relationship(back_populates="items")
    product: Mapped[Product] = relationship()
```

A class stands for a table, an attribute with `mapped_column` for a column, and an object will stand for a row. The four attributes made with `relationship` have no column behind them. `order.customer` is a promise: if somebody asks, fetch the customer whose number is in `customer_id`. `back_populates` names the same connection seen from the other side.

## What each line sends

Now the page again. The engine from [`watch.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/14_orm/watch.py) prints each statement on its way to the database, indented by four spaces. (`create_engine(url, echo=True)` does the same in a less readable form. The small program breaks the lines and writes the values into the text, although they really travel [separately](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/06_sql_injection.md).)

```python
from sqlalchemy import select
from sqlalchemy.orm import Session
from watch import engine

session = Session(engine)
order = session.get(Order, 101)
print(order.order_date, order.customer.name)
for item in order.items:
    print(item.quantity, item.product.title)
```
```text
    BEGIN
    SELECT orders.order_id, orders.customer_id, orders.order_date, orders.status
    FROM orders
    WHERE orders.order_id = 101
    SELECT customers.customer_id, customers.name, customers.email
    FROM customers
    WHERE customers.customer_id = 1
2025-01-10 Alice
    SELECT order_items.order_id, order_items.line_number, order_items.product_id,
      order_items.quantity, order_items.unit_price_cents
    FROM order_items
    WHERE 101 = order_items.order_id ORDER BY order_items.line_number
    SELECT products.product_id, products.title, products.price_cents, products.stock
    FROM products
    WHERE products.product_id = 10
2 Database Basics
    SELECT products.product_id, products.title, products.price_cents, products.stock
    FROM products
    WHERE products.product_id = 20
1 SQL Practice
```

The program is what we wanted. It speaks about orders, customers and items, and the loop that takes rows apart is gone. In exchange, simple dots have become queries. `order.customer` was not there when the order was loaded, so the mapper fetched it when the program first touched it. This is called **lazy loading**. The page needed five statements where one was enough. For one order nobody will notice, for a list of a hundred orders it is a disaster with a name of its own. How to see it and what to do is the subject of the note on [relationship loading](https://github.com/djeada/Databases-Notes/blob/main/notes/14_orm/04_relationship_loading_and_query_performance.md).

The first word of the output is `BEGIN`. The **session** has opened a transaction by itself as soon as it needed the database, and this transaction stays open until the program ends it.

## One row, one object

The session is the heart of the mapper, and it is more than a connection. It keeps a list of everything that it has loaded:

```python
again = session.get(Order, 101)
print(again is order)
print(order.items[0].order is order)
for table, key in sorted((k[0].__tablename__, k[1]) for k in session.identity_map.keys()):
    print(table, key)
```
```text
True
True
customers (1,)
order_items (101, 1)
order_items (101, 2)
orders (101,)
products (10,)
products (20,)
```

No statement was sent. The session found the order in its list, which is called the **identity map**, and returned the object that was already there. Within one session a row is represented by exactly one object. That is important. If there were two objects for order 101, one part of the program could mark the first as completed while another part still saw the second as open, and at the end nobody could say which of them should be written.

Because the session knows its objects, it also knows what the program has done with them:

```python
order.customer.name = "Alice Liddell"
order.status = "completed"
print("touched:", sorted(type(thing).__name__ for thing in session.dirty))
session.commit()
```
```text
touched: ['Customer', 'Order']
    UPDATE customers SET name='Alice Liddell' WHERE customers.customer_id = 1
    COMMIT
```

Nothing happened at the assignments, and only `commit` wrote. The `UPDATE` names the one column that has changed. The status had been `completed` before, so the session has compared the old value with the new one and sent nothing for the order at all, although it had noted it as touched. A new object is handed over with `session.add`, and one that shall go with `session.delete`. In which order and at which moment the session writes, and what a second program sees of it, is told in the note on the [unit of work](https://github.com/djeada/Databases-Notes/blob/main/notes/14_orm/05_transactions_concurrency_and_unit_of_work.md).

## An object is a copy

A row lives in the database, where others can change it. The object is a copy that was made at some moment. Here the shop loads a book, and then another program sells seven of the eight copies:

```python
book = session.get(Product, 20)
db.execute("UPDATE products SET stock = 1 WHERE product_id = 20")   # somebody else
last_copies = session.scalars(select(Product).where(Product.stock == 1)).all()
print([(book.title, book.stock) for book in last_copies])
```
```text
    BEGIN
    SELECT products.product_id, products.title, products.price_cents, products.stock
    FROM products
    WHERE products.product_id = 20
    SELECT products.product_id, products.title, products.price_cents, products.stock
    FROM products
    WHERE products.stock = 1
[('SQL Practice', 8)]
```

Read the last line twice. We have asked for books with one copy left, and we get a book that claims to have eight. The database did its work well. It found the row and sent it, with a stock of 1. But the session saw that number 20 was already on its list, kept the object that it had, and threw the fresh values away. It does so on purpose. The program may have changed the object in the meantime, and a query should not erase such changes behind its back.

![The stock of book 20 in the database and in the object over time. The database falls from 8 to 1 when another program sells. The object stays at 8, also after a query that finds the row, until the refresh brings it to 1](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/14_orm/01_introduction_to_orm_stale.svg)

An object that no longer agrees with its row is called **stale**. There are three ways to a fresh one:

```python
session.refresh(book)
print("after the refresh:", book.stock)
session.commit()
print("after the commit: ", book.stock)
session.close()
```
```text
    SELECT products.product_id, products.title, products.price_cents, products.stock
    FROM products
    WHERE products.product_id = 20
after the refresh: 1
    COMMIT
    BEGIN
    SELECT products.product_id, products.title, products.price_cents, products.stock
    FROM products
    WHERE products.product_id = 20
after the commit:  1
    ROLLBACK
```

`refresh` fetches this object again. A commit marks *all* objects of the session as expired, and each is fetched again when it is next used; that is why the innocent `book.stock` in the fourth line sent a query. The third way is `select(...).execution_options(populate_existing=True)`, which lets a query overwrite what the session has.

The best cure is a short life. Open a session for one task, such as one request of the web server, and close it afterwards. A session that lives as long as the program collects objects of every age, and it keeps every object that has unsaved changes alive in memory. And even a fresh copy is only a copy. If the program calculates a new stock from it and writes that back, the sale of another customer may be lost.

## When the session is closed

Many web servers fetch the data in one function and build the page in another, after the session has been closed:

<!-- run: postgres varies: hex -->
```python
def find_order(order_id):
    with Session(engine) as session:
        return session.get(Order, order_id)

order = find_order(103)
print(order.status)
print(order.customer.name)
```
```text
    BEGIN
    SELECT orders.order_id, orders.customer_id, orders.order_date, orders.status
    FROM orders
    WHERE orders.order_id = 103
    ROLLBACK
completed
sqlalchemy.orm.exc.DetachedInstanceError: Parent instance <Order at 0x7e70deed5c40> is not bound to a Session; lazy load operation of attribute 'customer' cannot proceed (Background on this error at: https://sqlalche.me/e/21/bhk3)
```

The object has survived, and what was loaded can still be read. It is now **detached**. But its customer had not been loaded, and there is no session any more that could do it. Other mappers know this error too; in Hibernate for Java it is called [`LazyInitializationException`](https://docs.hibernate.org/orm/7.0/userguide/html_single/#best-practices-fetching-associations). It is tempting to keep the session open for longer, until the page is finished, and many frameworks offer that. Then the page sends queries of which nobody knows. Decide in `find_order` what the page needs, and load it there. This is the same decision that avoids the many small queries, so we return to it in the note on loading.

A close relative of this error appears after a commit, since the commit has expired everything. If objects shall be used after it, open the session with `Session(engine, expire_on_commit=False)`.

## The rules stay in the database

The classes look like a definition of what a book is. `stock: Mapped[int]` seems to promise an integer. Let us see who enforces it:

<!-- run: postgres -->
```python
from sqlalchemy.exc import DBAPIError

for nonsense in (-3, "plenty"):
    with Session(engine) as session:
        session.get(Product, 10).stock = nonsense
        try:
            session.commit()
        except DBAPIError as error:
            print(str(error.orig).splitlines()[0])
```
```text
    BEGIN
    SELECT products.product_id, products.title, products.price_cents, products.stock
    FROM products
    WHERE products.product_id = 10
    UPDATE products SET stock= -3 WHERE products.product_id = 10
    ROLLBACK
new row for relation "products" violates check constraint "products_stock_check"
    BEGIN
    SELECT products.product_id, products.title, products.price_cents, products.stock
    FROM products
    WHERE products.product_id = 10
    UPDATE products SET stock='plenty' WHERE products.product_id = 10
    ROLLBACK
invalid input syntax for type integer: "plenty"
```

Python accepted both values without a word, and also the `CheckConstraint` in the class did not object. It is only used when SQLAlchemy creates a table. Both errors come from PostgreSQL. So [constraints](https://github.com/djeada/Databases-Notes/blob/main/notes/02_database_design/05_data_integrity.md) are as necessary as ever. A check in the program, "is there already a customer with this address?", gives a friendly message, but two customers who register at the same moment both pass it, and only `UNIQUE` stops the second.

The same holds for the tables themselves. `Base.metadata.create_all(engine)` creates those that are missing, which is pleasant for a test. It never changes one that exists. For that there are [migrations](https://github.com/djeada/Databases-Notes/blob/main/notes/14_orm/03_schema_migrations.md).

## Is it worth it?

The mapper is good at one kind of work: load a few things by their keys, follow the connections between them, change them and write them back. That is most of what the pages of a shop do, and there it saves a great deal of dull and error-prone code.

It is bad at questions about many rows. The turnover of a year is one number. Loading a million orders as objects in order to add them up means a million copies in the memory of the program, while the database could have sent one row. Changing the price of all books, lists of bestsellers, imports: in all these the program does not want objects at all. SQLAlchemy lets you write such statements with the same classes but without objects, or as plain SQL, through the same session. The note on [ORM tools](https://github.com/djeada/Databases-Notes/blob/main/notes/14_orm/02_popular_orm_tools.md) shows where the border lies and how other libraries draw it.

And nobody can use a mapper well without knowing SQL. It does not remove the database. It removes the typing. Transactions, locks, indexes and the number of journeys to the server are as they were, only less visible. So keep a way to print the statements within reach, as in this note, and look at them whenever you write something new.

## Questions

<details>
<summary>1. A program calls <code>session.get(Customer, 1)</code> twice and then runs <code>select(Customer).where(Customer.customer_id == 1)</code> once. How many statements reach the database, and how many objects are there?</summary>

Two statements and one object. The second `get` finds the customer in the identity map and sends nothing. A `select` always goes to the database, even if its condition happens to name the key. The row comes back, the session recognizes its key and returns the object that it already has.

</details>

<details>
<summary>2. Two web requests, each with its own session, load the same book at the same time. How many objects are there, and what follows from this?</summary>

Two, one in each session, possibly even in two different processes. The identity map gives one object per row *within a session* and says nothing about others. If both requests change their object and commit, the database sees two updates of one row, exactly as if they had been written by hand, and everything that is said about lost updates applies.

</details>

<details>
<summary>3. Why does the <code>UPDATE</code> name only the changed column? What would be different if the mapper always wrote the whole row?</summary>

It would also write back all the values that it had read, however old they are. Suppose that one program changes the title of a book, while another sells a copy. If the first writes the whole row, it restores the old stock without having touched it. Some mappers do write all columns by default, and the note on ORM tools shows this accident.

</details>

<details>
<summary>4. After <code>session.commit()</code> a function returns the text <code>f"{order.order_id}: {order.status}"</code>. A colleague wonders why the database log shows a <code>SELECT</code> after each <code>COMMIT</code>. Explain it and propose a change.</summary>

The commit has expired the object, since from that moment on others may change the row. The first access to an attribute therefore loads it again, and as a side effect this opens a new transaction, which stays open until the session is closed. Build the text before the commit, or open the session with `expire_on_commit=False` if the values of a moment ago are good enough.

</details>
