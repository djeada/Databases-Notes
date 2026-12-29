#!/usr/bin/env python3
"""Run the examples in the notes against real databases and compare the output.

    python tools/run_examples.py                       # check every note
    python tools/run_examples.py deadlock 05_storage   # notes whose path contains one of these
    python tools/run_examples.py --write deadlock      # fill in the real output

A comment in the note, invisible for the reader, says where the following blocks run:

    <!-- run: postgres -->            sqlite, postgres, mysql, redis, mongo, python, or no
    <!-- run: postgres varies: time number -->      things that differ from run to run
    <!-- run: postgres varies: /cost=\\S+/ -->       or a regular expression

Every note starts with new databases that hold the bookshop of examples/shop.sql. With
"big" after the engine (<!-- run: postgres big -->) it is the shop of examples/big_shop.py
with a million orders; Python code finds its CSV files in the folder big_shop. If
examples/<folder>/<note>.<engine>.sql exists, it runs next. Coming back to an engine
later in the note finds its data as they were left.

    ```sql, ```javascript or ```python   one or more statements, run in the main session. The
                                         ```text block right after it holds the output. Without
                                         such a block the statements must work without an error.
    ```text beginning with "A> "         several sessions, A and B (and C). The output stands
                                         below each statement. "(B waits)" and "(B goes on)"
                                         appear where a session has to wait for another.
                                         "redis> " is a session too.
    ```console                           shell commands after "$ ", in the scratch folder

Python code and "python -m name" find the modules in examples/<folder of the note>/.

A line "..." in the output stands for any number of lines. The examples run in a sandbox
(bubblewrap) with a private network, in which only the scratch folder can be written.
"""

import concurrent.futures as cf
import hashlib
import importlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import engines

for extra in sorted((ROOT / "tools").glob("engine_*.py")):  # one file for each further database
    engines.ENGINES.update(importlib.import_module(extra.stem).ENGINES)

TOKEN = re.compile(
    r"^<!-- run: (?P<run>.*?) -->$|^```(?P<lang>\w*)\n(?P<body>.*?)^```$", re.DOTALL | re.MULTILINE
)
PROMPT = re.compile(r"^([A-C]|redis)> (.*)$")
VARIES = {
    "time": r"\b(\d{4}-\d\d-\d\d[ T])?\d{1,2}:\d\d(:\d\d)?(\.\d+)?(\+\d\d|Z)?",
    "hex": r"\b(0x)?(?=[0-9a-fA-F]*[0-9])[0-9a-fA-F]{6,}\b",
    "lsn": r"\b[0-9A-F]+/[0-9A-F]+\b",
    "number": r"\d+([.,]\d+)*",
}


def parse(text, big=None):
    """The blocks of a note that are run: dicts with kind, engine, code, expected output, position.
    The names of engines that need the big shop are added to the set big."""
    big = set() if big is None else big
    blocks, engine, varies, previous = [], "no", "", None
    for token in TOKEN.finditer(text):
        if token["run"] is not None:
            engine, _, rest = token["run"].partition(" ")
            if re.match(r"big\b", rest):
                big.add(engine)
            varies = rest.partition("varies:")[2].strip()
            if engine not in engines.ENGINES and engine != "no":
                raise ValueError(f"unknown engine: {engine}")
            previous = None
            continue
        lang, body = token["lang"], token["body"].rstrip("\n")
        block = {
            "engine": engine,
            "varies": varies,
            "code": body,
            "expected": None,
            "span": token.span("body"),
        }
        follows = previous and text[previous["end"] : token.start()].strip() == ""
        if engine == "no":
            previous = None
        elif lang == "text" and PROMPT.match(body.split("\n")[0]):
            blocks.append(block | {"kind": "sessions"})
            previous = None
        elif lang == "text" and follows:
            previous |= {"expected": body, "span": token.span("body")}
            previous = None
        elif lang in ("sql", "javascript", "python"):
            blocks.append(block | {"kind": "python" if lang == "python" else "main", "end": token.end()})
            previous = blocks[-1]
        elif lang == "console":
            blocks.append(block | {"kind": "console"})
            previous = None
        else:
            previous = None
    return blocks


def steps(body, prompt):
    """Split a transcript into [session, statement] pairs, without the output."""
    result, complete = [], True
    for line in body.split("\n"):
        match = prompt.match(line)
        if match:
            result.append([match[1], match[2]])
            complete = match[1] == "redis" or match[2].rstrip().endswith(";") or match[2].startswith("\\")
        elif not complete:  # a statement goes on until its semicolon
            result[-1][1] += "\n" + line
            complete = line.rstrip().endswith(";")
    return result


