# Connection Pooling, Batching, Round Trips, and N+1 Queries

The bookshop has a page with the 100 newest orders and the names of the customers. On the developer's computer it appears at once. In production, where the database stands in another city, it takes more than a second. The database is not to blame: its own books say that it has worked for this page for less than 5 ms.

The rest is waiting. A query has to travel to the database and its answer has to travel back, and the program stands still in the meantime. This note counts these journeys and reduces them. Then it looks at the thing on which they travel, the connection: why programs keep a stock of them, and why a small stock usually sells more books than a large one.

## A hundred and one journeys

The page was written in the most natural way. Fetch the orders, then go through them and fetch the name of each customer. This is one query for the list and one more for each of its $N$ rows, and the pattern is called **N+1**. Nobody writes it on purpose. It hides in a helper function `customer_name(id)`, or in an object-relational mapper that fetches `order.customer` when it is first used.

A **round trip** is one message to the database and the answer to it. If it takes the time $r$, and all the queries together keep the database busy for the time $w$, the page needs

$$
T=n\cdot r+w
$$

for $n$ round trips. Between two computers in one building $r$ is well below a millisecond, between two cities 10 ms are normal. Then $n=101$ gives more than a second, however fast the queries are.

The program [`round_trips.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/08_database_performance/round_trips.py) fetches the page in three ways. To have a network on one computer, it sends everything through a [small relay](https://github.com/djeada/Databases-Notes/blob/main/examples/08_database_performance/slow_network.py) that holds each message back for half a round trip, and counts.

<!-- run: postgres big varies: number -->
```console
$ python -m round_trips
              round trips   same computer   1 ms away   10 ms away
one_by_one            101          7.7 ms    131.0 ms    1056.4 ms
two_queries             2          0.6 ms      3.0 ms      21.4 ms
join                    1          0.5 ms      1.7 ms      11.1 ms
```

On the same computer `one_by_one` needs 8 ms, and nobody would find fault with it. At a distance of 10 ms it needs a second. The other two ways do not mind the distance much.

![Time for the page against the round-trip time: 101 queries grow to a second at 10 ms, two queries and one query stay near the bottom](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/08_database_performance/08_connection_pooling_batching_and_n_plus_one_trips.svg)

`join` is one query, and the database puts names and orders together. `two_queries` fetches the orders, collects the customers' numbers, and asks for all names at once with `WHERE customer_id = ANY(...)`. It is only one journey more, and it can be the better choice. Suppose that the page also shows the lines of each order. A join would repeat the customer's name and the date in every line, and with a second list, such as the parcels of each order, it would combine every line with every parcel. A query per table avoids that. Mappers offer both ways under names like "joined" and "select in" loading, which are compared in the note on [relationship loading](https://github.com/djeada/Databases-Notes/blob/main/notes/14_orm/04_relationship_loading_and_query_performance.md).

You find an N+1 not in the list of slow queries, since every single one is fast, but by counting. Let the application write the number of statements into the log for each page. A number that grows with the length of the list is the sign. In `pg_stat_statements` it appears as a tiny query with an enormous number of calls.

## Writing in batches

The same arithmetic holds for writing. The shop notes which books the customers have looked at, and a job stores 5,000 such rows. Let us put $b$ rows into each `INSERT`, over a network with a round trip of 1 ms. We expect

$$
T=\frac{N}{b}\cdot r+N\cdot c
$$

with a fixed cost $c$ for each row. The first part shrinks with larger batches and the second does not.

```console
$ python -m batch_size
rows                   round trips   seconds
1 per statement               5000     6.426
10 per statement               500     0.647
100 per statement               50     0.126
1000 per statement               5     0.081
5000 per statement               1     0.086
executemany                      5     0.308
COPY                             2     0.008
```

![Time for 5,000 rows against the rows in one statement: it falls in proportion to the batch size up to about 100 rows and then flattens, with COPY far below](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/08_database_performance/08_connection_pooling_batching_and_n_plus_one_batches.svg)

From one row to 100 the time falls almost in proportion, from 6.5 s to an eighth of a second. From there on the journeys hardly count any more, and larger batches bring little. The largest one is even a little slower than the one before. There is also a hard limit, because PostgreSQL's protocol numbers the parameters of a statement with 16 bits:

```python
import os, psycopg

db = psycopg.connect(os.environ["DATABASE_URL"], autocommit=True)
db.execute("CREATE TEMP TABLE views (view_id INTEGER, customer_id INTEGER, product_id INTEGER, seconds INTEGER)")
places = ", ".join(["(%s, %s, %s, %s)"] * 20_000)
try:
    db.execute(f"INSERT INTO views VALUES {places}", [0] * 80_000)
except psycopg.OperationalError as error:
    print(error)
```
```text
sending query and params failed: number of parameters must be between 0 and 65535
```

So a few hundred to a thousand rows per statement are a good size. Two lines of the table deserve a remark. `executemany` in `psycopg` sends all statements one behind the other without waiting for each answer, a so-called pipeline, and gets by with a handful of round trips. In its predecessor `psycopg2` it is an [ordinary loop](https://www.psycopg.org/docs/cursor.html#cursor.executemany), so count before you trust it. And `COPY`, PostgreSQL's way to load data, beats everything else by a factor of ten, because it is a single statement that receives rows and does not have to be told each time what to do. For big loads other databases have something similar, such as `LOAD DATA` in MySQL.

All this happened in *one* transaction. If every row is committed by itself, each time the program waits not only for the network but also until the log has reached the [disk](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/05_durability.md). One transaction for a whole import has other disadvantages when there are millions of rows: a mistake at the end undoes everything, and locks are held for a long time. Commit every few thousand rows, and remember how far you have come.

Lists of values that grow with the data, `ANY(...)` or `IN (...)` with 50,000 numbers, are a batch as well, and they become awkward in the same way. Send them in portions, or load them into a temporary table and join it.

## The price of a connection

Before the first query can travel, the connection has to be opened. PostgreSQL starts a new process for each one, checks who is there, and loads what it needs to know about the tables. Let us do it for every query, and then only once:

```python
import time
from slow_network import slow_network

with slow_network(0.001) as line:
    start = time.perf_counter()
    for _ in range(100):
        with psycopg.connect(line.url, autocommit=True) as short_lived:
            short_lived.execute("SELECT stock FROM products WHERE product_id = 20").fetchone()
    print(f"a new connection each time: {10 * (time.perf_counter() - start):.1f} ms per query")

    with psycopg.connect(line.url, autocommit=True) as kept:
        start = time.perf_counter()
        for _ in range(100):
            kept.execute("SELECT stock FROM products WHERE product_id = 20").fetchone()
        print(f"always the same one:        {10 * (time.perf_counter() - start):.1f} ms per query")
```
```text
a new connection each time: 4.7 ms per query
always the same one:        1.3 ms per query
```

This is still the cheap case, without a password and without encryption, which add several round trips of their own. A web server that opens a connection for each request pays this price thousands of times.

So programs keep connections open and lend them out. This is a **connection pool**, and its heart fits into a few lines:

```python
import contextlib, queue

class Pool:
    def __init__(self, size):
        self.free = queue.LifoQueue()
        for _ in range(size):
            self.free.put(psycopg.connect(os.environ["DATABASE_URL"]))

    @contextlib.contextmanager
    def connection(self, patience=0.5):
        db = self.free.get(timeout=patience)     # waits if all connections are lent out
        try:
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            self.free.put(db)

pool = Pool(2)
with pool.connection(), pool.connection():
    try:
        with pool.connection() as third:
            pass
    except queue.Empty:
        print("no connection within half a second")
```
```text
no connection within half a second
```

Real pools add checks for broken connections and much else, but two things are visible here. A pool is a *queue*. If all connections are out, the next request waits, and this time appears in no statistic of the database. Measure it in the application, or you will look for a slow query that does not exist. And the waiting must have an end. A request that gets no connection within half a second should fail and say so, because the user has long pressed the button again.

## How many connections?

There is a law for this, and it needs no assumptions about randomness. If $\lambda$ requests arrive per second and each keeps a connection for the time $W$, then on average

$$
L=\lambda\cdot W
$$

connections are in use. This is **Little's law**. Take the shop on its busiest day in December 2025, with 2,067 orders. Suppose that 100 pages are viewed for each order and that half of the day's traffic falls into four evening hours. That gives

$$
\lambda=\frac{2067\cdot 100/2}{4\cdot 3600}\approx 7
$$

pages per second. If a page keeps its connection for 20 ms, $L=7\cdot 0.02=0.14$. *One* connection would be idle most of the time. On the day of a famous new release with 200 pages per second it would be four. Since requests come in bunches, one takes more than the average, perhaps ten. A pool of 100 has nothing to do with this shop.

$W$ is the time from borrowing to giving back, not the time of the queries. If the program borrows a connection at the beginning of a request, then asks the payment provider, which takes 2 s, and gives it back at the end, the four connections become 400. So borrow late, give back early, and never wait for something else in between.

## Why more is less

One could think that a large pool does no harm. The program [`pool_size.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/08_database_performance/pool_size.py) sells books through more and more connections, each of which starts the next sale as soon as the last is done. The database and the test program share four processor cores, and a few bestsellers are wanted far more often than the rest, as in life.

