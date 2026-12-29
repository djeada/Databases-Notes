# Indexing and Query Performance Quiz

Notes: [How Tables and Indexes Are Stored on Disk](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/01_how_tables_and_indexes_are_stored_on_disk.md), [Row Storage and Column Storage](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/02_row_based_vs_column_based_databases.md), [Primary Keys, Other Keys, and What They Cost](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/03_primary_key_vs_secondary_key.md), [Database Pages](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/04_database_pages.md), [Database Indexing](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/05_indexing.md), [B-Tree Internals and Page Splits](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/06_btree_internals_and_page_splits.md), [Composite Indexes and Column Order](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/07_composite_indexes_and_column_order.md), [Covering, Partial, and Expression Indexes](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/08_covering_partial_and_expression_indexes.md), [Clustered Tables, Heaps, and Why Neighbors Matter](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/09_clustered_indexes_heap_tables_and_row_locality.md), [Specialized Index Structures: Hash, GIN, GiST, BRIN, and Bitmaps](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/10_specialized_index_structures.md), [Index Maintenance, Bloat, Redundancy, and Online Operations](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/11_index_maintenance_bloat_and_online_operations.md), [Query Optimization: Find and Reduce Unnecessary Work](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/01_query_optimization_techniques.md), [Indexing Strategies](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/02_indexing_strategies.md), [Working with Billion-Row Tables](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/06_working_with_billion_row_table.md), [Execution Plans, Statistics, and Cardinality Estimation](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/07_execution_plans_statistics_and_cardinality.md), [Data Locality, or Which Rows Lie Together](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/10_partitioning_sharding_and_data_locality.md), [Benchmarking, Load Testing, and Capacity Planning](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/11_benchmarking_load_testing_and_capacity.md), [Write Performance, Vacuum, Bloat, and Maintenance](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/12_write_performance_vacuum_and_bloat.md)

The shop is large here: 50,000 customers and 1,000,000 orders. The work of a query is counted in pages, the blocks of 8 kB in which PostgreSQL reads. The table `orders` has 6,384 of them.

#### Q. Alice has seven orders among the million. There is no index on `customer_id`. How much does PostgreSQL read for `SELECT * FROM orders WHERE customer_id = 1;`, and how much with the index?

* [ ] About 7 pages, and 3 with the index
* [ ] All 6,384 pages, and about 640 with the index
* [ ] Half of the pages, and 7 with the index
* [x] All 6,384 pages, and about 10 with the index

> **Explanation:** Without an index the database cannot know where the seven rows are, so it looks at every order and throws 999,993 of them away. The index costs three pages to search, and each of the seven orders lies on a page of its own. The query itself does not change.

#### Q. One customer, a library, has 4,493 orders, less than half a percent of the table. With an index on `customer_id` PostgreSQL still reads 3,252 of the 6,384 pages. Why?

* [x] Its orders are spread over the table, nearly one to a page
* [ ] An index can return only one row for each page it reads
* [ ] The index has to be read from its beginning to its end
* [ ] The planner has ignored the index and read the table

> **Explanation:** Finding the entries is cheap, fetching the rows is not. A page holds 157 orders of mostly different customers, and it is read as a whole for one of them. Whether an index pays depends on the number of wanted rows per page, and not on a fixed limit such as 5% of the rows.

#### Q. The account page runs this query for each customer. Which index serves it best?

```sql
SELECT order_id, order_date FROM orders
WHERE customer_id = 47461
ORDER BY order_date DESC
LIMIT 20;
```

* [x] `(customer_id, order_date)`
* [ ] `(order_date, customer_id)`
* [ ] `(customer_id)`
* [ ] `(order_date)`

> **Explanation:** The entries of one customer stand together and are sorted by date inside. The server starts at the last one, walks backwards and stops after 20. That took 19 pages, against 3,259 with an index on the customer alone, which fetches all 4,493 orders and sorts them. No `DESC` is needed in the index, because it can be read in both directions.

