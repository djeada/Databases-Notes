# Pagination, Large Result Sets, and Data Transfer

The bookshop's staff have a page with all orders, newest first, 50 on each screen. The first screen appears at once. Somebody who has clicked on "older" for a while waits longer each time. And on a busy afternoon a colleague insists that she has seen the same two orders at the bottom of one screen and again at the top of the next.

Slowness and repetition have the same cause. The page is defined by a *position*, "rows 51 to 100", and in a table that changes, a position is expensive to find and does not stay where it was. This note shows what a position costs, how to continue from the last row instead, and what to do when somebody really wants all million orders.

## Counting to the page

The examples use a shop with 1,000,000 orders. An index holds them in the order in which the page shows them, and the obvious query for a page is this:

<!-- run: postgres big varies: /actual time=\S+/ /Time: \S+ ms/ /shared hit=\S+( read=\S+)?/ -->
```sql
SET max_parallel_workers_per_gather = 0;  -- only to keep the plans short
CREATE INDEX orders_newest ON orders (order_date DESC, order_id DESC);

EXPLAIN ANALYZE
SELECT order_id, customer_id, order_date FROM orders
ORDER BY order_date DESC, order_id DESC LIMIT 50 OFFSET 500000;
```
```text
SET
CREATE INDEX
                                                                   QUERY PLAN
------------------------------------------------------------------------------------------------------------------------------------------------
 Limit  (cost=20372.77..20374.81 rows=50 width=12) (actual time=74.234..74.249 rows=50.00 loops=1)
   Buffers: shared hit=3186 read=1369
   ->  Index Scan using orders_newest on orders  (cost=0.42..40745.11 rows=1000000 width=12) (actual time=0.030..62.099 rows=500050.00 loops=1)
         Index Searches: 1
         Buffers: shared hit=3186 read=1369
 Planning:
   Buffers: shared hit=95 read=3
 Planning Time: 0.346 ms
 Execution Time: 74.272 ms
(9 rows)
```

This is page 10,001. The index delivers 500,050 rows, and `Limit` throws away the first half million of them. `OFFSET` cannot jump. An index is sorted by date and number, but no entry knows at which position it stands, so the database has to count.

For page $p$ with $k$ rows on each, it reads $p\cdot k$ rows. That is harmless on page 3. It becomes a real problem when a program uses the same method to fetch everything. With $N$ orders and $N/k$ pages, the sum over all pages is

$$
k\left(1+2+\dots+\frac{N}{k}\right)\approx\frac{N^2}{2k} .
$$

An export of the 1,000,000 orders in pages of 1,000 reads 500 million rows, 500 times each row on average. With twice as many orders it is four times the work.

If there is no matching index, each page is worse, because then the whole table is read and sorted for every click. And without `ORDER BY` there are no pages at all. SQL promises no order then, and the same row may come on two pages or on none.

## The ground moves

Now to the repeated orders. `A` is the colleague who turns the pages, five orders at a time to keep it short. `B` is the shop, which goes on selling.

```text
A> SELECT order_id, order_date FROM orders ORDER BY order_date DESC, order_id DESC LIMIT 5;
 order_id | order_date
----------+------------
  1000000 | 2025-12-31
   999999 | 2025-12-31
   999998 | 2025-12-31
   999997 | 2025-12-31
   999996 | 2025-12-31
(5 rows)
B> INSERT INTO orders VALUES (1000001, 1, '2025-12-31', 'open'), (1000002, 2, '2025-12-31', 'open');
INSERT 0 2
A> SELECT order_id, order_date FROM orders ORDER BY order_date DESC, order_id DESC LIMIT 5 OFFSET 5;
 order_id | order_date
----------+------------
   999997 | 2025-12-31
   999996 | 2025-12-31
   999995 | 2025-12-31
   999994 | 2025-12-31
   999993 | 2025-12-31
(5 rows)
```

