# Indexing Strategies

Advice on indexes usually looks at one query at a time. This query is slow, here is the index that makes it fast. After thirty such pieces of advice the table has thirty indexes, half of them do the same work, and every new row has to be entered into all of them.

A bookshop does not run one query, though. It runs the same dozen questions all day, some of them 20,000 times and some of them once. This note takes such a day and asks which indexes the shop as a whole should have, and at which point the next one costs more than it brings.

## A day in the shop

First we need the list of questions and how often each is asked. In a running system you do not have to guess, since the extension `pg_stat_statements` [counts them](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/01_query_optimization_techniques.md). For our large bookshop with its million orders we assume this day:

| Question | Times a day | Condition and order |
| --- | ---: | --- |
| account page: the newest 20 orders of a customer | 20,000 | `customer_id = ?`, by `order_date` |
| one order with its lines | 30,000 | `order_id = ?` |
| copies sold of a book | 3,000 | `product_id = ?` |
| packing list: the 50 oldest open orders | 2,000 | `status = 'open'`, by `order_date` |
| orders of one day by status | 200 | `order_date = ?` |
| cancellations of this month | 10 | `status = 'cancelled'`, `order_date >= ?` |
| sales of the year by month | 1 | `order_date >= ?`, 40% of all orders |

And about 1,800 new orders come in, each with two lines, and are marked as completed later.

On the other side we put down the indexes that somebody might propose for these questions. There are eight:

| Name | Index |
| --- | --- |
| `customer` | `orders (customer_id)` |
| `customer_date` | `orders (customer_id, order_date)` |
| `day` | `orders (order_date)` |
| `status` | `orders (status)` |
| `status_date` | `orders (status, order_date)` |
| `open_date` | `orders (order_date) WHERE status = 'open'` |
| `product` | `order_items (product_id)` |
| `product_quantity` | `order_items (product_id, quantity)` |

How to arrive at such a list, and in which order the columns should stand, is the subject of other notes: [column order](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/07_composite_indexes_and_column_order.md), and [covering and partial indexes](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/08_covering_partial_and_expression_indexes.md). Here we only choose.

## The best one first

The method is simple. Measure how many pages the whole day reads without any of the candidates. Then try each candidate, keep the one that saves the most, and with this one in place try the rest again. The second round matters, because an index that looked excellent alone may be worthless beside the first.

