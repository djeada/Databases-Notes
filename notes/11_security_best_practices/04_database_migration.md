# Database Migration

The bookshop has always noted the day of an order. Now the stock room wants to know the time as well, so the table of orders needs a new column `ordered_at` that is never empty. In the test database this took one line and no time. The real table has a million orders, and somebody is ordering at every moment of the day and night.

A year later the shop moves altogether, to a new server with a new major version of the database. Both are called a **migration**, and both have the same difficulty. There is no moment at which nobody is looking.

The statements are explained in the note on [DDL](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/02_data_definition_language_ddl.md), and how to keep such steps in files with numbers in the one on [schema migrations](https://github.com/djeada/Databases-Notes/blob/main/notes/14_orm/03_schema_migrations.md). Here they meet a shop that is open.

## How long do the customers wait?

The program [`while_selling.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/11_security_best_practices/while_selling.py) plays two customers. One writes a new order every few milliseconds, the other looks at an old one. Meanwhile it changes the table, notes the longest time that each of them had to wait, and takes the change back:

<!-- run: postgres big varies: /\d+\.\d\d/ -->
```console
$ python -m while_selling \
>   "ADD ordered_at TIMESTAMPTZ NOT NULL" \
>   "ADD ordered_at TIMESTAMPTZ" \
>   "ADD ordered_at TIMESTAMPTZ NOT NULL DEFAULT now()" \
>   "ALTER order_date TYPE TIMESTAMPTZ" \
>   "ADD CHECK (order_date > '2000-01-01')" \
>   "ADD FOREIGN KEY (customer_id) REFERENCES customers"
ALTER TABLE orders ...                               takes  writer  reader
ADD ordered_at TIMESTAMPTZ NOT NULL                   0.01    0.01    0.00
    column "ordered_at" of relation "orders" contains null values
ADD ordered_at TIMESTAMPTZ                            0.00    0.01    0.01            ACCESS EXCLUSIVE
ADD ordered_at TIMESTAMPTZ NOT NULL DEFAULT now()     0.00    0.00    0.00            ACCESS EXCLUSIVE
ALTER order_date TYPE TIMESTAMPTZ                     1.54    1.55    1.54  new file  ACCESS EXCLUSIVE
ADD CHECK (order_date > '2000-01-01')                 0.11    0.11    0.11            ACCESS EXCLUSIVE
ADD FOREIGN KEY (customer_id) REFERENCES customers    0.37    0.36    0.00            SHARE ROW EXCLUSIVE
```

![Longest wait of a writer and a reader during seven changes. In PostgreSQL a new type costs both the most. In MySQL it stops only the writer, but for much longer](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/11_security_best_practices/04_database_migration_waits.svg)

Almost every `ALTER TABLE` of PostgreSQL takes the lock `ACCESS EXCLUSIVE`, which excludes everybody, [even readers](https://www.postgresql.org/docs/18/explicit-locking.html#LOCKING-TABLES). So the kind of lock is not what counts, but how long it is held. There are three cases.

Some changes only write into the catalog. A new column that may be empty is one of them, and so is one with a constant default, since PostgreSQL notes the value once and [does not touch the rows](https://www.postgresql.org/docs/18/sql-altertable.html#SQL-ALTERTABLE-NOTES). They take milliseconds, for a thousand rows as for a billion.

Others read the table to see whether all rows obey a new rule. And some write every row again, into a new file. Both take a time in proportion to the size. With a hundred times more orders the check would need more than ten seconds and the new file some minutes, and the shop would stand still for all of it.

The third line looks like the solution, a column without gaps in no time. But look at what it says. `now()` is calculated once, and so all old orders claim to have been made in the moment of the change. The database is content and the data are wrong, which is worse than a gap, because nobody can see it.

The quick changes keep one danger. A statement that wants `ACCESS EXCLUSIVE` has to wait for every transaction that is using the table, and everybody who comes later queues up behind it. A forgotten report can turn a change of a millisecond into a standstill, as the note on [index maintenance](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/11_index_maintenance_bloat_and_online_operations.md) shows. So write `SET lock_timeout = '1s'` before each `ALTER TABLE` and try again if it gives up.

## The same in MySQL

MySQL lets you say what you expect. With `LOCK=NONE` it [refuses the statement](https://dev.mysql.com/doc/refman/9.7/en/innodb-online-ddl-performance.html) if it cannot do it while others are writing. It cannot take a change back, however, so here the lines build on each other:

<!-- run: mysql big varies: /\d+\.\d\d/ -->
```console
$ python -m while_selling \
>   "ADD ordered_at DATETIME NOT NULL" \
>   "ADD ordered_at DATETIME" \
>   "ALTER ordered_at SET DEFAULT (CURRENT_TIMESTAMP)"
ALTER TABLE orders ...                             takes  writer  reader
ADD ordered_at DATETIME NOT NULL                    0.02    0.02    0.01
    Incorrect datetime value: '0000-00-00 00:00:00' for column 'ordered_at' at row 1
ADD ordered_at DATETIME                             0.33    0.25    0.32
ALTER ordered_at SET DEFAULT (CURRENT_TIMESTAMP)    0.08    0.09    0.08
$ mysql -uroot shop -e "UPDATE orders SET ordered_at = order_date WHERE ordered_at IS NULL"
$ python -m while_selling \
>   "MODIFY ordered_at DATETIME NOT NULL DEFAULT (CURRENT_TIMESTAMP), LOCK=NONE" \
>   "MODIFY order_date DATETIME NOT NULL, LOCK=NONE" \
>   "MODIFY order_date DATETIME NOT NULL"
ALTER TABLE orders ...                                                       takes  writer  reader
MODIFY ordered_at DATETIME NOT NULL DEFAULT (CURRENT_TIMESTAMP), LOCK=NONE    6.98    0.12    0.08
MODIFY order_date DATETIME NOT NULL, LOCK=NONE                                0.01    0.02    0.00
    LOCK=NONE is not supported. Reason: Cannot change column type INPLACE. Try LOCK=SHARED.
MODIFY order_date DATETIME NOT NULL                                          42.53   42.53    0.03
```

Adding a column is [`INSTANT`](https://dev.mysql.com/doc/refman/9.7/en/innodb-online-ddl-operations.html) again. The rule `NOT NULL` builds the table anew, but `INPLACE`: MySQL notes what others write in the meantime and adds it at the end, so nobody waits long. A new type is only possible with `COPY`, row by row through the server, and until it is done nobody can write. Without the word `LOCK=NONE` MySQL would have done it at once and without a question. Make a habit of it. (And repeat the default in `MODIFY`, for what you do not mention is gone.)

## Two programs at the same time

So the quick way is wrong, and the correct way takes several steps, between which the shop goes on. Worse, it does so with two programs. It runs on several machines, which get the new version one after the other, and if it is bad, the old one comes back. For minutes or for days both work with the same table.

That is why columns are not exchanged but replaced in three movements: first add the new one, then move everything over, and only then take away the old one. Martin Fowler describes this as [parallel change](https://martinfowler.com/bliki/ParallelChange.html), and most people call it **expand and contract**. In between both columns exist, and somebody has to keep them equal. A trigger can do it without either program knowing:

<!-- run: postgres big -->
```sql
BEGIN;
SET LOCAL lock_timeout = '1s';
ALTER TABLE orders ADD COLUMN ordered_at TIMESTAMPTZ;
CREATE FUNCTION both_columns() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        NEW.ordered_at := coalesce(NEW.ordered_at, now());            -- comes from the old program
        NEW.order_date := coalesce(NEW.order_date, (NEW.ordered_at AT TIME ZONE 'Europe/Berlin')::date);
    ELSIF NEW.order_date <> OLD.order_date THEN
        NEW.ordered_at := NEW.order_date::timestamp AT TIME ZONE 'Europe/Berlin';
    ELSIF NEW.ordered_at <> OLD.ordered_at THEN
        NEW.order_date := (NEW.ordered_at AT TIME ZONE 'Europe/Berlin')::date;
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER both_columns BEFORE INSERT OR UPDATE ON orders FOR EACH ROW EXECUTE FUNCTION both_columns();
COMMIT;
```

Column and trigger come in one transaction, so no order can slip through between them. Now let both programs work. [`two_programs.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/11_security_best_practices/two_programs.py) lets each of them write an order, read the one of the other and look up an old one:

```console
$ python -m two_programs
old program: works
new program: works, but finds nothing in order 1
```

The old program notices nothing. The new one works too, but the old orders have no time yet, so they must be filled before it is let loose on the customers.

![The six steps from left to right, with the lifetime of both columns, the trigger and both programs. Until the last step the old program can come back](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/11_security_best_practices/04_database_migration_steps.svg)

## A million rows in small portions

What is the time of an order of which we only know the day? No migration can find it out. The shop agrees on midnight in Berlin and writes this down for whoever will count orders by the hour one day.

One `UPDATE` could fill them all. But it holds a lock on every row that it has touched until it is done. The program [`fill_in_batches.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/11_security_best_practices/fill_in_batches.py) goes through the table by its key instead, 5,000 orders at a time, with a commit after each portion. Here is a comparison on three copies of the table, which has 52 MB at the beginning:

<!-- run: postgres big varies: /\d+\.\d+/ /\d\d\d? MB/ -->
```console
$ python -m fill_in_batches compare
                     seconds  longest lock      log   dead rows     file
one statement            5.7        5.67 s   318 MB   1,000,000   112 MB
portions of 5,000       12.3        0.21 s   317 MB   1,000,000   112 MB
and VACUUM after 20     11.6        0.17 s   326 MB     100,000    65 MB
```

The portions do not save any time. But the longest wait for a customer who wants to change an old order shrinks from the whole duration to a fraction of a second.

The file is the other difference. In PostgreSQL an update writes a [new version of the row](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/12_write_performance_vacuum_and_bloat.md), and the old one stays until `VACUUM` has cleaned up. The new versions, with eight bytes more each, fill 60 MB. So one statement ends with $52+60=112$ MB, more than half of it dead. Small portions alone change nothing about that. But if $k$ portions of $b$ rows each are followed by a `VACUUM`, the next ones move into the freed space, and out of $n$ rows only $k\cdot b$ are ever dead at the same time:

$$
60\ \mathrm{MB}\cdot\left(1+\frac{k\cdot b}{n}\right)=60\ \mathrm{MB}\cdot\left(1+\frac{20\cdot 5000}{10^6}\right)=66\ \mathrm{MB} .
$$

The log is the same for all three and six times the size of the table, because it contains every new row, its entry in the index and whole pages. All of it goes to the [standby](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/01_intro_to_replication.md). If that falls behind, make a pause between the portions.

Then the real table. The condition `ordered_at IS NULL` makes the program restartable. If it stops halfway, it is simply started again:

<!-- run: postgres big varies: /\d+ ms/ -->
```console
$ python -m fill_in_batches
filled, longest portion 316 ms
```

## The rule comes last

Now the column has no gaps, but nobody guarantees it. `SET NOT NULL` would read the whole table under the strongest lock. PostgreSQL can split this into two steps. A rule that is `NOT VALID` applies to everything that is written from now on. `VALIDATE` then examines the old rows, with a lock that lets others read and write:

<!-- run: postgres big varies: /\d+\.\d\d/ -->
```console
$ python -m while_selling \
>   "ALTER ordered_at SET NOT NULL" \
>   "ADD CONSTRAINT time_known NOT NULL ordered_at NOT VALID"
ALTER TABLE orders ...                                    takes  writer  reader
ALTER ordered_at SET NOT NULL                              0.08    0.08    0.08            ACCESS EXCLUSIVE
ADD CONSTRAINT time_known NOT NULL ordered_at NOT VALID    0.02    0.02    0.02            ACCESS EXCLUSIVE
$ psql -c "ALTER TABLE orders ADD CONSTRAINT time_known NOT NULL ordered_at NOT VALID"
ALTER TABLE
$ python -m while_selling "VALIDATE CONSTRAINT time_known"
ALTER TABLE orders ...           takes  writer  reader
VALIDATE CONSTRAINT time_known    0.14    0.01    0.00            SHARE UPDATE EXCLUSIVE
$ psql -c "ALTER TABLE orders VALIDATE CONSTRAINT time_known"
ALTER TABLE
```

The examination still reads everything, but nobody notices. For `NOT NULL` this exists [since PostgreSQL 18](https://www.postgresql.org/docs/18/release-18.html). Before that one used a `CHECK (ordered_at IS NOT NULL) NOT VALID`, and foreign keys and other checks can be added in the same way. An index is built with [`CREATE INDEX CONCURRENTLY`](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/11_index_maintenance_bloat_and_online_operations.md).

Do both in separate transactions. If the two statements stand in one, the strong lock of the first is held until the second is done, and nothing is won.

Now the new program goes out, machine by machine, and if it has a fault, the old one can return at any time. Wait until you are sure, some days rather than minutes. Then comes the only step that has no way back:

<!-- run: postgres big -->
```sql
DROP TRIGGER both_columns ON orders;
DROP FUNCTION both_columns;
ALTER TABLE orders DROP COLUMN order_date;
```
```console
$ python -m two_programs
old program: column "order_date" of relation "orders" does not exist
new program: works
```

This is what the old program would have said from the first minute, on every machine that did not have the new version yet, if we had simply exchanged the columns. Before you drop something, look into [`pg_stat_statements`](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/05_performance_monitoring_and_tuning.md) to see whether anybody still asks for it.

## A new house

The second migration moves everything, from PostgreSQL 18 to 19 and to another machine. There are three ways. Here are the first two, with the time that they need for our shop:

<!-- run: postgres big varies: /\d+ s/ -->
```console
$ python -m new_house
PostgreSQL 19.0
$ createdb -h 127.0.0.2 shop; TIMEFORMAT="dump and load: %0R s"; time pg_dump shop | psql -qh 127.0.0.2 shop > /dev/null
dump and load: 5 s
$ python -m new_house stop
$ python -m new_house upgrade
pg_upgrade --link and start: 5 s
$ python -m new_house stop
```

([`new_house.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/11_security_best_practices/new_house.py) starts the second server, and in the second case it converts a copy.) A **dump** writes all rows as text and loads them again. It works from any older version to a newer one, but the shop has to be closed for the whole time, and the time grows with the data. [`pg_upgrade`](https://www.postgresql.org/docs/19/pgupgrade.html) with `--link` keeps the files of the tables and only builds a new catalog. Our shop is so small that both take a few seconds. But this time grows with the number of tables and not of rows, so it stays short for terabytes. Both servers must be on the same machine, and once the new server has started, the old one must not be used again.

The third way is **logical replication**. The new server copies the tables while the shop is open and then follows [each change](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/01_intro_to_replication.md#what-travels). The pause does not depend on the amount of data, only on how quickly you can switch.

The old server has to write more into its log for it. Up to version 18 this needs a [restart](https://www.postgresql.org/docs/19/release-19.html), so do it in time. The numbers of the orders are to come from the database from now on, and the program of the shop gets a role of its own:

<!-- run: postgres big -->
```sql
ALTER TABLE orders ALTER order_id ADD GENERATED BY DEFAULT AS IDENTITY;
SELECT setval(pg_get_serial_sequence('orders', 'order_id'), max(order_id)) FROM orders;
CREATE ROLE program LOGIN;
GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA public TO program;
```
```console
$ psql -qc "ALTER SYSTEM SET wal_level = logical" && pg_ctl restart -w -l postgres.log > restart.log
$ python -m new_house
PostgreSQL 19.0
$ createuser -h 127.0.0.2 program && createdb -h 127.0.0.2 shop
$ pg_dump --schema-only shop | psql -qh 127.0.0.2 shop > /dev/null
$ psql -c "CREATE PUBLICATION moving FOR ALL TABLES"
CREATE PUBLICATION
$ psql -h 127.0.0.2 -c "CREATE SUBSCRIPTION moving
>   CONNECTION 'host=127.0.0.1 user=shop dbname=shop' PUBLICATION moving"
NOTICE:  created replication slot "moving" on publisher
CREATE SUBSCRIPTION
$ until psql -h 127.0.0.2 -Atc "SELECT bool_and(srsubstate = 'r') FROM pg_subscription_rel" | grep -q t
> do sleep 0.5; done
```

`r` means ready: all tables are copied, and the new server follows. From here on nobody has to hurry. You can let the new house run for a week and measure the important queries.

## Are both sides equal?

The number of rows is a beginning, but not more. Somebody has "only tried something" on the new server:

```console
$ psql -h 127.0.0.2 -c "UPDATE orders SET status = 'cancelled' WHERE order_id = 777777"
UPDATE 1
$ python -m same_rows 127.0.0.1 127.0.0.2
customers       50,000    50,000 rows  same sum
products           500       500 rows  same sum
orders       1,000,003 1,000,003 rows  DIFFERENT SUM
            look at order_id 777777
order_items  1,820,490 1,820,490 rows  same sum
$ psql -qh 127.0.0.2 -c "UPDATE orders SET status = 'completed' WHERE order_id = 777777"
```

The counts agree, and one order in a million is wrong. [`same_rows.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/11_security_best_practices/same_rows.py) finds it. It writes each row as text (so both servers need the same time zone), takes 64 bits of its MD5 sum as a number and adds these numbers up. A sum does not depend on the order of the rows, and a changed row goes unnoticed with a chance of only $2^{-64}$. If two sums differ, the program compares both halves of the table and goes on with the one that is different. After 20 halvings, since $2^{20}>10^6$, it stands before the row.

The other test is to write something. Do it in a transaction that you roll back, for an order that remains on the new server would be in the way of the next one that arrives, and [stop the replication](https://www.postgresql.org/docs/18/logical-replication-conflicts.html):

```console
$ psql -h 127.0.0.2 -c "BEGIN" -c "INSERT INTO orders (customer_id, ordered_at) VALUES (1, now())" -c "ROLLBACK"
BEGIN
ERROR:  duplicate key value violates unique constraint "orders_pkey"
DETAIL:  Key (order_id)=(1) already exists.
ROLLBACK
```

This fault would have hit the first customer in the new house. The rows have come along, but the **sequence** that hands out the numbers stands at 1. Replication [does not send it](https://www.postgresql.org/docs/18/logical-replication-restrictions.html) in version 18. From a server of version 19 on it [can be fetched](https://www.postgresql.org/docs/19/logical-replication-sequences.html) with `REFRESH SEQUENCES`.

## The switch

What is left is short. [`move_in.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/11_security_best_practices/move_in.py) does it while four customers are ordering without a break:

<!-- run: postgres big varies: / +\d+ ms/ /\d+ orders confirmed/ /1,00\d,\d+/ -->
```console
$ python -m move_in 127.0.0.1 127.0.0.2
    20 ms  the old server accepts no more orders
   429 ms  the new server has read the log to its end
   439 ms  the sequences go on where the old ones have stopped
   723 ms  both have 1,000,502 orders
   846 ms  the old server follows the new one
   851 ms  open again
longest time without an order: 864 ms
871 orders confirmed, all on the new server
and by now also on the old one
$ python -m same_rows 127.0.0.1 127.0.0.2
customers       50,000    50,000 rows  same sum
products           500       500 rows  same sum
orders       1,000,874 1,000,874 rows  same sum
order_items  1,820,490 1,820,490 rows  same sum
```

![The steps of the switch on a time line. Most of it is spent waiting for the log and counting the orders](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/11_security_best_practices/04_database_migration_switch.svg)

The order of the steps makes it safe. First the old server is closed for the program, and really closed. The role may no longer log in, and its open connections are ended. One forgotten script that still writes to the old house is enough to split the shop in two. Then we ask for the end of the log, and wait until the new server has read up to there. Only now both have the same orders. The sequences are set, the counts are compared, and the new server opens.

No order is lost, and nobody waited longer than a slow web page takes. The program of the customers had to do its part, accept a broken connection and try again at the new address. It must not [place an order twice](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/05_accessing_database_in_code.md), because the answer may have been lost, and not the order.

And if it goes wrong? If anything fails before the new server opens, or a step takes longer than ten seconds, the program lets the customers back into the old house, and nothing has happened but a pause. After the opening the old server follows the new one, in the opposite direction, as the last line of `move_in` proves. If it turns out on the second day that an important query is ten times slower, you can go back without losing the orders of two days.

## Things that are left behind

A move leaves boxes everywhere. A dump holds all customers in readable form, so it needs the same [protection](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/09_encryption_secrets_and_key_management.md) as the database, and must be deleted afterwards. The replication here runs without a password because both servers are toys. A real one needs TLS and a role of its own, which is dropped after the move. The rules for [access](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/11_database_hardening_and_patch_management.md) and the backups do not move by themselves either. The move is over when the first [backup](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/01_backup_and_recovery_strategies.md) of the new house has been restored for a test.

Keep the old server for some weeks, closed, then make a last backup and erase the disks. A forgotten database with real customers, which gets no updates and which nobody watches, is a gift to whoever finds it.

If the move leads to a different product, the plan stays the same: copy, follow, compare, switch, with a way back. But types, functions and the rules for comparing text differ, and following the changes takes a [tool in between](https://github.com/djeada/Databases-Notes/blob/main/notes/13_big_data/05_streaming_kafka_and_cdc.md). Most of the work is then in the queries of the program and not in the data.

## Questions

<details>
<summary>1. A table has two billion rows, the check for <code>NOT NULL</code> reads two million rows per second. How long does the shop stand still with <code>SET NOT NULL</code>, and how long with the two steps?</summary>

With `SET NOT NULL` it is $2\cdot 10^9/(2\cdot 10^6)=1000$ seconds, almost 17 minutes. With `NOT VALID` the strong lock is held for some milliseconds. `VALIDATE` still needs the 1000 seconds, but others go on reading and writing.

</details>

<details>
<summary>2. In MySQL somebody runs <code>ALTER TABLE orders ADD channel INT NOT NULL</code> on the busy table. It takes 50 ms. What has happened?</summary>

Two things, and neither is an error message of this statement. All old orders have got the channel 0, a value that nobody has chosen, because MySQL fills a number without a default with zero. And the old program can no longer write: its next `INSERT` fails with `Field 'channel' doesn't have a default value`, since it does not know the column. A date is refused instead, because in strict mode there is no such day as 0000-00-00.

</details>

<details>
<summary>3. The key <code>order_id</code> is an <code>INTEGER</code> and will soon run out of numbers. Use the steps of this note to make it a <code>BIGINT</code>.</summary>

Changing the type directly writes the whole table anew under the strongest lock. Instead, add a column `new_id BIGINT` and a trigger that copies `order_id` into it. Fill the old rows in portions. Build a unique index with `CONCURRENTLY`, and add the rule `NOT NULL` with `NOT VALID` and `VALIDATE`. Then, in one short transaction, drop the old primary key, make a new one from the finished index and exchange the names of the two columns. The tables that refer to it, here `order_items`, need the same treatment before.

</details>
