# Apache Cassandra

The bookshop has three products, number 10, 20 and 30. Somebody corrects the stock of number 77, which does not exist:

<!-- run: cassandra -->
```sql
UPDATE products SET stock = 7 WHERE product_id = 77;
SELECT * FROM products;
```
```text
 product_id | price_cents | stock | title
------------+-------------+-------+----------------------
         10 |        1500 |     5 |      Database Basics
         30 |        1800 |     0 | History of Computing
         20 |        2500 |     1 |         SQL Practice
         77 |        null |     7 |                 null

(4 rows)
```

There was no error and no "0 rows". There is a new row instead, and it has only a stock. Cassandra has not overlooked the problem. It has not looked at all. A write is accepted without reading what was there before, and this is the idea from which nearly everything about this database follows. It makes writing equally cheap for a small table and for a huge one, and it lets any of a hundred servers accept a write without asking the others. The work that is saved at writing returns later, when reading, when tidying up, and when deleting. This note follows it, with real files from Cassandra 5.0.9.

How to choose tables and keys is told in [wide-column modeling](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/07_wide_column_modeling.md). Here it is enough to know that the primary key begins with the partition key, which decides on which servers a row lives.

## The last one wins

If nobody looks, `INSERT` and `UPDATE` are the same thing: they put values into cells. And if two clients write the same cell, something else has to decide. That is the clock. Each value carries the time at which it was written, in microseconds, and when two meet, the later one counts:

```sql
UPDATE products USING TIMESTAMP 1000 SET price_cents = 1 WHERE product_id = 20;
SELECT price_cents FROM products WHERE product_id = 20;
UPDATE products SET stock = stock - 1 WHERE product_id = 20;
```
```text
 price_cents
-------------
        2500

(1 rows)
InvalidRequest: Error from server: code=2200 [Invalid query] message="Invalid operation (stock = stock - 1) for non counter column stock"
```

