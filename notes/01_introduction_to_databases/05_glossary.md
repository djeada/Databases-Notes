# Database Glossary

On your second day in a new job somebody says in a meeting:

> The primary is at its limit. Since the migration the planner takes a sequential scan on the orders, which throws everything else out of the buffer pool, and the replicas have thirty seconds of lag. We need a covering index, and for the reports a materialized view. Sharding can wait.

Everybody nods. This note is for the evening after such a meeting. It explains the words of these notes in one or two sentences each, always with the bookshop as the example, and says where you find the whole story. Nobody reads a glossary from front to back, but three things at the beginning are worth it: the picture, the words that a database uses for itself, and the words that mean two things. The sentence above is translated at the end.

## Eight words in one picture

![The tables orders and customers with labels: table, row or record, column or field, value, primary key, foreign key, NULL, and an empty text, which is not NULL](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/01_introduction_to_databases/05_glossary_anatomy.svg)

A **primary key** and a **foreign key** are rules about columns. They say that no order number occurs twice, and that each customer number in `orders` exists in `customers`. A **join** is not a rule but part of a question. It uses the two columns to put an order and its customer side by side. An **index** is neither. It is a sorted directory that makes the search quicker. All four have to do with the same numbers, and that is why they are so often mixed up.

You can ask a database about its own words. PostgreSQL knows of the table `orders`:

<!-- run: postgres -->
```sql
SELECT table_catalog AS database, table_schema AS schema, table_name AS "table",
       column_name AS "column", data_type AS type
FROM information_schema.columns WHERE table_name = 'orders';

SELECT conname AS "constraint", pg_get_constraintdef(oid) AS rule
FROM pg_constraint WHERE conrelid = 'orders'::regclass AND contype IN ('p', 'f');

SELECT indexname AS index FROM pg_indexes WHERE tablename = 'orders';
```
```text
 database | schema | table  |   column    |       type
----------+--------+--------+-------------+-------------------
 shop     | public | orders | order_id    | integer
 shop     | public | orders | customer_id | integer
 shop     | public | orders | order_date  | date
 shop     | public | orders | status      | character varying
(4 rows)

       constraint        |                            rule
-------------------------+-------------------------------------------------------------
 orders_customer_id_fkey | FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
 orders_pkey             | PRIMARY KEY (order_id)
(2 rows)

    index
-------------
 orders_pkey
(1 row)
```

The primary key and the index have the same name here. PostgreSQL has built the index by itself, because without it it would have to read the whole table to find out whether a new number is already taken. For the foreign key there is none. If you want one, [you have to create it](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/05_indexing.md).

## Words that mean two things

| Word | One meaning | The other |
|---|---|---|
| database | the data, "the shop's database" | the program, "PostgreSQL is a database". Strictly this is the DBMS |
| schema | the definitions of all tables and rules | in PostgreSQL also a kind of folder for tables, such as `public`. In MySQL another word for database |
| cardinality | in a drawing: how many orders a customer can have | in a query plan: how many rows a step produces |
| consistency | the C in ACID: the rules of the data hold after each transaction | in a distributed system: all copies show the same state |
| partition | a part of a table, such as the orders of one month | a break in the network that cuts servers off from each other |
| primary | the primary key of a table | the server that accepts the changes |
| node | a server in a distributed system | a thing in a graph, such as a customer |
| cluster | several servers that work together | in PostgreSQL also all databases of a single server |
| index | a sorted directory of a table | in Elasticsearch the collection of documents itself |
| column store | values are stored column by column, as in DuckDB | not the same as a wide-column store such as Cassandra, which keeps rows together |
| key | something that identifies a row | in encryption the secret with which data are locked |

If a sentence makes no sense, try the other meaning first.

## Tables and rules

