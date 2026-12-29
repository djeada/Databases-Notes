"""ClickHouse for tools/run_examples.py: <!-- run: clickhouse -->

One server with at most 2 GB of memory. It has to count only its own: by default it takes the
number of its control group, in which everything else that runs in the same terminal is included,
and then it refuses to work although it needs only 150 MB itself.

The dialect differs from shop.sql, so a note creates its own tables, or brings
examples/<folder>/<note>.clickhouse.sql. With "big" the CSV files of the big shop are linked as
big_shop/ and can be read with file('big_shop/orders.csv').

The client of ClickHouse reads its whole input before it begins, which does not suit a session.
This file is therefore also a small client for the HTTP interface. Below the answer it prints
what the server reports about the work: the rows and bytes it had to read. In console blocks
"clickhouse client" works as usual.

Tried with 26.8.79.8 LTS: clickhouse-common-static-26.8.79.8-amd64.tgz of the release at
https://github.com/ClickHouse/ClickHouse/releases (compare the .sha512 file, unpack). The program
"clickhouse" in usr/bin is found through DB_BIN.
"""

import json
import re
import subprocess
import sys
import urllib.error
import urllib.request
import uuid

HTTP, TCP, HOST = 8123, 9000, "127.0.0.1"
CONFIG = """
logger: {{level: warning, log: "{folder}/clickhouse.log", errorlog: "{folder}/clickhouse.err"}}
listen_host: 127.0.0.1
http_port: 8123
tcp_port: 9000
path: "{folder}/clickhouse/"
tmp_path: "{folder}/clickhouse/tmp/"
user_files_path: "{folder}/"
max_server_memory_usage: 2000000000
memory_worker_use_cgroup: false
mark_cache_size: 100000000
timezone: UTC
default_profile: default
default_database: default
profiles: {{default: {{max_threads: 4, max_memory_usage: 1500000000,
  output_format_pretty_row_numbers: 0, output_format_pretty_color: 0}}}}
users: {{default: {{password: "", networks: {{ip: "::/0"}}, profile: default, quota: default, access_management: 1}}}}
quotas: {{default: {{}}}}
query_log: {{database: system, table: query_log, flush_interval_milliseconds: 1000}}
part_log: {{database: system, table: part_log, flush_interval_milliseconds: 1000}}
"""


def split(text):
    """The statements of a text. A semicolon inside quotes or a comment does not end one."""
    parts = re.findall(r"(?:'(?:[^'\\]|\\.)*'|--[^\n]*|[^;'])+;?", text)
    return [part.strip().rstrip(";") for part in parts if re.sub(r"--[^\n]*", "", part).strip(" \n;")]


def number(count):
    for size, name in ((10**9, "G"), (10**6, "M"), (10**3, "k")):
        if count >= size:
            return f"{count / size:.2f} {name}B"
    return f"{count} B"


def ask(statement, session):
    address = (
        f"http://{HOST}:{HTTP}/?database=shop&session_id={session}"
        "&default_format=PrettyCompactMonoBlock&wait_end_of_query=1"
    )
    try:
        with urllib.request.urlopen(address, statement.encode()) as answer:
            text = answer.read().decode()
            work = json.loads(answer.headers["X-ClickHouse-Summary"])
    except urllib.error.HTTPError as error:
        return re.sub(r" \(version [^)]*\)+$", "", error.read().decode().strip()) + "\n"
    if re.match(r"\s*(SELECT|WITH)\b", statement, re.IGNORECASE):
        rows, size = int(work["read_rows"]), int(work["read_bytes"])
        text += f"read: {rows:,} rows, {number(size)}\n"
    return text or "Ok.\n"


def client():
    session, waiting = uuid.uuid4(), ""
    for line in sys.stdin:
        if line.startswith("\\echo "):
            answers = [ask(statement, session) for statement in split(waiting)]
            print("\n".join(answers) + line[6:], end="", flush=True)
            waiting = ""
        else:
            waiting += line


if __name__ == "__main__":
    client()
else:
    import engines

    class ClickHouse(engines.Engine):
        data = None
        mark = f"\\echo {engines.MARK}"

        def start(self):
            config = self.folder / "clickhouse.yaml"
            config.write_text(CONFIG.format(folder=self.folder), encoding="utf-8")
            program = engines.program("clickhouse")
            with open(self.folder / "clickhouse.out", "w") as log:
                self.server = subprocess.Popen(
                    [program, "server", f"--config-file={config}"], stdout=log, stderr=log, cwd=self.folder
                )
            ask_client = [program, "client", "--host", HOST, "--query"]
            self.wait_until_ready([*ask_client, "SELECT 1"], seconds=180)
            engines.call([*ask_client, "CREATE DATABASE shop"])

        def load_big(self, folder):
            """The CSV files are linked as big_shop; the note creates its own tables."""
            (self.folder / "big_shop").symlink_to(folder)

        def client(self):
            return [sys.executable, __file__]

    ENGINES = {"clickhouse": ClickHouse}
