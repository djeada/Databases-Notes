# Capacity Planning

The plan that the shop has rented includes 500 MB of database. At the beginning of January 2026 the shop uses 228 MB, not even half. When does somebody have to act?

Capacity planning is the art of answering such questions while there is still time. It needs a forecast of what will come, an honest idea of how wrong the forecast may be, and the knowledge of what happens at the limit. Some resources only get slower when they become scarce, and others stop the shop from one second to the next. In this note we forecast the orders of the next three years, calculate the day on which the disk is full, let a disk overflow to see what PostgreSQL does, and derive why a server that is 90% busy is ten times slower than an empty one. How to find out what a server can do at most is the subject of the note on [load tests](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/11_benchmarking_load_testing_and_capacity.md).

## Three years of orders

Everything in the shop follows from the number of orders, so we begin there and not with percentages of the processor. An order can be counted, its history lies in the database, and the owner of the shop has an opinion about it. Here are the orders of each month:

<!-- run: postgres big -->
```sql
SELECT year, string_agg(lpad(orders::text, 6), '' ORDER BY month) AS january_to_december
FROM (SELECT extract(year FROM order_date) AS year, extract(month FROM order_date) AS month, count(*) AS orders
      FROM orders GROUP BY 1, 2) AS months
GROUP BY year ORDER BY year;
```
```text
 year |                           january_to_december
------+--------------------------------------------------------------------------
 2023 |  17889 16480 19281 18861 19869 19739 20936 21549 21067 22426 22427 43064
 2024 |  24224 22806 24748 24567 25543 25366 26921 27399 26992 28505 28135 49016
 2025 |  29321 27574 30881 30414 31601 31155 32855 32867 32716 34206 33620 54980
(3 rows)
```

Two things are visible at once. The numbers grow, and December is far above the rest. There is a third one that one may overlook: February seems to be weak every year, but it is only short. So work with orders per *day*.

