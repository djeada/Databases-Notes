"""Try with the login of the shop program what a stranger would try, and undo everything.

python -m shop_check

Reads the login from DATABASE_URL. Only for your own server.
"""

import os
from pathlib import Path

import psycopg
from psycopg.conninfo import conninfo_to_dict

LOGIN = conninfo_to_dict(os.environ["DATABASE_URL"])


def runs(statement, **changes):
    """Does this statement succeed with this login? The transaction is rolled back."""
    try:
        with psycopg.connect(**{**LOGIN, **changes}) as db:
            db.execute(statement)
            db.rollback()
        return True
    except psycopg.Error:
        return False


def setting(name):
    with psycopg.connect(**LOGIN) as db:
        return db.execute("SELECT current_setting(%s)", [name]).fetchone()[0]


def name_in_a_file():
    """Look for a customer in the files of the server, as somebody with the disk would."""
    data = Path(os.environ["PGDATA"])
    files = [*data.glob("base/*/*"), *data.glob("pg_wal/*")]
    return any(b"alice@example.com" in file.read_bytes() for file in files if file.is_file())


def main():
    os.environ["PGPASSFILE"] = "/nonexistent"  # do not help with a stored password
    findings = {
        "get in without a password": runs("SELECT 1", password=""),
        "talk to the server without encryption": runs("SELECT 1", sslmode="disable"),
        "drop the table with the orders": runs("DROP TABLE orders CASCADE"),
        "read the password hashes": runs("SELECT rolpassword FROM pg_authid"),
        "start a program on the server": runs("COPY (SELECT 1) TO PROGRAM 'cat > /dev/null'"),
        "let a statement run for a day": setting("statement_timeout") == "0",
        "log in without a line in the log": setting("log_connections") in ("", "off"),
        "read all email addresses": runs("SELECT email FROM customers"),
        "find an address in the raw files": name_in_a_file(),
    }
    for finding, possible in findings.items():
        print(f"{finding:<40}{'possible' if possible else 'no'}")
    print(f"{sum(findings.values())} of {len(findings)}")


if __name__ == "__main__":
    main()