def big_shop():
    """The folder with the CSV files. They are written once, outside the sandbox."""
    script = ROOT / "examples" / "big_shop.py"
    version = hashlib.sha256(script.read_bytes()).hexdigest()[:12]
    cache = Path(os.environ.get("BIG_SHOP") or Path.home() / ".cache" / "databases-notes")
    folder = cache / f"big_shop-{version}"
    if not folder.exists():
        cache.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=cache) as part:
            subprocess.run([sys.executable, script, Path(part) / "shop"], check=True)
            if not folder.exists():
                (Path(part) / "shop").rename(folder)
    return folder


class Note:
    """The running engines and sessions of one note."""

    def __init__(self, path, folder, big):
        self.path, self.folder, self.big = path, Path(folder), big
        self.engines, self.sessions, self.pythons = {}, {}, {}

    def engine(self, name):
        if name not in self.engines:
            folder = self.folder / name
            folder.mkdir()
            self.engines[name] = engine = engines.ENGINES[name](folder)
            engine.start()
            if name in self.big:
                engine.load_big(big_shop())
            elif engine.data:
                engine.load(ROOT / "examples" / "shop.sql")
            extra = ROOT / "examples" / self.path.parent.name / f"{self.path.stem}.{name}.sql"
            if extra.exists():
                engine.load(extra)
        return self.engines[name]

    def session(self, engine, name):
        if (engine, name) not in self.sessions:
            self.sessions[engine, name] = engines.Session(self.engine(engine), name)
        return self.sessions[engine, name]

    def run(self, block):
        name = block["engine"]
        if block["kind"] == "main":
            return self.session(name, "main").run(block["code"])
        if block["kind"] == "python":
            if name not in self.pythons:
                self.pythons[name] = engines.Python(
                    self.folder / name,
                    {**self.engine(name).environment(), "PYTHONPATH": engines.python_path(self.path)},
                )
            return self.pythons[name].run(block["code"])
        if block["kind"] == "console":
            return self.console(block)
        lines = []
        for session, statement in steps(block["code"], PROMPT):
            client = self.session(name, session)
            if client.waiting:
                raise ValueError(f"session {session} still waits and cannot run: {statement}")
            lines.append(f"{session}> {statement}")
            output = client.run(statement, may_wait=True)
            lines += [f"({session} waits)"] if output is None else [output] if output else []
            others = [s for (engine, _), s in self.sessions.items() if engine == name and s.waiting]
            for other in sorted(others, key=lambda s: s.since):  # locks are granted in this order
                if other is not client and (output := other.read(1.0)) is not None:
                    lines += [f"({other.name} goes on)"] + ([output] if output else [])
        # a session that waited at the end may have gone on by itself, for example after a deadlock
        return "\n".join(lines)

    def console(self, block):
        engine = self.engine(block["engine"])
        environment = {
            **os.environ,
            **engine.environment(),
            "PATH": f"{Path(engines.PYTHON).parent}:{engines.SEARCH.strip(':')}",
            "PYTHONPATH": engines.python_path(self.path),
            "LC_ALL": "C.UTF-8",
        }
        lines = []
        for _, command in steps_console(block["code"]):
            done = subprocess.run(
                ["bash", "-c", command],
                cwd=engine.folder,
                env=environment,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                text=True,
                timeout=300,
            )
            lines.append("$ " + command.replace("\n", "\n> "))
            output = "\n".join(line.rstrip() for line in done.stdout.split("\n")).strip("\n")
            lines += [output] if output else []
        return "\n".join(lines)

    def close(self):
        for client in [*self.sessions.values(), *self.pythons.values()]:
            client.close()
        for engine in self.engines.values():
            engine.stop()


def steps_console(body):
    result = []
    for line in body.split("\n"):
        if line.startswith("$ "):
            result.append(["$", line[2:]])
        elif re.match(r"> |>$", line) and result:
            result[-1][1] += "\n" + line[2:]
    return result


def masks(varies):
    patterns = [re.compile(p) for p in re.findall(r"/(.+?)/(?= |$)", varies)]
    names = re.sub(r"/(.+?)/(?= |$)", "", varies).split()
    if set(names) - set(VARIES):
        raise ValueError(f"unknown: varies: {names}")
    return patterns + [re.compile(VARIES[n]) for n in VARIES if n in names]


