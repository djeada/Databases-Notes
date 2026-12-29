# ORM Tools and Their Trade-offs

A new edition of *SQL Practice* has arrived, and somebody in the office of the bookshop changes the title of book 20. While the form is open, Bob buys a copy. The office presses "save". Afterwards the shop has one copy more on its list than on its shelf.

The program of the office uses an object-relational mapper. It reads the book, sets the title and saves, three lines that look the same in every such library. Whether Bob's purchase survives depends on which library it is. We begin with this experiment, because it shows better than any list of features where the tools really differ. What a mapper is and what a session does is explained in the [introduction](https://github.com/djeada/Databases-Notes/blob/main/notes/14_orm/01_introduction_to_orm.md).

## Three lines in three libraries

The first is the mapper of Django, a framework for web sites in Python. The small module [`django_shop.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/14_orm/django_shop.py) describes the table and prints every statement, indented by four spaces. Everything runs on the [big shop](https://github.com/djeada/Databases-Notes/blob/main/examples/big_shop.py) with 500 books and a million orders, whose statistics have been [set back](https://github.com/djeada/Databases-Notes/blob/main/examples/14_orm/02_popular_orm_tools.postgres.sql) to PostgreSQL's defaults.

<!-- run: postgres big -->
```python
import os, psycopg

db = psycopg.connect(os.environ["DATABASE_URL"], autocommit=True)

def bob_buys():
    db.execute("UPDATE products SET stock = stock - 1 WHERE product_id = 20")

def look():
    print(db.execute("SELECT title, stock FROM products WHERE product_id = 20").fetchone())

def start_again():
    db.execute("UPDATE products SET title = 'SQL Practice', stock = 359 WHERE product_id = 20")

from django_shop import Product

book = Product.objects.get(product_id=20)
bob_buys()
book.title = "SQL Practice, Second Edition"
book.save()
look()
```
```text
    SELECT "products"."product_id", "products"."title", "products"."price_cents",
      "products"."stock" FROM "products" WHERE "products"."product_id" = 20 LIMIT 21
    UPDATE "products" SET "title" = 'SQL Practice, Second Edition', "price_cents" = 2500,
      "stock" = 359 WHERE "products"."product_id" = 20
('SQL Practice, Second Edition', 359)
```

There were 359 copies, Bob has bought one, and there are 359 again. `save` writes *all* columns with the values that the object holds, and the stock in the object was read before Bob came. Nobody in the office has touched the stock, and still they have overwritten it. The second library is Peewee, a small mapper for Python:

```python
start_again()
from peewee_shop import Product

book = Product.get_by_id(20)
bob_buys()
book.title = "SQL Practice, Second Edition"
book.save()
look()
```
```text
    SELECT "t1"."product_id", "t1"."title", "t1"."price_cents", "t1"."stock" FROM "products" AS
      "t1" WHERE ("t1"."product_id" = 20) LIMIT 1
    UPDATE "products" SET "title" = 'SQL Practice, Second Edition', "price_cents" = 2500,
      "stock" = 359 WHERE ("products"."product_id" = 20)
('SQL Practice, Second Edition', 359)
```

The same accident. The third is SQLAlchemy, with the classes of the introduction:

```python
start_again()
from shop import Product
from sqlalchemy.orm import Session
from watch import engine

with Session(engine) as session:
    book = session.get(Product, 20)
    bob_buys()
    book.title = "SQL Practice, Second Edition"
    session.commit()
look()
```
```text
    BEGIN
    SELECT products.product_id, products.title, products.price_cents, products.stock
    FROM products
    WHERE products.product_id = 20
    UPDATE products SET title='SQL Practice, Second Edition' WHERE products.product_id = 20
    COMMIT
('SQL Practice, Second Edition', 358)
```

This `UPDATE` names only the title, and the stock is right.

![The row of book 20 at three moments. The office reads it with 359 copies, Bob's purchase makes it 358. Below on the left all columns are written back and the stock is 359 again, on the right only the title is written and the stock stays at 358](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/14_orm/02_popular_orm_tools_columns.svg)

This does not make Django a bad tool. It lets you say what you mean, and then it does the right thing:

```python
start_again()
from django.db.models import F
from django_shop import Product

book = Product.objects.get(product_id=20)
bob_buys()
book.title = "SQL Practice, Second Edition"
book.save(update_fields=["title"])
Product.objects.filter(product_id=20).update(stock=F("stock") - 1)     # Carol buys a copy too
look()
```
```text
    SELECT "products"."product_id", "products"."title", "products"."price_cents",
      "products"."stock" FROM "products" WHERE "products"."product_id" = 20 LIMIT 21
    UPDATE "products" SET "title" = 'SQL Practice, Second Edition' WHERE "products"."product_id"
      = 20
    UPDATE "products" SET "stock" = ("products"."stock" - 1) WHERE "products"."product_id" = 20
('SQL Practice, Second Edition', 357)
```

`update_fields` limits the columns, and `F("stock") - 1` lets the database calculate instead of the program. But one has to know that this is needed. And writing only the changed columns is no complete protection either. If two people change the *same* column, or two columns that belong together, the last one still wins. For that there are version numbers and locks, which are the subject of the note on the [unit of work](https://github.com/djeada/Databases-Notes/blob/main/notes/14_orm/05_transactions_concurrency_and_unit_of_work.md).

## Who remembers what has changed?

Behind the difference stand two designs, which Martin Fowler described and named in 2002. In an [**active record**](https://martinfowler.com/eaaCatalog/activeRecord.html) the object itself knows how to load and save its row. Django, Peewee and Rails are built this way. There is no session and nothing to set up, `book.save()` is all. In a [**data mapper**](https://martinfowler.com/eaaCatalog/dataMapper.html) the object knows nothing about the database, and a third party moves data between the two. In SQLAlchemy and Hibernate it is the session, in Entity Framework Core the `DbContext`.

The third party can remember things that no single object can. One consequence is visible at once:

```python
print("Django:    ", Product.objects.get(product_id=20) is Product.objects.get(product_id=20))
from shop import Product
with Session(engine) as session:
    print("SQLAlchemy:", session.get(Product, 20) is session.get(Product, 20))
```
```text
    SELECT "products"."product_id", "products"."title", "products"."price_cents",
      "products"."stock" FROM "products" WHERE "products"."product_id" = 20 LIMIT 21
    SELECT "products"."product_id", "products"."title", "products"."price_cents",
      "products"."stock" FROM "products" WHERE "products"."product_id" = 20 LIMIT 21
Django:     False
    BEGIN
    SELECT products.product_id, products.title, products.price_cents, products.stock
    FROM products
    WHERE products.product_id = 20
SQLAlchemy: True
    ROLLBACK
```

Django sends two queries and makes two objects for one row. Change the title in one, the price in the other, save both, and the second `save` takes back the first change, within a single program and without any Bob. SQLAlchemy has an identity map, sends one query and returns one object. The price is that there is one more thing to understand: when the session writes, how old its objects are, and what happens to them after it has been closed.

A third design has appeared with TypeScript. [Prisma](https://www.prisma.io/docs/orm/prisma-client/queries/crud) reads a file with the tables and generates a client from it. Its results are plain values without a memory, and a change is a call that names the row and the new data. Nothing is written that you have not named.

This is what the documentation of some widely used tools says about saving a changed object:

| Tool | Language | Who writes | Columns in the `UPDATE` | Changes of the tables |
|---|---|---|---|---|
| [SQLAlchemy](https://docs.sqlalchemy.org/en/21/orm/) | Python | session | the changed ones (seen above) | Alembic |
| [Django](https://docs.djangoproject.com/en/6.1/ref/models/instances/#specifying-which-fields-to-save) | Python | the object | all (seen above) | built in |
| [Hibernate](https://docs.hibernate.org/orm/7.0/userguide/html_single/#pc-managed-state) | Java | session | all, unless the class says `@DynamicUpdate` | often Flyway or Liquibase |
| [Entity Framework Core](https://learn.microsoft.com/en-us/ef/core/change-tracking/) | C# | `DbContext` | the changed ones | built in |
| [Active Record](https://guides.rubyonrails.org/configuring.html#config-active-record-partial-updates) | Ruby on Rails | the object | the changed ones | built in |
| [Sequelize](https://sequelize.org/docs/v6/core-concepts/model-instances/) | JavaScript | the object | the changed ones | command line tool |
| [Prisma](https://www.prisma.io/docs/orm/prisma-client/queries/crud) | TypeScript | a generated client | those named in the call | Prisma Migrate |

Hibernate gives a reason for writing everything. The statement is then always the same text, which helps the driver to reuse it and to send several in a batch. The Rails guide adds a warning to its own default, namely that partial updates "may write attributes based on a possibly stale read state", and recommends a version column.

## The same question in other words

Apart from saving, the tools resemble each other more than their admirers like to admit. A page shows the three cheapest books that are in stock:

```python
from sqlalchemy import select

with Session(engine) as session:
    for book in session.scalars(select(Product).where(Product.stock > 0).order_by(Product.price_cents, Product.title).limit(3)):
        print(book.price_cents, book.title)

from django_shop import Product
for book in Product.objects.filter(stock__gt=0).order_by("price_cents", "title")[:3]:
    print(book.price_cents, book.title)
```
```text
    BEGIN
    SELECT products.product_id, products.title, products.price_cents, products.stock
    FROM products
    WHERE products.stock > 0 ORDER BY products.price_cents, products.title
     LIMIT 3
790 Databases Reader for Beginners
790 Networks Atlas Made Simple
790 SQL Workbook, Second Edition
    ROLLBACK
    SELECT "products"."product_id", "products"."title", "products"."price_cents",
      "products"."stock" FROM "products" WHERE "products"."stock" > 0 ORDER BY
      "products"."price_cents" ASC, "products"."title" ASC LIMIT 3
790 Databases Reader for Beginners
790 Networks Atlas Made Simple
790 SQL Workbook, Second Edition
```

In C# and Ruby it would look like this (not run here):

<!-- run: no -->
```csharp
var books = await db.Products.Where(p => p.Stock > 0)
    .OrderBy(p => p.PriceCents).ThenBy(p => p.Title).Take(3).ToListAsync();
```

```ruby
books = Product.where("stock > 0").order(:price_cents, :title).limit(3)
```

Different words, the same `SELECT`. For the database it makes no difference which of them wrote it. Whether there is an index on the price matters in every language, and so does the number of statements for a page.

## Three ways down to SQL

Now the owner wants to know the turnover of December 2025. With the classes at hand, the program writes itself:

<!-- run: postgres big varies: /\d+\.\d\d s\b/ -->
```python
import time
from datetime import date
from sqlalchemy import func, text
from sqlalchemy.orm import selectinload
from shop import Order, OrderItem
from watch import quiet

def measured(work):
    with quiet() as sent, Session(engine) as session:
        start = time.perf_counter()
        cents = work(session)
        seconds = time.perf_counter() - start
    print(f"{cents / 100:,.2f}   statements: {sent.statements}   rows: {sent.rows:,}   {seconds:.2f} s")

def with_objects(session):
    december = select(Order).where(Order.order_date >= date(2025, 12, 1))
    orders = session.scalars(december.options(selectinload(Order.items)))
    return sum(item.quantity * item.unit_price_cents for order in orders for item in order.items)

def with_an_expression(session):
    turnover = func.sum(OrderItem.quantity * OrderItem.unit_price_cents)
    return session.scalar(select(turnover).join(OrderItem.order).where(Order.order_date >= date(2025, 12, 1)))

measured(with_objects)
measured(with_an_expression)
```
```text
5,063,691.96   statements: 111   rows: 154,870   5.51 s
5,063,691.96   statements: 1   rows: 1   0.38 s
```

Both are right. The first has fetched every order and every line of the month and made an object of each, in order to add up two columns. The second has asked for the sum. For all three years the first would have to move 2.8 million rows, and the second still one.

`with_an_expression` uses the classes but creates no objects. This is the middle layer of SQLAlchemy, called Core, a **query builder**. Such builders also exist without a mapper, for example [jOOQ](https://www.jooq.org/) for Java, or [Knex](https://knexjs.org/) and [Kysely](https://kysely.dev/) for JavaScript. Their strength shows when a statement is put together from parts that are not known in advance, such as a search with optional fields:

<!-- run: postgres big -->
```python
from shop import Product

def search(word=None, up_to=None, in_stock=False):
    query = select(Product.title, Product.price_cents).order_by(Product.price_cents, Product.title).limit(2)
    if word:
        query = query.where(Product.title.contains(word, autoescape=True))
    if up_to:
        query = query.where(Product.price_cents <= up_to)
    if in_stock:
        query = query.where(Product.stock > 0)
    return query

with Session(engine) as session:
    for row in session.execute(search(word="SQL", up_to=4000)):
        print(row)
```
```text
    BEGIN
    SELECT products.title, products.price_cents
    FROM products
    WHERE (products.title LIKE '%' || 'SQL' || '%' ESCAPE '/') AND products.price_cents <= 4000
      ORDER BY products.price_cents, products.title
     LIMIT 2
('SQL Workbook, Second Edition', 790)
('SQL Basics for Beginners', 799)
    ROLLBACK
```

Eight combinations, and none of them glues text together. In plain SQL one would be tempted to do just that, with [the known consequences](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/06_sql_injection.md).

The next question goes the other way. The owner wants the turnover of each month and how it has changed against the month before. Here is the question as an expression and as SQL:

```python
month = func.date_trunc("month", Order.order_date).label("month")
turnover = func.sum(OrderItem.quantity * OrderItem.unit_price_cents).label("turnover")
monthly = select(month, turnover).join(Order.items).group_by(month).cte("monthly")
before = func.lag(monthly.c.turnover).over(order_by=monthly.c.month)
expression = select(
    func.to_char(monthly.c.month, "YYYY-MM"),
    func.round(monthly.c.turnover / 100, 0),
    func.round(100 * (monthly.c.turnover - before) / before, 1),
).order_by(monthly.c.month)

sql = text("""
    WITH monthly AS (
        SELECT date_trunc('month', order_date) AS month, sum(quantity * unit_price_cents) AS turnover
        FROM orders JOIN order_items USING (order_id)
        GROUP BY month
    )
    SELECT to_char(month, 'YYYY-MM') AS month, round(turnover / 100.0, 0) AS turnover,
           round(100.0 * (turnover - lag(turnover) OVER w) / lag(turnover) OVER w, 1) AS change
    FROM monthly WINDOW w AS (ORDER BY month) ORDER BY month
""")

with quiet(), Session(engine) as session:
    rows = session.execute(sql).all()
    print("the same answer:", rows == session.execute(expression).all())
for row in rows[-3:]:
    print(row.month, f"{row.turnover:>10,}", f"{row.change:+}%")
```
```text
the same answer: True
2025-10  3,107,294 +4.3%
2025-11  3,090,761 -0.5%
2025-12  5,063,692 +63.8%
```

The database gets nearly the same statement from both. But the first is a Python program that writes SQL, and whoever wants to check it must translate it back in the head. The second can be copied into `psql`, examined with `EXPLAIN`, and read by a colleague who knows no Python. Even small things differ between the two languages. PostgreSQL drops the remainder when it divides whole numbers, so the SQL says `100.0`. SQLAlchemy lets `/` divide exactly, as Python does, and adds a `CAST` that one sees only in the statement.

If the statement is fixed and the question is about many rows, write SQL. It still goes through the same session and the same transaction, it takes parameters like any other (`:day` in the text and `{"day": ...}` behind it), and with `select(Product).from_statement(text(...))` its rows even become objects.

So the choice is not made once for the whole program. Objects for things that are looked at and changed one by one, expressions for queries with moving parts, SQL for reports and for everything that only this database can do. Every tool in the table has a way to send your own SQL. Before choosing one, find out how it takes parameters there.

## Choosing

In most projects the framework has already decided. A Django application uses Django's mapper, Rails has Active Record, a program for .NET will begin with Entity Framework Core. These are reasonable choices, because the forms, the administration pages and the tests of the framework expect them. Another mapper has to be much better in order to make up for that. Without a framework, SQLAlchemy is the obvious candidate for Python and Hibernate for Java.

If you are free to choose, do not compare lists of features, and do not trust races in which a mapper loads ten thousand objects. Write one small piece of the real application with each candidate: a list with a connection to another table, a purchase that changes two tables, and one change of the schema. Then ask four questions. Can you see every statement, and how many are there for the list? What does saving write? Where does the transaction begin and end? How do you use the feature of your database that you have chosen it for, a JSON column, a partial index, an `INSERT ... ON CONFLICT`? An afternoon of this tells more than a week of reading.

And if the program consists mainly of reports and imports, or if the tables are only reachable through stored procedures, the honest answer may be a query builder or the driver alone.

## Questions

<details>
<summary>1. The office changes the title with Django's <code>save()</code>, and at the same time a second office changes the price in the same way. The stock is not touched by anybody. What can happen?</summary>

One of the two changes can be lost. Both programs read title and price, and both write all columns. Whoever saves second restores the old value of the column that the other one has changed. With `update_fields` both changes would survive.

</details>

<details>
<summary>2. In a library that writes only changed columns, a program sets <code>book.stock = book.stock - 1</code> and saves. Is Bob's purchase safe now?</summary>

No. The stock *is* a changed column, and the value that is written was calculated from the number that the program had read. If somebody else has bought a copy in between, this sale is lost, as in the note on [double booking](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/04_double_booking_problem.md). The calculation has to happen in the database, `F("stock") - 1` in Django and `Product.stock - 1` on the class in SQLAlchemy.

</details>

<details>
<summary>3. The report with objects needed 111 statements. Where do they come from, although <code>selectinload</code> was used?</summary>

One statement fetched the orders. The lines were fetched for 500 orders at a time, which is the size that SQLAlchemy uses for a list of keys. December 2025 has a little less than 55,000 orders, and $110\cdot 500=55{,}000$. Without `selectinload` there would have been one statement for each order, about 55,000.

</details>

<details>
<summary>4. A colleague proposes to write all queries in SQL, "because the mapper only hides it". Where would you contradict?</summary>

At the pages that load an order, change two fields and save. There the SQL is simple and there is a lot of it, and handwritten code for assigning columns to attributes and back is where the slips happen. The search with optional fields is a second case, because the alternative is to glue text. For the monthly report the colleague is right.

</details>
