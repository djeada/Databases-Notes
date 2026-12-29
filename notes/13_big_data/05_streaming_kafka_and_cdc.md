# Streaming, Kafka, and Change Data Capture

A screen in the office of the bookshop shows how many orders the app has received in the last five minutes. Around noon it is usually 300. At 12:25 it says 124, the lowest number of the year, and somebody runs to the engineers. At 12:30 it says 469, the highest. In truth it was a very ordinary noon. Between 12:22 and 12:27 the line to the shop was broken, and the orders waited in the customers' telephones.

A nightly job never has this problem. It waits until the day is over and then counts. A program that follows the events while they happen, a **stream processor**, has no end at which it could wait. It must decide, again and again, whether a number is ready. This note first looks at this decision, then at the place where the events are kept, at a reader that dies in the middle of its work, and at the last question, how the events get out of the database in the first place.

## Two clocks

Every order carries two times. The **event time** is when the customer pressed "buy". The **processing time** is when the program in the shop got to see it. The module [`late_orders.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/13_big_data/late_orders.py) contains an hour of made-up orders, 3,600 of them. Nine out of ten arrive after about a second. One in ten comes from a telephone in the subway and takes two minutes on average, and then there is the broken line. We count them in **windows** of five minutes, once by each clock:

<!-- run: python -->
```python
from collections import Counter

from late_orders import clock, orders

SIZE = 300  # seconds, five minutes

bought = Counter(int(event // SIZE) for event, arrival in orders())
arrived = Counter(int(arrival // SIZE) for event, arrival in orders())
print("from   bought  arrived")
for window in range(3, 8):
    print(f"{clock(window * SIZE)} {bought[window]:7} {arrived[window]:8}")
```
```text
from   bought  arrived
12:15     298      299
12:20     307      124
12:25     288      469
12:30     270      274
12:35     306      306
```

![Orders in five windows, counted by the time of the purchase and by the time of the arrival: 307 and 288 against 124 and 469 around the broken line](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/13_big_data/05_streaming_kafka_and_cdc_clocks.svg)

The right column is what the screen has shown. It says something about the network and nothing about the customers. Whoever calculates turnover, stock or suspicious payments from it calculates nonsense whenever something is late. So windows should be formed by the event time. The price is that at 12:25 the window from 12:20 to 12:25 cannot be counted yet.

## When is a number ready?

How long should one wait? One cannot know what is still on its way, so one needs a rule. The usual one says: when we have seen an event of 12:26, we expect nothing older than 12:25 any more. The bound is the time of the latest event so far, minus some **patience**. It is called the **watermark**. When it passes the end of a window, the window is closed and its number goes out. What arrives after that is too late.

```python
def count_in_windows(stream, patience):
    """Yields each window with its count and the time at which it was closed, at last the late events."""
    waiting, latest, late = Counter(), 0, 0
    for event, arrival in stream:
        latest = max(latest, event)
        watermark = latest - patience
        window = int(event // SIZE)
        if (window + 1) * SIZE <= watermark:
            late += 1
        else:
            waiting[window] += 1
        for ready in [w for w in waiting if (w + 1) * SIZE <= watermark]:
            yield ready, waiting.pop(ready), arrival
    yield "late", late, None


print("patience  too late   from 12:20   ready after the end")
for patience in (0, 60, 300, 900):
    *windows, (_, late, _) = count_in_windows(orders(), patience)
    counts = {window: count for window, count, _ in windows}
    wait = sum(time - (window + 1) * SIZE for window, _, time in windows) / len(windows)
    print(f"{patience:6} s {late:8} {counts[4]:9} of {bought[4]} {wait:15.0f} s")
```
```text
patience  too late   from 12:20   ready after the end
     0 s      279       123 of 307              13 s
    60 s      246       123 of 307              68 s
   300 s       11       306 of 307             314 s
   900 s        0       307 of 307             917 s
```

Without patience the program loses 279 of the 3,600 orders, almost eight percent. Most of them come from the broken line. While it was broken, no event arrived, so the watermark stood still, which is good. But after the repair everything arrives at once and in disorder. As soon as an order of 12:26 is among the first, the window before 12:25 closes, and the rest of its orders stand outside. One minute of patience hardly changes that. With five minutes 11 orders are lost, with a quarter of an hour none, and every number then comes a quarter of an hour late.

![Each order as a point, to the right the time of the purchase, upwards the time of the arrival. Most lie on the diagonal, some above it, and the orders from the five minutes of the broken line all arrive at 12:27. The watermark with a patience of one minute closes the windows one after another, a staircase, and all points above it were too late](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/13_big_data/05_streaming_kafka_and_cdc_watermark.svg)

So there is no right patience, only a choice between early and complete, and it depends on who reads the number. The screen in the office can close the window at once and correct the number later, when latecomers arrive. The program that orders new books should wait. And because every finite patience loses something one day, the late events are not thrown away but put aside and counted, and a nightly job goes over everything once more, as described in the note on [pipelines](https://github.com/djeada/Databases-Notes/blob/main/notes/13_big_data/06_data_pipelines_orchestration_and_quality.md). If the number of late events rises, something is broken.

Our windows lie side by side, they are called *tumbling*. *Sliding* windows overlap, for instance "the last five minutes, anew every minute", so that an order belongs to several. A *session* ends when a customer has done nothing for a while. Systems such as [Flink](https://nightlies.apache.org/flink/flink-docs-stable/docs/concepts/time/) have all of them built in, together with watermarks and a store for the open windows. Twenty lines of Python lose their windows when the computer restarts.

## A log with bookmarks

Until they are counted, the events need a place to live. The most common one is **Apache Kafka**. Its idea is simple. A **topic** is a file to which events are only ever appended. Nobody removes an event by reading it. Each reader has a bookmark instead, the **offset**, and moves it forward by itself.

One file would soon be too much for one server, so a topic is divided into **partitions**. We create one with three, and send five events. The word before the colon is the key:

<!-- run: kafka -->
```console
$ kafka-topics.sh --bootstrap-server localhost:9092 --create --topic orders --partitions 3
Created topic orders.
$ printf '%s\n' 'alice:order 101' 'bob:order 103' 'carol:order 104' 'alice:order 102' 'bob:order 105' > events.txt
$ kafka-console-producer.sh --bootstrap-server localhost:9092 --topic orders \
>   --reader-property parse.key=true --reader-property key.separator=: < events.txt
$ kafka-console-consumer.sh --bootstrap-server localhost:9092 --topic orders --group office --from-beginning \
>   --command-property group.protocol=consumer --max-messages 5 \
>   --formatter-property print.key=true --formatter-property print.partition=true --formatter-property print.offset=true
Partition:0	Offset:0	alice	order 101
Partition:0	Offset:1	bob	order 103
Partition:0	Offset:2	alice	order 102
Partition:0	Offset:3	bob	order 105
Partition:2	Offset:0	carol	order 104
Processed a total of 5 messages
```

The key decides on the partition, by a hash. All events of Alice lie in the same one, in the order in which they were sent, and Kafka promises an order [only within a partition](https://kafka.apache.org/44/design/design/#consumer-position). Between Bob and Carol the order is lost. So the key should be that for which the order matters. If the events are changes of an order, it is the order number, or else "cancelled" may overtake "ordered". Without a key the events are spread evenly, and nothing is certain any more.

Two more orders arrive, and we look at the bookmarks of the group `office`:

```console
$ printf '%s\n' 'alice:order 106' 'carol:order 107' | kafka-console-producer.sh --bootstrap-server localhost:9092 --topic orders \
>   --reader-property parse.key=true --reader-property key.separator=:
$ kafka-consumer-groups.sh --bootstrap-server localhost:9092 --describe --group office | cut -c 1-88
Consumer group 'office' has no active members.

GROUP           TOPIC           PARTITION  CURRENT-OFFSET  LOG-END-OFFSET  LAG
office          orders          0          4               5               1
office          orders          1          0               0               0
office          orders          2          1               2               1
```

The difference between the end of the log and the bookmark is the **lag**, here two events. It is the one number that has to be watched. If it keeps growing, the readers are too slow, and [how long it takes to catch up](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/10_operating_nosql_and_polyglot_persistence.md#how-far-behind) can be calculated.

A **consumer group** is one reader in this sense, even if it consists of several programs. Kafka divides the partitions among them, and each partition belongs to only one member at a time. Let four programs join the group `storeroom`:

```python
import os

from confluent_kafka import Consumer

settings = {"bootstrap.servers": os.environ["KAFKA_BROKER"], "group.id": "storeroom", "group.protocol": "consumer"}
members = [Consumer(settings) for _ in range(4)]
for member in members:
    member.subscribe(["orders"])
while sum(len(member.assignment()) for member in members) < 3 or max(len(member.assignment()) for member in members) > 1:
    for member in members:
        member.poll(0.1)
print("partitions per member:", sorted(len(member.assignment()) for member in members))
for member in members:
    member.close()
```
```text
partitions per member: [0, 1, 1, 1]
```

Three have work and the fourth stands by. More readers than partitions are of no use, so the number of partitions sets the limit of the speed. If one reader can handle 5,000 events per second and 40,000 arrive, it takes at least eight. The group `office` does not notice any of this. It has its own bookmarks, and a new group can start at the beginning and read everything again, as far back as the events are kept. That is the great difference to a [queue](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/10_redis.md#a-queue-that-remembers), where a message is gone once it is done.

## The reader that dies

A reader does two things with each batch of events. It does its work, say it writes the orders into a table, and it moves its bookmark. It can die between the two. The program [`one_order_once.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/13_big_data/one_order_once.py) sends 5,000 orders and reads them in batches of 100. Each reader dies in its eighth batch, and the next one goes on from the bookmark:

```console
$ python -m one_order_once
                     deaths   rows written     missing     doubled   error of the sum
note_first                6          4,700         300           0             -5.8 %
work_first                7          5,700           0         700            +13.9 %
work_first_with_key       7          5,000           0           0             +0.0 %
note_with_work            7          5,000           0           0             +0.0 %
```

If the bookmark is moved first, each death costs the rest of a batch, 300 orders in all. This is delivery **at most once**. If the work is done first, the next reader does the last batch again, and 700 orders count twice, **at least once**. No clever order of the two steps helps, because the table and the bookmark are stored in different places.

The last two rows are right to the cent, and neither has needed anything special from Kafka. In the third one the order number is the primary key of the table, and an order that already exists is skipped. In the fourth the bookmark is not kept in Kafka but in the same database as the orders, and both are written in one transaction. A new reader asks the database where to begin.

This is what stands behind the promise **exactly once**. The events are still delivered more than once after an accident, but they have an effect only once: *at least once, plus a key*. Kafka also has transactions of its own, which cover reading from one topic and writing to another. For any other destination, says [its documentation](https://kafka.apache.org/44/design/design/#message-delivery-semantics), the destination has to cooperate. A mail that has been sent cannot be made unsent by any of this.

## Reading along in the log

Where do the events come from? The program that takes the order could write it to PostgreSQL and send it to Kafka. But then it can die between these two as well, and the [two stores drift apart](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/10_operating_nosql_and_polyglot_persistence.md#writing-twice). One could also ask the database every minute what is new, which misses [rows that are committed late](https://github.com/djeada/Databases-Notes/blob/main/notes/13_big_data/06_data_pipelines_orchestration_and_quality.md#rows-that-come-too-late), rows that were deleted, and everything that has changed twice in between.

But the database keeps a complete list already. Every change goes into its [write-ahead log](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/07_crash_recovery_in_databases.md) before it goes anywhere else. To read along there is called **change data capture**, or CDC. In PostgreSQL the log has to be a little more detailed than usual, and the reader needs a slot, which is its bookmark on the server:

<!-- run: postgres -->
```console
$ psql -qc "ALTER SYSTEM SET wal_level = logical" && pg_ctl restart --silent --log server.log
```
```sql
SELECT slot_name FROM pg_create_logical_replication_slot('office', 'test_decoding');

INSERT INTO orders VALUES (104, 3, '2025-01-13', 'open');
UPDATE orders SET status = 'completed' WHERE order_id = 104;
UPDATE orders SET status = 'cancelled' WHERE order_id = 104;
DELETE FROM order_items WHERE order_id = 101 AND line_number = 2;
BEGIN;
INSERT INTO orders VALUES (105, 1, '2025-01-13', 'open');
ROLLBACK;

SELECT data FROM pg_logical_slot_get_changes('office', NULL, NULL, 'include-xids', '0', 'skip-empty-xacts', '1');
```
```text
 slot_name
-----------
 office
(1 row)

INSERT 0 1
UPDATE 1
UPDATE 1
DELETE 1
BEGIN
INSERT 0 1
ROLLBACK
                                                                     data
-----------------------------------------------------------------------------------------------------------------------------------------------
 BEGIN
 table public.orders: INSERT: order_id[integer]:104 customer_id[integer]:3 order_date[date]:'2025-01-13' status[character varying]:'open'
 COMMIT
 BEGIN
 table public.orders: UPDATE: order_id[integer]:104 customer_id[integer]:3 order_date[date]:'2025-01-13' status[character varying]:'completed'
 COMMIT
 BEGIN
 table public.orders: UPDATE: order_id[integer]:104 customer_id[integer]:3 order_date[date]:'2025-01-13' status[character varying]:'cancelled'
 COMMIT
 BEGIN
 table public.order_items: DELETE: order_id[integer]:101 line_number[integer]:2
 COMMIT
(12 rows)
```

A job that asks once a minute would have found order 104 as cancelled and nothing else. Here is its whole life, and the deletion too. The order that was rolled back does not appear. The changes come transaction by transaction, in the order of the commits.

Look at the `DELETE`. It names the key and not what was in the row, because the log does not contain more. A reader that keeps a sum of the turnover cannot subtract anything with that. If it needs the old values, one can have them written, at the price of a longer log:

```sql
ALTER TABLE order_items REPLICA IDENTITY FULL;
DELETE FROM order_items WHERE order_id = 101 AND line_number = 1;
SELECT data FROM pg_logical_slot_get_changes('office', NULL, NULL, 'include-xids', '0', 'skip-empty-xacts', '1');
```
```text
ALTER TABLE
DELETE 1
                                                                           data
----------------------------------------------------------------------------------------------------------------------------------------------------------
 BEGIN
 table public.order_items: DELETE: order_id[integer]:101 line_number[integer]:1 product_id[integer]:10 quantity[integer]:2 unit_price_cents[integer]:1500
 COMMIT
(3 rows)
```

Our reader has moved its bookmark by the very act of reading, so if it dies now, these changes are lost to it. It would be better to look with `pg_logical_slot_peek_changes`, do the work, and then move the slot with `pg_replication_slot_advance`. That is *at least once* again, and the receiver needs a key. As long as a slot exists, the server keeps the log for it. A reader that is switched off and forgotten [fills the disk](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/02_master_standby_replication.md#a-slot-and-what-it-costs).

In practice nobody writes this reader by hand. [Debezium](https://debezium.io/documentation/reference/stable/connectors/postgresql.html) first copies the rows that exist already and remembers the place in the log, then follows the log from there and sends each change to Kafka, with the state after it and, as far as the log knows it, before. What arrives are changes of tables, though. A reader has to find out by itself that three changed rows mean "Alice has cancelled". If other teams are to build on the events, an [outbox](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/10_operating_nosql_and_polyglot_persistence.md#the-outbox) with well-chosen messages is the better source, and the tables can be changed without breaking somebody's program.

For the messages the same care is needed. Kafka keeps them for days, so a reader will meet old and new ones side by side. A new field does no harm if readers ignore what they do not know. A renamed field, or a price that is suddenly in euros instead of cents, stops every reader or, worse, does not.

## When is it worth it?

The shop has 1,100 orders a day, one every 79 seconds. No stream is needed for that. A query every minute, an outbox table, or a [stream in Redis](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/10_redis.md#a-queue-that-remembers), if Redis is there anyway, do the same with less to look after. In most cases the honest question to the office is: what do you do differently if the number is one minute old and not one hour?

It looks different if the shop records every click. With 50,000 events per second of 500 bytes each, there are 25 MB per second and 2.2 TB per day. Kept for a week in three copies, that makes

$$
2.16\ \mathrm{TB}\cdot 7\cdot 3 = 45\ \mathrm{TB},
$$

and one needs several servers for the disks alone. Here Kafka is at home, and also where the volume is modest but five teams want to read the same events, each at its own pace, and start again from the beginning after a mistake.

What Kafka is not is a database of the present. "What is the status of order 104?" would mean reading the log from the start and remembering the last answer. That is what the table is for.

## Questions

<details>
<summary>1. An app is offline for a whole night and sends 40 orders at eight in the morning, with their true times. What happens to the watermark, and what to the orders?</summary>

The watermark does not go back. It stays at about eight o'clock, and all 40 orders are late, their windows were closed long ago. The opposite case is worse. If a telephone has a wrong clock and sends an order "from tomorrow", the watermark jumps one day ahead, and all orders of the next 24 hours are too late. So a program should not accept times from the future, for example by using the smaller of event time and arrival.

</details>

<details>
<summary>2. The topic <code>orders</code> has 3 partitions and grows. You raise their number to 6. What does that do to the order of Alice's events?</summary>

The partition is calculated from the hash of the key and the number of partitions, so Alice's new events probably go to another partition than the old ones. Two readers may now have her old and her new events at the same time, and the new ones can be processed first. Wait until the lag is zero before you change the number, or choose it generously at the beginning. Three partitions too many cost little.

</details>

<details>
<summary>3. The reader writes to a table without a key, <code>UPDATE stock SET copies = copies - 1</code>, at least once. How can it become exact without a new column in the events?</summary>

Every event has a name already: topic, partition and offset. The reader can store the last offset for each partition in the same database, in the same transaction as the update, and ignore everything up to it. That is the fourth way of the table. It only works if the offsets never start anew. If the topic is deleted and created again, the stored numbers must go too.

</details>

<details>
<summary>4. Why is it easier to make "the total of each customer" right than "the number of orders in five minutes"?</summary>

The total is never finished, so nobody expects it to be. A late order changes it when it arrives, and in the end it is right, in whatever order the events come. A number for a window is a statement about the past that has already been sent to somebody. If it changes, the receiver has to be told, and a machine that has acted on it cannot always take that back.

</details>
