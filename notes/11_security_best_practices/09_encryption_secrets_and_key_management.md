# Encryption, Secrets, and Key Management

The bookshop replaces a disk in its database server, and the old one turns up at a flea market. The buyer does not know the password of the database. He does not need it either:

<!-- run: postgres -->
```console
$ psql -q -c CHECKPOINT
$ strings $PGDATA/$(psql -Atc "SELECT pg_relation_filepath('customers')")
Carol%carol@example.com
	Bob!bob@example.com
Alice%alice@example.com
```

These are the raw bytes of the table's file, and we have asked the server only for its name. Passwords and [access rights](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/08_identity_authentication_and_access_control.md) are questions that the server asks. If somebody reads the files without the server, nobody asks. Then only encryption helps.

But "we encrypt our data" says very little. There are at least four places for the lock, and each of them leaves other doors open. We shall store the same kind of address in several ways, look for it everywhere, and then come to the question that is harder than encryption: where is the key?

## Looking for an address

The program [`where_is_it.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/11_security_best_practices/where_is_it.py) stores the addresses of three invented customers. The first is stored as it is. The second is encrypted by the database, with the function `pgp_sym_encrypt` of the extension [`pgcrypto`](https://www.postgresql.org/docs/18/pgcrypto.html). The third is encrypted in the program before it is sent. Then the program searches for the three addresses, and for the keys as well:

```console
$ python -m where_is_it
readable in                   plain      pgcrypto   program    key
SELECT by the administrator   yes        -          -          -
log of the statements         yes        yes        -          pgcrypto
file of the table             yes        -          -          -
write-ahead log               yes        -          -          -
dump                          yes        -          -          -
```

The first column is no surprise. A dump contains everything in readable form, and so does the [log of all changes](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/07_crash_recovery_in_databases.md). The second column looks good, but one line of it is worse than without encryption. The database can only encrypt what it is told, so the program has sent the address *and the key* to the server. The program had switched on the log of all statements, and there they are:

```console
$ grep -A1 'pgp_sym_encrypt' postgres.log | grep -oE '(execute|Parameters).*'
execute <unnamed>: INSERT INTO addresses VALUES ('pgcrypto', pgp_sym_encrypt($1, $2))
Parameters: $1 = 'egon@example.com', $2 = 'the-key-for-egon'
```

A log of slow statements is enough for that, and an administrator can switch it on whenever he likes. The third column is empty. The server has never seen this address, so it cannot lose it.

Two more places for the lock do not appear in the table. Encryption of the **disk** happens below the database, in the operating system or in the storage of the cloud. For the running server, and for everybody who has got into it, all files look as they did above. PostgreSQL's documentation [says so](https://www.postgresql.org/docs/18/encryption-options.html): it "does not protect against attacks while the file system is mounted". It is made for the flea market. And encryption of the **connection**, TLS, protects the way between program and server, and nothing at either end.

![Where the address can be read: seven places from the website to the dump, for five kinds of protection. Disk encryption closes only the removed disk, TLS only the network, pgcrypto leaves the network and the log open together with the key, encryption in the program closes everything except the program itself](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/11_security_best_practices/09_encryption_secrets_and_key_management_places.svg)

So the choice begins with the accident that you are afraid of:

| Accident | Disk | TLS | `pgcrypto` | In the program |
| --- | --- | --- | --- | --- |
| A disk is sold or stolen | helps | no | helps | helps |
| A dump is copied | no | no | helps | helps |
| Somebody listens in the network | no | helps | no | helps |
| Somebody reads the server's log | no | no | no, the key is in it | helps |
| An intruder has the administrator's rights | no | no | only until the next query | helps |
| An intruder has the website | no | no | no | no |

"Helps" is meant for the columns that are encrypted. The last line has no cure, because the website must be able to read the addresses in order to send a parcel. Disk and TLS cost almost nothing and need no change in any program, so switch on both. The other two are for a few columns that would really hurt, and between them the last one is usually the better choice. Backups need [encryption of their own](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/01_backup_and_recovery_strategies.md).

## Encrypting in the program

We take the library [`cryptography`](https://cryptography.io/en/latest/hazmat/primitives/aead/) and the method AES-GCM, which encrypts and also notices every change of the encrypted text. Never invent such a method yourself. What remains to be decided is hard enough.

```python
import hashlib, hmac, os, psycopg
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

KEYS = {1: AESGCM.generate_key(bit_length=256)}  # in real life they come from outside

def encrypt(text, customer_id, version=1):
    nonce = os.urandom(12)
    return bytes([version]) + nonce + AESGCM(KEYS[version]).encrypt(nonce, text.encode(), b"%d" % customer_id)

def decrypt(secret, customer_id):
    version, nonce, rest = secret[0], secret[1:13], secret[13:]
    return AESGCM(KEYS[version]).decrypt(nonce, rest, b"%d" % customer_id).decode()

a, b = encrypt("alice@example.com", 1), encrypt("alice@example.com", 1)
print(len("alice@example.com"), len(a), a == b, decrypt(a, 1) == decrypt(b, 1))
```
```text
17 46 False True
```

The same address, encrypted twice, gives two different texts, because each time 12 random bytes, the **nonce**, are mixed in. That is intended. Otherwise everybody could see which customers have the same address. The nonce is no secret and is stored in front. Together with the 16 bytes that detect changes and one byte for the number of the key, 17 bytes become 46.

A nonce must never be used twice with the same key. How safe is chance? Among $n$ random values out of $2^{96}$ the probability of a pair is about $n^2/2^{97}$. Even after four billion encryptions, $n=2^{32}$, it is $2^{64-97}=2^{-33}$, one in eight billion. This number is also the [limit in the standard](https://csrc.nist.gov/pubs/sp/800/38/d/final). A shop with 50,000 customers will not reach it.

Now we store the addresses of our customers in this form. The third argument of `encrypt` was the number of the customer. It is not encrypted, but it is included in the check:

```python
db = psycopg.connect(os.environ["DATABASE_URL"], autocommit=True)
db.execute("ALTER TABLE customers ADD COLUMN email_secret BYTEA, ADD COLUMN email_index BYTEA")
SEARCH_KEY = os.urandom(32)

def index(email):
    return hmac.digest(SEARCH_KEY, email.lower().encode(), hashlib.sha256)

for customer_id, email in db.execute("SELECT customer_id, email FROM customers").fetchall():
    db.execute("UPDATE customers SET email_secret = %s, email_index = %s WHERE customer_id = %s",
               [encrypt(email, customer_id), index(email), customer_id])
db.execute("ALTER TABLE customers DROP COLUMN email, ADD UNIQUE (email_index)")

row = db.execute("SELECT customer_id, name, email_secret FROM customers WHERE email_index = %s", [index("Bob@example.com")]).fetchone()
print(row[1], decrypt(row[2], row[0]))
```
```text
Bob bob@example.com
```

The last lines show the price and how one pays it. The database can no longer compare the addresses, because every encrypted text is unique. For the login page we need exactly one kind of question, "who has this address?", and for that a second column holds a keyed hash. Equal addresses have equal hashes, so the search and the `UNIQUE` constraint work. This gives something away: whoever sees the table learns which values are equal. For addresses, which are all different, that is nothing. For a column with the gender or the country it would be nearly everything. Searching for a part of the address, sorting, and `lower(email)` in SQL are gone for good. And one thing is easy to miss: `DROP COLUMN` hides the old column and does not wipe it. The readable addresses [stay in the file](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/10_auditing_compliance_and_data_governance.md) until the table is written anew, for example by `VACUUM FULL`.

What is the customer's number good for? Suppose that someone with access to the database, but without the key, replaces Alice's address by Bob's encrypted one, so that Alice's next letter goes to Bob:

```python
db.execute("UPDATE customers SET email_secret = (SELECT email_secret FROM customers WHERE customer_id = 2) WHERE customer_id = 1")
secret = db.execute("SELECT email_secret FROM customers WHERE customer_id = 1").fetchone()[0]
try:
    print(decrypt(secret, 1))
except InvalidTag:
    print("this does not belong to customer 1")
```
```text
this does not belong to customer 1
```

Without the number the text would have been decrypted without complaint. Encryption hides a value. It does not say by itself where the value belongs.

## On the way

Our server and the website talk to each other through a network. For TLS the server needs a certificate, a file that says "this key belongs to `db.shop.example`" and is signed by somebody whom the client trusts. Inside a company one can be this somebody oneself. The first command makes the shop's own authority, the other two a certificate for the server:

```console
$ openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -days 3650 -subj "/CN=Bookshop CA" \
>   -keyout ca.key -out ca.crt 2>/dev/null
$ openssl req -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -subj "/CN=db.shop.example" \
>   -addext "subjectAltName=DNS:db.shop.example" -keyout server.key -out server.csr 2>/dev/null
$ openssl x509 -req -in server.csr -CA ca.crt -CAkey ca.key -copy_extensions copy -days 90 -out server.crt 2>/dev/null
$ cp server.crt server.key $PGDATA; psql -q -c "ALTER SYSTEM SET ssl = on" -c "SELECT pg_reload_conf()" > /dev/null; sleep 1
$ psql "host=db.shop.example hostaddr=127.0.0.1 sslmode=verify-full sslrootcert=ca.crt" \
>   -c "SELECT ssl, version, cipher FROM pg_stat_ssl WHERE pid = pg_backend_pid()"
 ssl | version |         cipher
-----+---------+------------------------
 t   | TLSv1.3 | TLS_AES_256_GCM_SHA384
(1 row)
```

That works. But the interesting word is `verify-full`, and most programs do not say it. The next program, [`tls_modes.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/11_security_best_practices/tls_modes.py), tries four values of `sslmode` with three servers: one without TLS, ours, and one that belongs to a stranger. The stranger has written `db.shop.example` into a certificate as well, but could only sign it himself. A listener in the middle records every byte and looks for an address:

```console
$ python -m tls_modes
sslmode       without TLS   with TLS      the server of a stranger
disable       readable      readable      accepted
prefer        readable      unreadable    accepted
require       refused       unreadable    accepted
verify-full   refused       unreadable    refused
```

`prefer` is what you get if you say nothing. It encrypts if the server offers it, and otherwise it goes on without a word. `require` always encrypts, but it does not ask with whom it is talking. It hands the addresses to the stranger, in excellent encryption. Only `verify-full` checks the signature and the name. (`verify-ca`, which is not in the table, checks the signature alone.) So the setting belongs into the configuration of every client, together with the file `ca.crt`. The file `ca.key`, with which new certificates can be signed, belongs on no server at all.

The server can insist as well. In [`pg_hba.conf`](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/08_identity_authentication_and_access_control.md) a line that begins with `hostssl` fits only encrypted connections. But one more line with `host` below it lets everybody else in. And certificates end. Ours is valid for 90 days, and on day 91 the shop stands still although nothing is broken. Let a program renew it, and another one look at the date:

```console
$ openssl x509 -in server.crt -noout -checkend $((30 * 86400)); openssl x509 -in server.crt -noout -checkend $((100 * 86400))
Certificate will not expire
Certificate will expire
```

It is good for another 30 days, and not for another 100.

