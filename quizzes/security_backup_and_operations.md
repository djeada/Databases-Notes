# Security, Backups and Operations Quiz

Notes: [Backup and Recovery Strategies](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/01_backup_and_recovery_strategies.md), [Database Security](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/02_database_security.md), [Capacity Planning](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/03_capacity_planning.md), [Database Migration](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/04_database_migration.md), [Performance Monitoring and Tuning](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/05_performance_monitoring_and_tuning.md), [SQL Injection](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/06_sql_injection.md), [Crash Recovery and the Write-Ahead Log](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/07_crash_recovery_in_databases.md), [Identity, Authentication, and Access Control](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/08_identity_authentication_and_access_control.md), [Encryption, Secrets, and Key Management](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/09_encryption_secrets_and_key_management.md), [Auditing, Compliance, and Data Governance](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/10_auditing_compliance_and_data_governance.md), [Database Hardening and Patch Management](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/11_database_hardening_and_patch_management.md), [Incident Response and Disaster Recovery Drills](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/12_incident_response_and_disaster_recovery_drills.md)

A wrong `DELETE`, a stranger in the search box, a full disk, a change to a table while customers are buying. Decide what still helps when it has happened, and what should have been there before.

#### Q. On Tuesday morning somebody deletes half a million order lines by mistake and commits. The shop has a replica, a base backup from Sunday with all log files since then, and a dump from midnight. How are all lines up to the mistake recovered?

* [x] Restore the base backup and replay the log up to the mistake
* [ ] Copy the lines from the replica, on which nobody made the mistake
* [ ] Load the dump, which has everything up to the mistake
* [ ] Restart the server, which then undoes the last transaction

> **Explanation:** The replica has repeated the deletion a moment later, the dump lacks this morning's orders, and a restart only repairs what was not committed. Point-in-time recovery stops the replay before the wrong transaction. Do it on a second server, and copy only the lost lines back, so that the orders after the mistake are kept.

#### Q. A backup in PostgreSQL consists of a base backup made at night and the archived log files. How many orders are lost if the building with the server burns down?

* [ ] None, the log contains every order
* [ ] All orders since the base backup
* [ ] All orders since the last checkpoint
* [x] The last ones, not yet archived

> **Explanation:** A log file goes to the archive when its 16 MB are full. A busy shop fills one in 11 seconds, at night it can take 53 minutes. `archive_timeout = 60` closes it after a minute at the latest. How much may be lost is called the recovery point objective, and somebody has to decide it beforehand.

#### Q. A database of 500 GB is restored over a line of 200 MB per second, and the server replays 180 MB of log per second. The base backup is seven days old, and each day has made 130 GB of log. What takes most of the time?

* [ ] The files, about 42 of 50 minutes
* [x] The log, about 84 of 126 minutes
* [ ] Both the same, about 42 minutes each
* [ ] The log, about 12 of 54 minutes

> **Explanation:** The copy needs $500{,}000 / 200 = 2{,}500$ seconds, and the log of seven days $7 \cdot 130{,}000 / 180 \approx 5{,}000$ seconds. More frequent base backups or incremental ones shorten the replay. This is only the machine's part of the recovery time: finding the person who may decide often takes just as long.

#### Q. Which of these can a dump made with `pg_dump` do, but a base backup of the files cannot?

* [x] Move the data to a newer major version of PostgreSQL
* [ ] Go back to any moment between two backups
* [ ] Restore 500 GB in less time than copying the files takes
* [ ] Bring back the logins of all users of the server

> **Explanation:** A dump holds commands that create the rows again, so any newer version and another kind of processor can read it, and one can take out a single table. It shows one moment only, and building the indexes anew takes long. The logins belong to the whole server and are missing in it, so they need `pg_dumpall --globals-only`.

#### Q. The nightly backup reports no error for two years. On the bad day all orders are restored, but the shop's program cannot log in to the new server. What would have shown this before?

* [ ] A second copy of the backup in another building
* [ ] A checksum over all files of the backup
* [ ] A replica that follows the server all the time
* [x] A trial restore on a new, empty server

