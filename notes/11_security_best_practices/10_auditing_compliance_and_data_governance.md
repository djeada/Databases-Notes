# Auditing, Compliance, and Data Governance

Carol calls the bookshop. For three weeks she has not got any mail, and now she learns that her address has been changed. She has not done it. Who has, when, and what was the old address? The table knows only the present: an `UPDATE` replaces the old value, and it does not sign its work.

A month later Carol calls again. She has had enough and wants the shop to forget her. That sounds like the simpler request, one `DELETE`. It turns out that a database which remembers everything is bad at forgetting. This note is about both: how to write down what happens so that one can believe it later, and what has to be done so that something really disappears.

## A diary for the table

A [trigger](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/08_triggers.md) can keep the diary, or the **audit trail**, as it is called officially. It runs inside the same transaction as the change, so there is no change without an entry, and no entry for a change that was rolled back. It does not matter which program made the change.

<!-- run: postgres varies: time -->
```sql
CREATE ROLE web LOGIN;
GRANT SELECT, UPDATE, DELETE ON customers TO web;

CREATE TABLE audit (
    audit_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    at       TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    login    TEXT NOT NULL DEFAULT session_user,
    person   TEXT DEFAULT current_setting('shop.person', true),
    action   TEXT NOT NULL,
    old      JSONB,
    new      JSONB
);

CREATE FUNCTION write_audit() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
SET search_path = public, pg_temp AS $$
BEGIN
    INSERT INTO audit (action, old, new) VALUES (TG_OP, to_jsonb(OLD), to_jsonb(NEW));
    RETURN NULL;
END $$;

CREATE TRIGGER customers_audit AFTER INSERT OR UPDATE OR DELETE ON customers
FOR EACH ROW EXECUTE FUNCTION write_audit();
```

The login alone would not help much. The website uses one login, `web`, for all employees and customers, so the diary would say `web` on every line. The website knows more, and it can tell the database with a setting that is valid for one transaction:

```text
B> \c - web
You are now connected to database "shop" as user "web".
B> BEGIN;
BEGIN
B> SELECT set_config('shop.person', 'fatima', true);
 set_config
------------
 fatima
(1 row)
B> UPDATE customers SET email = 'carol@books.example' WHERE customer_id = 3;
UPDATE 1
B> COMMIT;
COMMIT
B> UPDATE customers SET email = 'bob@books.example' WHERE customer_id = 2;
UPDATE 1
A> SELECT audit_id AS id, at, login, person, old ->> 'email' AS old_email, new ->> 'email' AS new_email FROM audit ORDER BY audit_id;
 id |              at               | login | person |     old_email     |      new_email
----+-------------------------------+-------+--------+-------------------+---------------------
  1 | 2026-12-29 12:03:59.658037+00 | web   | fatima | carol@example.com | carol@books.example
  2 | 2026-12-29 12:03:59.658807+00 | web   |        | bob@example.com   | bob@books.example
(2 rows)
```

Now the first question can be answered. The second entry shows how much this answer is worth. The name of the login comes from the server, and nobody can change it without another password. The name of the person is whatever the program says, and here it has forgotten to say anything. An entry can never be better than the program that supplies it.

## Who watches the diary?

The website may write to the diary only through the trigger, because the function has the rights of its owner. It cannot read, change or delete entries:

```text
B> DELETE FROM audit;
ERROR:  permission denied for table audit
B> ALTER TABLE customers DISABLE TRIGGER customers_audit;
ERROR:  must be owner of table customers
```

But for the administrator nothing is locked. Session A changes an address and leaves no trace:

```text
A> BEGIN;
BEGIN
A> ALTER TABLE customers DISABLE TRIGGER customers_audit;
ALTER TABLE
A> UPDATE customers SET email = 'alice@books.example' WHERE customer_id = 1;
UPDATE 1
A> ALTER TABLE customers ENABLE TRIGGER customers_audit;
ALTER TABLE
A> COMMIT;
COMMIT
A> SELECT count(*) AS entries FROM audit;
 entries
---------
       2
(1 row)
```

There are still two entries. No rule inside the database helps against the one who makes the rules. So the entries must leave the machine quickly, to a place where the administrator of the database has no rights. That is a sound principle for all logs: the person who is being watched must not keep the only copy.

## A chain of hashes

What can be done with the entries that stay here? One can at least make sure that a later change is noticed. For each entry we compute a hash of its contents *and of the hash before it*:

```sql
CREATE VIEW audit_text AS
SELECT audit_id, concat_ws('|', audit_id, extract(epoch FROM at), login, person, action, old, new) AS line FROM audit;

CREATE TABLE audit_chain (audit_id BIGINT PRIMARY KEY, hash BYTEA NOT NULL);

CREATE PROCEDURE extend_chain() LANGUAGE plpgsql AS $$
DECLARE
    entry RECORD;
    last  BYTEA;
BEGIN
    LOCK TABLE audit_chain IN EXCLUSIVE MODE;
    SELECT hash INTO last FROM audit_chain ORDER BY audit_id DESC LIMIT 1;
    FOR entry IN SELECT * FROM audit_text WHERE audit_id > (SELECT coalesce(max(audit_id), 0) FROM audit_chain) ORDER BY audit_id LOOP
        last := sha256(coalesce(last, '') || convert_to(entry.line, 'UTF8'));
        INSERT INTO audit_chain VALUES (entry.audit_id, last);
    END LOOP;
END $$;
```

A job calls this every minute. We add two more changes and look at the chain:

<!-- run: postgres varies: hex time -->
```sql
UPDATE customers SET name = 'Robert' WHERE customer_id = 2;
UPDATE customers SET name = 'Bob' WHERE customer_id = 2;
CALL extend_chain();
SELECT audit_id, left(encode(hash, 'hex'), 12) AS hash FROM audit_chain ORDER BY audit_id;
```
```text
UPDATE 1
UPDATE 1
CALL
 audit_id |     hash
----------+--------------
        1 | c6e16a413f45
        2 | 09bce7b8ca52
        3 | e34f322795b1
        4 | e1fcb88220b1
(4 rows)
```

The check computes every hash again and compares:

<!-- run: postgres varies: time -->
```sql
CREATE VIEW broken_links AS
SELECT audit_id FROM (
    SELECT c.audit_id, c.hash, sha256(coalesce(lag(c.hash) OVER (ORDER BY c.audit_id), '') || convert_to(line, 'UTF8')) AS computed
    FROM audit_chain AS c LEFT JOIN audit_text USING (audit_id)
) AS links
WHERE hash IS DISTINCT FROM computed;

UPDATE audit SET person = 'emil' WHERE audit_id = 1;
SELECT * FROM broken_links;
```
```text
CREATE VIEW
UPDATE 1
 audit_id
----------
        1
(1 row)
```

Somebody has blamed Emil, and the check points at the entry. Whoever wants to hide the change has to repair the hash of entry 1. Then the link to entry 2 is wrong, so this one has to be repaired as well, and so on to the end. Is that impossible? No, it is only work, and a loop does it:

<!-- run: postgres varies: hex time -->
```sql
TRUNCATE audit_chain;
CALL extend_chain();
SELECT (SELECT count(*) FROM broken_links) AS broken, left(encode(hash, 'hex'), 12) AS last_hash
FROM audit_chain ORDER BY audit_id DESC LIMIT 1;
```
```text
TRUNCATE TABLE
CALL
 broken |  last_hash
--------+--------------
      0 | 5eebb660f3a5
(1 row)
```

Everything is in order again, and the diary is false. The only thing that the forger could not avoid is that the *last* hash is a different one now. So this single value of 32 bytes has to be kept somewhere else, every day, where he cannot reach it. It can be mailed to the accountant or printed. A chain without such an anchor proves nothing.

![The chain of four entries in three states: untouched, with entry 1 changed, and calculated anew. In the second state the check finds the entry, in the third it finds nothing, and only the last hash differs from the one that was written down](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/11_security_best_practices/10_auditing_compliance_and_data_governance_chain.svg)

We have put the chain into a separate job for a reason. The trigger could compute it immediately. But each entry needs the hash of the one before, so every transaction would have to wait until the previous one has committed. If a transaction takes 5 ms, no more than 200 per second could change a customer, on however many processors. The price of the job is that entries of the last minute are not protected yet. It also has to wait for slow transactions. If entry 7 is committed after entry 8 has got its hash, this simple job never picks it up.

## What a trigger does not see

Our trigger fires when a row changes. `TRUNCATE`, which empties a whole table, does not call it, so the website should not have the right to use it. And if somebody *reads* all customers and copies them, the diary stays empty. Only the server's log can show that. Three settings cost little and are good for every shop. `log_connections` and `log_disconnections` record who came and went, and `log_statement = 'ddl'` records every change of tables and rights. With `'all'` every statement is written down. Suppose that 100 statements per second make lines of 300 bytes. This gives

$$
100\cdot300\cdot86{,}400=2.6\cdot10^9\ \mathrm{bytes} ,
$$