How do they grow? There are two simple ideas. Perhaps the shop gains the same number of daily orders each year. Then the curve is a straight line. Or it gains the same percentage, and then the curve bends upward, because a larger shop also wins more. Over three years the two look alike. Over ten years they differ by a factor. The program [`forecast.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/11_security_best_practices/forecast.py) fits both by the method of least squares, with a term of its own for the days before Christmas:

```console
$ python -m forecast
fitted to 2023 and 2024, compared with 2025
  same number per day  off by 28.8 per day in the past, forecast   403,555 +- 2,412
  same percentage      off by 42.1 per day in the past, forecast   430,496
  what happened                                                        402,190

same number:     573 + 0.5206 * day, and 857 more before Christmas
same percentage: 604 * 1.000606 ^ day, and 1.93 times as many before Christmas

orders in         2023     2024     2025     2026     2027     2028
same number      263,588  334,222  402,190  471,847  541,199  612,266
same percentage  263,588  334,222  402,190  510,215  636,531  796,427

228 MB now, 211 bytes per order    400 MB       500 MB
same number per day             2027-09-04   2028-06-25
same percentage                 2027-07-16   2028-03-17
same number, 100 bytes more     2027-03-02   2027-10-14
95% interval of the first line, 500 MB: 2028-06-21 to 2028-06-28
```

## Test the forecast on the past

A forecast can be tested without waiting for the future. We hide the last year from the program, let it learn from 2023 and 2024 only, and compare. This is the first part of the output, and the test should come before any look ahead.

The line forecast 403,555 orders for 2025, and 402,190 came. The curve with the percentage forecast 430,496, which is 7% too many. It also fitted the two years it knew less well. With the line, a day deviates by 28.8 orders on average, and one cannot do better. If customers come independently of each other, a day on which 817 are expected varies by chance alone by $\sqrt{817}=28.6$. The line has left nothing but this chance.

The `+- 2,412` behind the forecast is a **prediction interval**. In 95 of 100 cases the truth should lie within it, if the model is right. It consists of three parts. The 365 days have their own chance, together $28.8\cdot\sqrt{365}=550$. The level of the line is known only to $28.8/\sqrt{731}=1.07$ orders per day, which makes 389 in a year. And its slope is uncertain by 0.005 orders per day and day. That sounds like nothing, but the middle of 2025 lies 548 days away from the middle of the data, and the error grows with this lever: $0.00505\cdot548\cdot365=1{,}010$. Independent errors add like the sides of a right triangle, so

$$
1.96\cdot\sqrt{550^2+389^2+1010^2}\approx2{,}400 .
$$

The slope is the largest part, and it grows with the distance. This is why every forecast opens like a fan, and why you should not look further ahead than your data reach back.

![Orders per day for each month from 2023 to 2025 as dots, with a peak every December, and two continuations to 2028, both with a peak each December: a straight line that reaches 1,700 and a curve that reaches 2,280](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/11_security_best_practices/03_capacity_planning_orders.svg)

A word of caution about these beautiful numbers. The orders of our shop are generated by a program, in which no day knows of the other. In a real shop a newspaper article lifts a whole week and a strike of the post spoils a month. The errors then hang together, and the true interval is much wider than the formula says. The test with the hidden year is honest in either case, so trust it more than the formula. If you can hide several different years, all the better.

There are ready-made methods for this. The best known has the name **ARIMA** and describes each value by its predecessors. It is in the Python package `statsmodels`, and it has to be told about the season:

<!-- run: python big -->
```python
import csv, warnings
from collections import Counter
from statsmodels.tsa.arima.model import ARIMA

warnings.filterwarnings("ignore")
months = Counter(row["order_date"][:7] for row in csv.DictReader(open("big_shop/orders.csv")))
orders = [float(months[month]) for month in sorted(months)]
for name, season in (("without a season", (0, 0, 0, 0)), ("with a season", (0, 1, 1, 12))):
    order = (2, 1, 2) if season[3] == 0 else (0, 1, 1)
    forecast = ARIMA(orders[:24], order=order, seasonal_order=season).fit().forecast(12)
    print(f"{name:<17} 2025: {sum(forecast):8,.0f}   December: {forecast[-1]:7,.0f}")
print(f"{'what happened':<17} 2025: {sum(orders[24:]):8,.0f}   December: {orders[-1]:7,.0f}")
```
```text
without a season  2025:  479,045   December:  39,971
with a season     2025:  383,002   December:  52,768
what happened     2025:  402,190   December:  54,980
```

Without a season it does not know December and is 19% too high for the year. With it, December is almost right and the year 5% too low, still worse than our line. The method is not to blame. It has seen only two Decembers, and nothing can learn more from them than they contain. A complicated model needs many years of data to beat a simple one that fits.

## The day on which the disk is full

From orders to bytes is a small step. The tables with their indexes have 211 bytes per order, as the program has measured: 75 for the order with its key, and 136 for the 1.8 lines. In 500 MB there is room for 1.29 million more orders, and the program adds up the forecast days until they are reached.

The dates in the last part of the output deserve a second look, because they show where the uncertainty really lies. The interval of the first line is one week, from June 21 to June 28, 2028. Nobody should believe that. It only knows the errors *within* the model. The other model says March, three months earlier. And if somebody adds a column with a delivery note to each order, or two more indexes, together 100 bytes, it is October 2027, half a year earlier still. The growth of the orders was the easy part. What people will store with each of them is not in any curve.

So the answer to the owner is not a date but a sentence: "Between autumn 2027 and summer 2028, and I will look again every three months." And there should be a reserve in it. The database needs space for sorting, for the [log](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/07_crash_recovery_in_databases.md), for [dead rows](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/12_write_performance_vacuum_and_bloat.md), and for a second copy of an index while it is rebuilt. If we want to keep 20% free, the limit is 400 MB, and the program gives a date between March and September 2027. From this one counts back the time that the remedy needs. If the approval takes a month, the order a month and the move another one, the work begins in December 2026. The interesting date is always the one on which it is too late to begin.

![Size of the database in megabytes from 2023 to 2028. Three continuations reach the line of 400 megabytes between March and September 2027 and the line of 500 between October 2027 and June 2028](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/11_security_best_practices/03_capacity_planning_disk.svg)

The orders carry their own date, so the shop's past could be counted afterward. For most sizes that is not possible, and somebody must write them down. A table and a job that runs once a day are enough:

<!-- run: postgres big -->
```sql
CREATE TABLE size_history (day DATE, name TEXT, bytes BIGINT, PRIMARY KEY (day, name));
INSERT INTO size_history
SELECT current_date, relname, pg_total_relation_size(oid) FROM pg_class
WHERE relkind = 'r' AND relnamespace = 'public'::regnamespace;
```

Begin with it today. A year of history is what one always lacks when the question comes.

## What happens at the limit

Let us see what we are afraid of. The program [`full_disk.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/11_security_best_practices/full_disk.py) starts a small PostgreSQL server on a disk of 130 MB and inserts orders until nothing fits any more:

<!-- run: postgres -->
```console
$ python -m full_disk data
INSERT:      ERROR:  could not extend file "base/5/...": No space left on device
SELECT:      still possible
CHECKPOINT:  WARNING:  terminating connection because of crash of another server process
(the ballast is thrown overboard, the cause repaired, the server started)
SELECT:      all committed orders are there
```

