# Databases on AWS

"Let us put the database into the cloud," says the owner of the bookshop, "then nobody has to look after it any more." You open the list of [databases at Amazon](https://aws.amazon.com/products/databases/) and find more than a dozen names, of which hardly one says what it is. Which of them is our PostgreSQL? And is it true that nobody has to look after it?

Nothing in this note was run. It rests on Amazon's documentation and price lists as they were on 29 December 2026, and each statement links to the page that it comes from.

## Old acquaintances

Most of the names hide something that you know from this repository:

| Service | What it is | The note about it |
|---|---|---|
| [RDS](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Welcome.html) | PostgreSQL, MySQL, MariaDB, SQL Server, Oracle or Db2 on a rented server | [PostgreSQL](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/03_postgresql.md), [MySQL](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/02_mysql.md) |
| [Aurora](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/Aurora.Overview.StorageReliability.html) | the upper half of PostgreSQL or MySQL on a storage of Amazon's own, copied to three data centers | [replication](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/02_master_standby_replication.md) |
| [Aurora DSQL](https://docs.aws.amazon.com/aurora-dsql/latest/userguide/what-is-aurora-dsql.html) | a distributed database that speaks PostgreSQL | [distributed SQL](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/14_distributed_sql.md) |
| [DynamoDB](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/Introduction.html) | Amazon's own store for items with a key | [key-value modeling](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/06_key_value_modeling.md) |
| [ElastiCache](https://docs.aws.amazon.com/AmazonElastiCache/latest/dg/WhatIs.html) | Valkey, Redis or Memcached as a cache | [Redis](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/10_redis.md) |
| [MemoryDB](https://docs.aws.amazon.com/memorydb/latest/devguide/what-is-memorydb.html) | the same commands, but as a durable database | the same |
| [Keyspaces](https://docs.aws.amazon.com/keyspaces/latest/devguide/what-is-keyspaces.html) | compatible with Cassandra | [Cassandra](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/11_cassandra.md) |
| [DocumentDB](https://docs.aws.amazon.com/documentdb/latest/developerguide/functional-differences.html) | compatible with MongoDB | [MongoDB](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/04_mongodb.md) |
| [Neptune](https://docs.aws.amazon.com/neptune/latest/userguide/intro.html) | a graph database, understands openCypher | [Neo4j](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/05_neo4j.md) |
| [OpenSearch Service](https://docs.aws.amazon.com/opensearch-service/latest/developerguide/what-is.html) | OpenSearch | [search engines](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/12_elasticsearch_and_opensearch.md) |
| [Redshift](https://docs.aws.amazon.com/redshift/latest/mgmt/working-with-clusters.html) | a warehouse that stores by columns | [data warehousing](https://github.com/djeada/Databases-Notes/blob/main/notes/13_big_data/01_data_warehousing.md) |
| [Athena](https://docs.aws.amazon.com/athena/latest/ug/what-is.html) | SQL on files that lie in S3 | [data lakes](https://github.com/djeada/Databases-Notes/blob/main/notes/13_big_data/04_data_lakes_and_lakehouses.md) |

"Compatible" deserves mistrust. It means that the drivers connect, not that the same program is behind it. Keyspaces has [no aggregate functions and no materialized views](https://docs.aws.amazon.com/keyspaces/latest/devguide/cassandra-apis.html). Aurora DSQL has no temporary tables, and one transaction may change [at most 3,000 rows](https://docs.aws.amazon.com/aurora-dsql/latest/userguide/working-with-postgresql-compatibility-unsupported-features.html). Redshift descends from PostgreSQL and accepts `PRIMARY KEY`, but [does not enforce it](https://docs.aws.amazon.com/redshift/latest/dg/t_Defining_constraints.html): the same order can be in the table twice.

Services also end. Timestream for LiveAnalytics takes [no new customers](https://docs.aws.amazon.com/timestream/latest/developerguide/AmazonTimestreamForLiveAnalytics-availability-change.html) since June 2025. QLDB, a ledger that many older articles and exam questions still recommend, is no longer in the list, and its manual is gone. A PostgreSQL can be carried to another provider, a database that exists only here cannot.

## What you hand over

For RDS, Amazon has written down [who does what](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Welcome.html). The hardware, the operating system, the installation, the patches, the backups and the second server are Amazon's work. One line of that table remains with you: "application optimization". That is short for the tables, the indexes, the slow queries, the roles, and the test whether a backup can really be restored: most of this repository.

Something is taken away as well. On RDS you are not the superuser. The first user has the role [`rds_superuser`](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Appendix.PostgreSQL.CommonDBATasks.Roles.rds_superuser.html), and an extension that needs a real superuser will not work.

## Four surprises

**The second server cannot help.** In a "Multi-AZ instance deployment" a copy in another data center waits for the first server to fail. It [answers no questions](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Concepts.MultiAZSingleStandby.html), although you pay for it. For that you need read replicas or the "Multi-AZ cluster", which is something else. When the first server fails, the change takes [typically 60 to 120 seconds](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Concepts.MultiAZ.Failover.html). All connections break, and the name of the server points to a new address, so a program that remembers the old one goes on failing. Your application must be able to connect again and to repeat.

**The backups hang on the database.** Automatic backups are kept for [at most 35 days](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_WorkingWithAutomatedBackups.BackupRetention.html), and only one day if the server was created by a script that says nothing about it. Whoever deletes the server is asked whether they shall be kept. If not, [they are gone](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_DeleteInstance.html). If the account is closed, everything in it is deleted [after 90 days](https://docs.aws.amazon.com/accounts/latest/reference/manage-acct-closing.html), including the copies that you made yourself. A copy in another account, or outside of Amazon, is still [your work](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/01_backup_and_recovery_strategies.md#a-place-that-the-accident-cannot-reach).

**Old versions cost money.** The support for version 14 of PostgreSQL ends for the world in November 2026 and at Amazon [at the end of February 2027](https://docs.aws.amazon.com/AmazonRDS/latest/PostgreSQLReleaseNotes/postgresql-release-calendar.html). After that a database that was enrolled in "Extended Support" when it was created runs on, for [0.10 dollars per processor and hour](https://aws.amazon.com/rds/postgresql/pricing/). For a small server with two processors that is 146 dollars a month, three times the price of the server itself, and twice that [if it has a standby](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/extended-support-charges.html). Somebody has to plan the [migration](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/04_database_migration.md) in time.

**Some things go in one direction only.** The disk can grow by itself, but [it cannot shrink](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_PIOPS.Autoscaling.html). A server that you have stopped to save money [starts again after seven days](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_StopInstance.html).

## A server or a price per question?

RDS rents you a server by the hour, busy or not. DynamoDB sends a bill for each request. What would our shop pay? From the note on [choosing a database](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/07_choosing_database.md#how-much-is-it-really) we know that it has 6 reads per second in its busiest hour and one write for a hundred reads. To be safe, we take this for the whole month, 730 hours or 2.63 million seconds. The prices are those for Virginia from the official lists of [RDS](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonRDS/current/us-east-1/index.csv) and [DynamoDB](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonDynamoDB/current/us-east-1/index.csv).

A small PostgreSQL server (`db.t4g.medium`, 2 processors, 4 GB) with a standby costs 0.129 dollars per hour, and 20 GB of disk 0.23 dollars per GB and month:

$$
730\cdot0.129+20\cdot0.23=98.77\ \text{dollars}.
$$

DynamoDB takes 0.125 dollars for a million read units and 0.625 dollars for a million write units. A write unit is [1 kB, a read unit 4 kB](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/on-demand-capacity-mode.html), and a read that may be slightly out of date costs half:

$$
2.63\cdot6\cdot\left(\frac{0.125}{2}+\frac{0.625}{100}\right)=1.08\ \text{dollars}.
$$

![Cost per month against the reads per second on two logarithmic axes. RDS is a horizontal line at 99 dollars. DynamoDB rises in proportion, from one dollar at the shop's 6 reads per second, and crosses the line at 547. With a report over the whole table every minute it starts at 134 dollars](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/12_database_engines/06_aws_services_cost.svg)

One dollar against 99. The lines cross at 547 reads per second, day and night. So DynamoDB is cheap for a shop that is mostly asleep, as long as it fetches single items by their key. Suppose somebody wants the best-selling books on a screen, refreshed every minute. DynamoDB has no `GROUP BY`. It must [read the whole table](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/bp-query-scan.html), 200 MB in our case, which is 24,414 units each time and 134 dollars a month for one screen. PostgreSQL does that on the side, at no extra price. DynamoDB pays off when all questions are known, small, and asked by key. And hidden limits come with it: [400 kB per item](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/Constraints.html), and [1,000 writes per second](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/burst-adaptive-capacity.html) for a single popular key.

One more line of the bill is easily forgotten. Data that leave Amazon for the internet cost [0.09 dollars per GB](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AWSDataTransfer/current/us-east-1/index.csv) after [the first 100 GB of the month](https://aws.amazon.com/ec2/pricing/on-demand/). If the shop delivers 1 TB of book covers, that is 81 dollars, almost as much as its database.

For our shop the answer is RDS with PostgreSQL. It costs 98 dollars more than the cheapest solution, and for that one can ask any question, use everything in this repository, and leave.

## Questions

<details>
<summary>1. The owner reads "Multi-AZ, synchronous copy in a second data center" and wants to save the backups. What do you say?</summary>

The copy protects against a broken server. A `DELETE` without `WHERE` reaches it within the same transaction. Against that only a backup helps, from which one can go back to the minute before. The shop needs both.

</details>

<details>
<summary>2. The shop's orders lie in DynamoDB, with the order number as the key. Customers now want to see all their own orders. What does it cost to find them without a new index, and what does the index cost?</summary>

Without an index each such page reads the whole table, 24,414 units or 0.3 cents. At one page per second that is 8,000 dollars a month, and each page takes seconds. A secondary index with the customer as its key makes it a read of a few kB. In return each order is written twice, once into the table and once into the index, and reads from such an index are [always slightly behind](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/HowItWorks.ReadConsistency.html).

</details>

<details>
<summary>3. At 600 reads per second the figure says that RDS is cheaper than DynamoDB. Is that enough to decide?</summary>

No. First, it is the average of the month that counts, and most shops are busy for a few hours only. An average of 600 may mean 3,000 in the evening, and then the question is whether the small server can do that. It has to be bought for the peak, whereas DynamoDB is paid for the sum. Second, the bill of a few hundred dollars is small compared with the working hours of a person who has to rebuild an application for another data model.

</details>
