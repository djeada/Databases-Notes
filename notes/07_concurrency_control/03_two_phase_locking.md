# Two-Phase Locking

The bookshop owns ten copies of *SQL Practice*, five in the storeroom and five on the shelf. Alice carries three of them from the storeroom to the shelf, and at the same time Bob counts them.

<!-- run: postgres -->
```sql
CREATE TABLE places (place TEXT PRIMARY KEY, copies INTEGER NOT NULL);
INSERT INTO places VALUES ('storeroom', 5), ('shelf', 5);
```

```text
B> SELECT copies FROM places WHERE place = 'storeroom' FOR SHARE;
 copies
--------
      5
(1 row)
A> UPDATE places SET copies = copies - 3 WHERE place = 'storeroom';
UPDATE 1
A> UPDATE places SET copies = copies + 3 WHERE place = 'shelf';
UPDATE 1
B> SELECT copies FROM places WHERE place = 'shelf' FOR SHARE;
 copies
--------
      8
(1 row)
```

Bob writes down $5+8=13$. There have never been more than ten. And nobody was careless with locks: each of the four statements has locked the row that it touched, Alice's for writing and Bob's for reading.

So it is not enough to lock everything. It also matters when a lock is given back. There is a simple rule for this, and one can prove that it is enough.

## The rule

Without `BEGIN` every statement is a transaction of its own and returns its lock at the end. Bob has let go of the storeroom before he reached for the shelf, and in between Alice could carry her books past him. **Two-phase locking** forbids exactly this:

> A transaction that has given back one lock may not take another.

Its life then has two phases. In the first it collects locks, in the second it returns them. The moment at which it gets its last lock is called the **lock point**. At this moment it holds everything that it needs, and nobody can change any of it.

With `BEGIN` and `COMMIT` around the statements, the database follows the rule, because it keeps all row locks until the end. Now Alice wants to carry the last two copies:

```text
A> BEGIN;
BEGIN
B> BEGIN;
BEGIN
B> SELECT copies FROM places WHERE place = 'storeroom' FOR SHARE;
 copies
--------
      2
(1 row)
A> UPDATE places SET copies = copies - 2 WHERE place = 'storeroom';
(A waits)
B> SELECT copies FROM places WHERE place = 'shelf' FOR SHARE;
 copies
--------
      8
(1 row)
B> COMMIT;
COMMIT
(A goes on)
UPDATE 1
A> UPDATE places SET copies = copies + 2 WHERE place = 'shelf';
UPDATE 1
A> COMMIT;
COMMIT
```

This time Bob counts $2+8=10$, and Alice has to wait until he is done.

## Why it is enough

It seems surprising that a rule about each single transaction should make any mixture of them come out right. The proof fits into a few lines.

Two steps are in **conflict** if they belong to different transactions, touch the same row, and at least one of them writes. Then their order matters. If Alice's step came first, draw an arrow from Alice to Bob: in this row she was before him. In the failed count there was one arrow from Bob to Alice, because he read the storeroom before she changed it, and one from Alice to Bob, because he read the shelf after her. He was before her and after her. No order of the two explains that. If on the other hand the arrows form no circle, the transactions can be put in a row so that all arrows point forward. Then the result is the same as if they had run one after the other in this row.

Now let everybody follow the rule, and look at an arrow from Alice to Bob. She had a lock on the row, and he got his only after she had given hers back. She gives locks back only after her lock point, and he gets every lock before his own or at it. If $t_A$ and $t_B$ are the two lock points, then $t_A<t_B$. So all arrows lead from an earlier lock point to a later one, and a circle would demand

$$
t_A<t_B<\dots<t_A ,
$$

which is impossible. The transactions behave as if each had run in a single instant, at its lock point.

## Fifteen ways to mix

