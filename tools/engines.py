"""Start database servers in a scratch folder and talk to them through their own clients.

Nothing here needs root. Each server keeps its files in the scratch folder and is stopped
at the end. The programs are looked up on the PATH and in the folders of DB_BIN
(separated by colons).
"""

import json
import os
import re
import selectors
import shutil
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MARK = "__end_of_statement__"
SEARCH = os.environ.get("DB_BIN", "") + ":" + os.environ.get("PATH", "")
PYTHON = os.environ.get("NOTE_PYTHON") or shutil.which("python3")
PGOPTIONS = ["-c", "listen_addresses=127.0.0.1", "-c", "timezone=UTC", "-c", "log_timezone=UTC"]


def program(name):
    path = shutil.which(name, path=SEARCH)
    if not path:
        raise FileNotFoundError(f"{name} is not installed; add its folder to DB_BIN")
    return path


def python_path(note):
    return f"{ROOT}/examples/{note.parent.name}:{ROOT}/examples:{ROOT}/tools"


def call(command, **options):
    done = subprocess.run(command, capture_output=True, text=True, **options)
    if done.returncode:
        raise RuntimeError(f"{command[0]} failed:\n{done.stdout}{done.stderr}")
    return done.stdout


class Session:
    """One client process. Statements go in, their output comes back as text."""

    def __init__(self, engine, name=""):
        self.engine, self.name = engine, name
        self.buffer, self.waiting = b"", False
        self.process = subprocess.Popen(
            ["stdbuf", "-oL", *engine.client()],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            cwd=engine.folder,
        )
        os.set_blocking(self.process.stdout.fileno(), False)
        self.selector = selectors.DefaultSelector()
        self.selector.register(self.process.stdout, selectors.EVENT_READ)
        self.run(engine.greeting)

    def run(self, statement, patience=120.0, may_wait=False):
        """The output of the statement, or None if it waits for another session."""
        self.process.stdin.write((statement.rstrip() + "\n" + self.engine.mark + "\n").encode())
        self.process.stdin.flush()
        self.waiting, self.since = True, time.monotonic()
        return self.read(1.5 if may_wait else patience, may_wait)

    def read(self, patience, may_wait=True):
        """The output, or None if there is none yet and the server has nothing to do but wait."""
        end = time.monotonic() + patience
        latest, idle = end + 60, False
        while not (found := self.engine.end.search(self.buffer)):
            left = end - time.monotonic()
            if left <= 0:
                if may_wait and not idle and time.monotonic() < latest:
                    idle = not self.engine.at_work()  # then look once more: it may just have ended
                    end = time.monotonic() + 0.5
                    continue
                if may_wait:
                    return None
                raise TimeoutError(f"no answer after {patience:.0f} s")
            if self.selector.select(left):
                chunk = self.process.stdout.read()
                if chunk == b"":
                    self.waiting = False
                    text, self.buffer = self.buffer, b""
                    return self.engine.tidy(text.decode())
                self.buffer += chunk or b""
        text, self.buffer = self.buffer[: found.start()], self.buffer[found.end() :]
        self.waiting = False
        return self.engine.tidy(text.decode())

    def close(self):
        self.process.stdin.close()
        try:
            self.process.wait(3)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()


class Engine:
    greeting = ""
    data = "sql"
    end = re.compile(rb"^.*" + MARK.encode() + rb".*\n", re.MULTILINE)

    def __init__(self, folder):
        self.folder = Path(folder)
        self.server = None

    def start(self):
        pass

    def stop(self):
        if self.server:
            self.server.terminate()
            self.server.wait(30)

    def environment(self):
        """Variables for shell commands and Python code in the note."""
        return {}

    def at_work(self):
        """Does a statement run that is slow, but does not wait for another session?"""
        return False

    def tidy(self, text):
        lines = [line.rstrip() for line in text.split("\n")]
        return "\n".join(lines).strip("\n")

    def load(self, path):
        """Run a file of statements and fail on the first error."""
        session = Session(self)
        output = session.run(path.read_text(encoding="utf-8"))
        session.close()
        if re.search(r"error", output, re.IGNORECASE):
            raise RuntimeError(f"{path.name}: {output}")

    def load_big(self, folder):
        """The tables of shop.sql with the rows of the CSV files."""
        schema = (ROOT / "examples" / "shop.sql").read_text(encoding="utf-8")
        tables = re.findall(r"CREATE TABLE (\w+)", schema)
        script = self.folder / "big_shop.sql"
        script.write_text(schema.partition("INSERT INTO")[0] + self.copy(folder, tables), encoding="utf-8")
        self.load(script)

    def wait_until_ready(self, command, seconds=60):
        end = time.monotonic() + seconds
        while subprocess.run(command, capture_output=True).returncode:
            if time.monotonic() > end or (self.server and self.server.poll() is not None):
                raise RuntimeError(f"the server does not start, see {self.folder}")
            time.sleep(0.1)