The insert fails with a clear message, and reading still works. So the shop can show its books but not sell any. This would be bearable, but it does not stay like that. At the next [checkpoint](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/07_crash_recovery_in_databases.md) the server has to write a small file, cannot do it, and goes down with everything that is running. In our runs it came up again by itself, with the disk as full as before. Now the same with a full disk under the write-ahead log. Here the server was told to archive its log before deleting it, and the archive has been failing without anybody noticing:

```console
$ python -m full_disk log
INSERT:      PANIC:  could not write to file "pg_wal/xlogtemp...": No space left on device
SELECT:      psql: error: connection to server on socket "/disk/.s.PGSQL.5432" failed: No such file or directory
(the ballast is thrown overboard, the cause repaired, the server started)
SELECT:      all committed orders are there
```

The first insert that finds no space takes the whole server down, and it does not come up again, since even the recovery needs to write. The [documentation](https://www.postgresql.org/docs/18/diskusage.html#DISK-FULL) says the same in one sentence. Nothing that was committed is lost in either case. But the shop is closed until somebody finds space.

Both rescues were easy because of a trick. On each disk lay a file of 24 MB without any meaning. Throwing it away gave the server the room to start. On a real disk take a few gigabytes. And never look for space by deleting files of the database, least of all in the folder `pg_wal`, however large it may be. Repair the reason why it does not shrink. Usually it is a failing archive, or the place kept for a [replica](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/02_master_standby_replication.md) that has been gone for weeks.

Other things that stop suddenly are the number of connections, the [numbers of an `INTEGER` key](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/06_working_with_billion_row_table.md#the-number-that-runs-out), and the [partition for the next year](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/02_partitioning.md#the-year-that-is-missing). For all of these calculate a date, as we did for the disk. They give no warning by becoming slow.

## What becomes slow

The processor and the disk's speed behave differently. They are never full, they are only busy, and whoever comes has to wait. How long? Imagine a counter with one clerk who needs the time $S$ for a customer on average. Customers come at random moments, $\lambda$ per second. The clerk is busy for the share $U=\lambda S$ of the time.

Let $R$ be the time that a customer spends there, waiting included. By [Little's law](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/08_connection_pooling_batching_and_n_plus_one.md) there are on average $N=\lambda R$ people at the counter. A new customer finds these $N$ before him, waits for each of them, and is then served himself:

$$
R=N\cdot S+S=\lambda RS+S=U\cdot R+S\qquad\Longrightarrow\qquad R=\frac{S}{1-U} .
$$

At half load everything takes twice as long as at an empty counter, at 80% five times and at 90% ten times. This is often called exponential growth, and it is worse. An exponential curve is finite everywhere. This one has a wall at $U=1$, and at the wall the line of people grows without end.

We have used two assumptions. Customers come independently of each other, and the remaining time of the one who is just being served is as long as a full one. This is right if the service times vary at random (more exactly, are exponentially distributed), and then the formula is called **M/M/1**. The program [`one_counter.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/11_security_best_practices/one_counter.py) lets 400,000 customers come and measures the time in units of $S$. It also tries a clerk who always needs the same time, and four clerks with one common line:

```console
$ python -m one_counter
busy                            30%    50%    70%    80%    90%    95%
1 / (1 - U)                     1.4    2.0    3.3    5.0   10.0   20.0
one clerk, times vary           1.4    2.0    3.3    5.0    9.6   21.2
one clerk, always the same      1.2    1.5    2.2    3.0    5.5   10.4
four clerks                     1.0    1.1    1.4    1.8    2.9    5.7
```

![Time in the shop in units of the service time against how busy it is. The formula rises to 10 at 90 percent and 20 at 95. With equal service times it is about half of that, and with four clerks the curve stays flat for longer and then rises just as steeply](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/11_security_best_practices/03_capacity_planning_queue.svg)

With equal service times there is half as much waiting. Four clerks are nearly as good as an empty shop up to 70%, so a server with many processors may be busier than one with few. But all the curves go up at the same wall. A database is more complicated than a counter, as its queries also wait for locks and for each other, so take the formula as the friendly version. The [measured curve](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/11_benchmarking_load_testing_and_capacity.md#how-much-can-it-take) of a real server has the same shape.

From this comes the old advice to plan for 70% at most. At 70% a tenth more load makes everything 1.3 times slower, from $3.3\thinspace S$ to $4.3\thinspace S$. At 85% the same tenth makes it 2.3 times slower, from $6.7\thinspace S$ to $15\thinspace S$. So at 70% an error in the forecast is a nuisance, and at 85% it is an incident.

## The busiest hour

The disk must hold the sum of all years, but the processor must bear the worst hour. So the forecast has to be read differently here. The line gives 1,995 orders for a day before Christmas 2025. To get from there to requests per second one needs two more numbers, which the web server's log knows: the share $h$ of the busiest hour in the day, and the number $v$ of page views for each order. Suppose they are 12% and 60, and the chain of a thousand shops uses our software. Then

$$
\frac{1995\cdot1000\cdot h\cdot v}{3600}=\frac{1{,}995{,}000\cdot0.12\cdot60}{3600}\approx4{,}000\ \text{views per second} .
$$

If a load test says that the server can do 7,000, it is busy at 57% in the busiest hour, and a view takes $1/(1-0.57)=2.3$ times $S$. For the next years the two models say:

| before Christmas | 190 more each year | busy | time | 25% more each year | busy | time |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2025 | 1,995 | 57% | $2.3\thinspace S$ | 1,995 | 57% | $2.3\thinspace S$ |
| 2026 | 2,185 | 62% | $2.7\thinspace S$ | 2,494 | 71% | $3.5\thinspace S$ |
| 2027 | 2,375 | 68% | $3.1\thinspace S$ | 3,117 | 89% | $9.1\thinspace S$ |
| 2028 | 2,565 | 73% | $3.7\thinspace S$ | 3,896 | 111% | never done |

For the disk the models were three months apart, because most of what will lie on it is there already. For the busiest hour they differ by two years and more. So here it is worth looking again each January, when the last December has shown which of them is right.

## Before you buy

A larger server is the most expensive remedy and rarely the best first one. Ask what fills the disk and what keeps the processor busy. An index that nobody uses can [go](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/11_index_maintenance_bloat_and_online_operations.md), and old orders can move to an [archive](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/06_working_with_billion_row_table.md). Often [one statement](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/01_query_optimization_techniques.md) needs a third of the whole time. Halving it takes a sixth off the load, and the year 2028 of the table becomes 2026.

In the cloud, people hope that the machine will grow by itself. For web servers this works well, since they remember nothing, and ten more can be started within minutes. A database cannot be doubled on the afternoon of December 20. A larger one means a restart or a [switch to a prepared copy](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/02_master_standby_replication.md), and more web servers in front of the same database only mean more people at the same counter. Disks that grow by themselves do exist, and they are convenient. Set an upper limit and an alarm all the same, because the bill grows with them, and find out beforehand whether they can shrink again.

Write the plan on half a page: the present value, the forecast with its range, the limit, the reserve, the time the remedy needs, and the date of the next look. When that date comes, compare the forecast with what happened. That is the only way to learn how much your forecasts are worth.

## Questions

<details>
<summary>1. A processor is busy at 70% with 1,000 users in the peak hour. Next year 50% more users are expected. What do you calculate, and what if a second, equal server takes half of the reading, which is 80% of the load?</summary>

The load becomes $0.7\cdot1.5=1.05$. More than one server can do, so the queue would grow as long as the peak lasts. Of the 105%, 84 are reads and 21 writes. The first server keeps 42% for reading and 21% for writing, 63% together. The second one has the other half of the reads, and it has to repeat the writes as well, so it is busy at up to 63% too. This is enough for the year, with about $1/(1-0.63)=2.7$ times $S$, but not if one of the two fails.

</details>

<details>
<summary>2. A table shows the storage at 70% now and at 95% next year, and somebody says that this "does not exceed the capacity". What is your answer?</summary>

It does not exceed the disk, but it uses up the reserve. In a year with a forecast error of 7% of the growth, or one careless index, the 5% are gone. There is also no room any more to rebuild a large index, for which the database needs a second copy. The date to calculate is the one at 80%, minus the time that the remedy takes. With even growth of 25 points per year, 80% are reached after five months.

</details>

<details>
<summary>3. An exponential curve and $1/(1-U)$ both rise steeply. How can you tell from two measurements that you are at the wall?</summary>

Take the time at two loads and extrapolate the reciprocal. With $S/R=1-U$, a plot of $1/R$ against the load is a straight line that falls to zero at the capacity. If a view takes 20 ms at 2,000 views per second and 40 ms at 3,000, then $1/R$ falls from 50 to 25 within 1,000, and it reaches zero at 4,000 views per second. For an exponential curve there would be no such point.

</details>

<details>
<summary>4. The forecast with the interval said 403,555 ± 2,412, and 402,190 came. Is the model proven?</summary>

No. One hit is what one would expect if it is right, but also quite possible if it is somewhat wrong. It has only passed one test that the other model has failed: 430,496 is far outside any chance. The line has been useful for one year. Whether it still is when the shop opens in a second country, no test on the past can say.

</details>