def shape(line, patterns):
    for pattern in patterns:
        line = pattern.sub("\N{BULLET}", line)
    return re.sub(r"-{3,}", "---", re.sub(r"\s+", " ", line)).strip() if patterns else line.rstrip()


def matches(expected, actual, varies):
    patterns = masks(varies)
    want = ["..." if line.strip() == "..." else shape(line, patterns) for line in expected.split("\n")]
    have = [shape(line, patterns) for line in actual.split("\n")]
    reachable = {0}  # how many lines of the output may have been used up so far
    for line in want:
        if line == "...":
            reachable = set(range(min(reachable), len(have) + 1)) if reachable else set()
        else:
            reachable = {i + 1 for i in reachable if i < len(have) and have[i] == line}
    return len(have) in reachable


def inside(path):
    """Run all blocks of a note (called in the sandbox) and print their outputs as JSON."""
    with tempfile.TemporaryDirectory(dir=os.environ["SCRATCH"]) as folder:
        big, outputs = set(), []
        blocks = parse(path.read_text(encoding="utf-8"), big)
        note = Note(path, folder, big)
        try:
            for block in blocks:
                try:
                    outputs.append(note.run(block))
                except (TimeoutError, ValueError) as error:
                    outputs.append({"failed": f"{error}\n{block['code'][:300]}"})
                    break
        finally:
            note.close()
    print(json.dumps(outputs))


def sandbox(path, big):
    environment = {**os.environ, "BIG_SHOP": str(big_shop().parent)} if big else None
    with tempfile.TemporaryDirectory(prefix="notes-") as scratch:
        done = subprocess.run(
            ["bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp"]
            + ["--bind", scratch, "/tmp/s", "--unshare-net", "--unshare-pid", "--die-with-parent"]
            + ["--setenv", "HOME", "/tmp/s", "--setenv", "SCRATCH", "/tmp/s", "--chdir", "/tmp/s"]
            + [sys.executable, __file__, "--inside", path],
            capture_output=True,
            text=True,
            env=environment,
        )
    if done.returncode:
        raise RuntimeError(done.stderr.strip()[-2000:])
    return json.loads(done.stdout.split("\n")[-2])


def check(path, write=False):
    """Returns the number of blocks and a list of problems."""
    text = path.read_text(encoding="utf-8")
    big = set()
    blocks = parse(text, big)
    if not blocks:
        return 0, []
    problems, changes = [], []
    for block, output in zip(blocks, sandbox(path, big)):
        first = block["code"].split("\n")[0][:80]
        if isinstance(output, dict):
            problems.append(output["failed"])
            break
        expected = block["code"] if block["kind"] in ("sessions", "console") else block["expected"]
        if expected is None:
            if re.search(r"^(ERROR|\w+ error|\w*Error)\b", output, re.MULTILINE):
                problems.append(f"{first}\n    fails, but the note shows no output:\n{output}")
        elif not matches(expected, output, block["varies"]):
            changes.append((block["span"], output))
            problems.append(f"{first}\n--- in the note\n{expected}\n--- now\n{output}")
    if write:
        for (start, end), output in reversed(changes):
            text = text[:start] + output + "\n" + text[end:]
        path.write_text(text, encoding="utf-8")
    return len(blocks), problems


def main():
    arguments = sys.argv[1:]
    if arguments[:1] == ["--inside"]:
        return inside(Path(arguments[1]))
    write = "--write" in arguments
    names = [a for a in arguments if not a.startswith("--")]
    notes = [Path(n).resolve() for n in names if n.endswith(".md")] or [
        note
        for note in sorted((ROOT / "notes").rglob("*.md"))
        if not names or any(n in str(note.relative_to(ROOT)) for n in names)
    ]
    failed = total = 0
    with cf.ThreadPoolExecutor(int(os.environ.get("JOBS", "2"))) as pool:
        futures = {pool.submit(check, note, write): note for note in notes}
        for future in cf.as_completed(futures):
            name = futures[future].stem
            try:
                count, problems = future.result()
            except Exception as error:  # report it and go on with the other notes
                count, problems = 0, [f"{type(error).__name__}: {error}"]
            total += count
            failed += len(problems)
            if count or problems:
                print(f"{name}: {count} blocks, {len(problems)} {'changed' if write else 'different'}")
            for problem in problems:
                print("  " + problem.replace("\n", "\n  "))
    print(f"{total} blocks run, {failed} {'changed' if write else 'different'}")
    return failed > 0 and not write


if __name__ == "__main__":
    sys.exit(main())
