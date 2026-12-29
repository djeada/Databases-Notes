"""Figures for the note on Elasticsearch and OpenSearch."""

import math
import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, tint, use_style

NOTE = ROOT / "notes/12_database_engines/12_elasticsearch_and_opensearch.md"


def second_factor(times, length, average):
    return times / (times + 1.2 * (0.25 + 0.75 * length / average))


def score():
    text = NOTE.read_text()
    hits = re.findall(r"^(0\.\d{4}) +([1-6])  (\S.*)$", text, re.MULTILINE)[:4]
    index = {}
    for word, places in re.findall(r"^(databas|histori): \{(.*)\}$", text, re.MULTILINE):
        index[word] = {int(book): int(times) for book, times in re.findall(r"(\d): (\d)", places)}
    lengths = [line.count("'") // 2 for line in re.findall(r"^\['.*\]$", text, re.MULTILINE)]
    average = sum(lengths) / len(lengths)

    fig, (left, right) = plt.subplots(1, 2, figsize=(10.4, 3.5), width_ratios=(1.25, 1))
    for y, (said, book, title) in enumerate(hits):
        start = 0
        for word, color, name in (("databas", C.blue, "database"), ("histori", C.orange, "history")):
            times = index[word].get(int(book), 0)
            rare = math.log(1 + (len(lengths) - len(index[word]) + 0.5) / (len(index[word]) + 0.5))
            part = rare * second_factor(times, lengths[int(book) - 1], average)
            if part:
                left.barh(-y, part, left=start, height=0.5, color=tint(color, 0.6), edgecolor="white")
                left.text(start + part / 2, -y, name, ha="center", va="center", fontsize=9)
            start += part
        assert abs(start - float(said)) < 0.0001, "the calculation does not agree with the engine"
        left.text(start + 0.01, -y, said, va="center", fontsize=10, weight="bold")
        left.text(0, -y + 0.35, title, fontsize=9.5, va="bottom")
    left.set(xlim=(0, 0.8), ylim=(-3.5, 0.75), yticks=[], xlabel="score")
    left.grid(visible=False)

    times = np.linspace(0, 10, 200)
    for length, color, up in ((2, C.green, 0.02), (5, C.blue, -0.03), (20, C.violet, 0)):
        right.plot(times, second_factor(times, length, 5), color=color)
        right.plot(range(1, 11), second_factor(np.arange(1, 11), length, 5), "o", color=color, ms=3.5)
        right.text(
            10.2, second_factor(10, length, 5) + up, f"{length} words", va="center", fontsize=9.5, color=color
        )
    right.axhline(1, color=C.gray, lw=1, ls="--")
    right.set(xlim=(0, 12.4), ylim=(0, 1.08), xlabel="occurrences of the word")
    right.set_xticks([0, 1, 2, 5, 10])
    right.set_title("Second factor (average title: 5 words)")
    fig.tight_layout(w_pad=2.5)
    save(fig, __file__, "score")


def shards():
    blocks = re.search(r"^one_piece\n((?:\d.*\n)+)five_shards\n((?:\d.*\n)+)", NOTE.read_text(), re.MULTILINE)
    orders = [re.findall(r"^([\d.]+) +(\d+)  (.*)$", block, re.MULTILINE)[:5] for block in blocks.groups()]
    fig, ax = plt.subplots(figsize=(9, 2.9))
    for place, (value, book, title) in enumerate(orders[0]):
        other = [row[1] for row in orders[1]].index(book)
        color = C.gray if other == place else C.red if other < place else C.blue
        ax.plot([0, 1], [-place, -other], "o-", color=color, lw=2)
        ax.text(-0.04, -place, f"{title}   {value}", ha="right", va="center", fontsize=10)
        ax.text(1.04, -other, f"{orders[1][other][0]}   {title}", va="center", fontsize=10)
    ax.text(0, 0.7, "one piece", ha="center", fontsize=11, weight="bold")
    ax.text(1, 0.7, "five shards", ha="center", fontsize=11, weight="bold")
    ax.set(xlim=(-1.3, 2.3), ylim=(-4.4, 1.1))
    ax.axis("off")
    fig.tight_layout()
    save(fig, __file__, "shards")


if __name__ == "__main__":
    use_style()
    score()
    shards()
