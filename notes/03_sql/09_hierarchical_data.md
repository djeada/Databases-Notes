# Hierarchical Data: Trees in Tables

The bookshop sorts its books into categories. Under "Books" there are "Computing" and "Fiction", under "Computing" there are "Databases" and "Programming", and "Databases" has a corner for "SQL". Alice clicks on "Computing" and expects to see everything, the SQL book included. Bob is looking at the SQL book and wants to see at the top of the page where he is: Books, Computing, Databases, SQL.

Such a structure is a **tree**. It has one **root**, here "Books". Every other node has exactly one **parent**. Nodes without **children** are called **leaves**. Tables have rows and columns and no branches, so how does one store a tree in a table, and how does one ask for "everything below"?

## Every row knows its parent

The usual answer needs one additional column, a [foreign key](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/02_data_definition_language_ddl.md) that points to another row of the same table:

<!-- run: sqlite -->
```sql
CREATE TABLE categories (
    category_id INTEGER PRIMARY KEY,
    name        TEXT NOT NULL,
    parent_id   INTEGER REFERENCES categories (category_id)
);
CREATE INDEX categories_by_parent ON categories (parent_id);
INSERT INTO categories VALUES
    (1, 'Books', NULL), (2, 'Computing', 1), (3, 'Fiction', 1),
    (4, 'Databases', 2), (5, 'Programming', 2), (6, 'SQL', 4);

ALTER TABLE products ADD COLUMN category_id INTEGER REFERENCES categories (category_id);
UPDATE products SET category_id = CASE product_id WHEN 10 THEN 4 WHEN 20 THEN 6 ELSE 2 END;
SELECT product_id, title, category_id FROM products;
```
```text
╭────────────┬──────────────────────┬─────────────╮
│ product_id │        title         │ category_id │
╞════════════╪══════════════════════╪═════════════╡
│         10 │ Database Basics      │           4 │
│         20 │ SQL Practice         │           6 │
│         30 │ History of Computing │           2 │
╰────────────┴──────────────────────┴─────────────╯
```

This form is called an **adjacency list**. What lies directly below Computing?

```sql
SELECT category_id, name FROM categories WHERE parent_id = 2;
```
```text
╭─────────────┬─────────────╮
│ category_id │    name     │
╞═════════════╪═════════════╡
│           4 │ Databases   │
│           5 │ Programming │
╰─────────────┴─────────────╯
```

SQL is missing, because its parent is Databases and not Computing. We could join the table with itself to get the grandchildren, and once more for the level below them. But how many joins do we need? That depends on the data, and tomorrow somebody may open a new corner within the corner. We need a query that goes on until there is nothing left.

## A query that feeds itself

<!-- run: sqlite -->
```sql
WITH RECURSIVE below AS (
    SELECT category_id, name, 0 AS depth
    FROM categories
    WHERE category_id = 2

    UNION ALL

    SELECT c.category_id, c.name, b.depth + 1
    FROM below AS b
    JOIN categories AS c ON c.parent_id = b.category_id
)
SELECT * FROM below;
```
```text
╭─────────────┬─────────────┬───────╮
│ category_id │    name     │ depth │
╞═════════════╪═════════════╪═══════╡
│           2 │ Computing   │     0 │
│           4 │ Databases   │     1 │
│           5 │ Programming │     1 │
│           6 │ SQL         │     2 │
╰─────────────┴─────────────┴───────╯
```

`WITH` gives a [name to an intermediate result](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/06_joins_subqueries_and_views.md). The new thing is that the query called `below` has two parts, and the second one uses `below` itself. The first part gives the rows to start with, here Computing alone. The second part takes the rows that were just found and looks for their children. Then it takes *those* children and looks for theirs:

![The tree of the categories next to the four rounds of the query. Round 0 finds Computing. Round 1 joins it with the table and finds Databases and Programming. Round 2 finds SQL. Round 3 finds nothing, and the query ends](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/03_sql/09_hierarchical_data_rounds.svg)

In each round `below` means the rows of the round before, not everything so far. When a round finds nothing, the query is finished, and the result is the rows of all rounds together. Despite its name it is more a loop than a recursion.

