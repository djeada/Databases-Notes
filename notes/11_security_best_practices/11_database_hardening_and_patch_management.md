# Database Hardening and Patch Management

The bookshop has rented a machine. PostgreSQL is installed in two minutes, the program connects, the first order arrives. Was that all? A fresh installation is made so that a beginner can start at once. It does not know that the addresses of customers will be in it, or who else can reach the machine.

And then there is time. A server that was safe on the day of its installation has not changed a year later, but in this year other people have found errors in it, and published them. So there are two questions. Which settings must be different from the ones we got? And how do we notice that we have fallen behind?

## What a fresh installation looks like

We make a new, empty server and look at its rules for logging in:

<!-- run: postgres varies: time -->
```console
$ initdb --pgdata=fresh --username=postgres | grep '^initdb'
initdb: warning: enabling "trust" authentication for local connections
initdb: hint: You can change this by editing pg_hba.conf or using the option -A, or --auth-local and --auth-host, the next time you run initdb.
$ grep -vE '^(#|$)' fresh/pg_hba.conf
local   all             all                                     trust
host    all             all             127.0.0.1/32            trust
host    all             all             ::1/128                 trust
local   replication     all                                     trust
host    replication     all             127.0.0.1/32            trust
host    replication     all             ::1/128                 trust
```

The program itself warns us. `trust` means that everybody who can reach the server on this machine may be every user, the administrator included, without a password. For a laptop this is comfortable. On a server every program that runs there, and every fault in one of them, has the whole database. A package or an image that was made by somebody else may come with other rules, so do not guess, look into the file. How to write a better one is the subject of the note about [logins and roles](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/08_identity_authentication_and_access_control.md).

Next, the directory with the data. Whoever can read its files needs no login at all, as we have seen with the [raw file of the table](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/09_encryption_secrets_and_key_management.md). PostgreSQL insists on this point. If other users of the machine may read the directory, it does not even start:

<!-- run: postgres varies: time /"[^"]*fresh"/ -->
```console
$ chmod 755 fresh; pg_ctl start --silent --pgdata=fresh --options="-p 5433 -k $PWD" --log fresh.log 2> /dev/null; grep -oE '(FATAL|DETAIL).*' fresh.log
FATAL:  data directory "/tmp/s/tmpnrt0bffw/postgres/fresh" has invalid permissions
DETAIL:  Permissions should be u=rwx (0700) or u=rwx,g=rx (0750).
$ chmod 700 fresh; pg_ctl start --silent --pgdata=fresh --options="-p 5433 -k $PWD" --log fresh.log
```

Now it runs. By default it listens only to the machine itself:

```console
$ psql -p 5433 -U postgres postgres -c "SELECT name, setting FROM pg_settings WHERE name IN ('listen_addresses', 'ssl', 'log_connections', 'log_statement', 'statement_timeout', 'temp_file_limit', 'password_encryption', 'data_checksums') ORDER BY name"
        name         |    setting
---------------------+---------------
 data_checksums      | on
 listen_addresses    | localhost
 log_connections     |
 log_statement       | none
 password_encryption | scram-sha-256
 ssl                 | off
 statement_timeout   | 0
 temp_file_limit     | -1
(8 rows)
```

Some of these are good. Passwords are stored in the modern form, and since version 18 the pages of the files have checksums, so that a defect of the disk is noticed. The others are made for the beginner. The connection is not encrypted, nobody writes down who has logged in, and a statement may run for days and fill the disk.

Other databases have other habits. MySQL, asked for its built-in defaults, answers:

<!-- run: mysql -->
```console
$ mysqld --no-defaults --verbose --help 2> /dev/null | grep -E '^(bind-address|local-infile|require-secure-transport) '
bind-address                                                 *
local-infile                                                 FALSE
require-secure-transport                                     FALSE
```

The star means that it listens on every network address of the machine, and it does not insist on encryption. "Secure by default" is a thing to look up for each product and each version, not to assume.

## The administrator of the database owns the machine

Why is it so bad if the shop program logs in as the administrator? Because the superuser can do more than read all tables. He can start programs on the server. Here are two harmless ones, which name the operating system and count the files in the data directory:

<!-- run: postgres -->
```console
$ psql -p 5433 -U postgres postgres -c "CREATE TABLE answer (line TEXT)" -c "COPY answer FROM PROGRAM 'uname -s; ls | wc -l'" -c "SELECT * FROM answer"
CREATE TABLE
COPY 2
 line
-------
 Linux
 24
(2 rows)
$ psql -p 5433 -U postgres postgres -c "CREATE ROLE web LOGIN" -c "SET ROLE web" -c "COPY (SELECT 1) TO PROGRAM 'cat'" -c "CREATE TABLE notes (n INT)"
CREATE ROLE
SET
ERROR:  permission denied to COPY to or from an external program
DETAIL:  Only roles with privileges of the "pg_execute_server_program" role may COPY to or from an external program.
HINT:  Anyone can COPY to stdout or from stdin. psql's \copy command also works for anyone.
ERROR:  permission denied for schema public
LINE 1: CREATE TABLE notes (n INT)
                     ^
$ pg_ctl stop --silent --pgdata=fresh
```

