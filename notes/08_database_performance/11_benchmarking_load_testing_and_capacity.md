# Benchmarking, Load Testing, and Capacity Planning

Next month a book comes out that half the country is waiting for, and the bookshop's manager asks a simple question: will the database hold? A developer has an answer ready. She has started a test with four users on her laptop, and 99% of the requests took less than a millisecond.

She has measured carefully, and the number means almost nothing. During this very test the shop stood still for a whole second, and her result does not show it. We shall see this happen. Measuring is easy, any tool prints numbers. The work lies in asking the right question, and in not being fooled by chance, by averages, and by the measuring program itself.

## Say first what you want to know

There are two kinds of tests, and they need different set-ups. "Does this change make the page faster?" compares two versions, and everything else should stay as equal and as quiet as possible. "How many customers can we serve?" pushes one system to its limit, with a mixture of requests like that of real life.

In both cases write the answer that you hope for *before* you measure: "With the new index 95% of the account pages take less than 20 ms at 200 requests per second, and placing an order gets at most a tenth slower." Such a sentence names the request, the load, the limit, and also the price that you are willing to pay. "The new index is faster" names none of these. It cannot be wrong, and so it says nothing.

Then use data like the real ones. The easiest mistake is a table that is too small:

<!-- run: postgres big varies: /actual time=\S+/ /Time: \S+ ms/ /shared hit=\S+( read=\S+)?/ -->
```sql
SET max_parallel_workers_per_gather = 0;
CREATE TABLE test_orders AS SELECT * FROM orders LIMIT 1000;
ANALYZE test_orders;
EXPLAIN (ANALYZE, COSTS OFF) SELECT * FROM test_orders WHERE customer_id = 2;
EXPLAIN (ANALYZE, COSTS OFF) SELECT * FROM orders WHERE customer_id = 2;
```
```text
SET
SELECT 1000
ANALYZE
                              QUERY PLAN
----------------------------------------------------------------------
 Seq Scan on test_orders (actual time=0.044..0.045 rows=0.00 loops=1)
   Filter: (customer_id = 2)
   Rows Removed by Filter: 1000
   Buffers: shared hit=8
 Planning:
   Buffers: shared hit=19
 Planning Time: 0.069 ms
 Execution Time: 0.053 ms
(8 rows)

                            QUERY PLAN
-------------------------------------------------------------------
 Seq Scan on orders (actual time=13.313..34.985 rows=9.00 loops=1)
   Filter: (customer_id = 2)
   Rows Removed by Filter: 999991
   Buffers: shared hit=2063 read=4321
 Planning Time: 0.024 ms
 Execution Time: 34.997 ms
(6 rows)
```

With 1,000 orders the missing index is invisible. With a million the same query reads a thousand times as much. The number of rows is not everything, either. If in the test all books sell equally well, no two customers ever want the same row, and the queue in front of the [bestseller](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/08_connection_pooling_batching_and_n_plus_one.md) does not form. Keep the proportions of the real data: the customer with 4,000 orders, the status that almost no row has, the book that everybody wants.

## Measure the same thing twice

PostgreSQL brings its own load generator, `pgbench`. It runs a small script again and again through a number of connections:

<!-- run: postgres big varies: number -->
```console
$ cat > order_page.sql <<'END'
> \set order random(1, 1000000)
> SELECT p.title, i.quantity FROM order_items AS i JOIN products AS p USING (product_id)
> WHERE i.order_id = :order;
> END
$ pgbench --no-vacuum --client=1 --time=2 --file=order_page.sql
pgbench (18.7)
transaction type: order_page.sql
scaling factor: 1
query mode: simple
number of clients: 1
number of threads: 1
maximum number of tries: 1
duration: 2 s
number of transactions actually processed: 9949
number of failed transactions: 0 (0.000%)
latency average = 0.201 ms
initial connection time = 1.747 ms
tps = 4978.422997 (without initial connection time)
```

