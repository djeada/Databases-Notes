# Distributed Databases, Replication and NoSQL Quiz

Notes: [Distributed Database Systems](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/01_distributed_database_systems.md), [Partitioning](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/02_partitioning.md), [Sharding](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/03_sharding.md), [Partitioning vs. Sharding](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/04_partitioning_vs_sharding.md), [Consistent Hashing](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/05_consistent_hashing.md), [The CAP Theorem](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/06_cap_theorem.md), [Eventual Consistency](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/07_eventual_consistency.md), [Introduction to Replication](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/01_intro_to_replication.md), [Primary and Standby](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/02_master_standby_replication.md), [Several Primaries](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/03_multi_master_replication.md), [Synchronous and Asynchronous Replication](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/04_synchronous_vs_asynchronous_replication.md), [Introduction to NoSQL Databases](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/01_nosql_databases_intro.md), [Types of NoSQL Databases](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/02_types_of_nosql_databases.md), [Querying NoSQL Databases](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/03_querying_nosql_databases.md), [CRUD in SQL and in MongoDB](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/04_crud_in_sql_vs_nosql.md), [Document Modeling](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/05_document_modeling.md), [Key-Value Modeling](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/06_key_value_modeling.md), [Wide-Column Modeling](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/07_wide_column_modeling.md), [Graph Modeling](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/08_graph_modeling.md), [Consistency, Transactions and Replication](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/09_consistency_transactions_and_replication.md), [Operating NoSQL and Polyglot Persistence](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/10_operating_nosql_and_polyglot_persistence.md)

The shop gets a second server, and then a second kind of database. Ask three things about each design: where does a row live, who has a copy of it, and what happens when a server or a cable fails.

#### Q. The shop has one database server, and many customers only read. Which change helps with which problem?

* [ ] Copies for more writing, sharding for more reading
* [x] Copies for more reading, sharding for more writing
* [ ] Copies and sharding both for more writing
* [ ] Copies for more data, sharding against failures

> **Explanation:** Every copy has to carry out every change, so copies do not make writing faster. If a server manages 10,000 operations per second and 10,000 of them are writes, no number of copies leaves room for a read. Sharding divides the rows, and with them the writes, but a shard is no copy: if its disk dies, its customers are gone.

#### Q. Four servers share a million orders by ranges of the order number: 1 to 250,000 on the first, and so on. Each has exactly a quarter. How many orders per second can the shop take now, compared with one server?

* [ ] About twice as many
* [ ] About four times as many
* [ ] About a quarter as many
* [x] About as many as one server

> **Explanation:** New orders have the highest numbers, so all of them go to the last server, and the other three keep old orders. The same happens with ranges of dates. With a hash of the customer number the busiest server got 25.7% of the new orders, and four servers could do 3.9 times as much as one.

#### Q. The shop is sharded by a hash of `customer_id` over 40 servers. A library joins and places every tenth order. What limits the shop now?

* [x] The one server on which the library lives
* [ ] The hash, which has to be calculated more often
* [ ] The 39 other servers, which have to wait for it
* [ ] Nothing, a hash spreads every load evenly

> **Explanation:** One customer lives on one server. That server has a tenth of all orders and its share of the rest, $0.1 + 0.9/40 = 0.1225$, so the 40 servers manage only about eight times as much as one. Look up your largest single customer before you choose the key.

#### Q. Customers, their orders and the lines of the orders are sharded by `customer_id`. Which question has to be sent to all shards?

* [ ] What did Alice order in December?
* [x] How many copies of *SQL Practice* were sold?
* [ ] What is the total of Alice's order 101, with her number given?
* [ ] Which open orders does customer 47461 have?

> **Explanation:** The three others name the customer, and the router knows the server. A question for all is as slow as the slowest shard. If each is slow once in a hundred times, at least one of 100 is slow with a probability of $1 - 0.99^{100} = 0.63$.

#### Q. Which books sold best on Christmas Eve? The program asks each of four shards for its five best and adds up the answers. What is wrong with the result?

* [x] A book may be missing in the answer of a shard
* [ ] A book that is on two shards is counted twice
* [ ] The shards answer at different moments of the day
* [ ] Nothing, the best of all are the best on each shard

> **Explanation:** In the test the second best book had 128 copies and came out third with 104, because it was only sixth on one shard. To be right, each shard has to send all books that it has sold. Averages have a similar trouble: send the sum and the count.