2.6 GB per day, a trillion bytes in a year, and in them all the addresses and search words that were meant to be protected. Nobody reads such a log. The extension [pgAudit](https://github.com/pgaudit/pgaudit), which was not run for this note, can restrict the log to certain tables and roles. For most shops the better question is why anybody has to read all customers at all. A login that [may not do it](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/08_identity_authentication_and_access_control.md) needs no watching.

Decide first which questions the log has to answer, and then who looks at it, and how often. The best alarms are rare and clear: a new superuser, a changed setting, a login from an unknown address, a report that suddenly returns 50,000 rows instead of 50.

## Forgetting Carol

Now the second call. The program [`what_remains.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/11_security_best_practices/what_remains.py) looks for Carol's address in seven places, then deletes her row, and looks again after each step of the housekeeping:

```console
$ python -m what_remains
                           before   DELETE   VACUUM   ANALYZE  VACUUM FULL
SELECT                     found    -        -        -        -
file of the table          found    found    found    found    -
file of the index          found    found    found    found    -
statistics of the planner  found    found    found    -        -
audit trail                found    found    found    found    found
write-ahead log            found    found    found    found    found
dump of last night         found    found    found    found    found
```

![The same search as a grid: after DELETE and VACUUM only the SELECT is empty, ANALYZE clears the statistics and VACUUM FULL the files of the table and the index; the audit trail, the write-ahead log and the dump keep the address](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/11_security_best_practices/10_auditing_compliance_and_data_governance_remains.svg)

After the `DELETE` the row is invisible, and the address is everywhere. PostgreSQL only marks the row as dead, and [`VACUUM`](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/12_write_performance_vacuum_and_bloat.md) removes it later. But look at the third column. `VACUUM` declares the space to be free and does not wipe it. The letters stay in the file until another row happens to be written over them. In our quiet little table this may take years, in a busy one hours. `VACUUM FULL` writes new files with only the living rows. It locks the table for that time, so it is nothing for every single request, but a reason to know that the file is not clean. (The old file is deleted, which again wipes nothing on the disk.) The statistics contain samples of real values and keep them until the next `ANALYZE`.

Three places remain. The write-ahead log is overwritten sooner or later, but [its archive](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/01_backup_and_recovery_strategies.md) and the dumps are kept for weeks on purpose. And our own diary has just written a new entry: `DELETE`, with the complete old row. The proof that Carol was forgotten contains everything that was to be forgotten.

So the diary must be treated like the table. Here it is enough to know *that* customer 3 was changed and by whom, and the values can go:

```sql
UPDATE audit SET old = jsonb_build_object('customer_id', 3), new = NULL
WHERE coalesce(old, new) ->> 'customer_id' = '3';
SELECT audit_id, login, person, action, old, new FROM audit WHERE coalesce(old, new) ->> 'customer_id' = '3' ORDER BY audit_id;
```
```text
UPDATE 2
 audit_id | login | person | action |        old         | new
----------+-------+--------+--------+--------------------+-----
        1 | web   | emil   | UPDATE | {"customer_id": 3} |
        5 | shop  |        | DELETE | {"customer_id": 3} |
(2 rows)
```

(Emil is still blamed for the first entry. The forgery from above was never repaired.) The diary is a table like any other, so the old versions of these two entries stay in its file for a while as well. And the change breaks the chain, of course. A diary that nobody can change and a right to be forgotten exclude each other, unless the diary contains no personal values from the beginning. That is the better design: write down which columns were changed, and the values only where they are needed as evidence and for a fixed time.

Alice is a different case. She has orders:

```sql
DELETE FROM customers WHERE customer_id = 1;
UPDATE customers SET name = 'deleted', email = 'deleted-1@invalid' WHERE customer_id = 1;
```
```text
ERROR:  update or delete on table "customers" violates foreign key constraint "orders_customer_id_fkey" on table "orders"
DETAIL:  Key (customer_id)=(1) is still referenced from table "orders".
UPDATE 1
```

The orders belong to the accounts of the shop. So the row stays, and the person is removed from it. The number 1 still connects her orders. If one of them contains a dedication or a rare book that only she could have bought, she can be recognized again, so look at the other tables too.

For the backups there are two honest ways. The first is time: they are deleted after, say, 30 days, and the shop keeps a list of the numbers that were deleted in the meantime. After a restore it deletes them again before the shop opens. The second is a key for each customer. The addresses are [encrypted](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/09_encryption_secrets_and_key_management.md) in all tables and backups, and forgetting means deleting 32 bytes. For 50,000 customers these are $50{,}000\cdot32=1.6$ MB of keys, which are kept apart from the normal backups, since otherwise the old backup brings the key back.

## What the law says, and what it leaves to you

In the European Union the [General Data Protection Regulation](https://eur-lex.europa.eu/eli/reg/2016/679/oj) applies. What follows are quotations and a technical reading of them, and no legal advice.

Article 17 gives a person the right "to obtain from the controller the erasure of personal data concerning him or her without undue delay", among other cases when the data "are no longer necessary in relation to the purposes for which they were collected". The right does not apply to the extent that processing is necessary "for compliance with a legal obligation", and the duty to keep invoices for some years can be one. That is why Carol and Alice are treated differently. The text does not mention backups. How long they may keep a deleted customer is a question for a lawyer, and the table above is what you should bring along.

Two principles of Article 5 matter more in daily work than the single request. Data shall be "limited to what is necessary in relation to the purposes for which they are processed", and they shall be kept in a form that permits the identification of people "for no longer than is necessary". Each column that you do not have cannot be stolen, need not be deleted, and causes no work. Article 33 finally sets a clock. A breach has to be reported to the authority "not later than 72 hours after having become aware of it", where feasible. In these three days somebody has to say whose data were taken. Without a log the answer is "perhaps everybody's". For payment cards, health data and other countries there are other rules.

## Knowing what one has

All of this assumes that you know where the personal data are. Ask the database:

```sql
SELECT table_name, column_name FROM information_schema.columns
WHERE table_schema = 'public' AND column_name ~ 'name|email|phone|street|birth' ORDER BY 1, 2;
```
```text
 table_name | column_name
------------+-------------
 customers  | email
 customers  | name
(2 rows)
```

Our diary is missing from the list, because its contents are hidden in the columns `old` and `new`. So a search by names is a beginning, and the program above, which looks for a known value in all places, is a better test. Add what lies outside: the replica, the search index, the data warehouse, the spreadsheet that was exported "only once". For each of them write down who is responsible, what it is for, and when it is deleted. A date that a program enforces is worth more than a rule on paper. It needs one exception: data that are part of a lawsuit must not be deleted, so the job needs a list of those.

One copy is easily forgotten in this list, the one for testing. A programmer wants realistic data and takes last night's dump on the laptop, and none of the locks from this chapter comes along. Give the programmers invented customers. If it has to be the real structure, replace the values while copying:

```sql
SELECT customer_id, 'Customer ' || customer_id AS name, 'c' || customer_id || '@example.com' AS email FROM customers ORDER BY 1;
```
```text
 customer_id |    name    |     email
-------------+------------+----------------
           1 | Customer 1 | c1@example.com
           2 | Customer 2 | c2@example.com
(2 rows)
```

An address like `a***@example.com`, as one sees it in some reports, is less than that. It hides the value on a screen. With the name in the next column everybody can guess it.

## Questions

<details>
<summary>1. The trigger writes the entry in the same transaction. Somebody tries to change an address, gets an error, and everything is rolled back. Is that visible in the diary?</summary>

No. The entry is rolled back with the change. For the history of the data this is right, since nothing has changed. If you want to know about attempts, for example that `web` tried to delete the diary, look into the server's log. It is written outside of transactions and contains the error.

</details>

<details>
<summary>2. The last hash of each day is printed and put into a folder. On Friday the check finds a difference to the printed value of Wednesday, while Tuesday's is right. What do you know?</summary>

An entry between Tuesday evening and Wednesday evening, or one that was already there, was changed after Wednesday evening, or one was removed or inserted. The ones up to Tuesday are as they were then. You do not know which entry it was, unless the forger forgot to calculate the chain anew. For the original contents you need the copy on the other machine, or a backup from Wednesday.

</details>

<details>
<summary>3. A shop deletes customers after three years without an order. Why should the job not simply run <code>DELETE</code> for everything that is older?</summary>

Because there are orders that must be kept, customers with an open complaint, and perhaps a lawsuit. And a mistake in the condition would delete half of the customers, thoroughly and for good. So the job first counts, stops if the number is much larger than last month, skips the list of exceptions, removes the person from the row and leaves the orders. And it writes down how many there were, not who.

</details>

<details>
<summary>4. Fatima's name is in the diary for the change of Carol's address. Is she the one who did it?</summary>

It was done in a session of the website that had her name. Perhaps she had left her desk, perhaps somebody knows her password, or the program has set the wrong name. The entry is the point where the questions begin. With the time, the address of the computer from the website's own log, and the entries before and after it, one usually gets further. It is a good reason to include a request number that appears in all logs.

</details>
