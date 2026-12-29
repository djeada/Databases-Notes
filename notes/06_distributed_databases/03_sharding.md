# Sharding

The bookshop has grown too big for its server. The indexes are good, old years are thrown away as [partitions](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/02_partitioning.md), and [copies](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/01_intro_to_replication.md) answer the readers. But every order still has to be written by the one primary, every copy has to repeat it, and there is no larger machine to buy.

What remains is to divide the rows. Four servers get a quarter of the customers each, and each of them writes only its own orders. Such a part on a server of its own is called a **shard**. Everything depends on the rule that says which row goes where. A good rule gives almost four times the strength of one server, and a bad one that looks just as fair gives nothing.

In this note we divide the big shop, a million orders of 50,000 customers, among four real PostgreSQL servers. We compare five rules, find out what happens to our queries, and then make room for a fifth server.

## Five fair rules

The program [`spread.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/06_distributed_databases/spread.py) applies each rule to the million orders. It counts two things: how many orders lie on each shard, and how many of the orders of December 2025 do, the last month in our data. The second number says who has to work now.

<!-- run: postgres big -->
```console
$ python -m spread
divided by                 % of all orders on shard     % of the new orders on shard
                               1      2      3      4       1      2      3      4
hash of the customer        24.7   25.6   24.5   25.2   24.6   25.7   24.7   25.0
customer number             25.0   24.1   25.4   25.5   25.0   24.0   25.2   25.7
order number                25.0   25.0   25.0   25.0    0.0    0.0    0.0  100.0
nine months each            17.6   23.5   27.5   31.4    0.0    0.0    0.0  100.0
month by month              22.9   22.8   24.0   30.3    0.0    0.0    0.0  100.0
```

![Two groups of bars for each rule. On the left all five rules divide the orders fairly evenly, on the right the three rules that follow time send all new orders to shard 4](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/06_distributed_databases/03_sharding_rules.svg)

Look at the third line. If the first shard takes the orders 1 to 250,000, the second the next 250,000 and so on, each has exactly a quarter. It is the most even division of all, and it is useless. New orders have the highest numbers, so all of them go to shard 4, while the other three keep old orders that nobody changes. It is the same with dates, whether each shard has nine months in a row or the months are dealt out like cards. At any moment there is only one current month.

If one server can write $W$ orders per second, and the busiest shard gets the share $m$ of them, all shards together can write

$$
\frac{W}{m} .
$$

With the hash of the customer $m=0.257$, so four servers can do $3.9$ times as much as one. With the order number $m=1$, and we have bought three servers for nothing.

The second rule, the customers 1 to 12,500 on the first shard and so on, looks as good as the hash. That is because our 50,000 customers have been there from the beginning. When the shop wins new ones, they get the numbers from 50,001, and all of them land on the last shard. Ranges have one virtue: neighbors stay together. This matters if the usual question is about a range, such as all measurements of one sensor in one week. Then the key is the sensor *and* the time, in this order, so that many sensors are written at once.

The column or expression that decides is called the **shard key**. A good one spreads the present and not only the past, appears in nearly every query, and never changes. For a shop it is the customer. Another natural key is the country, because it brings the data close to the customer and can keep it where the law wants it to be. But countries are as unequal as they are.

## How even is a hash?

The hash has not given each shard 25.0%, but between 24.5 and 25.6. Is that chance, or a bad hash? Let customer $i$ have the share $s_i$ of all orders, and let the hash throw each customer onto one of $n$ shards at random. Then the load of a shard is on average $1/n$, and its variance is the sum of the variances of the single throws, $\sum s_i^2\cdot\frac1n(1-\frac1n)$. The square root, divided by the average, gives the relative spread:

$$
\text{spread}=\sqrt{(n-1)\sum_i s_i^2} .
$$

If all $C$ customers ordered equally often, the sum would be $C\cdot(1/C)^2=1/C$. For four shards and 50,000 customers that makes a spread of $\sqrt{3/50000}=0.0077$, or 0.8%. But some customers order much more than others:

```sql
SELECT round(sum(share * share), 6) AS sum_of_squares, round(sqrt(3 * sum(share * share)), 4) AS spread, round(max(share), 4) AS largest
FROM (SELECT count(*) / 1000000.0 AS share FROM orders GROUP BY customer_id) AS customers;
```
```text
 sum_of_squares | spread | largest
----------------+--------+---------
       0.000198 | 0.0244 |  0.0045
(1 row)
```

We must expect 2.4% of a quarter, which is 0.6 percentage points, and that is about what we see. The hash is fine.

The formula also shows where hashing ends. Suppose that a big library joins, and places every tenth order. It is one customer and lives on one shard, which now has $0.1+0.9/4=0.325$ of the work. The four servers manage 3.1 times as much as one. With 40 servers its shard still has $0.1+0.9/40=0.1225$, and the 40 manage 8.2 times as much as one. More servers do not help against a single hot key. It needs a shard of its own, or its orders must be divided by a second column, and then nobody finds them all in one place any more.

## Questions for one and questions for all

Now the real thing. [`shards.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/06_distributed_databases/shards.py) starts four PostgreSQL servers and copies the shop. Customers, their orders and the lines of the orders go to the shard of the customer, so that they can be joined there. The 500 books are needed everywhere and hardly ever change, so every shard gets all of them.