Now Alice gets her page. All books in Computing and below:

```sql
WITH RECURSIVE below AS (
    SELECT category_id FROM categories WHERE category_id = 2
    UNION ALL
    SELECT c.category_id FROM below AS b JOIN categories AS c ON c.parent_id = b.category_id
)
SELECT product_id, title FROM products WHERE category_id IN (SELECT category_id FROM below);
```
```text
╭────────────┬──────────────────────╮
│ product_id │        title         │
╞════════════╪══════════════════════╡
│         10 │ Database Basics      │
│         20 │ SQL Practice         │
│         30 │ History of Computing │
╰────────────┴──────────────────────╯
```

## Upwards

For the line at the top of Bob's page we go in the other direction. We start at SQL and look for the parent of what was just found:

```sql
WITH RECURSIVE way_up AS (
    SELECT category_id, name, parent_id, 0 AS steps FROM categories WHERE category_id = 6
    UNION ALL
    SELECT c.category_id, c.name, c.parent_id, w.steps + 1
    FROM way_up AS w
    JOIN categories AS c ON c.category_id = w.parent_id
)
SELECT name, steps FROM way_up ORDER BY steps DESC;
```
```text
╭───────────┬───────╮
│   name    │ steps │
╞═══════════╪═══════╡
│ Books     │     3 │
│ Computing │     2 │
│ Databases │     1 │
│ SQL       │     0 │
╰───────────┴───────╯
```

Only the join condition has changed sides. The column `steps` counts the rounds, and thanks to it the root can be printed first. Without an `ORDER BY` the order of a recursive query is no more guaranteed than that of any other.

## The whole tree on one page

A query can also collect something on its way. This one starts at the root and carries the names along:

```sql
WITH RECURSIVE tree AS (
    SELECT category_id, name, name AS path, 0 AS depth FROM categories WHERE parent_id IS NULL
    UNION ALL
    SELECT c.category_id, c.name, t.path || ' > ' || c.name, t.depth + 1
    FROM tree AS t JOIN categories AS c ON c.parent_id = t.category_id
)
SELECT printf('%*s', 4 * depth, '') || name AS category, path FROM tree ORDER BY path;
```
```text
╭─────────────────────┬─────────────────────────────────────╮
│      category       │                path                 │
╞═════════════════════╪═════════════════════════════════════╡
│ Books               │ Books                               │
│     Computing       │ Books > Computing                   │
│         Databases   │ Books > Computing > Databases       │
│             SQL     │ Books > Computing > Databases > SQL │
│         Programming │ Books > Computing > Programming     │
│     Fiction         │ Books > Fiction                     │
╰─────────────────────┴─────────────────────────────────────╯
```

Sorting by the path puts every category directly under its parent, and the depth gives the indentation. In MySQL there is a trap here. The first part of the query decides how long a text column may be, and the paths that grow longer than that fail with "Data too long". There you write `CAST(name AS CHAR(500)) AS path` in the first part.

## How many books are in each category?

A simple `GROUP BY` counts the books that lie directly in a category. The shop wants to print "Computing (3)", with everything below. For that we need to know, for *each* category, what is below it. So let the query start at all of them at once and remember where it started:

```sql
WITH RECURSIVE reach AS (
    SELECT category_id AS above, category_id AS below FROM categories
    UNION ALL
    SELECT r.above, c.category_id
    FROM reach AS r JOIN categories AS c ON c.parent_id = r.below
)
SELECT c.category_id, c.name,
       (SELECT count(*) FROM products AS p WHERE p.category_id = c.category_id) AS here,
       count(p.product_id) AS here_and_below
FROM categories AS c
JOIN reach AS r ON r.above = c.category_id
LEFT JOIN products AS p ON p.category_id = r.below
GROUP BY c.category_id, c.name
ORDER BY c.category_id;
```
```text
╭─────────────┬─────────────┬──────┬────────────────╮
│ category_id │    name     │ here │ here_and_below │
╞═════════════╪═════════════╪══════╪════════════════╡
│           1 │ Books       │    0 │              3 │
│           2 │ Computing   │    1 │              3 │
│           3 │ Fiction     │    0 │              0 │
│           4 │ Databases   │    1 │              2 │
│           5 │ Programming │    0 │              0 │
│           6 │ SQL         │    1 │              1 │
╰─────────────┴─────────────┴──────┴────────────────╯
```

