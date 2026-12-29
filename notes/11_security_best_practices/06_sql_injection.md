# SQL Injection

The bookshop has a search box. Carol types `sql` and gets a book. A stranger types something else into the same box, and the page shows the email addresses of all customers between the book titles. Nobody has stolen a password, and the database has no fault. It has carried out a command that the shop itself had sent.

In this note we let this happen on our own practice database, read in the server's log what was really sent, and repair it. The repair is short and always the same. The longer part is about the places where people believe that they have repaired it.

## A search that finds too much

The page puts the search word into the text of the query, as one would write it by hand:

<!-- run: postgres -->
```python
import os, psycopg

db = psycopg.connect(os.environ["DATABASE_URL"], autocommit=True)

def search(word):
    query = f"SELECT product_id, title, price_cents FROM products WHERE title ILIKE '%{word}%'"
    return sorted(db.execute(query))

print(search("sql"))
for row in search("' UNION SELECT customer_id, email, 0 FROM customers --"):
    print(row)
```
```text
[(20, 'SQL Practice', 2500)]
(1, 'alice@example.com', 0)
(2, 'bob@example.com', 0)
(3, 'carol@example.com', 0)
(10, 'Database Basics', 1500)
(20, 'SQL Practice', 2500)
(30, 'History of Computing', 1800)
```

To see what has happened, we let the server write down every statement that it receives on this connection, and repeat the two searches:

```python
db.execute("SET log_statement = 'all'")
search("sql")
search("' UNION SELECT customer_id, email, 0 FROM customers --")
```

```console
$ grep -o 'statement: SELECT product_id.*' postgres.log
statement: SELECT product_id, title, price_cents FROM products WHERE title ILIKE '%sql%'
statement: SELECT product_id, title, price_cents FROM products WHERE title ILIKE '%' UNION SELECT customer_id, email, 0 FROM customers --%'
```

The apostrophe at the beginning of the stranger's word ends the text that the programmer had begun. Everything after it is no longer a search word. It is SQL, and it asks for a second list, which `UNION` appends to the first. The two hyphens turn the rest of the line, `%'`, into a comment, so that nothing is left over that would cause an error.

![The query with the search word sql and with the stranger's word, character by character. The colors show what the server reads as a command, as a text and as a comment. In the second query most of the stranger's characters are read as a command](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/11_security_best_practices/06_sql_injection_reading.svg)

The server cannot know which characters came from the programmer and which from the visitor. They arrive as one line. This is **SQL injection**: a value that somebody else has chosen is read as a part of the command.

## What the server should receive

So the two must not arrive as one line. Every database driver can send the command and the values separately. In `psycopg` the place of a value is marked with `%s`, and the values follow in a list:

```python
def search(word):
    query = "SELECT product_id, title, price_cents FROM products WHERE title ILIKE %s"
    return sorted(db.execute(query, [f"%{word}%"]))

print(search("sql"))
print(search("' UNION SELECT customer_id, email, 0 FROM customers --"))
```
```text
[(20, 'SQL Practice', 2500)]
[]
```

```console
$ grep -A1 'execute' postgres.log | grep -oE '(execute|Parameters).*'
execute <unnamed>: SELECT product_id, title, price_cents FROM products WHERE title ILIKE $1
Parameters: $1 = '%sql%'
execute <unnamed>: SELECT product_id, title, price_cents FROM products WHERE title ILIKE $1
Parameters: $1 = '%'' UNION SELECT customer_id, email, 0 FROM customers --%'
```

Now both commands in the log are identical, with `$1` where the value belongs. The stranger's word is only a parameter, and no book has such a title. (The log doubles the apostrophe to show the value as SQL would write it. It was not sent like this.) We can even look at the messages between program and server. The client library can record them:

```python
with open("messages", "w") as file:
    db.pgconn.trace(file.fileno())
    db.pgconn.set_trace_flags(psycopg.pq.Trace.SUPPRESS_TIMESTAMPS)
    search("sql")
    db.pgconn.untrace()