```console
$ python -m pool_size
connections   sales per second   time of a sale   waiting for a lock
          1              2,061           0.5 ms                    0
          2              3,979           0.5 ms                    0
          4              5,939           0.7 ms                    0
          8              6,517           1.2 ms                    2
         16              5,229           3.1 ms                    9
         32              4,484           7.1 ms                   21
         64              3,620          17.7 ms                   36
         90              3,351          26.9 ms                   46
```

![Sales per second and time of a sale against the number of connections: the sales have their maximum at about 8 connections and fall to half at 90, while the time of a sale rises from half a millisecond to more than 20](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/08_database_performance/08_connection_pooling_batching_and_n_plus_one_pool.svg)

Up to eight connections the shop sells more and more. Then all cores are busy, and further connections cannot work, they can only be in the way. The last column shows how: with 90 connections about half of them wait for the lock on a bestseller at any moment. The others take turns on four cores, so the one who holds the lock often has to wait for a core, and all who wait for him wait with him. The sales fall by half.

Compare the two ways to serve 90 customers who want to buy at the same moment. With 90 connections a sale takes as long as the last line says. With eight connections 82 customers have to wait for a connection, and still they are served in half the time on average. Little's law gives the time including the queue, $W=L/\lambda$, 90 divided by the sales per second in the line for eight connections. It is about 14 ms. The queue has to be somewhere, and in front of the database it costs nothing, while inside it everybody pays.