class SQLite(Engine):
    greeting = ".mode box\n.nullvalue NULL\nPRAGMA foreign_keys = ON;"
    mark = f".print {MARK}"

    def client(self):
        return [program("sqlite3"), "-batch", "shop.db"]

    def tidy(self, text):
        # "Runtime error near line 7: ..." counts lines since the start of the client
        text = re.sub(r"^((\w+ )?error) near line \d+:", r"\1:", text, flags=re.MULTILINE | re.IGNORECASE)
        return super().tidy(text)

    def environment(self):
        return {"DATABASE_URL": f"sqlite:///{self.folder}/shop.db"}

    def copy(self, folder, tables):
        lines = ["PRAGMA foreign_keys = OFF;", "PRAGMA synchronous = OFF;"]
        lines += [f".import --csv --skip 1 {folder}/{table}.csv {table}" for table in tables]
        return "\n".join([*lines, "ANALYZE;"])


class Postgres(Engine):
    mark = f"\\echo {MARK}"

    def start(self):
        self.cluster = self.folder / "pgdata"
        call(
            [
                program("initdb"),
                "-D",
                self.cluster,
                "-U",
                "shop",
                "-A",
                "trust",
                "-E",
                "UTF8",
                "--locale=C.UTF-8",
            ]
        )
        options = [*PGOPTIONS, "-c", f"unix_socket_directories={self.folder}"]
        with open(self.folder / "postgres.log", "w") as log:
            self.server = subprocess.Popen(
                [program("postgres"), "-D", self.cluster, *options], stdout=log, stderr=log
            )
        self.wait_until_ready([program("pg_isready"), "-q", "-h", self.folder, "-U", "shop"])
        call([program("createdb"), "-h", self.folder, "-U", "shop", "shop"])

    def stop(self):
        self.server.send_signal(2)  # fast shutdown
        self.server.wait(60)

    def client(self):
        return [program("psql"), "-X", "-h", str(self.folder), "-U", "shop", "shop"]

    def at_work(self):
        query = """SELECT count(*) FROM pg_stat_activity
            WHERE backend_type = 'client backend' AND state = 'active' AND pid <> pg_backend_pid()
              AND coalesce(wait_event_type, '') NOT IN ('Lock', 'Timeout')
              AND coalesce(wait_event, '') <> 'SyncRep'"""
        done = subprocess.run([*self.client(), "-Atc", query], capture_output=True, text=True)
        return done.stdout.strip() not in ("", "0")

    def environment(self):
        return {
            "PGHOST": str(self.folder),
            "PGUSER": "shop",
            "PGDATABASE": "shop",
            "PGDATA": str(self.cluster),
            "DATABASE_URL": f"postgresql://shop@/shop?host={self.folder}",
        }

    def copy(self, folder, tables):
        # The large target on one column makes ANALYZE read the whole table instead of a random
        # sample, so that the estimates in the plans are the same in every run.
        lines = ["SET session_replication_role = replica;"]  # the CSV files hold no orphans
        for table in tables:
            key = "product_id" if table == "products" else f"{table.split('_')[0].rstrip('s')}_id"
            lines += [
                f"\\copy {table} FROM '{folder}/{table}.csv' WITH (FORMAT csv, HEADER)",
                f"ALTER TABLE {table} ALTER COLUMN {key} SET STATISTICS 10000;",
            ]
        return "\n".join([*lines, "VACUUM (ANALYZE, FREEZE);", "CHECKPOINT;"])


class MySQL(Engine):
    mark = f"DO '{MARK}';"
    end = re.compile(rb"-+\nDO '" + MARK.encode() + rb"'\n-+\n\nQuery OK.*\n\n")
    options = ["--no-defaults", "--mysqlx=OFF", "--innodb-buffer-pool-size=128M", "--bind-address=127.0.0.1"]

    def start(self):
        self.socket = self.folder / "mysql.sock"
        data = self.folder / "mysqldata"
        mysqld = program("mysqld")
        call([mysqld, "--no-defaults", "--initialize-insecure", f"--datadir={data}"])
        with open(self.folder / "mysql.log", "w") as log:
            self.server = subprocess.Popen(
                [
                    mysqld,
                    *self.options,
                    f"--datadir={data}",
                    f"--socket={self.socket}",
                    "--default-time-zone=+00:00",
                ],
                stdout=log,
                stderr=log,
            )
        admin = [program("mysqladmin"), "--no-defaults", "-uroot", f"--socket={self.socket}"]
        self.wait_until_ready([*admin, "ping"])
        call([*admin, "create", "shop"])

    def copy(self, folder, tables):
        lines = ["SET GLOBAL local_infile = 1;", "SET foreign_key_checks = 0, unique_checks = 0;"]
        for table in tables:
            lines.append(
                f"LOAD DATA LOCAL INFILE '{folder}/{table}.csv' INTO TABLE {table} "
                "FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '\"' IGNORE 1 LINES;"
            )
        return "\n".join([*lines, f"ANALYZE TABLE {', '.join(tables)};"])

    def client(self):
        login = ["--no-defaults", "-uroot", f"--socket={self.socket}", "shop"]
        return [program("mysql"), *login, "--table", "-vvv", "--force", "--unbuffered", "--local-infile=1"]

    def tidy(self, text):
        text = re.sub(r"^-{14}\n.*?\n-{14}\n", "", text, flags=re.MULTILINE | re.DOTALL)
        text = re.sub(r" \(\d+(\.\d+)? sec\)$", "", text, flags=re.MULTILINE)
        text = re.sub(r"^(ERROR \d+ \(\w+\)) at line \d+:", r"\1:", text, flags=re.MULTILINE)
        text = re.sub(r"\n{3,}", "\n\n", text)
        return super().tidy(re.sub(r"^Bye$", "", text, flags=re.MULTILINE))

    def environment(self):
        return {
            "MYSQL_UNIX_PORT": str(self.socket),
            "DATABASE_URL": f"mysql://root@localhost/shop?unix_socket={self.socket}",
        }