> **Explanation:** A `pg_dump` contains one database, and the users belong to the whole server. On the old machine, where the user exists, the trial would have passed as well. Usually it is not the data that is missing but a user, an extension or a key. Let a script restore last night's backup every night and ask some questions of it.

#### Q. A shop restores its backup on a spare server, and it starts without an error. One file in the middle of the log archive was missing. What does the restored shop look like?

* [ ] The orders of the missing file are gone, all later ones are there
* [x] It ends before the missing file, and nothing reports it
* [ ] It is damaged, and the checksums report it
* [ ] It is complete, the missing part was recalculated

> **Explanation:** The server takes the gap for the end of the archive, because a normal recovery ends in just this way. The data are in order, they just stop too early. So a drill must always ask how old the newest order is, and compare the answer with a list that does not come from the backup.

#### Q. The power fails. Dora's registration was committed a second before, Emil's transaction was still open. What does PostgreSQL do at the next start?

* [ ] It reads the last backup and repeats Dora's change
* [ ] It asks the program which of the two shall be kept
* [x] It repeats the log, and Emil's row stays invisible
* [ ] It opens the tables as they are, since each commit has written them

> **Explanation:** A commit writes only the log, and the pages of the tables follow at the next checkpoint. The recovery repeats every change since the last checkpoint, also Emil's, but without a commit record his row counts as aborted. How long it takes depends on the log since the checkpoint, usually some seconds. Never kill the server because it seems to hang here.

#### Q. The disk with PostgreSQL's log is full, and the server does not start any more. The folder `pg_wal` holds 40 GB of files. What should you do?

* [ ] Delete the oldest files in `pg_wal`
* [ ] Run `pg_resetwal` to start a new log
* [x] Make room elsewhere on this disk
* [ ] Restore the last backup on the same disk

> **Explanation:** The files look like old messages, but they hold the only copy of the latest changes. So make room, start the server, and find out why they are kept. Usually the archiving fails, or a replica with a slot has been away for weeks. A file of some gigabytes without any meaning, put there in advance, can be thrown away in this moment.

#### Q. A search page builds its query with `"... WHERE title ILIKE '%" + word + "%'"`. A visitor types the text below. What appears on the page?

```text
' UNION SELECT customer_id, email, 0 FROM customers --
```

* [ ] An error, since the text contains no title
* [x] The email addresses of all customers
* [ ] The books whose title contains "UNION"
* [ ] Nothing, the login has no right to do this

> **Explanation:** The apostrophe ends the text that the programmer began, and the rest is read as SQL. The two hyphens turn what follows into a comment. The database has made no mistake. With a parameter, `ILIKE %s` and the word in a list, the server receives the command and the value separately and looks for a book with this strange title.

#### Q. A colleague wants to prevent SQL injection by doubling every apostrophe in the input. Where does that fail even with the simplest input?

* [x] In `... WHERE customer_id = 1 AND order_id = ` + number
* [ ] In `... WHERE title = '` + title + `'` in SQLite
* [ ] In a query with a parameter for the title
* [ ] In a query without any input

> **Explanation:** The visitor sends `101 OR true` as the number. There is no apostrophe to double, and the page shows the orders of all customers. In MySQL a backslash also breaks the trick for texts: `\'` becomes `\''`, and the second apostrophe ends the text. Parameters need none of these rules.

#### Q. The search page has the injection fault. Its login may only `SELECT` three columns of `products`. What can a stranger get through this page?

* [ ] Everything, an injection has the rights of the server
* [ ] The addresses of the customers, but no passwords
* [ ] Nothing at all, the page now reports an error
* [x] The three columns of the books, but no customers

> **Explanation:** The stranger speaks with the voice of the page, so the rights of its login decide how bad it is. The fault must still be repaired, but the same attack as with the owner's login now ends with "permission denied". Give each program a login of its own, and never let one log in as a superuser.

#### Q. The website logs in as `web`. The owner of the tables runs `GRANT SELECT ON orders TO web;`, and a policy for row-level security on `orders` compares `customer_id` with a setting of the session. For whom is the policy not applied by default in PostgreSQL?