Now suppose that you change something and the next run shows 5% more. Is it better? The program [`same_twice.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/08_database_performance/same_twice.py) runs the page six times, and then the same page six times again under another name. The third line is a real change, the same query as a prepared statement, which is planned only once.

```console
$ python -m same_twice
pages per second in runs of one second                        mean
plan every time   5,035  4,697  4,319  4,676  4,889  5,214    4,805 ± 256
the same again    4,953  4,185  4,431  4,799  4,587  5,156    4,685 ± 290
plan once        15,380 15,911 15,837 17,045 18,129 17,754   16,676 ± 922
```

The first two lines differ only by chance, and they show how much that is. Single runs of the same thing are far apart, because other programs want the processor and because it runs faster or slower depending on its temperature. If you had taken one run of each and had been lucky, you could have announced an improvement of 20%.

The last column gives the mean and, behind the ±, twice its standard error. If $s$ is the standard deviation of the single runs and $n$ their number, this is

$$
2\cdot\frac{s}{\sqrt n} .
$$

Two means whose ranges overlap widely are not known to be different. To halve the uncertainty you need four times as many runs. How many runs does it take to recognize a difference $d$ between two versions? The difference of two means has the standard error $s\sqrt{2/n}$, and twice that must not be larger than $d$, so

$$
n\ge\frac{8s^2}{d^2}
$$

runs of each are the least. If the runs scatter by 6% as they do here and the improvement is 2%, that is 72 runs. For the prepared statement six were plenty, since it is more than three times as fast. This is a comforting rule: improvements that matter are easy to see, and those that need a statistician can often be left alone.

Two habits cost nothing. Take turns, first the old version, then the new, then the old again, so that a disturbance hits both. And throw away the first run, in which connections are opened and pages come into memory. If the question is just what happens after a restart, then the cold start is the thing to measure, but do not compare a cold run with a warm one. The runs in this note last only seconds, so that it can be checked quickly. The [manual](https://www.postgresql.org/docs/18/pgbench.html) advises never to believe such short tests, and for a decision about a real server it is right.

## Average, median, tail

An average of 5 ms can mean that every request takes 5 ms, or that 99 take 1 ms and one takes 400. The customers of these two shops tell different stories. So look at **percentiles**. The median is the time that half of the requests stay below, the 99th percentile, or p99, the one that 99% stay below.

One request in a hundred sounds harmless. But a page of the shop sends several. If each of ten queries has a chance of 1% to be slow, at least one is slow with

$$
1-0.99^{10}=0.096 .
$$

Every tenth page is affected, and a customer who looks at twenty pages meets on average two of them. This is why the slow end of the distribution deserves more attention than its middle. Percentiles cannot be averaged, by the way. The p99 of the whole day is not the mean of the 24 hourly ones, it has to be computed from the single times or from a histogram.

## The test that waits politely

Now to the laptop. In the program [`stall.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/08_database_performance/stall.py) somebody locks the table of products for one second in the middle of a test of five seconds. A careless `ALTER TABLE` can do that. The first test has four clients, and each sends its next request when it has the answer to the last. In the second one 500 requests per second arrive at random moments, whether the server answers or not (`pgbench --rate=500`).

```console
$ python -m stall
clients            requests     median       95%       99%       max
wait for answers     72,977    0.1 ms    0.5 ms    0.7 ms 1015.8 ms
come when they do     2,462    0.4 ms  801.0 ms  968.7 ms 1013.9 ms
```

![Each request as a point, with its waiting time against the moment of its arrival: with four clients that wait there are four points at about 1,000 ms, with requests that keep coming a whole slope of points falls from 1,000 ms to zero](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/08_database_performance/11_benchmarking_load_testing_and_capacity_stall.svg)

It was the same shop and the same second of standstill. In the first test only four requests met it, one for each client. The clients then waited politely and sent nothing more, so that there was nothing to be slow. Four slow requests among tens of thousands disappear even from the p99.

Real customers do not behave like that. They do not know that the shop is standing still, and they keep coming. In the second test everybody who arrived during this second had to wait for its end, those at the beginning the whole second and those at the end hardly at all. The second is a fifth of the test, so a fifth of the requests waited, for times spread evenly between 0 and 1,000 ms. The slowest 5% of all requests are the slowest quarter of these, which begins at 750 ms. The measured p95 is close to that.

The mistake of the first test has a name, **coordinated omission**: the generator adapts to the server and leaves out just the requests that would have been slow. A test in which each client waits for its answer, a *closed* one, is right for batch jobs, and for finding the greatest possible speed. A shop with customers from outside needs an *open* one: prescribe the rate, and measure each request from the moment when it *should* have been sent.

## How much can it take?

For the manager's question raise the rate step by step and watch the times. [`load_curve.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/08_database_performance/load_curve.py) requests a page that keeps its connection for 5 to 15 ms, through a pool of eight connections. The page is only a `pg_sleep` of random length, so that the curve shows the waiting and not the speed of this computer. First it finds out how much is possible at most, by keeping all eight busy all the time. Then it sends 10%, 30% and so on of this number, at random moments.

```console
$ python -m load_curve
always busy: 691 requests per second, 11.5 ms each
share    wanted   median       99%
  10%        69  14.1 ms   22.4 ms
  30%       207  12.8 ms   28.6 ms
  50%       346  12.3 ms   21.4 ms
  70%       484  12.8 ms   25.2 ms
  80%       553  15.7 ms   32.8 ms
  90%       622  19.3 ms   51.9 ms
 100%       691  42.6 ms  140.3 ms
 110%       760 158.2 ms  305.8 ms
```

![Median and 99th percentile against the share of the greatest possible load: both are flat up to about 80%, and then rise steeply, to more than 100 ms above 100%](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/08_database_performance/11_benchmarking_load_testing_and_capacity_curve.svg)