#### Q. A page shows the cancelled orders since the beginning of 2025: `WHERE status = 'cancelled' AND order_date >= '2025-01-01'`. In which order should the columns stand in the index?

* [ ] `(order_date, status)`, the range before the equality
* [ ] `(order_date, status)`, the column with more values first
* [ ] In either order, since both columns are in the condition
* [x] `(status, order_date)`, the equality before the range

> **Explanation:** With the status in front the wanted entries are one unbroken piece, and 15 pages were enough. With the date in front the server has to go through all entries of 2025 to pick out the cancelled ones, 420 pages. Behind a range the next column is no longer sorted.

#### Q. A query asks for `customer_id = ? AND status = ?`, with two equalities. A colleague insists that `customer_id` must come first in the index because it has more different values. What is right?

* [ ] `customer_id` first reads far fewer pages
* [ ] `status` first reads far fewer pages
* [x] For this query both orders are equally good
* [ ] An index can serve only one of the conditions

> **Explanation:** In both cases the wanted entries are one unbroken piece, and both indexes needed four pages in the test. The other queries decide. "All orders of a customer" is asked often and "all completed orders" hardly ever, and that is the reason to put the customer first.

#### Q. The table has an index on `(customer_id, order_date)`, and somebody proposes a second one on `customer_id` alone. What does it bring for `WHERE customer_id = 1`?

* [x] Hardly anything, the first one can do it too
* [ ] A lot, the first one works only with both columns
* [ ] A lot, the first one is sorted by date
* [ ] Nothing, two indexes on one column are forbidden

> **Explanation:** The longer list is sorted by customer first, so it finds a customer just as well: ten pages with either index. Every new order would have to be entered into one more index for nothing. The other direction fails: an index on `customer_id` does not help to find a date.

#### Q. An index on `(status, customer_id)` exists. PostgreSQL 18 answers `SELECT count(*) FROM orders WHERE customer_id = 1;` with 18 pages of this index, although the first column is missing. How?

* [ ] It reads the whole index from front to back
* [x] It searches once in each of the three groups of the status
* [ ] It sorts the index by customer while the query runs
* [ ] It keeps a second copy of the index in the other order

> **Explanation:** This is a skip scan, new in version 18, and SQLite has something similar after `ANALYZE`. It pays when the first column has few values. With an index that begins with a date there would be hundreds of groups. Older texts say that such an index is useless here, and for older versions of PostgreSQL that is nearly true.

#### Q. What do the two columns behind `INCLUDE` change in this PostgreSQL index?

```sql
CREATE INDEX items_include ON order_items (product_id)
INCLUDE (quantity, unit_price_cents);
```

* [ ] They are sorted too, behind the product, and can be searched
* [ ] They must be unique together with the product
* [ ] They are removed from the table to save space
* [x] They are in the index and can be read, but not searched

> **Explanation:** A query that adds up quantity times price for one product finds everything in the index and need not visit the table: 40 pages instead of 6,424. It is not always the lean choice. With all three as key columns the same query took 12, because PostgreSQL stores equal key entries only once and does not do that with `INCLUDE`.

#### Q. The plan says `Index Only Scan`, but `Heap Fetches: 8140`, and thousands of pages of the table are read. What has happened?

* [ ] The index lacks a column that the query needs
* [x] Rows were changed, and no `VACUUM` has run since
* [ ] The statistics of the table are out of date
* [ ] The index is larger than the memory of the server

> **Explanation:** An index in PostgreSQL does not know which rows are visible to whom. One bit for each page of the table says that all its rows are, `VACUUM` sets it, and any change on the page clears it. Correcting one order in a hundred was enough to clear the bits of most pages. After a `VACUUM` the number is 0 again.

#### Q. `CREATE INDEX orders_open ON orders (order_date) WHERE status = 'open';` exists. Which query can use this index in PostgreSQL?

