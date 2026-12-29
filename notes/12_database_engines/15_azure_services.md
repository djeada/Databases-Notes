# Databases on Azure

The bookkeeping of the bookshop runs on SQL Server, and it is used from nine to five. So you choose a database on Azure that falls asleep when nobody needs it and costs nothing then. Everyone is pleased. After the first month the bill says 260 dollars, more than for a server that runs day and night. The database had never slept. A little monitoring program had asked it every ten minutes whether it was well.

Nothing in this note was run. It rests on Microsoft's documentation and price list as they were on 29 December 2026, and each statement links to the page that it comes from. First we look at what there is, then at the calculation.

## Three kinds of SQL Server

Microsoft offers its own database in three forms, and the difference is how much of the server you still see.

[Azure SQL Database](https://learn.microsoft.com/en-us/azure/azure-sql/database/sql-database-paas-overview) is a single database without a server that you could touch. Microsoft installs, patches and backs up. There is no version either: it always runs on the newest one, and nobody asks you before it changes. An old application will miss things here. There is [no SQL Server Agent](https://learn.microsoft.com/en-us/azure/azure-sql/database/features-comparison) for nightly jobs, and a query cannot simply join a table of another database. [Azure SQL Managed Instance](https://learn.microsoft.com/en-us/azure/azure-sql/managed-instance/sql-managed-instance-paas-overview) is a whole server with nearly everything that belongs to it, still looked after by Microsoft, and meant for such applications. The third form is SQL Server on a rented Windows or Linux computer, where all the work is yours, as in your own cellar.

For a new application the first is the simplest. What is special about the engine itself, in all three, is told in the note on [SQL Server](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/09_sql_server.md).

## The others

| Service | What it is | The note about it |
|---|---|---|
| [Database for PostgreSQL](https://learn.microsoft.com/en-us/azure/postgresql/overview) and [for MySQL](https://learn.microsoft.com/en-us/azure/mysql/flexible-server/overview) | the free engines on a rented server ("flexible server") | [PostgreSQL](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/03_postgresql.md), [MySQL](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/02_mysql.md) |
| [HorizonDB](https://learn.microsoft.com/en-us/azure/horizondb/overview) | PostgreSQL on a storage of Microsoft's own, new | [replication](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/02_master_standby_replication.md) |
| [Cosmos DB](https://learn.microsoft.com/en-us/azure/cosmos-db/introduction) | a distributed store for documents, with [five levels of consistency](https://learn.microsoft.com/en-us/azure/cosmos-db/consistency-levels) | [eventual consistency](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/07_eventual_consistency.md) |
| [DocumentDB](https://learn.microsoft.com/en-us/azure/documentdb/overview) | compatible with MongoDB | [MongoDB](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/04_mongodb.md) |
| [Managed Redis](https://learn.microsoft.com/en-us/azure/redis/overview) | Redis | [Redis](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/10_redis.md) |
| [Managed Instance for Apache Cassandra](https://learn.microsoft.com/en-us/azure/managed-instance-apache-cassandra/introduction) | Cassandra | [Cassandra](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/11_cassandra.md) |
| [Foundry IQ](https://learn.microsoft.com/en-us/azure/search/search-what-is-azure-search) | a search engine, better known as Azure AI Search | [search engines](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/12_elasticsearch_and_opensearch.md) |
| [Fabric Data Warehouse](https://learn.microsoft.com/en-us/fabric/data-warehouse/data-warehousing) | a warehouse on Parquet files with a Delta log | [data lakes](https://github.com/djeada/Databases-Notes/blob/main/notes/13_big_data/04_data_lakes_and_lakehouses.md) |

The names change often here, and older instructions lead you astray. Azure's DocumentDB has nothing to do with Amazon's service of the same name. "Azure Cache for Redis", which many tutorials still recommend, [will be switched off](https://learn.microsoft.com/en-us/azure/azure-cache-for-redis/retirement-faq) at the end of September 2028. For a warehouse Microsoft now sends newcomers [to Fabric](https://learn.microsoft.com/en-us/azure/synapse-analytics/sql-data-warehouse/sql-data-warehouse-overview-what-is) and no longer to Synapse. So look at the date of a tutorial before you follow it.

## What surprises people

Connections break. When Microsoft patches a server or moves a database, a program that [tries again](https://learn.microsoft.com/en-us/azure/azure-sql/database/high-availability-sla-local-zone-redundancy) hardly notices, and one that does not shows an error to the customer. Writing that is your part of the contract, and a repeated order must not be [entered twice](https://github.com/djeada/Databases-Notes/blob/main/notes/13_big_data/05_streaming_kafka_and_cdc.md).

Backups of a SQL database are made without being asked for and kept [for 7 days, or up to 35 if you wish](https://learn.microsoft.com/en-us/azure/azure-sql/database/automated-backups-overview). A deleted database can be brought back from them. But the databases hang on something called a logical server, which looks like an empty name in the console. Whoever deletes that deletes all databases on it, and [nothing can be recovered](https://learn.microsoft.com/en-us/azure/azure-sql/database/automated-backups-overview), except for long-term backups, which have to be switched on separately. A PostgreSQL server that was deleted can be restored [for five days](https://learn.microsoft.com/en-us/azure/postgresql/flexible-server/how-to-restore-dropped-server), and its backup files [cannot be taken out](https://learn.microsoft.com/en-us/azure/postgresql/backup-restore/concepts-backup-restore) of Azure. If the subscription ends, the data are deleted [after 30 to 90 days](https://learn.microsoft.com/en-us/azure/cost-management-billing/manage/cancel-azure-subscription). For the day on which the account itself is the problem you need a dump [somewhere else](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/01_backup_and_recovery_strategies.md#a-place-that-the-accident-cannot-reach).

And with PostgreSQL the version remains your business. Azure's support for version 14 [ends on 31 January 2027](https://learn.microsoft.com/en-us/azure/postgresql/configure-maintain/concepts-version-policy).

## What does a sleeping database cost?

Back to the bookkeeping. Azure SQL Database can be rented in two ways. "Provisioned" means two processors, all the time, for [0.304 dollars per hour](https://prices.azure.com/api/retail/prices?%24filter=serviceName%20eq%20'SQL%20Database'%20and%20armRegionName%20eq%20'eastus') in the region East US. A month of 730 hours costs 222 dollars.

"Serverless" means that you pay for each second what you use, at 0.522 dollars per processor and hour, and nothing for computing while the database is asleep. But awake and idle is not asleep. It keeps some memory, and [3 GB of memory count as one processor](https://learn.microsoft.com/en-us/azure/azure-sql/database/serverless-tier-billing). A database that may grow to two processors keeps [at least 2.05 GB](https://learn.microsoft.com/en-us/azure/azure-sql/database/resource-limits-vcore-single-databases). So the least that an hour awake can cost is

$$
\frac{2.05}{3}\cdot0.522=0.357\ \text{dollars},
$$

and that is already more than the 0.304 of the machine that is always there. Serverless is no cheaper computer. It is a dearer one that can be switched off.

It falls asleep when there has been no connection [for an hour](https://learn.microsoft.com/en-us/azure/azure-sql/database/serverless-tier-auto-pause-resume). This time can be shortened to 15 minutes. If the office works from nine to five, the database is awake for 9 hours a day, and the month costs 98 dollars. With the question of the monitoring program every ten minutes it is awake for 24, and we have the 260 dollars of the beginning.

![Cost per month against the hours that the database is awake each day. The provisioned server costs 222 dollars. Serverless and nearly idle it costs 98 dollars at 9 hours and 260 at 24, and crosses the server at 20.5 hours. With both processors busy it crosses at 7 hours](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/12_database_engines/15_azure_services_cost.svg)

The figure also shows the other end. If both processors are busy all the time while the database is awake, serverless pays only up to 7 hours a day. Between the two lines lies everything real. As a rule for this size: for an office, a test system or a report once a night take serverless, for a website that has visitors around the clock take the server.

There is a price that is not in the figure. The first one who connects in the morning [gets an error](https://learn.microsoft.com/en-us/azure/azure-sql/database/serverless-tier-auto-pause-resume), and it takes about a minute until the database is awake. The program must know that and try again.

For the smallest cases there is a gift: [100,000 processor seconds a month](https://learn.microsoft.com/en-us/azure/azure-sql/database/free-offer) are free for up to ten databases. At 0.68 processors that is 41 hours awake, enough to learn and to try things out. What the calculation leaves out are the disk, which costs the same in both cases, and the data that go out to the internet, [0.087 dollars per GB](https://prices.azure.com/api/retail/prices?%24filter=serviceName%20eq%20'Bandwidth'%20and%20armRegionName%20eq%20'eastus') after the first 100 GB of a month.

## Questions

<details>
<summary>1. A job of one minute fetches the payments from the bank at every full hour, day and night, and nothing else uses the database. What does serverless cost with a delay of one hour, and what with 15 minutes?</summary>

With one hour it never sleeps, since the next job comes before the hour is over: 260 dollars. With 15 minutes it is awake for about 16 minutes of each hour, or 6.4 hours a day, which makes some 70 dollars. (The pause itself takes [a few minutes](https://learn.microsoft.com/en-us/azure/azure-sql/database/serverless-tier-auto-pause-resume) more, so expect up to 110.) If the job is content with running once a night, it is less than 5.

</details>

<details>
<summary>2. The orders of a chain are to go into Cosmos DB, and somebody suggests the year as the partition key, because all reports are by year. What will happen?</summary>

All new orders have the same year and land in the same partition. It takes [at most 10,000 request units per second and 20 GB](https://learn.microsoft.com/en-us/azure/cosmos-db/concepts-limits), however much you pay for the whole, so that is where the growth ends. And the key [cannot be changed](https://learn.microsoft.com/en-us/azure/cosmos-db/partitioning-overview) afterwards, only by copying everything. The customer number spreads the orders evenly and answers the question that the website asks all day. The reports belong elsewhere.

</details>

<details>
<summary>3. "With Azure SQL Database we no longer need a test system, since Microsoft tests the new versions." Do you agree?</summary>

No. Microsoft tests whether the engine works. Whether your slowest query gets another plan from the new one, only you can see, and because the change comes without an appointment, you will see it in production. Keep the numbers of the important queries, as described in [performance monitoring](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/05_performance_monitoring_and_tuning.md), so that you can tell a change from a feeling.

</details>
