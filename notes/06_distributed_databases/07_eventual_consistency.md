# Eventual Consistency

Alice puts *Database Basics* into her basket on the phone. On the laptop she puts in *SQL Practice* at almost the same moment. The phone talks to the server in Berlin, the laptop to the one in Lisbon, and both say "added" at once, without asking each other. That was the decision of the shop: a basket must always work, also when [the cable is broken](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/06_cap_theorem.md). Now Berlin and Lisbon have different baskets.

They tell each other what has changed, and what they promise is this: *if nobody changes anything any more, and the messages arrive, then after some time all copies are equal*. This is **eventual consistency**. It is a weak promise, since three things are left open. When? Equal to what? And what do people see until then? The note takes these questions in turn, with three copies in one small program whose messages are always late.

## How old is the answer?

Suppose that a change is confirmed as soon as one of three servers has it. The messages to the other two take 10 ms on average, some much less and some more. We use the usual model for such times, in which a message is still under way after $t$ milliseconds with probability $e^{-t/10}$. Somebody asks a random server. The answer is old if it is one of the two others and its message has not arrived yet:

$$
P(\text{old})=\frac23 e^{-t/10} .
$$

If the reader asks two servers and takes the newer answer, both must be ignorant. One of the three pairs consists of the two others, and both messages have to be late, so the chance is $\frac13 e^{-t/5}$. We compare the formulas with 200,000 simulated readers for each time:

<!-- run: python -->
```python
from math import exp
from random import Random

dice = Random(1)

def old(t, asked):
    """The share of the readers that find only servers which the message has not reached after t ms."""
    count = 0
    for _ in range(200_000):
        arrival = [0, dice.expovariate(1 / 10), dice.expovariate(1 / 10)]
        count += all(arrival[city] > t for city in dice.sample(range(3), asked))
    return count / 200_000

print("  ms   one server  formula   two servers  formula")
for t in (0, 5, 10, 20, 30, 40, 65):
    print(f"{t:4} {old(t, 1):11.2%} {2 / 3 * exp(-t / 10):9.2%} {old(t, 2):12.2%} {exp(-t / 5) / 3:9.2%}")
```
```text
  ms   one server  formula   two servers  formula
   0      66.57%    66.67%       33.33%    33.33%
   5      40.58%    40.44%       12.26%    12.26%
  10      24.55%    24.53%        4.55%     4.51%
  20       9.00%     9.02%        0.60%     0.61%
  30       3.36%     3.32%        0.08%     0.08%
  40       1.19%     1.22%        0.01%     0.01%
  65       0.11%     0.10%        0.00%     0.00%
```

![The share of old answers against the time since the change, on a logarithmic scale. Both lines fall steadily, the one for two servers twice as fast. The simulated points lie on the formulas](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/06_distributed_databases/07_eventual_consistency_old.svg)

So "eventually" can mean some hundredths of a second, and after 65 ms only one reader in a thousand sees the old basket. That is how it is on a good day. The formula has the average delay in it, and during a backlog or behind a broken cable this is minutes or hours. No limit is promised. Therefore a system of this kind needs a clock on the wall that shows how far behind the slowest copy is, as for the [replicas](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/01_intro_to_replication.md) of a primary.

## Equal to what?

