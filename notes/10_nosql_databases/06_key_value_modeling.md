# Key-Value Modeling

Alice puts two books into her cart, goes to lunch, and comes back on her phone. Every page she opens shows how many books are in the cart, so the shop asks for it thousands of times a minute. It is always the same question, "what is in the cart of customer 1?", and the answer is a handful of numbers. A key-value store such as Redis is made for this. It holds pairs of a key and a value, and it can do one thing extremely fast: give out the value when you name the key.

That is also nearly the only thing it can do. There is no `WHERE`. The key is the one question the store can answer, and so the whole design begins with a list of the questions. This note builds the shop's carts and sessions that way, with Redis 8.12. How Redis works inside, what it loses in a crash and what it does when the memory is full is the subject of the [note on Redis](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/10_redis.md).

## The key is the question

Customer 1 has one copy of book 10 and two of book 20:

<!-- run: redis -->
```text
redis> HSET cart:1 10 1 20 2
(integer) 2
redis> HGETALL cart:1
1) "10"
2) "1"
3) "20"
4) "2"
redis> HINCRBY cart:1 20 -1
(integer) 1
redis> HGET cart:1 20
"1"
```

`cart:1` is the key. The value here is a **hash**, a small table of fields and values, with the number of the book as the field. The colon has no meaning for Redis. It is a habit that keeps the names readable and lets tools count how many keys belong to the carts.

Now the owner wants to know which customers have *SQL Practice* in their carts, because the price is about to change. No key answers that. One has to go through all carts and look into each. The program [`scan_or_index.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/10_nosql_databases/scan_or_index.py) does it with 100,000 carts of three books. Then it asks a second time, with a set of customers that was kept for each book while the carts were filled:

```console
$ python -m scan_or_index
ask_every_cart    605 carts found with  100,101 commands
ask_the_index     605 carts found with        1 commands
```

The set `in_carts:20` is what a relational database calls a secondary index, only that here your program maintains it. Each time a book goes into a cart, two keys have to change, and if somebody forgets one of them in one place of the code, the answer is wrong and nothing reports it. Send both changes as one unit, between `MULTI` and `EXEC`, so that a crash of the program cannot leave half of it. A cart with $n$ books then costs $n$ additional writes, whether or not the question is ever asked. With one or two such questions that is a good trade. With ten you are writing a relational database by hand, and PostgreSQL has already been written.

## An index that outlives its entries

There is one more trap. Sessions are meant to disappear by themselves after a while, and Redis can do that. The shop also remembers which sessions belong to Alice, so that "log out everywhere" can find them:

```console
$ redis-cli HSET session:7f3a customer 1
1
$ redis-cli EXPIRE session:7f3a 1
1
$ redis-cli SADD sessions_of:1 7f3a
1
$ sleep 1.5
$ redis-cli EXISTS session:7f3a
0
$ redis-cli SMEMBERS sessions_of:1
7f3a
```

The session is gone, and the index still names it. Redis lets keys expire one by one and knows nothing about a connection between them. If nobody cleans up, `sessions_of:1` grows with every login of the next ten years.

The usual cure stores the time of expiry in the index itself. A **sorted set** keeps its members ordered by a number, and here the number is the second in which the session ends. Before each use one removes what lies in the past. Suppose that it is now 1767225600, midnight on New Year's Day 2026:

```text
redis> ZADD sessions_by_end:1 1767222000 7f3a 1767229200 c41d
(integer) 2
redis> ZREMRANGEBYSCORE sessions_by_end:1 -inf 1767225600
(integer) 1
redis> ZRANGE sessions_by_end:1 0 -1 WITHSCORES
1) "c41d"
2) "1767229200"
```

Even so, treat an entry of such an index as a hint. It may point to a session that somebody has ended a moment ago, and a program that finds nothing under the key has to accept that calmly.

## Names that cannot collide

Suppose the shop becomes a platform for many bookshops, and someone builds keys by putting the number of the shop and the number of the customer next to each other. Shop 1 with customer 23 gives `123`, and so does shop 12 with customer 3. One of them sees the cart of the other. With a separator, `shop:1:cart:23`, this cannot happen as long as the parts themselves contain no colon. Numbers never do. A text typed by a user may, so encode or hash it first.

Everything that changes the value belongs in the key. If a page about a book depends on the language and the currency, then `page:20` is wrong and `page:20:de:EUR` is right. Forgetting such a part is a typical fault of caches: the first visitor decides what all others see. The [note on caching](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/03_database_caching.md) follows this through, with everything else about copies that grow old.

The form of the value is a schema as well, though only your program knows it. When a new version of the program writes a different form, put a number into the name, `cart:v2:1`. Old and new programs can then run side by side during the change. For a cache that is all, because the old keys expire. For data that must survive, the program reads `v2`, and if nothing is there, it reads the old key and converts it.

And keep the names short but readable. The name is stored with every single key. With ten million keys, 30 needless bytes are 300 MB of memory.

## One value or many

There are several ways to store a cart of five books: a JSON text with a list of lines, a shorter JSON text, a hash, or a separate key for each book, like `cart:1:20`. The program [`cart_shapes.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/10_nosql_databases/cart_shapes.py) stores 50,000 carts in each way and compares the memory of the server before and after:

