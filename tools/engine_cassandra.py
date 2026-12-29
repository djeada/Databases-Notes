"""Apache Cassandra for tools/run_examples.py: <!-- run: cassandra -->

One node with a heap of 1 GB, an empty keyspace "shop", and cqlsh as the client. If a note needs
data, it brings examples/<folder>/<note>.cassandra.sql. cqlsh, nodetool and the sstable tools
can be used in console blocks.

Tried with 5.0.9 from https://downloads.apache.org/cassandra/5.0.9/ (unpack, compare the checksum).
The folder is found through CASSANDRA_HOME or through its program "cassandra" in DB_BIN; a link to
it is enough. Cassandra 5.0 needs Java 11 or 17: CASSANDRA_JAVA_HOME, or a folder "jre" next to
the folder of Cassandra (tried with the JRE 17.0.21 of https://adoptium.net).
"""

import os
import re
import shutil
import subprocess
from pathlib import Path

import engines

SETTINGS = {  # one node that has nobody to wait for and little memory
    "num_tokens": "1",
    "allocate_tokens_for_local_replication_factor": "1",
    "commitlog_segment_size": "8MiB",
    "key_cache_size": "10MiB",
    "counter_cache_size": "0MiB",
    # on a busy computer a scan of a whole table may take longer than the usual 5 or 10 seconds
    "read_request_timeout": "60000ms",
    "range_request_timeout": "60000ms",
    "write_request_timeout": "30000ms",
    "request_timeout": "60000ms",
}
OPTIONS = {
    "cassandra.skip_wait_for_gossip_to_settle": "0",
    "cassandra.ring_delay_ms": "0",
    "cassandra.jmx.local.port": "7199",
}


class Cassandra(engines.Engine):
    data = None
    mark = f"{engines.MARK};"  # no such statement: it comes back in an error message of three lines
    end = re.compile(rb"^.*Invalid syntax at .*\n.*" + engines.MARK.encode() + rb".*\n.*\^\n", re.MULTILINE)

    def start(self):
        self.home = Path(os.environ.get("CASSANDRA_HOME") or engines.program("cassandra")).resolve()
        if self.home.is_file():
            self.home = self.home.parent.parent
        engines.SEARCH = f"{self.home}/bin:{self.home}/tools/bin:{engines.SEARCH}"
        java = os.environ.get("CASSANDRA_JAVA_HOME") or self.home.parent / "jre"
        if not (Path(java) / "bin/java").exists():
            raise FileNotFoundError("set CASSANDRA_JAVA_HOME to a Java 11 or 17")
        shutil.copytree(self.home / "conf", self.folder / "conf")
        yaml = self.folder / "conf/cassandra.yaml"
        text = yaml.read_text(encoding="utf-8")
        for name, value in SETTINGS.items():
            text, found = re.subn(rf"^#? ?{name}:.*$", f"{name}: {value}", text, count=1, flags=re.MULTILINE)
            if not found:
                raise ValueError(f"no {name} in {yaml}")
        yaml.write_text(text, encoding="utf-8")
        self.variables = {
            "JAVA_HOME": str(java),
            "CASSANDRA_CONF": str(self.folder / "conf"),
            "CASSANDRA_LOG_DIR": str(self.folder / "logs"),
            "CASSANDRA_DATA": str(self.folder / "data/data"),
            "MAX_HEAP_SIZE": "1G",
            "CQLSH_PYTHON": "/usr/bin/python3",
            "CQLSH_NO_COLOR": "1",
            "PYTHONUNBUFFERED": "1",
            "JVM_EXTRA_OPTS": " ".join(f"-D{name}={value}" for name, value in OPTIONS.items()),
        }
        command = [self.home / "bin/cassandra", "-f", f"-Dcassandra.storagedir={self.folder}/data"]
        with open(self.folder / "cassandra.log", "w") as log:
            self.server = subprocess.Popen(
                command, stdout=log, stderr=log, env={**os.environ, **self.variables}
            )
        cqlsh = [self.home / "bin/cqlsh", "-e"]
        os.environ.update({name: self.variables[name] for name in ("CQLSH_PYTHON", "PYTHONUNBUFFERED")})
        self.wait_until_ready([*cqlsh, "DESCRIBE CLUSTER"], seconds=120)
        copies = "{'class': 'SimpleStrategy', 'replication_factor': 1}"
        engines.call([*cqlsh, f"CREATE KEYSPACE shop WITH replication = {copies}"])

    def load_big(self, folder):
        """The CSV files are linked as big_shop; the note creates its own tables and copies them."""
        (self.folder / "big_shop").symlink_to(folder)

    def client(self):
        return [str(self.home / "bin/cqlsh"), "--no-color", "-k", "shop"]

    def tidy(self, text):
        text = re.sub(r"^<stdin>:\d+:", "", text, flags=re.MULTILINE)
        return super().tidy(text)

    def environment(self):
        return {name: value for name, value in self.variables.items() if name != "JVM_EXTRA_OPTS"}


ENGINES = {"cassandra": Cassandra}