Orders 999997 and 999996 come a second time. Two new orders at the top have pushed everything down by two places, and the window "6 to 10" now begins two orders earlier. If two orders had been deleted instead, everything would have moved up, and two orders would never have been shown. In a list on a screen that is a nuisance. In a program that sends an invoice for every row it is a mistake with consequences.

![The list before and after two new orders arrive. Page 2 is defined as positions 6 to 10, and after the insert two orders of page 1 stand there](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/08_database_performance/09_pagination_and_large_result_sets_shift.svg)

## Going on from the last row

A reader who puts a book down does not remember "I have read 214 pages of paper". A bookmark lies between two particular pages. The same idea is called **keyset pagination**: remember the last row that was shown, and ask for the rows after it. The last order on the page before was number 500001 of 9 October 2024:

```sql
EXPLAIN ANALYZE
SELECT order_id, customer_id, order_date FROM orders
WHERE (order_date, order_id) < ('2024-10-09', 500001)
ORDER BY order_date DESC, order_id DESC LIMIT 50;
```
```text
                                                                QUERY PLAN
------------------------------------------------------------------------------------------------------------------------------------------
 Limit  (cost=0.42..3.15 rows=50 width=12) (actual time=0.080..0.091 rows=50.00 loops=1)
   Buffers: shared hit=3 read=1
   ->  Index Scan using orders_newest on orders  (cost=0.42..27184.95 rows=499094 width=12) (actual time=0.076..0.084 rows=50.00 loops=1)
         Index Cond: (ROW(order_date, order_id) < ROW('2024-10-09'::date, 500001))
         Index Searches: 1
         Buffers: shared hit=3 read=1
 Planning Time: 0.158 ms
 Execution Time: 0.171 ms
(8 rows)
```

The condition compares two columns at once, as one compares words in a dictionary: first the date, and the number only if the dates are equal. The index is a tree that is sorted in just this way, so the database goes down to the bookmark in three steps and reads 50 rows from there. How deep the page lies no longer matters:

```console
$ python -m page_cost
            by position          by key
  page     rows   blocks    rows   blocks
     2      100        5      50        5
    10      500        8      50        4
   100     5000       49      50        4
  1000    50000      459      50        5
 10000   500000     4555      50        6
 20000  1000000     9105      50        4
```

![Rows read against the page number: by position the number grows in proportion and reaches a million on page 20,000, from the last row it stays at 50](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/08_database_performance/09_pagination_and_large_result_sets_rows.svg)

