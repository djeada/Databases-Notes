# Relationship Loading and Query Performance

The office of the bookshop has a page with the 20 newest orders. It shows the customer and the books of each. The program is four lines long, and nobody would guess from reading it that it asks the database 65 questions.

<!-- run: postgres big -->
```python
from sqlalchemy import select
from sqlalchemy.orm import Session, contains_eager, joinedload, raiseload, selectinload
from shop import Customer, Order, OrderItem, Product
from watch import engine, quiet

newest = select(Order).order_by(Order.order_id.desc()).limit(20)

def show(orders):
    return [(order.order_id, order.customer.name, item.quantity, item.product.title)
            for order in orders for item in order.items]

with quiet() as sent, Session(engine) as session:
    lines = show(session.scalars(newest).all())
print(lines[0])
print(len(lines), "lines on the page,", sent.statements, "statements")
```
```text
(1000000, 'Luca Silva', 1, 'SQL Workbook in Depth')
31 lines on the page, 65 statements
```

`quiet` comes from the small module [`watch.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/14_orm/watch.py), which counts what a session sends. The classes are those of the [introduction](https://github.com/djeada/Databases-Notes/blob/main/notes/14_orm/01_introduction_to_orm.md), and the database is the [big shop](https://github.com/djeada/Databases-Notes/blob/main/examples/big_shop.py) with a million orders.

The number can be calculated. One query fetches the orders. Then `order.customer`, `order.items` and `item.product` each go to the database when they are touched for the first time. That makes 20 customers and 20 lists of items. The page has 31 lines with 24 different books, and a book that the session already knows is not fetched again:

$$
1+20+20+24=65 .
$$

This is the **N+1** pattern, one query for a list and then more for each of its $N$ rows, here even three times. On the developer's computer it takes a few hundredths of a second. If the database is 10 ms away, the journeys alone take 0.65 s, and with 100 orders on the page more than three seconds. Why the journeys count, and not the work of the database, is measured in the note on [round trips](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/08_connection_pooling_batching_and_n_plus_one.md). Here we look at what the mapper can do about it.

## Saying in advance what will be needed

The program knows that it will show customers and books. The mapper does not, unless it is told. SQLAlchemy has two ways to load a relationship together with its parent. For two orders they look like this:

```python
two = newest.limit(2)
with Session(engine) as session:
    session.scalars(two.options(joinedload(Order.customer), selectinload(Order.items))).all()
```
```text
    BEGIN
    SELECT orders.order_id, orders.customer_id, orders.order_date, orders.status,
      customers_1.customer_id AS customer_id_1, customers_1.name, customers_1.email
    FROM orders LEFT OUTER JOIN customers AS customers_1 ON customers_1.customer_id =
      orders.customer_id ORDER BY orders.order_id DESC
     LIMIT 2
    SELECT order_items.order_id, order_items.line_number, order_items.product_id,
      order_items.quantity, order_items.unit_price_cents
    FROM order_items
    WHERE order_items.order_id IN (1000000, 999999) ORDER BY order_items.line_number
    ROLLBACK
```

`joinedload` has put the customer into the same statement with a `LEFT OUTER JOIN`. `selectinload` waits until the orders are there, collects their numbers, and fetches the items of all of them with one `IN`. This is **eager loading**. The attributes are filled, and touching them sends nothing.

Now the page in four versions. Only the options differ:

```python
ways = {
    "lazy": [],
    "all joined": [joinedload(Order.customer), joinedload(Order.items).joinedload(OrderItem.product)],
    "all select-in": [selectinload(Order.customer), selectinload(Order.items).selectinload(OrderItem.product)],
    "mixed": [joinedload(Order.customer), selectinload(Order.items).joinedload(OrderItem.product)],
}
print(f"{'':15}{'statements':>10}{'rows':>8}{'values':>8}")
for name, options in ways.items():
    with quiet() as sent, Session(engine) as session:
        assert show(session.scalars(newest.options(*options)).unique()) == lines
    print(f"{name:15}{sent.statements:10}{sent.rows:8}{sent.values:8}")
```
```text
               statements    rows  values
lazy                   65      95     391
all joined              1      31     496
all select-in           4      95     391
mixed                   2      51     419
```

![Statements, rows and values for the page with 20 orders in four ways of loading. Lazy loading needs 65 statements, the others 1, 4 and 2. All joined sends the fewest rows but the most values](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/14_orm/04_relationship_loading_and_query_performance_page.svg)

All four show the same page. With `all joined` a single statement is enough. It returns 31 rows, one for each line of the page, but each row carries everything: the order, its customer and the book again and again. (`unique()` makes 20 orders of the 31 rows. SQLAlchemy insists on it, so that nobody is surprised by repeated orders.) `all select-in` sends every row once and needs one statement per table. `mixed` follows a simple rule. A reference to *one* thing, the customer of an order or the book of a line, is joined, since it adds columns but no rows. A *list* is loaded with a statement of its own.

For this small page the three hardly differ. The rule shows its value when there are more lists.

## When a join multiplies

A join of a parent with a list returns one row for each entry. With $l_i$ entries for parent $i$, that is $\sum l_i$ rows, or a little more because a parent without entries also gets one. No harm is done, apart from the repeated columns. But with *two* lists the database has to combine every entry of the first with every entry of the second:

$$
\mathrm{joined:}\quad \sum_i l_i\cdot m_i \qquad\qquad \mathrm{select\text{-}in:}\quad \sum_i \left(1+l_i+m_i\right)
$$

A customer has orders and has written reviews. The two have nothing to do with each other, and nobody would think of combining them. The mapper does, if you ask it to join both. The shop has 100,000 reviews for this experiment, made by [this script](https://github.com/djeada/Databases-Notes/blob/main/examples/14_orm/04_relationship_loading_and_query_performance.postgres.sql):

```python
from shop import Base
from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

class Review(Base):
    __tablename__ = "reviews"
    review_id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.customer_id"))
    product_id: Mapped[int] = mapped_column(ForeignKey("products.product_id"))
    stars: Mapped[int]

Customer.reviews = relationship(Review)

for load in joinedload, selectinload:
    with quiet() as sent, Session(engine) as session:
        query = select(Customer).where(Customer.customer_id == 30104)
        customer = session.scalars(query.options(load(Customer.orders), load(Customer.reviews))).unique().one()
        print(f"{load.__name__:13}{len(customer.orders)} orders, {len(customer.reviews)} reviews: {sent.rows:,} rows")
```
```text
joinedload   299 orders, 28 reviews: 8,372 rows
selectinload 299 orders, 28 reviews: 328 rows
```

![Four orders and three reviews. In a join each of the four meets each of the three, twelve rows. Two separate lists have seven. Beside it the measured rows for customer 30104: 8,372 against 328](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/14_orm/04_relationship_loading_and_query_performance_product.svg)

The result is the same, and the session has to throw away 8,044 rows in order to find it. The best customer of the shop has 4,493 orders and 440 reviews. Joined, that would be $4493\cdot 440=1{,}976{,}920$ rows for one page about one person. This is called a **Cartesian product**, and it grows quietly. In the test database, where everybody has two orders and one review, nobody will see it.

## Twenty orders, or twenty rows?

`LIMIT` counts rows, and the page wants orders. If you write the join by hand and let the mapper fill the lists from it, the two collide:

```python
by_hand = select(Order).join(Order.items).options(contains_eager(Order.items))
with quiet(), Session(engine) as session:
    orders = session.scalars(by_hand.order_by(Order.order_id.desc()).limit(20)).unique().all()
print("asked for 20 orders, got", len(orders))
```
```text
asked for 20 orders, got 12
```

The database has delivered 20 rows, and they belong to 12 orders. The list of the last one may even be cut in the middle, and nothing in the object says so. `joinedload` does not have this fault, because SQLAlchemy then puts the `LIMIT` into a subquery and joins afterwards. Hibernate solves it in another way: it [fetches all matching rows and applies the limit in memory](https://docs.hibernate.org/orm/7.0/userguide/html_single/#hql-limit-offset), a million orders for a page of 20. With a list of its own, as `selectinload` makes it, the question does not come up. How to get to page 2 and beyond is told in the note on [pagination](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/09_pagination_and_large_result_sets.md).

## A property that costs two seconds

So far it was enough to count statements. Then a colleague adds something nice to the class of the books, the number of copies sold. A list of 20 titles shows what it costs, once as it is and once with `defer`, which leaves the new property out:

<!-- run: postgres big varies: /\d+ ms/ -->
```python
import time
from sqlalchemy import func
from sqlalchemy.orm import column_property, defer

Product.copies_sold = column_property(
    select(func.sum(OrderItem.quantity)).where(OrderItem.product_id == Product.product_id).scalar_subquery()
)

def list_books(*options):
    with quiet() as sent, Session(engine) as session:
        start = time.perf_counter()
        books = session.scalars(select(Product).order_by(Product.title).limit(20).options(*options)).all()
        titles = [book.title for book in books]
        print(f"{len(titles)} titles, statements: {sent.statements}, {1000 * (time.perf_counter() - start):.0f} ms")

list_books()
list_books(defer(Product.copies_sold))
```
```text
20 titles, statements: 1, 2038 ms
20 titles, statements: 1, 2 ms
```

Both send a single statement and show the same titles. But the class now says that a book *has* a number of copies sold, so every query that loads a book fetches it. PostgreSQL shows what that means:

<!-- run: postgres big -->
```sql
EXPLAIN (ANALYZE, COSTS OFF, TIMING OFF, BUFFERS OFF, SUMMARY OFF)
SELECT title, (SELECT sum(quantity) FROM order_items WHERE product_id = products.product_id)
FROM products ORDER BY title LIMIT 20;
```
```text
                                 QUERY PLAN
----------------------------------------------------------------------------
 Limit (actual rows=20.00 loops=1)
   ->  Result (actual rows=20.00 loops=1)
         ->  Sort (actual rows=20.00 loops=1)
               Sort Key: products.title
               Sort Method: top-N heapsort  Memory: 27kB
               ->  Seq Scan on products (actual rows=500.00 loops=1)
         SubPlan 1
           ->  Aggregate (actual rows=1.00 loops=20)
                 ->  Seq Scan on order_items (actual rows=2660.95 loops=20)
                       Filter: (product_id = products.product_id)
                       Rows Removed by Filter: 1817829
(11 rows)
```

`loops=20`: for each of the 20 books it has read all 1.8 million order lines. It is an N+1 inside the database, where no counter in the program can see it. An index on `product_id` would make each round cheaper, but not free, since a book has thousands of lines. And the price is paid everywhere, even on the page with the newest orders, which only wants the title of each book.

So a mapped attribute should be as cheap as it looks. Declare such a property with `deferred=True`, so that it is only fetched when somebody uses it. Or better, write a function `copies_sold(session, books)` with one `GROUP BY`, whose name admits that it does something. If the number is needed on every page, store it, and read about the price of that in the note on [denormalization](https://github.com/djeada/Databases-Notes/blob/main/notes/02_database_design/03_denormalization.md).

A Python property that loops over `customer.orders` and adds up their items is the same trap in another dress. It looks like a field and sends hundreds of statements.

## Making the mistake impossible

Lazy loading is convenient while one tries things out. In a finished page it is a mistake that waits for more data. Two habits help. Forbid it where the page is built:

<!-- run: postgres big -->
```python
with quiet(), Session(engine) as session:
    orders = session.scalars(newest.options(joinedload(Order.customer), raiseload("*"))).all()
    print(orders[0].customer.name)
    try:
        orders[0].items
    except Exception as error:
        print(error)
```
```text
Luca Silva
'Order.items' is not available due to lazy='raise'
```

A forgotten relationship is now an error in the first test instead of a slow page in the second year. The other habit is a test that counts, with something like `quiet` above:

```python
with quiet() as sent, Session(engine) as session:
    show(session.scalars(newest.options(joinedload(Order.customer), selectinload(Order.items).joinedload(OrderItem.product), raiseload("*"))))
assert sent.statements <= 2
```

Let such a test use more than one order, with more than one line. With a single order N+1 looks perfectly healthy.

## If the page only shows

All this work serves to build objects, which remember their old values and wait for changes. A page that only displays something needs none of it. It needs four columns:

```python
page = (
    select(Order.order_id, Customer.name, OrderItem.quantity, Product.title)
    .join(Order.customer).join(Order.items).join(OrderItem.product)
    .where(Order.order_id.in_(newest.with_only_columns(Order.order_id)))
    .order_by(Order.order_id.desc(), OrderItem.line_number)
)
with quiet() as sent, Session(engine) as session:
    assert [tuple(row) for row in session.execute(page)] == lines
print(sent.statements, "statement,", sent.rows, "rows,", sent.values, "values")
```
```text
1 statement, 31 rows, 124 values
```

One statement and a third of the values, and there is nothing left that could load something later. (The limit stands in a subquery, for the reason above.) For lists, reports and everything that is read more often than it is changed, this is the best choice, and it is why a good mapper lets you ask for columns.

Whichever way you choose, the statements need the same care as any other SQL. `selectinload(Customer.orders)` sends `WHERE customer_id IN (...)`, and in our shop there is no index on this column. How to find such things is the subject of the note on [execution plans](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/07_execution_plans_statistics_and_cardinality.md).

## The same idea under other names

| Tool | In one join | With a second statement |
|---|---|---|
| SQLAlchemy | `joinedload` | `selectinload` |
| [Django](https://docs.djangoproject.com/en/6.1/ref/models/querysets/#select-related) | `select_related`, for single objects only | `prefetch_related` |
| [Entity Framework Core](https://learn.microsoft.com/en-us/ef/core/querying/single-split-queries) | `Include` | `Include` with `AsSplitQuery` |
| [Rails](https://guides.rubyonrails.org/active_record_querying.html#eager-loading-associations) | `eager_load` | `preload` (`includes` chooses) |
| [Hibernate](https://docs.hibernate.org/orm/7.0/userguide/html_single/#fetching) | `JOIN FETCH` | `@Fetch(SUBSELECT)`, `@BatchSize` |

Entity Framework Core joins by default, also with several lists, and prints a warning when it does so. Look up what your tool does if you say nothing. Then look at the statement.

## Questions

<details>
<summary>1. The page is extended to 100 orders by 95 different customers, with 180 lines and 110 different books. How many statements does each of the four ways need?</summary>

Lazy loading needs $1+95+100+110=306$. The other three need 1, 4 and 2 as before. That is the point: their number does not depend on the length of the page.

</details>

<details>
<summary>2. The second statement of <code>selectinload</code> contains the keys of all parents. What happens with 20,000 of them?</summary>

SQLAlchemy sends 500 keys at a time, so there would be 40 statements for each list. That is still far from 20,000. If a page loads that many objects, the better question is whether it should. For a report, let the database add up, and for an export read the rows in portions.

</details>

<details>
<summary>3. There is no index on <code>orders.customer_id</code>, and the table of orders has 6,370 pages. A page shows 20 customers with their orders. How many pages does the database read with lazy loading, and how many with <code>selectinload</code>?</summary>

Without an index every search by customer reads the whole table. Lazy loading does it 20 times, $20\cdot 6370=127{,}400$ pages. The single statement with `IN` reads the table once, 6,370 pages, and compares each row with the list. So here N+1 costs journeys and in addition twenty times the work. With an index both are cheap for the database, and the journeys remain.

</details>

<details>
<summary>4. Somebody deletes an order just while the page is being built. Can the page of the "all joined" version show an order without lines? And the "mixed" one?</summary>

A single statement sees one state of the database, so the joined version shows the order with all lines or not at all. The mixed version sends two statements, and at the usual level READ COMMITTED each of them sees the newest state. If order and lines disappear between them, the page shows an order without lines. For a page of the shop this hardly matters. For an invoice run the reading at the level REPEATABLE READ, where all statements of the transaction see [the same state](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/04_isolation.md).

</details>