#### Q. The shop has 100,000 baskets on four cache servers, chosen by `hash(key) % 4`. A fifth server is added, and the rule becomes `% 5`. How many baskets are now looked for on the wrong server?

* [ ] About 20,000
* [ ] About 25,000
* [x] About 80,000
* [ ] None, the hash of a key does not change

> **Explanation:** Only numbers that leave the same remainder for 4 and for 5 stay, and that is 4 of 20. The new server would need only 20,000. With consistent hashing, or with a fixed number of slots that a table assigns to the servers, only about the fifth that the new server needs has to move.

#### Q. In a ring for consistent hashing each server gets 100 places instead of one. What is this good for?

* [x] The servers get more equal shares, and a dead one is replaced by all
* [ ] The servers get more memory, and fewer keys have to be stored
* [ ] The keys are stored 100 times, and none is lost with a server
* [ ] The keys are found faster, since the way around the ring is shorter

> **Explanation:** With one place each, one of four servers had 60,783 of 100,000 baskets and another 306. The spread is about $1/\sqrt{v}$ for $v$ places, 8.6% for four servers with 100. If a server dies, its many small pieces fall to different neighbors, and not all to one.

#### Q. Three servers hold the stock. A cable breaks, and Berlin is cut off from Lisbon and Oslo. Alice in Berlin wants the last copy. The shop wants to be sure that no copy is sold twice. What must Berlin do?

* [ ] Sell the copy, since all three servers have the same data
* [x] Refuse the sale until it can reach another server
* [ ] Sell the copy and mark it with the current time
* [ ] Wait 30 seconds and then sell the copy

> **Explanation:** Perhaps Lisbon has just sold it to Bob, and Berlin cannot know. Waiting does not help, because the cable may be broken for an hour. This is the choice of the CAP theorem, consistent or available, and it exists only while the servers cannot talk to each other. The page of a book may still be shown, even if it is old.

#### Q. Which statement about the letters of the CAP theorem is right?

* [x] C means that all servers together behave like a single one
* [ ] C means that no rule such as a foreign key is violated
* [ ] A means that the service is up for 99.99% of the year
* [ ] P means that the data are divided among several servers

> **Explanation:** The C is not the C of ACID. A asks that every server that runs gives an answer, which is stricter than any contract. P is not a feature that one can leave out, because cables break. So "choose two of three" is misleading: the choice is between C and A, during a cut.

#### Q. A value has five copies. A write counts when three have confirmed it. How many copies must a reader ask to be sure to meet the newest confirmed value?

* [ ] 1
* [ ] 2
* [x] 3
* [ ] 5

> **Explanation:** The two groups must overlap, $R + W > N$, so $R > 5 - 3 = 2$. With $R = 2$ the reader may hit the two servers that know nothing, with a probability of 1 in 10. Three and three is the only choice in which reading and writing both survive the loss of two servers.

#### Q. Alice adds book 10 to her basket on the phone and book 20 on the laptop at almost the same moment, and two servers accept one change each. They merge with "the last writer wins". What does she find?

* [ ] Both books, since both were confirmed
* [x] One book, and no error was reported
* [ ] An empty basket and an error message
* [ ] Two baskets, from which she has to choose

> **Explanation:** The copies agree, so eventual consistency has kept its promise, and a confirmed change is gone. If the basket keeps a set of additions and removals, each with a number of its own, the two versions can be joined without losing anything. Even that cannot protect a rule such as "never below zero".

#### Q. Berlin and Lisbon both count the visitors of a page and add their numbers up later. Some messages between them arrive twice. Which counter is right in the end?

* [ ] Each city sends "+1" for each visitor
* [ ] Each city sends its idea of the total, and the last one wins
* [ ] Each city sends its idea of the total, and the mean is taken
* [x] Each city sends its own number, and the larger of two wins

> **Explanation:** Only Berlin ever raises Berlin's number, and the receiver keeps the maximum for each city. A message that comes twice or late does no harm then, since $\max(a, a) = a$. With "+1" the messages that come twice are counted twice. The total is the sum over the cities.

#### Q. An order is written on server 1, and the stock is reduced on server 2, with two-phase commit. Both have prepared, and the coordinator dies. What do Bob's program and the other buyers of this book notice?

