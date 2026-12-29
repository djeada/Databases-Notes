"""Store one tree in four shapes and count what reading and changing it costs.

The tree has nine levels, and every node above the last level has four children: 87,381 nodes.
Run with: python -m tree_shapes
"""

import sqlite3
import time

FAN_OUT, LEVELS = 4, 9
NODES = sum(FAN_OUT**level for level in range(LEVELS))
ROOT = 1
BRANCH, OLD_PARENT, NEW_PARENT = 30, 8, 21  # the branch has 1,365 nodes
LEAF = 50_000  # gets a child


def parent_of(node):
    """Nodes are numbered level by level: 1, then 2 to 5, then 6 to 21, and so on."""
    return None if node == ROOT else (node + FAN_OUT - 2) // FAN_OUT


def ancestors(node):
    """The way from the node up to the root, the node included."""
    while node:
        yield node
        node = parent_of(node)


def intervals():
    """Number every node when it is entered and when it is left."""
    left, right, counter = {}, {}, 0
    stack = [(ROOT, False)]
    while stack:
        node, done = stack.pop()
        counter += 1
        if done:
            right[node] = counter
            continue
        left[node] = counter
        stack.append((node, True))
        first = FAN_OUT * (node - 1) + 2
        if first <= NODES:
            stack.extend((child, False) for child in reversed(range(first, first + FAN_OUT)))
    return [(node, left[node], right[node]) for node in range(1, NODES + 1)]


def path_of(node):
    return "/" + "".join(f"{n}/" for n in reversed(list(ancestors(node))))


def parent(db):
    db.execute("CREATE TABLE tree (id INTEGER PRIMARY KEY, parent_id INTEGER)")
    db.execute("CREATE INDEX by_parent ON tree (parent_id)")
    db.executemany("INSERT INTO tree VALUES (?, ?)", ((n, parent_of(n)) for n in range(1, NODES + 1)))
    below = """WITH RECURSIVE below (id) AS (
                   VALUES (?) UNION ALL SELECT t.id FROM below AS b JOIN tree AS t ON t.parent_id = b.id)
               SELECT id FROM below"""
    add = [f"INSERT INTO tree VALUES (100000, {LEAF})"]
    move = [f"UPDATE tree SET parent_id = {NEW_PARENT} WHERE id = {BRANCH}"]
    return below, (BRANCH,), add, move


def path(db):
    db.execute("CREATE TABLE tree (id INTEGER PRIMARY KEY, path TEXT NOT NULL UNIQUE)")
    db.executemany("INSERT INTO tree VALUES (?, ?)", ((n, path_of(n)) for n in range(1, NODES + 1)))
    old, new = path_of(BRANCH), f"{path_of(NEW_PARENT)}{BRANCH}/"
    inside = f"path >= '{old}' AND path < '{old[:-1]}0'"  # 0 is the character after /
    add = [f"INSERT INTO tree VALUES (100000, '{path_of(LEAF)}100000/')"]
    move = [f"UPDATE tree SET path = '{new}' || substr(path, {len(old) + 1}) WHERE {inside}"]
    return f"SELECT id FROM tree WHERE {inside}", (), add, move


def interval(db):
    db.execute("CREATE TABLE tree (id INTEGER PRIMARY KEY, lft INTEGER NOT NULL, rgt INTEGER NOT NULL)")
    db.execute("CREATE INDEX by_left ON tree (lft)")
    rows = intervals()
    db.executemany("INSERT INTO tree VALUES (?, ?, ?)", rows)
    _, left, right = rows[BRANCH - 1]
    end = rows[NEW_PARENT - 1][2]  # the branch goes in just before this number
    width = right - left + 1
    leaf_end = rows[LEAF - 1][2]
    below = f"SELECT id FROM tree WHERE lft BETWEEN {left} AND {right}"
    add = [
        f"UPDATE tree SET lft = lft + 2 * (lft > {leaf_end}), rgt = rgt + 2 WHERE rgt >= {leaf_end}",
        f"INSERT INTO tree VALUES (100000, {leaf_end}, {leaf_end + 1})",
    ]

    def moved(column):
        return (
            f"CASE WHEN {column} BETWEEN {left} AND {right} THEN {column} + {end - 1 - right} "
            f"WHEN {column} > {right} AND {column} < {end} THEN {column} - {width} ELSE {column} END"
        )

    move = [f"UPDATE tree SET lft = {moved('lft')}, rgt = {moved('rgt')} WHERE rgt >= {left} AND lft < {end}"]
    return below, (), add, move


