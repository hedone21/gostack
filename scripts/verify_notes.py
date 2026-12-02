#!/usr/bin/env python3
"""Lint the verify notes of a project.

Usage: python3 verify_notes.py lint [DIR] [--today YYYY-MM-DD]
  DIR: the notes folder. Default: .gostack/verify, searched upward from the current folder
  (stops at the git root). The project root is DIR/../..
Prints `FAIL: <file>:<line>: <reason>` and `HINT: <text>` lines, then `PASS` or `FAIL (<n>)`.
Exit 0 when there is no FAIL (hints are allowed), else 1.
"""
import argparse
import re
import sys
from datetime import date
from pathlib import Path

HEADER = ["# Verify notes",
          "Read only the topic you need. Run its Doctor first. Do not read log.tsv.",
          "If a run proves a note wrong, or a check works only after a failed try, "
          "fix it now with the gostack:verify-notes skill."]
LOG_HEADER = "date\ttopic\tchange\tevidence"
SECTIONS = ["Preconditions", "Doctor", "Commands", "Gotchas"]
INDEX_CAP = (30, 1600)
TOPIC_CAP = (40, 2400)
LOG_ROW_CAP = 400
STALE_DAYS = 30
DOCTOR_LINE = re.compile(r"^`[^`]+` -> expect\s+\S")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")