* [ ] Nothing, server 2 rolls back after a timeout
* [x] They wait, because server 2 keeps the lock on the row
* [ ] They buy, because the lock ended with the connection
* [ ] They get an error, because server 2 stops

> **Explanation:** Server 2 has promised that it can still commit, and it does not know the decision. If it rolled back alone, there could be an order without its book. Only somebody who reads the log of the coordinator can end the doubt. In PostgreSQL such transactions stand in `pg_prepared_xacts`, and they survive a restart.

#### Q. A program over a bad line repeats each purchase until it hears that it has worked. How can 200 purchases lead to exactly 200 orders?

* [ ] The program waits longer before it repeats a purchase
* [ ] The program repeats a purchase only if the connection broke
* [ ] The order gets its number from a sequence of the server
* [x] The program numbers each purchase, and the column is `UNIQUE`

> **Explanation:** A broken connection does not tell whether the order was written before. In the test the simple loop made about 11 orders too many. With a number chosen before the first attempt and `ON CONFLICT DO NOTHING`, a repetition does no harm. A number from the server is a new one each time.

#### Q. `orders_by_year` is partitioned by `order_date` in PostgreSQL. Why is `ALTER TABLE orders_by_year ADD PRIMARY KEY (order_id);` refused?

* [ ] A partitioned table cannot have a primary key
* [ ] The key must begin with the partition column
* [x] The key must contain the partition column
* [ ] The key must be created in each partition by hand

> **Explanation:** Each partition has an index of its own, and none covers the whole table. With `(order_id, order_date)` equal keys always land in the same partition, so one search is enough. But two orders with the number 101 and different dates are now allowed, and a foreign key cannot point to the number alone.

#### Q. The shop deletes the 263,588 orders of 2023 from a table partitioned by year in PostgreSQL. What is the difference between `DETACH PARTITION` with `DROP TABLE` and a `DELETE`?

* [x] The first one looks at no row and gives the disk space back
* [ ] The first one deletes row by row, but in several processes
* [ ] The first one can be undone for some days, the second cannot
* [ ] The first one keeps the lines of the orders, the second does not

> **Explanation:** Only entries in the catalog change, kilobytes of log instead of megabytes, and it would hardly be more for a billion rows. The `DELETE` marks each row, and the file stays as large as before. This is the best reason for partitions. Queries by customer become a little slower, because every partition has to be searched.

#### Q. On 2 January 2026 the first order of the year arrives. The table has partitions for 2023, 2024 and 2025 and no default partition. What happens in PostgreSQL?

* [ ] The order goes into the partition of 2025
* [ ] A partition for 2026 is created automatically
* [x] The `INSERT` fails with an error
* [ ] The order is kept in memory until there is a partition

> **Explanation:** "No partition of relation found for row", and the shop stands still on New Year's Day. A job has to create the next partitions early and complain if it fails. A default partition would accept the order, but then the partition for 2026 cannot be created until that row has been moved.

#### Q. PostgreSQL has an asynchronous standby. The primary confirms Alice's order, and its machine burns down before the log has been sent. The standby is promoted. What about the order?

* [x] It is lost, although it was confirmed
* [ ] It is safe, since it was confirmed
* [ ] It is replayed when the standby is promoted
* [ ] It is stored as open and has to be confirmed again

> **Explanation:** By default a commit waits only for the disk of the primary. The loss is about the rate of the orders times the lag: at 40 orders per second and a lag of 2.15 seconds, 85 orders were missing. A synchronous standby prevents it, and each commit then waits for the way there and back.

#### Q. In PostgreSQL `synchronous_standby_names` names one standby, and this standby is switched off. What happens to the next order?

* [ ] It is confirmed after a timeout of ten seconds
* [ ] It fails at once with an error
* [ ] It is confirmed at once, with a warning
* [x] Its `COMMIT` waits until the standby is back

> **Explanation:** PostgreSQL keeps its promise and stops the shop. With two standbys and `ANY 1 (standby1, standby2)` one of them may be missing. MySQL's semisynchronous replication decides the other way: after a timeout, ten seconds by default, it goes on without the replica and tells no customer.

#### Q. A synchronous standby in Sydney follows a primary in Frankfurt, 165 ms for the way there and back at best. What is the largest number of copies of one bestseller that the shop can sell per second, if all sales change the same row?

