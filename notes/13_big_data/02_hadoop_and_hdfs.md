# Hadoop and HDFS

How many copies of each book has the shop sold in three years? The order lines are a file of 38 MB, and any computer answers that in a second. Now imagine a company with 100 TB of such lines. A hard disk delivers about 200 MB per second, so merely reading the file once takes

$$
\frac{100\cdot10^{12}}{200\cdot10^{6}}=500{,}000\ \mathrm{s},
$$

almost six days. A faster processor does not help, because the disk is the brake. A thousand disks do help. If each holds a thousandth of the file and all read at the same time, it takes eight minutes and twenty seconds.

This is the idea of **Hadoop**: cut the data into pieces, put them on many ordinary computers, and send the program to the data instead of the data to the program. Two problems come with it at once. Of a thousand computers one is always broken. And at the end the thousand partial answers must become one. The first problem is solved by a file system, **HDFS**, the second by a way of writing programs, **MapReduce**. We shall start a small HDFS with four storage servers on one computer, kill one of them, and count the books.

## A file in pieces

HDFS cuts a file into **blocks** and stores each block on three different servers. A block usually has [128 MB](https://hadoop.apache.org/docs/r3.5.0/hadoop-project-dist/hadoop-hdfs/HdfsDesign.html#Data_Blocks). Ours have 8 MB, so that our small file has more than one. The storage servers are called **DataNodes**. The commands look like those of Unix, but the paths are those of the cluster, in full `hdfs://localhost:9000/shop/order_items.csv`. The program [`blocks.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/13_big_data/blocks.py) shortens a long report on the places of the blocks:

<!-- run: hdfs big varies: /(?<=   )[1-4]( [1-4])*(?!.)/ -->
```console
$ hdfs dfs -mkdir /shop
$ hdfs dfs -put big_shop/order_items.csv /shop/
$ python -m blocks /shop/order_items.csv
block      bytes   on the DataNodes
    0  8,388,608   2 3 4
    1  8,388,608   1 3 4
    2  8,388,608   1 2 4
    3  8,388,608   2 3 4
    4  4,050,342   1 3 4
```

The writer has sent each block only once, to the first of the three. That one passes it on to the second while it is still arriving, and the second to the third. On the DataNodes the blocks lie in ordinary folders, as files with odd names.

Now DataNode 2 dies, without any warning. We read the file and compare it with the original. Then we wait until the cluster has noticed the death and each block has three copies again:

```console
$ kill -9 $(cat datanode2.pid)
$ hdfs dfs -cat /shop/order_items.csv | cmp - big_shop/order_items.csv && echo "the same file"
the same file
$ sleep 20; hdfs dfs -setrep -w 3 /shop/order_items.csv > /dev/null
$ python -m blocks /shop/order_items.csv
block      bytes   on the DataNodes
    0  8,388,608   1 3 4
    1  8,388,608   1 3 4
    2  8,388,608   1 3 4
    3  8,388,608   1 3 4
    4  4,050,342   1 3 4
```

![The five blocks on the four DataNodes. Before the accident each block lies on three of them. Afterwards the second one is empty, and the copies that it held have been made again on the other three](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/13_big_data/02_hadoop_and_hdfs_blocks.svg)

The reader has not noticed anything, and nobody had to come and repair the server. The other three have made the missing copies among themselves. In a large cluster this is fast. Suppose that one of 200 servers dies, with 40 TB on it. Its blocks have their other copies on all the 199 others, so each of these has to copy only 200 GB. At 100 MB per second that takes 2,000 seconds, a little over half an hour. Writing the 40 TB to one new server at the same speed would take more than four days, and during all this time a second failure would be dangerous.

For this reason the three copies are also distributed with some thought: one on the server of the writer, and two in [another rack](https://hadoop.apache.org/docs/r3.5.0/hadoop-project-dist/hadoop-hdfs/HdfsDesign.html#Replica_Placement:_The_First_Baby_Steps), because a rack has one power supply and one network switch for all its servers. In reality a silent server is only given up after more than ten minutes. We have set that to a few seconds.

Three copies need three times the space. For old data that are seldom read HDFS can instead keep pieces with check sums from which a lost piece is calculated, much like a RAID. Such [erasure coding](https://hadoop.apache.org/docs/r3.5.0/hadoop-project-dist/hadoop-hdfs/HDFSErasureCoding.html) costs half the size of the data in addition, not twice.

Three copies are no [backup](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/01_backup_and_recovery_strategies.md). `hdfs dfs -rm` deletes all three as carefully as it has made them.

## The one who knows everything

Who knows which block lies where? A single server, the **NameNode**. A reader asks it for the places and then fetches the blocks directly from the DataNodes, so that the big data never go through it. It keeps the whole directory in its memory, and this explains two properties of HDFS.

First, HDFS dislikes small files. The program [`small_files.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/13_big_data/small_files.py) copies 500 files of 1 kB and measures how much the memory of the NameNode has grown:

<!-- run: hdfs big varies: /\d+(?= (kB|bytes))/ -->
```console
$ python -m small_files 500
500 small files: 283 kB more on the heap, 565 bytes for each
```

Each file costs a good 500 bytes of memory, for its name, its owner, its block and the three places, however little is in it. Now store a terabyte. In files of 1 GB these are 1,000 files with 8,000 blocks, a few megabytes. In files of 100 kB there are ten million, and the NameNode needs more than 5 GB only to know of them. The programs suffer even more, because they start one task for each file. So small files are put together into large ones, once an hour or once a day. The [lakehouse](https://github.com/djeada/Databases-Notes/blob/main/notes/13_big_data/04_data_lakes_and_lakehouses.md) has inherited this problem.

Second, everything depends on this one server. In the first version of Hadoop the cluster stood still when it did. Today a **standby** follows it and takes over. The changes of the directory go to [at least three small log servers](https://hadoop.apache.org/docs/r3.5.0/hadoop-project-dist/hadoop-hdfs/HDFSHighAvailabilityWithQJM.html), the JournalNodes, and count when the majority has written them, a rule that we know from the note on [multi-master replication](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/03_multi_master_replication.md#more-than-half). Do not confuse the standby with the *Secondary NameNode*. In spite of its name that one only [tidies up the log](https://hadoop.apache.org/docs/r3.5.0/hadoop-project-dist/hadoop-hdfs/HdfsUserGuide.html#Secondary_NameNode) from time to time and cannot take over.

## Map and reduce

Back to the copies per book. Each server could count its own blocks, but a book is in all of them. So the work has three steps. In the **map** step each piece of the file is turned into pairs of key and value, here book and copies. In the **shuffle** all pairs are sorted and brought together, so that those with the same key are in the same place. In the **reduce** step each group becomes one result. The programmer writes only the first and the last, and both know nothing about servers. With Hadoop's "streaming" they may be any programs that read lines and write lines. Here is the map step, [`copies_map.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/13_big_data/copies_map.py):

<!-- run: no -->
```python
for line in sys.stdin:
    order_id, line_number, product_id, quantity, price = line.rstrip().split(",")
    if product_id != "product_id":  # the first line of the file
        print(f"{product_id}\t{quantity}")
```

[`copies_reduce.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/13_big_data/copies_reduce.py) adds up equal books that follow one another. We ask for two reducers and look at some of the numbers that Hadoop reports:

<!-- run: hdfs big -->
```console
$ HADOOP_ROOT_LOGGER=INFO,console mapred streaming -D mapreduce.job.reduces=2 \
>   -input /shop/order_items.csv -output /shop/copies \
>   -mapper "python -m copies_map" -combiner "python -m copies_reduce" \
>   -reducer "python -m copies_reduce" > job.log 2>&1
$ grep -o "number of splits:.*" job.log
number of splits:5
$ grep -oE "(Map output|Combine output|Reduce output) records=.*|(Map output|Reduce shuffle) bytes=.*" job.log | tail -5
Map output records=1820490
Map output bytes=12379341
Combine output records=2500
Reduce shuffle bytes=27536
Reduce output records=500
$ hdfs dfs -cat "/shop/copies/part-*" | sort -k 2 -nr | head -3
1090	161198
4840	122169
2470	98305
```

The file had five blocks, so there were five "splits", one for each map task. On our single computer they run one after another. In a real cluster **YARN**, the third part of Hadoop, assigns them to servers, if possible to those that have the block on their own disk. The tasks produced 1.8 million pairs, 12 MB. But only 2,500 pairs went over the network, 28 kB. That is the work of the **combiner**. It runs the reduce step on each map task's own output first. A book then leaves each piece with one number, and $5\cdot500=2{,}500$.

This is allowed because sums can be made from partial sums. It does not work with averages, unless one sends sum and count, and it does not work with medians at all. For everything that cannot be combined the shuffle is the expensive part, since all the data have to go through the network once.

## The bestseller

Another question: how many *different customers* has each book? A customer may have bought it twice, in two different pieces of the file, so all buyers of a book must meet in one place. The combiner is of no use. The program [`by_hand.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/13_big_data/by_hand.py) does map, shuffle and reduce with a few processes and ordinary files, 100 lines of Python. The shuffle sends each book to the reducer `hash(book) % reducers`. With four of them:

<!-- run: python big varies: /\d\.\d\d(?!.)/ -->
```console
$ python -m by_hand big_shop 4
reducer      lines   seconds
      0    379,195      0.19
      1    523,080      0.27
      2    637,942      0.33
      3    280,273      0.14
```

The third one has more than twice as much to do as the last, and the job is finished when the last reducer is finished. So four reducers do not make it four times as fast, but only $1{,}820{,}490/637{,}942=2.9$ times. The reason is the bestseller. One book makes up 6.1% of all lines, they all go to the same place, and there is no way to divide them.

What does that mean for more reducers? Let $s$ be the share of this one book. Its reducer has to do $s$ in any case. The rest, $1-s$, is spread over all $n$ reducers. The longest list is therefore about $s+(1-s)/n$ of the whole, and the speed-up

$$
S(n)=\frac{1}{s+\dfrac{1-s}{n}}\ <\ \frac1s .
$$

This is **Amdahl's law**, known from parallel programs, where $s$ is the part that can only be done by one processor. Here it is the part that only one reducer can do. With $s=0.061$ there is a limit of 16, and it does not matter whether one buys a hundred servers or a thousand. We compare it with what the program counts and measures:

<!-- run: python big varies: /\d+\.\d(?= +\d+\.\d +\d+\.\d(?!.))/ -->
```console
$ python -m by_hand big_shop scale
6.1% of the 1,820,490 lines belong to book 1090
             speed-up   counted   measured   with the first divided
reducers     (Amdahl)  in lines    in time      1 book   10 books
       4          3.4       2.9        2.8          3.3       3.7
       8          5.6       5.0        4.7          4.8       7.0
      16          8.4       8.4        8.5          8.1      11.2
      32         11.1      11.8       11.9         15.5      17.0
      64         13.3      14.3       14.0         17.8      29.9
```

![Speed-up against the number of reducers. The measured points lie on the curve of Amdahl's law, which flattens towards 16, far below the line of the ideal. With the ten most popular books divided the points climb on to 30](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/13_big_data/02_hadoop_and_hdfs_speedup.svg)

The formula is not exact, because the other books are not spread quite evenly either, but it describes well what happens. From 32 to 64 reducers one pays twice and gains a fifth. Such an uneven distribution of the keys is called **skew**. One recognizes it by a job that has done 99% after ten minutes and takes another hour for the rest.

The last two columns show a cure. For the most popular books the program does not send book by book, but calculates the hash from book *and* customer. The buyers of the bestseller are now spread over all reducers. Each of them counts its part, and at the end the parts are added. This is right, since a customer always goes to the same reducer and is never counted in two parts. Dividing one book helps little, because the second one is nearly as popular and becomes the next obstacle. With the first ten divided, 64 reducers are 30 times as fast. The trick is called *salting*. [Spark](https://github.com/djeada/Databases-Notes/blob/main/notes/13_big_data/03_spark_sql.md) does something similar by itself in some cases.

## Is it still used?

Of the three parts of Hadoop the programming model has gone first. Hardly anybody writes map and reduce by hand today. One writes SQL, and Hive or Spark translates it into such steps. The steps themselves, the shuffle, the combiner and the skew, are the same as ever.

HDFS is still found in many companies that have their own servers. In the cloud its place has been taken by object storage, such as Amazon's S3. There the provider looks after the copies, one pays by the gigabyte, and the computers can be switched off while the data stay. In return each byte comes over the network, and "send the program to the data" no longer applies. It is worth it because networks have become much faster than disks, and because the formats of today, such as [Parquet](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/02_row_based_vs_column_based_databases.md), read only a small part of a file.

And at what size does one need any of this? One computer with a few modern disks reads about 5 GB per second. In ten minutes, which many reports may take, that is 3 TB, and if the format spares nine tenths of the reading, 30 TB of data. Below that one machine is fast enough, and a cluster only adds work. HDFS wants at least three storage servers and two NameNodes with their log servers before it stores the first byte safely.

It has to be watched, too: the free space, the blocks with fewer than three copies, the memory of the NameNode. And it has to be protected. A new cluster [believes what it is told](https://hadoop.apache.org/docs/r3.5.0/hadoop-project-dist/hadoop-common/SecureMode.html). There are owners and permissions as in Unix, but nobody checks who you are:

<!-- run: hdfs big -->
```console
$ echo "the salaries" > salaries.txt; hdfs dfs -put salaries.txt /shop/; hdfs dfs -chmod 600 /shop/salaries.txt
$ HADOOP_USER_NAME=alice hdfs dfs -cat /shop/salaries.txt
cat: Permission denied: user=alice, access=READ, inode="/shop/salaries.txt":shop:supergroup:-rw-------
$ HADOOP_USER_NAME=shop hdfs dfs -cat /shop/salaries.txt
the salaries
```

Alice was refused, then she claimed to be `shop`. Only with Kerberos does a user have to prove a name. Until then the whole protection is the network around the cluster.

HDFS is a file system and not a database. A file can be written once and extended at the end, but not changed in the middle. For single orders, for updates and for questions that have to be answered in milliseconds, the shop's PostgreSQL remains the right place.

## Questions

<details>
<summary>1. A file has 1 GB, and the blocks have 128 MB. How many blocks are stored in the cluster, how much space do they take, and how many servers can work on the file at once?</summary>

Eight blocks, if 1 GB means 1,024 MB, each stored three times, so 24 blocks and 3 GB. Eight map tasks can run side by side, and each block has three servers on which its task finds the data on its own disk. More than eight servers do not help with this file. For a file of 10 kB it is one block of 10 kB, not of 128 MB: a block is only as long as its content.

</details>

<details>
<summary>2. A line of the file begins at the end of one block and ends in the next one. Who counts it?</summary>

HDFS cuts after 128 MB, wherever that is, also in the middle of a number. The rule of the map tasks is that a line belongs to the task in whose block it begins. This task reads on beyond the end of its block until the line is complete. The next task skips everything up to the first line end. Our program does it in the same way. For CSV files with line breaks inside of quotation marks the rule fails, and such a file must not be divided at all. The same is true of a file that was compressed as a whole with gzip.

</details>

<details>
<summary>3. The average number of copies per order line is wanted for each book. What does the map step send, what does the combiner do, and why must the combiner not simply calculate averages?</summary>

The map step sends for each line the book and the pair (copies, 1). The combiner adds both numbers of the pairs, and so does the reducer, which divides only at the very end. If the combiner calculated averages, a piece with one line of a book would count as much as a piece with a thousand. From the averages 6 (one line) and 1 (a thousand lines) one would get 3.5 instead of 1.005.

</details>

<details>
<summary>4. A job has a reduce step in which the most frequent key makes up 2% of the lines. It runs with 40 reducers. By how much does it get faster with 80, and with 400?</summary>

$S(40)=1/(0.02+0.98/40)=22$, $S(80)=1/(0.02+0.98/80)=31$ and $S(400)=1/(0.02+0.98/400)=45$. Doubling the number brings 40%, and ten times the number only brings a factor of two. The limit is 50. Before buying servers one should look at this key. Often it is not a bestseller but a missing value: all lines without a customer have the customer `NULL` and meet in the same place, although nobody needs them.

</details>
