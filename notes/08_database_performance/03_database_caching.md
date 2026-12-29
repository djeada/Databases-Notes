# Database Caching

Under each book the shop shows five others: "Customers who bought this book also bought". The five titles hardly ever change, and yet the database finds them anew for every visitor. For the bestseller it looks at more than 20,000 pages to do so, several times a second. It would be enough to do this once and to write the answer down.

That is a **cache**: a copy of an answer, kept in a place that is quicker to reach than the source. Storing the copy takes one line of code. This note is mostly about what comes after that line. The copy can be out of date, the cache can be too small, two programs can leave a wrong copy behind without any error, and when a popular copy disappears, everybody may ask the database at the same moment.

## An answer worth keeping

The copies go into Redis, a server that keeps values in memory, each under a name, its **key**. We need very little of it here; the note on [Redis](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/10_redis.md) shows the rest. `EX 600` lets an entry disappear after 600 seconds, and a key that does not exist gives an empty answer:

<!-- run: redis -->
```text
redis> SET also_bought:20 "[\"History Notebook\", \"Chess Puzzles\"]" EX 600
OK
redis> TTL also_bought:20
(integer) 600
redis> GET also_bought:30
(nil)
```

The source is PostgreSQL with the shop's million orders. The module [`also_bought.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/08_database_performance/also_bought.py) contains the query, which joins the order lines with themselves, and opens the connections. We first give the table the index that it needs, since a cache in front of a query that lacks an [index](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/05_indexing.md) only hides the mistake until the first miss.

<!-- run: postgres big varies: number -->
```python
import time
from also_bought import QUERY, ask_the_database, database, redis_cache

db, cache = database(), redis_cache()
db.execute("CREATE INDEX items_product ON order_items (product_id)")

def also_bought(book):
    key = f"also_bought:{book}"
    answer = cache.get(key)
    if answer is None:                          # a miss: ask the source and write it down
        answer = ask_the_database(db, book)
        cache.set(key, answer, ex=600)
    return answer                               # otherwise a hit

print(also_bought(1090))
```
```text
["History Notebook, Second Edition", "Chess Stories in Depth", "Gardening Handbook in Depth", "Chess Puzzles in Depth", "Statistics Primer for Beginners"]
```

The program looks into the cache first, and on a **miss** it asks the database and fills the cache itself. This pattern is called **cache-aside**. Is it worth it? Here are the pages that PostgreSQL has to look at, and the times:

```python
def pages(query, book):
    explain = "EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + query
    plan = db.execute(explain, {"book": book}).fetchone()[0][0]["Plan"]
    return plan["Shared Hit Blocks"] + plan["Shared Read Blocks"]

def milliseconds(action, times):
    start = time.perf_counter()
    for _ in range(times):
        action()
    return 1000 * (time.perf_counter() - start) / times

ROW = "SELECT title, price_cents, stock FROM products WHERE product_id = %(book)s"
print("                          pages   database   from Redis")
for name, query, book, times in (
    ("also bought, bestseller", QUERY, 1090, 10),
    ("also bought, book 20", QUERY, 20, 10),
    ("title, price and stock", ROW, 20, 1000),
):
    ask = milliseconds(lambda: db.execute(query, {"book": book}).fetchall(), times)
    hit = milliseconds(lambda: cache.get("also_bought:1090"), 1000)
    print(f"{name:<24} {pages(query, book):6,} {ask:7.2f} ms {hit:9.2f} ms")
```
```text
                          pages   database   from Redis
also bought, bestseller  23,327  252.00 ms      0.07 ms
also bought, book 20     19,553   24.71 ms      0.07 ms
title, price and stock        3    0.07 ms      0.07 ms
```

For the bestseller the copy is thousands of times cheaper. For a single row by its primary key there is next to nothing to win, because most of the time is the way there and back, to Redis as to PostgreSQL. A cache in front of such lookups brings a second server and all the troubles of this note for nothing.