* [x] About 6
* [ ] About 60
* [ ] About 600
* [ ] As many as there are connections

> **Explanation:** The lock on the row is held until the standby has answered, and $1/0.165 \approx 6$. Different books do not wait for each other. The standby for which a commit waits should be near, though not in the same building, and the distant one can follow asynchronously.

#### Q. Alice places an order on the primary, and the next page asks an asynchronous standby in the same building. After which pause can the shop be sure that her order is there?

* [ ] After 1 ms, the time of the network
* [ ] After 10 ms, the time of a disk
* [ ] After 200 ms, the time of the log writer
* [x] After no fixed pause

> **Explanation:** Usually it takes a millisecond or two, but a long report or an import can make it minutes. A sure way is to ask the primary for the position in its log after the commit, and to read from the standby only when it has replayed that far. Simpler: customers who have just written read from the primary.

#### Q. A standby in PostgreSQL uses a replication slot and has been switched off for days. What happens on the primary?

* [ ] It stops confirming orders after a while, for safety
* [ ] It drops the slot when the standby is late
* [x] It keeps all log files, until its disk is full
* [ ] It sends the log to another standby

> **Explanation:** The slot is a bookmark, and nothing behind it may be deleted. A shop that writes 50 GB of log per hour with 200 GB free stands still after four hours because of a server that nobody uses. Watch the slots, drop those of dead standbys, and set `max_slot_wal_keep_size`.

#### Q. The primary does not answer. The standby is promoted, and an hour later the old primary comes back and accepts orders from programs with the old address. What should have been done first?

* [ ] The old primary should have been backed up
* [ ] The standby should have waited for an hour
* [x] The old primary should have been switched off for sure
* [ ] The standby should have been made synchronous before

> **Explanation:** Now there are two primaries and two orders with the number 106, and nobody gets an error. This is called split brain. "It does not answer" can also mean that only the cable is broken. Making sure that the old server is silent is called fencing, and tools such as Patroni do it with a lock that expires.

#### Q. The shop wants to copy only the tables `products` and `orders` into a server with a newer major version of PostgreSQL, while customers go on buying. What fits?

* [ ] Physical replication, which sends the log
* [ ] A copy of the data folder with `rsync`
* [ ] A standby with `hot_standby_feedback`
* [x] Logical replication, which sends rows

> **Explanation:** The write-ahead log describes changes of bytes on pages, so a physical standby must have the same major version and gets everything. Logical replication sends rows with names and values. It does not bring along `ALTER TABLE` and sequences, so these have to be handled by hand.

#### Q. Berlin and Lisbon each have a PostgreSQL server that takes changes, and both follow each other by logical replication. At the same moment Berlin sets a price to 24 and Lisbon to 26. What do the two servers show afterwards?

* [ ] Both 26, the higher price wins
* [ ] Both 24, the first change wins
* [x] Berlin 26 and Lisbon 24, without any error
* [ ] The old price, since both changes are refused

> **Explanation:** Each makes its own change first and then the one that arrives. A lock in Berlin is not known in Lisbon. PostgreSQL 18 only counts such conflicts. Give each row one home where it is written, or use a cluster such as MySQL's Group Replication, in which the group decides before the commit and one of the two gets an error.

#### Q. A group of servers goes on working only while more than half of its members can agree. How many failures do groups of three, four and five survive?

* [ ] 1, 2 and 2
* [x] 1, 1 and 2
* [ ] 2, 3 and 4
* [ ] 1, 2 and 3

> **Explanation:** More than half of four is three, so the fourth server brings no additional safety, only one more that can fail. The rule makes sure that two parts of a group never both go on, because at most one of them has more than half. Two servers are worse than one here, as both are needed.

#### Q. An order in MongoDB contains its lines, and each line holds a copy of the title. *SQL Practice* gets a new title. The shop has sold it in 9,287 orders. How many documents have to be written if all orders shall show the new title?

* [ ] 1
* [ ] 500
* [x] 9,288
* [ ] 1,000,000

> **Explanation:** The book itself and every order that contains it. In tables it is one row. In exchange the page "my orders" touched 8 pages instead of 77. Decide for each copied field what it means: the price in an old order is history and must not change, the title is usually a shortcut.