* [ ] `... WHERE status <> 'completed' ORDER BY order_date LIMIT 5`
* [ ] `... WHERE order_date = '2025-12-31'`
* [x] `... WHERE status = 'open' ORDER BY order_date LIMIT 5`
* [ ] `... WHERE status = 'cancelled' ORDER BY order_date LIMIT 5`

> **Explanation:** A partial index contains only the rows that fit its condition, so the query must make sure that no other row is wanted. Every order that is open now is in it, and the two pages of the index stay in memory. If the status arrives as a parameter, a general plan cannot use it, so write the constant into the query.

#### Q. A product may have many old prices but only one that is valid now, with `valid_to` empty. Which PostgreSQL statement makes the database refuse a second current price?

* [x] `CREATE UNIQUE INDEX ON prices (product_id) WHERE valid_to IS NULL;`
* [ ] `CREATE UNIQUE INDEX ON prices (product_id, valid_to);`
* [ ] `CREATE UNIQUE INDEX ON prices (product_id);`
* [ ] `ALTER TABLE prices ADD CHECK (valid_to IS NULL);`

> **Explanation:** The partial unique index sees only the current prices, and among them each product may occur once. The second statement lets two current prices pass, because two `NULL` values do not count as equal. The third forbids old prices as well, and the check forbids to end a price.

#### Q. There is a unique index on `email`. PostgreSQL still reads all 50,000 customers for `WHERE lower(email) = 'alice@example.com'`. What helps?

* [ ] A second index on `email`, not unique
* [ ] A `VACUUM` of the table
* [ ] An index on `(email, customer_id)`
* [x] An index on `lower(email)`

> **Explanation:** The existing index is sorted by the address as it is written, and the server does not know where the result of a function would stand in it. An index on the expression is sorted by the result. If it is unique, `ALICE@example.com` cannot open a second account either.

#### Q. An index on `order_date` exists. Which condition finds the orders of December 2025 and can use it?

* [ ] `to_char(order_date, 'YYYY-MM') = '2025-12'`
* [ ] `extract(month FROM order_date) = 12 AND order_date IS NOT NULL`
* [x] `order_date >= '2025-12-01' AND order_date < '2026-01-01'`
* [ ] `order_date::text LIKE '2025-12%'`

> **Explanation:** The column has to stand alone on its side. The others calculate something for each of the million orders before they compare, and the third one also finds December of every other year. Even without the index the range was seven times faster, and the planner can estimate it: it knows the dates, but not the texts made from them.

#### Q. The index on `order_id` finds one of a million orders with three pages of the index. How many does it need with a thousand times as many orders?

* [ ] 6
* [x] 4
* [ ] 30
* [ ] 3,000

> **Explanation:** A page of the lowest level holds 366 entries and a page above it 285 references. Three levels are enough for $366 \cdot 285^2 \approx 30$ million keys, and four for 8.5 billion. The upper levels are few pages and always in memory, so a customer does not notice how large the table is.

#### Q. The shop wants to replace the growing order number by a random UUID as primary key. 10,000 new orders are entered into a table with a million. What is the difference when writing?

* [x] The random keys change about 45 times as many pages
* [ ] The random keys change about as many pages
* [ ] The growing keys change more, all on the last page
* [ ] The random keys make each search several times slower

> **Explanation:** Growing keys go to the end of the index, and 95 pages were changed. Random keys hit pages everywhere, 4,272 of them, and each has to be in memory and be written again. If the keys must not reveal the number of sales, keep the number as the key and add a second column, or take UUIDs of version 7, which grow with time.

#### Q. What is a page split in a B-tree?

* [ ] A table page is divided between two transactions
* [ ] A row that is too long is spread over two pages
* [x] A full page gives part of its entries to a new page
* [ ] A large index is divided into two files on the disk

> **Explanation:** The parent gets an entry for the new page, and if the root is full, it is split too and the tree becomes one level higher. That is why all leaves have the same depth. A split in the middle leaves two half-full pages, so an index on random keys is on average only 69% full and a third larger than one on growing keys.

