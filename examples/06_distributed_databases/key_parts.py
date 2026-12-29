"""How evenly does MySQL's PARTITION BY KEY spread 50,000 customers?

python -m key_parts          # needs the mysql client and a server

Each customer has an e-mail address like customer17@example.com, and the address is the key.
"""

import subprocess

CUSTOMERS = 50_000


def mysql(statements):
    command = ["mysql", "--user=root", "--batch", "--skip-column-names", "shop", "--execute", statements]
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout.split()


def main():
    mysql(f"""
        CREATE TABLE people (email VARCHAR(100) PRIMARY KEY);
        SET cte_max_recursion_depth = {CUSTOMERS};
        INSERT INTO people WITH RECURSIVE n AS (SELECT 1 AS id UNION ALL SELECT id + 1 FROM n WHERE id < {CUSTOMERS})
            SELECT concat('customer', id, '@example.com') FROM n""")
    print("parts  customers in each part")
    for parts in range(2, 9):
        mysql(f"ALTER TABLE people PARTITION BY KEY (email) PARTITIONS {parts}")
        counts = "; ".join(f"SELECT count(*) FROM people PARTITION (p{n})" for n in range(parts))
        print(f"{parts:5}  " + " ".join(f"{int(count):6,}" for count in mysql(counts)))


if __name__ == "__main__":
    main()