<!-- run: redis varies: / \d{2,3} +\d{3}/ -->
```console
$ python -m cart_shapes
shape           keys  bytes per cart  with expiry
json_lines         1             239          263
json_short         1             103          127
one_hash           1              79          103
key_per_book       5             252          363
```

Separate keys need three times the memory of the hash for the same ten numbers. A key costs about 50 bytes before it holds anything useful, for its name, its place in the table of all keys and the description of its value, and here each book pays that anew. An expiry costs about 23 bytes per key, and with one key per book it is paid five times as well. The JSON with `product_id` and `quantity` written out in each line spends most of its space on these two words.

Memory is one side. The other is what happens when two devices change the cart at the same time. Alice's phone and her laptop both add a book, and the cart is a JSON text:

<!-- run: redis -->
```python
import json
import redis

phone, laptop = redis.Redis(decode_responses=True), redis.Redis(decode_responses=True)
phone.set("cart_json:1", json.dumps({"10": 1}))

on_phone = json.loads(phone.get("cart_json:1"))
on_laptop = json.loads(laptop.get("cart_json:1"))
on_phone["20"] = 1
on_laptop["30"] = 1
phone.set("cart_json:1", json.dumps(on_phone))
laptop.set("cart_json:1", json.dumps(on_laptop))
print("as JSON:", phone.get("cart_json:1"))

phone.hset("cart:1", mapping={"10": 1})
phone.hincrby("cart:1", "20", 1)
laptop.hincrby("cart:1", "30", 1)
print("as hash:", phone.hgetall("cart:1"))
```
```text
as JSON: {"10": 1, "30": 1}
as hash: {'10': '1', '20': '1', '30': '1'}
```

Book 20 has vanished from the JSON. Whoever has to read, change and write back a whole value can overwrite a change that came in between, the [lost update](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/04_double_booking_problem.md) that every database knows. With the hash each device sends only its own change, and Redis carries out one command after the other.

So a rule for the shape follows. What is read together goes under one key, and what is changed separately becomes a field in it. A JSON text is right if the value is always written as a whole, such as a finished page.

Hashes have a limit that you should know about. A short one is stored as a plain list of bytes, in which Redis searches from the front. If it gets longer than 512 fields, or if one value is longer than 64 bytes, Redis rebuilds it as a real hash table:

```console
$ python -m cart_shapes grow
fields    bytes  per field  encoding
     5       52       10.4  listpack
    50      270        5.4  listpack
   200    1,020        5.1  listpack
   512    2,683        5.2  listpack
   513   22,016       42.9  hashtable
  1000   35,166       35.2  hashtable
  5000  204,510       40.9  hashtable
```

With one more field the same data needs eight times the memory. It is also a way without return: a hash that has been converted stays converted when it shrinks. A cart will hardly ever get there, but "all view counters of the shop in one hash" will.

![Left: bytes per cart of five books in four shapes, from 79 for a hash to 252 for a key per book, and more with an expiry. Right: size of one hash against the number of fields, with a jump by a factor of eight between 512 and 513 fields](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/10_nosql_databases/06_key_value_modeling_shapes.svg)

## How long does a key live?

