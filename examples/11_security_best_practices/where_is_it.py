"""Store three email addresses in three ways and look for them in every place where they could be.

python -m where_is_it

plain       the address as it is
pgcrypto    encrypted in the database with pgp_sym_encrypt
program     encrypted here, before it is sent
"""

import os
import subprocess
from pathlib import Path

import psycopg
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

DATA = Path(os.environ["PGDATA"])
ADDRESSES = {"plain": b"dora@example.com", "pgcrypto": b"egon@example.com", "program": b"frieda@example.com"}
KEYS = {"plain": None, "pgcrypto": b"the-key-for-egon", "program": AESGCM.generate_key(bit_length=256)}


def store(db):
    db.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")
    db.execute("CREATE TABLE addresses (way TEXT, address BYTEA)")
    db.execute("INSERT INTO addresses VALUES ('plain', %s)", [ADDRESSES["plain"]])
    db.execute(
        "INSERT INTO addresses VALUES ('pgcrypto', pgp_sym_encrypt(%s, %s))",
        [ADDRESSES["pgcrypto"].decode(), KEYS["pgcrypto"].decode()],
    )
    nonce = os.urandom(12)
    secret = nonce + AESGCM(KEYS["program"]).encrypt(nonce, ADDRESSES["program"], None)
    db.execute("INSERT INTO addresses VALUES ('program', %s)", [secret])
    db.execute("CHECKPOINT")  # now the pages are in the file of the table


def places(db):
    """The contents of each place as bytes. Binary values in a log or a dump are written as hex digits."""
    file = db.execute("SELECT pg_relation_filepath('addresses')").fetchone()[0]
    yield "SELECT by the administrator", b"".join(r[0] for r in db.execute("SELECT address FROM addresses"))
    yield "log of the statements", (DATA.parent / "postgres.log").read_bytes()
    yield "file of the table", (DATA / file).read_bytes()
    yield "write-ahead log", b"".join(p.read_bytes() for p in (DATA / "pg_wal").glob("0*"))
    yield "dump", subprocess.run(["pg_dump", "--table=addresses"], capture_output=True, check=True).stdout


def main():
    print(f"{'readable in':<30}" + "".join(f"{way:<11}" for way in ADDRESSES) + "key")
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as db:
        db.execute("SET log_statement = 'all'")
        store(db)
        for name, content in places(db):

            def readable(secret, content=content):
                found = secret in content or secret.hex().encode() in content
                return "yes" if found else "-"

            cells = "".join(f"{readable(address):<11}" for address in ADDRESSES.values())
            keys = [way for way, key in KEYS.items() if key and readable(key) == "yes"]
            print(f"{name:<30}{cells}{', '.join(keys) or '-'}")
        db.execute("DROP TABLE addresses")


if __name__ == "__main__":
    main()