This is not a fault, it is a tool for administrators. But together with an [injected statement](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/06_sql_injection.md) in the search page it means that a stranger is on the machine. For the ordinary role both attempts end with an error. That is the most valuable setting in this whole note, and it costs nothing: the program is not a superuser. For the same reason the server runs under its own user of the operating system, one that owns the data directory and nothing else.

The last error is younger than many databases. Until version 14 everybody was allowed to create tables in the schema `public`. The [release notes of version 15](https://www.postgresql.org/docs/release/15.0/) changed this for new databases and add that upgrading a cluster or restoring a dump "will preserve `public`'s existing permissions". So a database that has been moved from version to version for ten years still has the old gap. One question tells you, and `REVOKE CREATE ON SCHEMA public FROM PUBLIC` closes it:

```sql
SELECT has_schema_privilege('public', 'public', 'CREATE') AS everybody_may_create;
```
```text
 everybody_may_create
----------------------
 f
(1 row)
```

## Write down what you want, and compare

A list of settings on a wiki page is read once. A list that the database can compare with itself is worth more. We put our wishes into a table, and a view shows where the server deviates:

```sql
CREATE TABLE baseline (name TEXT PRIMARY KEY, wanted TEXT NOT NULL);
INSERT INTO baseline VALUES
    ('password_encryption', 'scram-sha-256'), ('data_checksums', 'on'), ('ssl', 'on'),
    ('log_connections', 'on'), ('log_statement', 'ddl'),
    ('statement_timeout', '30s'), ('idle_in_transaction_session_timeout', '1min'), ('temp_file_limit', '1GB');
CREATE VIEW deviations AS
SELECT name, wanted, current_setting(name) AS now, context
FROM baseline JOIN pg_settings USING (name)
WHERE current_setting(name) <> wanted ORDER BY name;

SELECT * FROM deviations;
```
```text
CREATE TABLE
INSERT 0 8
CREATE VIEW
                name                 | wanted | now  |      context
-------------------------------------+--------+------+-------------------
 idle_in_transaction_session_timeout | 1min   | 0    | user
 log_connections                     | on     |      | superuser-backend
 log_statement                       | ddl    | none | superuser
 ssl                                 | on     | off  | sighup
 statement_timeout                   | 30s    | 0    | user
 temp_file_limit                     | 1GB    | -1   | superuser
(6 rows)
```

Six of eight. The view can also write the commands, and `\gexec` in `psql` runs each line of the answer as a statement:

```sql
SELECT format('ALTER SYSTEM SET %I = %L', name, wanted) FROM deviations \gexec
SELECT pg_reload_conf();
```
```text
ALTER SYSTEM
ALTER SYSTEM
ALTER SYSTEM
ALTER SYSTEM
ALTER SYSTEM
ALTER SYSTEM
 pg_reload_conf
----------------
 t
(1 row)
```

```console
$ sleep 0.5; psql -c "SELECT * FROM deviations"
 name | wanted | now | context
------+--------+-----+---------
(0 rows)
```

No deviations any more. We could go home. But let us try one of them, the encryption:

<!-- run: postgres varies: time -->
```console
$ psql "host=127.0.0.1 sslmode=require" -c "SELECT 1"
psql: error: connection to server at "127.0.0.1", port 5432 failed: server does not support SSL, but SSL was required
$ grep -oE 'LOG:.*(ssl|SSL|certificate).*' postgres.log
LOG:  parameter "ssl" changed to "on"
LOG:  could not load server certificate file "server.crt": No such file or directory
LOG:  SSL configuration was not reloaded
```

The setting says `on`, and the server cannot do it, because it has no certificate. It says so in one line of its log, and continues without encryption. It is even worse than it looks. If this server is restarted next month, it will not start, since at the start a missing certificate is a fatal error. A setting is a wish. What counts is the effect, so test the effect. We give it a certificate (a self-signed one, only good enough for this test; the [note about encryption](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/09_encryption_secrets_and_key_management.md) makes a proper one) and ask again:

```console
$ openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 365 -subj "/CN=db.shop.internal" -keyout $PGDATA/server.key -out $PGDATA/server.crt 2> /dev/null
$ psql -c "SELECT pg_reload_conf()" > /dev/null; sleep 0.5
$ psql "host=127.0.0.1 sslmode=require" -c "SELECT version, cipher FROM pg_stat_ssl WHERE pid = pg_backend_pid()"
 version |         cipher
---------+------------------------
 TLSv1.3 | TLS_AES_256_GCM_SHA384
(1 row)
```

Let a program run the comparison every night and report deviations, and run it yourself after every change of the server. Somebody will switch something off during an incident, "only for a moment".

## Which limits really hold?

The view has a column `context` that is easy to overlook. It says who may change a setting. `superuser` means only the administrator (or a role that he has allowed to do it), and `user` means everybody, for his own session. We try this as the role of the website:

```console
$ psql -q -c "CREATE ROLE web LOGIN CONNECTION LIMIT 2" -c "ALTER SYSTEM SET temp_file_limit = '10MB'" -c "SELECT pg_reload_conf()" > /dev/null; sleep 0.5
$ psql -U web -c "SELECT count(*) FROM (SELECT n FROM generate_series(1, 3000000) AS n ORDER BY random()) AS t"
ERROR:  temporary file size exceeds "temp_file_limit" (10240kB)
$ psql -U web -c "SET temp_file_limit = -1" -c "SET statement_timeout = 0" -c "SHOW statement_timeout"
ERROR:  permission denied to set parameter "temp_file_limit"
SET
 statement_timeout
-------------------
 0
(1 row)
$ for i in 1 2; do (psql -U web -c "SELECT pg_sleep(2)" > /dev/null &); done; sleep 1; psql -U web -c "SELECT 'third'" 2>&1 | grep -o 'FATAL.*'
FATAL:  too many connections for role "web"
```

The big sort is stopped before it fills the disk, and the role cannot lift this limit. It cannot open more than two connections either. But the time limit of 30 seconds is gone after one `SET`. So `statement_timeout` protects you from a clumsy query of your own program, which is the usual case and a good reason to have it. It does not protect you from somebody who has taken over the program.

## Who can reach the door?

All these rules matter only for somebody who gets as far as the server. A login page for customers must be on the internet. A database need not be. It belongs in a private network in which only the machines of the shop can talk to it, and `listen_addresses` names the address in this network and not `*`. In front of it a firewall admits only the web servers and the machine from which you administer. Then `pg_hba.conf` names the same addresses again. These are three lists that say the same thing, and that is intended. If somebody makes a mistake in one of them, two are left.

Test it from outside, because only that shows the effect. `psql -h` with the public address from your home should get no answer at all, not even a question for a password. If the provider of a cloud runs the server, he takes over a part of the work, usually the operating system and the installation of patches. Read which part it is. The roles, the network rules and the question of who may see what remain yours.

What is not there cannot be attacked. So remove extensions that nobody uses, sample databases, and the accounts of people and programs that are gone. The backups need their own account that the database server cannot use to delete them, as the note about [backups](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/01_backup_and_recovery_strategies.md) explains.

## Falling behind

Suppose that everything is right on September 25, 2025, the day on which PostgreSQL 18.0 came out. The shop installs it and touches nothing any more. This is what the [security page](https://www.postgresql.org/support/security/) of the project lists for version 18 since then:

![Bars for the releases 18.1 to 18.7 with the number of security holes closed in each: 2, 5, 0, 11, 28 and 52, together 98; 18.5 was never published](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/11_security_best_practices/11_database_hardening_and_patch_management_holes.svg)

Together these are $2+5+0+11+28+52=98$ closed holes in less than 14 months. The holes were there from the beginning. But since the release each of them is described in public, together with the corrected source code, and whoever wants to attack an old server only has to read. That is why a security patch makes the *unpatched* servers less safe.

The number alone does not say how urgent it is. Each entry has a line like `AV:N/AC:L/PR:L/UI:N`, and the third part is the most interesting for us. `PR:L` means that the attacker needs an ordinary login, `PR:N` that he needs none. Of the 98 there are 17 without a login, the red part of the bars. (In 7 of these somebody has to help him without knowing it, which the last part says with `UI:R`.) For all the others he first has to get in, and this is the moment when the separate roles and the closed network pay off. They give you days for the installation where others have hours.

## How to read a release note

Take the [note of 18.7](https://www.postgresql.org/docs/release/18.7/) from November 12, 2026. It is long, but the first ten lines answer the questions in the order in which you need them.

Is it a small step or a big one? From 18.6 to 18.7 only the last number changes, a **minor release**. It contains corrections and no new features, and the note says that "a dump/restore is not required for those running 18.X". The files stay as they are. You replace the programs and restart the server.

Is there something to do afterwards? Here most people stop reading too early. This note has two such points. Some bugs "could result in index corruption", so you search the text for `REINDEX`, compare the descriptions with your indexes, and build those anew. And "existing incremental backup files should not be trusted". Whoever uses them must take a new full backup after the update. An automatic installation at night does neither of the two.

Have you skipped releases? The note refers to section E.2 for those who come from a version before 18.6. The tasks of all skipped releases add up, so somebody who comes from 18.2 has to read the beginning of each one.

Does it change something that we use? Search for your own things: the names of your extensions, `row security`, `ON CONFLICT`. In 18.7 you find that `INSERT ... ON CONFLICT` could show rows that a policy should have hidden (CVE-2026-120154). If the shop separates its publishers with [row level security](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/08_identity_authentication_and_access_control.md), this one is about us.

## Installing it

First you have to know what you have. It is more than one version:

<!-- run: postgres varies: /OpenSSL.*/ -->
```console
$ psql -Atc "SELECT 'server ' || current_setting('server_version')"; pg_dump --version
server 18.7
pg_dump (PostgreSQL) 18.7
$ python -c "import psycopg, ssl; print('psycopg', psycopg.__version__, 'with libpq', psycopg.pq.version()); print(ssl.OPENSSL_VERSION)"
psycopg 3.3.11 with libpq 180007
OpenSSL 3.0.13 30 Jan 2024
$ psql -q -c "CREATE EXTENSION pg_stat_statements VERSION '1.10'" -c "SELECT name, installed_version, default_version FROM pg_available_extensions WHERE installed_version <> default_version"
        name        | installed_version | default_version
--------------------+-------------------+-----------------
 pg_stat_statements | 1.10              | 1.12
(1 row)
```

The server and the driver come from different places and are updated separately. The last answer is a small trap. New programs bring new versions of the extensions, but in the database the old one stays until somebody runs `ALTER EXTENSION pg_stat_statements UPDATE`, in each database.

The installation itself is quick. We put 300,000 customers into the table and restart:

<!-- run: postgres varies: number -->
```console
$ psql -q -c "INSERT INTO customers SELECT n, 'Customer ' || n, n || '@example.com' FROM generate_series(4, 300000) AS n" -c CHECKPOINT
$ time -p pg_ctl restart --silent --log postgres.log
real 0.20
user 0.00
sys 0.00
```

Less than a second here, a little more on a large and busy server. All connections break, so the program must notice this and connect again. The order of the work takes more time than the work. Read the note, install the release on a test server that was restored from last night's backup, and run the tests of the shop there. Then install it on a replica, and then on the main server. Afterwards ask for the version and for the deviations. The project itself writes on its [versioning page](https://www.postgresql.org/support/versioning/) that it "considers performing minor upgrades to be less risky than continuing to run an old minor version".

When does all this happen? If you wait for a quiet day, never. The [roadmap](https://www.postgresql.org/developer/roadmap/) names the dates in advance. The next ones are February 11, April 8 and June 10, 2027. Put them into the calendar with the name of a person, and agree on two times, for instance: seven days for ordinary releases, and one day if a hole can be used without a login. The numbers are an agreement and no law of nature. What matters is that somebody notices when they are missed.

A **major release**, from 18 to 19, is a different kind of work. The files have to be converted, statements can behave differently, and it needs the plan of a [migration](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/04_database_migration.md). But it cannot be postponed forever. A major version is supported for five years, version 18 until November 14, 2030. After this date holes are still found, and nobody closes them for you.

## Questions

<details>
<summary>1. The nightly comparison reports no deviation. Which of these could still be wrong: the certificate has expired, the firewall is open, <code>web</code> is a superuser, version 18.2 is running?</summary>

All four. The view compares only the values in its list. The version could be added easily, and so could a query that counts the superusers in `pg_roles`. The certificate and the firewall cannot be seen in the settings, they need a test from outside: connect with `verify-full` from the web server, and try to connect from a machine that must not get in.

</details>

<details>
<summary>2. A colleague sets <code>statement_timeout</code> to 5 seconds for the whole server, because the website must be fast. The next morning the prices of the publishers are the old ones. Why, and what would be better?</summary>

A value for the whole server is valid for everybody, also for the nightly import that updates all prices in one statement, and for the migration that builds an index for ten minutes. Both are stopped. (The backup is not, since `pg_dump` switches the limit off for itself.) It is better to set it for the role that needs it, `ALTER ROLE web SET statement_timeout = '5s'`, and to leave the others alone.

</details>

<details>
<summary>3. A hole has the entry <code>PR:L</code>, so a login is necessary. The shop has only one login, for the website, and no strangers have it. Can the patch wait?</summary>

A few days perhaps, not for months. If the website has a fault through which strangers can run statements, then they have this login. An employee's laptop or an old password in the history of the source code are other ways. `PR:L` means that two things must go wrong instead of one.

</details>

<details>
<summary>4. After the update to 18.7 the server runs, and all tests are green. What is still missing according to the release note?</summary>

Search the note for `REINDEX`, and rebuild the indexes that are affected. If you use incremental backups, take a new full one. Neither shows up in a test, because a corrupt index gives a wrong answer without an error, and a bad backup is noticed on the day on which you need it.

</details>