In a relational database old rows stay until somebody deletes them. Here the lifetime is part of the model, and it decides how much memory you need. If $\lambda$ keys are created per second and each lives for $T$ seconds, then in the long run

$$
N=\lambda T
$$

of them exist at the same time. Say that every visitor gets a session, and that search engines and other robots, which never send their session back, open 50 new ones per second. With a lifetime of 30 days there are $50\cdot2{,}592{,}000\approx130$ million sessions. At 100 bytes each, that is 13 GB for visitors who will never return. With one hour it is $50\cdot3{,}600=180{,}000$ sessions and 18 MB. A common way out is to give a new session a short life, and a long one only when somebody logs in.

An active session should stay alive. `GETEX` reads a text and sets a new expiry in one step; for a hash one sends `EXPIRE` along with the read. In the other direction there is a surprise:

```text
redis> SET page:20:de:EUR "<h1>SQL Practice</h1>" EX 600
OK
redis> TTL page:20:de:EUR
(integer) 600
redis> SET page:20:de:EUR "<h1>SQL Practice, new edition</h1>"
OK
redis> TTL page:20:de:EUR
(integer) -1
```

`TTL` answers with the seconds that are left, and -1 means "forever". A plain `SET` replaces the value *and* throws away the expiry. One place in the program that forgets `EX` or `KEEPTTL` is enough to turn keys that clean up after themselves into keys that stay. `HINCRBY`, `HSET` and other commands that change a part of a value leave the expiry alone.

The other question is what happens on the day the key is gone too early, through its expiry, a full memory or a crash. For the page, nothing: the shop builds it again. For the cart, Alice is annoyed. For a paid order it would be a catastrophe, and therefore the order does not belong here at all, but in a database that [waits for the disk](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/05_durability.md) before it says yes. Ask this for each kind of key before you store the first one.

## The same request twice

Alice presses "buy", the train enters a tunnel, and her phone sends the request again. The second one must not become a second order. If the phone sends a random number with the request, here 4711, the server can make a key from it:

```text
redis> SET request:1:4711 "in progress" NX GET EX 86400
(nil)
redis> SET request:1:4711 "in progress" NX GET EX 86400
"in progress"
redis> SET request:1:4711 "order 104" XX KEEPTTL
OK
redis> SET request:1:4711 "in progress" NX GET EX 86400
"order 104"
```

`NX` means "only if the key does not exist", and `GET` returns what was there before. The first request gets `(nil)`, so the way is free, and in the same instant the place is taken. A repetition learns that the order is in progress, and later that it has become number 104. The customer's number is in the key so that nobody can ask for the result of someone else.

It has to be one command. If the program first asked with `EXISTS` and then wrote with `SET`, two requests could both ask before either had written.

