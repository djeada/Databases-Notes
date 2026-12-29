# Database Engines Quiz

Notes: [Types of Databases](https://github.com/djeada/Databases-Notes/blob/main/notes/01_introduction_to_databases/02_types_of_databases.md), [SQLite](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/01_sqlite.md), [MySQL](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/02_mysql.md), [PostgreSQL](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/03_postgresql.md), [MongoDB](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/04_mongodb.md), [Neo4j](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/05_neo4j.md), [Choosing a Database](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/07_choosing_database.md), [Microsoft SQL Server](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/09_sql_server.md), [Redis](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/10_redis.md), [Apache Cassandra](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/11_cassandra.md), [Elasticsearch and OpenSearch](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/12_elasticsearch_and_opensearch.md), [ClickHouse](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/13_clickhouse.md), [Distributed SQL Databases](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/14_distributed_sql.md)

The same bookshop in eleven engines. The words are often the same, such as `PRIMARY KEY`, `COMMIT` or `UPDATE`, and what happens is not. Name the engine first, then answer.

#### Q. On its busiest day the bookshop had 2,067 orders, a tenth of them in the busiest hour. Somebody proposes Cassandra, "because it scales". What does the calculation say?

* [x] 0.06 orders per second, any single server can do it
* [ ] 0.6 orders per second, a server needs a replica for it
* [ ] 6 orders per second, SQLite would be too slow for it
* [ ] 60 orders per second, close to the limit of one disk

> **Explanation:** $2{,}067 \cdot 0.1 / 3{,}600 = 0.06$, one order every 17 seconds. PostgreSQL confirms some thousands per second on an ordinary SSD. With 25% growth per year the shop would reach that in about 50 years. Such numbers can be had in ten minutes, and most candidates drop out with them.

#### Q. An order, its lines and the stock of the books must change together or not at all. Which property of a database does this ask for?

* [x] Transactions over several tables
* [ ] A replica in another building
* [ ] Documents without a fixed schema
* [ ] Partitioning by the order number

> **Explanation:** All relational databases have it without further effort. In MongoDB a change of one document is atomic, and several documents need a transaction in a replica set. In Cassandra and Redis Cluster the guarantee mostly ends at one partition or one slot. A question like this decides more about the choice than a table of speeds.

#### Q. The bookshop's report over 1.8 million order lines takes a tenth of a second in PostgreSQL. A colleague wants to add ClickHouse, which reads sixty times less for it. What is the best answer?

* [ ] Yes, move the orders to ClickHouse and give up PostgreSQL
* [x] Not yet, name the number at which it would be worth it
* [ ] Yes, a second database also serves as a backup
* [ ] Never, a report belongs in the database of the orders

> **Explanation:** Nobody notices the difference, but a second system is a copy that lags behind, needs its own care and can fail on its own. Write down a limit, for example "when a report takes longer than 10 seconds". With 10 billion lines the calculation is 9 minutes against 8 seconds, and then it pays.

#### Q. In SQLite, in the ordinary table `products` of the shop, somebody types a word into the column `stock INTEGER NOT NULL CHECK (stock >= 0)`. What happens?

```sql
INSERT INTO products VALUES (40, 'Compilers Primer', 1200, 'many');
```

* [ ] An error, since "many" is not an integer
* [ ] An error from the `CHECK`
* [x] The row is stored with the word "many"
* [ ] The row is stored with a stock of 0

> **Explanation:** In SQLite the type belongs to the value, and the column only has a preference. A text counts as larger than every number, so `'many' >= 0` is true. If the table is created with `STRICT` behind the closing bracket, the row is refused. PostgreSQL refuses it always, MySQL in its default mode.

#### Q. An SQLite file in WAL mode is in use, and order 104 has just been committed. Somebody copies `shop.db` with `cp`. What can be wrong with the copy?

* [ ] Nothing, a committed order is always in the file
* [x] Order 104 can be missing, without any message
* [ ] The copy cannot be opened, since it is locked
* [ ] The copy has order 104, but no indexes

> **Explanation:** The new page is still in the file `shop.db-wal`, and only a checkpoint moves it into the database. `VACUUM INTO 'copy.db'` or the command `.backup` reads one consistent state while others go on working. For the same reason a `-wal` or `-journal` file beside a database is never garbage.

#### Q. In SQLite with the default rollback journal a report reads for ten seconds. Bob wants to buy a book in the meantime. What changes if the file is switched to WAL?

* [ ] Nothing, a report never stops a writer in SQLite
* [ ] Several people can now write at the same time
* [ ] The report now waits until Bob has finished
* [x] Bob no longer has to wait for the report

> **Explanation:** With the journal there is only one version of each page, so nobody can finish writing while somebody is reading. In WAL mode the new page goes into a second file, and the report goes on reading the old one. Still only one can write at a time, in the whole file.

#### Q. A program with SQLite begins a transaction, writes the order, waits 2 seconds for the card terminal, and commits. The shop has four tills. How many orders per minute can it sell at most?

* [x] 30, whatever the number of tills
* [ ] 120, one for each till every two seconds
* [ ] 240, two for each till every second
* [ ] Thousands, since a commit takes half a millisecond

> **Explanation:** Whoever writes has the whole file for themselves until the commit, and that is $60/2 = 30$ times per minute. Without the waiting a transaction holds the file for about half a millisecond, and even ten orders per second would hardly ever meet. The limit of SQLite is seldom the number of orders, but a program that does something else while it holds the file.

#### Q. A program opens the shop's SQLite file, and `PRAGMA foreign_keys = ON` was set yesterday by another connection. It inserts an order for customer 99, who does not exist. What happens?

* [ ] The order is refused, since the setting is stored in the file
* [ ] The order is refused at the next `COMMIT`
* [x] The order is accepted, the setting was for that connection
* [ ] The order is accepted, SQLite knows no foreign keys

> **Explanation:** The journal mode `WAL` is remembered in the file, but `foreign_keys`, `synchronous` and `busy_timeout` are forgotten with the connection. So a program should open the file in exactly one place, which sets all of them.

#### Q. In MySQL the table `visits` was created with `ENGINE = MyISAM`. What is in it after these commands?

```sql
START TRANSACTION;
INSERT INTO visits (page) VALUES ('/books/10');
ROLLBACK;
```

* [ ] Nothing, the row was undone
* [x] The row, with only a warning about it
* [ ] Nothing, the `INSERT` was refused
* [ ] The row, but only until the next restart

> **Explanation:** In MySQL each table has a storage engine, and MyISAM knows no transactions. The rollback cannot undo anything and gives the warning 1196. MyISAM has no foreign keys and must be repaired by hand after a crash. Use InnoDB, the default, and look into `information_schema.tables` for old tables.

#### Q. A login page in MySQL passes on the number 0 instead of an email address. What does this query count in the shop with Alice, Bob and Carol?

```sql
SELECT count(*) FROM customers WHERE email = 0;
```

* [ ] 0, nobody has this address
* [ ] An error about the types
* [ ] 1, the first customer
* [x] 3, all customers

> **Explanation:** MySQL turns the text into a number to compare it, and a text that does not begin with a digit becomes 0. The program takes the first row and greets the stranger as Alice. PostgreSQL refuses with "operator does not exist: character varying = integer". Check the type of what comes from outside, and send texts as texts.

#### Q. A MySQL server has a buffer pool of 32 MB, and the table of orders has 76 MB. On ordinary days no page is missing in memory. On the day of the inventory two of three lookups have to go to the disk. Why?

* [ ] The inventory changes rows, which empties the buffer pool
* [ ] The inventory uses more connections than usual
* [x] The inventory asks for all orders, not only the recent ones
* [ ] The inventory reads without an index on the order number

> **Explanation:** Usually the shop looks at the last month, 5% of the table and 4 MB. If every order is equally likely, about $1 - 32/76 = 0.58$ of the pages are missing, and 0.67 were measured. What counts is the working set, not the size of the database. With 100 microseconds per page and 10 for the rest, 1% of misses is hardly noticed, and 79% makes a lookup nine times as slow.

#### Q. With its default settings MySQL waits for the disk twice for a commit of a single customer, PostgreSQL once. What are the two waits for?

* [ ] For the table and for its secondary indexes
* [ ] For the primary key and for the undo log
* [ ] For the order and for the answer of a replica
* [x] For the redo log and for the binary log

> **Explanation:** InnoDB repairs its pages with the redo log, and replicas and point-in-time recovery read the binary log. Both must agree after a crash, so the transaction is prepared in the first and then decided by the second. Many customers at the same time share the waits. `sync_binlog = 0` or `innodb_flush_log_at_trx_commit = 2` avoids them and risks the last second of orders.

#### Q. On a PostgreSQL server with 80 connections somebody ends one hanging session with `kill -9` on its process. What happens to the other 79?

* [ ] Nothing, each connection has a process of its own
* [ ] They wait until the locks of the dead process expire
* [x] They are all cut off, and the server recovers
* [ ] They go on reading, but writing is refused until a restart

> **Explanation:** The dead process may have been writing into the shared memory, so the server trusts nothing in there. It ends all others, throws the memory away and recovers from the log. Confirmed orders are safe, open transactions are lost. `SELECT pg_terminate_backend(pid)` asks the process to leave in an orderly way.

#### Q. PostgreSQL numbers its transactions with 32 bits, and a row must not become older than about 2.1 billion of them. What prevents old orders from disappearing?

* [ ] The counter starts again at 1 after every restart
* [x] `VACUUM` marks old rows as frozen, which means visible forever
* [ ] Old rows are written anew once a year with a new number
* [ ] Since version 14 the numbers have 64 bits on the disk

> **Explanation:** With 100 changing transactions per second the limit would come after 249 days, so autovacuum does this all the time. A transaction that has been open for weeks or a forgotten replication slot holds it up. Then the server refuses new changes three million numbers before the end. Set an alarm at `age(datfrozenxid)` above 500 million.

#### Q. In PostgreSQL Bob changes the price of book 20 and has not committed yet. Two versions of the row now lie in the table. How does Alice's query know which one to show?

* [ ] It takes the newer one and waits for Bob's commit
* [ ] It takes the one that stands first in the page
* [ ] It asks the log for the last confirmed price
* [x] It compares the numbers in the rows with its snapshot

> **Explanation:** Each version carries `xmin`, the transaction that wrote it, and `xmax`, the one that replaced it. A version is visible if its `xmin` counts as past and its `xmax` does not. Bob's number is still on the list of running transactions, so his version is not visible, and the old one is. Nobody has to wait, and `VACUUM` later removes what nobody can see any more.

#### Q. In MongoDB `explain("executionStats")` for the orders of Alice shows the values below, for a collection without further indexes. What should you do?

```text
COLLSCAN   keys examined: 0   documents examined: 1000000   returned: 7
```

* [ ] Nothing, the answer came from memory
* [x] Create an index on the customer's number
* [ ] Shard the collection by the date
* [ ] Shorten the field names of the documents

> **Explanation:** `COLLSCAN` has read every document to return seven. With an index the plan shows `IXSCAN` and `FETCH`, and seven documents are examined. In the measurement of the note the lookups became about a hundred times as fast. Compare the examined and the returned numbers in every plan.

#### Q. In MongoDB 955,369 of a million orders are completed. After `db.orders.createIndex({status: 1})` the query for all completed orders is slower than before. Why?

* [ ] The index has to be sorted again for each query
* [ ] An index on a text is not used for equality
* [ ] The index keeps the documents locked while it is read
* [x] It fetches nearly all documents one by one

> **Explanation:** Reading the collection from beginning to end was about two times as fast. PostgreSQL would have estimated the number of rows and read the table, while MongoDB takes the only index that fits. A partial index with `partialFilterExpression: {status: "open"}` serves the 15,000 open orders, and is a fortieth of the size.

#### Q. A MongoDB server was started on a test machine with `mongod --dbpath data` and nothing else. Ordinary inserts work, but every transaction fails with an error. What is the smallest remedy?

* [x] The option `--replSet`, a set may have a single member
* [ ] Three servers, since a replica set needs a majority
* [ ] The Enterprise edition, since Community has no transactions
* [ ] A validator on the collections that take part

> **Explanation:** Transactions and change streams use the log of a replica set. One member with `rs.initiate()` is enough for them on a test machine. For a shop that must not stand still take three, so that two can elect a new primary when one fails.

#### Q. In Neo4j the author Ada is already in the graph, and the book is not. What does this command do?

```cypher
MERGE (:Author {name: 'Ada'})-[:WROTE]->(:Book {title: 'Notes'})
```

* [x] It creates a second Ada, the book and the relationship
* [ ] It creates the book and links it to the Ada who is there
* [ ] It creates nothing, since Ada already exists
* [ ] It reports an error, since only half of the pattern exists

> **Explanation:** `MERGE` looks for the whole pattern, and an Ada who has written these Notes does not exist. Use one `MERGE` for each node and a third for the relationship between them. With a constraint for unique names the mistake becomes an error, and two programs can no longer create the same node at the same moment.

#### Q. In Neo4j eight clients sell the last copies with `MATCH (b:Product {product_id: 20}) WHERE b.stock > 0 SET b.stock = b.stock - 1`. More copies are sold than there were. What went wrong?

* [ ] The subtraction is not atomic in Neo4j
* [x] The check reads without locking the node
* [ ] Neo4j confirms transactions before they are complete
* [ ] The index on `product_id` was out of date

> **Explanation:** Several clients see the last copy, and then they subtract neatly one after the other. The manual recommends writing something to the node first, for a write takes the lock, and checking afterwards. In PostgreSQL the `UPDATE ... WHERE stock > 0` is safe, because the condition is checked again after waiting.

#### Q. A program moves from PostgreSQL to SQL Server on a server of its own, with the default settings. Bob has changed a price and not committed. Alice wants to read it, both at `READ COMMITTED`. What does she get in SQL Server?

* [ ] The old price at once, as in PostgreSQL
* [ ] The new price, which may still be undone
* [x] Nothing, she waits until Bob has finished
* [ ] An error, which her program must catch

> **Explanation:** SQL Server reads with shared locks by default, so readers and writers wait for each other. `ALTER DATABASE shop SET READ_COMMITTED_SNAPSHOT ON` makes it read old versions, as Azure SQL Database does from the beginning. `NOLOCK` also avoids the waiting, but shows prices that may never be confirmed.

#### Q. In SQL Server a script begins a transaction, copies order 101 into the archive, deletes it from `orders` and commits. The copy fails because of a duplicate key. What happens with the default settings?

* [x] The order is deleted, and the rest is committed
* [ ] The transaction is undone, and the order stays
* [ ] The script stops, and the transaction stays open
* [ ] The commit fails, because a statement has failed

> **Explanation:** Such an error undoes only its own statement, and the script goes on. `SET XACT_ABORT ON` at the beginning turns it into the end of the whole transaction. MySQL behaves in the same way, while PostgreSQL accepts nothing more after an error until the rollback.

#### Q. A page with the sales of a book in SQL Server is slow for all books on Tuesday, and fast again after a restart. Nobody has changed anything. What is the most likely cause?

* [ ] The statistics are deleted at every restart
* [ ] The index was rebuilt during the restart
* [ ] The log was full and was emptied by the restart
* [x] The plan was made for quite another book

> **Explanation:** The server keeps the plan that it made for the first value. An index is right for a book with few sales, but for the bestseller it touched 444,000 pages where the whole table has 5,000. The Query Store shows which plans a query has had. An index that contains everything the query needs is right for both kinds of books.

#### Q. In Redis a program counts login attempts with `INCR tries:alice` and, at the first attempt, sends `EXPIRE tries:alice 60`. It dies between the two commands. What are the consequences for Alice?

* [x] The counter never expires, and one day she is locked out
* [ ] The next attempt sets the expiry, so she waits a minute more
* [ ] None, Redis undoes the `INCR` when the client is gone
* [ ] The counter disappears at once, and the limit is not applied

> **Explanation:** The expiry is set only when the counter becomes 1, and that moment has passed. `TTL` returns -1. Counter and expiry have to be one action, with a small Lua script or, since version 8.8, with `INCREX`.

#### Q. What is in Redis after these commands? The stock was 5, and `cart:1` is a hash.

```redis
SET stock:10 5
HSET cart:1 20 1
MULTI
DECR stock:10
INCR cart:1
RPUSH to_pack 104
EXEC
```

* [ ] Stock 5 and no order to pack, the group was undone
* [ ] Stock 4 and no order to pack, it stopped at the error
* [x] Stock 4 and order 104 to pack, only `INCR` has failed
* [ ] Stock 5 and order 104 to pack, the `DECR` came too early

> **Explanation:** `EXEC` promises that nobody comes in between, but an error in the middle undoes nothing and stops nothing. Only a command that is wrong before it runs, for example without an argument, makes `EXEC` refuse the group. If the program has to decide something in between, use a Lua script that checks first and writes afterwards.

#### Q. Redis runs as delivered. The shop has stored 20 confirmed orders in it during the last minute, and the process is killed with `kill -9`. How many are there after the restart?

* [x] None of them
* [ ] All of them
* [ ] All but the last second's
* [ ] About half of them

> **Explanation:** As delivered, Redis only writes a picture of its memory now and then: after an hour if one key has changed, after five minutes for 100 changes, after a minute for 10,000. With `appendonly yes` the orders survive a dead process, and a power failure can cost the last second. `appendfsync always` closes this gap too, and makes each write several times slower.

#### Q. Redis has `maxmemory 10mb` and no other setting about it. The memory is full, and the shop writes another entry of its cache. What happens?

* [ ] The entry that was not used for the longest time is removed
* [x] The command is refused with an error
* [ ] The oldest entries are written to the disk
* [ ] The entry with the shortest lifetime is removed

> **Explanation:** The default rule is `noeviction`. That is right for data that exist nowhere else, but not for a cache, which should have `allkeys-lru` or `allkeys-lfu`. Without any `maxmemory` Redis grows until the operating system kills it.

#### Q. The books in Cassandra have the numbers 10, 20 and 30. What does `UPDATE products SET stock = 7 WHERE product_id = 77;` do?

* [ ] It reports an error, there is no such book
* [ ] It changes nothing and reports 0 rows
* [ ] It waits until book 77 is inserted
* [x] It creates a row 77 that has only a stock

> **Explanation:** A write is accepted without reading what was there before, so `INSERT` and `UPDATE` are the same thing. That makes writing cheap on any size of table. `UPDATE ... IF EXISTS` looks first, but needs several rounds of messages between the servers.

#### Q. In Cassandra a warehouse keeps a list of orders to pack and deletes each when it is packed. The list is always short, but reading it becomes slower and finally fails. Why?

* [ ] The partition has too many live rows
* [x] A read passes the marks of deleted orders
* [ ] Deleted orders stay in the commit log forever
* [ ] Each deletion locks the partition for a while

> **Explanation:** A file is never changed, so a deletion writes a tombstone, and it stays for ten days by default. That is long enough to reach a server that was away. Otherwise that server would bring the deleted order back. Cassandra warns from 1,000 tombstones per read and gives up at 100,000. A queue is the classic thing not to build with it.

#### Q. In Cassandra the servers put the time on each change, and the clock of one is five seconds behind. Alice changes her address on another server, and two seconds later once more on this one. Which address is valid in the end?

* [ ] The second one, it arrived later
* [ ] Both, and the reader has to choose
* [x] The first one, it has the later time
* [ ] Neither, the conflict is an error

> **Explanation:** Each value carries the time at which it was written, and the later time wins, wherever it comes from. The second change is confirmed and loses, without a message. So the clocks must be synchronized, and ordinary writes are not suited for the last copy of a book. For that there is `IF stock = 1`.

#### Q. In OpenSearch the field `title` has the type `text`. The query `term` for "Database Basics" finds nothing, although the book is there. Why?

* [x] The index holds only `databas` and `basic`
* [ ] The document becomes visible only after a restart
* [ ] The query `term` finds only numbers and dates
* [ ] The score of the book is too low for the list

> **Explanation:** An analyzer cuts the title into words, writes them in small letters and removes the endings. `term` looks for the value as it is, while `match` sends the question through the same analyzer. For values that are compared or counted as a whole, such as a status or an order number, there is the type `keyword`.

#### Q. The shop sends 500 books to OpenSearch in one `_bulk` request and gets the status 200. What does it know now?

* [ ] All 500 are stored, or the status would be 400
* [ ] All 500 are stored and visible to searches
* [ ] None is stored until the next refresh
* [x] Nothing yet, it has to look at the field `errors`

> **Explanation:** A bulk request is no transaction. In the note one book had a wrong date and was missing, while the rest were stored and the answer was 200. New documents also become visible to searches only with the next refresh, once per second by default. So the original stays in PostgreSQL or MySQL, and the index is a copy that can be rebuilt.

#### Q. In ClickHouse a table with 1.8 million order lines has `ORDER BY (order_id, line_number)`. The owner always asks for the sales of one book. How is this made fast?

* [ ] With an ordinary B-tree index on `product_id`
* [ ] With a partition for each order
* [ ] With one `INSERT` for each order line
* [x] With a table that is sorted by the book first

> **Explanation:** The rows lie in the order of `ORDER BY`, and the index only knows the first key of every 8,192 rows. Sorted by the order number, book 20 can be anywhere, and 14.6 MB are read. Sorted by the book it is 131 kB. The total of a single order is then the expensive question.

#### Q. In ClickHouse `products` was created with `ENGINE = MergeTree PRIMARY KEY product_id`. A program inserts book 10 twice, because the connection broke. What is in the table?

* [ ] Book 10 once, the second insert was refused
* [ ] Book 10 once, the second one has replaced the first
* [x] Book 10 twice, the key only describes the order
* [ ] Book 10 twice, but only until the next restart

> **Explanation:** To refuse the second row, the server would have to look for the first one at every insert, and its sparse index cannot do that cheaply. `ReplacingMergeTree` throws older rows away while it merges files, and nobody knows when. Ask with `FINAL`, or write queries that do not mind duplicates.

#### Q. A CockroachDB cluster must survive the loss of a whole region, and the nearest other region is 65 ms away, there and back. Thousands of customers buy the same bestseller. How many copies per second can be sold from one row?

* [ ] About 1,000, the commits share the way
* [x] About 15, one sale after the other
* [ ] About 65, one for each millisecond
* [ ] As many as there are servers

> **Explanation:** The row is locked until a majority has confirmed the commit, and for that a message must go to another region and back: $1/0.065 \approx 15$. More servers do not change it. A thousand sales of a thousand different books are no problem. The stock of a bestseller can be divided over ten rows.

#### Q. The shop has its only server in the United States, and customers in Europe wait too long. Would a distributed SQL database help?

* [ ] Yes, each server can then confirm every order by itself
* [ ] Yes, reading and writing then happen at the nearest copy
* [x] Only if European orders have their leader in Europe
* [ ] No, such databases can only run within one building

> **Explanation:** Light needs about 60 ms to Europe and back. If the leader of the rows stays in the United States, every statement still makes the trip, and a transaction of four statements makes four. Orders of European customers can have their leader in Europe. The stock of one book that both continents need has no place that is near to all.