print("\n".join(line for line in open("messages").read().split("\n") if line.startswith("F")))
```
```text
F	84	Parse	 "" "SELECT product_id, title, price_cents FROM products WHERE title ILIKE $1" 1 0
F	25	Bind	 "" "" 1 0 1 5 '%sql%' 1 0
F	6	Describe	 P ""
F	9	Execute	 "" 0
F	4	Sync
```

`F` stands for messages from the client. In `Parse` the server gets the command and works out what it means. At this moment it does not know the word at all. The word comes afterwards, in `Bind`, as 5 bytes that belong to the first parameter. The meaning of the command is already fixed, so there is nothing left that these bytes could change, whatever they contain.

That is the whole defense, and it is the same in every language. Only the mark for the place differs: `?` in [Java](https://docs.oracle.com/en/java/javase/25/docs/api/java.sql/java/sql/PreparedStatement.html) and in Python's [`sqlite3`](https://docs.python.org/3/library/sqlite3.html), `:email` in PHP's [PDO](https://www.php.net/manual/en/pdo.prepare.php), `@email` in [C#](https://learn.microsoft.com/en-us/dotnet/api/microsoft.data.sqlclient.sqlcommand.parameters). Never put quotation marks around it, because then it is a text that contains a question mark.

Not every driver sends the values separately. Some, like the older [`psycopg2`](https://www.psycopg.org/psycopg3/docs/basic/from_pg2.html), put them into the text themselves and follow the server's rules carefully while doing so. For your program this looks the same, and it is far better than doing it by hand. The log shows which kind you have.

## A login without a password

The second classic is the login page. The shop stores no passwords, only their hashes, and it compares the hash in the query:

```python
import hashlib

db.execute("CREATE TABLE logins (customer_id INTEGER REFERENCES customers, email TEXT UNIQUE, hash TEXT)")
digest = hashlib.sha256(b"correct horse battery staple").hexdigest()
db.execute("INSERT INTO logins VALUES (1, 'alice@example.com', %s)", [digest])

def login(email, password):
    digest = hashlib.sha256(password.encode()).hexdigest()
    query = f"SELECT customer_id FROM logins WHERE email = '{email}' AND hash = '{digest}'"
    return db.execute(query).fetchone()

print(login("alice@example.com", "correct horse battery staple"))
print(login("alice@example.com", "wrong"))
print(login("alice@example.com' --", "wrong"))
```
```text
(1,)
None
(1,)
```

The third visitor is Alice, says the shop, although the password is wrong. The condition with the hash has become a comment. How good the hash is does not matter if nobody compares it.

The right page asks only for the row of this email address, with a parameter, and compares in the program. It also uses a hash function that is made for passwords. SHA-256 is far too fast for that, as the note on [encryption and secrets](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/09_encryption_secrets_and_key_management.md) explains:

```python
import hmac

def slow_hash(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=5).hex()

salt = os.urandom(16)
db.execute("ALTER TABLE logins ADD COLUMN salt BYTEA")
db.execute("UPDATE logins SET hash = %s, salt = %s", [slow_hash("correct horse battery staple", salt), salt])

def login(email, password):
    row = db.execute("SELECT customer_id, hash, salt FROM logins WHERE email = %s", [email]).fetchone()
    if row and hmac.compare_digest(row[1], slow_hash(password, row[2])):
        return row[0]

print(login("alice@example.com", "correct horse battery staple"))
print(login("alice@example.com", "wrong"))
print(login("alice@example.com' --", "wrong"))
```
```text
1
None
None
```

## Why not simply double the apostrophes?

In SQL an apostrophe inside a text is written twice. So one could replace `'` by `''` in every value before it is put into the query. This idea is old, and it fails in at least three ways.

The first is a value without quotation marks around it. The page for one order takes its number from the address:

```python
def show_order(order_id):
    order_id = order_id.replace("'", "''")
    return db.execute(f"SELECT order_id, customer_id, status FROM orders WHERE order_id = {order_id}").fetchall()

print(show_order("101"))
print(show_order("101 OR true"))
```
```text
[(101, 1, 'completed')]
[(101, 1, 'completed'), (102, 1, 'open'), (103, 2, 'completed')]
```