#### Q. In MySQL (InnoDB) a table gets a UUID stored as a text of 36 letters as its primary key. Which other index of the table becomes larger by this?

* [ ] None, only the index of the primary key itself
* [x] Every index, since each entry contains the primary key
* [ ] Only the indexes on columns that are texts of variable length
* [ ] Only the unique indexes, for their check

> **Explanation:** InnoDB stores the rows in the tree of the primary key, and the entries of all other indexes point to a row by this key. An index on the customer was four times as large as with an integer key. In PostgreSQL the entries contain the address of the row, and the primary key is a separate index.

#### Q. You run `CLUSTER orders USING orders_customer;` in PostgreSQL, so that the orders of each customer lie together. Where do tomorrow's orders go?

* [ ] Next to the other orders of the customer
* [ ] Into a separate area until the next `VACUUM`
* [ ] Nowhere, the table is read-only afterwards
* [x] Where there is room, usually at the end

> **Explanation:** The command arranges the table once and locks it even for reading while it works. For one customer the pages went from 344 to 3, and after 100,000 new orders back up to 31. InnoDB is different: there the table always lies in the order of the primary key.

#### Q. The table `orders` grows at the end, in the order of the date, and old rows are not changed. Reports read a month at a time. Which index in PostgreSQL is about 300 times smaller than a B-tree on `order_date` and still helps here?

* [x] BRIN
* [ ] GIN
* [ ] Hash
* [ ] GiST

> **Explanation:** A BRIN index notes the smallest and the largest date for every 128 pages, so the server can skip the pieces that cannot contain the month. It is worth nothing on `customer_id`, because every piece contains small and large numbers. An update of old rows spoils it too, since the new versions land at the end of the table.

#### Q. Each basket has a column `products` with an array of product numbers. Which index helps `WHERE products @> ARRAY[10, 20]`, all baskets that contain both books?

* [ ] B-tree, the arrays sorted by first element
* [ ] BRIN, the smallest and largest array per block
* [ ] Hash, one number calculated for each array
* [x] GIN, a list of baskets for each product

> **Explanation:** GIN works like the index of a textbook: for each product it knows where it occurs, and it takes the baskets that are in both lists. That needed 14 pages instead of 8,262. The price is paid on writing, because a basket with five products changes five lists.

#### Q. A customer on the phone remembers only a part of the title: `WHERE title LIKE '%Practice%'`. Why does an ordinary B-tree on `title` not lead to the matching rows?

* [x] It is sorted by the beginning of the title
* [ ] It stores only the first letters of the title
* [ ] It contains only titles that occur once
* [ ] It can be used only with the operator `=`

> **Explanation:** A dictionary does not help to find all words with "owa" in the middle. In PostgreSQL the extension `pg_trgm` cuts the titles into pieces of three letters, and a GIN index on these pieces can answer it. The pattern needs at least three letters in a row, otherwise there is nothing to look for.

#### Q. 96 percent of all orders are completed. `SELECT * FROM orders WHERE status = 'completed'` reads the whole table, although there is an index on `status`. What should you do?

* [ ] Rebuild the index, it must be damaged or bloated
* [x] Nothing, reading the whole table is the cheapest way here
* [ ] Run `ANALYZE`, the planner must be misinformed
* [ ] Switch off sequential scans with `enable_seqscan = off`

> **Explanation:** Nearly every page contains completed orders, so all pages have to be read anyway, and the way through the index comes on top. A `Seq Scan` is a bad sign only if most of the rows are thrown away, which the plan shows as `Rows Removed by Filter`.

#### Q. In `EXPLAIN ANALYZE` a step says `rows=103` in the first bracket and `rows=5993` in the second. The condition is `status = 'open' AND order_date >= '2025-12-25'`. Where does the error come from?

* [ ] The table was not analyzed since the last order
* [ ] The index on the date is damaged
* [x] The planner multiplies two shares that depend on each other
* [ ] The first number is a time and not a number of rows

