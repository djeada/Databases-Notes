"""Apache Kafka for tools/run_examples.py: <!-- run: kafka --> or <!-- run: kafka big -->

One broker with a heap of 512 MB on localhost:9092 (also in KAFKA_BROKER), which needs about 0.4 GB.
A note creates its own topics. In console blocks the scripts of Kafka can be used, such as
kafka-topics.sh; each of them starts a Java of its own and takes one or two seconds. Python code uses the
package confluent-kafka from pip. With "big" the CSV files of the big shop are linked as big_shop/.

Tried with Kafka 4.4.0: kafka_2.13-4.4.0.tgz from https://kafka.apache.org/downloads (compare the
.sha512 file, unpack), which needs Java 17 or later. Its folder bin has to be in DB_BIN.
"""

import re
import subprocess
from pathlib import Path

import engines

BROKER = "localhost:9092"


class Kafka(engines.Engine):
    data = None

    def start(self):
        home = Path(engines.program("kafka-server-start.sh")).resolve().parent.parent
        settings = (home / "config" / "server.properties").read_text(encoding="utf-8")
        settings = re.sub(r"^log\.dirs=.*$", f"log.dirs={self.folder}/kafka", settings, flags=re.MULTILINE)
        config = self.folder / "server.properties"
        config.write_text(settings + "\ngroup.initial.rebalance.delay.ms=0\n", encoding="utf-8")
        options = {"env": {**engines.os.environ, **self.environment()}, "cwd": self.folder}
        storage = engines.program("kafka-storage.sh")
        cluster = engines.call([storage, "random-uuid"], **options).strip()
        engines.call([storage, "format", "--standalone", "-t", cluster, "-c", config], **options)
        with open(self.folder / "kafka.log", "w") as log:
            self.server = subprocess.Popen(
                [engines.program("kafka-server-start.sh"), config], stdout=log, stderr=log, **options
            )
        ask = [engines.program("kafka-topics.sh"), "--bootstrap-server", BROKER, "--list"]
        self.wait_until_ready(["env", f"LOG_DIR={self.folder}/logs", *ask])

    def load_big(self, folder):
        """The CSV files are linked as big_shop; the note creates its own topics."""
        (self.folder / "big_shop").symlink_to(folder)

    def client(self):
        return ["cat"]

    def environment(self):
        return {
            "KAFKA_BROKER": BROKER,
            "KAFKA_HEAP_OPTS": "-Xmx512m",
            "LOG_DIR": f"{self.folder}/logs",
        }


ENGINES = {"kafka": Kafka}