There was no apostrophe to double, and the visitor sees the orders of all customers.

The second is that not every database reads a text in the same way. Take the input `\' OR true -- `. Doubled, it becomes `\'' OR true -- `, and in PostgreSQL this is harmless:

```sql
SELECT title FROM products WHERE title = '\'' OR true -- '
;
```
```text
 title
-------
(0 rows)
```

The server has read the whole rest of the line as one strange title. MySQL gets the same line:

<!-- run: mysql -->
```sql
SELECT title FROM products WHERE title = '\'' OR true -- '
;
```
```text
+----------------------+
| title                |
+----------------------+
| Database Basics      |
| SQL Practice         |
| History of Computing |
+----------------------+
3 rows in set
```

In MySQL, with its default settings, a backslash in front of an apostrophe also means "this one belongs to the text". So `\'` is one character, and the second apostrophe ends the text. The function that was meant to protect has supplied the character that opens the door.

The third way takes longer. A customer named O'Brien registers, and his name is stored correctly, with a parameter. Months later a report puts together a query for each customer:

<!-- run: postgres -->
```python
db.execute("INSERT INTO customers VALUES (4, %s, 'obrien@example.com')", ["O'Brien"])
for (name,) in db.execute("SELECT name FROM customers ORDER BY customer_id").fetchall():
    try:
        print(name, db.execute(f"SELECT count(*) FROM orders JOIN customers USING (customer_id) WHERE name = '{name}'").fetchone()[0])
    except psycopg.Error as error:
        print(error.diag.message_primary)
```
```text
Alice 2
Bob 1
Carol 0
syntax error at or near "Brien"
```

O'Brien is an honest man, and the report only breaks. But a customer may choose any name, and this program reads it as SQL, perhaps with the rights of an administrator. "The value comes from our own database" does not make it harmless.