The first line could have been calculated. If eight connections are always busy and a page keeps one for $W$ seconds, [Little's law](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/08_connection_pooling_batching_and_n_plus_one.md) gives $8/W$ pages per second, which is just under 700 for 11.5 ms.

For a long time nothing happens, and that is the treacherous part. At half load everything is as quick as at a tenth. Near the limit the times shoot up, first the p99 and then the median, because requests arrive at random, and the queue of a crowded moment is no longer worked off before the next one. Beyond the limit there is no stable time at all. The queue grows as long as the test lasts, and a longer test would show larger numbers.

So the useful answer to "how much?" is not the maximum. It is the highest rate at which the p99 is still acceptable, and in operation one stays well below it. How the time rises with the load, and how to forecast when the limit will be reached, is the subject of [capacity planning](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/03_capacity_planning.md). One case is easily forgotten. If two servers share the load and one fails, the other has to carry everything. To keep each of $m$ servers below 70% even then, their load on normal days may be at most

$$
0.7\cdot\frac{m-1}{m},
$$

which is 35% for two servers and 52% for four.

While the load rises, watch what fills up first: the processor, the disk, the pool of connections, the locks, the log, or the distance of the replicas. That is the next thing to improve, and money spent on anything else is wasted. In our example it is the pool. Watch the test program too. In a real test it runs on a machine of its own, because otherwise it takes the processor away from the database, and that machine must not be the one that is out of breath.

Do not forget to count errors. A server that refuses every second request is wonderfully quick with the others.

## A number without its settings

The fastest way to a better result is to change the rules. Here the same sale of a book runs twice:

```console
$ cat > sale.sql <<'END'
> \set product 10 * random(1, 500)
> UPDATE products SET stock = stock + 1 WHERE product_id = :product;
> END
$ pgbench --no-vacuum --client=1 --time=2 --file=sale.sql | grep tps
tps = 1928.458879 (without initial connection time)
$ PGOPTIONS="-c synchronous_commit=off" pgbench --no-vacuum --client=1 --time=2 --file=sale.sql | grep tps
tps = 14986.042436 (without initial connection time)
```

The second run no longer waits until a sale has reached the disk. After a power failure the last fraction of a second of sales would be missing, although the customers had their confirmation. For counting page views that may be a good trade, but as a comparison with the first run it is worthless. Many a benchmark in which one product beats another rests on such a difference.

So write down with every result what somebody would need to repeat it:

- the question, and the result that was hoped for
- the version of the database and the settings that differ from the default
- the computer, its processor, memory and disk, and where the test program ran
- the number of rows and how the values are distributed
- the requests and their mixture, the rate or the number of clients
- the length of the run and of the warm-up, the number of repetitions and their spread
- median, p95 and p99, requests per second, and errors

If the test compares two versions of a query, one check comes before all timing: do both give the same rows? A wrong answer can be very fast.

## Tests that take longer

Some faults show only in time. A **soak test** runs at normal load for a day or a week and finds memory that is never returned, connections that pile up, and tables that [grow](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/12_write_performance_vacuum_and_bloat.md) because the vacuum cannot keep up. A **burst test** multiplies the load by five for a minute. The interesting number is how long the shop needs afterward until it is normal again. And the test that is most often left out switches off a server or a replica while the load is running.

The best mixture of requests is the real one. One can record the statements of an hour and replay them against a copy of the database, for example before an upgrade. Treat such a copy like the original, because it contains the same names and addresses, and make sure that it cannot send emails or charge cards. Never aim a load test at the production database without having agreed on it with everybody who depends on it.

A small test can also run with every change of the program, to raise an alarm if an important query becomes slower. Compare counts there and not times, such as the pages read or the number of statements for each web page. They are the same on a busy test server and on an idle one, and an alarm that rings by chance is soon switched off.

## Questions

<details>
<summary>1. Before a change three runs gave 410 and 395 and 420 requests per second, after it 430 and 415 and 440. Is it better?</summary>

The means are 408 and 428, a difference of 20. The standard deviation of the runs is about 12.5 in both groups, so each mean has a standard error of $12.5/\sqrt3=7.2$, and the difference one of $7.2\cdot\sqrt2=10.2$. Twice that is 20.4, just as much as the difference itself. It looks like an improvement but could still be chance. With $n=8\cdot 12.5^2/20^2\approx 3$ runs one is just at the border, and ten of each would settle it.

</details>

<details>
<summary>2. A load test reports a p99 of 40 ms at a prescribed rate of 1,000 per second, and a "schedule lag" that grows during the whole run. What do you conclude?</summary>

That the server does not manage 1,000 per second. The lag is the time by which requests start later than planned. If it grows steadily, the queue grows, and the p99 depends only on how long the test has run. A longer one would report more. Lower the rate until the lag stays constant.

</details>

<details>
<summary>3. A page is allowed to be slow in at most 1% of the cases. It sends 20 queries one after the other. How rarely may a single query be slow?</summary>

If the queries are independent, $1-(1-p)^{20}\le 0.01$, so $p\approx 0.01/20=0.0005$. You have to look at the 99.95th percentile of the query, and to measure that you need at least many thousands of requests, since only one in 2,000 lies above it. Sending fewer queries is the easier way.

</details>

<details>
<summary>4. Why did the p99 in the first test stay below a millisecond although each of the four clients had to wait a full second?</summary>

A percentile counts requests and not time. The four clients spent 20% of their time in one single request each, but in the other 80% they sent tens of thousands of quick ones. If you weight each request by its length, the picture is reversed. That is the reason why a number of requests per client in a test should be read with suspicion when the times are very uneven.

</details>
