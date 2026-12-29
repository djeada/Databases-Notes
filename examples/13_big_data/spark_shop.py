"""Spark on this computer with the tables of the big shop as Parquet files, and a look at the work it does.

    from spark_shop import plan, spark, work

    with work():
        spark.table("order_items").groupBy("product_id").count().collect()

work() prints one line for each stage that ran inside the block: the number of tasks, the rows read, the
rows that the busiest task had to read, and what went through the shuffle. plan(result) prints the steps of
a query in a short form, the last step on top.
Two threads and at most 2 GB of memory. Needs Java 17 or newer and "pip install pyspark".
"""

import logging
import os
import re
import warnings
from contextlib import contextmanager

import duckdb

warnings.filterwarnings("ignore", message="PySpark does not yet fully support pandas")
os.environ.setdefault("SPARK_LOCAL_IP", "127.0.0.1")
from pyspark.sql import SparkSession

SHOP = "big_shop"
if not os.path.exists("shop"):
    os.mkdir("shop")
    for name in ("customers", "products", "orders", "order_items"):
        duckdb.sql(f"COPY (SELECT * FROM '{SHOP}/{name}.csv') TO 'shop/{name}.parquet'")

spark = (
    SparkSession.builder.master("local[2]")
    .config("spark.driver.memory", "2g")
    .config("spark.ui.enabled", "false")
    .config("spark.ui.showConsoleProgress", "false")
    .config("spark.log.level", "ERROR")
    .config("spark.sql.shuffle.partitions", "8")
    .getOrCreate()
)
logging.getLogger("pyspark").setLevel(logging.ERROR)
for name in ("customers", "products", "orders", "order_items"):
    spark.read.parquet(f"shop/{name}.parquet").createOrReplaceTempView(name)


def plan(result):
    text = result._jdf.queryExecution().executedPlan().toString()
    lines = text.splitlines()[1:]  # the first says only that the plan may change while it runs
    for line in lines:
        line = re.sub(
            r"^(   |\+- )|#\d+L?|,? (ENSURE_REQUIREMENTS|Batched|output=).*|, \[plan_id.*| \w+\[file:.*?\]",
            "",
            line,
        )
        print(line[:100])


def stages():
    """The finished stages by their number, from the store that also feeds the web page of Spark."""
    java = spark.sparkContext._jvm
    none, no_numbers = java.java.util.ArrayList(), spark.sparkContext._gateway.new_array(java.double, 0)
    spark.sparkContext._jsc.sc().listenerBus().waitUntilEmpty()
    found = spark.sparkContext._jsc.sc().statusStore().stageList(None, False, False, no_numbers, none)
    every = [found.apply(number) for number in range(found.size())]
    return {stage.stageId(): stage for stage in every if stage.status().toString() == "COMPLETE"}


def largest_task(stage):
    """The rows read by the task of the stage that had to read the most."""
    store = spark.sparkContext._jsc.sc().statusStore()
    tasks = store.taskList(stage.stageId(), stage.attemptId(), 100000)
    rows = [0]
    for number in range(tasks.size()):
        metrics = tasks.apply(number).taskMetrics().get()
        rows.append(metrics.inputMetrics().recordsRead() + metrics.shuffleReadMetrics().recordsRead())
    return max(rows)


@contextmanager
def work():
    before = stages().keys()
    yield
    print("stage  tasks   rows read  largest task  rows shuffled  bytes shuffled")
    new = [stage for key, stage in stages().items() if key not in before]
    # stages that read files may run side by side: the smaller first, then all others in their order
    new.sort(key=lambda stage: (stage.shuffleReadRecords() and stage.stageId(), stage.inputRecords()))
    for number, stage in enumerate(new, 1):
        rows = stage.inputRecords() + stage.shuffleReadRecords()
        print(f"{number:5} {stage.numCompleteTasks():6} {rows:11,} {largest_task(stage):13,}", end="")
        print(f" {stage.shuffleWriteRecords():14,} {stage.shuffleWriteBytes():15,}")