What if the server dies while the key says "in progress"? Then every repetition hears "in progress" until the day is over, although nobody is working on it. A shorter life for this first state helps, but not completely, because Redis and the orders are in two different systems and no transaction spans both. For orders a [unique column](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/04_double_booking_problem.md#when-paying-takes-ten-minutes) in the database is therefore the better place: the number of the request is then stored together with the order or not at all. The key in front of it saves work. It should not be the only guard.

## A lock with an expiry date

With the same `NX` one can build a lock. Every night one of several servers should write the sales report, and only one. Whoever succeeds in creating `lock:report` does it. The key needs an expiry, or a server that dies with the lock in its hand would block the report forever.

But an expiry brings a new danger. Server A takes the lock for 0.2 seconds, and then it is held up, by a slow disk or by garbage collection. The time runs out, and server B gets the lock:

```console
$ redis-cli SET lock:report A NX PX 200
OK
$ sleep 0.6
$ redis-cli SET lock:report B NX PX 60000
OK
$ redis-cli DELEX lock:report IFEQ A
0
$ redis-cli GET lock:report
B
```

Now A wakes up, finishes, and wants to give back the lock. With a plain `DEL` it would delete the lock of B, and a third server could start. Each owner therefore writes a value of its own into the lock, and `DELEX ... IFEQ` deletes only if the value is still the same. The `0` says that A had nothing left to give back. (The command exists since Redis 8.4. Before that one needed a [short script](https://redis.io/docs/latest/develop/clients/patterns/distributed-locks/).)

![Server A gets the lock and is held up. Its time runs out, B gets the lock and works, and A wakes up and writes as well, so that both work at the same time](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/10_nosql_databases/06_key_value_modeling_lock.svg)

This repairs the deletion and nothing else. In the middle of the picture A and B both believe that they have the lock, and no expiry, however long, excludes that. Only the place where the result is stored can. Give out a number with each lock, which `INCR lock:report:number` does, send it along with the result, and let the receiver refuse a number that is lower than the highest it has seen. In SQL this is `UPDATE reports SET ..., writer = 8 WHERE day = '2025-01-12' AND writer < 8`.

So a lock in Redis is good for saving work. If a report is written twice once a year, no harm is done. If two owners of the lock would cost money, the decision belongs in the database that holds the money.

## One key that everybody wants

A large Redis installation spreads its keys over several servers, and more servers carry more load. But each key lives on one of them, and there one command is carried out after the other. Assume that a server manages 100,000 commands per second. If the start page counts its visitors with `INCR views:home` and has 150,000 visitors per second, then adding servers does not help at all, since all of them want this one key.

A counter can be split. Let each visitor increment one of 16 keys, `views:home:0` to `views:home:15`, chosen at random. Every key now gets about 9,400 increments per second, and the 16 keys lie on different servers. To read the total one fetches all 16 and adds them up, so reading has become 16 times as expensive. For a number that is written with each visit and read once a minute this is an excellent trade. For the stock of a book it is not, because the question "is one left?" needs the total each time.

Large values cause trouble in a similar way. A value of 1 MB is 8 million bits, and over a network of 1 Gbit per second at most 125 of them pass in a second, whatever the server could do. A list of all customers under one key is a table in disguise, and each reader who wants one entry pays for all of them if the program fetches the whole.

## When this is the wrong model

The model fits as long as every request knows its key before it asks. Sessions, carts, counters, finished pages, and "has this happened already?" are like that. It stops fitting when the questions multiply. If you catch yourself maintaining a third index by hand, wanting two keys to change together with a check of a third, or scanning all keys to find some, the data has relations, and it belongs in a database that knows about them.

Most shops need both. PostgreSQL holds what must be true, and the key-value store holds what must be fast and may be lost. The way to test which is which is to imagine that all keys disappear tonight. Whatever you would miss tomorrow is in the wrong place, or needs a backup.

## Questions

<details>
<summary>1. The shop wants to count the views of 1,000,000 different pages. One key per page or one hash with a million fields?</summary>

Neither is good. A million separate keys need about 50 bytes each, 50 MB, most of it for administration. A single hash with a million fields is a real hash table with some 40 bytes per field, so hardly better, and it lies on one server. In between is a trick: 10,000 hashes with 100 fields each, `views:4711` for the pages 471100 to 471199. They stay below 512 fields, so each counter costs 5 bytes instead of 50, and the hashes spread over all servers. The price is that a single counter cannot be found by its own name anymore, and that a normal expiry applies to the whole hash.

</details>

<details>
<summary>2. A colleague stores each customer as <code>customer:1:name</code>, <code>customer:1:email</code> and <code>customer:1:city</code>, "because then one can read just the name". What do you say?</summary>

A hash can do that too, with `HGET customer:1 name`. The three keys cost about three times the administration, they can expire at different times, and in an installation with several servers they may lie on three of them. Then there is no way to change the name and the address as one unit.

</details>

<details>
<summary>3. After an update of the program the memory of the session store grows by 2 GB per day, though the number of visitors is the same. Where do you look first?</summary>

At the expiry. With $N=\lambda T$ and an unchanged rate, only the lifetime can have grown. Take a few random keys and ask for their `TTL`. If many answer -1, the new version writes sessions with a plain `SET`, or it creates a key with `HSET` and does not reach the `EXPIRE` that should follow.

</details>

<details>
<summary>4. The nightly report takes 3 minutes, and the lock lives for 5. Is that safe enough to do without the number that the receiver checks?</summary>

On most nights. But "3 minutes" is a normal night, and the lock is needed on the abnormal ones, when a disk is slow or the server was suspended for ten minutes and then continues at the same instruction. If the second report only overwrites the first with the same numbers, you can live with it. If it sends money or mail, you cannot, and a longer expiry only makes the accident rarer.

</details>
