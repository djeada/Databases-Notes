"""HDFS, the file system of Apache Hadoop, for tools/run_examples.py: <!-- run: hdfs --> or <!-- run: hdfs big -->

One NameNode and four DataNodes on this computer, each a Java process with a heap of 192 MB, together
about 1.2 GB. The default file system is hdfs://localhost:9000, copies are made three times as usual, but a
block has only 8 MB instead of 128, so that a file of the shop has several. A dead DataNode is noticed
after about twelve seconds and not after ten minutes. In console blocks "hdfs" and "hadoop" work as usual,
and the process numbers are in the files namenode.pid and datanode1.pid to datanode4.pid.
The signal QUIT makes the NameNode collect its garbage and write what is on its heap into namenode1.log. With "big" the CSV files of the big shop
are linked as big_shop/.

Tried with Hadoop 3.5.0: hadoop-3.5.0.tar.gz from https://hadoop.apache.org/releases.html (compare the
.sha512 file, unpack) and Java 21. Its folder bin has to be in DB_BIN.
"""

import os
import shutil
import subprocess
from pathlib import Path

import engines

NODES = (1, 2, 3, 4)


def configuration(settings):
    lines = [
        f"<property><name>{key}</name><value>{value}</value></property>" for key, value in settings.items()
    ]
    return "\n".join(["<configuration>", *lines, "</configuration>"])


class HDFS(engines.Engine):
    data = None

    def start(self):
        self.home = Path(engines.program("hdfs")).resolve().parent.parent
        self.nodes = []
        for number in NODES:
            folder = self.conf(number)
            folder.mkdir()
            for name in ("log4j.properties", "hadoop-env.sh"):
                shutil.copy(self.home / "etc/hadoop" / name, folder)
            (folder / "core-site.xml").write_text(configuration({"fs.defaultFS": "hdfs://localhost:9000"}))
            settings = {
                "dfs.namenode.name.dir": f"file://{self.folder}/namenode",
                "dfs.namenode.http-address": "127.0.0.1:9870",
                "dfs.namenode.secondary.http-address": "127.0.0.1:9868",
                "dfs.datanode.data.dir": f"file://{self.folder}/datanode{number}",
                "dfs.datanode.address": f"127.0.0.1:98{number}1",
                "dfs.datanode.http.address": f"127.0.0.1:98{number}2",
                "dfs.datanode.ipc.address": f"127.0.0.1:98{number}3",
                "dfs.blocksize": 8 * 1024 * 1024,
                "dfs.heartbeat.interval": 1,
                "dfs.namenode.heartbeat.recheck-interval": 1000,
                "dfs.namenode.redundancy.interval.seconds": "1s",
                "dfs.client.block.write.replace-datanode-on-failure.policy": "NEVER",
            }
            (folder / "hdfs-site.xml").write_text(configuration(settings))
        engines.call([self.home / "bin/hdfs", "namenode", "-format", "-force", "shop"], env=self.variables(1))
        self.server = self.spawn("namenode", 1)
        (self.folder / "namenode.pid").write_text(f"{self.server.pid}\n")
        for number in NODES:
            self.nodes.append(self.spawn("datanode", number))
            (self.folder / f"datanode{number}.pid").write_text(f"{self.nodes[-1].pid}\n")
        count = "hdfs dfsadmin -report -live 2>/dev/null | grep -q 'Live datanodes (4)'"
        self.wait_until_ready(
            ["env", *(f"{k}={v}" for k, v in self.environment().items()), "bash", "-c", count]
        )

    def conf(self, number):
        return self.folder / f"conf{number}"

    def spawn(self, role, number):
        # "exec" in the script of Hadoop makes the Java process a child of this one
        with open(self.folder / f"{role}{number}.log", "w") as log:
            return subprocess.Popen(
                [self.home / "bin/hdfs", role],
                stdout=log,
                stderr=log,
                env=self.variables(number),
                cwd=self.folder,
            )

    def variables(self, number):
        return {**os.environ, **self.environment(), "HADOOP_CONF_DIR": f"{self.conf(number)}",
                "HADOOP_IDENT_STRING": f"node{number}",
                "HDFS_NAMENODE_OPTS": "-XX:+PrintClassHistogram"}  # fmt: skip

    def environment(self):
        java = Path(shutil.which("java")).resolve().parent.parent
        return {
            "JAVA_HOME": f"{java}",
            "HADOOP_CONF_DIR": f"{self.conf(1)}",
            "HADOOP_USER_NAME": "shop",
            "HADOOP_HEAPSIZE_MAX": "192m",
            "HADOOP_LOG_DIR": f"{self.folder}/logs",
            "HADOOP_PID_DIR": f"{self.folder}/pids",
            "HADOOP_ROOT_LOGGER": "ERROR,console",
            "PATH": f"{self.home}/bin:{os.environ['PATH']}",
        }

    def stop(self):
        for node in [*self.nodes, self.server]:
            node.kill()
            node.wait(30)

    def load_big(self, folder):
        (self.folder / "big_shop").symlink_to(folder)

    def client(self):
        return ["cat"]


ENGINES = {"hdfs": HDFS}