PostgreSQL had all these pages in memory already. Its own [page cache](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/01_how_tables_and_indexes_are_stored_on_disk.md) saves the way to the disk, but not the work of joining, counting and sorting. The database keeps that cache correct by itself. Ours we have to look after ourselves.

## How old may it be?

Suppose that an entry lives for $T$ seconds and that a book gets $\lambda$ visitors per second. Each miss stores a copy. During its life $\lambda T$ visitors arrive on average, and all of them find it. The next one after that is the next miss. So of $1+\lambda T$ visitors $\lambda T$ are served from the cache, and the share of hits, the **hit rate**, is

$$
h=\frac{\lambda T}{1+\lambda T} .
$$

The sales in our shop are very uneven. The $k$-th most popular of the 500 books has a share proportional to $1/(k+2)$, which gives the bestseller 6.3% and the last book 0.04%. If 20 visitors per second look at books, that is 1.26 visitors per second for the first and one in 133 seconds for the last.

```python
weight = [1 / (k + 2) for k in range(1, 501)]
rate = [20 * w / sum(weight) for w in weight]            # visitors per second for each book
print("lifetime   bestseller   last book   all books   queries per second")
for life in (10, 60, 600, 3600):
    first, last = (r * life / (1 + r * life) for r in (rate[0], rate[-1]))
    queries = sum(r / (1 + r * life) for r in rate)
    print(f"{life:6} s {first:11.1%} {last:11.1%} {1 - queries / 20:11.1%} {queries:20.2f}")
```
```text
lifetime   bestseller   last book   all books   queries per second
    10 s       92.6%        7.0%       51.0%                 9.80
    60 s       98.7%       31.1%       78.1%                 4.37
   600 s       99.9%       81.9%       96.2%                 0.75
  3600 s      100.0%       96.4%       99.3%                 0.14
```

Read the last column rather than the one before it. Going from ten minutes to an hour improves the hit rate from 96% to 99%, which sounds like little, but the database gets only a fifth of the queries. What counts for the database is the share of *misses*. And however many visitors come, 500 books with a lifetime of $T$ cannot cause more than $500/T$ queries per second. That is the real gift of a cache: the load no longer grows with the crowd.

How long the lifetime may be is not a technical question. Somebody has to say how old the answer may be, for each kind of answer. "Also bought" may be a day old and nobody will notice. A price is a promise, and five minutes are already a matter for discussion. The stock shown on the page may be a little old, as long as the purchase itself does not trust it: the [statement that sells the last copy](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/04_double_booking_problem.md) has to look at the database. The same goes for permissions: a blocked customer must not stay logged in for ten minutes because a cache remembers him kindly.

## How large must it be?

Five hundred lists of titles fit anywhere. A shop with a million articles that caches finished pages in five languages has to choose. Which hit rate can we expect if only a part fits into memory?

At best, a cache with room for $k$ entries holds the $k$ most popular ones. Its hit rate is their share of all views, and with the shares of our shop

$$
h(k)=\frac{\sum_{i=1}^{k}\frac{1}{i+2}}{\sum_{i=1}^{500}\frac{1}{i+2}}\approx\frac{\ln\frac{k+2.5}{2.5}}{\ln\frac{502.5}{2.5}} .
$$

A tenth of the books gives $\ln21/\ln201=0.57$. The logarithm means that every *doubling* of the memory adds about the same, here some 13 points.

