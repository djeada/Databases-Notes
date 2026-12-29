# Databases Notes

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](license)

A small bookshop has three customers, three books and four tables. In 113 notes it learns what every shop learns sooner or later: that two people can buy the same last copy, that a backup is worth nothing until somebody has restored it, and that the slow page needs one index and not a new database.

![Alice and Bob both read that one copy is left. Both calculate, both write zero, and both get the book](assets/07_concurrency_control/04_double_booking_problem_race.svg)

*Both read "1 copy left", and both buy it. In our test 200 customers want 100 books. All 200 get a confirmation, and afterwards the database still shows 89 copies. The repair is one line. From [The Double-Booking Problem](notes/07_concurrency_control/04_double_booking_problem.md).*

What you see below a query is what a real server has answered. The examples run on SQLite, PostgreSQL, MySQL, MongoDB, Redis, Cassandra, Neo4j, ClickHouse, DuckDB, OpenSearch and CockroachDB, and a script repeats them and compares the answers, apart from times and other numbers that change from run to run. SQL Server and the cloud services could not be run here. Their notes say so and link to the official documentation.

## Something Is Wrong

| What you see | Where to look |
| --- | --- |
| Two customers have bought the same last copy | [The Double-Booking Problem](notes/07_concurrency_control/04_double_booking_problem.md#one-statement) |
| The sum is twice as high as it should be | [Joins](notes/03_sql/06_joins_subqueries_and_views.md#the-money-that-was-counted-twice) |
| A query finds nothing, although the rows are there | [Values That Are Missing](notes/03_sql/01_intro_to_sql.md#values-that-are-missing) |
| A page is slow | [Query Optimization](notes/08_database_performance/01_query_optimization_techniques.md#which-statement) |
| There is an index, and the database does not use it | [Indexing](notes/05_storage_and_indexing/05_indexing.md#finding-is-cheap-fetching-is-not), [Column Order](notes/05_storage_and_indexing/07_composite_indexes_and_column_order.md#when-the-first-column-is-missing) |
| One page sends a hundred queries | [N+1](notes/08_database_performance/08_connection_pooling_batching_and_n_plus_one.md#a-hundred-and-one-journeys), [the same in an ORM](notes/14_orm/04_relationship_loading_and_query_performance.md) |
| A statement hangs and does nothing | [Who Is in the Way?](notes/07_concurrency_control/01_shared_vs_exclusive_locks.md#who-is-in-the-way) |
| `deadlock detected` | [Deadlocks](notes/07_concurrency_control/02_deadlocks.md#one-order-for-everybody) |
| No answer came. Was the order saved? | [When No Answer Comes](notes/08_database_performance/05_accessing_database_in_code.md#when-no-answer-comes) |
| Somebody has deleted the wrong rows | [Back to the Moment Before](notes/11_security_best_practices/01_backup_and_recovery_strategies.md#back-to-the-moment-before) |
| I delete rows, and the disk does not get emptier | [Deleting Old Orders](notes/08_database_performance/12_write_performance_vacuum_and_bloat.md#deleting-old-orders) |
| A big table must change while customers are buying | [Database Migration](notes/11_security_best_practices/04_database_migration.md) |
| The cache shows the old price | [The Wrong Copy](notes/08_database_performance/03_database_caching.md#the-wrong-copy) |
| Somebody types SQL into the search box | [SQL Injection](notes/11_security_best_practices/06_sql_injection.md) |
| Everybody recommends a different database | [Choosing a Database](notes/12_database_engines/07_choosing_database.md) |

## Four Surprises

| | |
| --- | --- |
| ![Two order lines and two payments make four rows, and both sums come out as 11000 instead of 5500](assets/03_sql/06_joins_subqueries_and_views_twice.svg) | ![Sales per second rise up to 8 connections and fall to half at 90, while a sale takes longer and longer](assets/08_database_performance/08_connection_pooling_batching_and_n_plus_one_pool.svg) |
| Alice has bought books for 55 dollars and paid 55. The query says 110 for both, so nobody notices. [Joins](notes/03_sql/06_joins_subqueries_and_views.md#the-money-that-was-counted-twice) | With 90 connections the shop sells half as much as with 8. [Connection Pools](notes/08_database_performance/08_connection_pooling_batching_and_n_plus_one.md#why-more-is-less) |
| ![Berlin sells the last copy to Alice while it is cut off. Lisbon sells the same copy to Bob. After the repair Alice's purchase is undone](assets/06_distributed_databases/06_cap_theorem_cut.svg) | ![Longest wait during a change of the table orders. In PostgreSQL a new type stops writers and readers for 1.5 seconds, in MySQL it stops the writers for 42 seconds](assets/11_security_best_practices/04_database_migration_waits.svg) |
| A cable breaks, and Berlin and Lisbon sell the same book. Later the database takes one sale back and tells nobody. [The CAP Theorem](notes/06_distributed_databases/06_cap_theorem.md#the-last-copy) | A new column takes milliseconds in a table with a million orders. A new type stops the shop. [Database Migration](notes/11_security_best_practices/04_database_migration.md#how-long-do-the-customers-wait) |

## The Notes

1. **Introduction.** What a database is for, shown with a list of orders that three small accidents ruin in one day.<br>[Introduction to Databases](notes/01_introduction_to_databases/01_databases_intro.md), [Types of Databases](notes/01_introduction_to_databases/02_types_of_databases.md), [Database Management Systems](notes/01_introduction_to_databases/03_database_management_systems_dbms_.md), [Data Models](notes/01_introduction_to_databases/04_data_models.md), [Glossary](notes/01_introduction_to_databases/05_glossary.md)
2. **Design.** Which tables does the shop need, and which rules keep nonsense out?<br>[Requirements Analysis](notes/02_database_design/01_requirements_analysis.md), [Normalization](notes/02_database_design/02_normalization.md), [Denormalization](notes/02_database_design/03_denormalization.md), [Indexes for a Specific Query](notes/02_database_design/04_indexing_strategies.md), [Data Integrity](notes/02_database_design/05_data_integrity.md)
3. **SQL.** From the first `SELECT` to window functions, always with the result below the query.<br>[Introduction to SQL](notes/03_sql/01_intro_to_sql.md), [Building Tables (DDL)](notes/03_sql/02_data_definition_language_ddl.md), [Changing Rows (DML)](notes/03_sql/03_data_manipulation_language_dml.md), [Who May Do What (DCL)](notes/03_sql/04_data_control_language_dcl.md), [BEGIN, COMMIT, ROLLBACK (TCL)](notes/03_sql/05_transaction_control_language_tcl.md), [Joins, Subqueries, and Views](notes/03_sql/06_joins_subqueries_and_views.md), [Stored Procedures and Functions](notes/03_sql/07_stored_procedures_and_functions.md), [Triggers](notes/03_sql/08_triggers.md), [Hierarchical Data](notes/03_sql/09_hierarchical_data.md), [Aggregate Functions](notes/03_sql/10_aggregate_functions.md), [Window Functions](notes/03_sql/11_window_functions.md)
4. **Transactions.** What happens if the program dies between taking the money and writing the order?<br>[Transactions](notes/04_acid_properties_and_transactions/01_transactions_intro.md), [Atomicity](notes/04_acid_properties_and_transactions/02_atomicity.md), [Consistency](notes/04_acid_properties_and_transactions/03_consistency.md), [Isolation](notes/04_acid_properties_and_transactions/04_isolation.md), [Durability](notes/04_acid_properties_and_transactions/05_durability.md)
5. **Storage and Indexes.** What lies on the disk, down to the byte, and why an index finds one row in a million with four pages.<br>[How Tables and Indexes Are Stored on Disk](notes/05_storage_and_indexing/01_how_tables_and_indexes_are_stored_on_disk.md), [Row Storage and Column Storage](notes/05_storage_and_indexing/02_row_based_vs_column_based_databases.md), [Primary Keys and Other Keys](notes/05_storage_and_indexing/03_primary_key_vs_secondary_key.md), [Database Pages](notes/05_storage_and_indexing/04_database_pages.md), [Database Indexing](notes/05_storage_and_indexing/05_indexing.md), [B-Tree Internals and Page Splits](notes/05_storage_and_indexing/06_btree_internals_and_page_splits.md), [Composite Indexes and Column Order](notes/05_storage_and_indexing/07_composite_indexes_and_column_order.md), [Covering, Partial, and Expression Indexes](notes/05_storage_and_indexing/08_covering_partial_and_expression_indexes.md), [Clustered Tables and Heaps](notes/05_storage_and_indexing/09_clustered_indexes_heap_tables_and_row_locality.md), [Specialized Index Structures](notes/05_storage_and_indexing/10_specialized_index_structures.md), [Index Maintenance and Bloat](notes/05_storage_and_indexing/11_index_maintenance_bloat_and_online_operations.md)
6. **Distributed Databases.** One shop on several servers, and what goes wrong when the cable between them is cut.<br>[Distributed Database Systems](notes/06_distributed_databases/01_distributed_database_systems.md), [Partitioning](notes/06_distributed_databases/02_partitioning.md), [Sharding](notes/06_distributed_databases/03_sharding.md), [Partitioning vs. Sharding](notes/06_distributed_databases/04_partitioning_vs_sharding.md), [Consistent Hashing](notes/06_distributed_databases/05_consistent_hashing.md), [The CAP Theorem](notes/06_distributed_databases/06_cap_theorem.md), [Eventual Consistency](notes/06_distributed_databases/07_eventual_consistency.md)
7. **Concurrency.** Many customers, one copy left.<br>[Shared and Exclusive Locks](notes/07_concurrency_control/01_shared_vs_exclusive_locks.md), [Deadlocks](notes/07_concurrency_control/02_deadlocks.md), [Two-Phase Locking](notes/07_concurrency_control/03_two_phase_locking.md), [The Double-Booking Problem](notes/07_concurrency_control/04_double_booking_problem.md), [Serializable and Repeatable Read](notes/07_concurrency_control/05_serializable_vs_repeatable_read.md)
8. **Performance.** Finding the slow statement, repairing it, and measuring whether it helped.<br>[Query Optimization](notes/08_database_performance/01_query_optimization_techniques.md), [Indexing Strategies](notes/08_database_performance/02_indexing_strategies.md), [Database Caching](notes/08_database_performance/03_database_caching.md), [Materialized Views](notes/08_database_performance/04_materialized_views.md), [Accessing Databases in Code](notes/08_database_performance/05_accessing_database_in_code.md), [Working with Billion-Row Tables](notes/08_database_performance/06_working_with_billion_row_table.md), [Execution Plans and Statistics](notes/08_database_performance/07_execution_plans_statistics_and_cardinality.md), [Connection Pools, Batches, N+1](notes/08_database_performance/08_connection_pooling_batching_and_n_plus_one.md), [Pagination and Large Results](notes/08_database_performance/09_pagination_and_large_result_sets.md), [Which Rows Lie Together](notes/08_database_performance/10_partitioning_sharding_and_data_locality.md), [Benchmarks and Load Tests](notes/08_database_performance/11_benchmarking_load_testing_and_capacity.md), [Write Performance and Vacuum](notes/08_database_performance/12_write_performance_vacuum_and_bloat.md)
9. **Replication.** A second server that follows the first, how far it lags behind, and what is missing when it takes over.<br>[Introduction to Replication](notes/09_database_replication/01_intro_to_replication.md), [Primary and Standby](notes/09_database_replication/02_master_standby_replication.md), [Several Primaries](notes/09_database_replication/03_multi_master_replication.md), [Synchronous and Asynchronous Replication](notes/09_database_replication/04_synchronous_vs_asynchronous_replication.md)
10. **NoSQL.** Keys, documents, wide rows and graphs, each with a question that suits it and one that does not.<br>[Introduction to NoSQL](notes/10_nosql_databases/01_nosql_databases_intro.md), [Types of NoSQL Databases](notes/10_nosql_databases/02_types_of_nosql_databases.md), [Querying NoSQL Databases](notes/10_nosql_databases/03_querying_nosql_databases.md), [CRUD in SQL and in MongoDB](notes/10_nosql_databases/04_crud_in_sql_vs_nosql.md), [Document Modeling](notes/10_nosql_databases/05_document_modeling.md), [Key-Value Modeling](notes/10_nosql_databases/06_key_value_modeling.md), [Wide-Column Modeling](notes/10_nosql_databases/07_wide_column_modeling.md), [Graph Modeling](notes/10_nosql_databases/08_graph_modeling.md), [Consistency, Transactions, Replication](notes/10_nosql_databases/09_consistency_transactions_and_replication.md), [Running Several Databases](notes/10_nosql_databases/10_operating_nosql_and_polyglot_persistence.md)
11. **Operation and Security.** Backups that can be restored, doors that are closed, and moving to a new server while customers are buying.<br>[Backup and Recovery](notes/11_security_best_practices/01_backup_and_recovery_strategies.md), [Database Security](notes/11_security_best_practices/02_database_security.md), [Capacity Planning](notes/11_security_best_practices/03_capacity_planning.md), [Database Migration](notes/11_security_best_practices/04_database_migration.md), [Monitoring and Tuning](notes/11_security_best_practices/05_performance_monitoring_and_tuning.md), [SQL Injection](notes/11_security_best_practices/06_sql_injection.md), [Crash Recovery](notes/11_security_best_practices/07_crash_recovery_in_databases.md), [Identity and Access Control](notes/11_security_best_practices/08_identity_authentication_and_access_control.md), [Encryption, Secrets, and Keys](notes/11_security_best_practices/09_encryption_secrets_and_key_management.md), [Auditing and Data Governance](notes/11_security_best_practices/10_auditing_compliance_and_data_governance.md), [Hardening and Patches](notes/11_security_best_practices/11_database_hardening_and_patch_management.md), [Incidents and Disaster Drills](notes/11_security_best_practices/12_incident_response_and_disaster_recovery_drills.md)
12. **Engines.** One note for each system, about what is special in it and where it ends.<br>[SQLite](notes/12_database_engines/01_sqlite.md), [MySQL](notes/12_database_engines/02_mysql.md), [PostgreSQL](notes/12_database_engines/03_postgresql.md), [MongoDB](notes/12_database_engines/04_mongodb.md), [Neo4j](notes/12_database_engines/05_neo4j.md), [AWS](notes/12_database_engines/06_aws_services.md), [Choosing a Database](notes/12_database_engines/07_choosing_database.md), [Google Cloud](notes/12_database_engines/08_gcp_services.md), [SQL Server](notes/12_database_engines/09_sql_server.md), [Redis](notes/12_database_engines/10_redis.md), [Cassandra](notes/12_database_engines/11_cassandra.md), [Elasticsearch and OpenSearch](notes/12_database_engines/12_elasticsearch_and_opensearch.md), [ClickHouse](notes/12_database_engines/13_clickhouse.md), [Distributed SQL](notes/12_database_engines/14_distributed_sql.md), [Azure](notes/12_database_engines/15_azure_services.md)
13. **Big Data.** Reports over years, streams of orders, and the size at which the large tools begin to pay.<br>[Data Warehousing](notes/13_big_data/01_data_warehousing.md), [Hadoop and HDFS](notes/13_big_data/02_hadoop_and_hdfs.md), [Spark SQL](notes/13_big_data/03_spark_sql.md), [Data Lakes and Lakehouses](notes/13_big_data/04_data_lakes_and_lakehouses.md), [Streaming, Kafka, and Change Data Capture](notes/13_big_data/05_streaming_kafka_and_cdc.md), [Data Pipelines and Data Quality](notes/13_big_data/06_data_pipelines_orchestration_and_quality.md)
14. **Object-Relational Mappers.** What the library sends to the database behind your back.<br>[Introduction to ORM](notes/14_orm/01_introduction_to_orm.md), [ORM Tools](notes/14_orm/02_popular_orm_tools.md), [Schema Migrations](notes/14_orm/03_schema_migrations.md), [Loading Related Objects](notes/14_orm/04_relationship_loading_and_query_performance.md), [The Unit of Work](notes/14_orm/05_transactions_concurrency_and_unit_of_work.md)

If databases are new to you, read chapters 1 to 4 in order. After that, 5 and 7 explain why things behave as they do, and the rest can be read as you need it. Each note ends with a few questions and their answers.

## Try It Yourself

The shop is one small file. With [SQLite](https://www.sqlite.org/download.html) it is open in a minute:

```bash
git clone https://github.com/djeada/Databases-Notes.git
cd Databases-Notes
sqlite3 shop.db < examples/shop.sql
sqlite3 -box shop.db "SELECT name, count(order_id) AS orders
  FROM customers LEFT JOIN orders USING (customer_id) GROUP BY customer_id"
```

- **[Examples](examples)** holds the programs from the notes, and [`big_shop.py`](examples/big_shop.py) makes a shop with a million orders.
- **[Flashcards](notes/quizes.md)**, also as an [app](https://adamdjellouli.com/tools/flash_cards/?category=databases).
- **[Quizzes](quizzes)**, also as an [app](https://adamdjellouli.com/tools/quiz_app/?category=databases).
- **[Scripts](scripts/README.md)** starts the larger databases in containers.

To repeat what a note shows, you need Linux, Python 3.12, [bubblewrap](https://github.com/containers/bubblewrap) and the programs of the databases that the note uses. No server has to be set up. Each note gets fresh ones in a sandbox without a network, and they are gone afterwards.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r tools/requirements.txt

python tools/run_examples.py 07_concurrency_control/04     # run one note and compare
python tools/check_docs.py                                 # links, formulas and figures
```

## Further Reading

- [Database System Concepts](https://amzn.to/4jrbQPX) by Silberschatz, Korth and Sudarshan is the broad textbook, and [Database Systems: The Complete Book](https://amzn.to/4j3Qati) by Garcia-Molina, Ullman and Widom the more detailed one.
- [SQL and Relational Theory](https://amzn.to/42myfag) by C. J. Date is strict about what tables mean.
- [Seven Databases in Seven Weeks](https://amzn.to/3R2vl5c) by Perkins, Redmond and Wilson, and [NoSQL Distilled](https://amzn.to/4i54Oiu) by Sadalage and Fowler, look beyond tables.
- Courses with public material: [CMU 15-445](https://15445.courses.cs.cmu.edu/) and [Cornell CS4320](https://www.cs.cornell.edu/courses/cs4320/).
- Practice in the browser: [PostgreSQL Exercises](https://pgexercises.com/), [SQLZoo](https://sqlzoo.net/wiki/SQL_Tutorial), [SQL Practice](https://www.sql-practice.com/), [DataLemur](https://datalemur.com/sql-interview-questions), and [DB Fiddle](https://dbfiddle.uk/) for a quick try on several databases.

Did you find a mistake, or a sentence that you had to read three times? Please [open an issue](https://github.com/djeada/Databases-Notes/issues). The code and the text are under the [MIT License](license).
