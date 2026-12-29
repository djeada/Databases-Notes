# Redis

The start page of the bookshop shows the five books that sold best in the last seven days, and the owner wants it to be right to the minute. PostgreSQL can work it out: find the orders of the week, fetch their lines, group them by book, sort. But it would do this again for every visitor, and the answer hardly changes between two of them. It would be better to have a list that is always sorted and in which each sale moves one book up a little.

Redis is a server for such things. It keeps lists, sets, tables and counters in the main memory and offers commands that change them in place. That makes it very fast, and it raises two questions: what is left after a crash, and what happens when the memory is full? This note answers both by trying them out with Redis 8.12. How to choose keys and shapes for your data is the subject of [key-value modeling](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/06_key_value_modeling.md).

## A list that is always sorted

The large example shop has a million orders. This program sends the sales of its last week to Redis, as the checkout would do one by one:

<!-- run: redis -->
```text
redis> PING
PONG
```

<!-- run: python big -->
```python
import csv
import redis

with open("big_shop/orders.csv", newline="") as file:
    last_week = {
        order["order_id"]: order["order_date"]
        for order in csv.DictReader(file)
        if order["order_date"] >= "2025-12-25"
    }
shop = redis.Redis()
pipe = shop.pipeline(transaction=False)
with open("big_shop/order_items.csv", newline="") as file:
    for line in csv.DictReader(file):
        if day := last_week.get(line["order_id"]):
            pipe.zincrby(f"sold:{day}", line["quantity"], line["product_id"])
print(len(last_week), "orders,", len(pipe.execute()), "order lines")
```
```text
8001 orders, 14422 order lines
```

`ZINCRBY sold:2025-12-31 2 1090` means: in the sorted set of this day, add 2 to the number of book 1090. A **sorted set** holds members, each with a score, in the order of the scores. There is one per day, so that the week can move on:

<!-- run: redis -->
```text
redis> ZUNIONSTORE sold:week 7 sold:2025-12-25 sold:2025-12-26 sold:2025-12-27 sold:2025-12-28 sold:2025-12-29 sold:2025-12-30 sold:2025-12-31
(integer) 500
redis> ZRANGE sold:week 0 4 REV WITHSCORES
 1) "1090"
 2) "1305"
 3) "4840"
 4) "939"
 5) "2470"
 6) "803"
 7) "2250"
 8) "646"
 9) "2570"
10) "566"
redis> ZREVRANK sold:week 20
(integer) 59
```

