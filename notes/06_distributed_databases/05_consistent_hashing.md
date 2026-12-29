# Consistent Hashing

The bookshop keeps the baskets of its visitors in the memory of four cache servers. To find the right server, the program calculates a [hash](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/10_specialized_index_structures.md) of the key, which is a number that looks random but is always the same for the same key, and takes the remainder:

```
server = hash("basket:17") % 4
```

There is no list of baskets to look into, and every program finds every basket. Before Christmas the shop buys a fifth server, and somebody changes the 4 into a 5. A minute later the main database is on its knees. The caches are running, they are full, and hardly any basket is found.

## Four baskets out of five

The program [`ring.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/06_distributed_databases/ring.py) has 100,000 baskets. It counts how many of them have another server afterwards, for several ways of choosing the server:

<!-- run: python -->
```console
$ python -m ring
method          baskets on each of four servers     moved to make room for a fifth
remainder       25,068  25,317  24,833  24,782               80,051
ring, 1 point   16,252  22,659     306  60,783               37,091
ring, 100       27,002  26,009  22,448  24,541               19,849
highest score   24,981  25,203  24,908  24,908               20,108
1,024 slots     25,068  25,317  24,833  24,782               20,293
```

We begin with the first line. The four servers are filled evenly, and 80,051 baskets move, although 20,000 would fill the new one. The reason is simple arithmetic. A basket with the hash $h$ stays where it is if $h$ leaves the same remainder $r$ when divided by 4 and by 5. The remainders repeat after 20 numbers, and among the numbers 0 to 19 this is true only for 0, 1, 2 and 3. So 4 of 20 stay, and 80% move.

In general, with $n$ servers before and $m$ after the change, the remainders repeat after the least common multiple of the two, and the numbers that stay are the first $\min(n,m)$ in each round:

$$
\text{share that stays}=\frac{\min(n,m)}{\mathrm{lcm}(n,m)} .
$$

From 4 to 5 that is $4/20$, and from 10 to 11 it is $10/110$, so 91% move. When one of four servers dies, $3/12$ stay. The only gentle step is doubling: from 4 to 8, half of them stay.

For a cache, a basket on the wrong server is a miss, and each miss is a question to the database. Suppose that the caches normally answer 95% of all requests. Right after the change only the 20% that have stayed can be found, so $0.95\cdot0.2=0.19$ of the requests are answered and the database gets 81% instead of 5%. That is 16 times its usual work, all at once, and just at the moment when the shop was too busy anyway.

At best, the new server would take its fifth from the others, and no basket would move between the old servers. If $k$ servers join $n$ others, the share that has to move is

$$
\frac{k}{n+k},
$$

because this is what the new ones should have in the end. For one in five it is 20%. The other lines of the table come close to that.

## A circle

The remainder depends on the *number* of servers, and that is what changes. **Consistent hashing** asks for something else. Imagine all possible hash values on a circle, so that after the largest comes 0 again. The servers get a place on it too, namely the hash of their names. A basket belongs to the first server that you meet when you walk clockwise from the place of the basket.

![Left: a circle with four servers and a few baskets, each basket colored like the next server clockwise. Right: a fifth server has joined and has taken only the baskets on the arc in front of it](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/06_distributed_databases/05_consistent_hashing_circle.svg)

On the right the fifth server has joined. It takes over the arc in front of it, up to the previous server, and everything else stays. The baskets that move all go to the new server, and none moves between two old ones. When a server leaves, its arc falls to the next one clockwise. (The places are the real hash values of the names. It is an accident that `cache3` and `cache4` lie side by side, but not a rare one, and we shall have to do something about it.)

In a program the circle is a sorted list, and "walking clockwise" is a binary search in it:

```python
from bisect import bisect_left
from hashlib import sha256

def place(text):
    return int.from_bytes(sha256(text.encode()).digest()[:8], "big")

def make_ring(servers, points):
    return sorted((place(f"{server}/{n}"), server) for server in servers for n in range(points))

def owner(ring, key):
    after = bisect_left(ring, (place(key),))
    return ring[after % len(ring)][1]      # after the last point comes the first one again

four = make_ring(["cache1", "cache2", "cache3", "cache4"], points=1)
five = make_ring(["cache1", "cache2", "cache3", "cache4", "cache5"], points=1)
for customer in range(1, 6):
    print(customer, owner(four, f"basket:{customer}"), owner(five, f"basket:{customer}"))
```
```text
1 cache4 cache4
2 cache4 cache5
3 cache2 cache2
4 cache4 cache5
5 cache4 cache5
```

SHA-256 is not needed for secrecy here. It is just a function that mixes well and gives the same answer on every computer. The hash function built into Python would not do:

<!-- run: python varies: number -->
```console
$ for run in 1 2 3 4 5 6; do python -c "print(hash('basket:17') % 4, end=' ')"; done
2 3 3 1 3 2
```

Python [changes it with every start](https://docs.python.org/3/reference/datamodel.html#object.__hash__), so that attackers cannot prepare keys that all collide. Two programs of the same shop would look for the same basket on different servers.

## One point is not enough

The second line of the table, "ring, 1 point", is a disappointment. `cache4` has 60,783 baskets and `cache3` has 306. The four places are random, and random points do not divide a circle evenly. On average the largest of $n$ arcs has the length

$$
\frac{1}{n}\left(1+\frac12+\frac13+\dots+\frac1n\right),
$$

and for $n=4$ this is $2.083/4=0.52$. So one server typically has to carry half of the work.

The remedy is to give each server many places, called **virtual nodes** or tokens. That is the parameter `points` in the program. A server then owns many small arcs, and their sum varies less than a single one. How much less can be calculated. If the circle is cut at $nv$ random points, $v$ for each server, the share of a server has the average $1/n$ and the variance

$$
\frac{1}{n}\left(1-\frac1n\right)\frac{1}{nv+1} .
$$

(This is the variance of a [beta distribution](https://en.wikipedia.org/wiki/Beta_distribution) with the parameters $v$ and $nv-v$.) The square root, divided by the average, is the relative spread:

$$
\text{spread}=\sqrt{\frac{n-1}{nv+1}}\approx\frac{1}{\sqrt v}\quad\text{for large }n .
$$

For four servers with 100 points each it is $\sqrt{3/401}=0.086$ or 8.6%. The program makes 2,000 random rings for each number of points and compares:

<!-- run: python -->
```console
$ python -m ring points
points per   spread of the shares    largest    share that a fifth server takes
server       formula   simulated      share       average    smallest    largest
     1        77.5%       77.6%      52.0%         20.2%        0.0%      85.7%
     3        48.0%       47.5%      40.5%         19.9%        0.9%      60.6%
    10        27.1%       26.8%      33.5%         20.1%        6.6%      42.4%
    30        15.7%       15.6%      29.8%         19.9%        9.2%      33.0%
   100         8.6%        8.6%      27.6%         20.1%       14.4%      25.9%
   300         5.0%        5.1%      26.5%         20.0%       16.6%      23.3%
 1,000         2.7%        2.7%      25.8%         20.0%       18.2%      22.1%
```

![Spread of the shares against the number of points per server on logarithmic scales, with the simulated values on the line of the formula, and beside it how the circle is divided among four servers with one point, ten, a hundred and a thousand points each](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/06_distributed_databases/05_consistent_hashing_points.svg)

The formula and the simulation agree. The columns on the right show the arrival of a fifth server. It takes 20% on average with any number of points, but with one point it may be nothing at all or 86%. With 100 points it is between 14 and 26%.

The square root is unfriendly: a tenth of the spread costs a hundred times as many points. A ring of 5 servers with 1,000 points has 5,000 entries, which is nothing for a program. With 1,000 servers it would be a million, and every program has to know all of them. In practice one takes around a hundred, or chooses the places instead of leaving them to chance. The cache client in nginx follows a scheme with [160 points](https://nginx.org/en/docs/http/ngx_http_upstream_module.html#hash) per server. Cassandra uses [16 tokens](https://cassandra.apache.org/doc/stable/cassandra/managing/configuration/cass_yaml_file.html#num_tokens) and has a procedure that looks for good places.

Points have a second use. A server with twice the memory gets twice as many of them, and with them twice the baskets.

## When a server dies

Here the points matter even more. The second cache server breaks down:

```console
$ python -m ring failure
points     baskets on         1       2       3       4
     1     before     16,252  22,659     306  60,783
     1     after      38,911       0     306  60,783
   100     before     27,002  26,009  22,448  24,541
   100     after      36,381       0  28,227  35,392
```

With one point per server, everything that belonged to server 2 falls on server 1, its neighbor, and the others notice nothing. A server that suddenly has more than twice its usual work may well be the next to die, and then its neighbor gets the work of three. With 100 points, the small arcs of the dead server have different neighbors, and the survivors share the load.

Databases that keep several copies go on walking around the circle. The second copy lies on the next server clockwise, the third on the one after it. They must skip further points of a server that they have already met, or two copies would lie on the same machine. This is how [Dynamo](https://www.allthingsdistributed.com/files/amazon-dynamo-sosp2007.pdf) did it, the store behind Amazon's shopping basket, and Cassandra has taken it over. But many points have a price here. The more neighbors a server has, the more pairs of servers there are whose simultaneous failure [hurts some part of the circle](https://cassandra.apache.org/doc/stable/cassandra/architecture/dynamo.html).

## Two simpler ways

The ring is the best known answer, but there are others. The last two lines of the first table belong to them.

**Highest score**, also called rendezvous hashing, needs no ring. For each key every server gets a score, `hash(key + server)`, and the highest one wins:

```python
def winner(servers, key):
    return max(servers, key=lambda server: place(f"{key} on {server}"))

print([winner(["cache1", "cache2", "cache3", "cache4"], f"basket:{n}") for n in range(1, 6)])
```
```text
['cache3', 'cache1', 'cache2', 'cache2', 'cache3']
```

A new server wins exactly those keys for which its score is the highest of all, and that is one key in five. The shares are as even as for the remainder, without any virtual nodes. The price is one hash per server for each lookup. That is fine for ten servers, and too much for a thousand.

**Slots** put a table in between. The remainder is taken with a large fixed number, for example 1,024, which never changes, and a small table says which server has which slot. When a server joins, somebody moves a fifth of the slots and changes the table. Redis Cluster works in this way with [16,384 slots](https://redis.io/docs/latest/operate/oss_and_stack/reference/cluster-spec/#key-distribution-model). The table must be stored somewhere and all must agree on it, but in return you decide what moves and when, slot by slot. For data that is expensive to move that is a great advantage, and we shall use it for [sharding](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/03_sharding.md).

## What the ring does not do

It tells you where a key belongs, and nothing more. When a fifth server joins a database instead of a cache, the rows have to be copied to it while customers keep changing them, and during that time both the old and the new place must be asked. A cache can simply forget and fill up again.

All programs must have the same list of servers. If one of them has not yet heard of the fifth, it looks for a fifth of the baskets in the wrong place, and writes new ones there. For a cache that means some misses and, worse, old entries that nobody deletes any more. For a database it means lost writes. So the list itself needs a home that everybody trusts.

And no hash can divide a single key. If half of the visitors look at the same new book, half of the requests go to one server, no matter how many there are. Such a key needs copies on several servers, for example under the names `book:20/1` to `book:20/8`, of which each program chooses one at random.

## Questions

<details>
<summary>1. A shop has 8 cache servers with the remainder rule and must take one out of service. Which share of the keys moves, and which share would move with a ring? What does that mean for the database, if the caches normally answer 90% of the requests?</summary>

The remainders of 8 and 7 repeat after 56 numbers, and 7 of them stay, so 87.5% move. With a ring only the keys of the missing server move, which is 12.5%. The database normally gets 10% of the requests. With the remainder rule the caches still answer $0.9\cdot0.125=0.11$, and the database gets 89%. With the ring they answer $0.9\cdot0.875=0.79$, and the database gets 21%, about twice as much as usual.

</details>

<details>
<summary>2. You want to be fairly sure that none of 10 servers has more than 20% above the average. How many points per server do you need, roughly?</summary>

The largest of ten values lies about 1.5 times the spread above the average, and in bad cases 2.5 to 3 times. If 3 times the spread should be at most 20%, the spread must be at most 6.7%. From $1/\sqrt v=0.067$ follows $v\approx225$, and with the exact formula $v\approx200$. The spread of the arcs is then under control. The requests may still be uneven, if some keys are more popular than others.

</details>

<details>
<summary>3. One of five cache servers is restarted and comes back with an empty memory. Which baskets are lost with the remainder rule, and would a ring have saved them?</summary>

A restart changes nothing about the places. Every key still belongs to the same server, so exactly the baskets of that server are gone, one fifth of all. With a ring it would be the same. Placement and safekeeping are two different things, and only a second copy helps against the loss of a server.

</details>

<details>
<summary>4. With highest scores, server 3 dies. Which keys move, and where do they go?</summary>

Only the keys for which server 3 had the highest score. Each of them goes to the server with its second highest score. That differs from key to key, so the load spreads evenly over all survivors, without any virtual nodes. For the same reason the servers with the second and third highest scores are good places for further copies.

</details>