| Term | Meaning |
|---|---|
| table, relation | rows with the same columns, such as `customers`. A database made of them is **relational**, its program an RDBMS |
| data type | what a column may hold and what one can do with it: a whole number, a text, a date |
| constraint | a rule that the database checks at each change |
| `NOT NULL`, `UNIQUE`, `CHECK` | there must be a value; no value twice; a condition must hold, such as `quantity > 0` |
| `NULL` | the mark for "not known" or "does not apply". It is neither zero nor an empty text |
| composite key | a key made of several columns: `(order_id, line_number)` |
| natural, surrogate key | a key that comes from the world, such as an ISBN; a number that was made up ([more](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/03_primary_key_vs_secondary_key.md)) |
| entity, instance, attribute | a kind of thing, a single one of them, a fact about it: customer, Alice, her address |
| ER diagram | a drawing of the entities and of the relationships between them ([more](https://github.com/djeada/Databases-Notes/blob/main/notes/01_introduction_to_databases/04_data_models.md)) |
| optionality | whether a relationship must exist. A customer may have no order |
| conceptual, logical, physical model | what is true in the business; the tables for it; the files and indexes |
| junction table | the table between two others when both sides can have many, such as `order_items` |
| normalization | cutting tables so that each fact stands in one place ([more](https://github.com/djeada/Databases-Notes/blob/main/notes/02_database_design/02_normalization.md)) |
| denormalization | storing something twice on purpose, to read faster ([more](https://github.com/djeada/Databases-Notes/blob/main/notes/02_database_design/03_denormalization.md)) |
| migration | a planned change of the tables, or a move to another system ([more](https://github.com/djeada/Databases-Notes/blob/main/notes/14_orm/03_schema_migrations.md)) |

## Questions in SQL

| Term | Meaning |
|---|---|
| SQL | the language for questions and changes, "Structured Query Language" ([more](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/01_intro_to_sql.md)) |
| dialect | the variety of SQL that a product speaks |
| statement, query | one complete command; one that asks for something |
| DDL, DML, DCL, TCL | the statements that define tables, work with rows, give rights, and begin or end transactions |
| `SELECT`, `INSERT`, `UPDATE`, `DELETE` | read, add, change and remove rows. The four together are also called **CRUD**, for create, read, update, delete |
| `WHERE`, `ORDER BY` | the condition for the rows; the order of the result. Without `ORDER BY` there is no promise about the order |
| join | puts rows of two tables together that belong together ([more](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/06_joins_subqueries_and_views.md)) |
| alias | a short name inside a query, such as `c` for `customers` |
| subquery | a query inside another |
| aggregate, `GROUP BY` | a calculation over many rows, such as `sum(quantity)`; once for each group ([more](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/10_aggregate_functions.md)) |
| window function | a calculation over neighboring rows that keeps every row, such as a running total ([more](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/11_window_functions.md)) |
| view | a query with a name. It is calculated each time |
| materialized view | a query whose result is stored and refreshed from time to time ([more](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/04_materialized_views.md)) |
| procedure, function | a small program stored in the database ([more](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/07_stored_procedures_and_functions.md)) |
| trigger | a program that the database starts by itself when a row changes ([more](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/08_triggers.md)) |
| catalog | the tables in which the database describes itself |
| client, driver | the program that asks; the library that it uses for that |
| connection, session | the line between client and server, and the conversation on it |
| parameter | a value that is sent apart from the text of the query |
| SQL injection | an attack in which such a value was glued into the text and is executed as SQL ([more](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/06_sql_injection.md)) |
| ORM | object-relational mapper, a library that turns rows into objects of the program and back ([more](https://github.com/djeada/Databases-Notes/blob/main/notes/14_orm/01_introduction_to_orm.md)). JPA is the standard for it in Java |

## Transactions

| Term | Meaning |
|---|---|
| transaction | several changes that count as one ([more](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/01_transactions_intro.md)) |
| commit, rollback | make them valid; undo them |
| savepoint | a mark inside a transaction to which one can go back |
| autocommit | each statement is a transaction of its own, unless one says otherwise |
| ACID | atomicity, consistency, isolation, durability: the four promises of a transaction |
| [atomicity](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/02_atomicity.md) | all or nothing |
| [isolation](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/04_isolation.md) | what transactions notice of each other while they run |
| [durability](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/05_durability.md) | what has been confirmed survives a crash |
| invariant | a rule that must always hold, such as "the stock is never negative" |
| concurrency | several transactions run at the same time |
| lock | a sign "occupied" on a row or a table ([more](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/01_shared_vs_exclusive_locks.md)) |
| deadlock | two transactions wait for each other, and one has to give up ([more](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/02_deadlocks.md)) |
| MVCC | several versions of a row exist, so that readers need not wait for writers |
| snapshot | the state of the data that a transaction sees |
| serializable | the strictest isolation: the result is as if all had run one after the other ([more](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/05_serializable_vs_repeatable_read.md)) |

## Storage and speed

| Term | Meaning |
|---|---|
| page | the unit in which a database reads and writes, 8 kB in PostgreSQL ([more](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/04_database_pages.md)) |
| buffer pool | the pages that are kept in memory |
| cache | any copy that is kept because it is quicker to reach ([more](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/03_database_caching.md)) |
| WAL, write-ahead log | the diary of changes, written before the pages |
| checkpoint | the moment up to which all changes have reached their files |
| planner, optimizer; executor | the part that chooses a way to the answer; the part that walks it ([more](https://github.com/djeada/Databases-Notes/blob/main/notes/01_introduction_to_databases/03_database_management_systems_dbms_.md)) |
| query plan | the way that was chosen |
| sequential scan | reading a table from the first row to the last |
| covering index | an index that contains all columns that a query needs, so that the table is not touched ([more](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/08_covering_partial_and_expression_indexes.md)) |
| selectivity | the share of the rows that a condition keeps |
| row store, column store | the values of a row lie together; the values of a column lie together ([more](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/02_row_based_vs_column_based_databases.md)) |
| in-memory database | the data live in memory. Whether they survive a restart is another question |
| vertical, horizontal scaling | a bigger computer; more computers |

## Many computers

| Term | Meaning |
|---|---|
| replication | the same data on several servers ([more](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/01_intro_to_replication.md)) |
| primary, replica | the server that accepts changes; one that copies them |
| replication lag | how far a replica is behind |
| failover | a replica takes the place of a failed primary |
| partitioning, sharding | cutting a table into parts; spreading the parts over servers ([more](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/04_partitioning_vs_sharding.md)) |
| shard key | the column that decides where a row lives |
| linearizable | the system behaves as if there were a single copy, and each change happened at one moment |
| CAP | if the network breaks, a system must choose: refuse some requests, or give answers that may be out of date ([more](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/06_cap_theorem.md)) |
| eventual consistency | when the changes stop and the network works, all copies become equal at some time ([more](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/07_eventual_consistency.md)) |
| BASE | a play on the word ACID, for systems that rather answer than agree. Not a precise term |
| NoSQL | all kinds of databases that are not made of tables |
| distributed SQL, NewSQL | tables and SQL, spread over many servers ([more](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/14_distributed_sql.md)) |

## Other kinds of databases

| Term | Meaning |
|---|---|
| document, collection | nested data in one piece; a group of them. BSON is the binary form in which MongoDB stores documents ([more](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/05_document_modeling.md)) |
| embedding, referencing | putting data inside a document; naming its key |
| key-value store | one name, one value ([more](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/06_key_value_modeling.md)) |
| TTL, eviction | an entry disappears because its time is over; because the memory is full |
| wide-column store | rows cut for one question, spread over servers ([more](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/07_wide_column_modeling.md)). A **keyspace** is Cassandra's word for a database |
| partition key, clustering key | in Cassandra: which rows lie together, and how they are sorted there |
| column family, qualifier | in HBase: a group of columns, and the name of one in it |
| graph: node, edge, property | things, arrows, and facts about both. Cypher is a language for them ([more](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/08_graph_modeling.md)) |
| hierarchical, network model | records as trees, or tied together by pointers. IMS and IDMS, from before the tables |
| object database | stores the objects of a program as they are |

## Reports and operation

| Term | Meaning |
|---|---|
| OLTP | the daily work of the shop: many small requests |
| OLAP | reports over very many rows |
| data warehouse | a separate database for reports, with a long history ([more](https://github.com/djeada/Databases-Notes/blob/main/notes/13_big_data/01_data_warehousing.md)) |
| ETL, ELT | extract, transform, load: carrying data into the warehouse. In the second form they are put right after loading |
| big data | more than one computer can comfortably handle. There is no fixed limit |
| Hadoop, HDFS, MapReduce | a system for calculations on many computers, its file system, and its way of dividing the work ([more](https://github.com/djeada/Databases-Notes/blob/main/notes/13_big_data/02_hadoop_and_hdfs.md)) |
| Spark | the successor for most of these calculations ([more](https://github.com/djeada/Databases-Notes/blob/main/notes/13_big_data/03_spark_sql.md)) |
| backup | a copy for bringing data back. A replica is none, since it copies the mistakes too ([more](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/01_backup_and_recovery_strategies.md)) |
| RPO, RTO | how much work may be lost in a disaster; how long the repair may take |

## Which name is what?

| Kind | Products |
|---|---|
| tables, on a server | PostgreSQL, MySQL, SQL Server, Oracle Database |
| tables, inside your program | SQLite. For reports DuckDB |
| tables for reports, column by column | ClickHouse, DuckDB |
| tables on many servers | CockroachDB, Google Spanner |
| documents | MongoDB, Couchbase |
| keys and values | Redis, Amazon DynamoDB |
| wide rows | Cassandra, HBase, Google Bigtable |
| graphs | Neo4j, Amazon Neptune |
| search in texts | Elasticsearch, OpenSearch |
| rented tables | Amazon RDS runs PostgreSQL, MySQL and others for you. Amazon Aurora is a system of its own that behaves like PostgreSQL or MySQL |

The chapter on [products](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/07_choosing_database.md) says more about most of them.

## The meeting, translated

The server that accepts all changes has too much to do. Since the tables were changed, PostgreSQL finds the orders by reading the whole table. This fills its memory, and the pages that others need have to be fetched from the disk again. The servers with the copies show the state of thirty seconds ago. The proposal: a directory in which the frequent question finds all it needs, without the table, and a stored result for the reports. Spreading the data over several servers is a big step, and nobody has shown yet that it is needed.

Sounds reasonable. The next question in the meeting should be how long the query takes and [what its plan looks like](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/07_execution_plans_statistics_and_cardinality.md).

## Questions

<details>
<summary>1. "We don't need a backup, we have three replicas." Which two terms have been mixed up, and what goes wrong?</summary>

A replica repeats what the primary does, usually within a second. That helps if a server burns down. If somebody deletes the orders of last year by mistake, the replicas delete them too. A backup is a state from the past that no later command can reach.

</details>

<details>
<summary>2. A colleague says that the cardinality of the relationship is one to many, and the cardinality of the step is 4,493. Which kind of document is she looking at in each case?</summary>

First at an ER diagram: one customer, many orders. Then at a query plan: a step has produced, or is expected to produce, 4,493 rows. They have something to do with each other. "Many" in the drawing is a permission, and the plan shows how many it has become for this customer.

</details>

<details>
<summary>3. "Our data are consistent, because we use transactions, and the replicas are consistent too." Is the second half of the sentence justified by the first?</summary>

No. The first is the C in ACID: after each transaction the rules hold, no order without a customer. The second means that the copies are equal to the original at this moment, and transactions on the primary do not promise that. A replica with a lag of thirty seconds shows data in which every rule holds, only they are thirty seconds old.

</details>
