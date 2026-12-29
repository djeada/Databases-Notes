# The CAP Theorem

One copy of *SQL Practice* is left. The bookshop keeps its stock on three servers, in Berlin, Lisbon and Oslo, each with a full copy of the data. Then somebody digs through a cable, and Berlin is cut off. All three servers are healthy and all customers can reach the server in their own city, but Berlin no longer hears from the others.

Alice in Berlin wants the book. Bob in Lisbon wants it as well. Should Berlin sell it? If it does, perhaps both will get a "thank you" for the same copy. If it does not, a healthy server sends a paying customer away. There is no third possibility, and this is what the CAP theorem says. We first let it happen, and then see why no program, however clever, can escape.

## The last copy

The program [`cable.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/06_distributed_databases/cable.py) starts three MongoDB servers as one *replica set*. Each has a network of its own, connected to the others by a virtual cable that we can really pull out. One server is the **primary** and accepts the writes. In our set this is Berlin whenever possible, Lisbon takes over if Berlin is gone, and Oslo only keeps a copy. The function `buy(customer, book, w)` sells a copy if there is one, and `w` says how many servers must confirm it. `stock(book, level)` reads the book, and `level` says how sure the answer has to be.

We pull the cable. Within the next seconds Alice buys the last copy of book 20, and her purchase needs to be confirmed by one server. Then Carol buys book 10, and hers needs a majority:

<!-- run: python -->
```console
$ python -m cable start
$ python -m cable cut berlin
$ python -m cable berlin "buy('Alice', 20, 1); stock(20, 'local'); stock(20, 'majority'); stock(20, 'linearizable'); buy('Carol', 10, 'majority')"
Alice buys 20: thank you
local: stock 0, sold to Alice
majority: stock 1, sold to nobody
linearizable: no answer (operation exceeded time limit)
Carol buys 10: no success (waiting for replication timed out)
```

Alice has her "thank you". Berlin still believes that it is the primary, and it was asked to be content with itself. The three ways of reading show how much it knows. `local` is what this server has. `majority` is what it knows to be on more than half of the servers, and that does not include Alice's purchase. `linearizable` wants to be sure that nothing newer exists anywhere, for which Berlin has to ask the others, and nobody answers. Carol does not hear "thank you", because one of three is no majority.

After [10 seconds](https://www.mongodb.com/docs/manual/replication/) without a sign from Berlin the other two elect a new primary, since they are two of three. Berlin counts as well, finds only itself, and steps down:

```console
$ python -m cable wait lisbon PRIMARY
$ python -m cable wait berlin SECONDARY
$ python -m cable lisbon "stock(20, 'majority'); buy('Bob', 20, 'majority'); stock(20, 'majority')"
majority: stock 1, sold to nobody
Bob buys 20: thank you
majority: stock 0, sold to Bob
$ python -m cable berlin "stock(20, 'local'); buy('Carol', 10, 1)"
local: stock 0, sold to Alice
Carol buys 10: no success (not primary)
```

There are two truths now. In Lisbon the book belongs to Bob, and in Berlin to Alice. Berlin sells nothing any more, but it still answers questions, and its answer is wrong. We repair the cable:

```console
$ python -m cable mend berlin
$ python -m cable wait berlin PRIMARY
$ for city in berlin lisbon oslo; do python -m cable $city "stock(20, 'local')"; done
local: stock 0, sold to Bob
local: stock 0, sold to Bob
local: stock 0, sold to Bob
$ python -m cable undone berlin
{'_id': 10, 'title': 'Database Basics', 'stock': 4, 'buyers': ['Carol']}
{'_id': 20, 'title': 'SQL Practice', 'stock': 0, 'buyers': ['Alice']}
$ python -m cable stop
```

![Two lanes over time. Berlin sells the book to Alice after the cut and gives up its role after 10 seconds. Lisbon and Oslo elect a new primary and sell the same book to Bob. After the repair Alice's purchase is undone](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/06_distributed_databases/06_cap_theorem_cut.svg)

All three agree, and the book is Bob's. Alice's purchase has been [rolled back](https://www.mongodb.com/docs/manual/core/replica-set-rollbacks/), and so has what was left of Carol's. Both are in a file on the server in Berlin, which hopefully somebody reads, and Alice is waiting for her parcel.

Nobody has made a mistake here. With `w: 1` the shop had said that a purchase counts when one server knows it. The default in MongoDB is [`majority`](https://www.mongodb.com/docs/manual/reference/write-concern/), and with that Alice would have been told that there is a problem, like Carol. Note also that Carol's "no success" was not a promise. Berlin had written her purchase down. If the cable had been repaired after two seconds, it would have reached the others and counted.

## What the three letters mean

The words of the theorem are everyday words with a special meaning, and most confusion comes from there.

**C**, consistency, means that the servers together behave like a single one. Once a purchase is confirmed, everybody who asks afterwards sees it, on whichever server. The exact word is *linearizable*. It has nothing to do with the C in [ACID](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/03_consistency.md), which is about rules such as "the stock is never negative".

**A**, availability, means that every request to a server that is running [receives a response](https://groups.csail.mit.edu/tds/papers/Gilbert/Brewer2.pdf). "I cannot tell you at the moment" does not count, and neither does silence. This is much stricter than the availability in a contract. A shop that refuses all customers in Berlin for a minute per year is not available in the sense of CAP, though 99.9998% would please any manager. On the other hand, the theorem does not say how quickly the answer must come.

**P**, partition tolerance, means that this has to hold even when messages between the servers get lost. This is not a feature that one can order or leave out. Cables break, and to a server, a colleague that is slow for a minute looks exactly the same.

So the theorem says: *if the servers can no longer talk to each other, then they cannot both answer everybody and behave like one.*

## Why there is no way out

Put yourself in the place of the server in Berlin. The line is dead, your list says that there is one copy, and Alice asks whether it is still there. There are two possible worlds.

In the first, nobody has bought anything in Lisbon. The right answer is "yes, one copy". In the second, Bob bought it a moment ago and has got his "thank you". The right answer is "no".

You have to answer, and there is nothing that could tell you in which world you live, because the only difference is a message that has not arrived. If you say "yes", you are wrong in the second world. If you say "no", you are wrong in the first. If you say "I don't know", you are not available. That is the whole proof, and it does not depend on your program, your disk or your processor.

Could you wait a little? You could, but the cable is broken for an hour, and after any waiting time you stand where you stood before. Could you ask a cleverer question? There is nobody to ask. The only way out is to prevent the second world, by a rule that Lisbon may sell nothing without Berlin. But then Lisbon is not available, and we have moved the problem.

## Not two out of three

The theorem is often drawn as a triangle with the advice to choose two of the corners. Eric Brewer, who came up with it, later called this ["always misleading"](https://www.infoq.com/articles/cap-twelve-years-later-how-the-rules-have-changed/). As long as the cable works, you can have both C and A. The choice only exists while it is broken, and it does not have to be made once for a whole database. "CA" is not a third kind of system either. A single server has no other server to lose contact with, so the theorem says nothing about it, and if it dies nobody gets an answer.

We have just seen that the same three servers give both kinds of answers. `w: 1` and `local` answer as long as they can, and `majority` and `linearizable` are silent rather than wrong. It is like that in many products, so the question "is it CP or AP?" has no answer for them. etcd reads in the strict way by default, and a client may ask for a [`serializable`](https://etcd.io/docs/v3.6/learning/api_guarantees/) read, which a single server answers and which may be stale. In Cassandra every statement has a [consistency level](https://cassandra.apache.org/doc/stable/cassandra/architecture/dynamo.html) from `ONE` to `ALL`. In DynamoDB a read is [eventually consistent](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/HowItWorks.ReadConsistency.html) unless one asks for more, and it then costs twice as much.

So decide for each request, and ask what a mistake costs.

| Request | During a cut | Because |
| --- | --- | --- |
| Show the page of a book | answer, even if it is old | an old price is better than no page |
| Put a book into the basket | accept, and merge later | nothing is sold yet |
| Sell one of 5,000 copies | accept | it can hardly go wrong |
| Sell the last copy | refuse, or accept and apologize | one of the two customers will be disappointed |
| Take a user name | refuse | two people with one name cannot be repaired |

There is also a trick for the difficult lines. [Divide the stock](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/03_multi_master_replication.md) *before* the cable breaks: of eight copies Berlin may sell five and Lisbon three, without asking anybody. Both can go on during a cut, and nothing is sold twice. It costs a sale only when one city has run out and the other has some left. That is not a way around the theorem. The cities have agreed in advance on something that they would otherwise have to agree on now.

## How many must confirm?

`majority` is only one possible number. Let there be $N$ copies. A write counts when $W$ of them have confirmed it, and a reader asks $R$ of them and takes the newest answer. When is it certain that the reader sees the write? If both groups share at least one server. They have $W+R$ members together, and if that is more than the $N$ servers that exist, somebody must be in both:

$$
R+W>N .
$$

If not, the reader may be unlucky. The $W$ servers know the news and $N-W$ do not. Of all groups of $R$ servers, those that miss it consist only of the ignorant ones, so

$$
P(\text{miss})=\binom{N-W}{R}\bigg/\binom{N}{R} .
$$

For five servers, a program can also simply try all groups:

```python
from itertools import combinations

def miss(n, w, r):
    informed = set(range(w))
    groups = list(combinations(range(n), r))
    return sum(informed.isdisjoint(group) for group in groups) / len(groups)

print("      " + "".join(f"{f'R={r}':>7}" for r in range(1, 6)))
for w in range(1, 6):
    print(f"W={w}   " + "".join(f"{miss(5, w, r):7.2f}" for r in range(1, 6)))
```
```text
          R=1    R=2    R=3    R=4    R=5
W=1      0.80   0.60   0.40   0.20   0.00
W=2      0.60   0.30   0.10   0.00   0.00
W=3      0.40   0.10   0.00   0.00   0.00
W=4      0.20   0.00   0.00   0.00   0.00
W=5      0.00   0.00   0.00   0.00   0.00
```

![A grid for five servers with the chance of an old answer for each W and R. The cells with R+W>5 are 0. The edges say how many servers may be missing for writing and for reading](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/06_distributed_databases/06_cap_theorem_quorum.svg)

The zeros are not free. With $W=5$ and $R=1$ reading is quick, but one missing server stops all writing. With $W=R=3$ two servers may be missing for both, which is the majority again. It is the only choice for which reading and writing survive the same number of failures. And $W=R=1$ always answers, with an old answer in up to 80% of the cases. "Up to", because the write goes to the others too, and after a moment they know it as well.

This is the CAP theorem in numbers. The side of a cut that has fewer than $W$ servers cannot write, and if it has fewer than $R$, it cannot read. At most one side can have more than half. With an even number it may be that no side does, which is why one takes [three or five servers](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/03_multi_master_replication.md).

Overlapping groups are still not quite the same as one server. Suppose that a new price is just being written. It has reached one of three servers, and the second confirmation is on its way:

```python
version = {"Berlin": 2, "Lisbon": 1, "Oslo": 1}

def read(*cities):
    return max(version[city] for city in cities)

print("Alice asks Berlin and Lisbon and sees version", read("Berlin", "Lisbon"))
print("Bob asks Lisbon and Oslo after her and sees version", read("Lisbon", "Oslo"))
```
```text
Alice asks Berlin and Lisbon and sees version 2
Bob asks Lisbon and Oslo after her and sees version 1
```

Alice sees the new price, and Bob, who asks later, sees the old one. A single server would never do that, though $R+W=4>3$ holds. To prevent it, Alice's read must make sure that the newer version is on two servers before it answers. So a read that behaves like one server costs a second round of messages, or it goes through a primary that checks that it still is one, as `linearizable` did.

## The rest of the year

Most of the time no cable is broken. But the strict answers have their price then as well. If a write must be confirmed by a majority, it takes as long as the way to the nearest servers that make up the majority. For Berlin the nearest one is Oslo, 840 km away, so light in a glass fiber needs at least 8 ms for both ways. With servers on three continents every purchase would wait for an ocean. From Frankfurt to Sydney and back it is at least [165 ms](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/04_synchronous_vs_asynchronous_replication.md).

Daniel Abadi has put this into the word [PACELC](https://www.cs.umd.edu/~abadi/papers/abadi-pacelc.pdf): if there is a Partition, choose between Availability and Consistency, Else choose between Latency and Consistency. The second half decides on every day of the year, and for most shops it matters more than the first. Read the page of a book from the nearest copy, and let only the purchase ask the others.

What happens to all those who have chosen the quick answer? Their copies differ for a while, and have to find together again. How they do this, and what can get lost, is the subject of the note on [eventual consistency](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/07_eventual_consistency.md).

## Questions

<details>
<summary>1. The cable breaks so that all three servers are alone. What can customers still do, with <code>w: 1</code> and with <code>majority</code>?</summary>

Nobody has a majority, so there will be no primary after about ten seconds. Until then Berlin accepts writes with `w: 1`, which may be lost. Afterwards no server accepts any writes at all, whatever `w` says. Reading with `local` still works everywhere. The setting `w` can only make a server more careful, it cannot make it a primary.

</details>

<details>
<summary>2. A cluster has five copies with W=2 and R=3. A colleague sees that the sum is five and says that this is enough. How often will a reader get an old answer at worst?</summary>

The sum must be *more* than five. Of the 10 groups of three servers there is exactly one that consists of the three ignorant ones, so

```math
\binom{3}{3}\bigg/\binom{5}{3}=\frac{1}{10} .
```

With W=3 or R=4 it would be 0.

</details>

<details>
<summary>3. "We use a good data center with double cables. We do not have partitions, so we can have C and A." What do you answer?</summary>

A partition does not need a broken cable. A wrong firewall rule, an overloaded switch, or a server that stops for thirty seconds has the same effect: messages do not arrive in time. Two cables make it rarer, which is worth money. But the program must do something when it happens, and if nobody has decided what, it will be discovered on that day.

</details>

<details>
<summary>4. For Alice the shop has now chosen <code>majority</code>. She gets "no success", tries again after a minute, and then has the book twice. How could that happen?</summary>

"No success" meant only that the majority had not confirmed it in time. The first purchase was already written in Berlin. If the cable was repaired before a new primary was elected, it reached the others and counted, and so did the second. The remedy is the same as for every lost answer: a [number for the purchase](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/01_distributed_database_systems.md) that is created once and sent with each attempt.

</details>