The second question is the dangerous one. [`late_messages.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/06_distributed_databases/late_messages.py) plays the story of the two devices with three ways of merging. Book 30 is already in the basket. The phone adds book 10 in Berlin, and one millisecond later, before any message has arrived, the laptop adds book 20 in Lisbon. When all is quiet again, Alice removes book 10 on the phone, and just afterwards adds book 40 on the laptop:

```console
$ python -m late_messages baskets
the last writer wins
  Berlin  [20, 30]
  Lisbon  [20, 30]
  Oslo    [20, 30]
  then the phone removes 10 and the laptop adds 40
  Oslo    [20, 30, 40]
version vectors
  Berlin  [1, 0, 0] [10, 30]  and  [0, 1, 0] [20, 30]
  Lisbon  [1, 0, 0] [10, 30]  and  [0, 1, 0] [20, 30]
  Oslo    [1, 0, 0] [10, 30]  and  [0, 1, 0] [20, 30]
  then the phone removes 10 and the laptop adds 40
  Oslo    [2, 1, 0] [20, 30]  and  [1, 2, 0] [10, 20, 30, 40]
numbered additions
  Berlin  [10, 20, 30]
  Lisbon  [10, 20, 30]
  Oslo    [10, 20, 30]
  then the phone removes 10 and the laptop adds 40
  Oslo    [20, 30, 40]
```

In the first way, *the last writer wins*. Each change carries a time, and everybody keeps the latest. All three copies agree at once, on a basket without book 10. The promise of eventual consistency has been kept to the letter, and Alice's book is gone, although the shop had said "added". There is no error message anywhere. The rule is nevertheless [very common](https://cassandra.apache.org/doc/stable/cassandra/architecture/dynamo.html), because it is simple and always works. In Cassandra it applies to each column of a row, so two changes of *different* columns both survive. It is good enough where the later value really replaces the earlier one, such as an address, provided that the [clocks are right](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/03_multi_master_replication.md).

The real fault is that a time cannot say whether the second change *knew* the first. If Alice had seen book 10 and then written a basket without it, the later one should win. But she had not seen it.

The second way, **version vectors**, records exactly that. Beside each version stands a list with one number for each server, which counts the changes that this version has seen. The phone's basket has $[1,0,0]$, one change in Berlin, and the laptop's has $[0,1,0]$. Now two versions can be compared. If every number of $a$ is at least as large as the one of $b$, then $a$ has seen everything that $b$ has, and may replace it. If each is ahead somewhere, neither knew the other. They were made *at the same time*, whatever the clocks say:

```python
def knows(a, b):
    return all(x >= y for x, y in zip(a, b))

for a, b in (([2, 1, 0], [1, 1, 0]), ([1, 0, 0], [0, 1, 0])):
    print(a, b, "the first replaces the second" if knows(a, b) else "a conflict" if not knows(b, a) else "the other way")
```
```text
[2, 1, 0] [1, 1, 0] the first replaces the second
[1, 0, 0] [0, 1, 0] a conflict
```

![Berlin and Lisbon over time. The phone writes version 1,0,0 and the laptop 0,1,0, and the messages cross. Both cities then keep two baskets, until the next change has seen both and gets 2,1,0](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/06_distributed_databases/07_eventual_consistency_vectors.svg)

In the output all three cities keep *both* baskets. Nothing is lost, but the database only notices the conflict and does not solve it. That is the task of the program, which gets both versions the next time it reads. For a basket the obvious answer is to join them. Look at what that does in the second half of the story. The phone removes book 10, and the laptop, which has not heard of it, adds book 40. Again there are two versions, and in the second of them, and therefore in the joined basket, book 10 is back. This is not a fault of our small program. Amazon described the same for the shopping cart of its system Dynamo in [2007](https://www.allthingsdistributed.com/files/amazon-dynamo-sosp2007.pdf): an addition is never lost, but deleted items can resurface.

A joined set cannot tell "never had it" from "removed it". So the removal must be recorded as well. That is the third way. Each addition gets a number of its own, and a removal names the numbers that it removes. Both lists only grow, so joining them is always right, and Oslo ends with the books 20, 30 and 40, just what Alice meant. Had the laptop added book 10 once more, that addition would have had a new number and survived. The price is a list of removed numbers that has to be kept until every copy has seen them.

## Values that merge by themselves

Such data types, whose copies can always be merged without asking anybody, are called **CRDTs** (conflict-free replicated data types). The simplest is a counter. Three cities sell 1,000 copies of a book, one per millisecond, and each city wants to know the total. As in a real network, some messages arrive twice, here one in fifty, because the sender did not hear the confirmation and tried again:

```console
$ python -m late_messages counters
after 1,000 sales             Berlin  Lisbon    Oslo
the last number wins             455     455     455
each message says +1           1,017   1,014   1,016
one number per city            1,000   1,000   1,000
one number per city in Oslo: Berlin 331 Lisbon 320 Oslo 349
```

If each city sends its new total and the last one wins, more than half of the sales disappear: whenever two cities sell within the same few milliseconds, one total overwrites the other. If each city sends "+1", nothing gets lost, but the messages that come twice are counted twice, and the cities do not even agree.

The third way is right in all cities. Each keeps *one number per city*, and only Berlin ever raises Berlin's. A message contains all three numbers, and the receiver takes the larger one for each city. The total is the sum. This works because the maximum has three properties:

$$
\max(a,b)=\max(b,a),\qquad \max(a,\max(b,c))=\max(\max(a,b),c),\qquad \max(a,a)=a .
$$

The first two say that the sequence in which messages arrive does not matter, and the third that a message may come twice. Even a lost one does no harm, since the next contains its news as well. Joining sets has the same three properties, which is why the numbered basket worked. Adding does not have the third, and that was the fault of "+1". If a counter should also go down, one takes two of them, one for up and one for down, and subtracts.

But merging has a limit that no data type can overcome. Two cities can both sell the last copy, and the counters will merge perfectly to a stock of $-1$. A rule such as "never below zero" speaks about all copies together, and it has to be checked *before* the sale. It needs an agreement or a [stock that is divided beforehand](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/03_multi_master_replication.md).

## What people see until then

The third question is about single persons. Alice writes a review and reloads the page after 5 ms, and once more after 10 ms. It is bad if her review is missing. It is worse if it appears and then disappears again. We count both for 10,000 customers, under four rules for the server that answers:

```console
$ python -m late_messages sessions
                                              own change   went back   waited
                                                 missing     in time
any server                                        40.1%       11.3%   0.0 ms
writes anywhere, reads always from one server     40.1%        0.0%   0.0 ms
always the same server                             0.0%        0.0%   0.0 ms
any server, with the version                       0.0%        0.0%   5.4 ms
```

With a random server, 40% miss their own review, just as the formula above says for 5 ms. In 11% of the cases time runs backwards. If everybody always reads from one server, the second problem is gone, but not the first, because the review may have been written elsewhere. If the same server is used for writing too, both are gone, as long as that server lives. The last rule is the most flexible one. The customer carries along the version of what she has seen, and a server that has not got so far must wait. It costs her 5 ms on average for both pages together, and she may change the server at any time.

These promises have names, and there is a scale from strict to loose. Each line of the table promises less than the one above it, except for the two in the middle: neither of them contains the other, and *causal* contains both.

| Model | What it promises | What may still happen |
| --- | --- | --- |
| Linearizable | all servers behave like one, in real time | nothing strange |
| Causal | nobody sees an answer before the question it belongs to | two unrelated reviews appear in different order |
| Read your writes | you see your own changes | others see them later |
| Monotonic reads | you never go back in time | you are behind |
| Eventual | the copies become equal some day | everything above |

*Causal* is the strictest of them that still works when the cable is broken, as long as each customer stays with a server. It is made with the tool that we have already seen: a message carries a version vector, and a server that lacks something which the sender had seen keeps the message back until that has arrived. So Bob's answer never appears without Alice's question. In MongoDB a [causally consistent session](https://www.mongodb.com/docs/manual/core/causal-consistency-read-write-concerns/) does this for you, if you read and write with `majority`.

Most complaints about eventual consistency are really about the two rows in the middle. They cost little, and they are worth asking for by name.

## How the news travels

What if a message does not arrive at all, because the server was switched off? In systems like Cassandra several nets lie one below the other. The sender keeps the message as a [hint](https://cassandra.apache.org/doc/stable/cassandra/managing/operating/hints.html) and delivers it later, by default for failures of up to three hours. A reader who asks several servers and gets different answers [repairs](https://cassandra.apache.org/doc/stable/cassandra/managing/operating/read_repair.html) the old ones on the way. And from time to time the copies compare everything.

Comparing a million orders sounds expensive, but there is a neat way. Each copy divides its orders into 1,024 groups and calculates a hash for each group. Then it takes a hash of each two neighbors, and so on, until one single hash remains at the top after 10 steps, since $2^{10}=1{,}024$. This is a **Merkle tree**. If the two top hashes are equal, so are all the orders. If a single order differs, one goes down the tree and compares two hashes on each of the 10 levels. After $1+2\cdot10=21$ hashes the group is found, and only its 1,000 orders have to be sent instead of a million. Cassandra calls this [repair](https://cassandra.apache.org/doc/stable/cassandra/managing/operating/repair.html), and it must be run regularly, or deleted data can come back.

With many servers it would be a burden to tell all of them directly. In **gossip** each server that knows the news tells one other server per round, chosen at random. How many rounds does it take?

```python
from math import log, log2

def rounds(n):
    informed, count = {0}, 0
    while len(informed) < n:
        informed |= {dice.randrange(n) for _ in informed}
        count += 1
    return count

for n in (10, 100, 1000, 10_000):
    print(f"{n:6,} servers: {sum(rounds(n) for _ in range(100)) / 100:5.1f} rounds   log2 n + ln n = {log2(n) + log(n):5.1f}")
```
```text
    10 servers:   6.5 rounds   log2 n + ln n =   5.6
   100 servers:  12.5 rounds   log2 n + ln n =  11.2
 1,000 servers:  18.2 rounds   log2 n + ln n =  16.9
10,000 servers:  23.8 rounds   log2 n + ln n =  22.5
```

At first the number of those who know doubles in each round, which takes $\log_2 n$ rounds. At the end nearly everybody knows and talks, and the few who do not are missed by all $n$ callers with probability $(1-1/n)^n\approx 1/e$. So their number shrinks to about a third per round, which takes another $\ln n$. The formula is a little too low, but it grows in the right way: a thousand times as many servers need less than four times as many rounds, and nobody has to know who is alive. That is why it is used for such things as the list of the servers itself.

## Where it belongs

Choose eventual consistency where a late answer is harmless and a merged one makes sense: baskets, reviews, numbers of visitors, the search index, the copy of a page that is near the customer. In fact you have it already. Every cache, every asynchronous replica and every search engine beside a database is a copy that follows later, whether somebody has decided that or not.

Avoid it where a wrong decision cannot be taken back, such as selling the last copy, giving away a user name or paying. The two can live side by side in one shop, and usually do: the basket is merged, and the purchase asks the primary.

For each kind of data that you copy, write down the answers to the three questions from the beginning. How late may it be, and who is told when it is later? What happens if two people change it at the same time? And what must a customer see of her own changes? If the answer to the second is "that never happens", it will be the last writer who wins, and nobody will notice what has been lost.

## Questions

<details>
<summary>1. Compare the vectors [3, 1, 0] and [2, 1, 4]. Which one wins? What vector does the version get that Oslo writes after it has seen both?</summary>

Neither wins. The first has seen a third change in Berlin that the second does not know, and the second has seen four in Oslo that are unknown to the first. It is a conflict, and both are kept. Oslo takes the larger number in each place, which gives [3, 1, 4], and counts its own change: [3, 1, 5]. This vector is at least as large as both, so it replaces them everywhere.

</details>

<details>
<summary>2. The delay is 10 ms on average, as in the text. How long must one wait until at most one reader of a single server in 10,000 gets an old answer? How long, if two servers are asked?</summary>

From $\frac23 e^{-t/10}=0.0001$ follows

```math
t=10\ln\frac{2}{0.0003}=88\ \text{ms} .
```

For two servers the same calculation with $\frac13 e^{-t/5}$ gives 41 ms. Waiting longer helps in both cases, but no time makes the chance zero.

</details>

<details>
<summary>3. A shop wants to show how many visitors look at a book. Somebody proposes the counter with one number per city. There are 200 servers. Is that sensible, and what about a counter that is reset every night?</summary>

It works, with 200 numbers per book, which is a lot if there are a million books. One number per region may be enough, if the servers of a region share a database. Setting it to zero is the difficult part. If Berlin resets its number, the others still have the larger one, and the maximum brings it back. It is better to start a new counter for each day, with the date in the key, and to throw away the old ones later.

</details>

<details>
<summary>4. Alice deletes her account in Berlin. Lisbon was switched off for two days, comes back, and compares its data with Berlin. What can happen, and how is it prevented?</summary>

Lisbon has a row that Berlin does not have. This looks exactly like a new row that Berlin has missed, so the account is copied back. The deletion must therefore be stored as an entry of its own, a tombstone, that says "removed" and wins against the old row. It may only be thrown away when it is certain that all copies have seen it. So a server that was away for longer than the tombstones are kept must not simply return. It has to be filled anew.

</details>