```console
$ python -m shards 4
shard 1 runs on 127.0.0.11
shard 2 runs on 127.0.0.12
shard 3 runs on 127.0.0.13
shard 4 runs on 127.0.0.14
$ python -m shards load
```

The servers know nothing of each other. The knowledge is in the program, and the heart of it is one line, `place(customer) % 4 + 1`, where `place` is a hash:

```python
from shards import Router

shop = Router(4)
print("Alice lives on shard", shop.shard_of(1))
print(*shop.one(1, "SELECT order_id, order_date::text FROM orders WHERE customer_id = %s ORDER BY order_id", 1), sep="\n")
```
```text
Alice lives on shard 2
(122249, '2023-07-16')
(126122, '2023-07-21')
(157515, '2023-09-05')
(408174, '2024-06-27')
(481985, '2024-09-19')
(606432, '2025-01-10')
(769903, '2025-06-22')
```

Alice's page is asked for on one server and does not disturb the other three. This is what we want, and most requests in a shop are like that. Other questions concern everybody. What did we earn in 2025?

```python
answers = shop.all("""SELECT count(*), sum(quantity * unit_price_cents) / 100
                      FROM order_items JOIN orders USING (order_id) WHERE order_date >= '2025-01-01'""")
for shard, [(lines, euros)] in answers.items():
    print(f"shard {shard}: {lines:9,} lines {euros:12,} euros")
print(f"together: {sum(a[0][0] for a in answers.values()):8,} lines {sum(a[0][1] for a in answers.values()):12,} euros")
```
```text
shard 1:   181,293 lines    9,145,569 euros
shard 2:   187,335 lines    9,417,395 euros
shard 3:   178,190 lines    8,986,484 euros
shard 4:   184,374 lines    9,289,134 euros
together:  731,192 lines   36,838,582 euros
```

This is called scatter and gather. Each shard adds up its own part, all at the same time, and only one row per shard travels. For a sum that is easy. An average has to be sent as sum and count, because the average of four averages is wrong when the shards are of different size. And some questions cannot be put together from small answers at all. Which five books sold best on Christmas Eve?