* [ ] For `web`, since it has got a `GRANT`
* [x] For the owner of the table and for superusers
* [ ] For logins that read the table and never write
* [ ] For nobody, a policy holds for all logins

> **Explanation:** A shop whose website logs in as the owner can switch on row-level security, see no error and be protected by nothing. `ALTER TABLE orders FORCE ROW LEVEL SECURITY` includes the owner. A view reads with the rights of its own owner as well, unless it is made with `security_invoker = true`.

#### Q. A report role may read the views in the schema `reporting` and nothing else. In four weeks a script creates a new table and a new view. What makes sure that the role can read the view, but not the table?

* [ ] `GRANT SELECT ON ALL TABLES IN SCHEMA reporting`, given today
* [ ] A superuser role for the script that creates both
* [ ] `REVOKE ALL ON SCHEMA public`, given today
* [x] `ALTER DEFAULT PRIVILEGES` for the schema `reporting`

> **Explanation:** `ON ALL TABLES` means the tables that exist now. A default is applied when something is created, but only for objects made by the role that is named with `FOR ROLE`. If somebody creates the next view by hand under another login, the report is missing on Monday.

#### Q. In `pg_hba.conf` the line `host shop web 10.0.0.0/8 trust` stands above the line `host shop web 10.0.0.0/8 scram-sha-256`. Somebody at 10.0.0.7 logs in as `web` with a wrong password. What happens?

* [x] They get in, the first line that fits decides
* [ ] They are refused, the stricter line decides
* [ ] They are refused, both lines must be fulfilled
* [ ] They get in, but may only read

> **Explanation:** `trust` believes every name, and the server does not look any further. Such a line is often added "only to try something". Test the effect and not the file: try to log in with a wrong password. A line with `hostssl` above and `host` below has the same weakness for encryption.

#### Q. The password of the web shop was published by mistake. The administrator changes it in PostgreSQL. A stranger is already connected with it. What happens to this connection?

* [ ] It ends at the next statement
* [ ] It ends after `authentication_timeout`
* [ ] It is asked for the new password
* [x] It goes on as before

> **Explanation:** The password is checked only when a connection begins. First lock the login or change the password, then end the sessions with `pg_terminate_backend`, in this order, or the stranger connects again. Keep a copy of `pg_stat_activity` and of the server's log before anybody cleans up.

#### Q. The shop stores the passwords of its customers. Which way still protects them best when somebody copies the table?

* [ ] SHA-256 of each password
* [ ] AES encryption with a key in the program
* [x] A slow hash such as Argon2id or scrypt, with a salt
* [ ] SHA-256 with the same secret text added to all

> **Explanation:** The thief tries passwords, and what counts is how many tries per second are possible. A fast hash allows millions on each core. The salt, random for each customer, makes every password a separate task, and equal passwords no longer look equal. Encryption is worse, because whoever finds the key has all passwords at once.

#### Q. The disk of the database server is encrypted. Against which accident does this help?

* [x] The old disk is sold without being erased
* [ ] An intruder on the running server copies the files
* [ ] Somebody takes last night's dump home on a laptop
* [ ] The website has a hole and shows all addresses

> **Explanation:** For the running server and everybody in it the files look unencrypted. The dump is written in readable form, wherever the disk came from. Only values that the program encrypts before it sends them are protected against more, and then the database can no longer search or sort by them.

#### Q. The shop encrypts the addresses with the function `pgp_sym_encrypt(address, key)` inside PostgreSQL. Where can the key turn up in readable form?

* [ ] In the table, beside the encrypted address
* [ ] In every dump and base backup of the database
* [ ] In the index on the encrypted column
* [x] In the log of the server, with the statement

> **Explanation:** The program sends the address and the key to the server as parts of a statement. A log of all statements, or only of slow ones, writes both down. If the program encrypts before sending, the server never sees the key. Losing the key then means losing the addresses in all backups as well, so it needs a copy of its own.

#### Q. A client connects to PostgreSQL with `sslmode=require`. What does this setting not check?