But Redis does not know which books are popular. When its memory is full, it has to decide what to throw out, by a rule that one sets as `maxmemory-policy`. The rule LRU, least recently used, throws out what nobody has asked for the longest. LFU, least frequently used, counts how often each key is asked for. The program [`hit_rate.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/08_database_performance/hit_rate.py) gives Redis room for 25 to 400 pages and replays 20,000 real sales of the shop as if each were a view:

```console
$ python -m hit_rate
room for    best possible   exact LRU   Redis LRU   Redis random   Redis LFU
  25 books           45%           26%         19%           26%          38%
  50 books           57%           41%         35%           36%          52%
 100 books           70%           57%         50%           51%          64%
 200 books           83%           75%         70%           70%          78%
 400 books           96%           94%         92%           92%          94%
```

![Hit rate against the number of pages that fit: the best possible curve rises like a logarithm, Redis with LFU stays about five points below it, with LRU ten to twenty](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/08_database_performance/03_database_caching_size.svg)

LFU comes close to the best that is possible. LRU does not, even when it is done exactly as in the third column. With room for 25 books it makes room for every book that anybody looks at once, and throws out a good seller for it. If the popularity is as steady as here, take LFU. If it changes quickly, as with news, LRU adapts faster.

The columns for LRU and for throwing out at random agree, and this is a peculiarity of our test. Redis notes the time of the last use [in whole seconds](https://github.com/redis/redis/blob/8.2/src/server.h) and compares only a [few keys chosen at random](https://redis.io/docs/latest/develop/reference/eviction/). We have sent the views of a quarter of an hour in two seconds, and in this rush all keys look equally old. In a real shop, where an entry lives for minutes, Redis comes close to the exact LRU.

Without any setting Redis has no limit at all, and if one sets only `maxmemory`, it throws nothing out but refuses to store more, with the error `command not allowed when used memory > 'maxmemory'`. For a cache choose one of the `allkeys` rules. The numbers of hits, misses and evicted keys stand in `INFO stats`.

## The wrong copy

A price has changed and customers should not see the old one for ten minutes. So whoever changes it also deletes the entry, which is called **invalidation**, and the next visitor fetches the new price. That is right, and it has a hole. Here a visitor and an editor act at the same time, step by step:

```python
visitor, editor = database(), database()
PRICE = "SELECT price_cents FROM products WHERE product_id = 20"

print("visitor finds", cache.get("price:20"), "in the cache")
(seen,) = visitor.execute(PRICE).fetchone()
print("visitor reads", seen, "in the database and builds the page")

editor.execute("UPDATE products SET price_cents = 1990 WHERE product_id = 20")
print("editor changes the price and deletes", cache.delete("price:20"), "entries")

cache.set("price:20", seen, ex=600)
print("visitor stores", seen)
print("database:", visitor.execute(PRICE).fetchone()[0], "  cache:", cache.get("price:20"))
```
```text
visitor finds None in the cache
visitor reads 2500 in the database and builds the page
editor changes the price and deletes 0 entries
visitor stores 2500
database: 1990   cache: 2500
```

![Visitor and editor on a time line: the visitor reads the old price, the editor commits the new one and deletes the entry, and then the visitor stores the old price](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/08_database_performance/03_database_caching_race.svg)

No statement has failed, and for the next ten minutes the shop shows the wrong price. The deletion came too early, because the old value was still on its way.

How often does this happen? The program [`stale_race.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/08_database_performance/stale_race.py) changes a price 100 times while eight customers keep looking at it, and counts how often the old price is left in the cache. Building a page takes 10 ms, and so does the rest of the editor's transaction after the `UPDATE`.

```console
$ python -m stale_race
old price still in the cache after 100 changes
                          entry was there   entry had just expired
delete, then commit                    70                       89
commit, then delete                     0                       44
commit, delete, ticket                  0                        0
```

The first line deletes the entry *before* the commit, which is easily done by accident if the deletion stands next to the `UPDATE` in the code. Then every visitor who comes before the commit still reads the old price, as the [isolation](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/04_isolation.md) of transactions demands, and stores it anew. This goes wrong nearly every time. So delete after the commit. If your framework has a hook that is called after a commit, this is what it is for.

The second line does that. While the entry is there, nobody asks the database, and nothing can go wrong. But if it has just expired, somebody is loading it, and a change that falls into this moment is lost. On a real page this is rare. If loading takes $w$ seconds and the lifetime is $T$, a change meets a loading visitor with a chance of about $w/T$, which is 1 in 2,400 for a quarter of a second and ten minutes. It will happen, though, and nobody will be able to repeat it.

The last line closes the hole. A visitor who finds nothing takes a numbered ticket, stored under a second key, before asking the database. The editor deletes the entry *and* the ticket. And the visitor may store the value only if the ticket is still there. The comparison and the storing have to be one step, so they are a small script that Redis runs without interruption:

<!-- run: no -->
```lua
if redis.call('GET', KEYS[2]) == ARGV[2] then     -- is it still my ticket?
    redis.call('DEL', KEYS[2])
    return redis.call('SET', KEYS[1], ARGV[1], 'EX', 60)
end
```

If the ticket is gone, the visitor shows what he has read, but does not store it. Facebook built the same idea into its caches under the name [lease](https://www.usenix.org/system/files/conference/nsdi13/nsdi13-final170_update.pdf).

One hole remains. If the editor's program dies between the commit and the deletion, nobody deletes anything. That is why every entry gets a lifetime, also one that is always invalidated: the lifetime is the longest time for which a mistake can last. Loading from a [replica](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/01_intro_to_replication.md) opens the hole again as well, since the replica may still show the old price after the entry has been deleted.

## When the bestseller expires

On a good evening sixty customers per second look at the bestseller. The entry expires. The first customer finds nothing and asks the database, which needs about 0.2 seconds. During this time twelve more arrive, find nothing either, and ask as well. This is a **stampede**, and it feeds itself: the more queries run side by side, the longer each of them takes, and the longer nothing is in the cache.

One can calculate how bad it gets. Let $m$ processors share the work evenly, $w$ be the time that one query needs alone, and $\lambda$ the visitors per second. As long as fewer than $m$ queries run, the first one proceeds at full speed. After $t_0=m/\lambda$ seconds the processors are all busy, and from then on, with $\lambda t$ queries running at the time $t$, the first gets only the share $m/(\lambda t)$ of a processor. It is finished at the time $t_1$ when the shares add up to its work:

$$
t_0+\int_{t_0}^{t_1}\frac{m}{\lambda t}\thinspace dt=w
\quad\Longrightarrow\quad
t_1=\frac{m}{\lambda}\thinspace e^{\lambda w/m-1} .
$$

The load is in the exponent. With $m=4$ and $\lambda=60$ a query of 0.2 s is done after 0.49 s, when 30 are running. If it needs 0.3 s, because the server is busy with something else, it takes 2.2 s, and more than 130 are running. The program [`stampede.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/08_database_performance/stampede.py) lets the entry expire after one second and tries three ways to go on:

<!-- run: postgres big varies: number -->
```console
$ python -m stampede
entry has expired      requests   queries   waited 0.1 s   longest
everybody_asks              296       200            243  19464 ms
one_asks                    296         1             21    519 ms
old_answer_meanwhile        296         1              0     17 ms

most queries running at once, in each quarter of a second
everybody_asks          0   0   0   0   7  21  30  45  58  74  80  80  80  80  80  80  80  80  80  80
one_asks                0   0   0   0   1   1   1   0   0   0   0   0   0   0   0   0   0   0   0   0
old_answer_meanwhile    0   0   0   0   1   1   1   0   0   0   0   0   0   0   0   0   0   0   0   0
```

![Queries running at once in the five seconds of the test: without protection they pile up after the entry has expired, with a lock or an old copy there is never more than one](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/08_database_performance/03_database_caching_stampede.svg)

In the first line the crowd grows until it has used up all 80 connections that the program may open, and from then on the visitors queue for a connection as well. The computer was busy with other work during this run, so that a single query took half a second. On a server with nothing else to do the peak is lower, but the shape is the same.

In the second line only one visitor may ask. The first who finds nothing sets a lock with `SET lock me NX EX 10`, where `NX` means "only if it does not exist", and the others look again every 20 ms until the answer is there. Whoever gets the lock looks into the cache once more, because the answer may have come in the last moment. The lock has a lifetime too, in case its owner dies. The ticket of the last section can serve as this lock, so that one mechanism closes both holes. Those who come during the calculation still have to wait for it.

In the third line nobody waits. A second copy of the answer lives longer than the first. When the first has expired, one visitor starts the calculation in the background, and everybody gets the old answer until the new one is there. For "also bought" this is the best way, because a list that is a second too old does no harm. One can also renew a single copy shortly *before* it expires.

A crowd can also meet many different keys. If the shop fills its cache at six in the morning and gives every entry an hour, they all expire at seven. Add a random part to each lifetime, for example 60 minutes plus up to 10, and the 500 queries spread over ten minutes instead of one second.

## When the cache is gone

With a cache the shop can serve more customers than its database could. That is the purpose, and the danger as well. Without a cache, a view costs 51 ms of work on average, measured over 200 sales. At 20 views per second this keeps $20\cdot0.051\approx1$ processor busy, which our server can bear. At 200 views it takes ten processors. If the shop has grown to that size behind its cache and Redis is restarted empty, the database gets all of it at once, and the shop does not come back until somebody turns the visitors away.

So decide what happens without a cache *before* the shop depends on it, and try it. The query to Redis needs a short timeout, some 50 ms, or a hanging cache stops the shop although the database is fine. The number of simultaneous queries to the database needs a limit, as a [pool of connections](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/08_connection_pooling_batching_and_n_plus_one.md) gives it. And a page can do without some things: a shop that leaves out "also bought" for five minutes still sells books.

## What belongs into the key

The key must name everything on which the answer depends. A page that shows prices in two currencies needs the currency in its key. A list of "my orders" under the key `orders:open` shows Alice's orders to Bob, and this mistake has nothing to do with speed. If the format of the stored value changes with a new version of the program, put a version into the key, `v2:also_bought:20`, because during the change the old program and the new one read the same cache.

Sometimes the answer is "there is no such book". It is worth storing as well, or a robot that asks for thousands of invented numbers reaches the database with every request. Give such an entry a short lifetime, because the book may arrive tomorrow.

## Other ways to write

In a **read-through** cache the cache itself fetches missing values, which changes who writes the code and none of the problems. With **write-through** the program writes a new value into the database and into the cache at once instead of deleting it. That saves the next miss, but two editors can overtake each other: the first commits 1990 and the second 2190, and if they reach the cache in the other order, it keeps 1990. Deleting has no such order, since two deletions do the same.

**Write-behind** is a different thing altogether. The cache accepts the change, confirms it, and writes it into the database later. This makes writing very fast, and everything that has not been written yet is lost if the cache dies. For counting page views that may be a fair trade. For orders it is not.

Before any of this, ask whether the work can be avoided. An index, a [better query](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/01_query_optimization_techniques.md), or a result stored inside the database as a [materialized view](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/04_materialized_views.md) has no second server that can disagree with the first. A cache is right when many people ask for the same expensive answer and when somebody has said aloud how old it may be.

## Questions

<details>
<summary>1. The hit rate rises from 90% to 95%. How much does the database notice, and how much the visitors?</summary>

The database gets 5% of the requests instead of 10%, so its load from this page is halved. For the visitors take 1 ms for a hit and 200 ms for a miss. The average falls from $0.9\cdot1+0.1\cdot200=20.9$ ms to about 11 ms, also nearly a half. But the median was 1 ms before and is 1 ms after, and the slowest visitor in a hundred still waits 200 ms. Only a hit rate above 99% changes that.

</details>

<details>
<summary>2. In the race between visitor and editor, somebody proposes to delete the entry twice, once after the commit and once more a second later. What does this achieve?</summary>

It catches every visitor who had read the old price and needs less than a second to store it. The wrong price is then visible for a second at most. It is not a guarantee, because a visitor whose program is held up for longer still stores the old value after the second deletion, and that deletion may itself get lost if the editor's program ends too soon. As a cheap improvement it is not bad, and the lifetime remains the last resort.

</details>

<details>
<summary>3. The formula for the stampede has the load in the exponent. What happens for $\lambda w \lt m$?</summary>

Then the first query is finished before all processors are busy, after exactly $w$ seconds, and the formula does not apply. $\lambda w$ queries have started in vain, but nobody was slowed down. A stampede is harmless as long as the processors could bear the full load without any cache. So the danger grows with the success of the cache: the more it saves, the worse the moment without it.

</details>
