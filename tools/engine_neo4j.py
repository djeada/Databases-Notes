"""Neo4j for tools/run_examples.py: <!-- run: neo4j --> or <!-- run: neo4j big -->

One server with a heap of 1 GB and no password, and cypher-shell as the client. A note without
"big" starts with an empty graph or brings examples/<folder>/<note>.neo4j.sql (with Cypher in it).
With "big" the graph holds the shop of examples/big_shop.py:

    (:Customer {customer_id, name})-[:PLACED]->(:Order {order_id, order_date, status})
    (:Order)-[:CONTAINS {quantity, unit_price_cents}]->(:Product {product_id, title, price_cents, stock})

and a constraint with an index on every number. cypher-shell and neo4j-admin can be used in
console blocks. cypher-shell reads its whole input before it answers, so each block of statements
gets a cypher-shell of its own, and :param or :begin end with the block.

Tried with Neo4j Community 2026.11.0 from https://neo4j.com/deployment-center/ (unpack, compare
the checksum), which needs Java 21. The folder is found through its program "neo4j" in DB_BIN; a
link to it is enough.
"""

import os
import re
import shutil
import subprocess
from pathlib import Path

import engines

CLIENT = f"""
statements=
while IFS= read -r line; do
    if [ "$line" = {engines.MARK} ]; then
        printf '%s' "$statements" | cypher-shell --format verbose --fail-at-end --history disable
        statements=
        echo {engines.MARK}
    else
        statements+=$line$'\\n'
    fi
done
"""
KEYS = {"Customer": "customer_id", "Order": "order_id", "Product": "product_id"}


class Neo4j(engines.Engine):
    data = None
    mark = engines.MARK

    def start(self):
        self.home = Path(engines.program("neo4j")).resolve().parent.parent
        engines.SEARCH = f"{self.home}/bin:{engines.SEARCH}"
        conf = self.folder / "conf"
        shutil.copytree(self.home / "conf", conf)
        settings = {
            "server.directories.data": self.folder / "data",
            "server.directories.logs": self.folder / "logs",
            "server.directories.run": self.folder / "run",
            "server.directories.import": self.folder,
            "server.memory.heap.initial_size": "1g",
            "server.memory.heap.max_size": "1g",
            "server.memory.pagecache.size": "512m",
            "server.default_listen_address": "127.0.0.1",
            "dbms.security.auth_enabled": "false",
            "dbms.usage_report.enabled": "false",
        }
        text = (conf / "neo4j.conf").read_text(encoding="utf-8")
        text = re.sub(r"^(server\.directories\.import=|.*AlwaysPreTouch).*\n", "", text, flags=re.MULTILINE)
        text += "".join(f"{name}={value}\n" for name, value in settings.items())
        (conf / "neo4j.conf").write_text(text, encoding="utf-8")
        os.environ["NEO4J_CONF"] = str(conf)
        self.launch()

    def launch(self):
        with open(self.folder / "neo4j.log", "a") as log:
            self.server = subprocess.Popen([self.home / "bin/neo4j", "console"], stdout=log, stderr=log)
        self.wait_until_ready([self.home / "bin/cypher-shell", "RETURN 1;"], seconds=120)

    def stop(self):
        self.server.terminate()
        self.server.wait(60)

    def load_big(self, folder):
        """Turn the CSV files into nodes and relationships with the bulk importer."""
        self.stop()
        source = self.folder / "import"
        source.mkdir()
        headers = {
            "customers": "customer_id:ID(Customer){label:Customer},name,:IGNORE",
            "products": "product_id:ID(Product){label:Product},title,price_cents:int,stock:int",
            "orders": "order_id:ID(Order){label:Order},:IGNORE,order_date:date,status",
            "placed": ":END_ID(Order),:START_ID(Customer),:IGNORE,:IGNORE",
            "order_items": ":START_ID(Order),:IGNORE,:END_ID(Product),quantity:int,unit_price_cents:int",
        }
        files = {}
        for name, header in headers.items():
            (source / f"{name}.csv").write_text(header + "\n", encoding="utf-8")
            rows = source / f"{name}_rows.csv"
            with open(folder / f"{'orders' if name == 'placed' else name}.csv", encoding="utf-8") as file:
                next(file)
                with open(rows, "w", encoding="utf-8") as target:
                    shutil.copyfileobj(file, target)
            files[name] = f"{source}/{name}.csv,{rows}"
        engines.call(
            [
                self.home / "bin/neo4j-admin",
                *("database", "import", "full", "neo4j", "--overwrite-destination", "--id-type=integer"),
                f"--nodes=Customer={files['customers']}",
                f"--nodes=Product={files['products']}",
                f"--nodes=Order={files['orders']}",
                f"--relationships=PLACED={files['placed']}",
                f"--relationships=CONTAINS={files['order_items']}",
            ]
        )
        self.launch()
        lines = [
            f"CREATE CONSTRAINT FOR (n:{label}) REQUIRE n.{key} IS UNIQUE;" for label, key in KEYS.items()
        ]
        engines.call(
            [self.home / "bin/cypher-shell"], input="\n".join([*lines, "CALL db.awaitIndexes(300);"])
        )

    def client(self):
        return ["env", f"PATH={engines.SEARCH}", "bash", "-c", CLIENT]

    def tidy(self, text):
        """Without the times, and of a plan only the columns that are the same in every run."""
        text = re.sub(r"^ready to start consuming query after .*\n", "", text, flags=re.MULTILINE)
        text = re.sub(r"^\+-+\+\n\| Plan  .*\n(.*\n){3}", "", text, flags=re.MULTILINE)
        text = re.sub(r"^(Cypher|Planner|Runtime|Runtime version) \S+\n\n", "", text, flags=re.MULTILINE)
        text = re.sub(r", total allocated memory: \d+$", "", text, flags=re.MULTILINE)
        lines, cut = [], None
        for line in text.split("\n"):
            if line.startswith("| Operator "):
                cut = re.search(r".*(DB Hits|Estimated Rows) \|", line).end()  # EXPLAIN has no hits
                lines[-1] = lines[-1][:cut]
            if cut and line.startswith(("|", "+")):
                line = line[:cut]
                if re.match(r"\|[ |]*\+-", line):
                    continue
            else:
                cut = None
            lines.append(line)
        return super().tidy(re.sub(r"\n{3,}", "\n\n", "\n".join(lines)))

    def environment(self):
        return {"NEO4J_CONF": str(self.folder / "conf"), "NEO4J_URI": "bolt://127.0.0.1:7687"}


ENGINES = {"neo4j": Neo4j}