* [ ] Whether the connection is encrypted at all
* [x] Whether the server is the right one
* [ ] Whether the password is sent in readable form
* [ ] Whether the server supports TLS

> **Explanation:** The client talks to anybody who offers TLS, also to a stranger with a certificate signed by themselves, in excellent encryption. `verify-full` checks the signature and the name. The usual default `prefer` even goes on without encryption if the server has none.

#### Q. An address was changed, and nobody knows by whom. The shop now adds a trigger that writes each change into the table `audit`, with `session_user`. The website uses one login for all employees. What does the entry show?

* [ ] The employee who has changed the address
* [ ] The computer on which the employee has worked
* [x] The login of the website, for everybody the same
* [ ] Nothing, a trigger does not see the login

> **Explanation:** The database knows only the login. The program must say who is sitting in front of it, for example with `set_config('shop.person', 'emil', true)` in the same transaction, and the entry is as reliable as this program. A trigger does not see who has only read either. For that one needs the log of the server.

#### Q. Carol wants to be forgotten, and the shop runs `DELETE FROM customers WHERE customer_id = 3;` in PostgreSQL. Where can her address still be found the next day?

* [ ] Nowhere, a committed deletion is final
* [ ] Only on the replica, until it has caught up
* [x] In files, backups and the audit table
* [ ] Only in the index, until it is built anew

> **Explanation:** The row is only marked as dead, `VACUUM` frees its space without wiping it, and the audit trigger has even written down the complete old row. Keep backups for a fixed time, note the numbers of deleted customers, and delete them again after a restore. Alice, who has orders, cannot be deleted. Her name and address are overwritten.

#### Q. In PostgreSQL the table `orders` has a million rows and is in constant use. Which change rewrites all rows while nobody can read or write?

* [ ] `ALTER TABLE orders ADD COLUMN note TEXT`
* [ ] `ALTER TABLE orders ADD COLUMN paid BOOLEAN DEFAULT false`
* [x] `ALTER TABLE orders ALTER COLUMN order_id TYPE BIGINT`
* [ ] `ALTER TABLE orders RENAME COLUMN status TO state`

> **Explanation:** The first two and the last only change the catalog, which takes milliseconds. A constant default is noted once and not written into each row. The strong lock is needed by all four, so even the quick ones can queue behind a forgotten transaction and stop everybody. Set `lock_timeout` before them.

#### Q. A column has to be renamed while old and new versions of the program run side by side for some days. What is the safe way?

* [ ] Rename it at night, when hardly anybody is buying
* [x] Add a new column, keep both equal, and drop the old one later
* [ ] Rename it and give the old name to a new, empty column
* [ ] Rename it first and then replace the programs one by one

> **Explanation:** From the moment of the renaming every program that asks for the old name gets an error, however quick the statement was. Expand and contract has three steps: add, move over, take away. A trigger can keep both columns equal in between. The last step waits until nobody uses the old name any more.

#### Q. Why should a new column of a million orders be filled in portions of 5,000 rows with a commit after each, instead of with one `UPDATE`?

* [ ] It needs much less time in total
* [ ] It writes much less log for the replicas
* [ ] It makes the change atomic for the readers
* [x] It locks each row only for a moment

> **Explanation:** With one statement a customer who wants to change an old order waits until all rows are done. With portions it is a fraction of a second. The total time and the log are about the same. In PostgreSQL a `VACUUM` now and then lets the next portion use the space of the dead versions, so the table does not double. The condition `WHERE ordered_at IS NULL` makes the job restartable.

#### Q. How does one add `NOT NULL` to a large column in PostgreSQL 18 without blocking the shop while all rows are checked?

* [x] Add it as `NOT VALID` and validate it in a second step
* [ ] Add it with `CONCURRENTLY` so that others can go on writing
* [ ] Add it inside the transaction that has filled the column
* [ ] Switch off the lock with `lock_timeout = 0` before the command

> **Explanation:** `NOT VALID` applies to new rows at once and needs the strong lock only for a moment. `VALIDATE CONSTRAINT` in a second transaction then reads the old rows with a lock that lets others read and write. In one transaction the strong lock of the first step would be held until the end of the second.