The query `reach` gives a pair for every two categories of which one lies above the other, and also a pair of each category with itself. We shall meet these pairs again.

## The branch that disappears

Somebody at the shop drags "Computing" with the mouse and drops it on "SQL", by accident. The program sends:

<!-- run: sqlite -->
```sql
UPDATE categories SET parent_id = 6 WHERE category_id = 2;

WITH RECURSIVE tree AS (
    SELECT category_id, name FROM categories WHERE parent_id IS NULL
    UNION ALL
    SELECT c.category_id, c.name FROM tree AS t JOIN categories AS c ON c.parent_id = t.category_id
)
SELECT * FROM tree;
```
```text
╭─────────────┬─────────╮
│ category_id │  name   │
╞═════════════╪═════════╡
│           1 │ Books   │
│           3 │ Fiction │
╰─────────────┴─────────╯
```

No error. The category 6 exists, so the foreign key is content. But SQL is below Databases, Databases is below Computing, and Computing is now below SQL. The three hold each other in a **cycle**, no way leads there from the root any more, and all books about computers have disappeared from the shop.

It gets worse if somebody opens the old link to Computing. The `LIMIT` is there for a good reason:

```sql
WITH RECURSIVE below AS (
    SELECT category_id, name, 0 AS depth FROM categories WHERE category_id = 2
    UNION ALL
    SELECT c.category_id, c.name, b.depth + 1 FROM below AS b JOIN categories AS c ON c.parent_id = b.category_id
)
SELECT * FROM below LIMIT 9;
```
```text
╭─────────────┬─────────────┬───────╮
│ category_id │    name     │ depth │
╞═════════════╪═════════════╪═══════╡
│           2 │ Computing   │     0 │
│           4 │ Databases   │     1 │
│           5 │ Programming │     1 │
│           6 │ SQL         │     2 │
│           2 │ Computing   │     3 │
│           4 │ Databases   │     4 │
│           5 │ Programming │     4 │
│           6 │ SQL         │     5 │
│           2 │ Computing   │     6 │
╰─────────────┴─────────────┴───────╯
```

Every round finds something, so the query never ends. Without the limit, SQLite and PostgreSQL go on until they are stopped or run out of space. MySQL gives up after 1,000 rounds:

<!-- run: mysql -->
```sql
CREATE TABLE categories (category_id INTEGER PRIMARY KEY, name VARCHAR(50) NOT NULL, parent_id INTEGER);
INSERT INTO categories VALUES
    (1, 'Books', NULL), (2, 'Computing', 6), (3, 'Fiction', 1), (4, 'Databases', 2), (5, 'Programming', 2), (6, 'SQL', 4);

WITH RECURSIVE below AS (
    SELECT category_id FROM categories WHERE category_id = 2
    UNION ALL
    SELECT c.category_id FROM below AS b JOIN categories AS c ON c.parent_id = b.category_id
)
SELECT count(*) FROM below;
```
```text
Query OK, 0 rows affected

Query OK, 6 rows affected
Records: 6  Duplicates: 0  Warnings: 0

ERROR 3636 (HY000): Recursive query aborted after 1001 iterations. Try increasing @@cte_max_recursion_depth to a larger value.
```

