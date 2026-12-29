# Data Pipelines, Orchestration, and Data Quality

On the morning of 15 October the owner of the bookshop opens her report and is delighted: yesterday the shop sold 3,930 order lines, twice as many as ever on a Tuesday. Then she looks into the storeroom, where not twice as many books are missing.

What happened was this. Every night a job copies the sales of the day into the [warehouse](https://github.com/djeada/Databases-Notes/blob/main/notes/13_big_data/01_data_warehousing.md). In this night the computer was restarted just after the copying and just before the job had noted that it was done. The job was started again, saw no note, and did its work a second time. No program reported an error.

A chain of such jobs, from the shop to the report, is called a **data pipeline**. Copying is the easy part. This note is about what goes wrong on the way: jobs that die, rows that come too late, steps that start too early, and files that arrive in good order with nonsense inside. We shall let each of these happen and then prevent it.

## Dying at every step

The job has two steps, copy the day and note that it is done. The warehouse is only a schema in the same PostgreSQL here:

<!-- run: postgres big -->
```sql
CREATE SCHEMA warehouse;
CREATE TABLE warehouse.sales (
    day DATE NOT NULL, order_id INTEGER NOT NULL, line_number INTEGER NOT NULL,
    product_id INTEGER NOT NULL, turnover_cents INTEGER NOT NULL
);
CREATE TABLE warehouse.progress (loaded_up_to DATE NOT NULL);
INSERT INTO warehouse.progress VALUES ('2025-10-13');
```

A job of a few steps can only die in a few places, so we can try them all. The program [`crash_points.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/13_big_data/crash_points.py) loads the day in four different ways. Each time it kills the job after one of the steps, looks into the warehouse, starts the job again, and looks once more:

```console
$ python -m crash_points
the day has 1,965 order lines
way            dies after   then in the warehouse   after the second run
add            INSERT                       1,965                  3,930   wrong
add            UPDATE                       1,965                  1,965
add new keys   INSERT                       1,965                  1,965
add new keys   UPDATE                       1,965                  1,965
delete, add    DELETE                           0                  1,965
delete, add    INSERT                       1,965                  1,965
delete, add    UPDATE                       1,965                  1,965
replace        BEGIN                            0                  1,965
replace        DELETE                           0                  1,965
replace        INSERT                           0                  1,965
replace        UPDATE                           0                  1,965
replace        COMMIT                       1,965                  1,965
```

The first way is the one of our unlucky night, and one of its two places is fatal. The other three are always right in the end. They have something in common: doing them twice gives the same result as doing them once. Such a job is called **idempotent**. It need not find out what its predecessor has managed to do. It simply does everything again.

`add new keys` relies on a unique key in the warehouse and on `INSERT ... ON CONFLICT DO NOTHING`. It adds what is missing, but it does not notice that a line has changed in the meantime. `delete, add` removes the day and writes it anew, so that corrections arrive as well. But look at the zero. If the job dies between the two steps, or if somebody opens the report at this moment, the 14th of October is gone. `replace` does the same inside one [transaction](https://github.com/djeada/Databases-Notes/blob/main/notes/04_acid_properties_and_transactions/02_atomicity.md), together with the note about the progress:

```
BEGIN;
DELETE FROM warehouse.sales WHERE day = '2025-10-14';
INSERT INTO warehouse.sales SELECT ... WHERE o.order_date = '2025-10-14' AND o.status = 'completed';
UPDATE warehouse.progress SET loaded_up_to = '2025-10-14';
COMMIT;
```

Make this the normal form of a nightly job. Where the warehouse consists of files, the day is a folder, and one writes a new folder and puts it in the place of the old one.

The day is an argument of the job and is never taken from the clock. A job that asks for "yesterday" does the wrong thing when it is started again after midnight. One that is told `2025-10-14` can also be run for a day three years ago. When the owner changes the definition of turnover, a loop over 1,096 days replaces them all, one after another, and may be interrupted at any time. This is called a **backfill**, and it costs nothing extra if the job is idempotent.

## Rows that come too late

Loading a complete day is wasteful if there are few changes, and too slow if the report should be five minutes old and not a day. Then one wants to copy only what is new. The shop notes the time at which an order was completed, and the job remembers the latest time that it has seen, the **watermark**. Next time it asks for everything after it.

```sql
ALTER TABLE orders ADD COLUMN completed_at TIMESTAMPTZ, ADD COLUMN changed_by XID8;
CREATE INDEX ON orders (completed_at);
CREATE TABLE warehouse.completed (order_id INTEGER PRIMARY KEY, completed_at TIMESTAMPTZ NOT NULL);

CREATE FUNCTION load_new() RETURNS SETOF INTEGER LANGUAGE sql AS $$
    INSERT INTO warehouse.completed
    SELECT order_id, completed_at FROM orders
    WHERE completed_at > (SELECT coalesce(max(completed_at), '-infinity') FROM warehouse.completed)
    RETURNING order_id;
$$;
```

It looks watertight. Now two parcels are packed at the same time. `A` takes a little longer, because she has to look for the tape, `B` is faster, and `C` is the job:

```text
A> BEGIN;
BEGIN
A> UPDATE orders SET status = 'completed', completed_at = now() WHERE order_id = 999998;
UPDATE 1
B> UPDATE orders SET status = 'completed', completed_at = now() WHERE order_id = 999999;
UPDATE 1
C> SELECT * FROM load_new();
 load_new
----------
   999999
(1 row)
A> COMMIT;
COMMIT
B> UPDATE orders SET status = 'completed', completed_at = now() WHERE order_id = 1000000;
UPDATE 1
C> SELECT * FROM load_new();
 load_new
----------
  1000000
(1 row)
C> SELECT order_id FROM orders WHERE completed_at IS NOT NULL EXCEPT SELECT order_id FROM warehouse.completed;
 order_id
----------
   999998
(1 row)
```

Order 999998 will never arrive. When the job ran for the first time, the order was not committed and therefore invisible. When it ran for the second time, the order was visible, but with a time *before* the watermark. The time is taken when the row is written, and the row appears when the transaction ends, and in between somebody else can overtake.

![Time runs to the right. The transaction A writes its time early and commits late. The job runs in between, sees only order B and sets the watermark to its time, so that the later run looks to the right of it and A lies to the left](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/13_big_data/06_data_pipelines_orchestration_and_quality_watermark.svg)

This is the most common way in which a pipeline loses rows, and no test with a single user will show it. Numbers from a sequence behave in the same way, since they too are given out before the commit.

The simple cure is to look back a little further each time, say `completed_at > watermark - interval '1 hour'`. The rows of the last hour are read again and again, which does no harm because the job is idempotent. An hour is enough if no transaction lasts longer than an hour. But there are other latecomers. The market stall has no network and sends its sales two days later, with their true time. So count how late your rows really are and be generous. A day of the shop has about 2,000 lines, and even if the job read the last thirty days again each night, that would be 60,000 lines and less than a second.

PostgreSQL also knows an exact cure for the overtaking. Each transaction has a number, and `pg_snapshot_xmin(pg_current_snapshot())` is the [lowest number that is still active](https://www.postgresql.org/docs/18/functions-info.html#FUNCTIONS-PG-SNAPSHOT). Everything below it is finished for good. If each row stores the number of the transaction that has written it, the job can take exactly the rows between the bound of the last time and the new one:

```sql
CREATE TABLE warehouse.bound (upto XID8 NOT NULL);
INSERT INTO warehouse.bound VALUES (pg_current_xact_id());
TRUNCATE warehouse.completed;

CREATE OR REPLACE FUNCTION load_new() RETURNS SETOF INTEGER LANGUAGE sql AS $$
    WITH bounds AS MATERIALIZED (
        SELECT upto AS old, pg_snapshot_xmin(pg_current_snapshot()) AS new FROM warehouse.bound
    ), remember AS (
        UPDATE warehouse.bound SET upto = new FROM bounds
    )
    INSERT INTO warehouse.completed
    SELECT order_id, completed_at FROM orders, bounds WHERE changed_by >= old AND changed_by < new
    RETURNING order_id;
$$;
UPDATE orders SET status = 'open', completed_at = NULL WHERE order_id >= 999998;
```

```text
A> BEGIN;
BEGIN
A> UPDATE orders SET status = 'completed', completed_at = now(), changed_by = pg_current_xact_id() WHERE order_id = 999998;
UPDATE 1
B> UPDATE orders SET status = 'completed', completed_at = now(), changed_by = pg_current_xact_id() WHERE order_id = 999999;
UPDATE 1
C> SELECT * FROM load_new();
 load_new
----------
(0 rows)
A> COMMIT;
COMMIT
C> SELECT * FROM load_new();
 load_new
----------
   999998
   999999
(2 rows)
```

The first run takes nothing, although order 999999 is already visible, because a transaction with a lower number is still open. The second run gets both. The price is that one forgotten open transaction stops the loading, so watch the age of the bound.

Two kinds of change are invisible to every query of this sort: a deleted row, and a row that somebody has changed without touching `completed_at`. For these one has to compare both sides now and then, day by day, count and sum. Or one reads the [log of the database](https://github.com/djeada/Databases-Notes/blob/main/notes/13_big_data/05_streaming_kafka_and_cdc.md#reading-along-in-the-log), in which nothing is missing.

## First this, then that

The report needs the sales, the sales need the orders and the books, and the sales of the branch have to be checked before they are added. Many shops begin with a clock: orders at 2:00, books at 2:10, the report at 3:00. This works until the night in which the orders take 70 minutes. The report is then made from half the data, on time and without an error.

So do not tell the computer when a step should start, but what it needs. The steps and their needs form a graph with arrows and without circles, called a **DAG** (directed acyclic graph), and an order in which every step comes after those it needs can be calculated from it. The program that does this and looks after the steps is an **orchestrator**. A small one needs less than a hundred lines, [`night_shift.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/13_big_data/night_shift.py). In this night it meets with two mishaps. An employee holds a lock on the table of books for two seconds, and the file of the branch contains one line twice.

```console
$ python -m night_shift
load branch    done
copy orders    done
copy books     canceling statement due to lock timeout; next try in 1 s
copy books     canceling statement due to lock timeout; next try in 2 s
copy books     done
check branch   FAILED: could not create unique index "one_row_per_line"
sales          done
report         done
branch sales   skipped, because of: check branch
```

The two mishaps are treated differently, and they should be. A lock, a broken connection or a full server will probably be over soon, so the step tries again and doubles its waiting time each time. A line that stands twice in the file will still stand there twice in a minute. Trying again would only delay the alarm. Which errors belong to which kind is discussed in [Accessing a Database in Code](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/05_accessing_database_in_code.md#which-errors-deserve-a-second-try).

Everything that depends on the failed step is left out, and everything else goes on. The owner has her report, without the branch. It must say so, or she will think that the branch had a bad day. Each report should show up to which day its data go and what is missing.

When does one need a real orchestrator, such as [Airflow](https://airflow.apache.org/docs/apache-airflow/stable/index.html), which draws the graph, keeps a history of all runs, and repeats only the steps that have failed? Let each step fail in one night out of a thousand. Of $n$ steps all succeed with the probability $0.999^n$. With the seven steps from above there is trouble with the probability $1-0.999^7=0.007$, which means two or three nights a year. A script and a mail are enough for that. With 300 steps it is

$$
1-0.999^{300}=0.26 ,
$$

every fourth night, and somebody has to find out each time which step it was, repeat it, and let everything behind it follow. At that size the tool pays for the work of running it. The calculation also shows what automatic repetition is worth. If nine out of ten failures pass by themselves, 0.26 become 0.03.

## Finished without an error, and wrong

The branch sends a file with its sales each night. What can be wrong with it? The program [`broken_imports.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/13_big_data/broken_imports.py) takes a real day, damages it in seven ways, and loads it. All eight files load without an error. Then six checks look at the result. They are queries that count what should not exist: a key that occurs twice, a book that is not in `products`, a wrong day, a price outside of 3 to 200 euros, and a number of rows that differs by more than 30% from the average of the last four Tuesdays. For the last one the branch sends two numbers along, the count of the lines and the turnover that its own program has calculated.

```console
$ python -m broken_imports
what is wrong             turnover       key    book     day   price    rows  totals
nothing                    101,757         .       .       .       .       .       .
sent only to 60%            58,976         .       .       .       .   ALARM   ALARM
every line twice           203,514     ALARM       .       .       .   ALARM       .
file of the day before     103,362         .       .   ALARM       .       .       .
prices in euros              1,018         .       .       .   ALARM       .       .
two columns swapped        121,661     ALARM       .       .       .       .   ALARM
a book we do not know      101,757         .   ALARM       .       .       .       .
the bestseller missing      98,893         .       .       .       .       .       .
```

No check catches everything. Three of the faults are noticed by one check only, and each time by a different one. The two control numbers find what happens *on the way*, a file that ends in the middle or two columns that were swapped. They are blind to what the branch does wrong before it adds up, because then the sum is wrong as well. After an update its program writes prices in euros instead of cents, and both sides agree perfectly on a turnover of 1,018 euros. Only somebody who knows what a book costs can object to that. So a contract for such a file has to say more than names and types. It says that the price is in cents, that a line occurs once, which values are allowed, when the file comes, and whom one calls.

And the last line passes all six. The branch has forgotten its bestseller, three percent of the turnover are missing, and nothing looks strange. A check per book would have found it, and there will always be a next fault that passes the checks of today. Add a check for each fault that has slipped through, and compare with the source now and then.

## How strict?

The limit of 30% for the number of rows was a guess. Whether it is a good one can be found out from the past. For each day of 2025, when nothing was broken, we ask how often the rule would have raised an alarm. The first column compares the day with the average of the same weekday in the four weeks before. The second does the same with the growth since last year:

```sql
WITH days AS (
    SELECT order_date AS day, count(*)::float AS orders FROM orders GROUP BY order_date
), compared AS (
    SELECT day, orders / avg(orders) OVER four_weeks AS to_last_weeks,
           (orders / year_before) / avg(orders / year_before) OVER four_weeks AS to_last_year
    FROM days JOIN (SELECT day + 364 AS day, orders AS year_before FROM days) AS earlier USING (day)
    WINDOW four_weeks AS (PARTITION BY extract(dow FROM day) ORDER BY day ROWS BETWEEN 4 PRECEDING AND 1 PRECEDING)
)
SELECT percent, count(*) FILTER (WHERE abs(to_last_weeks - 1) > percent / 100.0) AS alarms_last_weeks,
       count(*) FILTER (WHERE abs(to_last_year - 1) > percent / 100.0) AS alarms_last_year
FROM compared, (VALUES (5), (10), (20), (30), (40)) AS limits (percent)
WHERE day >= '2025-01-01' GROUP BY percent ORDER BY percent;
```
```text
 percent | alarms_last_weeks | alarms_last_year
---------+-------------------+------------------
       5 |               107 |              127
      10 |                56 |               33
      20 |                43 |                5
      30 |                37 |                2
      40 |                20 |                2
(5 rows)
```

With 30% there would have been 37 false alarms, all of them in December and January, when the Christmas business begins and ends. After the tenth nobody would have looked any more, and the file that was cut off on the eleventh night would have gone through. Compared with last year only two remain.

![Orders per day in 2025 and the band of 30 percent around the average of the same weekday in the four weeks before: from the beginning of December on the days jump out of the band at the top, and after Christmas at the bottom](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/13_big_data/06_data_pipelines_orchestration_and_quality_band.svg)

How narrow may the limit be? Even if nothing changes, the number of orders fluctuates by chance. If $n$ customers a day decide independently, the count has a standard deviation of about $\sqrt{n}$, that is $1/\sqrt{n}$ of its size. For our 1,100 orders this makes 3%, and a limit of three times that, 10%, is possible in quiet months. A branch with 20 orders a day has $1/\sqrt{20}=0.22$, or 22%, and a limit of 30% would call every fifth night. For small numbers one checks the week, not the day.

What happens after an alarm? For a turnover that goes to the tax office, stop, and keep yesterday's state until somebody has looked. For the list of popular books on the website, publish and write a mail. That is the owner's decision and not the programmer's. In both cases check *before* the data are published: load the file into a table of its own, check it there, and let only the last step carry it over. This intermediate table is called **staging**. If one also keeps the files as they came, there are three layers, raw, checked and ready for reports, and each can be made again from the one before.

The tools of the trade do just this. [dbt](https://docs.getdbt.com/docs/introduction), for example, keeps the transformations as SQL files under version control and runs them in the right order. It comes with [tests](https://docs.getdbt.com/docs/build/data-tests) for uniqueness, missing values, allowed values and references, and such a test is a query that must return no rows, like ours. With ten tables you can write them yourself this afternoon.

## Questions

<details>
<summary>1. A job does <code>UPDATE totals SET cents = cents + 101757 WHERE month = '2025-10'</code> and then notes the day as done. Both are in one transaction. Is it safe to run it again?</summary>

After a crash yes. Either both are committed or none, and the second run sees from the note what is the case. But it is not idempotent, and that takes its revenge later. If the day has to be corrected, one cannot simply run the job once more, since it would add the day a second time. One would have to know what was added before. A table with one row for each day, which is replaced, and a sum over the days avoids this.

</details>

<details>
<summary>2. A job takes 20 minutes and runs every 15. What can happen, and what do you do about it?</summary>

The second run begins while the first is still at work, and the day is there twice in the end, even with `replace`. If the day is new, the `DELETE` of both finds nothing, and both insert their rows. If it was there already, the second `DELETE` waits for the first job to commit, finds the old rows gone, and does not see the new ones, because they have appeared only after it began. Two sessions of `psql` show it in a minute. Let a job take a lock with its own name at the beginning, for example with `pg_try_advisory_lock`, and stop at once if it does not get it. An orchestrator has a setting for it. The job must still become faster, because otherwise the data get older with every run.

</details>

<details>
<summary>3. The nightly job uses <code>completed_at &gt; watermark</code>, and all transactions of the shop last less than a second. Twice a year the clocks of the servers are set. Which rows can be lost?</summary>

If the clock of the shop is behind, its rows get times that are earlier than some that have already been loaded, and they lie below the watermark. The same happens when a second server, whose clock runs three seconds ahead, writes to the same table: its rows push the watermark forward, and those of the first server of the next three seconds are too late. (Summer time is no problem as long as one stores UTC, as `TIMESTAMPTZ` does.) Look back further than the clocks can differ.

</details>

<details>
<summary>4. Forty checks run every night, and each raises a false alarm in one night out of a hundred. How often is somebody called for nothing, and what would you change?</summary>

A quiet night has the probability $0.99^{40}=0.67$, so there is a false alarm in every third night. Nobody stands that for long. Either make the limits wider, so that each check is wrong in one night of a thousand, which leaves 4% of the nights. Or divide the checks: a few that stop the pipeline, on keys and control numbers, which are never wrong by chance, and the others, which only appear on a list that somebody reads in the morning.

</details>
