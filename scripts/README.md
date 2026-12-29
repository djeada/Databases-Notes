# Scripts

This folder starts real databases in containers and holds a few small programs to run against them. The programs that belong to the notes, and whose output is printed there, are in [`examples/`](../examples).

Run everything from this folder:

```bash
cd scripts
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

## Start a Database

SQLite needs no server. For the others there is a script or a compose file. All of them can be reached only from your own computer, because their passwords are printed below and some have none. Do not open these ports to a network.

| Database | Start | Connect |
| --- | --- | --- |
| PostgreSQL | `bash setup/start_postgres.sh` | `postgresql://demo:secret@127.0.0.1:5432/test` |
| MySQL | `bash setup/start_mysql.sh` | `mysql://testuser:testpass@127.0.0.1:3306/testdb` |
| MongoDB | `bash setup/start_mongo.sh` | `mongodb://mongoadmin:secret@127.0.0.1:27017/?authSource=admin` |
| Neo4j | `bash setup/start_neo4j.sh` | `bolt://127.0.0.1:7687`, user `neo4j`, password `testpass` |
| Redis | `cd redis && docker compose up -d` | `docker exec -it redis-notes redis-cli` |
| Cassandra | `cd cassandra && docker compose up -d` | `docker exec -it cassandra-notes cqlsh` |
| OpenSearch | `cd opensearch && docker compose up -d` | `curl http://127.0.0.1:9200` |
| ClickHouse | `cd clickhouse && docker compose up -d` | `docker exec -it clickhouse-notes clickhouse-client` |
| CockroachDB | `cd cockroach && docker compose up -d` | `docker exec -it cockroach-notes cockroach sql --insecure` |
| Kafka | `cd big_data/kafka && docker compose up -d` | `127.0.0.1:9092` |
| SQL Server | the [container from Microsoft](https://learn.microsoft.com/en-us/sql/linux/quickstart-install-connect-docker) | `python sqlserver/sql_docker_console.py` |

Three things to know before you start:

- The four `setup` scripts use `sudo` and `apt-get` to install Docker if it is missing.
- They also **delete a container of the same name with everything in it**, for example `postgres-local`. Run them again whenever you want an empty database, and not if you want to keep the data.
- The MongoDB script starts a single server, and transactions do not work there. The note on [MongoDB](../notes/12_database_engines/04_mongodb.md#a-server-to-play-with) starts one on which they do, with three commands.

`docker compose down` stops a database and keeps its data, `docker compose down -v` throws the data away. Cassandra needs a minute or two before it answers.

## Programs

| Folder | What it shows |
| --- | --- |
| [`sqlite`](sqlite) | foreign keys that are off by default, JSON, full-text search, several connections to one file. Needs only Python |
| [`postgres`](postgres) | a deadlock between two transactions |
| [`postgres/acid_escape_room`](postgres/acid_escape_room/README.md) | eight puzzles about atomicity, consistency, isolation and durability, with a server of their own |
| [`mysql`](mysql) | the isolation levels |
| [`mongo`](mongo) | `replaceOne` against `updateOne`, `null` against a missing field |
| [`opensearch`](opensearch) | a search, and the number of products in each category |
| [`sqlserver`](sqlserver) | a console for SQL of several lines, see below |
| [`security`](security) | a look at a running PostgreSQL server |
| [`generating_query_strings`](generating_query_strings) | building SQL in a program with checked names and parameters |

Each program explains itself in its first lines. Python files are started directly, files with SQL go to the client of the database:

```bash
python sqlite/foreign_keys_are_off_by_default.py

docker exec -i postgres-local psql -U demo -d test < security/postgres_health_check.sql
bash opensearch/demo.sh
```

## The SQL Server Console

`sqlserver/sql_docker_console.py` keeps one `sqlcmd` session open in a running container and lets you paste whole scripts, with their `GO` lines. It expects a container called `sqlserver-demo`, or the name that you give it:

```bash
python sqlserver/sql_docker_console.py --container my-sqlserver --database mydb
```

It asks for the password and does not show it on the command line. Enter begins a new line, Ctrl+R runs the script, Ctrl+C empties the input, and Ctrl+D leaves. `:help` lists the other commands.

## When Something Fails

| Message | Reason |
| --- | --- |
| `ModuleNotFoundError` | the packages are missing: `pip install -r requirements.txt` |
| `Connection refused` | the database is not running, or not ready yet |
| `port is already allocated` | another server uses the port, perhaps one that is installed without a container |
| `database is locked` | SQLite. Some of the programs cause it on purpose |