#### Q. The reviews of a book are stored in an array inside the MongoDB document of the book. What goes wrong with the bestseller?

* [ ] The reviews can no longer be sorted by date
* [ ] The array is cut off after 1,000 entries
* [ ] The reviews of two customers overwrite each other
* [x] The document grows and is always written as a whole

> **Explanation:** A document may have 16 MB at most, and long before that it is slow. With 60,000 reviews a new one of 160 letters made the server write 15 MB at the next checkpoint, and after 79,565 reviews the limit was reached. Keep the three newest in the book, for example with `$push` and `$slice`, and give the reviews a collection of their own.

#### Q. Alice's order 101 has two copies of book 10 and one copy of book 20. Does this MongoDB filter for "two copies of book 20" find her order?

```javascript
db.orders.find({"items.product_id": 20, "items.quantity": 2})
```

* [ ] No, she has only one copy of book 20 in this order
* [x] Yes, one line has book 20 and one has quantity 2
* [ ] No, a filter cannot look into an array
* [ ] Yes, because the total quantity is above 2

> **Explanation:** Nothing says that both conditions concern the same line. `{items: {$elemMatch: {product_id: 20, quantity: 2}}}` says it. SQL does not have this trap, because a join puts each line into a row of its own.

#### Q. What is left of the book after this command in MongoDB?

```javascript
db.products.replaceOne({_id: 20}, {price_cents: 2600})
```

* [ ] All its fields, with the new price
* [ ] All its fields, and the old price in an additional field
* [x] The number and the price, title and stock are gone
* [ ] Nothing, the command fails without `$set`

> **Explanation:** `replaceOne` puts the new document in the place of the old one. `updateOne({_id: 20}, {$set: {price_cents: 2600}})` changes one field, and `updateOne` is the one that insists on an operator such as `$set`. Replacing suits a program that has read the whole document and owns it.

#### Q. A Cassandra table is declared with `PRIMARY KEY ((customer_id), order_date, order_id)`. Which question can it answer from one place?

* [x] The orders of customer 1 in the year 2025
* [ ] All orders of all customers on 24 December 2025
* [ ] The order with the number 101
* [ ] All orders with the status "open"

> **Explanation:** `customer_id` decides which servers have the rows, and the date sorts them there. Without the customer Cassandra would have to read everything on all servers, and it refuses unless one adds `ALLOW FILTERING`. For the orders of a day one keeps a second table with the date as partition key.

#### Q. Page views are stored in Cassandra with `PRIMARY KEY ((product_id), viewed_at, session_id)`. The bestseller gets a megabyte of views per day. What is the usual remedy, and why?

* [ ] More copies of the partition, so that it can be read in parallel
* [ ] An index on `viewed_at`, so that the views of a month are found faster
* [ ] A shorter `session_id`, so that the partition stays small
* [x] The month in the partition key, so that no partition grows for ever

> **Explanation:** A partition lies on its servers as one piece, and beyond some 100 MB it becomes a burden for repairs and compaction. With `((product_id, month), ...)` the best month had 29 MB. The price: "all views of the year" are now twelve queries.

#### Q. A cart in Redis is stored as one JSON text under `cart:1`. Alice's phone and laptop both read it, add a book and write it back. Then a hash with `HINCRBY cart:1 20 1` is used instead. What is the difference?

* [ ] The hash is encrypted, the text is not
* [x] With the text one of the two books can be lost
* [ ] With the hash the second device has to wait for the first
* [ ] The hash needs three times the memory

> **Explanation:** Whoever reads a whole value, changes it and writes it back can overwrite a change that came in between. With the hash each device sends only its own change, and Redis carries out one command after the other. What is changed separately should be a field of its own.

#### Q. Prices live in PostgreSQL, and a copy is needed in MongoDB for the product pages. The program sometimes dies between the two writes. Which design makes sure that every change arrives?

* [ ] Write to MongoDB first and to PostgreSQL second
* [ ] Write to both at the same time in two threads
* [x] Write the change into an outbox table in the same transaction
* [ ] Write to PostgreSQL and repeat the write to MongoDB on errors

> **Explanation:** The price and the note about it are stored together or not at all. A second program carries the notes over, repeats after a crash, and so delivers at least once. Each change carries its number, and the copy ignores what is not newer. A program that is dead cannot repeat anything, whatever the order of its writes.