> **Explanation:** 1.5% of the orders are open and 0.7% are so new, and the product is 103. But new orders are nearly always the open ones. `CREATE STATISTICS ... (mcv) ON status, order_date` lets PostgreSQL store frequencies of the pairs. The first bracket is the estimate, the second is what was measured.

#### Q. Which two inputs is a nested loop the right join for?

* [x] A few rows outside, an index on the inner table
* [ ] Many rows on both sides, no index at all
* [ ] Two large inputs, both sorted by the join column
* [ ] Many rows outside, a small inner table without an index

> **Explanation:** It looks up the partner of each outer row, three pages per customer here. For 30 orders that is the cheapest way. For 5,993 orders it touched 17,979 pages, and a hash join, which reads the 50,000 customers once, 465. The limit was near 300 rows, so a wrong estimate leads to the wrong join.

#### Q. On New Year's morning 200 orders come in, and a list of today's orders suddenly takes ten seconds instead of a tenth of one. The plan expects one row for today. Which command is the first remedy?

* [ ] `REINDEX TABLE orders;`
* [ ] `CLUSTER orders;`
* [x] `ANALYZE orders;`
* [ ] `VACUUM FULL orders;`

> **Explanation:** The newest date in the statistics is yesterday's, so the planner believes that there is almost nothing for today and reads a whole table once for each supposed row. Autovacuum analyzes only after a tenth of the table has changed, here 100,050 rows. For such a table set a lower limit, and run `ANALYZE` after every large import.

#### Q. An `UPDATE` writes `status = status` for all orders. The table has 50 MB. How large is it afterwards in PostgreSQL?

* [ ] 50 MB, no value has changed
* [x] About 100 MB
* [ ] 50 MB, the rows are changed in place
* [ ] About 150 MB, with the undo log

> **Explanation:** PostgreSQL does not compare. It writes a new version of every row and leaves the old one until nobody can need it. A `WHERE status IS DISTINCT FROM new_status` saves the work. InnoDB changes the row in place and keeps the old values in its undo log.

#### Q. You delete a quarter of the orders, those from 2023, and run `VACUUM`. The file on the disk stays practically as large as before. What does it mean?

* [ ] `VACUUM` has failed, because a transaction was open
* [ ] The rows are still visible for older transactions
* [x] The space is free, but only for new rows of this table
* [ ] The space will be returned at the next checkpoint

> **Explanation:** `VACUUM` can only cut off empty pages at the end of the file, and the old orders lay at the front. The 200,000 orders that came next went into the gaps. `VACUUM FULL` writes the table anew and gives the space back, but it locks the table even for reading and needs room for a second copy.

#### Q. In PostgreSQL the stock of the bestseller has been changed 10,000 times, and looking it up by primary key now takes 30 times as many pages. Vacuum runs regularly. What is the likely cause?

* [ ] A primary key index that has grown too many levels by now
* [x] A session with an old transaction that is still open
* [ ] A missing index on the column `stock`
* [ ] A lock that is held by the vacuum itself

> **Explanation:** Old versions may be removed only when nobody can see them any more, and one transaction at REPEATABLE READ from this morning counts for the whole database, whatever table it has read. More vacuum does not help. Look for the oldest transaction in `pg_stat_activity` and set `idle_in_transaction_session_timeout`.

#### Q. An index on `customer_id` is to be added to `orders` in PostgreSQL while the shop is open. What is the difference between `CREATE INDEX` and `CREATE INDEX CONCURRENTLY`?

* [ ] The first one stops all reading and writing until it is done
* [ ] The second one works on several processors and is faster
* [x] The first one stops all writing to the table until it is done
* [ ] The second one can be rolled back together with a migration

> **Explanation:** The concurrent form reads the table twice, takes longer and cannot be part of a transaction, but nobody has to wait for it. If it fails, an invalid index remains that has to be dropped. Set `lock_timeout` before the ordinary form, because it can also wait for a forgotten transaction, with all buyers behind it.