```python
from collections import Counter

query = """SELECT product_id, sum(quantity) FROM order_items JOIN orders USING (order_id)
           WHERE order_date = '2025-12-24' GROUP BY product_id ORDER BY 2 DESC, 1"""

def best(limit):
    total, rows = Counter(), 0
    for part in shop.all(query + limit).values():
        rows += len(part)
        total.update({book: int(copies) for book, copies in part})
    return rows, total.most_common(5)

print("best five of each shard: %3d rows, %s" % best(" LIMIT 5"))
print("everything:              %3d rows, %s" % best(""))
print("copies of 4840 on each shard:", [dict(part).get(4840) for part in shop.all(query).values()])
```
```text
best five of each shard:  20 rows, [(1090, 174), (2470, 124), (4840, 104), (4900, 71), (2570, 55)]
everything:              823 rows, [(1090, 174), (4840, 128), (2470, 124), (4900, 94), (2570, 83)]
copies of 4840 on each shard: [31, 24, 34, 39]
```

Asking each shard for its best five is quick and wrong. Book 4840 was the second best with 128 copies, and the quick answer puts it third with 104. On one shard it was not among the first five, so that shard did not mention it. To be right, every shard has to send all the books that it has sold. For 500 books this is harmless. For the best customers it would be thousands of rows.

A question for all is only answered when the last shard has answered. If each server is slow once in a hundred times, because it is just cleaning up or writing its buffers, the chance that at least one of $n$ is slow is

$$
1-0.99^{n} .
$$

For 4 shards that is 3.9%, for 100 shards 63%. What was a rare annoyance on one server is the normal case on a hundred.

There is also a small question that becomes a big one. Alice logs in with her e-mail address. The router needs her customer number, and it has only the address, so it must ask all shards. The usual way out is a second table that is divided by the address and contains nothing but the customer number. Then a login asks two servers instead of all, but registering a customer changes two servers, and they have to [agree](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/01_distributed_database_systems.md). For order numbers there is a neater trick: put the place into the number. If the last four digits of an order number are the slot of the customer, everybody who sees the number knows where the order is.

## PostgreSQL as a router

