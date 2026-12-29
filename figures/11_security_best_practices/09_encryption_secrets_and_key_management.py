"""Figure for the note on encryption: where can the address be read, with which protection?"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, canvas, plt, save, tint, use_style

NOTE = ROOT / "notes/11_security_best_practices/09_encryption_secrets_and_key_management.md"
PLACES = [
    "website",
    "network",
    "SELECT by\nthe admin",
    "log of the\nstatements",
    "file on the\nserver",
    "disk after\nremoval",
    "dump",
]


def measured():
    """The answers of where_is_it and tls_modes in the note, True for readable."""
    text = NOTE.read_text()
    ways = {"plain": 0, "pgcrypto": 1, "program": 2}
    lines = {
        name: re.search(rf"^{name} +(\S+) +(\S+) +(\S+) +(\S+)$", text, re.MULTILINE).groups()
        for name in ("SELECT by the administrator", "log of the statements", "file of the table", "dump")
    }
    stored = {way: [line[i] == "yes" for line in lines.values()] for way, i in ways.items()}
    with_tls = re.search(r"^verify-full +\S+ +(\S+)", text, re.MULTILINE)[1] == "readable"
    without = re.search(r"^disable +(\S+)", text, re.MULTILINE)[1] == "readable"
    return stored, with_tls, without


def main():
    stored, with_tls, without_tls = measured()

    def line(way, network, removed):
        select, log, file, dump = stored[way]
        return [True, network, select, log, file, removed, dump]

    protections = {
        "nothing": line("plain", without_tls, stored["plain"][2]),
        "disk encryption": line("plain", without_tls, False),
        "TLS": line("plain", with_tls, stored["plain"][2]),
        "pgcrypto": line("pgcrypto", without_tls, stored["pgcrypto"][2]),
        "in the program": line("program", False, stored["program"][2]),
    }
    fig, ax = canvas(9.6, 3.7, x=(0, 118), y=(0, 46))
    for column, place in enumerate(PLACES):
        ax.text(28 + 13 * column, 40.5, place, ha="center", va="center", fontsize=9, color=C.gray)
    for row, (name, cells) in enumerate(protections.items()):
        y = 30.5 - 7.4 * row
        ax.text(0, y + 2.9, name, va="center", fontsize=10.5, weight="bold")
        for column, readable in enumerate(cells):
            color = C.red if readable else C.green
            x = 21.8 + 13 * column
            ax.add_patch(plt.Rectangle((x, y), 12.4, 6, facecolor=tint(color, 0.22), edgecolor="white", lw=1))
            key = name == "pgcrypto" and PLACES[column].startswith(("network", "log"))
            word = "readable,\nwith the key" if key else "readable" if readable else "closed"
            ax.text(x + 6.2, y + 2.9, word, ha="center", va="center", fontsize=8.8)
    save(fig, __file__, "places")


if __name__ == "__main__":
    use_style()
    main()