The start page needs only the second command. It reads five entries from the end of a sorted structure, however many books there are. *SQL Practice* has 59 books in front of it, which `ZREVRANK` finds without counting them. A sale costs about $\log_2 500\approx9$ comparisons to find the new place, and the union of the week can be repeated once a minute. (Older texts use `ZREVRANGE` for the first five. It still works, but is [deprecated](https://redis.io/docs/latest/commands/zrevrange/) since version 6.2 in favor of `ZRANGE ... REV`.)

This is the pattern of Redis: choose the structure in which the answer is already lying there. Besides sorted sets there are strings and counters, hashes, lists, sets and streams, and also positions on the globe and vectors for searching by similarity. JSON documents and a search index, once separate modules, are [part of Redis](https://redis.io/legal/licenses/) since version 8.

## One command at a time

Redis carries out commands one after the other, in a single thread. That sounds like a weakness, but it is the reason for much that is good about it. No command can see another one half done, so each is atomic without any lock. And a command that only touches memory is over so quickly that the queue is no problem:

<!-- run: redis varies: number -->
```console
$ redis-benchmark --csv -c 50 -n 200000 -t get,incr | cut -d, -f1,2
"test","rps"
"GET","71123.76"
"INCR","95238.10"
$ redis-benchmark --csv -c 50 -n 2000000 -t get,incr -P 50 | cut -d, -f1,2
"test","rps"
"GET","1793722.00"
"INCR","1976284.62"
```

Fifty clients got roughly a hundred thousand answers per second, one every 10 microseconds. In the second run each client sent 50 commands at once and then waited for 50 answers, and the server managed well over ten times as many. So of the 10 microseconds, less than one went into the command itself. The rest was receiving and sending. This sending in groups is called **pipelining**, and it helps even more across a real network, where each round trip takes far longer than here.

The other side of the coin is that one slow command holds up everybody. The program [`blocked_server.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/12_database_engines/blocked_server.py) stores a million keys. One client then searches for the names that begin with `page:77`, while another one sends `PING` every two milliseconds:

```console
$ python -m blocked_server
KEYS  took   204 ms, the slowest PING meanwhile  187.8 ms
SCAN  took   431 ms, the slowest PING meanwhile    0.9 ms
```

`KEYS` looks at a million names in one go, and during that time nobody gets an answer. `SCAN` looks at a thousand, returns a position from which to go on, and lets others in before the next call. It takes longer in total, and nobody notices it. So `KEYS` has no place on a live server, and neither has a long script or a command that fetches millions of members at once. `SLOWLOG GET` lists the commands that took longest, and `redis-cli --bigkeys` finds the giants.

![KEYS as one long block, during which the PING of the other client waits, and SCAN as many short pieces with the answers to PING in between](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/12_database_engines/10_redis_blocked.svg)

## Several commands as one

Selling a book means taking a copy from the stock and putting the order on the list of parcels to pack. `MULTI` collects commands, and `EXEC` carries them out with nobody in between. Here is such a group with a mistake in it. `cart:1` is a hash, and `INCR` works only on numbers:

<!-- run: redis -->
```console
$ redis-cli HSET stock 20 5
1
$ redis-cli HSET cart:1 20 1
1
$ redis-cli --no-raw <<'END'
> MULTI
> HINCRBY stock 20 -1
> INCR cart:1
> RPUSH to_pack 104
> EXEC
> END
OK
QUEUED
QUEUED
QUEUED
1) (integer) 4
2) (error) WRONGTYPE Operation against a key holding the wrong kind of value
3) (integer) 1
$ redis-cli HGET stock 20
4
$ redis-cli LRANGE to_pack 0 -1
104
```

The second command failed, and the first and the third have been carried out. Redis [does not undo them](https://redis.io/docs/latest/develop/using-commands/transactions/). It promises that nobody comes in between, and that after a crash the group is there as a whole or not at all, but an error in the middle changes nothing about the rest. Only a command that is wrong before it runs, for example with a missing argument, makes `EXEC` refuse the whole group.

There is a second difference. All answers arrive after `EXEC`, so the program cannot read the stock inside the group and decide. If the decision concerns a single number, there is a command for it. `INCREX`, new in version 8.8, adds something only as long as the result stays within bounds:

```text
redis> SET stock:20 1
OK
redis> INCREX stock:20 BYINT -1 LBOUND 0
1) (integer) 0
2) (integer) -1
redis> INCREX stock:20 BYINT -1 LBOUND 0
1) (integer) 0
2) (integer) 0
```

The first line of each answer is the new number, the second what has really been added. The second customer reads a 0 there, which means "sold out". It is the conditional `UPDATE` from the note on [double booking](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/04_double_booking_problem.md). For decisions about several keys one sends a small Lua script that runs on the server. This one sells two copies of book 10 and one of book 20, or nothing:

```console
$ cat > sell.lua <<'END'
> for i, book in ipairs(KEYS) do
>   if tonumber(redis.call('GET', book) or 0) < tonumber(ARGV[i]) then return 'too few of ' .. book end
> end
> for i, book in ipairs(KEYS) do redis.call('DECRBY', book, ARGV[i]) end
> return 'sold'
> END
$ redis-cli MSET stock:10 5 stock:20 1
OK
$ redis-cli --eval sell.lua stock:10 stock:20 , 2 1
sold
$ redis-cli --eval sell.lua stock:10 stock:20 , 2 1
too few of stock:20
$ redis-cli MGET stock:10 stock:20
3
0
```

A script runs like one command, with nobody in between, and that also means that everybody waits for it. It checks everything first and writes afterwards, for a good reason: if it stopped with an error halfway, what it had already written would remain. The third way, `WATCH`, lets the program do the thinking. `EXEC` then does nothing if somebody has changed a watched key in the meantime, and one starts again.

## A limiter in one command

Somebody tries out passwords for Alice's account, and the shop wants to allow five attempts per minute. The obvious program counts with `INCR` and, at the first attempt, sets an expiry of 60 seconds with `EXPIRE`. These are two commands, and between them the program can die:

```text
redis> INCR attempts:alice
(integer) 1
redis> TTL attempts:alice
(integer) -1
```

The -1 means that this counter never expires. After four more attempts, perhaps next month, Alice is locked out for good. Setting the expiry with every attempt instead creates another fault: whoever keeps trying pushes the end of the minute away each time and never gets in again. Counter and expiry have to be one action, and the expiry must be set only once. `INCREX` can do that as well, where `ENX` means "only if there is no expiry yet":

```console
$ redis-cli DEL attempts:alice
1
$ for i in 1 2 3 4 5 6; do redis-cli INCREX attempts:alice BYINT 1 UBOUND 5 EX 60 ENX | xargs; done
1 1
2 1
3 1
4 1
5 1
5 0
$ redis-cli TTL attempts:alice
60
```

The sixth attempt added nothing, so it is refused. On servers before 8.8 a Lua script with `INCR` and `EXPIRE` does the same.

A fixed minute has a gap. If it begins with one attempt at second 0, the attacker can make four more at second 59 and five at second 60, nine within about a second. Against guessed passwords nearly twice the limit does not matter. If it does, keep the times of the last requests in a sorted set and count those of the last 60 seconds. That is exact, and it costs memory for every request.

## What a crash takes away

Everything is in the main memory. For the time after a restart Redis can do two things: write a picture of the whole memory to a file every now and then (**RDB**), and append every change to a log (**AOF**, append-only file). As delivered, it does only the first. The program [`kill_redis.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/12_database_engines/kill_redis.py) takes orders for a second, kills the server with `kill -9`, starts it again and counts. Then it sends 20 more orders and measures when each of them has reached the disk:

<!-- run: redis varies: number -->
```console
$ python -m kill_redis
appendfsync  confirmed    lost   on the disk after ... ms (20 orders)
default         12,486  12,486   -
everysec        16,379       0   60 157 169 205 217 242 243 284 353 363 512 557 559 573 751 776 911 974 977 1010
always           2,826       0   0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
```

By default all confirmed orders are lost. The rule is `save 3600 1 300 100 60 10000`: write a picture after an hour if at least 1 key has changed, after 5 minutes if 100 have, after a minute if 10,000 have. A shop with one order per minute never reaches 100 changes in 5 minutes. It gets one picture per hour and can lose 60 orders.

With the log and its normal setting, `appendfsync everysec`, nothing was lost. But look at the last column before you rejoice. The process was dead, but the operating system lived on and still held what Redis had handed over. If the *power* fails, only what is on the disk counts, and there the order arrives up to a second after its confirmation. At 20 orders per second that is 10 lost orders on average and 20 at worst. `appendfsync always` writes before it answers. It brings the loss to zero, and each order takes several times as long, because it has to wait for the disk. The [manual](https://redis.io/docs/latest/operate/oss_and_stack/management/persistence/) recommends to use log and pictures together for data that matters.

The log contains the commands as they came, so a counter that is raised 100,000 times fills it with 100,000 entries. Therefore Redis writes a new, short one from time to time, in which each key appears only with its present value.

None of this is a backup. If someone types `FLUSHALL`, the log faithfully records that as well. Copy the RDB file to another place regularly, as with [every database](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/01_backup_and_recovery_strategies.md).

## When the memory is full

By default Redis knows no limit. It grows until the operating system kills it. With `maxmemory` it gets one, and then it needs a rule for the time when that is reached. The default rule is to refuse:

<!-- run: redis -->
```text
redis> CONFIG SET maxmemory 100kb
OK
redis> SET profile:1 "Alice"
(error) OOM command not allowed when used memory > 'maxmemory'.
redis> GET stock:10
"3"
redis> CONFIG SET maxmemory 0
OK
```

For data that exists nowhere else, an error is right. A cache should rather throw something away, and the question is what. `allkeys-lru` removes what has not been used for the longest time, `allkeys-lfu` what is used least often, `allkeys-random` anything. Let us try it with the shop. For each request the program [`cache_policies.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/12_database_engines/cache_policies.py) needs the profile of the customer, 1,000 bytes, and stores it if it is not there. Only a fifth of the customers fits into the 10 MB it may use:

<!-- run: python big varies: number -->
```console
$ python -m cache_policies
                  1 request per visit  5 requests per visit
allkeys-random                    37%                   86%
allkeys-lru                       38%                   87%
allkeys-lfu                       44%                   86%
9,288 of 46,311 customers fit; the most active 9,288 send 57% of the requests
```

In the first column each customer comes, sends one request and leaves. There LRU is hardly better than chance. In this shop, whose orders were generated at random, it says nothing about tomorrow that somebody was here an hour ago. How *often* somebody comes does say something, and LFU uses it. But even a cache that always held the most active customers would answer only 57%, because the many others also send requests.

In the second column each customer sends five requests within a short time, and all rules give nearly the same. This can be calculated. The first of the five finds the profile only if it is left from an earlier visit, which for LRU succeeds in 38% of the cases as before, and the other four find it because the first has put it there. That gives $(4+0.38)/5\approx0.88$. The visit itself fills the cache, and the rule only matters for the first request. (LFU stays a little below its own $(4+0.44)/5$, because some newcomers are thrown out in the middle of their visit.)

![Share of requests answered from the cache for the three rules: 37, 38 and 44 percent with one request per visit, and about 86 percent for all of them with five](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/12_database_engines/10_redis_policies.svg)

So measure with your own requests before you argue about rules. `INFO stats` counts `keyspace_hits`, `keyspace_misses` and `evicted_keys`, and the [note on caching](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/03_database_caching.md) calculates what a miss costs. Do not give Redis all the memory of the machine. Buffers for clients and replicas come on top, and while it writes a picture or a new log, every page that changes meanwhile exists twice.

## A queue that remembers

The simplest queue is a list: the shop appends an order with `RPUSH`, and the packer takes the first with `LPOP`. If the packer's program dies after that, the order is gone from the list and not in the parcel. A **stream** handles this. It is a log of entries, and a group of readers for which Redis keeps account of who has received what:

<!-- run: redis -->
```text
redis> XGROUP CREATE orders packers 0 MKSTREAM
OK
redis> XADD orders 1-0 order_id 101
"1-0"
redis> XADD orders 2-0 order_id 102
"2-0"
redis> XREADGROUP GROUP packers anna COUNT 1 STREAMS orders >
1) 1) "orders"
   2) 1) 1) "1-0"
         2) 1) "order_id"
            2) "101"
