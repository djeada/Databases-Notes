"""Write at a steady rate, hold the standby for a while, and print how far behind it is.

python -m lag                     # needs the standby of standby.py
"""

import threading
import time

from standby import STANDBY, connect

RATE = 20  # transactions per second, each with ROWS movements of about 250 bytes
ROWS = 1000
HOLD, RELEASE, REST, END = 6, 16, 22, 30  # seconds

BYTES = """
SELECT pg_wal_lsn_diff(pg_current_wal_lsn(), sent_lsn),
       pg_wal_lsn_diff(sent_lsn, flush_lsn),
       pg_wal_lsn_diff(flush_lsn, replay_lsn)
FROM pg_stat_replication
"""


def write(until):
    with connect() as db:
        for number in range(int(RATE * until)):
            time.sleep(max(0, start + number / RATE - time.monotonic()))
            db.execute(
                "INSERT INTO movements SELECT i %% 500, -1, repeat('x', 200) FROM generate_series(1, %s) i",
                [ROWS],
            )


with connect() as db:
    db.execute("DROP TABLE IF EXISTS movements")
    db.execute("CREATE TABLE movements (product_id INTEGER, change INTEGER, note TEXT)")

start = time.monotonic()
writer = threading.Thread(target=write, args=[REST])
writer.start()
print("               bytes that wait for              seconds since the")
print("second      sending   disk there      replay    last replayed commit")
with connect() as primary, connect(STANDBY) as standby:
    for second in range(2, END + 1, 2):
        time.sleep(max(0, start + second + 0.5 / RATE - time.monotonic()))  # between two writes
        sending, disk, replay = primary.execute(BYTES).fetchone()
        (age,) = standby.execute(
            "SELECT extract(epoch FROM clock_timestamp() - pg_last_xact_replay_timestamp())"
        ).fetchone()
        event = {HOLD: "replay stops", RELEASE: "replay goes on", REST: "no more writes"}.get(second, "")
        print(f"{second:6} {sending:12,} {disk:12,} {replay:11,} {age:10.1f}   {event}".rstrip())
        if second == HOLD:
            standby.execute("SELECT pg_wal_replay_pause()")
        if second == RELEASE:
            standby.execute("SELECT pg_wal_replay_resume()")
            resumed = time.monotonic()
            while primary.execute(BYTES).fetchone()[2] > 1e6:
                time.sleep(0.01)
            speed = float(replay) / 1e6 / (time.monotonic() - resumed)
writer.join()
print(f"the replay of the backlog ran at {speed:.0f} MB per second")
