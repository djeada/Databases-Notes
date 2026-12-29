"""200 purchases over a line that loses every tenth answer. What happens if the program simply tries again?

python -m lost_answer          # needs PostgreSQL on 127.0.0.1

The program talks to the server through a small proxy. After the message with the COMMIT the proxy
closes the connection now and then, sometimes before and sometimes after the server has got it.
"""

import random
import socket
import threading

import psycopg

PROXY = ("127.0.0.5", 5433)
PURCHASES, LOSS = 200, 0.1
dice = random.Random(6)


def proxy():
    with socket.create_server(PROXY) as entrance:
        while True:
            client, _ = entrance.accept()
            server = socket.create_connection(("127.0.0.1", 5432))
            cut = threading.Event()
            threading.Thread(target=answers, args=(server, client, cut), daemon=True).start()
            threading.Thread(target=requests, args=(client, server, cut), daemon=True).start()


def requests(client, server, cut):
    """Pass on what the program says. Now and then the line breaks at the COMMIT."""
    while data := client.recv(65536):
        if b"COMMIT" in data and dice.random() < LOSS:
            cut.set()
            if dice.random() < 0.5:
                server.sendall(data)  # the COMMIT arrives, and only the answer is lost
            break
        server.sendall(data)
    server.shutdown(socket.SHUT_WR)


def answers(server, client, cut):
    """Pass on what the server says, unless the line is cut."""
    while data := server.recv(65536):
        if not cut.is_set():
            client.sendall(data)
    client.shutdown(socket.SHUT_RDWR)


def buy(number, statement):
    """Try until there is an answer. Returns the number of attempts."""
    for attempt in range(1, 20):
        try:
            with psycopg.connect(
                host=PROXY[0], port=PROXY[1], user="shop", dbname="shop", autocommit=True
            ) as db:
                db.execute("BEGIN")
                db.execute(statement, {"request": number})
                db.execute("COMMIT")
                return attempt
        except psycopg.OperationalError:
            continue
    raise RuntimeError("no answer at all")


def main():
    threading.Thread(target=proxy, daemon=True).start()
    with psycopg.connect(host="127.0.0.1", user="shop", dbname="shop", autocommit=True) as db:
        db.execute("CREATE TABLE plain (request INTEGER NOT NULL)")
        db.execute("CREATE TABLE with_key (request INTEGER NOT NULL UNIQUE)")
        print("purchases  errors seen  orders written")
        for table, end in (("plain", ""), ("with_key", " ON CONFLICT (request) DO NOTHING")):
            statement = f"INSERT INTO {table} VALUES (%(request)s){end}"
            attempts = sum(buy(number, statement) for number in range(PURCHASES))
            orders = db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
            print(f"{PURCHASES:9}  {attempts - PURCHASES:11}  {orders:14}   {table}")


if __name__ == "__main__":
    main()