class Redis(Engine):
    data = None
    mark = f"ECHO {MARK}"

    def start(self):
        self.socket = self.folder / "redis.sock"
        options = ["--port", "6379", "--bind", "127.0.0.1", "--unixsocket", self.socket, "--dir", self.folder]
        with open(self.folder / "redis.log", "w") as log:
            self.server = subprocess.Popen([program("redis-server"), *options], stdout=log, stderr=log)
        self.wait_until_ready([program("redis-cli"), "-s", self.socket, "ping"])

    def client(self):
        return [program("redis-cli"), "-s", str(self.socket), "--no-raw"]

    def environment(self):
        return {"REDIS_URL": f"unix://{self.socket}"}


class Mongo(Engine):
    data = None
    mark = f'print("{MARK}")'

    def start(self):
        data = self.folder / "mongodata"
        data.mkdir()
        with open(self.folder / "mongo.log", "w") as log:
            command = [program("mongod"), "--dbpath", data, "--bind_ip", "127.0.0.1", "--replSet", "shop"]
            self.server = subprocess.Popen(
                [*command, "--wiredTigerCacheSizeGB", "0.25"], stdout=log, stderr=log
            )
        shell = [program("mongosh"), "--quiet", "--norc"]
        self.wait_until_ready([*shell, "--eval", "db.version()"])
        call([*shell, "--eval", "rs.initiate({_id: 'shop', members: [{_id: 0, host: '127.0.0.1:27017'}]})"])
        self.wait_until_ready([*shell, "--eval", "if (!db.hello().isWritablePrimary) quit(1)"])

    def client(self):
        return [program("mongosh"), "--quiet", "--norc", "mongodb://127.0.0.1:27017/shop?replicaSet=shop"]

    def tidy(self, text):
        # without a terminal mongosh prints its prompt in front of every answer
        text = re.sub(r"^(shop [^>\n]*> |\.\.\. |\| )+", "", text, flags=re.MULTILINE)
        return super().tidy(text)

    def environment(self):
        return {"MONGODB_URL": "mongodb://127.0.0.1:27017/shop?replicaSet=shop"}


class DuckDB(Engine):
    """DuckDB runs inside Python and has no server; the notes use it from Python code."""

    data = None

    def client(self):
        return ["cat"]

    def load_big(self, folder):
        (self.folder / "big_shop").symlink_to(folder)


ENGINES = {
    "sqlite": SQLite,
    "postgres": Postgres,
    "mysql": MySQL,
    "redis": Redis,
    "mongo": Mongo,
    "python": DuckDB,
}


class Python:
    """Runs the Python blocks of a note one after the other in one process."""

    worker = (
        "import contextlib, io, json, sys, traceback\n"
        "names = {'__name__': '__main__'}\n"
        "for line in sys.stdin:\n"
        "    out = io.StringIO()\n"
        "    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):\n"
        "        try:\n"
        "            exec(compile(json.loads(line), '<note>', 'exec'), names)\n"
        "        except BaseException as error:\n"
        "            print(traceback.format_exception_only(error)[-1].strip())\n"
        "    sys.__stdout__.write(json.dumps(out.getvalue()) + '\\n')\n"
        "    sys.__stdout__.flush()\n"
    )

    def __init__(self, folder, environment):
        self.process = subprocess.Popen(
            [PYTHON, "-c", self.worker],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
            cwd=folder,
            env={**os.environ, **environment},
        )

    def run(self, code):
        self.process.stdin.write(json.dumps(code) + "\n")
        self.process.stdin.flush()
        answer = self.process.stdout.readline()
        return "\n".join(line.rstrip() for line in json.loads(answer).split("\n")).strip("\n")

    def close(self):
        self.process.stdin.close()
        self.process.wait(10)