New orders at the top do not disturb this method, because the bookmark is a value and not a position. The program ([`page_cost.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/08_database_performance/page_cost.py)) prints blocks of 8 kB as well, since they are what has to be brought into memory.

The bookmark has to be unique. There are about a thousand orders on each day. If we sorted only by date and asked for `order_date < '2024-10-09'`, the rest of that day would be lost, and with `<=` the next page would begin again at the first order of the day. So always add a unique column at the end, usually the primary key, to the `ORDER BY`, to the bookmark and to the index.

## The condition is a trap

The comparison of two columns can also be written out, and many tutorials do so: an earlier date, or the same date and a smaller number. Logically it is the same. Watch what PostgreSQL makes of it:

```sql
EXPLAIN ANALYZE
SELECT order_id, customer_id, order_date FROM orders
WHERE order_date < '2024-10-09' OR (order_date = '2024-10-09' AND order_id < 500001)
ORDER BY order_date DESC, order_id DESC LIMIT 50;
```
```text
                                                                 QUERY PLAN
--------------------------------------------------------------------------------------------------------------------------------------------
 Limit  (cost=0.42..5.26 rows=50 width=12) (actual time=46.905..46.915 rows=50.00 loops=1)
   Buffers: shared hit=4555
   ->  Index Scan using orders_newest on orders  (cost=0.42..48245.11 rows=499305 width=12) (actual time=46.902..46.909 rows=50.00 loops=1)
         Filter: ((order_date < '2024-10-09'::date) OR ((order_date = '2024-10-09'::date) AND (order_id < 500001)))
         Rows Removed by Filter: 500002
         Index Searches: 1
         Buffers: shared hit=4555
 Planning Time: 0.115 ms
 Execution Time: 46.934 ms
(9 rows)
```

The line `Index Cond` is gone, and in its place stands a `Filter` that has removed 500,002 rows. The database starts at the newest order and walks to the bookmark. The page comes out right, and the whole advantage is lost, without an error or a warning.

It would be convenient to conclude that one should always write the short form. MySQL thinks otherwise. Here it has 50,000 orders and the same index, and the bookmark lies in the middle:

<!-- run: mysql varies: /\(cost=\S+ rows=\d+\)/ /actual time=\S+/ -->
```console
$ mysql -u root -Nr shop -e "EXPLAIN ANALYZE SELECT order_id FROM orders
> WHERE (order_date, order_id) < ('2025-06-11', 26000)
> ORDER BY order_date DESC, order_id DESC LIMIT 50"
-> Limit: 50 row(s)  (cost=0.0461 rows=50) (actual time=4.71..4.72 rows=50 loops=1)
    -> Filter: ((orders.order_date,orders.order_id) < ('2025-06-11',26000))  (cost=0.0461 rows=50) (actual time=4.71..4.72 rows=50 loops=1)
        -> Covering index scan on orders using orders_newest  (cost=0.0461 rows=50) (actual time=0.0201..3.28 rows=25050 loops=1)
$ mysql -u root -Nr shop -e "EXPLAIN ANALYZE SELECT order_id FROM orders
> WHERE order_date < '2025-06-11' OR (order_date = '2025-06-11' AND order_id < 26000)
> ORDER BY order_date DESC, order_id DESC LIMIT 50"
-> Limit: 50 row(s)  (cost=4937 rows=50) (actual time=0.211..0.22 rows=50 loops=1)
    -> Filter: ((orders.order_date < DATE'2025-06-11') or ((orders.order_date = DATE'2025-06-11') and (orders.order_id < 26000)))  (cost=4937 rows=24520) (actual time=0.21..0.217 rows=50 loops=1)
        -> Covering index range scan on orders using orders_newest over (order_date = '2025-06-11' AND 26000 < order_id) OR ('2025-06-11' < order_date)  (cost=4937 rows=24520) (actual time=0.208..0.212 rows=50 loops=1)
```

It is exactly the other way round. The short form is an `index scan` from the beginning that reads 25,050 rows, and the long form is a `range scan` that reads 50. SQLite searches with the index in both cases. If one query has to run on several databases, add a simple condition that all of them understand, and let the rest be a filter for the few orders of that one day:

<!-- run: postgres big varies: /actual time=\S+/ /Time: \S+ ms/ /shared hit=\S+( read=\S+)?/ -->
```sql
EXPLAIN ANALYZE
SELECT order_id, customer_id, order_date FROM orders
WHERE order_date <= '2024-10-09'
  AND (order_date < '2024-10-09' OR order_id < 500001)
ORDER BY order_date DESC, order_id DESC LIMIT 50;
```
```text
                                                                QUERY PLAN
------------------------------------------------------------------------------------------------------------------------------------------
 Limit  (cost=0.42..4.39 rows=50 width=12) (actual time=0.061..0.069 rows=50.00 loops=1)
   Buffers: shared hit=9
   ->  Index Scan using orders_newest on orders  (cost=0.42..29710.19 rows=374726 width=12) (actual time=0.060..0.065 rows=50.00 loops=1)
         Index Cond: (order_date <= '2024-10-09'::date)
         Filter: ((order_date < '2024-10-09'::date) OR (order_id < 500001))
         Rows Removed by Filter: 485
         Index Searches: 1
         Buffers: shared hit=9
 Planning:
   Buffers: shared hit=14
 Planning Time: 0.149 ms
 Execution Time: 0.078 ms
(12 rows)
```

In any case look at the plan with a bookmark from the middle of the table. On page 2 all forms are fast.

The long form is also needed if the columns run in different directions, for example the highest price first and among equal prices the title from A to Z. The short comparison knows only one direction for all columns. Columns that may be `NULL` are best kept out of the bookmark, because a comparison with `NULL` is never true, and the list would end there.

## What the reader has to give up

A bookmark leads to the next page, but not to page 317. For going back, turn everything round: ask for the rows *greater* than the first one on the screen, sort ascending, and reverse the 50 rows in the program. The first and the last page are easy too, since the last one is the first in the opposite order. Only the leap into the middle is missing. Ask yourself who needs it. People who look for an order from October want a field for the date, and that is again a bookmark.

The other loss is the line "page 1 of 20,000", which many screens show. It has nothing to do with the method of paging, but it is often the more expensive half of the screen:

```sql
EXPLAIN ANALYZE SELECT count(*) FROM orders WHERE status = 'completed';
```
```text
                                                       QUERY PLAN
------------------------------------------------------------------------------------------------------------------------
 Aggregate  (cost=21272.42..21272.43 rows=1 width=8) (actual time=106.205..106.206 rows=1.00 loops=1)
   Buffers: shared hit=6050 read=334
   ->  Seq Scan on orders  (cost=0.00..18884.00 rows=955369 width=0) (actual time=0.020..72.992 rows=955369.00 loops=1)
         Filter: ((status)::text = 'completed'::text)
         Rows Removed by Filter: 44633
         Buffers: shared hit=6050 read=334
 Planning:
   Buffers: shared hit=11 read=3
 Planning Time: 0.137 ms
 Execution Time: 106.224 ms
(10 rows)
```

PostgreSQL has to look at every order to count them, for every click, while the page itself needs a tenth of a millisecond. Usually the screen only has to know whether there is a next page. Then fetch 51 rows and show 50: if the 51st exists, the button "older" appears. If a number has to be there, an approximate one from the statistics costs nothing:

```sql
SELECT reltuples::bigint AS about FROM pg_class WHERE relname = 'orders';
```
```text
  about
---------
 1000000
(1 row)
```

And there is nothing wrong with `OFFSET` for a list of 200 products that hardly change. Limit the depth and the size of a page, so that nobody can ask for `?page=20000&size=1000000`, and keep it. Keyset pagination is worth the effort if the list is long, if it grows while people read it, or if a program goes through all of it.

One disturbance remains with a bookmark. If the value by which the list is sorted changes, the row moves. In a list by price, a book whose price changes while the customer turns the pages can appear twice or not at all. Sort by something that does not change, such as the date of the order, if every row counts.

## The bookmark in an API

A web service hands the bookmark to the client and gets it back with the next request. It is best given as a text that nobody is meant to understand, so that you can change its content later. Whatever comes back has to be checked like any other input:

<!-- run: postgres big -->
```python
import base64, datetime, json, os
import psycopg

db = psycopg.connect(os.environ["DATABASE_URL"], autocommit=True)

def orders_page(bookmark=None, size=3):
    query, values = "SELECT order_date, order_id, customer_id FROM orders ", []
    if bookmark:
        date, number = json.loads(base64.urlsafe_b64decode(bookmark))
        values = [datetime.date.fromisoformat(date), int(number)]  # an error here is the client's fault
        query += "WHERE (order_date, order_id) < (%s, %s) "
    query += "ORDER BY order_date DESC, order_id DESC LIMIT %s"
    rows = db.execute(query, [*values, size + 1]).fetchall()
    more = len(rows) > size
    rows = rows[:size]
    key = json.dumps([rows[-1][0].isoformat(), rows[-1][1]]) if more else None
    return rows, key and base64.urlsafe_b64encode(key.encode()).decode()

rows, bookmark = orders_page()
print(*rows, bookmark, sep="\n")
rows, bookmark = orders_page(bookmark)
print(*rows, sep="\n")
```
```text
(datetime.date(2025, 12, 31), 1000002, 2)
(datetime.date(2025, 12, 31), 1000001, 1)
(datetime.date(2025, 12, 31), 1000000, 43533)
WyIyMDI1LTEyLTMxIiwgMTAwMDAwMF0=
(datetime.date(2025, 12, 31), 999999, 30707)
(datetime.date(2025, 12, 31), 999998, 2407)
(datetime.date(2025, 12, 31), 999997, 31244)
```

The values go into the query as parameters and never as part of its text. The bookmark is only encoded and not secret: everybody can read the number of the last order in it. If that matters, encrypt it or keep it on the server.

## When somebody wants everything

The accountant needs all orders in a file. Pages are the wrong tool here, a program can read one long answer. The question is where the million rows wait in the meantime. The program [`export_orders.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/08_database_performance/export_orders.py) reads them in four ways and measures how much its memory grows:

<!-- run: postgres big varies: number -->
```console
$ python -m export_orders
method                rows   first after   all after   memory
fetchall           1000002      0.713 s       0.8 s   345 MB
loop               1000002      0.336 s       0.8 s   108 MB
server_side_cursor 1000002      0.002 s       0.8 s     1 MB
copy               1000002      0.001 s       0.8 s     0 MB
```

`fetchall` turns the whole answer into a million Python objects before the first one can be used. The surprise is the second line. The loop `for row in db.execute(...)` looks as if it read one row after the other, but the driver has already received the complete answer when `execute` returns, and only the objects are created bit by bit. With ten times as many orders this program needs a gigabyte.

A **server-side cursor** leaves the answer in the database and fetches it in portions, here 1,000 rows each. In `psycopg` a cursor gets this behavior through a name. In Java it needs `setFetchSize` and a connection [without autocommit](https://jdbc.postgresql.org/documentation/query/), otherwise the driver collects everything as well. `COPY` is PostgreSQL's own way to send a table as text, line by line, and the simplest for a file. All four take about the same total time, because the database does the same work and the same number of bytes travels. What makes an export shorter is to send less, so select only the columns that you need.

Both a cursor and `COPY` read one consistent state, the one at the beginning, however long it takes. For this the transaction stays open, and in PostgreSQL a transaction that is open for hours keeps the [vacuum](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/12_write_performance_vacuum_and_bloat.md) from cleaning up, in the whole database. For a very long export use a copy of the database, or go through the table in portions with a bookmark, one short transaction for each. Such an export can also be continued after an interruption. But every portion then shows the state of its own moment, and an order that was changed in between may not fit the others.

## Questions

<details>
<summary>1. Why does an index not help <code>OFFSET</code> to jump, although it finds a value among a million in three steps?</summary>

The tree is sorted by values, and each inner page says which *values* lie below it, but not how many. To know which entry is number 500,000, one would have to store in every inner page how many entries each branch contains, and then each insert would have to change the pages up to the root. That would make the root a place where all writers wait for each other.

</details>

<details>
<summary>2. A nightly job goes through all orders in pages of 1,000 with <code>OFFSET</code> and needs 10 minutes. The table grows to three times its size. How long does it take, and what do larger pages change?</summary>

The work is $N^2/2k$, so nine times as much, 90 minutes. Pages of 10,000 divide it by ten. That may be enough for a while, but the square remains. With a bookmark the work is $N$ and becomes three times as much, whatever the size of the page.

</details>

<details>
<summary>3. A job deletes all orders with a certain mark, 1,000 at a time: it reads a page with <code>LIMIT 1000 OFFSET n</code>, deletes these rows, and goes on with <code>n + 1000</code>. What goes wrong?</summary>

It deletes only every other thousand. After the first page has been deleted, the rows 1,001 to 2,000 have become the rows 1 to 1,000, and the job skips them. It has to read the first page again and again without `OFFSET` until nothing is left, or continue from a bookmark.

</details>

<details>
<summary>4. The staff page gets a filter for one customer. Is the index on date and number still the right one?</summary>

It works, but the database walks through the newest orders of all customers and picks out the few that match. For a customer who last ordered two years ago it reads hundreds of thousands of entries before the first page is full. The index should begin with what is fixed and go on with the order of the list: `(customer_id, order_date DESC, order_id DESC)`.

</details>