How much does the rule forbid? Alice's work has four steps, since each `UPDATE` reads a number and writes a new one. Bob's has two. The six steps can be mixed in $\binom{6}{2}=15$ ways. The program [`schedules.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/07_concurrency_control/schedules.py) goes through all of them. It asks whether the mix is correct, which means that its arrows form no circle, and whether it can run without anybody waiting for a lock.

<!-- run: python -->
```console
$ python -m schedules
                  mixes  correct   permitted: a lock per step   two phases
move, count          15       10                           15            4
move, move           70       12                           70            2
move, move back      70        2                           70            2
```

Five of the fifteen mixes make Bob count wrong, and if every step locks for itself, all fifteen can happen. Under the two-phase rule four can happen, and all of them are correct. But so were six others. In these somebody has to wait although nothing bad would have come of it, because the lock cannot know what the others will do next. That is the price of the rule, and it becomes higher the more the transactions have to do with each other. Two moves can be mixed in 70 ways, of which 12 are correct, and the rule lets through only the two in which one waits for the end of the other.

![The fifteen mixes as strips of six colored steps: five with a wrong count of 7 or 13, six that are correct but stopped by a lock, and four that the two-phase rule lets through](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/07_concurrency_control/03_two_phase_locking_mixes.svg)

## Until the commit

The rule would allow Alice to return her locks once she has the last one, before she commits. That is dangerous. Suppose that Bob then reads the new numbers and prints his list, and after that Alice's transaction fails and is rolled back. Bob has counted books that were never moved. His transaction would have to be undone too, and that of everybody who has read something from him.

So databases keep the exclusive locks until the transaction has ended. This is called **strict** two-phase locking. If the shared locks are kept as well, it is **rigorous**. The second phase then shrinks to a single moment, and that is why you never see it: the locks go with `COMMIT` or `ROLLBACK`.

There is also a stronger first phase. A **conservative** transaction takes all its locks at once before it does anything. It cannot take part in a deadlock, because it never waits while it holds something. The ordinary rule does not protect from deadlocks at all. Two transactions that both collect locks, each in its own order, obey it perfectly and can still [block each other](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/02_deadlocks.md). Most programs do not know at the beginning what they will need. But if yours does, one `SELECT ... FOR UPDATE` with an `ORDER BY` over all the rows at the start of the transaction comes close.

![Number of locks held over time: a lock per step goes up and down, the two-phase rule rises to the lock point and then falls, the strict form falls at the commit, the conservative form starts with all locks](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/07_concurrency_control/03_two_phase_locking_phases.svg)

## What real databases do

In the examples Bob had to ask for his locks with `FOR SHARE`. An ordinary `SELECT` in PostgreSQL and MySQL takes no row locks and so takes no part in two-phase locking. Only what writes follows the strict form, and what reads gets a [snapshot](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/04_isolation.md) of the past.

MySQL comes closest to the textbook at the level SERIALIZABLE. There every `SELECT` inside a transaction [takes shared locks](https://dev.mysql.com/doc/refman/9.7/en/innodb-transaction-isolation-levels.html) and keeps them:

<!-- run: mysql -->
```sql
CREATE TABLE places (place VARCHAR(20) PRIMARY KEY, copies INTEGER NOT NULL);
INSERT INTO places VALUES ('storeroom', 5), ('shelf', 5);
```

```text
B> SET SESSION TRANSACTION ISOLATION LEVEL SERIALIZABLE;
Query OK, 0 rows affected
B> START TRANSACTION;
Query OK, 0 rows affected
B> SELECT copies FROM places WHERE place = 'storeroom';
+--------+
| copies |
+--------+
|      5 |
+--------+
1 row in set
A> UPDATE places SET copies = copies - 3 WHERE place = 'storeroom';
(A waits)
B> SELECT copies FROM places WHERE place = 'shelf';
+--------+
| copies |
+--------+
|      5 |
+--------+
1 row in set
B> COMMIT;
Query OK, 0 rows affected
(A goes on)
Query OK, 1 row affected
Rows matched: 1  Changed: 1  Warnings: 0
```

PostgreSQL makes the same promise at the level of the same name, but keeps it without making anybody wait:

<!-- run: postgres -->
```sql
UPDATE places SET copies = 5;
```

```text
B> BEGIN ISOLATION LEVEL SERIALIZABLE;
BEGIN
B> SELECT copies FROM places WHERE place = 'storeroom';
 copies
--------
      5
(1 row)
A> BEGIN ISOLATION LEVEL SERIALIZABLE;
BEGIN
A> UPDATE places SET copies = copies - 3 WHERE place = 'storeroom';
UPDATE 1
A> UPDATE places SET copies = copies + 3 WHERE place = 'shelf';
UPDATE 1
A> COMMIT;
COMMIT
B> SELECT copies FROM places WHERE place = 'shelf';
 copies
--------
      5
(1 row)
B> COMMIT;
COMMIT
```

Alice has finished before Bob has counted the shelf, and he still sees the old five. His count is the one from before her move, so the order is Bob, then Alice, although she committed first. PostgreSQL watches the arrows and refuses a transaction only if they threaten to form a circle. How it does that is described in the note on [isolation levels](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/05_serializable_vs_repeatable_read.md).

SQL Server uses locks at REPEATABLE READ and SERIALIZABLE and versions at SNAPSHOT. Its newer versions can replace the many row locks of a writer by [a single lock on the transaction](https://learn.microsoft.com/en-us/sql/relational-databases/sql-server-transaction-locking-and-row-versioning-guide), which has the same effect for others. SQLite has one lock for the whole file. A transaction with `BEGIN IMMEDIATE` takes the only lock there is before its first step, which makes it conservative.

## What the waiting costs

The program [`count_and_move.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/07_concurrency_control/count_and_move.py) does all this on a larger scale. There are 500 shelves with ten copies each. Eight connections carry single copies from one shelf to another, and one connection counts all shelves again and again in portions of 50, which takes about 60 ms per count. Every count should find 5,000.