The first `UPDATE` claims to come from the year 1970. It was accepted without an error and has no effect, because a younger price is there. The same thing happens when the clock of one server is five seconds behind. Its changes then lose, silently, against those that others made up to five seconds earlier. So the clocks of the servers [must be synchronized](https://cassandra.apache.org/doc/5.0/cassandra/architecture/dynamo.html).

The last statement is refused, since `stock - 1` would need the old value. Such a [lost update](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/04_double_booking_problem.md) cannot be avoided with ordinary writes. For counting there is a special column type, `counter`, and for conditions there is `IF`, which we shall come to.

## Files that are never changed

A write goes to two places. It is appended to the **commit log**, and it is put into the **memtable**, a sorted table in memory. When the memtable has grown large enough, it is written to disk as a whole, as an **SSTable**, a file that is sorted by partition and never changed again. This is called a flush. Let us change the price of *SQL Practice* three times and flush each time:

<!-- run: cassandra varies: /ts=-?\d+/ -->
```console
$ nodetool disableautocompaction shop
$ for price in 2600 2700 2800; do
>   nodetool flush shop products
>   cqlsh -k shop -e "UPDATE products SET price_cents = $price WHERE product_id = 20"
> done; nodetool flush shop products
$ for file in $CASSANDRA_DATA/shop/products-*/*-Data.db; do
>   echo "$(basename $file): $(sstabledump -d $file | grep '^\[20\]' | cut -d'|' -f2-)"
> done
nb-1-big-Data.db:  [price_cents=2500 ts=1798545404838027], [stock=1 ts=1798545404838027], [title=SQL Practice ts=1798545404838027]
nb-2-big-Data.db:  [price_cents=2600 ts=1798545409325882]
nb-3-big-Data.db:  [price_cents=2700 ts=1798545411669478]
nb-4-big-Data.db:  [price_cents=2800 ts=1798545414398540]
```

There are four files, and the book is in all of them. The first has the whole row, the others only the new price with its time. Writing a file from beginning to end is what disks do best, and nothing has to be searched for. It is a **log-structured merge tree**, LSM tree for short.

What about a crash? The memtable is lost and is built again from the commit log. But as delivered, Cassandra confirms a write at once and brings the commit log to the disk [only every ten seconds](https://cassandra.apache.org/doc/5.0/cassandra/architecture/storage-engine.html). If the power fails, the last ten seconds of this server are missing. The idea is that two other servers have them too. If you run a single server, set `commitlog_sync` to `batch`, or better, use another database.

## Reading means putting together

Now somebody wants to see the price. The memtable may have a part of the row and each of the four files as well. Tracing shows how many files were opened, before and after the files are merged by hand:

<!-- run: cassandra -->
```console
$ cat > files_read.sh <<'END'
> cqlsh -k shop -e "TRACING ON; SELECT * FROM products WHERE product_id = $1" | grep -cE 'found for sstable|hit for sstable'
> END
$ bash files_read.sh 20
4
$ nodetool compact shop products
$ bash files_read.sh 20
1
```

![The four files hold the prices 2500, 2600, 2700 and 2800, and only the first has stock and title. A read takes the newest value of each cell](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/12_database_engines/11_cassandra_cells.svg)

With forty files it would be forty. So a read is dearer than a write here, the opposite of what one is used to. Two things help. The first is a **Bloom filter** for each file, a field of bits in memory that knows with certainty that a key is *not* in the file, or else says "perhaps". For a share $p$ of false alarms it needs

$$
\frac{\ln(1/p)}{(\ln 2)^2}
$$

bits per key. The default is $p=0.01$, which gives $4.61/0.48=9.6$ bits. In exchange for little more than a byte per key, 99 of 100 useless files are not opened. The second is compaction.

## Tidying up, and what it costs

Four files of about the same size are merged into one. If there are four of the larger ones, they are merged as well, and so on. This is **size-tiered compaction**, the default. The program [`compaction_steps.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/12_database_engines/compaction_steps.py) writes 5,000 rows, flushes, and looks at the files, sixteen times:

```console
$ python -m compaction_steps
flush  files afterwards (MB)
    1  0.6
    2  0.6 0.6
    3  0.6 0.6 0.6
    4  2.3
    5  2.3 0.6
    6  2.3 0.6 0.6
    7  2.3 0.6 0.6 0.6
    8  2.3 2.3
    9  2.3 2.3 0.6
   10  2.3 2.3 0.6 0.6
   11  2.3 2.3 0.6 0.6 0.6
   12  2.3 2.3 2.3
   13  2.3 2.3 2.3 0.6
   14  2.3 2.3 2.3 0.6 0.6
   15  2.3 2.3 2.3 0.6 0.6 0.6
   16  9.1
written by flushes: 9.0 MB, by compaction: 18.2 MB
$ stat -c '%s bytes for the Bloom filter' $CASSANDRA_DATA/shop/visits-*/*-Filter.db
94688 bytes for the Bloom filter
```

(80,000 keys with 94,688 bytes are 9.5 bits per key, as calculated.)

Read the left column like an odometer that counts in fours. After 15 flushes there are three large and three small files, and the sixteenth sets off two compactions in a row and leaves a single file. Every byte was written once by its flush, once into a file of four and once into the file of sixteen: 9.0 MB came in and $9.0+18.2=27.2$ MB were written. This factor is the **write amplification**. With $n$ flushes and four files per step it is

$$
W=1+\log_4 n .
$$

Here that is $1+\log_4 16=3$. A server with 1 TB of data and flushes of 100 MB has $n=10{,}000$ and $W\approx7.6$. If 20 MB of new data arrive per second, the disk writes about 150 MB per second, and most of this has nothing to do with what is arriving now. That sounds like a lot. But a B-tree that changes a row of 100 bytes in a page of 8 kB writes this page back, 80 times as much, unless several changes happen to hit the same page.

![File sizes after each of the sixteen flushes: small files pile up to three, the fourth merges them into a larger one, and the sixteenth merges everything](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/12_database_engines/11_cassandra_compaction.svg)

Two more costs are hidden here. While the files are being merged, the old ones must stay until the new one is complete, so the largest compaction needs as much free space again as its input. A disk with this strategy should never be more than half full. And between the compactions the reads pay, for up to three files on each level. One can shift the balance. *Leveled* compaction merges sooner, so that a read finds the row in fewer files, and writes several times as much in exchange. Since version 5.0 there is the [unified strategy](https://cassandra.apache.org/doc/5.0/cassandra/managing/operating/compaction/ucs.html), which can be set to behave like either of them. The documentation recommends it for most tables.

## Deleting is writing

If files are never changed, how is something deleted? By writing down that it is gone. This note is called a **tombstone**. The warehouse keeps a list of orders to pack and deletes each one when it has been packed. A pretty design, one would think, since the list is always short:

```sql
CREATE TABLE to_pack (warehouse int, order_id int, note text, PRIMARY KEY (warehouse, order_id));
```
```text
```

<!-- run: cassandra -->
```console
$ python - <<'END'
> with open("orders.csv", "w") as orders, open("packed.cql", "w") as packed:
>     for number in range(1, 2001):
>         print(f"1,{number},gift", file=orders)
>         if number < 2000:
>             print(f"DELETE FROM to_pack WHERE warehouse = 1 AND order_id = {number};", file=packed)
> END
$ cqlsh -k shop -e "COPY to_pack (warehouse, order_id, note) FROM 'orders.csv'" > /dev/null
$ cqlsh -k shop -f packed.cql
$ cqlsh -k shop -e "SELECT * FROM to_pack WHERE warehouse = 1 LIMIT 1"
 warehouse | order_id | note
-----------+----------+------
         1 |     2000 | gift

(1 rows)

Warnings :
Read 1 live rows and 1999 tombstone cells for query SELECT * FROM shop.to_pack WHERE warehouse = 1 LIMIT 1 ALLOW FILTERING; token -4069959284402364209 (see tombstone_warn_threshold)
```

To show the one order that is left, Cassandra had to go past 1,999 tombstones. It warns from 1,000 on, and at 100,000 it gives up and returns an error. A list that is worked through from the front collects its dead exactly where the reading begins. That is why a queue is the classic thing *not* to build with Cassandra. Rows that expire by themselves, with `USING TTL`, become tombstones in the same way.

Why not remove them at the next compaction? They are kept for ten days, `gc_grace_seconds`, and the reason lies in the other servers. Suppose that three of them hold the row and one is switched off while it is deleted. If the other two forgot the matter completely, the third would come back, find that it has a row which the others are missing, and helpfully pass it on. The deleted order would be alive again. The tombstone prevents this, and it can only be thrown away when it has certainly reached everybody. What makes sure of that is the [repair](https://cassandra.apache.org/doc/5.0/cassandra/managing/operating/repair.html), a comparison of all copies that the operator has to run, for every table, more often than every ten days. On our single server there is nobody to wait for, and we can set the time to zero:

<!-- run: cassandra varies: /size: \S+ \S+/ -->
```console
$ nodetool flush shop to_pack; nodetool compact shop to_pack
$ sstablepartitions --min-size 1 $CASSANDRA_DATA/shop/to_pack-*/*-Data.db | grep -oE 'size: .*tombstones: [0-9]+'
size: 26.415 KiB, rows: 2000, cells: 1, tombstones: 1999
$ cqlsh -k shop -e "ALTER TABLE to_pack WITH gc_grace_seconds = 0"; sleep 2; nodetool compact shop to_pack
$ sstablepartitions --min-size 1 $CASSANDRA_DATA/shop/to_pack-*/*-Data.db | grep -oE 'size: .*tombstones: [0-9]+'
size: 34 B, rows: 1, cells: 1, tombstones: 0
```

## When it has to look after all

One copy of *SQL Practice* is left, and Alice and Bob both want it. Now "the last one wins" is not good enough. An `IF` makes the write a **lightweight transaction**:

<!-- run: cassandra -->
```sql
UPDATE products SET stock = 0 WHERE product_id = 20 IF stock = 1;
UPDATE products SET stock = 0 WHERE product_id = 20 IF stock = 1;
INSERT INTO products (product_id, title) VALUES (20, 'Another book') IF NOT EXISTS;
```
```text
 [applied]
-----------
      True

 [applied] | stock
-----------+-------
     False |     0

 [applied] | product_id | price_cents | stock | title
-----------+------------+-------------+-------+--------------
     False |         20 |        2800 |     0 | SQL Practice
```

The first is Alice's, and it was applied. Bob gets `False` together with the value that was in his way. For this the servers with this partition have to agree among themselves, with the Paxos protocol. That takes several rounds of messages instead of one, so use it where it is needed: to take the last copy, or to claim a user name. A condition covers a single partition. "Take one book from the stock and one from the voucher" is not possible if they are in two. And do not mix it with ordinary writes to the same column, which go past the agreement and win or lose by the clock.

## Many equal servers

So far one server has done all this. Cassandra is made for many, and none of them is special. A client can talk to any one, which then acts as the coordinator. It calculates the token of the partition key, a hash that points to a place on a [ring](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/05_consistent_hashing.md), and passes the request to the servers that are responsible for this place. How many there are is the **replication factor**, a property of the keyspace. How many of them have to answer is up to each request, its **consistency level**. We have only one server, and we can see what happens if we ask for more:

```sql
CREATE KEYSPACE careful WITH replication = {'class': 'SimpleStrategy', 'replication_factor': 3};
CREATE TABLE careful.notes (id int PRIMARY KEY, note text);
CONSISTENCY ONE
INSERT INTO careful.notes (id, note) VALUES (1, 'one answer is enough');
CONSISTENCY QUORUM
INSERT INTO careful.notes (id, note) VALUES (2, 'two of three must answer');
CONSISTENCY ONE
```
```text
Warnings :
Your replication factor 3 for keyspace careful is higher than the number of nodes 1

Consistency level set to ONE.
Consistency level set to QUORUM.
NoHostAvailable: ('Unable to complete the operation against any hosts', {<Host: 127.0.0.1:9042 datacenter1>: Unavailable('Error from server: code=1000 [Unavailable exception] message="Cannot achieve consistency level QUORUM" info={\'consistency\': \'QUORUM\', \'required_replicas\': 2, \'alive_replicas\': 1}')})
Consistency level set to ONE.
```

There should be three copies, and one server is alive. With `ONE` the write is accepted. `QUORUM` wants $\lfloor3/2\rfloor+1=2$ answers, and the coordinator knows in advance that it will not get them, so it refuses. With three servers, both `QUORUM` for writing and `QUORUM` for reading would survive the loss of one, and each read would meet at least one server that has the newest write, as $2+2>3$. Why this works and what it does not promise is told in the [note on CAP and quorums](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/06_cap_theorem.md).

A write at `ONE` still goes to all three. The coordinator only does not wait for the others. If one of them is away for a short time, it keeps a note for it, a **hint**, for up to three hours. If it is away for longer, only the repair brings it up to date.

For real use the documentation recommends [`NetworkTopologyStrategy`](https://cassandra.apache.org/doc/5.0/cassandra/architecture/dynamo.html) instead of the `SimpleStrategy` above. It sets the number of copies for each data center, for example three in Frankfurt and three in Virginia. The level `LOCAL_QUORUM` then waits only for two of the three nearby, so that no request has to cross the ocean, and the other side follows a little later. These parts cannot be shown with one server and were not run here.

## A copy that costs nothing

Files that never change have a pleasant side. To keep the state of this moment, it is enough to keep the files, and a second name for each of them will do:

<!-- run: cassandra varies: /^\d{4,}/ -->
```console
$ nodetool snapshot -t before_sale shop > /dev/null
$ cd $CASSANDRA_DATA/shop/products-*/; stat -c '%i  %h names  %n' *-Data.db snapshots/before_sale/*-Data.db
1310761  2 names  nb-5-big-Data.db
1316739  2 names  nb-6-big-Data.db
1310761  2 names  snapshots/before_sale/nb-5-big-Data.db
1316739  2 names  snapshots/before_sale/nb-6-big-Data.db
```

The number in front is the same, so it is the same file. The snapshot is taken in an instant and needs no space until compaction would have deleted the originals. But it lies on the same disk, so it becomes a [backup](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/01_backup_and_recovery_strategies.md) only when it has been copied away, from every server and together with the table definitions. Three copies on three servers are no substitute. A mistaken `DELETE` reaches all three.

## Who should use it?

Cassandra is right when more is written than one machine can take, when the service has to go on although a machine or a data center is gone, and when the questions are known beforehand. It asks for people who watch over it. They look at the compactions that are waiting (`nodetool compactionstats`), at the tombstones and partition sizes (`nodetool tablestats`), at the free half of the disk and at the calendar of the repairs. Amazon's DynamoDB has a similar model, with a [partition key and a sort key](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/HowItWorks.CoreComponents.html), and takes this work off your hands in exchange for a bill per request and for being tied to one provider.

It is wrong for data that hangs together. There are no joins, no foreign keys, and no transactions over arbitrary rows. A new question may need a new table with all the data in it. A shop with a million orders in three years should take PostgreSQL, and with a hundred million as well. "We have a lot of data" is not a reason yet. "One server cannot take the writes, and standing still is not allowed" is one.

## Questions

<details>
<summary>1. A program stores the profile of a customer by writing all ten fields each time, though only the address has changed. Two employees edit the same customer, one the address, the other the telephone number. What happens?</summary>

The one who saves last wins for all ten fields, because all of them carry the newer time. The other's change is gone. If each had written only the changed column, both changes would have survived, since Cassandra decides for each cell separately. So here it is not only more economical but more correct to write only what has changed.

</details>

<details>
<summary>2. In the experiment all rows were different. How large would the write amplification be if the sixteen flushes contained the same 5,000 rows again and again?</summary>

Smaller. The first compaction merges four files of 0.56 MB, and only the newest version of each row survives, so 0.56 MB are written instead of 2.3. The result is again as small as a fresh file. Compaction is a burden for data that is only added, and a relief for data that is overwritten often.

</details>

<details>
<summary>3. A server was broken for two weeks and has been repaired. May it simply be switched on again?</summary>

No. The tombstones of the first days have been thrown away on the other servers after ten days, and this server still has the deleted rows. It would bring them back to life. Its data has to be deleted, and it has to join as a new server and fetch everything from the others.

</details>

<details>
<summary>4. Why is <code>SELECT ... WHERE product_id = 78</code>, for a product that nobody has ever stored, cheap although Cassandra would have to look into every file?</summary>

Because of the Bloom filters. For each file the answer in memory is "certainly not" with a probability of 99%. With 20 files, on average 0.2 are opened for nothing. For a product that exists and was changed in all 20 files the filters do not help, and all 20 are read.

</details>