A query can protect itself. With `UNION` instead of `UNION ALL` a row that was found before is thrown away, and the circle ends by itself. But this works only if the whole row is the same. A column such as `depth` is different in each round, and the query runs forever again. The reliable way is to carry the visited nodes along. PostgreSQL has a [clause](https://www.postgresql.org/docs/18/queries-with.html#QUERIES-WITH-CYCLE) for that:

<!-- run: postgres -->
```sql
CREATE TABLE categories (category_id INTEGER PRIMARY KEY, name TEXT NOT NULL, parent_id INTEGER);
INSERT INTO categories VALUES
    (1, 'Books', NULL), (2, 'Computing', 6), (3, 'Fiction', 1), (4, 'Databases', 2), (5, 'Programming', 2), (6, 'SQL', 4);

WITH RECURSIVE below AS (
    SELECT category_id, name FROM categories WHERE category_id = 2
    UNION ALL
    SELECT c.category_id, c.name FROM below AS b JOIN categories AS c ON c.parent_id = b.category_id
) CYCLE category_id SET is_cycle USING visited
SELECT * FROM below;
```
```text
CREATE TABLE
INSERT 0 6
 category_id |    name     | is_cycle |      visited
-------------+-------------+----------+-------------------
           2 | Computing   | f        | {(2)}
           4 | Databases   | f        | {(2),(4)}
           5 | Programming | f        | {(2),(5)}
           6 | SQL         | f        | {(2),(4),(6)}
           2 | Computing   | t        | {(2),(4),(6),(2)}
(5 rows)
```

The last row has reached Computing for the second time, is marked, and is not followed any further.

It is better to refuse such a move in the first place. A category may be moved to any place that is not below itself. In other words, the moved node must not lie on the way from the new parent up to the root. A [trigger](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/08_triggers.md) can check this:

<!-- run: sqlite -->
```sql
UPDATE categories SET parent_id = 1 WHERE category_id = 2;

CREATE TRIGGER no_cycle BEFORE UPDATE OF parent_id ON categories
WHEN new.category_id IN (
    WITH RECURSIVE way_up AS (
        SELECT new.parent_id AS category_id
        UNION
        SELECT c.parent_id FROM way_up AS w JOIN categories AS c ON c.category_id = w.category_id
    )
    SELECT category_id FROM way_up WHERE category_id IS NOT NULL
)
BEGIN
    SELECT RAISE(ABORT, 'a category cannot be moved below itself');
END;

UPDATE categories SET parent_id = 6 WHERE category_id = 2;
UPDATE categories SET parent_id = 5 WHERE category_id = 6;
SELECT * FROM categories ORDER BY category_id;
```
```text
Error: a category cannot be moved below itself
╭─────────────┬─────────────┬───────────╮
│ category_id │    name     │ parent_id │
╞═════════════╪═════════════╪═══════════╡
│           1 │ Books       │ NULL      │
│           2 │ Computing   │         1 │
│           3 │ Fiction     │         1 │
│           4 │ Databases   │         2 │
│           5 │ Programming │         2 │
│           6 │ SQL         │         5 │
╰─────────────┴─────────────┴───────────╯
```

Computing stays where it is, and the harmless move of SQL below Programming goes through. (The `UNION` makes sure that the check itself ends, even if there is an old cycle in the table.) In a database in which several people write at the same time there is still a gap, to which question 3 returns.

## Three other shapes

The adjacency list stores the least, and each question about the depth of the tree needs a loop. One can store the answers instead.

![The same tree in three shapes. Each node carries its path such as /1/2/4/, or two numbers such as 3 and 6 that enclose the numbers of everything below it, or the tree is written out as a list of 15 pairs of a node and something below it](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/03_sql/09_hierarchical_data_shapes.svg)

With a **materialized path** each node stores the way from the root, `/1/2/4/6/` for SQL. Everything below Computing starts with `/1/2/`, and an index on the path finds it as one contiguous piece. The slash at the end matters. Without it `/1/2` would also find `/1/20`. PostgreSQL has an extension with a type for such paths, [`ltree`](https://www.postgresql.org/docs/18/ltree.html).

With **nested sets** we walk once around the tree and count. A node gets a number when we enter it and another one when we leave it. Computing has 2 and 9, and everything below it has numbers in between.

A **closure table** stores all the pairs that the query `reach` has worked out above, usually with their distance. "Below 2" is then an ordinary `WHERE above = 2`, and "above 6" is `WHERE below = 6`.

All three make reading simple. What do they cost? The program [tree_shapes.py](https://github.com/djeada/Databases-Notes/blob/main/examples/03_sql/tree_shapes.py) stores a tree of 87,381 nodes in every shape, adds one leaf, and moves a branch of 1,365 nodes to another parent. It counts the rows that have to be written, and the time to read the branch:

<!-- run: python varies: /\b\d+\.\d\d\b/ -->
```console
$ python -m tree_shapes
shape        MB  add a leaf  move a branch  read the branch
                 rows written  rows written  rows      ms
parent      2.0             1             1  1,365    1.08
path        7.8             1         1,365  1,365    0.42
interval    2.5        49,849        76,459  1,365    0.41
pairs      19.8            11         8,190  1,365    0.40
```

![Rows written in each shape, on a logarithmic scale. To add a leaf: parent 1, path 1, interval 49,849, pairs 11. To move a branch: parent 1, path 1,365, interval 76,459, pairs 8,190](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/03_sql/09_hierarchical_data_cost.svg)

The path is written anew for every node of the branch. The pairs grow with the depth: each of the 1,365 nodes loses its pairs with the three nodes that were above the branch and gets three new ones, $1{,}365 \cdot (3 + 3) = 8{,}190$ rows. For a chain of $N$ nodes, in which each hangs below the one before, there are $N(N+1)/2$ pairs. And with nested sets a single new leaf shifts the numbers of all nodes to its right, more than half of the tree. While that happens, nobody else can change the tree.

The loop, on the other hand, needed about a millisecond for the 1,365 nodes. The other shapes are two or three times faster, which hardly anybody will notice.

## Which one?

Start with `parent_id`. It is the only shape in which nothing can contradict itself, a move is one row, and recursive queries are fast enough for menus, organization charts and discussions with some thousand entries. Take the path in addition if you often read whole branches and seldom move them, or if you want to sort by it. A closure table is worth its space if you constantly ask whether one node lies above another, for instance for [permissions](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/08_identity_authentication_and_access_control.md) that are inherited from folder to folder. Nested sets suit trees that are loaded once and then only read.

If you store one of the three, keep `parent_id` as the truth and treat the rest as a copy that can be built again from it. And if a node may have several parents, as with a part that is used in many machines, you have no tree but a graph. The recursive queries still work, but the same node can be found on several ways, and then `UNION ALL` counts it several times.

## Questions

<details>
<summary>1. Which categories are leaves, and how do you find them without recursion?</summary>

Those that are nobody's parent:

<!-- run: sqlite -->
```sql
SELECT name FROM categories AS c
WHERE NOT EXISTS (SELECT 1 FROM categories AS child WHERE child.parent_id = c.category_id);
```

In the first tree of this note these are Fiction, Programming and SQL. Fiction is a leaf although it lies directly below the root. The version with `NOT IN (SELECT parent_id ...)` returns nothing at all, because the root has a `NULL` there.

</details>

<details>
<summary>2. "Databases" is to be deleted. What happens, and what should happen?</summary>

With foreign keys switched on, the database refuses, because SQL points to it as its parent and book 10 points to it as its category. That is a good default, since only the shop can say what it wants. Either the children and books move up to Computing (two updates and the delete, in one transaction), or the whole branch goes, or only empty categories may be deleted. `ON DELETE CASCADE` on `parent_id` would remove the branch without a question, and with a cascade on `products` the books as well.

</details>

<details>
<summary>3. In PostgreSQL two employees move at the same time. One puts Programming below Fiction, the other puts Fiction below Programming. Both moves are checked by the trigger. What is the result?</summary>

A cycle of the two. Each check sees the tree as it was before the other move, finds nothing wrong, and each changes a different row, so nobody waits. This is [write skew](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/05_serializable_vs_repeatable_read.md). Let all moves lock the same thing first, for example the root row with `FOR UPDATE`, or run them as `SERIALIZABLE`. SQLite has only one writer at a time, so there the trigger is enough.

</details>

<details>
<summary>4. Somebody suggests protecting all recursive queries with <code>WHERE depth < 20</code>. What does that achieve?</summary>

The query ends, which is useful as a safety belt. But the result is still wrong. In our cycle, Computing would appear seven times, in rounds 0, 3, 6 and so on up to 18, and the books would be counted as often. And in an honest tree with more than 20 levels the lower ones would be missing without a message. The limit hides the damage; the visited list finds it.

</details>