<!-- run: postgres varies: number -->
```console
$ python -m count_and_move
the count uses               counts   wrong   moves   longest move (ms)
no locks                         55      47    3404                  72
a shared lock per portion        25      21    3866                  70
shared locks until the end       36       0     958                 376
a snapshot                       54       0    5197                 117
```

Without locks almost every count is wrong, and with a lock per portion as well. If the shared locks stay until the end, every count is right, but the carriers get only a fraction of their work done, since after a few milliseconds each of them stands before a locked shelf. The snapshot is right too and holds nobody up. This is the reason why today's databases read old versions instead of locking.

![Two bar charts for the four ways of counting: the share of wrong counts, and the number of moves in three seconds, which is lowest for shared locks until the end](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/07_concurrency_control/03_two_phase_locking_price.svg)

A snapshot is enough for counting, because Bob writes nothing. If he changes something on the basis of his count, he may act on a past that is no longer true. Then you need real locks again, or SERIALIZABLE.

## Where the proof has a gap

The proof speaks of steps that touch the same row. Suppose that Carol puts four copies into the shop window during Bob's count, as a new row `window`. Bob has locked every place that he knows. He cannot have locked a row that did not exist, so there is no conflict and no arrow, and yet his total is out of date.

To close this gap, one has to lock the condition and not only the rows that fulfil it. MySQL locks the gaps between the entries of an index, SQL Server ranges of keys, and PostgreSQL remembers what has been searched. This too belongs to the note on [isolation levels](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/05_serializable_vs_repeatable_read.md).

A similar name causes confusion. Two-phase *commit* has nothing to do with all this. It lets several databases agree on whether a common transaction is stored or undone: first all of them promise that they can commit, then all of them do. A transaction over two databases may well use both, locks for the order and the two-step commit for the agreement.

## Questions

<details>
<summary>1. A program reads a price with <code>FOR SHARE</code>, commits, asks the customer, and then changes the order in a second transaction. Does it follow the two-phase rule?</summary>

Each of the two transactions does, but the purchase as a whole does not. Between them the lock on the price has been returned and another is taken later, so the price may have changed. The proof only covers what lies between one `BEGIN` and its `COMMIT`. After the pause the program must read the price again and compare.

</details>

<details>
<summary>2. Alice begins first and Bob commits first. In which order do they count as having run?</summary>

Neither moment decides. If they are in conflict, the order of their lock points does, that is, who got the disputed row first. If they are not in conflict, both orders explain the result.

</details>

<details>
<summary>3. Could one simply test all mixes of two transactions instead of proving something about them?</summary>

For very short ones, as in this note. Two transactions with ten steps each have $\binom{20}{10}=184{,}756$ mixes, and three of them about $5.6\cdot10^{12}$. A test that runs both at the same time a few hundred times sees only a tiny part, usually the harmless one.

</details>

<details>
<summary>4. In the experiment the count with shared locks reads the shelves in ascending order, and the carriers lock their two shelves in ascending order too. What would happen if the carriers locked in random order?</summary>

There would be deadlocks. A carrier could hold shelf 400 and ask for shelf 20, which the count has already locked, while the count comes to shelf 400 and waits for the carrier. The counts that survive would still be right. The two-phase rule guarantees correct results, and the common order is needed in addition so that there is a result at all.

</details>