There are functions in the drivers that know all the rules and do the doubling properly. Even they have failed. In February 2025 the PostgreSQL project corrected [its own](https://www.postgresql.org/support/security/CVE-2025-1094/), because texts with an invalid encoding could slip through them, in every version then supported. With parameters nobody has to know the rules, since there is no text to be ended. (Escaping for HTML, which turns `<` into `&lt;`, protects the browser of the next reader. It has nothing to do with the database, and one does not replace the other.)

## What cannot be a parameter

A parameter stands for a value. The name of a table or column is part of the command, and the server needs it to understand the command at all:

```python
try:
    db.execute("SELECT count(*) FROM %s", ["orders"])
except psycopg.errors.SyntaxError as error:
    print(error.diag.message_primary)
```
```text
syntax error at or near "$1"
```

This one fails visibly. `ORDER BY %s` does not fail, it sorts by a constant and thus not at all, as we saw in the note on [databases in code](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/05_accessing_database_in_code.md). But customers want to choose how the list is sorted. The driver offers a way to put names in safely. `sql.Identifier` encloses them in the quotation marks for names and takes care of everything that they contain. Is that enough? The shop also stores what it pays for each book, and never shows it:

```python
from psycopg import sql

db.execute("ALTER TABLE products ADD COLUMN cost_cents INTEGER")
db.execute("UPDATE products SET cost_cents = CASE product_id WHEN 10 THEN 1100 WHEN 20 THEN 900 ELSE 1000 END")

def list_products(order):
    query = sql.SQL("SELECT title, price_cents FROM products ORDER BY {}").format(sql.Identifier(order))
    return [title for title, price in db.execute(query)]

print(list_products("price_cents"))
print(list_products("cost_cents"))
```
```text
['Database Basics', 'History of Computing', 'SQL Practice']
['SQL Practice', 'History of Computing', 'Database Basics']
```

No injection has taken place, and still the second list tells a competitor which book is the cheapest to buy. The name is quoted correctly, but nobody has asked whether this visitor may use it. So the program should decide what can be chosen, and translate the visitor's word into something that the programmer has written:

```python
ORDERS = {
    "title": "title, product_id",
    "cheapest": "price_cents, product_id",
    "dearest": "price_cents DESC, product_id",
}

def list_products(order):
    return [title for title, price in db.execute(f"SELECT title, price_cents FROM products ORDER BY {ORDERS[order]}")]

print(list_products("dearest"))
try:
    print(list_products("cost_cents"))
except KeyError as error:
    print("no such order:", error)
```
```text
['SQL Practice', 'History of Computing', 'Database Basics']
no such order: 'cost_cents'
```

The query is still put together with an f-string, but none of the pieces comes from outside. The visitor only chooses among three texts. The same kind of list serves for table names, for `ASC` and `DESC`, and for comparison operators.

Two other cases look as if they needed a composed query and do not. For a list of values, as in `product_id IN (10, 20)`, PostgreSQL takes the whole list as one parameter with `= ANY`. And with `LIKE` the value is safe, but `%` and `_` keep their meaning as wildcards. A customer who looks for `100%` gets everything that contains 100. If that matters, mark them with a backslash:

```python
print(db.execute("SELECT title FROM products WHERE product_id = ANY(%s) ORDER BY 1", [[10, 20]]).fetchall())

def literally(word):
    return "".join("\\" + letter if letter in "\\%_" else letter for letter in word)

print(len(search("%")), len(search(literally("%"))))
```
```text
[('Database Basics',), ('SQL Practice',)]
3 0
```

## Inside the database, and in an ORM

A function in the database is not safe by itself. If it puts a command together from texts and calls `EXECUTE`, it has the same fault in another language. PL/pgSQL also has the same two remedies, `USING` for values and `format` with `%I` for names:

```sql
CREATE FUNCTION count_where(column_name TEXT, wanted TEXT) RETURNS BIGINT LANGUAGE plpgsql AS $$
DECLARE
    result BIGINT;
BEGIN
    EXECUTE format('SELECT count(*) FROM orders WHERE %I = $1', column_name) INTO result USING wanted;
    RETURN result;
END $$;
SELECT count_where('status', 'completed') AS completed, count_where('status', ''' OR true --') AS strange;
```
```text
CREATE FUNCTION
 completed | strange
-----------+---------
         2 |       0
(1 row)
```

An [object-relational mapper](https://github.com/djeada/Databases-Notes/blob/main/notes/14_orm/01_introduction_to_orm.md) uses parameters for everything that is written with its own means. But each of them has a door for handwritten SQL, and behind this door you are on your own again:

```python
from sqlalchemy import column, create_engine, select, table, text

engine = create_engine("postgresql+psycopg://", creator=lambda: psycopg.connect(os.environ["DATABASE_URL"]))
products, word = table("products", column("title")), "' OR true --"
with engine.connect() as connection:
    print(connection.execute(select(products).where(products.c.title == word)).all())
    print(connection.execute(text(f"SELECT title FROM products WHERE title = '{word}'")).all())
    print(connection.execute(text("SELECT title FROM products WHERE title = :word"), {"word": word}).all())
```
```text
[]
[('Database Basics',), ('SQL Practice',), ('History of Computing',)]
[]
```

## If one place is forgotten

A shop has hundreds of queries, and one day somebody will be in a hurry. Then the rights of the login decide how bad it is. Our search page only needs the catalogue:

```sql
CREATE ROLE search_page LOGIN;
GRANT SELECT (product_id, title, price_cents) ON products TO search_page;
```

```python
page = psycopg.connect(os.environ["DATABASE_URL"], user="search_page", autocommit=True)
for word in ("sql", "' UNION SELECT customer_id, email, 0 FROM customers --", "'; UPDATE products SET price_cents = 1 --"):
    try:
        print(page.execute(f"SELECT product_id, title, price_cents FROM products WHERE title ILIKE '%{word}%'").fetchall())
    except psycopg.Error as error:
        print(error.diag.message_primary)
```
```text
[(20, 'SQL Practice', 2500)]
permission denied for table customers
permission denied for table products
```

This is the faulty page from the beginning, and the stranger gets nothing. With the owner's login the third word would have changed all prices, because a query without parameters may contain several commands. How to divide the rights is the subject of the note on [access control](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/08_identity_authentication_and_access_control.md).

It helps much less to hide the error messages or the results. A visitor should not see the text of an error, since it describes your tables, but silence is not a protection. Suppose that the page only says "found" or "not found". A stranger who can add a condition can ask questions, such as whether the first letter of an address comes before `n`. Each answer halves what is left. An address is made of ASCII characters, and there are $128=2^7$ of them. So seven questions give one letter, and `alice@example.com` with its 17 letters needs $17\cdot7=119$ requests. A program sends them within seconds.

For the same reason a filter in front of the shop that looks for suspicious words, a web application firewall, is only a second line. It has to guess what a database would make of a text, and we have just seen that two databases do not agree.

## Finding the places

Look for queries that are put together from pieces. A program can do this. [`Ruff`](https://docs.astral.sh/ruff/rules/hardcoded-sql-expression/), which checks Python code, has a rule for it. The file [`search_page.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/11_security_best_practices/search_page.py) contains the faulty search, the right one, the sorted list, and a report that hides its fault a little better:

```console
$ cp ${PYTHONPATH%%:*}/search_page.py .
$ ruff check --isolated --select S608 --output-format concise search_page.py
search_page.py:14:23: S608 Possible SQL injection vector through string-based query construction
search_page.py:22:23: S608 Possible SQL injection vector through string-based query construction
Found 2 errors.
```

It reports the faulty search. It also reports the sorted list, which is in order, because it cannot see where the piece comes from. And it misses the report, where the text is built in two steps. So read what it finds, and do not conclude that the rest is clean.

A test finds other cases. Send a text with an apostrophe to every field of every page, like `O'Brien`. The page has to treat it as a name. If it answers with an error, the value has reached the command:

```console
$ python -m search_page
search_wrong  syntax error at or near "Brien"
search_right  treats the name as a name
report_wrong  syntax error at or near "Brien"
```

An apostrophe does not discover the order page with its number, so give each number field a text as well. The answer should be a polite "no such order", and not a list.

## Questions

<details>
<summary>1. A colleague checks every search word and refuses those that contain <code>UNION</code>, <code>--</code> or an apostrophe. What is wrong with this, for the shop and for its safety?</summary>

O'Brien cannot search for his own name, and *Conway's Game of Life* cannot be found. And it does not make the page safe, because the order page above was opened with `101 OR true`, which contains none of the three. A list of forbidden things is never complete. It makes sense to check whether a value is possible at all, such as a date or a number between 1 and 100, but this protects the data against nonsense and does not replace the parameter.

</details>

<details>
<summary>2. The page only reads, and its login has the right to <code>SELECT</code> on all tables. Is injection harmless there?</summary>

Nothing can be changed, but everything can be read, and stolen addresses cannot be restored from a backup. A reading command can also do harm by its length. One that joins the orders with themselves several times occupies the server until somebody stops it. The login needs a narrower right, to the columns that the page shows, and a limit for the running time.

</details>

<details>
<summary>3. In the log of the repaired page the search word is still visible, in the line with the parameters. Is that a risk?</summary>

Not for the command, but for the customers. With `log_statement = 'all'` the log contains every address and every search that passes through a parameter, and logs are often copied to other machines and read by more people than the tables. Switch it on for an experiment as we did, and off again. What to write down permanently is discussed in the note on [auditing](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/10_auditing_compliance_and_data_governance.md).

</details>

<details>
<summary>4. For the page with one order, somebody writes <code>int(order_id)</code> and builds the query with an f-string. It cannot be injected any more. What does the page still get wrong?</summary>

Alice can type 103 instead of 101 and sees an order that belongs to Bob. The value is an honest number and the query is exactly the intended one. It just does not ask whose order it is. The condition `AND customer_id = ...` is missing, with the number from the login and not from the address. This fault is not an injection, and no parameter repairs it.

</details>
