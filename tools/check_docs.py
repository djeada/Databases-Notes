"""Check the notes for the mistakes that are easy to miss by eye.

    python tools/check_docs.py                     # everything
    python tools/check_docs.py 07_conc bloat       # only paths containing these strings

Repository links and headings in links resolve, every figure is used, code fences and $$ blocks
balance, formulas are written so that GitHub renders them, every SQL block says where it runs
(see tools/run_examples.py), and nothing is left of the broken spacing ("SELECT. .. FOR UPDATE"). Each question of a quiz has one
right answer.
"""

import re
import sys
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
OWN = re.compile(
    r"https://(?:github\.com/djeada/Databases-Notes/(?:raw/refs/heads|blob|raw|tree)"
    r"|raw\.githubusercontent\.com/djeada/Databases-Notes(?:/refs/heads)?)/main/([^)\s\"#]+)"
)
ANCHOR = re.compile(r"github\.com/djeada/Databases-Notes/blob/main/([^)\s\"#]+\.md)#([^)\s\"]+)")
# GitHub reads $...$ and $$...$$ as Markdown first: "\\" and "\," lose a backslash there
# and "*" may start emphasis. Inside ```math fences nothing is touched.
MANGLED = re.compile(r"\\[!-/:-@\[-`{-~]|\*")
ITALICS = re.compile(
    r"[^\w\s]_[^\s_].*?[^\s_]_[^\w\s]"
)  # GitHub takes the text between two such underscores for italics
BREAK_BEFORE_RULE = re.compile(r"\\\\\s*\n\s*\\hline")
INLINE = re.compile(r"(?<![\\$])\$(?![$`])([^$]+?)(?<!\\)\$")
RELATIVE = re.compile(r"\]\((?!https?:|#|mailto:)([^)\s]+)\)")


def has_heading(path, anchor):
    """GitHub makes the anchor of a heading from its lower-case letters, digits, hyphens and spaces."""
    headings = re.findall(r"^#+ (.*)", path.read_text(), re.MULTILINE)
    return anchor in {re.sub(r"[^\w\- ]", "", h.lower()).replace(" ", "-") for h in headings}


def check_note(path):
    text = path.read_text()
    for target in OWN.findall(text):
        if not (ROOT / unquote(target)).exists():
            yield f"link to missing file: {target}"
    for target, anchor in ANCHOR.findall(text):
        if (ROOT / target).exists() and not has_heading(ROOT / target, anchor):
            yield f"link to missing heading: {target}#{anchor}"
    if "\\operatorname" in text:
        yield "GitHub does not allow \\operatorname: use \\mathrm"
    if BREAK_BEFORE_RULE.search(text):
        yield "GitHub needs \\hline on the same line as the row break before it"
    prose, in_code, in_math, in_details = [], False, False, False
    for number, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        if "<details" in line or "</details" in line:
            in_details = "<details" in line
        if "$$" in line:
            if in_details and not in_math:
                yield f"line {number}: GitHub does not show $$ inside <details>: use a ```math fence"
            if line.strip() != "$$":
                yield f"line {number}: $$ must stand on its own line"
            in_math = not in_math
            continue
        if in_math and MANGLED.search(line):
            yield f"line {number}: GitHub garbles this formula: use a ```math fence"
        if not in_math:
            prose.append(line)
            text_only = re.sub(r"`[^`]*`", "`", line)
            if found := ITALICS.search(re.sub(r"\]\([^)]*\)", "", text_only)):
                yield f"line {number}: GitHub reads this as italics, use a plain letter or a ```math fence: {found[0][:80]}"
            for before, after in re.findall(r"(\S*)\$FORMULA\$(\S*)", INLINE.sub("$FORMULA$", text_only)):
                if (before and not before.endswith(("(", "**"))) or re.match(r"[A-Za-z0-9_]", after):
                    yield f"line {number}: GitHub needs a space or ( before a formula and no letter after it: {before}$...${after}"
            for formula in re.findall(INLINE.pattern + r"(?=\))", text_only):
                if formula.endswith(")"):
                    yield f"line {number}: GitHub does not show ${formula}$ before a closing bracket: end it with {{}}"
            for formula in INLINE.findall(re.sub(r"`[^`]*`", "", line)):
                if MANGLED.search(formula) or "&" in formula:
                    yield f"line {number}: GitHub garbles ${formula}$: write \\thinspace, \\ast or \\lbrace, and show matrices in a ```math fence"
            if len(re.findall(r"(?<!\\)\$", re.sub(r"`[^`]*`", "", line))) % 2:
                yield f"line {number}: unbalanced inline $"
    if in_code:
        yield "unclosed code fence"
    if in_math:
        yield "unclosed $$ block"
    for target in RELATIVE.findall("\n".join(prose)):
        yield f"relative link (use an absolute GitHub link): {target}"
    if "user-images.githubusercontent.com" in text or "github.com/user-attachments" in text:
        yield "external image: draw it with a script instead"
    if "![" not in text:
        yield "no figure"
    engine = None
    for number, line in enumerate(text.splitlines(), 1):
        if found := re.match(r"<!-- run: (\w+)", line):
            engine = found[1]
        if re.match(r"```(sql|javascript|console|python)\b", line) and engine is None:
            yield f"line {number}: say with <!-- run: ... --> where this block runs"
    for number, line in enumerate(prose, 1):
        if found := re.search(r"\w\. \.\.|\b\w+\. (conf|signal|dm_\w+)\b|\d, \d{3}\b", line):
            yield f"broken spacing: {found[0]!r} in {line[:60]!r}"
    levels = [
        len(m)
        for m in re.findall(
            r"^(#{1,6}) ", re.sub(r"^```.*?^```", "", text, flags=re.DOTALL | re.MULTILINE), re.MULTILINE
        )
    ]
    if levels[:1] != [1] or levels.count(1) != 1 or (len(levels) > 1 and min(levels[1:]) != 2):
        yield "headings: one '# Title', then '##' sections"


