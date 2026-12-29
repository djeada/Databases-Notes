# Databases on Google Cloud

A chain of bookshops has moved its sales into BigQuery. It has a billion order lines, a report takes a few seconds, and nobody had to set up a server. An apprentice puts the report on the screen in the hall and lets it refresh every minute. At the end of the month the bill says 6,000 dollars. Storing all the data has cost one dollar and twenty cents.

How that comes about, and how the same screen costs nothing, is the main thing to know about Google's services, because their most famous one does not rent you a computer. It sells you reading. Nothing in this note was run. It rests on Google's documentation and price pages as they were on 29 December 2026, and each statement links to the page that it comes from.

## Who is who

| Service | What it is | The note about it |
|---|---|---|
| [Cloud SQL](https://docs.cloud.google.com/sql/docs/postgres/introduction) | PostgreSQL, MySQL or SQL Server on a rented server | [PostgreSQL](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/03_postgresql.md), [MySQL](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/02_mysql.md) |
| [AlloyDB](https://docs.cloud.google.com/alloydb/docs/overview) | PostgreSQL on a storage of Google's own, which can also keep columns in memory for reports | [rows and columns](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/02_row_based_vs_column_based_databases.md) |
| [Spanner](https://docs.cloud.google.com/spanner/docs/overview) | a distributed SQL database, also with the dialect of PostgreSQL | [distributed SQL](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/14_distributed_sql.md) |
| [Firestore](https://docs.cloud.google.com/firestore/docs/editions-overview) | documents, in one edition also with the commands of MongoDB | [document modeling](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/05_document_modeling.md) |
| [Bigtable](https://docs.cloud.google.com/bigtable/docs/overview) | a huge sorted map from keys to rows, a relative of Cassandra | [wide columns](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/07_wide_column_modeling.md) |
| [Memorystore](https://docs.cloud.google.com/memorystore/docs/valkey/product-overview) | Valkey, the free offshoot of Redis | [Redis](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/10_redis.md) |
| [BigQuery](https://docs.cloud.google.com/bigquery/docs/storage_overview) | a warehouse that stores by columns | [data warehousing](https://github.com/djeada/Databases-Notes/blob/main/notes/13_big_data/01_data_warehousing.md) |
| [Managed Service for Apache Spark](https://docs.cloud.google.com/dataproc/docs/concepts/overview) | Spark and Hadoop clusters, until recently called Dataproc | [Spark](https://github.com/djeada/Databases-Notes/blob/main/notes/13_big_data/03_spark_sql.md) |

For a shop like ours the first line is enough. The notes behind the other lines say what must have happened before one of them is worth its trouble.

## What stays with you

For Cloud SQL, Google [takes over](https://docs.cloud.google.com/sql/docs/postgres/introduction) the backups, the failover to a second server, the encryption, the disks and the updates. The tables, the indexes, the queries and the rights remain yours. You cannot become [superuser](https://docs.cloud.google.com/sql/docs/postgres/features), and only the extensions on Google's list can be installed.

"Takes over" has a small print, and it is worth reading before the first bad day.

The second server is an option and [doubles the price](https://docs.cloud.google.com/sql/docs/postgres/high-availability). When it takes over, all connections are closed, and it takes about a minute until new ones succeed. Your application has to survive that minute.

A version of PostgreSQL that its developers no longer support goes on running, but since May 2025 it [costs extra](https://docs.cloud.google.com/sql/docs/postgres/extended-support), without anybody having to agree, and after three years it is upgraded whether your application is ready or not.

And the backups belong to the server. Whoever deletes the server [deletes them too](https://docs.cloud.google.com/sql/docs/postgres/delete-instance), unless a final backup is taken or they were told to stay. Google's customer service can bring them back [for four days](https://docs.cloud.google.com/sql/docs/postgres/backup-recovery/backups). A whole project that has been shut down is gone [after 30 days](https://docs.cloud.google.com/resource-manager/docs/creating-managing-projects). A copy in another place, under another account, remains [your own work](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/01_backup_and_recovery_strategies.md#a-place-that-the-accident-cannot-reach).

Spanner and Bigtable have a trap of a different kind. They divide the rows among many servers by ranges of the key. If the key is a number or a date that only grows, [all new rows go to one server](https://docs.cloud.google.com/spanner/docs/schema-design), and the others watch. You pay for a cluster and get one computer. The order number of our shop, a perfectly good key in PostgreSQL, would be a mistake there. The remedies are the same as for [any table divided by range](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/03_sharding.md).

## What a question costs

BigQuery charges [6.25 dollars per TiB](https://cloud.google.com/bigquery/pricing) that a query reads, and the first TiB of each month is free. (A TiB is $2^{40}$ bytes, ten percent more than a terabyte.) What counts is not the compressed size on the disk. A date and an integer count [8 bytes each](https://docs.cloud.google.com/bigquery/docs/reference/standard-sql/data-types), however small the number is.

The report of the note on data warehousing needs three columns of the sales: the day, the book and the turnover. For our own shop with its 1.74 million completed order lines that is 42 MB. The free TiB is enough for 26,000 such reports a month. For a small shop BigQuery costs practically nothing.

The chain has a billion lines:

$$
\frac{10^9\cdot3\cdot8}{2^{40}}\cdot6.25=0.136\ \text{dollars}
$$

for one report. That is a fair price if the owner asks five times a day. But a month has 43,800 minutes, and the screen in the hall asks in every one of them, which makes 5,969 dollars.

![Cost per month of a report that runs every minute, against the number of order lines on logarithmic axes. If it reads three whole columns, the chain with a billion lines pays 5,969 dollars. If it reads one month of 36, it pays 160. Our own shop pays 4 dollars. A fixed computing capacity costs 1,460 dollars at any size](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/12_database_engines/08_gcp_services_cost.svg)

There are three ways out. If the screen shows only the current month, the table can be [divided by month](https://docs.cloud.google.com/bigquery/docs/partitioned-tables). BigQuery then skips the other 35 of our three years, and 160 dollars remain. This is the same saving as with [folders in a data lake](https://github.com/djeada/Databases-Notes/blob/main/notes/13_big_data/04_data_lakes_and_lakehouses.md), and like there it works only if the query has a condition on the day.

Better, somebody writes the sums into a small table once an hour, and the screen reads that one. Each query counts for [at least 10 MB](https://cloud.google.com/bigquery/pricing), so a month of minutes adds up to 0.42 TiB. That is within the free part. The hourly refresh reads the whole columns 730 times and costs 93 dollars, or, with a table divided by month, next to nothing.

Or one stops paying by the byte and rents computing capacity, in units called slots. The smallest amount, 50 slots, costs [2 dollars per hour](https://cloud.google.com/bigquery/pricing) or 1,460 dollars a month if it runs all the time. The bill can then no longer explode, but whether 50 slots are finished with 24 GB within a minute has to be tried.

If the same query is asked again and the table has not changed, the answer comes [from a cache](https://docs.cloud.google.com/bigquery/docs/cached-results) and is free. So the apprentice saw no costs when he tried it out at night. During the day new sales arrive all the time, and the cache is of no use.

Two settings belong into every new project, before the first query. The [maximum bytes billed](https://docs.cloud.google.com/bigquery/docs/best-practices-costs) of a query makes it fail instead of becoming expensive. And the limit for a project and day stands at [200 TiB](https://docs.cloud.google.com/bigquery/quotas), which are 1,250 dollars. Set it to what you are willing to lose in a day.

The prices are those for the United States. As with every cloud, what leaves it costs as well: a TiB of book covers sent to customers [about 120 dollars](https://cloud.google.com/vpc/network-pricing).

## Questions

<details>
<summary>1. Somebody wants to see what the sales table of the chain looks like and types <code>SELECT * FROM fact_sales LIMIT 10</code>. What does it cost?</summary>

The table has seven columns of 8 bytes, so 56 GB are read and 32 cents are charged. The `LIMIT` cuts the answer, [not the reading](https://docs.cloud.google.com/bigquery/docs/best-practices-costs). In PostgreSQL the same query reads a single page. The preview in the console shows a few rows for free.

</details>

<details>
<summary>2. The website reads its orders from Firestore, 0.03 dollars for 100,000 documents. A page shows a customer "You have 480 orders" and the last ten of them. The program fetches all 480 and counts. What is wrong with it?</summary>

It pays for 480 documents per view, though ten are shown. For a million views that is 144 dollars. A `count()` is charged [one read for up to 1,000 index entries](https://cloud.google.com/firestore/pricing), so together with a query for ten documents the page costs a dozen reads, and the million views less than 4 dollars. In a database that charges by the document, the bill shows how well the queries fit the model.

</details>

<details>
<summary>3. The chain's star schema declares <code>order_id, line_number</code> as the primary key in BigQuery. One night the load runs twice. Does the key help?</summary>

No. BigQuery [does not enforce it](https://docs.cloud.google.com/bigquery/docs/primary-foreign-keys). It believes the declaration and may even use it to simplify joins, so that the results become harder to explain. The load itself must be [safe to repeat](https://github.com/djeada/Databases-Notes/blob/main/notes/13_big_data/06_data_pipelines_orchestration_and_quality.md), for instance by replacing the whole day.

</details>