redis> XREADGROUP GROUP packers ben COUNT 1 STREAMS orders >
1) 1) "orders"
   2) 1) 1) "2-0"
         2) 1) "order_id"
            2) "102"
redis> XACK orders packers 2-0
(integer) 1
redis> XAUTOCLAIM orders packers ben 0 0
1) "0-0"
2) 1) 1) "1-0"
      2) 1) "order_id"
         2) "101"
3) (empty array)
```

Anna got order 101 and Ben order 102, and only Ben has reported with `XACK` that he is done. When Anna stays silent for too long, Ben takes over her entry with `XAUTOCLAIM`. The first 0 there is the waiting time in milliseconds, which would be several minutes in reality. Perhaps Anna had packed the parcel and died just before the `XACK`. Then it is packed twice, unless Ben looks first. A queue with takeover delivers *at least* once. (`PUBLISH` and `SUBSCRIBE` are for the opposite need. They reach whoever is listening at this moment and keep nothing.)

## More than one server

A **replica** receives all changes of its primary and can take over. Redis confirms a write without waiting for the replica, so what was confirmed in the last moments can be missing after a takeover, as with every [asynchronous replication](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/04_synchronous_vs_asynchronous_replication.md). `WAIT 1 100` asks for one replica to have it, for at most 100 milliseconds. That makes the loss rarer, but [does not exclude it](https://redis.io/docs/latest/commands/wait/). The switch to the replica itself is made by [Sentinel](https://redis.io/docs/latest/operate/oss_and_stack/management/sentinel/), a group of small watchers that agree among themselves that the primary is dead.

If one server is too small, **Redis Cluster** spreads the keys. A key belongs to one of 16,384 slots, given by the [CRC16 checksum](https://redis.io/docs/latest/operate/oss_and_stack/reference/cluster-spec/) of its name modulo 16,384, and each server owns a part of the slots. A cluster with a single server is enough to see what this means for your commands:

<!-- run: redis -->
```console
$ redis-server --port 7000 --cluster-enabled yes --cluster-bus-port-protected-mode no --save '' --daemonize yes > /dev/null; sleep 1
$ redis-cli -p 7000 CLUSTER ADDSLOTSRANGE 0 16383; sleep 3
OK
$ redis-cli -p 7000 CLUSTER KEYSLOT cart:1
1420
$ python -c 'from binascii import crc_hqx; print(crc_hqx(b"cart:1", 0) % 16384)'
1420
$ redis-cli -p 7000 MSET cart:1 x profile:1 y
CROSSSLOT Keys in request don't hash to the same slot
$ redis-cli -p 7000 MSET 'cart:{1}' x 'profile:{1}' y
OK
$ redis-cli -p 7000 SHUTDOWN NOSAVE
```

A command, a `MULTI` group or a script may only touch keys of one slot, even if, as here, all slots lie on the same server. If a name contains braces, only the text between them is used for the slot, so everything about customer 1 can be kept together.

## Is it the right tool?

Redis is at its best when the data can be lost or rebuilt, when the key is known, and when one of its structures already is the answer. As the only home of orders and payments it asks for a lot of care, and it can neither join nor check a foreign key. Usually it stands next to a relational database, and then you should also decide what the shop does when Redis does not answer. A database that suddenly receives all the requests which the cache used to answer may be the next to fail. Set short timeouts in the program, and try it out once.

Redis itself has been available since version 8 under a [choice of three licenses](https://redis.io/legal/licenses/), of which one, the AGPL, is open source. [Valkey](https://valkey.io/topics/migration/) is a fork of version 7.2.4 with the old BSD license. Newer commands like `INCREX` need not exist there, so check before you rely on one.

## Questions

<details>
<summary>1. A colleague puts <code>GET stock:20</code>, a comparison in Python and <code>DECR stock:20</code> into the program and says: "Redis has only one thread, so nothing can happen in between." Is that right?</summary>

No. The single thread guarantees that nothing happens *within* a command. Between the two commands of one client Redis serves all others. Two customers can both read a 1 and both decrement, and the stock is -1. The comparison has to move to the server, into `INCREX` with `LBOUND 0` or into a script.

</details>

<details>
<summary>2. A shop writes 200 changes per second to Redis, with the default settings. How much can a crash cost?</summary>

In a minute that is 12,000 changes, so the rule "10,000 changes in 60 seconds" applies and there is a picture about every minute. At worst a minute is lost, 12,000 changes, plus the time that writing the picture takes. The shop with one order per minute can lose a whole hour, but that is only 60. More traffic makes the time shorter and the number larger.

</details>

<details>
<summary>3. A cache answers 87% of the requests, and with twice the memory it would be 90%. Is that worth it?</summary>

The hits hardly change, but what the database sees is the misses. They fall from 13% to 10%, so the database gets 23% fewer requests. If it is at its limit, this is a lot. If it is bored, it is nothing. Look at the misses and not at the hits.

</details>
