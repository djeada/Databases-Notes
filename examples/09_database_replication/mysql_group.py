"""Three MySQL servers in one group, in which every member may write.

python -m mysql_group             # the server on 127.0.0.1 with its data, and two new ones

The first server is restarted, because it has to tell the others its address.
Stop them with: python -m mysql_servers stop 1 2 3
"""

import os
import subprocess
import time
from pathlib import Path

import mysql_servers

SETTINGS = """
SET sql_log_bin = OFF;
CREATE USER repl IDENTIFIED BY 'secret';
GRANT REPLICATION SLAVE, CONNECTION_ADMIN, BACKUP_ADMIN, GROUP_REPLICATION_STREAM ON *.* TO repl;
SET sql_log_bin = ON;
CHANGE REPLICATION SOURCE TO SOURCE_USER = 'repl', SOURCE_PASSWORD = 'secret'
    FOR CHANNEL 'group_replication_recovery';
INSTALL PLUGIN group_replication SONAME 'group_replication.so';
SET GLOBAL group_replication_group_name = '5b0c1c5e-0000-4000-8000-000000000000';
SET GLOBAL group_replication_local_address = '127.0.0.1:3306{number}';
SET GLOBAL group_replication_group_seeds = '127.0.0.1:33061,127.0.0.1:33062,127.0.0.1:33063';
SET GLOBAL group_replication_single_primary_mode = OFF;
SET GLOBAL group_replication_enforce_update_everywhere_checks = ON;
SET GLOBAL group_replication_member_expel_timeout = 0;
SET GLOBAL group_replication_recovery_get_public_key = ON;
SET GLOBAL group_replication_bootstrap_group = {first};
START GROUP_REPLICATION;
SET GLOBAL group_replication_bootstrap_group = OFF;
"""


def sql(number, statements):
    command = ["mysql", "--no-defaults", "-uroot", "-N", f"--host=127.0.0.{number}"]
    done = subprocess.run(command, input=statements, capture_output=True, text=True)
    if done.returncode:
        raise SystemExit(f"server {number}: {done.stderr}")
    return done.stdout.strip()


data, pid_file = sql(1, "SELECT @@datadir, @@pid_file").split("\t")
process = int((Path(data) / pid_file).read_text())
sql(1, "SHUTDOWN")
while Path(f"/proc/{process}").exists() and "Z" not in Path(f"/proc/{process}/stat").read_text():
    time.sleep(0.1)
mysql_servers.start(1, data, os.environ["MYSQL_UNIX_PORT"])
mysql_servers.start(2)
mysql_servers.start(3)
for number in (1, 2, 3):
    sql(number, SETTINGS.format(number=number, first="ON" if number == 1 else "OFF"))
while (
    sql(1, "SELECT count(*) FROM performance_schema.replication_group_members WHERE member_state = 'ONLINE'")
    != "3"
):
    time.sleep(0.2)
print("127.0.0.1, 127.0.0.2 and 127.0.0.3 form a group")