# Secret patterns: a heuristic, not a guarantee. Each pattern is tested on one line, so a secret on
# the line AFTER its key (`password:` then `  hunter22`) is out of scope.
# A value is exempt only when it is entirely a clean reference: $NAME, ${NAME}, "$NAME", "${NAME}",
# or <NAME> with NAME in upper case and underscores. `${PW:-x}`, `$'x'`, and `<x1>` are not references.
REF = re.compile(r'"?(?:\$[A-Za-z_][A-Za-z0-9_]*|\$\{[A-Za-z_][A-Za-z0-9_]*\}|<[A-Z_]+>)"?')
KEYS = r"password|passwd|pwd|secret|token|api[_-]?key|access[_-]?key|private[_-]?key"
SUDO_S = r"\bsudo\b[^|;&]*?\s(?:-[A-Za-z]*S[A-Za-z]*|--stdin)(?=\s|$)"
ARG = re.compile(r"""(?:"[^"]*"|'[^']*'|\S)+""")
ECHO_FORMAT = re.compile(r"""(['"])%[sbd]?(?:\\n)?\1""")
# (name, pattern, what to do with group "v"): None = the value must be a clean reference
VALUE_RULES = [
    ("password, token, or key with a value", re.compile(rf"(?i)(?:{KEYS})[A-Za-z0-9_-]*[\"']?\s*[:=]\s*(?P<v>\S+)"), None),
    ("Authorization header with a literal", re.compile(r"(?i)\bAuthorization:\s*(?:Bearer|Basic)\s+(?P<v>\S+)"), None),
    ("password in a URL", re.compile(r"\b[A-Za-z][A-Za-z0-9+.-]*://[^\s/:@]+:(?P<v>[^\s/@]+)@"), None),
    ("curl -u with a literal password",
     re.compile(r"\bcurl\b[^|;&]*?\s(?:-u|--user)[\s=]+[\"']?(?P<v>[^\s\"']+)"), lambda v: v.partition(":")[2]),
    ("--password with a literal", re.compile(r"--password\s+(?P<v>\S+)"), lambda v: "" if v.startswith("-") else v),
    ("sshpass with a literal password", re.compile(r"\bsshpass\s+-p\s*(?P<v>\S+)"), None),
    ("literal piped into sudo -S", re.compile(SUDO_S + r"[^|;&]*?<<<\s*(?P<v>\S+)"), None),
]
PATTERN_RULES = [
    ("private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("token prefix", re.compile(r"\b(?:ghp_|github_pat_|sk-|hf_|AKIA|xox[bp]-)[A-Za-z0-9_-]{10,}")),
]
ECHO_PIPE = re.compile(r"\b(?:echo|printf)\b(?P<args>[^|;&]*)\|\s*" + SUDO_S)


def is_ref(v):
    prev = None
    while v != prev:  # drop punctuation that follows a value, and a closing } or quote that is not part of it
        prev = v
        v = v.rstrip(",;.)\"'")
        if v.endswith("}") and v.count("}") > v.count("{"):
            v = v[:-1]
    return REF.fullmatch(v) is not None


def secret_hit(line):
    for name, rx, post in VALUE_RULES:
        for m in rx.finditer(line):
            v = post(m.group("v")) if post else m.group("v")
            if v and not is_ref(v):
                return name
    for name, rx in PATTERN_RULES:
        if rx.search(line):
            return name
    for m in ECHO_PIPE.finditer(line):
        for a in ARG.findall(m.group("args")):
            if not (re.fullmatch(r"-[neE]+", a) or ECHO_FORMAT.fullmatch(a) or is_ref(a)):
                return "literal piped into sudo -S"
    return None


def real_date(s):
    if not DATE.fullmatch(s):
        return None
    try:
        return date(int(s[:4]), int(s[5:7]), int(s[8:10]))
    except ValueError:
        return None


class Lint:
    def __init__(self, folder, today):
        self.dir = Path(folder)
        self.root = self.dir.resolve().parent.parent
        self.today = today
        self.out = []
        self.fails = 0

    def fail(self, file, line, reason):
        self.out.append(f"FAIL: {file}:{line}: {reason}")
        self.fails += 1

    def hint(self, file, line, text):
        self.out.append(f"HINT: {file}:{line}: {text}")

    def caps(self, name, text, cap):
        n = len(text.splitlines())
        if n > cap[0]:
            self.fail(name, 1, f"{n} lines, cap is {cap[0]} lines")
        if len(text) > cap[1]:
            self.fail(name, 1, f"{len(text)} chars, cap is {cap[1]} chars")

    def run(self):
        index_files = self.index()
        for p in sorted(self.dir.glob("*.md")):
            if p.name != "index.md":
                if p.name not in index_files:
                    self.fail(p.name, 1, "topic file is not listed in index.md")
                self.topic(p)
        self.log()
        self.secrets()
        self.out.append("PASS" if not self.fails else f"FAIL ({self.fails})")
        return 0 if not self.fails else 1

    def index(self):
        p = self.dir / "index.md"
        if not p.is_file():
            self.fail("index.md", 1, "missing")
            return set()
        text = p.read_text(encoding="utf-8", errors="replace")
        lines = text.splitlines()
        self.caps("index.md", text, INDEX_CAP)
        if lines[:3] != HEADER:
            self.fail("index.md", 1, "lines 1-3 are not the fixed header")
        files = set()
        for i, line in enumerate(lines[3:], 4):
            cells = [c.strip() for c in line.strip().strip("|").split("|")] if line.startswith("|") else []
            if len(cells) < 4 or cells[2] == "File" or re.fullmatch(r"[-: ]+", cells[2]):
                continue
            f = cells[2].strip("`")
            files.add(f)
            if not ((self.dir / f).is_file() or (self.root / f).is_file()):
                self.fail("index.md", i, f"row file {f} does not exist")
        return files

    def topic(self, p):
        name = p.name
        text = p.read_text(encoding="utf-8", errors="replace")
        lines = text.splitlines()
        self.caps(name, text, TOPIC_CAP)
        verified = next(((i, m.group(1)) for i, l in enumerate(lines, 1)
                         if (m := re.match(r"Verified: (\S+)\s*$", l))), None)
        if verified is None:
            self.fail(name, 1, "missing 'Verified: YYYY-MM-DD'")
        else:
            d = real_date(verified[1])
            if d is None:
                self.fail(name, verified[0], f"Verified date '{verified[1]}' is not a real YYYY-MM-DD date")
            elif (self.today - d).days > STALE_DAYS:
                self.hint(name, verified[0], f"Verified {d} is {(self.today - d).days} days old; "
                                             "run its doctor before you trust it")
        heads = [(i, l[3:].strip()) for i, l in enumerate(lines, 1) if l.startswith("## ")]
        names = [h for _i, h in heads if h in SECTIONS]
        for s in SECTIONS:
            if s not in names:
                self.fail(name, 1, f"missing section '## {s}'")
        if sorted(names) == sorted(set(names)) and [s for s in SECTIONS if s in names] != names:
            self.fail(name, 1, "sections are out of order, expected " + ", ".join(SECTIONS))
        elif len(names) != len(set(names)):
            self.fail(name, 1, "a section appears more than once")
        if "Doctor" in names:
            self.doctor(name, lines, heads)
        for i, l in enumerate(lines, 1):
            m = re.match(r"^See:\s*(\S.*?)\s*$", l)
            if m and not (self.root / m.group(1)).exists():
                self.fail(name, i, f"See path {m.group(1)} does not exist")
            if "CONFLICT:" in l:
                self.hint(name, i, l.strip())

    def doctor(self, name, lines, heads):
        start = next(i for i, h in heads if h == "Doctor")
        end = next((i for i, _h in heads if i > start), len(lines) + 1)
        body = [(i, l) for i, l in enumerate(lines, 1) if start < i < end and l.strip()]
        if len(body) != 1 or not DOCTOR_LINE.match(body[0][1]):
            self.fail(name, start, "Doctor must have exactly one line: `cmd` -> expect <text>")

    def log(self):
        p = self.dir / "log.tsv"
        if not p.is_file():
            return
        lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
        if not lines or lines[0] != LOG_HEADER:
            self.fail("log.tsv", 1, "bad header, expected: date<TAB>topic<TAB>change<TAB>evidence")
        for i, l in enumerate(lines[1:], 2):
            f = l.split("\t")
            if len(f) != 4:
                self.fail("log.tsv", i, f"{len(f)} fields, expected 4")
            elif real_date(f[0]) is None:
                self.fail("log.tsv", i, f"date '{f[0]}' is not a real YYYY-MM-DD date")
            if len(l) > LOG_ROW_CAP:
                self.fail("log.tsv", i, f"row has {len(l)} chars, cap is {LOG_ROW_CAP}")

    def secrets(self):
        for p in sorted(x for x in self.dir.rglob("*") if x.is_file()):
            rel = p.relative_to(self.dir)
            for i, l in enumerate(p.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                hit = secret_hit(l)
                if hit:
                    self.fail(rel, i, f"possible secret ({hit})")


def find_notes(start):
    """Search upward from start for .gostack/verify; stop at the git root or at /."""
    d = Path(start).resolve()
    for cand in [d, *d.parents]:
        if (cand / ".gostack" / "verify").is_dir():
            return cand / ".gostack" / "verify"
        if (cand / ".git").exists():
            break
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(prog="verify_notes.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    lp = sub.add_parser("lint", help="lint the verify notes")
    lp.add_argument("dir", nargs="?", default=None)
    lp.add_argument("--today", default=None, help="YYYY-MM-DD, default: today")
    a = ap.parse_args(argv)
    today = date.today()
    if a.today:
        today = real_date(a.today)
        if today is None:
            ap.error("--today must be a real YYYY-MM-DD date")
    folder = a.dir
    if folder is None:
        folder = find_notes(Path.cwd())
        if folder is None:
            print("PASS (no notes)")
            return 0
    elif not Path(folder).is_dir():
        print(f"FAIL: {folder}: no such folder\nFAIL (1)")
        return 1
    lint = Lint(folder, today)
    code = lint.run()
    print("\n".join(lint.out))
    return code


if __name__ == "__main__":
    sys.exit(main())