The program [`choose_indexes.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/08_database_performance/choose_indexes.py) does this. It runs each question with up to ten different values and `EXPLAIN (ANALYZE, BUFFERS)`, takes the average of the pages, and multiplies by the times a day. All eight indexes exist, and to try a combination it drops the others in a transaction that is rolled back afterwards.

<!-- run: postgres big -->
```console
$ python -m choose_indexes reads
pages for one       a day           no index    + customer_date + product_quantity      + status_date        + open_date
account page       20,000              6,370                 17                 17                 17                 17
one order          30,000                  8                  8                  8                  8                  8
sold copies         3,000             11,596             11,596                  8                  8                  8
packing list        2,000              6,370              6,370              6,370                 53                 52
one day               200              6,370              6,370              6,370                 22                 22
cancellations          10              6,370              6,370              6,370                  5                  5
year report             1             17,966             17,966             17,966             14,532             14,532
pages in a day                   176,523,666         49,469,666         14,706,866            736,202            734,202
```

Let us walk through the columns from left to right.

Without any index a day costs 177 million pages, or 1.3 TB. (Most of them come from memory, but somebody has to look at them all the same.) Three quarters of that is the account page, which reads the whole table for twenty orders. The question for a single order is asked even more often and costs next to nothing, since the primary keys already serve it.

![Pages read on a day after each further index, divided by question. The first index removes most of the work, the second and third nearly all of the rest, and the fourth changes nothing that can be seen](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/08_database_performance/02_indexing_strategies_day.svg)

The index on customer and date takes away 72% of the day at once. The one on the product takes most of what remains, and a third one on status and date brings the day to 736,000 pages, a 240th of the beginning.

After that hardly anything happens. `open_date` is the perfect index for the packing list, very small and in the right order. But the packing list has already been answered with 53 pages, and now it takes 52. The other four save fewer than 1,000 pages a day, and there the program stops. `customer`, `status` and `product` are the beginnings of indexes that were chosen before them, and can do nothing that those do not do as well. Even `day` never comes up, although two questions of the list ask for nothing but the date.

## One index for four questions

That is the work of the third index. It serves four different questions, and for two of them it does not seem to fit, because the date stands second:

```sql
CREATE INDEX IF NOT EXISTS status_date ON orders (status, order_date);
EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT status, count(*) FROM orders WHERE order_date = DATE '2025-12-01' GROUP BY status;
```
```text
CREATE INDEX
                                   QUERY PLAN
---------------------------------------------------------------------------------
 GroupAggregate (actual rows=3.00 loops=1)
   Group Key: status
   Buffers: shared hit=14 read=12
   ->  Index Only Scan using status_date on orders (actual rows=2026.00 loops=1)
         Index Cond: (order_date = '2025-12-01'::date)
         Heap Fetches: 0
         Index Searches: 7
         Buffers: shared hit=14 read=12
...
```

There are only three statuses, so the server jumps to the day in the section of each of them, and seven short searches replace a reading of the whole table. PostgreSQL has been able to do so since version 18, and the details are in the note on [column order](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/07_composite_indexes_and_column_order.md). (The dots stand for the pages that the planning took.) On version 17 there is no such search, and `day` would probably have been worth its place. This is a reason to repeat such a calculation after a major upgrade.

## What an index costs

Every index has to be kept up to date. Let the same program write some orders, one by one, with their two lines, and mark them as completed. Before each statement it forces a checkpoint. That is the normal case for a shop in which an order arrives every minute: hardly any two of them change the same page shortly after each other, so each changed page is written once to the log as a whole and once to its place in the file.

```console
$ python -m choose_indexes writes customer_date product_quantity status_date open_date
indexes besides the primary keys   pages visited   pages changed
none                                        17.6             5.0
+ customer_date                             20.1             6.0
+ product_quantity                          26.6             8.0
+ status_date                               38.1            12.0
+ open_date                                 40.1            12.9
```

An order without additional indexes changes five pages: the table and the primary key of the orders, the same two for the lines, and the table once more when the order is completed. The index on the customer adds one page for its new entry, the one on the product two, because the two lines contain two different books.

The third index adds four. It gets its first entry with the order. It contains the status, which changes when the order is completed, so then it gets a second. And that is not all. As long as no indexed column changes, PostgreSQL can put the new version of a row beside the old one and [leave all indexes alone](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/12_write_performance_vacuum_and_bloat.md). With the status in an index this is over, and the primary key and the index on the customer get second entries too. The price of an index can therefore depend on which others are there.

If a thousand orders are loaded in one go, many entries share a page, at least in the indexes in which they are neighbors. That case is measured in the note on [write performance](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/12_write_performance_vacuum_and_bloat.md).

## When does an index pay?

Now both sides are counted in the same unit. If question $q$ is asked $f_q$ times a day and an index lowers its cost from $a_q$ to $b_q$ pages, the index saves

$$
S=\sum_q f_q (a_q-b_q)
$$

pages a day. If $w$ orders are written a day, and the index adds $v$ visited and $c$ changed pages to each, it costs

$$
C=w (v+2c)
$$

pages, where each changed page counts for two more, because it is written twice. For the third index, $f_q$ and the pages stand in the first table. The packing list alone saves $2{,}000\cdot(6{,}370-53)=12.6$ million pages. On the other side

$$
C=1{,}800\cdot(11.5+2\cdot 4.0)=35{,}100 .
$$

The result for all four:

| Index | Saves a day | Costs a day | Saved for each page spent |
| --- | ---: | ---: | ---: |
| `customer_date` | 127,054,000 | 8,100 | 16,000 |
| `product_quantity` | 34,762,800 | 18,900 | 1,800 |
| `status_date` | 13,970,664 | 35,100 | 400 |
| `open_date` | 2,000 | 6,840 | 0.3 |

![Pages saved and pages spent on a day for each further index, on a logarithmic scale. For the first three the savings are hundreds or thousands of times larger, for the fourth the cost is larger](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/08_database_performance/02_indexing_strategies_balance.svg)

The first three are not close calls. The frequencies in our list may be wrong by a factor of ten, and the decision stays the same. This is typical, and it is good news: a rough list is enough. The fourth costs more than it brings. The method therefore says three indexes and stop.

The same formula tells when this will change. An index pays as long as $C<S$, so the number of orders a day must stay below $S/(v+2c)$. For the index on customer and date this limit is

$$
\frac{127{,}054{,}000}{2.5+2\cdot 1.0}\approx 28\ \text{million orders a day.}
$$

For the one on the product it is 3.3 million, for the one on the status 720,000, and for the last one 530. A table that takes in a million measurements a day is a different world from a shop. If the same questions were asked of it, the third index would already be a loss.

## What the count leaves out

The pages are a good measure for the whole of the work, but they do not know who is waiting. A question that is asked once a day may deserve its index if a person sits in front of the screen, and the report of the night does not, even if it reads more. Also, a page read in passing from memory, a page fetched from the disk and a page written to the log are not equally expensive. With margins of a factor of 400 this does not matter. With a factor of two it does, and then you have to [measure the times](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/11_benchmarking_load_testing_and_capacity.md) on your own machine.

Taking the best one first is not guaranteed to find the best set either. What if we take the two specialists, `open_date` and `day`, instead of the versatile `status_date`?

```console
$ python -m choose_indexes reads customer_date product_quantity open_date day
pages for one       a day           no index    + customer_date + product_quantity        + open_date              + day
account page       20,000              6,372                 17                 17                 17                 17
one order          30,000                  8                  8                  8                  8                  8
sold copies         3,000             11,598             11,598                  9                  9                  9
packing list        2,000              6,372              6,372              6,372                 52                 52
one day               200              6,372              6,372              6,372              6,372                 17
cancellations          10              6,372              6,372              6,372              6,372                401
year report             1             17,970             17,970             17,970             17,970             14,519
pages in a day                   176,574,090         49,480,090         14,711,890          2,071,890            737,709
```

It comes out nearly the same, with four indexes instead of three. The cancellations of the month cost more and the orders of a day a little less. In such a case the smaller number wins.

And one question has resisted everything. The sales of the year need 40% of all orders and their lines, and for that [no index is of much use](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/05_indexing.md). Its remedy is not an index but a stored result, for example a [materialized view](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/04_materialized_views.md).

## Which kind of index?

All eight candidates were B-trees, and for the questions of a shop that is normal. A B-tree finds single values, ranges and beginnings of texts, and it delivers its rows in order. The other kinds are for questions that it cannot answer, or for tables on which it would be too large:

| Question | Index |
| --- | --- |
| equal, less than, between, sorted, newest first | B-tree |
| only equal, and the values are long | B-tree, or a hash index if it is measurably smaller |
| a word in a text, a value in a list or in JSON | GIN in PostgreSQL, `FULLTEXT` in MySQL, FTS5 in SQLite |
| overlapping times, nearest places | GiST |
| a range of time in a huge table that grows in this order | BRIN |
| several conditions with few values each, in a data warehouse | bitmap index in Oracle; PostgreSQL combines B-trees while the query runs |

Each of them is shown at work, with its size and its pages, in the note on [specialized index structures](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/10_specialized_index_structures.md). How to build the chosen ones without stopping the shop, and how to get rid of the others, is described under [index maintenance](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/11_index_maintenance_bloat_and_online_operations.md).

## Questions

<details>
<summary>1. A colleague suggests an index on <code>orders (order_date, status)</code> instead of <code>(status, order_date)</code>. Which of the questions would suffer most?</summary>

The packing list. With the status first, the open orders stand together and are already sorted by date, so the first fifty entries are the answer. With the date first, the server starts at the oldest day and has to pass over all the completed orders between the open ones. Measured on the big shop this takes 269 pages instead of 53. The orders of one day get cheaper, with 6 pages instead of 22. For our day this is a bad exchange: $2{,}000\cdot 216=432{,}000$ pages more against $200\cdot 16=3{,}200$ fewer.

</details>

<details>
<summary>2. The accountant needs one large evaluation a year. It reads the whole table a hundred times and takes an hour. Should the index for it exist all year?</summary>

By the count, hardly. A hundred times 6,384 pages is 640,000 pages in a year. Even the cheapest index in our list costs 6,840 pages a day, about 2.5 million in a year. Build it on the morning before the evaluation and drop it afterwards. Building reads the table once or twice and writes the thousand pages of the index.

</details>

<details>
<summary>3. Why does the program try the candidates again in every round, instead of measuring each one once and taking the best three?</summary>

Because the savings overlap. Measured alone, `customer_date` saves 127 million pages, `customer` 117 million and `day` 36 million, slightly more than `product_quantity`. These would be the best three. But the second does nothing that the first has not done already, `day` got a large part of its points from the account page as well, and the question for the copies sold of a book would go on reading the whole table 3,000 times a day. What counts is what an index adds to those that are already there.

</details>

<details>
<summary>4. The shop puts the account page into a cache that answers 95% of the requests. What changes in the calculation?</summary>

Only 1,000 of the 20,000 requests reach the database. The saving of `customer_date` falls from 127 to about 6.4 million pages a day, still hundreds of times its cost, so the index stays. The order of choice changes, though: now the index on the product comes first with 35 million pages, then `status_date`. A cache does not replace the index, because the first request for each page still has to be answered.

</details>
