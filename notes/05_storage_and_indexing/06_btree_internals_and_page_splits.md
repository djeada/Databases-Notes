# B-Tree Internals and Page Splits

The bookshop has a million orders, and it finds number 500,000 by looking at three pages of an index. With a thousand times as many orders it would need four. This note opens the index and follows the search by hand, works out where the three and the four come from, and then watches what happens when a page is full. That second part explains why an index on random keys is a third larger than one on growing keys, and why the database may write eighteen times as much to fill it.

The idea of a B-tree is simple. Write the keys in order on pages. That is a long list, so write a second list with the first key of each page. If that one fills many pages too, write a third list with the first keys of the second. Stop when a list fits on a single page, and begin every search there.

The pages have 8 kB, as described in the note on [database pages](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/04_database_pages.md).

## Down the tree by hand

The index `orders_pkey` belongs to the primary key of `orders`. Its page 0 says where the search begins:

<!-- run: postgres big -->
```sql
SELECT root, level FROM bt_metap('orders_pkey');
```
```text
 root | level
------+-------
  412 |     2
(1 row)
```

The **root** is page 412. Its level is 2, and the levels are counted from below, so there are two more under it. Here is the whole root page. The function `btree_key`, a small [helper for this note](https://github.com/djeada/Databases-Notes/blob/main/examples/05_storage_and_indexing/06_btree_internals_and_page_splits.postgres.sql), only turns the stored bytes into a number:

```sql
SELECT ctid AS page, data, btree_key(data) AS first_key FROM bt_page_items('orders_pkey', 412);
```
```text
   page   |          data           | first_key
----------+-------------------------+-----------
 (3,0)    |                         |
 (411,1)  | 77 97 01 00 00 00 00 00 |    104311
 (698,1)  | ed 2e 03 00 00 00 00 00 |    208621
 (984,1)  | 63 c6 04 00 00 00 00 00 |    312931
 (1270,1) | d9 5d 06 00 00 00 00 00 |    417241
 (1556,1) | 4f f5 07 00 00 00 00 00 |    521551
 (1842,1) | c5 8c 09 00 00 00 00 00 |    625861
 (2128,1) | 3b 24 0b 00 00 00 00 00 |    730171
 (2414,1) | b1 bb 0c 00 00 00 00 00 |    834481
 (2700,1) | 27 53 0e 00 00 00 00 00 |    938791
(10 rows)
```

Each entry says: the page on the left holds the keys from this number on. The first entry has no key, because everything smaller belongs to it anyway. We look for 500,000. The last entry that is not larger is 417,241, so the search goes on to page 1270, in the same way:

```sql
SELECT ctid AS page, btree_key(data) AS first_key FROM bt_page_items('orders_pkey', 1270)
WHERE btree_key(data) <= 500000 ORDER BY itemoffset DESC LIMIT 1;
```
```text
   page   | first_key
----------+-----------
 (1373,1) |    499957
(1 row)
```

This one is a **leaf**, a page of the lowest level. Here stand the keys themselves, and next to each the address of the row:

```sql
SELECT ctid AS row_address, btree_key(data) AS order_id FROM bt_page_items('orders_pkey', 1373)
WHERE btree_key(data) BETWEEN 499999 AND 500001;
```
```text
 row_address | order_id
-------------+----------
 (3184,111)  |   499999
 (3184,112)  |   500000
 (3184,113)  |   500001
(3 rows)
```

Page 3184 of the table, item 112. The fourth page access brings the order itself. In PostgreSQL that last step also decides whether the row is visible for the transaction that asks, since the index does not know.

![The way from the root with 10 entries over an inner page with 285 to a leaf with 366 and to the page of the table with 157 orders](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/05_storage_and_indexing/06_btree_internals_and_page_splits_path.svg)

## Why three pages are enough

How many entries fit on a page? An entry of this index has 8 bytes for the address and some flags and 4 for the key. It is rounded up to 16, and its pointer at the beginning of the page takes 4 more, together 20 bytes. A page of 8,192 bytes has 24 for the header and 16 at the end for the links to its neighbors, which leaves 8,152, or room for 407 entries. PostgreSQL does not fill the pages to the brim. Leaves of a growing index are filled to 90% and inner pages to 70%, so that

$$
\text{leaf: }\frac{0.9\cdot8152}{20}\approx366
\qquad
\text{inner page: }\frac{0.7\cdot8152}{20}\approx285 .
$$

A million keys then need $1{,}000{,}000/366=2733$ leaves, these need $2733/285=10$ inner pages, and the ten need one root. What does the database say?

```sql
SELECT leaf_pages, internal_pages, avg_leaf_density FROM pgstatindex('orders_pkey');
```
```text
 leaf_pages | internal_pages | avg_leaf_density
------------+----------------+------------------
       2733 |             11 |            90.01
(1 row)
```

The 11 inner pages are the ten and the root. With the page 0 the index has 2,745 pages or 22 MB.

The second number, the 285, is the one that matters. It is called the **fan-out**: each further level multiplies the number of keys by it. A tree with $h$ levels holds

$$
N(h)=366\cdot285^{h-1}
$$

keys, which is 366 for one level, 104,310 for two, 30 million for three and 8.5 billion for four. This is the sense in which the search is logarithmic. The steps are so coarse that most tables have three or four levels, and since the root and the inner pages together are only 11 of 2,744 pages, they are practically always in memory. What is read from the disk is the leaf, and the page of the table.

A binary search tree, with two children for each node, would need $\log_2 10^6=20$ steps, each to another place on the disk. The B-tree does not compare less. Inside each page the search is binary, and that makes $\log_2 10+\log_2 285+\log_2 366=20$ comparisons as well. They have only been packed into three pages, where the last comparisons cost almost nothing.

### Wide keys

The fan-out shrinks when the keys get longer. A UUID has 16 bytes, an entry with its pointer 28, and an inner page holds 203. With an e-mail address of 30 letters it is 129, with a text of 200 letters 25. The figure shows the number of levels from the same calculation, with dots where the shop has a real index to compare.

![Levels of a B-tree against the number of rows for keys of 4, 16, 30 and 200 bytes; at a billion rows they need 4, 4, 5 and 7 levels](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/05_storage_and_indexing/06_btree_internals_and_page_splits_levels.svg)

One or two more levels sound harmless, and they are. The size is the greater nuisance. A million texts of 200 letters need 30,303 leaves instead of 2,733, and they compete with the rest of the shop for the memory.

## The same key many times

An index on `customer_id` has a million entries too, but only 47,957 different keys, because many customers have ordered more than once. PostgreSQL stores such a key once and appends the addresses:

```sql
CREATE INDEX orders_customer ON orders (customer_id);

SELECT btree_key(data) AS customer_id, array_length(tids, 1) AS orders, itemlen AS bytes, tids[1:3] AS first_three
FROM bt_page_items('orders_customer', 1) WHERE tids IS NOT NULL LIMIT 4;

SELECT leaf_pages, internal_pages, avg_leaf_density FROM pgstatindex('orders_customer');
```
```text
CREATE INDEX
 customer_id | orders | bytes |              first_three
-------------+--------+-------+---------------------------------------
           1 |      7 |    64 | {"(778,103)","(803,51)","(1003,44)"}
           2 |      9 |    72 | {"(2353,58)","(2416,92)","(3215,52)"}
           3 |      6 |    56 | {"(1796,27)","(2264,29)","(2365,2)"}
           4 |    132 |   808 | {"(9,137)","(44,75)","(62,153)"}
(4 rows)

 leaf_pages | internal_pages | avg_leaf_density
------------+----------------+------------------
        966 |              5 |            90.75
(1 row)
```

Each further order costs 6 bytes instead of 20, and the index needs about a third of the leaves. This is called [deduplication](https://www.postgresql.org/docs/18/btree.html#BTREE-DEDUPLICATION). The addresses of one customer point to pages all over the table, though, and fetching those pages costs far more than finding the key. That is a story of its own, told in the note on [heaps and clustered tables](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/09_clustered_indexes_heap_tables_and_row_locality.md).

What stands in the leaf besides the key depends on the engine. In PostgreSQL it is the address of the row. In MySQL's InnoDB it is the primary key of the row, and in SQLite its rowid, so that a second tree has to be searched.

## From key to key

Every page knows its left and right neighbor on the same level. That makes ranges cheap:

```sql
SELECT count(*) FROM orders WHERE order_id BETWEEN 500000 AND 500999;

EXPLAIN (ANALYZE, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT count(*) FROM orders WHERE order_id BETWEEN 500000 AND 500999;
```
```text
 count
-------
  1000
(1 row)

                                   QUERY PLAN
---------------------------------------------------------------------------------
 Aggregate (actual rows=1.00 loops=1)
   Buffers: shared hit=6
   ->  Index Only Scan using orders_pkey on orders (actual rows=1000.00 loops=1)
         Index Cond: ((order_id >= 500000) AND (order_id <= 500999))
         Heap Fetches: 0
         Index Searches: 1
         Buffers: shared hit=6
(7 rows)
```

The search goes down once, for 500,000, and then walks to the right until a key is too large. The thousand keys lie on three neighboring leaves, which makes five pages with the root and the inner page. (The sixth is the [visibility map](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/08_covering_partial_and_expression_indexes.md), which spares the way to the table here.) The same walk delivers the rows in the order of the key, so an `ORDER BY order_id LIMIT 20` stops after twenty entries, and no sorting takes place. Which queries can use this is the subject of the note on [indexing](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/05_indexing.md).

## When a page is full

Tickets for a reading are numbered, and someone has registered only the even numbers so far. We calculated that 407 entries fit on a page. Let us put in exactly that many:

```sql
CREATE TABLE tickets (n INTEGER PRIMARY KEY);
INSERT INTO tickets SELECT 2 * i FROM generate_series(1, 407) AS i;

CREATE VIEW ticket_pages AS
SELECT number AS page, type, btpo_prev AS left_neighbor, btpo_next AS right_neighbor, live_items, free_size
FROM generate_series(1, pg_relation_size('tickets_pkey') / 8192 - 1) AS number,
     bt_page_stats('tickets_pkey', number);

SELECT * FROM ticket_pages;
```
```text
CREATE TABLE
INSERT 0 407
CREATE VIEW
 page | type | left_neighbor | right_neighbor | live_items | free_size
------+------+---------------+----------------+------------+-----------
    1 | l    |             0 |              0 |        407 |         8
(1 row)
```

One page, which is root and leaf at the same time, with 8 bytes left. The next ticket does not fit:

```sql
INSERT INTO tickets VALUES (816);
SELECT * FROM ticket_pages;
```
```text
INSERT 0 1
 page | type | left_neighbor | right_neighbor | live_items | free_size
------+------+---------------+----------------+------------+-----------
    1 | l    |             0 |              2 |        367 |       808
    2 | l    |             1 |              0 |         42 |      7308
    3 | r    |             0 |              0 |          2 |      8116
(3 rows)
```

This was a **page split**. PostgreSQL took a new page 2, moved a part of the entries there, and because now there were two leaves, it needed a new root above them, page 3. This is the only way in which a B-tree gets higher: at the top. That is why all leaves are always at the same depth and why the tree never has to be balanced by a separate operation.

Note how unequal the two leaves are. The first one keeps 90%, the second gets the rest. PostgreSQL has seen that the new key was put at the right end of the whole index. It expects that the next ones will come there too, so it makes the left page as full as it wants it to stay. (The 367 items are 366 keys and a copy of the first key of the next page, which marks the upper limit.)

In the middle nothing of the kind can be expected. We fill up to number 2,000, then insert odd numbers between 301 and 383 into the first page until it bursts:

```sql
INSERT INTO tickets SELECT 2 * i FROM generate_series(409, 1000) AS i;
INSERT INTO tickets SELECT 2 * i + 1 FROM generate_series(150, 191) AS i;
SELECT * FROM ticket_pages;
```
```text
INSERT 0 592
INSERT 0 42
 page | type | left_neighbor | right_neighbor | live_items | free_size
------+------+---------------+----------------+------------+-----------
    1 | l    |             0 |              5 |        204 |      4068
    2 | l    |             5 |              4 |        367 |       808
    3 | r    |             0 |              0 |          4 |      8076
    4 | l    |             2 |              0 |        268 |      2788
    5 | l    |             1 |              2 |        206 |      4028
(5 rows)
```

Page 1 has given half of its entries to the new page 5, which now stands between 1 and 2 in the chain of neighbors, although it lies at the end of the file. The root got a fourth entry. If the root had been full, it would have been split in the same way.

A split costs a new page, a change in the parent and one in the neighbor, and all of it goes into the [log](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/07_crash_recovery_in_databases.md). It happens once for some hundred insertions and is nothing to be afraid of. What matters is how full the pages are afterwards.

## Growing keys and random keys

The shop does not want to show its order numbers to the world. Whoever orders on Monday and on Friday can subtract the two numbers and knows the sales of the week. So the web page shall use a random UUID instead. Is that a good primary key?

The program [`index_fill.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/05_storage_and_indexing/index_fill.py) lets two indexes on UUIDs grow, one with random keys and one with `uuidv7()`, whose first 48 bits are the time and which therefore always grow. Now and then it looks how full the leaves are:

```console
$ python -m index_fill
                  random keys        growing keys
     rows     leaves     full     leaves     full
     5000         22    78.4%         20    86.2%
     8000         37    74.6%         31    89.0%
    12800         72    61.4%         49    90.1%
    20480         98    72.1%         79    89.4%
    32768        152    74.4%        126    89.7%
    52428        282    64.2%        201    89.9%
    83884        419    69.1%        322    89.8%
   134214        628    73.8%        515    89.9%
   214742       1118    66.3%        823    90.0%
   343587       1758    67.5%       1317    90.0%
   549739       2579    73.6%       2107    90.0%
   879582       4483    67.7%       3370    90.0%
  1407331       7168    67.8%       5392    90.0%
```

With growing keys only the last page is ever split, and all others stay at 90%. Random keys hit all pages alike, each of them is split in the middle, and the fill wanders between 60 and 80 percent. It is worth seeing why, since the average can be calculated.

Suppose that keys arrive at random and the index has grown for a long time. Right after a split a page is half full. Every page receives new keys in proportion to its size, so its fill grows in step with the whole index: after the index has grown by a factor $e^a$, the fill is $\frac12e^a$. The page is split when this reaches 1, that is at the "age" $a=\ln2$, when the index has doubled. Because the number of pages grows by the same factor, young pages are more frequent than old ones, and the share of the pages of age $a$ is $2e^{-a}$. The average fill is

$$
\int_0^{\ln2}\underbrace{\tfrac12e^{a}}_{\text{fill}}\cdot\underbrace{2e^{-a}}_{\text{share}}\thinspace da=\ln2\approx0.69 .
$$

The two exponentials cancel, which means that the few full pages hold as many keys as the many half empty ones. Growing keys give 0.90, random ones 0.69, and the index is larger by the factor $0.90/0.69=1.3$.

![Average fill of the leaves while the index grows from 1,000 to 2 million rows: with random keys it swings around 69 percent with smaller and smaller waves, with growing keys it stays at 90 percent](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/05_storage_and_indexing/06_btree_internals_and_page_splits_fill.svg)

The waves come from the beginning. A young index has pages of nearly the same age, so they fill up together and burst together, each time the index has doubled. Chance puts them slowly out of step, and the waves die down.

## What random keys really cost

A third more pages would be bearable. The real price is paid when writing. Ten thousand new orders arrive in tables that already have a million, right after a checkpoint, the moment at which all changed pages have been written to the disk:

```sql
CREATE TABLE growing_ids (id UUID PRIMARY KEY);
CREATE TABLE random_ids (id UUID PRIMARY KEY);
INSERT INTO growing_ids SELECT uuidv7() FROM generate_series(1, 1000000);
INSERT INTO random_ids SELECT md5(n::text)::uuid FROM generate_series(1, 1000000) AS n;
```

<!-- run: postgres big varies: /hit=\d+( read=\d+)?/ /dirtied=\d+/ /written=\d+/ /fpi=\d+/ /bytes=\d+/ /buffers full=\d+/ -->
```sql
CHECKPOINT;
EXPLAIN (ANALYZE, WAL, COSTS OFF, TIMING OFF, SUMMARY OFF)
INSERT INTO growing_ids SELECT uuidv7() FROM generate_series(1, 10000);
CHECKPOINT;
EXPLAIN (ANALYZE, WAL, COSTS OFF, TIMING OFF, SUMMARY OFF)
INSERT INTO random_ids SELECT md5(n::text)::uuid FROM generate_series(1000001, 1010000) AS n;
```
```text
CHECKPOINT
                              QUERY PLAN
-----------------------------------------------------------------------
 Insert on growing_ids (actual rows=0.00 loops=1)
   Buffers: shared hit=20336 dirtied=95 written=92
   WAL: records=20038 fpi=3 bytes=1472885
   ->  Function Scan on generate_series (actual rows=10000.00 loops=1)
(4 rows)

CHECKPOINT
                               QUERY PLAN
-------------------------------------------------------------------------
 Insert on random_ids (actual rows=0.00 loops=1)
   Buffers: shared hit=40178 dirtied=4272 written=88
   WAL: records=20034 fpi=4184 bytes=26234966 buffers full=2704
   ->  Function Scan on generate_series n (actual rows=10000.00 loops=1)
(4 rows)
```

The log grows by 26 MB instead of 1.5 MB. `dirtied` tells why. The growing keys changed 95 pages of table and index, the random ones 4,272. With 10,000 darts thrown at 4,847 leaves, the number of leaves that are hit at least once should be about

$$
4847\cdot\left(1-e^{-10000/4847}\right)=4231 ,
$$

nearly nine out of ten. All of them must be written to the disk one day, 34 MB for 160 kB of new keys. The log is so long because PostgreSQL copies each page into it completely when it is changed for the first time after a checkpoint (`fpi`, full page images), as a protection against pages that a power failure leaves half written.

And all these pages have to be in memory to be changed. With a million rows the index has 40 MB and nobody notices. With a billion rows it has about 5 million leaves or 41 GB. If the server can keep 16 GB of them, then of 100 random insertions about 60 must first read a page from the disk. Growing keys always find their page in memory, however large the table is. This is how a shop runs well for two years and becomes slow within a month, without anybody having changed a line of code.

In InnoDB the rows themselves lie in the tree of the primary key, so there the whole table suffers in this way. The [note on clustered tables](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/09_clustered_indexes_heap_tables_and_row_locality.md) shows it with numbers.

So the shop should keep its growing `order_id` as the primary key and put a random number in a second column with its own unique index, if it needs one at all. Or it takes UUIDs of [version 7](https://www.rfc-editor.org/rfc/rfc9562#name-uuid-version-7). These grow, but they show to the millisecond when an order was made.

The advice is turned around when the data are spread over many servers by ranges of the key. Then growing keys send every new row to the same server, and random ones share the work out, as the note on [sharding](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/03_sharding.md) explains. In a smaller way the same thing happens inside one server: with hundreds of sessions inserting at once, all of them want to change the last page of the index and have to take turns.

## Emptying an index

Rows are deleted as well, and here the B-tree is less tidy. Two tables with a million numbers each lose nine tenths of them, one evenly, the other from the beginning:

<!-- run: postgres big -->
```sql
CREATE TABLE evenly (n INTEGER PRIMARY KEY);
CREATE TABLE oldest (n INTEGER PRIMARY KEY);
INSERT INTO evenly SELECT generate_series(1, 1000000);
INSERT INTO oldest SELECT generate_series(1, 1000000);
DELETE FROM evenly WHERE n % 10 <> 0;
DELETE FROM oldest WHERE n <= 900000;
VACUUM evenly, oldest;

SELECT name, leaf_pages, deleted_pages, avg_leaf_density
FROM (VALUES ('evenly'), ('oldest')) AS t (name), pgstatindex(name || '_pkey');
```
```text
CREATE TABLE
CREATE TABLE
INSERT 0 1000000
INSERT 0 1000000
DELETE 900000
DELETE 900000
VACUUM
  name  | leaf_pages | deleted_pages | avg_leaf_density
--------+------------+---------------+------------------
 evenly |       2733 |             0 |             9.22
 oldest |        274 |          2467 |            89.78
(2 rows)
```

PostgreSQL takes a page out of the tree only when it is [completely empty](https://github.com/postgres/postgres/blob/REL_18_STABLE/src/backend/access/nbtree/README). In the second table 2,467 pages have become free and will be used for new keys. In the first not one is empty, and the index keeps its 2,733 leaves with nine percent in them. Half empty neighbors are never joined. InnoDB is more careful and tries to [merge](https://dev.mysql.com/doc/refman/9.7/en/innodb-physical-structure.html) a page with its neighbor when it is less than half full.

Changing an indexed value is a deletion and an insertion in another place. When such an index should be rebuilt, and how to do it while the shop is open, is the subject of the note on [index maintenance](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/11_index_maintenance_bloat_and_online_operations.md). Splits alone are no reason to do so. They are how the tree works.

One can also leave more room from the beginning: `CREATE INDEX ... WITH (fillfactor = 70)`. That helps an index whose table is loaded once and then changes a little everywhere. For growing keys it is a waste, because nobody ever comes back to the old pages.

## While others are reading

A page may be split at the very moment at which another session is on its way down to it. It arrives at page 1 and looks for a key that has just moved to page 5. PostgreSQL does not lock the tree for this. Every page knows the upper limit of its keys, the 367th item from above, and its right neighbor. If the key is larger than the limit, the reader steps to the right until it fits. The method was published by Lehman and Yao in 1981, and it is the reason why a B-tree can be read and changed by many sessions at once without anybody waiting for longer than it takes to change one page.

A word on names: strictly speaking all of this is a B+ tree, because only the leaves hold the data and the inner pages are signposts. The original B-tree kept entries on all levels. The documentation of the databases says B-tree for both, and so does everybody else.

## Questions

<details>
<summary>1. An archive is loaded in two steps, first the orders 500,001 to 1,000,000 and then 1 to 500,000, both in ascending order. How full will the leaves of the primary key be?</summary>

The first half fills its pages to 90%. The second half is ascending too, but its keys are not the largest in the index, so every split in front of the old keys is a split in the middle. The page on the left keeps half of the entries, and no key ever comes to it again. Those leaves stay half full. In a test the index had 3,830 leaves with 64% on average, instead of 2,733 with 90%. What counts is that new keys are at the end of the whole index. Loading in the right order or creating the index after loading avoids it.

</details>

<details>
<summary>2. What does it cost in <code>orders_pkey</code> to make <code>order_id</code> a <code>BIGINT</code> instead of an <code>INTEGER</code>?</summary>

Nothing. An entry has 8 bytes before the key, and it is rounded up to a multiple of 8. With 4 bytes for the key that makes 12, rounded up to 16, and with 8 bytes it makes 16 at once. The index has 2,733 leaves in both cases. In the table the row grows from 46 to 50 bytes, which is rounded up to 56, so 136 orders fit on a page instead of 157. That is a modest price for never running out of numbers at 2,147,483,647.

</details>

<details>
<summary>3. The index on random UUIDs is only 71% full. Somebody rebuilds it, and it shrinks from 4,847 leaves to 3,832 with 90%. How does it look after 20% more rows?</summary>

Worse than before. Every page now has room for about 11% more. Because all of them are equally full, all of them burst at nearly the same time. In a test the index had 4,798 leaves after another 100,000 rows and 7,661 after 200,000, with 54% on average. So the rebuilding has started the waves again, at their highest, and has moved 3,800 splits into a short time. An index on random keys is at rest at about 69%, and that is how one should leave it.

</details>

<details>
<summary>4. Estimate the size of a unique index on the e-mail addresses of a million customers. The addresses have 28 letters on average.</summary>

An entry has 8 bytes, 1 for the length and 28 letters, 37 together, rounded up to 40, and 4 for the pointer: 44 bytes. Customers do not register in alphabetical order, so the leaves will be about 69% full. That gives $44\cdot10^6/(0.69\cdot8152)=7822$ leaves or 64 MB. The shop's index with 50,000 addresses confirms the calculation: it predicts 391 leaves, and there are 377, because the wave stands at 72% just now.

</details>
