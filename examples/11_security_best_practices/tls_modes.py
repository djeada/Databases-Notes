"""What does each sslmode of the client protect against? Tried with three servers and a listener.

python -m tls_modes

Expects ca.crt, server.crt and server.key in the current folder, a certificate for db.shop.example.
The listener passes on all bytes between client and server and looks for an address in them. The third
server belongs to a stranger, who has made a certificate with the right name but signed it himself.
"""

import contextlib
import shutil
import socket
import subprocess
import sys
import threading
from pathlib import Path

import psycopg

sys.path.append(str(Path(__file__).resolve().parents[1] / "04_acid_properties_and_transactions"))
from scratch_cluster import Cluster

SECRET = "alice@example.com"
NAME = "db.shop.example"
SELF_SIGNED = f"openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj /CN={NAME} -keyout {{}} -out {{}}"


def listener(target):
    """A port that passes one connection on to the target. Returns the port and what was heard."""
    heard, door = bytearray(), socket.create_server(("127.0.0.1", 0))

    def pass_on(source, sink):
        with contextlib.suppress(OSError):  # one of the two may have hung up already
            while data := source.recv(65536):
                heard.extend(data)
                sink.sendall(data)
            sink.shutdown(socket.SHUT_WR)

    def serve():
        client, _ = door.accept()
        server = socket.create_connection(("127.0.0.1", target))
        threading.Thread(target=pass_on, args=(server, client), daemon=True).start()
        pass_on(client, server)

    threading.Thread(target=serve, daemon=True).start()
    return door.getsockname()[1], heard


def attempt(port, mode):
    entrance, heard = listener(port)
    trusted = Path("ca.crt").resolve() if mode.startswith("verify") else "none"
    options = f"host={NAME} hostaddr=127.0.0.1 port={entrance} user=shop dbname=postgres"
    try:
        with psycopg.connect(f"{options} sslmode={mode} sslrootcert={trusted}") as db:
            db.execute("SELECT %s::text", [SECRET]).fetchone()
    except psycopg.OperationalError:
        return "refused"
    return "readable" if SECRET.encode() in heard else "unreadable"


def main():
    network = {"listen_addresses": "127.0.0.1"}
    with (
        Cluster(port=6001, **network),
        Cluster(port=6002, **network) as own,
        Cluster(port=6003, **network) as stranger,
    ):
        for name in ("server.crt", "server.key"):
            shutil.copy(name, own.data)
        make = SELF_SIGNED.format(stranger.data / "server.key", stranger.data / "server.crt")
        subprocess.run(make.split(), check=True, capture_output=True)
        for server, port in ((own, 6002), (stranger, 6003)):
            with psycopg.connect(
                f"host={server.folder} port={port} user=shop dbname=postgres", autocommit=True
            ) as db:
                db.execute("ALTER SYSTEM SET ssl = on")
            server.run("pg_ctl", "restart", "--silent", f"--log={server.folder / 'log'}")
        print(f"{'sslmode':<14}{'without TLS':<14}{'with TLS':<14}{'the server of a stranger'}")
        for mode in ("disable", "prefer", "require", "verify-full"):
            results = [attempt(port, mode) for port in (6001, 6002)]
            trusted = "refused" if attempt(6003, mode) == "refused" else "accepted"
            print(f"{mode:<14}" + "".join(f"{result:<14}" for result in results) + trusted)


if __name__ == "__main__":
    main()