A [rule of thumb](https://github.com/brettwooldridge/HikariCP/wiki/About-Pool-Sizing) that goes back to the PostgreSQL project says: twice the number of cores of the database server, plus the number of its disks. Take it as the place where to begin measuring. If your transactions often wait for a disk, more connections help, and if they hold locks on popular rows, fewer do.

The limit holds for the database and not for each program. Twenty web servers with a pool of 50 each are 1,000 connections, and the crowd of the last line. PostgreSQL refuses new ones after `max_connections`, 100 by default, and raising that number does not give the server more cores. If many programs need few connections each, put a pooler such as [PgBouncer](https://www.pgbouncer.org/features.html) between them and the database. In its *transaction* mode a connection is lent for a single transaction only, so that hundreds of clients share a few.

## What the last guest left behind

A connection remembers things. Whoever borrows it next inherits them:

```python
with pool.connection() as db:
    db.execute("SET statement_timeout = '50ms'")          # for one special query

with pool.connection() as db:                             # another request, an hour later
    try:
        db.execute("SELECT count(*) FROM order_items AS a JOIN order_items AS b USING (product_id)")
    except psycopg.errors.QueryCanceled as error:
        print(error)
```
```text
canceling statement due to statement timeout
```

The same goes for the time zone, the role, temporary tables and advisory locks. Write `SET LOCAL`, which ends with the transaction, or let the pool clean up with `DISCARD ALL`. PgBouncer's transaction mode does not support `SET` at all, because the next transaction may run on another connection.

The worst thing left behind is an open transaction. A program that returns a connection without `COMMIT` or `ROLLBACK` leaves its locks with it, and other customers wait for somebody who has gone home. That is why the pool above ends the transaction in every case, also after an error.

## Questions

<details>
<summary>1. A page needs 40 queries, of which 30 depend on nothing but the customer's number. The database is 5 ms away. What can be won, and how?</summary>

The journeys alone take $40\cdot 5=200$ ms. The 30 independent queries can go together, as one query with several parts, as a function in the database, or as a pipeline that sends them without waiting for the answers. Then 11 round trips are left, 55 ms. Sending them at the same time over 30 connections would also save the waiting, but one page would then occupy 30 connections, and the pool would have to be thirty times as large.

</details>

<details>
<summary>2. After moving to a server with twice as many cores a team doubles all pools. The sales hardly change. Name a reason that has nothing to do with the cores.</summary>

The bestseller. All sales of one book need the same row, and they pass one after the other, whatever the number of cores. If one sale holds the lock for 0.2 ms, 5,000 copies per second is the end. More connections only make the queue in front of this row longer.

</details>

<details>
<summary>3. The database reports an average query time of 1 ms, and the web pages need 900 ms. The pool has 5 connections. Which two numbers do you ask for first?</summary>

The number of queries per page and the time that a request waits for a connection. 300 queries over a network of 3 ms explain the 900 ms without any fault of the database. So does a queue in front of the pool, for example because a request keeps its connection while it calls another service. The average query time is the same in both cases.

</details>

<details>
<summary>4. An asynchronous web server can handle 5,000 requests at the same time in one process. Does it need a pool?</summary>

More than ever. While one request waits for the database, the process accepts the next one, so nothing slows down the stream of requests any more. Without a limit all 5,000 reach the database at once. The database does not get faster because its client can wait more elegantly.

</details>