#### Q. `pg_stat_user_indexes` shows `idx_scan = 0` for the unique index on `customers.email`. May it go?

* [ ] No, a unique index is used without being counted for `SELECT`
* [x] No, it still enforces that no address occurs twice
* [ ] Yes, an index that nobody has searched brings nothing
* [ ] Yes, the primary key makes the addresses unique as well

> **Explanation:** It works at every `INSERT` without a query using it. Other zeros deserve patience too: the counter starts after a reset, the yearly report may need the index, and a replica counts for itself. A real candidate is an index with the same first columns as a longer one.

#### Q. Every query on `orders` is made fast with an index of its own, and the table now has eight. What do they cost when a new order is entered?

* [x] Every index gets a new entry, usually on another page
* [ ] Only the primary key is changed, the others follow at night
* [ ] Only the indexes that the last query has used are changed
* [ ] Nothing, an `INSERT` writes to the table and the log only

> **Explanation:** In a test the index on the customer alone made the log 16 times as long for 1,000 orders, because its entries go to pages all over the index. The best three of eight candidates saved nearly all the work of a day, and a fourth one cost more than it brought. An index on `status` also makes every later change of the status more expensive.

#### Q. In the evening the shop is slow. The slowest statement takes 300 ms and has run once. Another one takes 30 ms and has run 150 times. Which should you improve first to relieve the server?

* [ ] The first, since a single run is ten times slower
* [ ] Neither, more memory helps both of them
* [ ] Both at once, to see one common effect
* [x] The second, it takes 4.5 seconds altogether

> **Explanation:** For the load on the server the total counts, calls times duration, and `pg_stat_statements` adds it up. If a statement takes 80% of the time and becomes 100 times faster, everything becomes almost five times faster. If it takes 5%, at most 1.05 times. Change one thing at a time, or you do not know what has helped.

#### Q. `orders` is partitioned by month in PostgreSQL. Which query reads only one partition?

* [ ] `... WHERE order_id = 1000000`
* [x] `... WHERE order_date >= '2025-12-01' AND order_date < '2026-01-01'`
* [ ] `... WHERE customer_id = 1`
* [ ] `... WHERE extract(month FROM order_date) = 12 AND extract(year FROM order_date) = 2025`

> **Explanation:** The planner compares the condition with the limits of the partitions, and only a condition on the bare column tells it something. An order number says nothing about the month, so 36 indexes are searched. Partitions help reports over a period and make it cheap to drop an old month. A search by key does not become faster.

#### Q. The owner wants the total number of books sold, one column of 1.8 million order lines. PostgreSQL reads 95 MB for it. A column store needs half a megabyte. Where does the difference come from?

* [ ] It keeps the total of each column ready and only looks it up
* [ ] It has an index on each column and reads only that
* [ ] It reads a sample of the rows and calculates the rest
* [x] It reads one column only, and equal values compress well

> **Explanation:** A row takes 52 bytes, the quantity 4 of them, a factor of 13. Six different quantities need 2 bits each instead of 32, another 16. The price: a single order is spread over all columns, and changing one number means packing a whole block again. So the shop sells from a row store and copies the data for large reports.

#### Q. In a load test each of four clients sends its next request when it has the last answer. In the middle the database stands still for one second. The test reports a p99 below 1 ms. Why is this misleading?

* [ ] The clients were too many, and they slowed each other down
* [ ] The p99 leaves out the slowest percent, which is never of interest
* [x] The clients sent nothing during the second, but customers would have
* [ ] The p99 is an average and hides single slow requests

> **Explanation:** Only four requests met the standstill, among tens of thousands. When 500 requests per second arrived regardless of the answers, a fifth of them had to wait, and the p95 was 750 ms. A shop with customers from outside has to be tested with a fixed rate, for example `pgbench --rate=500`.