## Passwords are not encrypted

If the shop encrypts the passwords of its customers, then somebody who gets the key gets all passwords, and many people use theirs elsewhere too. The shop does not need to read them. It only has to recognize them. So one stores a **hash**, from which there is no way back, as in the login of the note on [SQL injection](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/06_sql_injection.md):

<!-- run: postgres varies: hex -->
```python
def slow_hash(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=5)

for name in ("Alice", "Bob"):
    print(name, hashlib.sha256(b"summer").hexdigest()[:16], slow_hash("summer", os.urandom(16)).hex()[:16])
```
```text
Alice e83664255c6963e9 3be31c2be46126b4
Bob e83664255c6963e9 25c93aa5c18c1d5c
```

Alice and Bob have the same password. The simple SHA-256 in the second column shows it at once, and a list with the hashes of all common passwords would find both in one step. The random **salt**, stored next to the hash, makes each of them a separate task. And the function is slow on purpose. A thief does not go backwards. He tries, and then it matters how many tries per second he has. `scrypt` also needs memory for each try, with these numbers

$$
128\cdot N\cdot r=128\cdot2^{14}\cdot8=16{,}777{,}216\ \mathrm{bytes} ,
$$

so a graphics card with 16 GB has room for about a thousand tries at a time and not for millions. The numbers come from the [recommendations of OWASP](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html), which prefer Argon2id if your language has it. What the speed means for different passwords is calculated in the note on [access control](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/08_identity_authentication_and_access_control.md).

## Where is the key?

All of this has moved the problem. Instead of 50,000 addresses, 32 bytes must be kept secret now. These, and the password of the database, are the real treasure, and they like to appear in unexpected places. One is the history of the source code. A programmer notices the password in a file and removes it:

<!-- run: postgres -->
```console
$ git init -q code; cd code; git config user.name shop; git config user.email shop@example.com
> echo 'URL = "postgresql://web:J4tq-Zw8n@db/shop"' > settings.py; git add .; git commit -qm "Settings"
> echo 'URL = os.environ["DATABASE_URL"]' > settings.py; git commit -qam "Remove the password"
> cat settings.py; echo ---; git log -p --format=%s | grep J4tq
URL = os.environ["DATABASE_URL"]
---
-URL = "postgresql://web:J4tq-Zw8n@db/shop"
+URL = "postgresql://web:J4tq-Zw8n@db/shop"
```

It is still there, for everybody who has a copy. Such a password is burned. Replace it first, and think about cleaning the history afterwards. Another place is the list of running programs, which every user of the computer can see:

```console
$ (psql "host=127.0.0.1 password=J4tq-Zw8n" -c "SELECT pg_sleep(3)" > /dev/null &); sleep 1; ps -eo args | grep '^psql'
psql host=127.0.0.1 password=J4tq-Zw8n -c SELECT pg_sleep(3)
```

So give a password neither in the code nor on the command line. An environment variable is better, although every program that is started from there inherits it, and it can end up in a crash report. A file that only one user can read is good. A **secret manager** is better still, a service that hands out the secret to the right program, writes down who has asked, and can change it. Best is a password that is worth little when it is stolen, because it is valid for minutes. At Amazon, for example, a program can prove who it is and gets a [token for the database](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/UsingWithRDS.IAMDBAuth.html) that is valid for 15 minutes.

For the key of the data there is a neat trick, called **envelope encryption**. The data are encrypted with a data key. This one is itself encrypted with a master key, and the result can lie next to the data. The master key never leaves the secret manager. If it has to be changed, only the envelope is written again:

```python
master_old, master_new, data_key = (AESGCM.generate_key(bit_length=256) for _ in range(3))
nonce = os.urandom(12)
envelope = nonce + AESGCM(master_old).encrypt(nonce, data_key, b"addresses")
opened = AESGCM(master_old).decrypt(envelope[:12], envelope[12:], b"addresses")
nonce = os.urandom(12)
envelope = nonce + AESGCM(master_new).encrypt(nonce, opened, b"addresses")
print(opened == data_key, len(envelope), "bytes to write instead of", f"{50_000 * 46:,}")
```
```text
True 60 bytes to write instead of 2,300,000
```

If the data key itself is known to a stranger, this does not help, and all rows must be encrypted again. That is what the first byte in our encrypted addresses is for. New values get key 2, a job goes through the old ones, and until it has finished both keys are in use:

```python
KEYS[2] = AESGCM.generate_key(bit_length=256)
db.execute("UPDATE customers SET email_secret = %s WHERE customer_id = 1", [encrypt("alice@example.com", 1, version=2)])
for customer_id, name, secret in db.execute("SELECT customer_id, name, email_secret FROM customers ORDER BY 1"):
    print(name, "key", secret[0], decrypt(secret, customer_id))
```
```text
Alice key 2 alice@example.com
Bob key 1 bob@example.com
Carol key 1 carol@example.com
```

The password of the database can be exchanged in the same way, with two valid ones for a while. A role in PostgreSQL has only one password, so one uses two logins, `web_a` and `web_b`, which are both members of `web`. The website moves from one to the other, and then the first gets a new password.

Finally, the opposite accident. If the key is lost, the addresses are lost, in the table and in all backups. So the key needs a copy of its own, in a different place than the backup, and a [drill](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/12_incident_response_and_disaster_recovery_drills.md) has to show that somebody can find it. The same property can be useful. If every customer has a key of his own, one can forget a customer by [deleting the key](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/10_auditing_compliance_and_data_governance.md).

## Questions

<details>
<summary>1. The provider writes: "All data are encrypted at rest and in transit." Which accidents of the table are still open?</summary>

These are the disk and TLS. A copied dump, a log that is read by the wrong person, a stolen login and an intruder on the server or in the website are not covered. For the provider's own disks it is a good promise. For the shop, the rights of the logins and the care for dumps matter more.

</details>

<details>
<summary>2. Somebody proposes to encrypt the prices and the stock as well, "to be on the safe side". What happens to the shop?</summary>

The query for the cheapest books, the sum of an order and the condition `stock >= 1` cannot be computed by the database any more. The program would have to load all rows, decrypt them and calculate itself, and the [protection against selling a book twice](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/04_double_booking_problem.md) would be gone. Prices are public anyway. Encrypt what would hurt, not what is easy.

</details>

<details>
<summary>3. The column <code>email_index</code> contains only hashes. Why does it need a secret key and not simply SHA-256?</summary>

Because addresses can be guessed. A thief takes a list with a hundred million known addresses, computes the SHA-256 of each and compares. Within minutes he knows most of the customers. With the key in the program he cannot compute a single hash. A slow function with a salt, as for passwords, would not work here, because the shop has to find the row by the hash.

</details>

<details>
<summary>4. A client uses <code>sslmode=require</code> in the shop's own network. The colleagues say that no stranger is in there. When does it matter?</summary>

When the name of the database suddenly leads somewhere else. That can be an intruder who has taken over one of the many other machines, but also a mistake, such as a test server that got the address of the old one. With `require` the program logs in there and writes the orders of real customers into it. With `verify-full` it stops.

</details>
