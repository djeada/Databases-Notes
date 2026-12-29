"""OpenSearch for tools/run_examples.py: <!-- run: opensearch -->

One node with a heap of 512 MB and no documents. It speaks JSON over HTTP and has no client
program, so notes talk to it in python blocks or with curl; its address is in OPENSEARCH_URL.
With "big" the CSV files of the big shop are linked as big_shop/.

Tried with the minimal distribution 3.10.1, which has no plugins and no login:
https://artifacts.opensearch.org/releases/core/opensearch/3.10.1/opensearch-min-3.10.1-linux-x64.tar.gz
(compare the .sha512 file, unpack). The program "opensearch" in bin is found through DB_BIN. It
brings its own Java.
"""

import os
import shutil
import subprocess
from pathlib import Path

import engines

URL = "http://127.0.0.1:9200"
SETTINGS = """
cluster.name: shop
node.name: node-1
path.data: {folder}/data
path.logs: {folder}/logs
network.host: 127.0.0.1
http.port: 9200
discovery.type: single-node
cluster.routing.allocation.disk.threshold_enabled: false
"""


class OpenSearch(engines.Engine):
    data = None

    def start(self):
        home = Path(engines.program("opensearch")).resolve().parent.parent
        config = self.folder / "config"
        shutil.copytree(home / "config", config)
        (config / "opensearch.yml").write_text(SETTINGS.format(folder=self.folder), encoding="utf-8")
        options = config / "jvm.options"  # without the files that would go into the program's own folder
        lines = options.read_text(encoding="utf-8").splitlines(keepends=True)
        options.write_text(
            "".join(line for line in lines if "logs/" not in line and "HeapDump" not in line),
            encoding="utf-8",
        )
        environment = {
            **os.environ,
            "OPENSEARCH_PATH_CONF": str(config),
            "OPENSEARCH_JAVA_OPTS": "-Xms512m -Xmx512m",
            "OPENSEARCH_JAVA_HOME": str(home / "jdk"),
        }
        with open(self.folder / "opensearch.log", "w") as log:
            self.server = subprocess.Popen(
                [home / "bin/opensearch"], stdout=log, stderr=log, cwd=self.folder, env=environment
            )
        health = f"{URL}/_cluster/health?wait_for_status=yellow&timeout=1s"
        self.wait_until_ready(["curl", "--silent", "--fail", health], seconds=180)

    def load_big(self, folder):
        """The CSV files are linked as big_shop."""
        (self.folder / "big_shop").symlink_to(folder)

    def environment(self):
        return {"OPENSEARCH_URL": URL}


ENGINES = {"opensearch": OpenSearch}