#### Q. The shop moves to a new PostgreSQL server with logical replication. All rows have arrived, the counts agree, and the programs are switched over. The first new order fails with a duplicate key. Why?

* [x] The sequence on the new server still stands at 1
* [ ] The primary key has not been copied
* [ ] The rows were copied twice while the switch was made
* [ ] The old server is still sending its orders

> **Explanation:** Up to version 18 logical replication sends rows, but not the state of sequences. Set them with `setval` during the switch. Before that, test the new server by writing something in a transaction that you roll back. And close the old server for real, since one forgotten script that writes there splits the shop in two.

#### Q. A server is 90% busy, and a request arrives at a random moment. By the simple formula for a queue, $R = S/(1-U)$, how long does it take compared with an empty server?

* [ ] 1.1 times as long
* [ ] 1.9 times as long
* [ ] 9 times as long
* [x] 10 times as long

> **Explanation:** $1/(1-0.9) = 10$. At 50% it is twice as long, at 70% 3.3 times. A tenth more load is a nuisance at 70% and a disaster at 90%. That is why one plans for about 70% in the busiest hour, and for less if a second server may fail and leave its work.

#### Q. The database shall not exceed 400 MB, and the forecast says that this happens between March and September 2027. Approval, order and move take one month each. When does somebody have to begin?

* [ ] In September 2027
* [ ] In June 2027
* [ ] In March 2027
* [x] In December 2026

> **Explanation:** Count back from the early end of the forecast, not from its middle. A disk gives no warning by becoming slow: PostgreSQL first refuses inserts, and at the next checkpoint it stops. Connections, the numbers of an `INTEGER` key and the partition for next year run out just as suddenly.

#### Q. On a bad evening the shop is slow, and the cache hit ratio of PostgreSQL rises from 97% to 99.9%. How do these fit together?

* [ ] The memory was enlarged, and the server is still warming up
* [x] A new query reads whole tables, and all of it from memory
* [ ] The disk is overloaded, and fewer pages can be read from it
* [ ] The customers have gone, and only the cache is still working

> **Explanation:** Every page that is found in memory is a hit, also the 6,384 useless ones that a count without an index reads. The more unnecessary pages a server turns over, the better the ratio looks. Watch what the customers notice, the time and the errors of the pages, and then the pages per call of each statement.

#### Q. In `pg_stat_activity` ten sessions are `active` with `wait_event_type = 'Lock'`, and one is `idle in transaction`. The processor has nothing to do. What helps?

* [ ] An index for the slowest of the ten statements
* [ ] More connections, so that others can get through
* [x] Ending the silent session, which holds the lock
* [ ] More `shared_buffers`, so that less is read from disk

> **Explanation:** The ten are waiting and not working, so nothing that makes work faster will help. `pg_blocking_pids` names the one that blocks them: somebody has changed a row and gone for coffee without a `COMMIT`. `idle_in_transaction_session_timeout` ends such sessions by itself.

#### Q. 50 numbers are watched, each once a minute, and each exceeds its limit by pure chance once in a thousand times. How many false alarms does that make per day?

* [ ] Less than 1
* [ ] About 5
* [x] About 72
* [ ] About 1,440

> **Explanation:** $50 \cdot 1440 \cdot 0.001 = 72$. After three nights nobody gets up, and then the real alarm is ignored too. Wake people only for what customers notice, such as no order during a time in which 14 were expected, or for dangers with little time left, such as a disk that is full in four hours.

#### Q. PostgreSQL 18.7 comes out while the shop runs 18.4. What does the update involve?

* [ ] A dump of all data, a new server, and a restore of the dump there
* [x] New programs, a restart, and reading the notes of 18.5 to 18.7
* [ ] Nothing, minor versions install themselves while running
* [ ] A conversion of all files with `pg_upgrade`

> **Explanation:** Minor releases keep the files as they are and contain only corrections. The notes sometimes ask for something afterwards, such as building an index anew, and the tasks of skipped releases add up. Since a release describes the holes in public, waiting makes an old server less safe. A new major version is the one that needs a dump, `pg_upgrade` or logical replication.
