# Data Locality, or Which Rows Lie Together

A database never fetches a row. It fetches the page on which the row lies, with some 150 others, and whether those others are of any use decides what a query costs. If the 660 rows of an answer lie side by side, five pages are enough. If they are strewn over the table, it takes hundreds. The rows are the same and so is the index.

This is the thread that connects sorted tables, partitions and shards. All three decide which rows are neighbors, on a page, in a file, or on a server. In this note we arrange the same sales in five ways, put the same four questions to each, and then follow the idea across the network.

## One table, five arrangements

The program [`layouts.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/08_database_performance/layouts.py) writes the 1.8 million lines of all orders into a table `sales`, each with its order, customer, date and book. It does so five times: in the order of time, as a shop writes them, then sorted by customer, then sorted by book. The fourth table is divided into a [partition](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/02_partitioning.md) for each month, and within the month the rows are sorted by customer. The fifth has sixteen partitions, chosen by a hash of the customer. Each has the same four indexes, on the order, the customer, the book and the date. Then the program asks for the sales of one order, one customer, one book and one month, and counts the pages.

<!-- run: postgres big -->
```console
$ python -m layouts
pages read for                     one order  one customer      one book     one month
(rows in the answer)                       4           660         1,204        99,890
by time                                    4           354         1,136           726
by customer                                4             8         1,149         9,881
by book                                    7           649            13         1,226
months, by customer inside                73           108         1,218           637
16 parts by hash of customer              33           286         1,178           770
the whole table has 11,605 pages
```

![A table of five arrangements and four questions, colored by the number of pages. Each arrangement is pale for its own question and dark for the others](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/08_database_performance/10_partitioning_sharding_and_data_locality_matrix.svg)

Take the second column. Noah Brown, customer 4, has bought 660 lines. A page holds 157 of them, so they fit on five pages, and with the three pages of the index that makes the 8 that we see in the table sorted by customer. In the table sorted by time his 360 orders lie wherever they happened to fall. If $k$ things are thrown at random onto $N$ pages, they hit

$$
P=N\left(1-\left(1-\frac1N\right)^{k}\right)
$$

different ones, as derived in the note on [heaps and clustered tables](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/09_clustered_indexes_heap_tables_and_row_locality.md). With $N=11{,}605$ and $k=360$ this gives 354, and 354 were read. Practically every order costs a page of its own.

Now read along the rows. Sorting by customer makes one customer 44 times cheaper and one month 14 times more expensive. Sorting by book brings a book from 1,136 pages to 13 and nearly doubles the cost of the customer. A table can lie in only one order. Whatever we move together, we tear something else apart, and the question for the best arrangement has no answer until somebody says which query matters.

Two entries are free gifts. An order costs four pages in the first two tables, because its lines came in at the same moment and belong to the same customer. And in the table by time a whole month is read almost as cheaply as from the partition made for it, 726 pages against 637. A shop writes its sales in the order of time anyway. As long as nobody shuffles them, an ordinary index on the date finds a month in one piece, or a tiny [BRIN index](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/10_specialized_index_structures.md).

## The compromise

The fourth table is the interesting one. The month is perfect there, and the customer costs 108 pages instead of 354, although the table is not sorted by customer as a whole. There are 36 months, and in each of them his rows lie together on one or two pages. Added to this are two index pages per partition. So with $m$ partitions a customer costs about

$$
m\cdot(2+1)=36\cdot3=108 .
$$

The rough order is by time and the fine order by customer, and both questions profit. The price stands in the first column. The number of an order says nothing about its month, so the database must look into all 36 indexes, and the four pages become 73. Give the query the date as well, and it is cheap again.

The fine order does not come by itself. New sales arrive in the order of time, and only when a month is over can it be sorted once, with [`CLUSTER`](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/09_clustered_indexes_heap_tables_and_row_locality.md) on its partition. This is one of the good reasons for partitions: the finished months stay sorted, because nobody writes to them any more.

The sixteen parts by hash are disappointing on one server. All of Noah's rows lie in one sixteenth of the table, but strewn over it, and 286 pages are hardly better than 354. The formula knows this too: $N=725$ pages in a part and $k=360$ orders give 284. A partition is a fence and not an order. It pays only if a query wants a large part of what is inside. The hash is made for something else, for spreading the work over several machines.

## What a page costs

Why do we count pages and not milliseconds? Because the time is the number of pages times the price of one, and the price depends on where the page lies. If it is in memory, a page costs well under a microsecond, and 354 of them are not worth talking about. If it has to come from an SSD at 100 microseconds, Noah's page takes 35 ms instead of 0.8. From a rotating disk with 8 ms for each jump it would be almost three seconds.

This is why bad locality stays hidden for so long. While the whole table fits into memory, all arrangements are fast. As the shop grows, the memory holds less and less of it, and one day the page "my orders" is slow, although nobody has changed a line. Good locality also makes the memory go further. If the wanted rows lie together, a cached page carries 150 of them, and otherwise one, with 149 passengers.

## Tables that belong together

A join is a question of locality for two tables. An order and its lines are always read together. In our shop they are written at the same moment, so the lines of neighboring orders are neighbors too, and a join over one month reads both tables in one piece.

If you want everything about a *customer* in one place, the lines have to know him. In the shop's schema they do not, they only know their order. The table `sales` has copied the customer and the date into each line. This costs eight bytes per row and is against the rules of [normalization](https://github.com/djeada/Databases-Notes/blob/main/notes/02_database_design/02_normalization.md), but these two values never change once the order is placed. This is the usual price: for rows to lie together, both must carry the key by which they are arranged. MySQL's InnoDB gives the same thing for the asking, if the primary key of the lines begins with the customer. [Document databases](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/05_document_modeling.md) go the whole way and store the order with its lines as one piece.

## Across the network

With [shards](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/03_sharding.md) the neighbors live on the same server, and the difference between near and far is no longer a page but a trip through the network, of perhaps half a millisecond. A join that finds both partners on the same server needs no trip. If the orders are divided by their number and the customers by theirs, the partner of a row is on the same server only by chance, with probability $1/n$. The rest must travel.

There are two ways to organize this. One can divide both tables anew by the common key, and then $(n-1)/n$ of all bytes go through the network. Or each server sends its part of the small table $S$ to all the others, and the large one $L$ stays where it is:

$$
\text{divide anew: }\frac{n-1}{n}(S+L),\qquad \text{copy the small one: }(n-1)\thinspace S .
$$

The factor $n-1$ is in both, so copying is cheaper as long as $n<(S+L)/S$. For the sales by country the shop joins 3.6 MB of customers with 50 MB of orders, and $53.6/3.6=14.9$. With four servers dividing anew moves 40 MB, and copying only 11 MB. With 16 servers it is 50 against 54 MB. And if both tables had been divided by the customer from the beginning, it would be nothing at all.

![Megabytes sent for one join against the number of servers: dividing both tables anew rises quickly to 50 and stays there, copying the small table grows in a straight line and overtakes it at 15 servers, and tables that already lie together send nothing](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/08_database_performance/10_partitioning_sharding_and_data_locality_travel.svg)

But data can also lie together too well. If all sales of a customer live on one server, the largest customer is one server's problem, and if all sales of today lie in one place, all the writing goes there, while the other servers watch. The note on [sharding](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/03_sharding.md) measures both. So one wants together what is *read* together, and apart what is *written* at the same time by many. For a shop the customer is a good key because he satisfies both: he reads his own orders and nobody else's, and there are 50,000 of him.

## How to find the arrangement

Write down the five queries that read the most pages, [pg_stat_statements](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/01_query_optimization_techniques.md) knows them, and beside each the number of rows it returns. Where a query reads about as many pages as rows, its rows are strewn. Then try the cheaper cures first. An [index that contains all columns](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/08_covering_partial_and_expression_indexes.md) of the query is nothing but a second copy, sorted differently, that the database maintains by itself. In our table an index on the customer with quantity and price would answer the second question with a handful of pages and leave the table as it is. A [summary](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/04_materialized_views.md) takes the reports away from it altogether. Only when neither is enough, arrange the table itself, by the key of the one query that matters most.

## Questions

<details>
<summary>1. A sensor table gets one row per minute from each of 1,000 devices, in the order of time, with 100 rows on a page. The usual query wants the last 24 hours of one device. How many pages does it read, and what would you change?</summary>

It wants 1,440 rows. Each minute fills 10 pages with 1,000 rows, and the device has one row among them. So all 1,440 lie on different pages, and it reads 1,440 pages where 15 would do. Partition by day and sort each finished day by device and time. For today, an index on (device, time) that contains the measured value does the same, without touching the table.

</details>

<details>
<summary>2. In the table with 36 months, how many pages does the question for customer 4 read if it is limited to the last three months?</summary>

Only three partitions remain, with about three pages each, so 9. This is less than a tenth of the 108, and nearly as good as the table sorted by customer. If the page "my orders" shows the last three months first, the partitions by month are no disadvantage for it.

</details>

<details>
<summary>3. Two tables of 200 GB each are joined on 10 servers and are divided by different keys. How much travels, and how long does it take if each server can send 1 GB per second?</summary>

Dividing both anew moves $0.9\cdot400=360$ GB. All ten servers send at the same time, 36 GB each, so it takes 36 seconds. To copy one of the tables everywhere would be $9\cdot200=1{,}800$ GB. If the join runs every hour, divide one of the tables by the key of the other for good.

</details>
