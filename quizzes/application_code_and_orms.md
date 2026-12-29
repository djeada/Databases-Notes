# Application Code, Caching and ORMs Quiz

Notes: [Database Caching](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/03_database_caching.md), [Materialized Views and Precomputed Results](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/04_materialized_views.md), [Accessing Databases in Code](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/05_accessing_database_in_code.md), [Connection Pooling, Batching, Round Trips, and N+1 Queries](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/08_connection_pooling_batching_and_n_plus_one.md), [Pagination, Large Result Sets, and Data Transfer](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/09_pagination_and_large_result_sets.md), [Introduction to Object-Relational Mapping](https://github.com/djeada/Databases-Notes/blob/main/notes/14_orm/01_introduction_to_orm.md), [ORM Tools and Their Trade-offs](https://github.com/djeada/Databases-Notes/blob/main/notes/14_orm/02_popular_orm_tools.md), [Schema Migrations](https://github.com/djeada/Databases-Notes/blob/main/notes/14_orm/03_schema_migrations.md), [Relationship Loading and Query Performance](https://github.com/djeada/Databases-Notes/blob/main/notes/14_orm/04_relationship_loading_and_query_performance.md), [Transactions, Concurrency, and the Unit of Work](https://github.com/djeada/Databases-Notes/blob/main/notes/14_orm/05_transactions_concurrency_and_unit_of_work.md)

Most faults of a shop lie in the few lines between the program and its database. The questions follow a page from the request to the answer, with a driver, a pool, a cache and a mapper. The code is Python with `psycopg` or SQLAlchemy, but you only need to be able to read it.

#### Q. A page shows the 100 newest orders. It fetches them with one query and then asks for the name of each customer with another. The database is 10 ms away. How long does the page take at least?

* [x] About a second
* [ ] About 20 ms
* [ ] About 100 ms
* [ ] About ten seconds

> **Explanation:** These are 101 round trips, and the program waits 10 ms for each, however fast the queries are. The pattern is called N+1. On the developer's computer the same page took 8 ms, so nobody noticed. A join needs one trip, and one query for all names with `WHERE customer_id = ANY(...)` makes it two.

#### Q. How do you find an N+1 pattern in a running shop?

* [x] By counting the statements that each page sends
* [ ] By looking at the top of the list of slow queries
* [ ] By searching the plans for sequential scans
* [ ] By counting the open connections of the server

> **Explanation:** Every single query is fast and never appears among the slow ones. The sign is a number of statements that grows with the length of the list, 21 for 20 orders and 101 for 100. A test can count as well, but it needs more than one order in its data.

#### Q. A job writes 5,000 rows over a network with a round trip of 1 ms, one `INSERT` for each row, which takes 6.4 seconds. What does it take roughly with 100 rows per statement?

* [ ] 3 seconds
* [ ] 0.6 seconds
* [x] 0.1 seconds
* [ ] 0.001 seconds

> **Explanation:** There are 50 round trips instead of 5,000, and hardly anything but the waiting was slow. With 1,000 rows per statement it is not much faster, because then the work for the rows themselves remains. `COPY`, PostgreSQL's way to load data, needed 0.008 seconds.

#### Q. 200 pages per second are requested on the day of a famous new release, and each keeps a database connection for 20 ms. How many connections are in use on average?

* [ ] 200
* [ ] 40
* [ ] 10
* [x] 4

> **Explanation:** Little's law multiplies the rate with the time: $200 \cdot 0.02 = 4$. Requests come in bunches, so one takes more, perhaps ten. If the program keeps the connection while it waits two seconds for a payment provider, the 4 become 400. Borrow late, give back early.

#### Q. The database has four processor cores. A pool of 8 connections sells 6,500 books per second in a test. What happened when 90 connections sold books at the same time?

* [ ] They sold about eleven times as many
* [ ] They sold about twice as many
* [ ] They sold about the same number
* [x] They sold about half as many

> **Explanation:** Once all cores are busy, more connections only stand in each other's way, and at 90 about half of them wait for the lock on a bestseller. A queue in front of the database costs nothing, a queue inside it slows everybody down. Twice the number of cores is a common place to begin measuring.

#### Q. Twenty web servers each have a pool of 50 connections, and PostgreSQL runs with its default settings. What happens on a busy day?

* [ ] Each pool gets 5 connections, divided equally
* [x] The server refuses connections beyond about 100
* [ ] The server opens 1,000 connections and works faster
* [ ] Further connections wait inside the server for a free place

> **Explanation:** The limit `max_connections` is 100 by default and counts for all programs together. Raising it to 1,000 does not give the server more cores. If many programs need few connections each, a pooler such as PgBouncer between them and the database lends each connection for one transaction only.

#### Q. A customer searches for *Conway's Game of Life*, and the page ends with a syntax error of the database. What is the right repair?

* [ ] Remove apostrophes from everything that customers type
* [ ] Double each apostrophe before it goes into the SQL text
* [ ] Catch the error and show an empty list of results
* [x] Send the title as a parameter, apart from the SQL text

> **Explanation:** The program has built the statement by gluing texts together, and the apostrophe ended the title too early. An honest customer gets an error, a dishonest one writes SQL that runs. With a parameter the database never reads the value as SQL, so no character in it is special.

#### Q. Visitors may choose the order of a list. The program runs `db.execute("SELECT title, price_cents FROM products ORDER BY %s", ["price_cents"])` on PostgreSQL. What do they get?

* [ ] The books sorted by price
* [x] The books in no particular order
* [ ] An error, the column is unknown
* [ ] The books sorted by title

> **Explanation:** A parameter is always a value and never a name. The database sorts by the constant text `'price_cents'`, which is the same for each row. Let the visitor choose a key such as `price`, and translate it with a list of your own into `ORDER BY price_cents`.

#### Q. A program connects with `psycopg` and its default settings, runs one `UPDATE` that adds 100 copies to the stock, and closes the connection. What is in the table afterwards?

* [x] The old stock, since nothing was committed
* [ ] The new stock, since an `UPDATE` commits itself
* [ ] The new stock, since closing the connection commits
* [ ] The new stock, but only until the next checkpoint

> **Explanation:** The driver opens a transaction with the first statement and waits for a `commit` that never comes. The program itself had seen the 100 copies, and no error was reported. Switch on `autocommit` for the connection and write `with db.transaction():` around statements that belong together.

#### Q. Alice presses "Buy", the page reports an error, and she presses again. Two parcels arrive. The first transaction had been committed, but the answer was lost. What prevents the second order?

* [ ] The program repeats only after errors with a code
* [ ] The program checks whether Alice has ordered this book today
* [x] The page has a random number, stored `UNIQUE` with the order
* [ ] The transaction runs at the level SERIALIZABLE

> **Explanation:** Seen from outside, "failed" and "done, but the answer got lost" look the same. With an idempotency key the second click finds its number in the table and gets the first order back. The content of the order is not a good key, because Alice may want to buy the same book twice.

#### Q. A purchase in PostgreSQL ends with an error. For which SQLSTATE should the program repeat the whole transaction by itself?

* [ ] `23505`, a value exists already
* [x] `40001`, a serialization failure
* [ ] `23514`, a check is violated
* [ ] `42601`, a syntax error

> **Explanation:** With `40001`, and with `40P01` for a deadlock, another transaction was in the way, everything has been undone, and a second try will probably succeed. The other three fail again each time. Test the code and not the text of the message, limit the number of tries and wait a random time between them.

#### Q. A web page gives up after 5 seconds. Which `statement_timeout` suits its connection to PostgreSQL?

* [x] 3 seconds, a little less than the page
* [ ] 5 seconds, the same as the page
* [ ] 60 seconds, a reserve for slow days
* [ ] None, the database ends queries that nobody awaits

> **Explanation:** The inner limit must be the shorter one, so that the program still has time to roll back and to show a sensible page. By default PostgreSQL has no limit, and it does not notice that the client has gone until it wants to send something. The query would go on working for nobody.

#### Q. The shop writes Alice's order to the primary server and then reads her list of orders from a replica. The new order is missing. What is the best remedy?

* [ ] Write the order to the replica as well as to the primary
* [x] Let Alice read from the primary for a few seconds after writing
* [ ] Wait one second after each order before the page is shown
* [ ] Read the list from the replica in a longer transaction

> **Explanation:** A replica follows with a short delay that nobody guarantees, so a fixed pause is either too long or too short. Another way is to wait until the replica has reached the position of the write in the log. If Alice does not see her order, she presses "Buy" again.

#### Q. A page of a list is read with `ORDER BY order_date DESC, order_id DESC LIMIT 50 OFFSET 500000`, and an index in this order exists. Why is it slow all the same?

* [ ] The index cannot be read in descending order
* [ ] The rows have to be sorted again for each page
* [x] The database reads the 500,000 rows and throws them away
* [ ] The database reads the whole table to count the rows

> **Explanation:** No entry of an index knows its position, so the database has to count. Page 10,000 read 4,555 blocks and the same page by its last row 6. An export of a million orders in pages of 1,000 with `OFFSET` reads 500 million rows.

#### Q. A colleague looks at page 1 of the orders, newest first, five on a page, with `LIMIT` and `OFFSET`. Before she turns to page 2, two new orders come in. What does she see?

* [x] The last two orders of page 1 once more
* [ ] The two new orders at the top of page 2
* [ ] Page 2 as it was, without the new orders
* [ ] Page 2 with two orders missing

> **Explanation:** The two new orders push everything down by two places, and "rows 6 to 10" begins two orders earlier. If two orders had been deleted, two others would never have been shown. A bookmark is a value and not a position: `WHERE (order_date, order_id) < ('2025-12-31', 999996)`.

#### Q. A list by date is paged with `WHERE order_date < '2024-10-09' ORDER BY order_date DESC LIMIT 50`, where the date is that of the last row shown. What goes wrong?

* [ ] The next page begins with the last row again
* [ ] The next page is not sorted within a day
* [x] The other orders of 9 October are never shown
* [ ] The query cannot use an index on the date

> **Explanation:** There are about a thousand orders on each day, and the page may have ended in the middle of one. With `<=` the next page would begin with the first order of that day again. A bookmark must be unique, so add the primary key to the `ORDER BY`, to the condition and to the index.

#### Q. A Python program must write a million orders into a file with little memory. Which way with `psycopg` keeps them out of the program's memory?

* [ ] `for row in db.execute(query):` instead of `fetchall()`
* [ ] `db.execute(query).fetchmany(1000)` in a loop
* [x] A cursor with a name, which stays on the server
* [ ] A connection with `autocommit=True`

> **Explanation:** The first two look economical, but an ordinary cursor receives the complete answer before `execute` returns: 108 MB in the test. The server-side cursor fetched portions of 1,000 rows and needed 1 MB. `COPY` is just as good for a file. Both keep a transaction open while they run.

#### Q. Under each book the shop shows a list that costs the database 0.1 seconds. It is cached with a lifetime of ten minutes, and 500 books exist. How many of these queries per second can reach the database at most, however many visitors come?

* [x] About 1
* [ ] About 50
* [ ] About 500
* [ ] As many as there are visitors

> **Explanation:** Each book causes at most one query in 600 seconds, and $500 / 600 \approx 0.8$. That is the real gain of a cache: the load no longer grows with the crowd. The price is an answer that may be ten minutes old, and somebody has to say aloud that this is good enough. For the sale of the last copy it is not.

#### Q. An editor changes a price. Their program deletes the entry in the cache and then commits. What do visitors see afterwards?

* [ ] The new price at once, since the entry is gone
* [x] Often the old price, until the entry expires
* [ ] An error until the transaction is committed
* [ ] The new price, even before the commit

> **Explanation:** A visitor who comes between the deletion and the commit finds nothing in the cache, reads the old price from the database and stores it again. That happened in 70 of 100 changes. Delete after the commit.

#### Q. The program now deletes the entry after the commit. How can the old price still end up in the cache?

* [ ] The commit is sometimes undone after the deletion
* [ ] The cache keeps deleted entries for a while
* [x] A visitor has read the old price before and stores it late
* [ ] The database still shows the old price after the commit

> **Explanation:** The visitor found no entry, read the old price, and is slower than the editor. This is rare, about $w/T$ of the changes for a loading time $w$ and a lifetime $T$, but nobody will be able to repeat it. Every entry needs a lifetime, which is the longest time that such a mistake can last.

#### Q. The entry of the bestseller expires while sixty visitors per second look at it, and the query behind it takes 0.2 seconds. What happens, and what helps?

* [ ] The first visitor asks, the others get an error; a longer lifetime helps
* [ ] Nothing special, the database answers twelve equal queries from its memory
* [ ] The cache is emptied completely; a second cache server helps
* [x] A dozen or more ask the same at once; one lock per entry helps

> **Explanation:** All who come before the answer is there find nothing and ask as well, and the more queries run, the longer each takes. In a test 200 equal queries piled up. With `SET key value NX EX 10` in Redis only one visitor may ask. Even better, show the old answer until the new one is there.

#### Q. A page "my open orders" is stored in the cache under the key `orders:open`. What is wrong?

* [ ] The key is too short and may be used twice
* [x] Bob will see the orders of Alice
* [ ] The colon is not allowed in Redis keys
* [ ] The entry will be deleted with each order

> **Explanation:** The key must name everything on which the answer depends, here the customer, and elsewhere the language, the currency or the rights of the user. This mistake has nothing to do with speed and is worse than any slow page. A version in the key helps when the format of the value changes.

#### Q. Page views are counted with write-behind: the cache confirms each view and writes the sums into the database every minute. The cache server crashes. What is lost?

* [ ] Nothing, the database has all views
* [x] The views of up to a minute
* [ ] All views since the start of the shop
* [ ] Only the views that were being read

> **Explanation:** The cache has confirmed something that existed only in its memory. For page views that may be a fair trade, for orders it is not. With write-through the value goes into the database and the cache at once, and nothing is lost, but each write takes as long as the database needs.

#### Q. In PostgreSQL the screen with the daily sales reads a materialized view. A new order comes in. When does the screen show it?

* [ ] At once, a view always shows the current tables
* [ ] After the next `VACUUM` of the view
* [ ] When the row is older than a minute
* [x] After the next `REFRESH MATERIALIZED VIEW`

> **Explanation:** A materialized view is a stored answer, 8 pages instead of 18,000, and PostgreSQL never refreshes it by itself. If a refresh starts every $I$ seconds and takes $D$ seconds, the answer is between $D$ and $I + D$ old. An hourly refresh of 20 minutes shows a shop that is 20 to 80 minutes old.

#### Q. What does `REFRESH MATERIALIZED VIEW CONCURRENTLY` need in PostgreSQL, and what does it bring?

* [ ] A second server, and readers are sent to it meanwhile
* [ ] A primary key on the tables, and only new rows are read
* [x] A unique index on the view, and readers need not wait
* [ ] A trigger on the tables, and the view is always up to date

> **Explanation:** It calculates the whole answer as the plain form does, but then compares old and new rows by the index and writes only the differences. After one new order that was 1 row instead of 391,708. The plain form locks the view even for reading until it is done.

#### Q. A shop stores the number of different customers for each day. How do you get the number of different customers of December from it?

* [ ] By adding up the 31 numbers
* [ ] By taking the largest of the 31 numbers
* [ ] By multiplying the mean by 31
* [x] Not at all, the orders have to be read

> **Explanation:** Whoever came on two days is counted twice in the sum. Sums and counts of orders can be added up, different customers, medians and percentiles cannot. For an average store the sum and the count, because the mean of 31 daily means is not the mean of the month.

#### Q. A program loads order 101 with SQLAlchemy and then writes `print(order.customer.name)`. What happens at the dot before `name`, if nothing was said about loading?

* [x] The mapper sends a second query for the customer
* [ ] The mapper reads the name that came with the order
* [ ] The mapper raises an error, since only the order was loaded
* [ ] The mapper loads the customers of all orders in advance

> **Explanation:** This is lazy loading: `order.customer` is a promise that is kept when somebody touches it. For one order nobody notices. A page with the 20 newest orders, their customers and books sent 65 statements in this way. `selectinload` and `joinedload` say in advance what will be needed.

#### Q. A page loads a customer with all their orders and all their reviews. A mapper is told to join both lists into one statement. The customer has 4,493 orders and 440 reviews. How many rows does the database send?

* [ ] 440
* [ ] 4,493
* [ ] 4,933
* [x] 1,976,920

> **Explanation:** The join combines each order with each review, $4493 \cdot 440$ rows, and the mapper throws nearly all of them away. In the test data, with two orders and one review each, nobody sees it. Join a single thing such as the customer of an order, and load each list with a statement of its own.

#### Q. A form in the office loads a book with a stock of 359 and changes the title. Meanwhile Bob buys a copy. Then the office saves with `book.save()` in Django. What is the stock afterwards?

* [ ] 358, only the title is written
* [x] 359, all columns are written
* [ ] 358, Django notices the change
* [ ] 360, both changes are added

> **Explanation:** By default Django writes every column with the value that the object holds, and the stock was read before Bob came. `save(update_fields=["title"])` names what is meant. SQLAlchemy and Rails write only changed columns, Hibernate writes all unless told otherwise. If two people change the same column, a version number is needed in every tool.

#### Q. Alice and Bob buy the same book at the same time, each in a session of their own. What do these lines of SQLAlchemy do with a stock of 8?

```python
book = session.get(Product, 20)
book.stock -= 1
session.commit()
```

* [ ] Each session sends `SET stock = stock - 1`, and 6 are left
* [ ] The second session gets an error, and 7 are left
* [ ] The second session waits and then reads 7, and 6 are left
* [x] Each session sends `SET stock = 7`, and 7 are left

> **Explanation:** The subtraction happens in Python, with the 8 that was loaded before, so one of the two sales is missing. `book.stock = Product.stock - 1` lets the database calculate. `session.get(Product, 20, with_for_update=True)` locks the row while reading, and a version column makes the second commit fail.

#### Q. A program has loaded book 20 with SQLAlchemy into the variable `book`, with a stock of 8. Another program sets the stock to 1. In the same session the first one now runs `select(Product).where(Product.stock == 1)`. What does it get?

* [ ] Nothing, for this session the stock is still 8
* [ ] Book 20 with a stock of 1
* [x] Book 20 with a stock of 8
* [ ] An error, the object is out of date

> **Explanation:** The database finds the row, but the session has number 20 on its list already and keeps its object, so as not to overwrite changes that the program may have made. `session.refresh(book)` fetches the row again. The best remedy is a short life: one session for one request.

#### Q. The attribute `phone` of the class `Customer` is renamed to `mobile`, and Alembic writes the migration by itself. What does the generated step do with the telephone numbers?

* [ ] It renames the column and keeps them
* [ ] It copies them into a new column
* [ ] It stops and asks what is meant
* [x] It drops the column, and they are gone

> **Explanation:** The tool compares two states and sees that one column has disappeared and another has appeared. That it is the same thing was only in somebody's head. `downgrade` brings back an empty column. Read every generated step before it runs, and write `op.alter_column(..., new_column_name="mobile")` here.

#### Q. A migration adds a column and then creates a unique index, which fails because of a duplicate. In which state is the table afterwards?

* [ ] In PostgreSQL and in MySQL without the column
* [ ] In PostgreSQL and in MySQL with the column
* [x] In PostgreSQL without the column, in MySQL with it
* [ ] In PostgreSQL with the column, in MySQL without it

> **Explanation:** PostgreSQL runs the step in one transaction and undoes all of it. In MySQL each change of a table commits by itself, so the second attempt fails at another place, because the column exists already. For MySQL put one statement into each step. The same holds for `CREATE INDEX CONCURRENTLY` in PostgreSQL.