def pairs(db):
    db.execute("CREATE TABLE tree (id INTEGER PRIMARY KEY)")
    db.execute(
        "CREATE TABLE reach (above INTEGER, below INTEGER, depth INTEGER, PRIMARY KEY (above, below)) WITHOUT ROWID"
    )
    db.executemany("INSERT INTO tree VALUES (?)", ((n,) for n in range(1, NODES + 1)))
    reach = ((a, n, depth) for n in range(1, NODES + 1) for depth, a in enumerate(ancestors(n)))
    db.executemany("INSERT INTO reach VALUES (?, ?, ?)", reach)
    db.execute("CREATE INDEX by_below ON reach (below, depth)")
    add = [
        "INSERT INTO tree VALUES (100000)",
        "INSERT INTO reach VALUES (100000, 100000, 0)",
        f"INSERT INTO reach SELECT above, 100000, depth + 1 FROM reach WHERE below = {LEAF}",
    ]
    inside = f"(SELECT below FROM reach WHERE above = {BRANCH})"
    move = [
        f"DELETE FROM reach WHERE below IN {inside} AND above NOT IN {inside}",
        f"""INSERT INTO reach SELECT a.above, b.below, a.depth + 1 + b.depth FROM reach AS a CROSS JOIN reach AS b
            WHERE a.below = {NEW_PARENT} AND b.above = {BRANCH}""",
    ]
    return "SELECT below FROM reach WHERE above = ?", (BRANCH,), add, move


def fastest(db, query, values):
    """The best of 20 runs, in milliseconds."""
    best = float("inf")
    for _ in range(20):
        start = time.perf_counter()
        rows = db.execute(query, values).fetchall()
        best = min(best, time.perf_counter() - start)
    return len(rows), 1000 * best


def written(db, statements):
    """Rows inserted, updated and deleted by the statements; the change is taken back afterwards."""
    before = db.total_changes
    db.execute("BEGIN")
    for statement in statements:
        db.execute(statement)
    count = db.total_changes - before
    db.execute("ROLLBACK")
    return count


def branch_after_move(db, query, values, move):
    """The number of nodes in the branch after it was moved, as a check of the shape."""
    db.execute("BEGIN")
    for statement in move:
        db.execute(statement)
    if "lft" in query:
        query = "SELECT c.id FROM tree AS p JOIN tree AS c ON c.lft BETWEEN p.lft AND p.rgt WHERE p.id = ?"
        values = (BRANCH,)
    elif "path" in query:
        query, values = "SELECT id FROM tree WHERE instr(path, ?) > 0", (f"/{NEW_PARENT}/{BRANCH}/",)
    count = len(db.execute(query, values).fetchall())
    db.execute("ROLLBACK")
    return count


def main():
    print("shape        MB  add a leaf  move a branch  read the branch")
    print("                 rows written  rows written  rows      ms")
    for build in (parent, path, interval, pairs):
        db = sqlite3.connect(":memory:", isolation_level=None)
        db.execute("BEGIN")
        query, values, add, move = build(db)
        db.execute("COMMIT")
        db.execute("ANALYZE")
        size = db.execute(
            "SELECT page_count * page_size FROM pragma_page_count, pragma_page_size"
        ).fetchone()[0]
        rows, milliseconds = fastest(db, query, values)
        assert branch_after_move(db, query, values, move) == rows
        print(
            f"{build.__name__:<9}{size / 1e6:6.1f}  {written(db, add):>12,}  {written(db, move):>12,}"
            f"  {rows:,}  {milliseconds:6.2f}"
        )


if __name__ == "__main__":
    main()
