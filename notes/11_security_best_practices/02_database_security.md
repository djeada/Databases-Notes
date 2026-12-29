# Database Security

A friend of the bookshop's owner knows a little about computers and asks one evening: "And if somebody breaks in?" Nobody at the table can answer. Breaks in where, and what would he want in a bookshop? The question is too big. This note takes it apart into smaller ones that can be answered: what could happen to the shop, who could do it, and what stands in his way. Each of the smaller ones has its own note, and here you find the way to it.

## What can happen?

There is not much to steal in the cash box, but there are 50,000 customers with their addresses and with the books they have bought. Three kinds of harm are possible. Somebody *reads* what he should not. Somebody *changes* what he should not, a price, an address or an order. Or the data are *gone*, or the shop stands still. The textbooks call the three goals **confidentiality**, **integrity** and **availability**. They are worth keeping apart, because a measure usually helps with one of them. Encryption keeps an address secret and does nothing against a deleted table. A backup brings the table back, and is one more copy that can be stolen.

| What happens | How | Where to read on |
|---|---|---|
| a stranger reads all customers through the search page | the program glues his input into the SQL | [SQL injection](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/06_sql_injection.md) |
| a login can do far more than its work needs | everybody uses the administrator's login | [logins, roles and policies](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/08_identity_authentication_and_access_control.md) |
| a disk, a dump or a password falls into the wrong hands | it was readable, or it was in the source code | [encryption and secrets](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/09_encryption_secrets_and_key_management.md) |
| an address was changed, and nobody knows by whom | there is no record | [traces and rules](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/10_auditing_compliance_and_data_governance.md) |
| somebody uses a hole that was closed months ago | nobody has installed the new release | [settings and updates](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/11_database_hardening_and_patch_management.md) |
| the data are gone, by an attack or by a wrong `DELETE` | there is no backup, or it was deleted as well | [backups](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/01_backup_and_recovery_strategies.md) |
| it has happened, and everybody runs around | nobody has practiced | [the drill](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/12_incident_response_and_disaster_recovery_drills.md) |

Not everybody in this table is a criminal. The wrong `DELETE` comes from a tired colleague with two open windows. Most of the measures help against him too, and that makes them easier to justify.

## Who could do it?

One imagines a stranger who comes from outside and has to open one door after the other. But not everybody begins outside:

![Five people and the doors between them and the addresses. The stranger on the internet meets the search page, the roles and the encryption, but not the login, because the website is already logged in. The administrator and the finder of a dump meet only the encryption in the program](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/11_security_best_practices/02_database_security_doors.svg)

Look at the first line. The stranger never sees the password of the database, and he does not need it. The website is logged in already, and if the search page has a fault, he speaks with the website's voice. A strong password does nothing against him. What decides the size of the damage is what the *website* may do. And whoever finds last night's dump in the trash has walked around all doors but one.

So no single measure is enough, and for each person there should be more than one. This is called **defense in depth**. The point is not to have as many measures as possible, but that a mistake in one of them is not yet a disaster.

## How does our shop stand?

It is easy to think well of one's own security, so let us try it out. The program [`shop_check.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/11_security_best_practices/shop_check.py) takes the login of the shop program and tries nine things that this login should better not be able to do. It undoes each of them. Run it only on a server of your own. Our practice shop was set up in the quickest way, with one login for everything:

<!-- run: postgres -->
```console
$ python -m shop_check
get in without a password               possible
talk to the server without encryption   possible
drop the table with the orders          possible
read the password hashes                possible
start a program on the server           possible
let a statement run for a day           possible
log in without a line in the log        possible
read all email addresses                possible
find an address in the raw files        possible
9 of 9
```

Nine of nine. This is not carelessness. It is what one gets if one installs a database, follows the first tutorial, and is glad that it works.

Now we spend a few minutes. The program gets a login of its own with a password and only the rights that it needs. The server gets a certificate, a line in the log for each login, and a time limit. The file `pg_hba.conf` says who may come in and how, and now it admits only this login, only encrypted and only with its password:

```console
$ psql -q -c "CREATE ROLE web LOGIN PASSWORD 'k7Tq-w2Zr-9fLm'" -c "ALTER ROLE web SET statement_timeout = '5s'"
$ psql -q -c "GRANT SELECT ON customers, products TO web" -c "GRANT SELECT, INSERT ON orders, order_items TO web"
$ openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 365 -subj "/CN=db.shop.internal" -keyout $PGDATA/server.key -out $PGDATA/server.crt 2> /dev/null
$ psql -q -c "ALTER SYSTEM SET ssl = on" -c "ALTER SYSTEM SET log_connections = on"
$ cat > $PGDATA/pg_hba.conf <<'END'
> local   all  all                trust
> hostssl shop web  127.0.0.1/32  scram-sha-256
> END
$ psql -c "SELECT pg_reload_conf()" > /dev/null; sleep 0.5
$ DATABASE_URL="postgresql://web:k7Tq-w2Zr-9fLm@127.0.0.1/shop" python -m shop_check
get in without a password               no
talk to the server without encryption   no
drop the table with the orders          no
read the password hashes                no
start a program on the server           no
let a statement run for a day           no
log in without a line in the log        no
read all email addresses                possible
find an address in the raw files        possible
2 of 9
```

(The first line of the file is left for the administrator on the machine itself, and for our practice server only. The note about logins shows what belongs there.)

Seven of nine are closed. The two others are more interesting. The website can still read all addresses, because it has to write to the customers. Here roles come to an end, and one has to ask whether the *search page* needs this right too, or whether it gets a login of its own. And the address is still in the raw files. No role helps against somebody who has the disk, only encryption does.

And the check itself? It finds what somebody has thought of when he wrote it. It does not know whether the search page glues its SQL together, whether the password is on a note at the screen, or whether last night's backup can be restored. "Two of nine" is a list of things to do and no grade for security.

## Where to begin

With limited time, the order matters. Take first what costs little and helps against several people of the figure at once. For our shop that would be:

1. Restore a backup, and put a copy where the database server cannot delete it. This is the only measure that helps after all others have failed.
2. Take the administrator's rights away from the shop program. You have just seen that this is a matter of minutes.
3. Search the source code for SQL that is glued together, and use parameters.
4. Move the server into a private network, and write the dates of the next releases into the calendar.
5. Take the passwords out of the source code, and change them, since the old ones remain in its history.

After that come encryption in the program, an audit trail and the finer policies. They cost more work, and they bring new ways to fail: a lost key destroys the data as thoroughly as a fire. Whether they are worth it depends on what you keep. For birthdays and book titles one can argue about it. For health data there is nothing to argue, and the best protection is again a different one: do not keep what you do not need.

## Questions

<details>
<summary>1. A colleague says: "Our database is in a private network, so the search page cannot be dangerous." What does he overlook?</summary>

The stranger does not talk to the database. He talks to the website, which must be reachable for everybody, and the website is in the private network. The fault in the search page carries his statement through the door. The private network helps against those who want to connect to the database directly.

</details>

<details>
<summary>2. Somebody gets hold of the password of the website's login. Which harm is possible after our few minutes of work, and which is not?</summary>

If he also reaches the server, he can read all customers, products and orders, and insert false orders. He cannot change prices, delete orders, drop tables, read the password hashes or start programs. For reading, the damage is done, and for changing it is limited. The log contains a line about his login, but only somebody who looks at it will notice.

</details>

<details>
<summary>3. Assign to confidentiality, integrity or availability: a wrong <code>UPDATE</code> sets all prices to 1 cent; a dump lies in a public folder; the disk is full, and the shop accepts no orders.</summary>

The prices are a matter of integrity, the dump of confidentiality, the full disk of availability. No attacker was necessary in any of the three. The first one needs a backup or a history of the prices, the second encryption and a better place, the third a limit and an alarm.

</details>