def check_quiz(path):
    """Quizzes and flashcards need no figure, and their SQL is not run. Each question has one right answer."""
    for message in check_note(path):
        if message != "no figure" and "where this block runs" not in message and "headings:" not in message:
            yield message
    for question in path.read_text().split("#### Q.")[1:]:
        answers = re.findall(r"^\* \[([ x])\] ", question, re.MULTILINE)
        if len(answers) != 4 or answers.count("x") != 1 or "> **Explanation:** " not in question:
            yield f"four answers, one of them right, and an explanation: {question.strip()[:60]!r}"


def check_readme(path):
    text = path.read_text()
    for target in RELATIVE.findall(text) + re.findall(r'(?:href|src)="(?!https?:)([^"]+)"', text):
        name, _, anchor = unquote(target).partition("#")
        if not (path.parent / name).exists():
            yield f"link to missing file: {target}"
        elif anchor and not has_heading(path.parent / name, anchor):
            yield f"link to missing heading: {target}"


def main(filters):
    def wanted(path):
        name = str(path.relative_to(ROOT))
        return not filters or any(f in name for f in filters)

    notes = [p for p in sorted((ROOT / "notes").rglob("*.md")) if p.name not in ("README.md", "quizes.md")]
    readmes = [
        ROOT / "README.md",
        *(p for f in ("notes", "scripts") for p in sorted((ROOT / f).rglob("README.md"))),
    ]
    quizzes = [ROOT / "notes" / "quizes.md", *sorted((ROOT / "quizzes").glob("*.md"))]
    problems = [
        (p, message)
        for paths, check in ((readmes, check_readme), (notes, check_note), (quizzes, check_quiz))
        for p in filter(wanted, paths)
        for message in check(p)
    ]
    every_note = "\n".join(p.read_text() for p in notes + readmes)
    for plot in sorted((ROOT / "assets").glob("**/*.[ps][nv]g")):
        if wanted(plot) and f"/{plot.name}" not in every_note:
            problems.append((plot, "image is not used in any note"))
    for path, message in problems:
        print(f"{path.relative_to(ROOT)}: {message}")
    print(f"{len(problems)} problem(s)")
    return bool(problems)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
