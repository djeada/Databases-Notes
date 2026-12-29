# Partitioning vs. Sharding

The table with the million orders has become a burden, and in the meeting there are two proposals. One colleague wants to cut it into years. The other wants to spread the customers over four servers. Both say "we divide the table", and both draw the same picture on the whiteboard.

The difference is where the parts are. **Partitioning** divides a table inside one server: the parts are separate files, but they share one processor, one log, one transaction and one point of failure. **Sharding** puts the parts on several servers, which share nothing. How each is done is told in the notes on [partitioning](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/02_partitioning.md) and [sharding](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/03_sharding.md). Here we give both the same work and compare.

## Two questions, four designs

The orders exist in four designs now: as one table, as a table with one part for each year, on four servers by a hash of the customer, and on four servers that each have parts for the years. Every one of these tables has an index on the customer and none on the date. We ask each design for all orders of Alice and for the number of orders on Christmas Eve, and count the pages of 8 kB that PostgreSQL reads. The program is [`four_designs.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/06_distributed_databases/four_designs.py).

<!-- run: postgres big -->
```console
$ python -m shards 4
shard 1 runs on 127.0.0.11
shard 2 runs on 127.0.0.12
shard 3 runs on 127.0.0.13
shard 4 runs on 127.0.0.14
$ python -m shards load
$ python -m four_designs
pages read                                one server                  four servers
                                one table    by year      one table        by year
all orders of Alice                    10         16          1 x 9         1 x 13
orders on Christmas Eve 2025        6,370      2,562      4 x 1,593        4 x 641
```

![For each of the four designs a rectangle that is divided into its parts. The parts that must be searched are colored. For Alice these are all years but only one server, for Christmas Eve only one year but all servers](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/06_distributed_databases/04_partitioning_vs_sharding_designs.svg)

Start with Christmas Eve. Without an index on the date the single table is read from the first to the last page. The parts help at once: 2023 and 2024 cannot contain the day and are skipped, and 40% of the pages remain. Four servers read as many pages together as one did, but each of them only a quarter, and all at the same time. With both, each server reads a tenth of the original table.

For Alice it is the other way round. The parts make her page *more* expensive, 16 pages instead of 10, since her orders may be in any year and three indexes have to be searched instead of one. The four servers do not make it cheaper either. What they change is that the other three are not disturbed.

So neither method makes a good query much faster. Parts save work for questions that name the date. Shards do not save work but distribute it, and only for questions that name the customer do they distribute it well. An index on the date would have answered the question of Christmas Eve better than any of them.

## One server dies

The second difference does not show in any plan. We kill the third of the four servers, and then 1,000 customers try to buy something:

```console
$ python -m shards kill 3
```

```python
import psycopg
from shards import address, place

def buy(customer):
    shard = place(customer) % 4 + 1
    try:
        with psycopg.connect(host=address(shard), user="shop", dbname="shop") as db:
            db.execute("INSERT INTO orders VALUES (%s, %s, '2026-01-02', 'open')", [1_000_000 + customer, customer])
        return True
    except psycopg.OperationalError:
        return False

print(sum(buy(customer) for customer in range(1, 1001)), "of 1,000 customers could buy")
```
```text
753 of 1,000 customers could buy
```

```console
$ python -m shards start 3
$ python -m shards stop
```

Three quarters of the customers have noticed nothing. If the one server with the partitioned table dies, nobody can buy anything. On the other hand, four machines fail four times as often as one, and any question about the whole shop fails as soon as one of them is missing. Neither method is protection against failure. For that you need a [copy](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/01_intro_to_replication.md) of the server, or of each of the four.

## What you give up

Partitioning takes away very little, because everything still happens in one database. A transaction may touch all parts, a join works as before, and a dump contains everything. There is one real restriction: a [unique key must contain the column](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/02_partitioning.md) by which the table is divided. And it can be undone with a few statements.

Sharding takes away what one database guarantees. Unique numbers, foreign keys, transactions and joins stop at the border of a server, and beyond it your program or a [protocol between servers](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/01_distributed_database_systems.md) is responsible. The choice of the key is hard to correct, and four servers want to be watched, updated and backed up.

## Which one?

Ask what hurts, and not how big the table is.

| What hurts | What helps |
| --- | --- |
| A query reads too many rows | an [index](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/02_indexing_strategies.md), then partitioning |
| Deleting old rows takes hours and leaves holes | partitioning by date, then dropping a part |
| `VACUUM` of one huge table never comes to an end | partitioning |
| Too many readers | copies |
| The shop must survive the death of a machine | copies |
| More writes than one machine can take | sharding |
| More data than one machine can hold or restore in time | sharding |
| Data has to stay in its country | sharding by country |

They do not exclude each other. The last design of our table is the usual one in a big system: the hash of the customer chooses the server, and there the year chooses the part. The two keys solve two problems. The customer distributes the work, and the date keeps it small and lets each server throw away 2023 in a moment.

If you begin with partitioning, choose the parts for the problem of today and do not think of them as shards for tomorrow. Parts by year would be terrible shards, because all new orders go to the same one.

## Questions

<details>
<summary>1. The first colleague says: "Then let us make 16 parts by a hash of the customer. That is halfway to sharding, and it also makes Alice's page faster." Is he right?</summary>

Alice's page reads one part and one smaller index, which may save one page of ten. She will not notice. For all other questions there are now 16 indexes to search, and old orders can no longer be dropped by year. It does prepare for sharding, because a whole part can be moved to another server later, but that is worth it only if the day is near.

</details>

<details>
<summary>2. The orders are on four servers with parts for the years. Which parts are read for the orders that Alice has placed in 2025?</summary>

One of the twelve. The hash of the customer names the server, and the date names the part. The query has to contain both conditions, though. If the program only says `customer_id = 1` and filters the year itself, three parts are read.

</details>

<details>
<summary>3. A table grows by 2 GB per day and only the last 30 days are ever used. The server writes without trouble. Partition or shard?</summary>

Partition by day. Each night one part is added and the oldest one is dropped, which takes a moment and leaves no holes. The table then stays at about 60 GB for ever, which one server can easily hold. Sharding would divide a problem that no longer exists.

</details>