The router need not be your own program. With the extension [`postgres_fdw`](https://www.postgresql.org/docs/18/postgres-fdw.html) a PostgreSQL server can use the tables of others as if they were its own, and such foreign tables may be partitions. In [`03_sharding.postgres.sql`](https://github.com/djeada/Databases-Notes/blob/main/examples/06_distributed_databases/03_sharding.postgres.sql) a table `recent_orders` is partitioned by a hash of the customer, and its four partitions lie on our four shards. We insert the orders of December and look at what PostgreSQL sends to the shards. The number in front says to how many of them:

```console
$ for n in 1 2 3 4; do psql -h 127.0.0.1$n -qc "CREATE TABLE recent_orders (LIKE orders)"; done
$ psql -c "INSERT INTO recent_orders SELECT * FROM orders WHERE order_date >= '2025-12-01'"
INSERT 0 54980
$ remote() { PGOPTIONS="$2" psql -c "EXPLAIN (VERBOSE, COSTS OFF) $1" | grep -o "Remote SQL.*" | sort | uniq -c; }
> remote "SELECT * FROM recent_orders WHERE customer_id = 1"
> remote "SELECT count(*) FROM recent_orders"
> remote "SELECT customer_id, count(*) FROM recent_orders GROUP BY customer_id"
> remote "SELECT customer_id, count(*) FROM recent_orders GROUP BY customer_id" "-c enable_partitionwise_aggregate=on"
      1 Remote SQL: SELECT order_id, customer_id, order_date, status FROM public.recent_orders WHERE ((customer_id = 1))
      4 Remote SQL: SELECT NULL FROM public.recent_orders
      4 Remote SQL: SELECT customer_id FROM public.recent_orders
      4 Remote SQL: SELECT customer_id, count(*) FROM public.recent_orders GROUP BY 1
```

The insert was divided correctly, and Alice's question goes to one shard only. That is partition pruning, with servers instead of files. But look at the simple `count(*)`. PostgreSQL asks all four shards for all their rows, empty ones, and counts them itself. So 54,980 rows travel, where our own router needed four. Only if the shard key is part of the grouping, and only if `enable_partitionwise_aggregate` is on, do the shards count for themselves.

So read the plans, and look for `Remote SQL`. The art of distributed queries is to send the question to the data and not the data to the question. Joins are the hardest case, and the [overview](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/01_distributed_database_systems.md) calculates how many rows have to travel for them.

Another limit is in the documentation: `postgres_fdw` [does not prepare transactions](https://www.postgresql.org/docs/18/postgres-fdw.html#POSTGRES-FDW-TRANSACTION-MANAGEMENT) on several servers. If a transaction has changed two shards and the crash comes between the two commits, one shard has the change and the other does not.

## The fifth server

The shop goes on growing, and a fifth server arrives. With `place(customer) % 5` four of five customers would [have to move](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/05_consistent_hashing.md), 800,000 orders, although the new server needs only 200,000. The way out is a small table in the middle. The hash puts each customer into one of 1,024 slots, once and for all. The table says on which shard each slot lives, and that may change. [`move_slots.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/06_distributed_databases/move_slots.py) starts the fifth server and gives it 51 slots from each of the other four:

<!-- run: postgres big varies: /\d+ ms/ -->
```console
$ python -m move_slots
orders on       1        2        3        4        5
before    246,871  256,127  244,699  252,303        0
copied    246,871  256,127  244,699  252,303  196,098
cleaned   201,105  208,598  195,449  198,750  196,098
204 of 1024 slots and 196,098 orders have moved
a slot was closed for 35 ms (median)
```

![Bars of the five shards before and after the move. Each of the four old shards has given a fifth of its orders to the new one](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/06_distributed_databases/03_sharding_move.svg)

Only what the new server needs has moved, and the shop can stay open meanwhile. While a slot is copied, its 50 customers have to wait, because a change that is made after the copying would be lost, and that takes some hundredths of a second. The other 49,950 notice nothing. A large slot would take too long for that. Then one copies first while the customers go on, lets the changes follow by [logical replication](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/01_intro_to_replication.md), and closes the slot only for the last few.

The second line of the output deserves a look. After the copying the moved orders exist twice, on the old shard and on the new one. The table says which copy counts. If the program crashes now, nothing is lost and the deleting can be done later. But whoever sums up over all shards at this moment counts 196,098 orders twice, unless each shard leaves out the slots that it no longer owns.

Choose the number of slots generously at the beginning, since it can hardly be changed later. And never write the rule into ten programs. It belongs in one place that all of them ask, and that place needs [copies that agree](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/01_distributed_database_systems.md), since nobody finds anything without it.

## A database that does it by itself

Some databases do all of this without our help. MongoDB has a router, `mongos`, which behaves like a normal server. The map is kept by *config servers*, and a balancer moves ranges of the key when the shards become unequal. [`mongo_shards.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/06_distributed_databases/mongo_shards.py) starts such a cluster with three shards. We say what the shard key is and insert the orders of December:

<!-- run: python big varies: /'shard\d'(, 'shard\d')*/ /shard\d \d+/ -->
```console
$ python -m mongo_shards
$ mongosh --quiet --port 27100 shop --eval 'sh.shardCollection("shop.orders", {customer_id: "hashed"}).ok'
1
$ python -m mongo_shards load
54,980 orders inserted
$ mongosh --quiet --port 27100 shop --eval 'db.orders.aggregate([{$collStats: {count: {}}}]).forEach(s => print(s.shard, s.count))'
shard3 18269
shard1 18822
shard2 17889
```

The statement for one customer and the one for a day look alike to the program. Behind the router they are very different:

```console
$ cat > plan.js <<END
> for (const question of [{customer_id: 1}, {order_date: "2025-12-24"}]) {
>     const plan = db.orders.find(question).explain().queryPlanner.winningPlan
>     print(plan.stage, plan.shards.map(s => s.shardName))
> }
> END
$ mongosh --quiet --port 27100 shop plan.js
SINGLE_SHARD [ 'shard2' ]
SHARD_MERGE [ 'shard2', 'shard1', 'shard3' ]
$ python -m mongo_shards stop
```

`SINGLE_SHARD` means that the router knew where to go, and `SHARD_MERGE` means that it asked everybody and put the answers together. In a sharded database this is the first thing to look at in a plan. The key can be [changed afterwards](https://www.mongodb.com/docs/manual/core/sharding-reshard-a-collection/), but the cluster then copies the whole collection and needs the space for it twice.

## What no longer holds

A database on one server gives us many things that we hardly notice. After the division they are gone, unless somebody rebuilds them.

A `UNIQUE` constraint only sees its own shard. Two shards can accept the same e-mail address, and if each counts up its own order numbers, both will use number 1,000,001. The cures are the [same as for several primaries](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/03_multi_master_replication.md): numbers that contain the shard, or `uuidv7()`.

A transaction ends at the border of the shard. As long as all rows of a purchase belong to one customer, that is no problem, and this is the strongest reason to choose the key so that things which change together live together. But the stock of a book belongs to all customers. A purchase that takes the last copy from another shard needs a [protocol between servers](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/01_distributed_database_systems.md).

A backup of each shard is not a backup of the shop, since the four are never taken at the same instant. After a restore, one shard can know of an event that another has not yet seen.

And a shard is not a copy. If the disk of shard 3 dies, a quarter of the customers is lost. So each shard needs its own standby, and four shards become eight or twelve servers, with four failovers to practice.

## When to do it

As late as possible. A larger machine, better indexes, fewer useless queries and copies for the readers keep everything that the last section takes away. Good reasons are few. The writes no longer fit through one server, although they have been put into [batches](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/08_connection_pooling_batching_and_n_plus_one.md). The data has become so big that a restore would take days. Or the law wants data to stay in a country.

If the day may come, prepare for it cheaply. Carry the customer number in every table that belongs to a customer, even where it is redundant, and write it into every query. Then the shard key is already there. And before you decide, make the list of your queries, count which of them name the key, and look up the largest single customer. These two numbers tell you more than any benchmark.

## Questions

<details>
<summary>1. A forum shards its posts by author. Showing one author's posts is fast, but the start page shows the newest posts of the 200 authors that a user follows. What happens, and what can be done?</summary>

The 200 authors are spread over all shards, so every start page asks all of them, and its speed is that of the slowest. One can prepare the page when a post is written instead: each new post is also entered into the lists of its followers, which are sharded by follower. Reading then asks one shard. Writing becomes more expensive, and for an author with a million followers too expensive, so the posts of such authors are still fetched when somebody reads.

</details>

<details>
<summary>2. Four shards, and the library with 10% of all orders has got a shard of its own. The others share the remaining three. How much more can the shop write than with one server?</summary>

The three shards have $0.9/3=0.3$ each and the library has 0.1. The busiest one decides, so the factor is $1/0.3=3.3$. That is a little better than the 3.1 before, and the library's server is bored. With small slots one can do better: let the library's shard also take slots with another 15% of the orders. Then all four have 25% and the factor is 4.

</details>

<details>
<summary>3. Somebody proposes the shard key <code>(customer_id, order_date)</code>, hashed together, so that even the library is spread over all shards. What do you say?</summary>

The writes are then perfectly even. But the hash of the pair can only be calculated if both values are known. The question "all orders of Alice" knows only one of them and goes to all shards, and the orders of a customer can no longer be joined or changed on one server. The most frequent question has become the most expensive one, to help a single customer. It is better to treat the library as an exception.

</details>

<details>
<summary>4. Each server is up 99% of the time. How often is the whole shop up with four shards without copies, and how often can Alice buy? Compare with one server.</summary>

All four are up with probability $0.99^4=0.961$, so something is broken for 345 hours per year instead of 88. Alice needs only her own shard and can buy 99% of the time, as before. Sharding makes failures more frequent and smaller at the same time. A question for all shards, on the other hand, works only 96.1% of the time.

</details>
