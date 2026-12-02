#!/usr/bin/env python3
"""Lint the verify notes of a project.

Usage: python3 verify_notes.py lint [DIR] [--today YYYY-MM-DD]
  DIR: the notes folder. Default: the nearest .gostack/verify from the current folder up to the
  nearest folder with a .git; with no .git, only the current folder. The project root is DIR/../..
Prints `checking: <folder>` first, then `FAIL: <file>:<line>: <reason>` and `HINT: <text>` lines, then `PASS` or `FAIL (<n>)`.
Exit 0 when there is no FAIL (hints are allowed), else 1.
"""
import argparse
import bisect
import os
import re
import stat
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
LINE_CAP = 300  # topic and index lines
STALE_DAYS = 30
DOCTOR_LINE = re.compile(r"^`[^`]+` -> expect\s+\S")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")

# Secret patterns: a heuristic, not a guarantee. Every check is linear in the line length
# (no nested or unbounded backtracking), so a crafted long line cannot stall the lint.
# Known gaps: a lowercase `$name` counts as a reference (it cannot be told from a variable); a secret
# on the line after its key; token prefixes not listed below; look-alike Unicode characters.
# A value is exempt only when it is a clean reference: $NAME, ${NAME}, "$NAME", $(command), <UPPER_NAME>,
# or a placeholder of two or more words (<ask the user>). `${PW:-x}`, `$'x'`, `<x1>`, `<hunter>` are not.
REF = re.compile(r"\$[A-Za-z_][A-Za-z0-9_]*|\$\{[A-Za-z_][A-Za-z0-9_]*\}|<[A-Z_]+>")
WORDS = re.compile(r"[A-Za-z ]+")
SUBST_LITERAL = re.compile(r"\$\(\s*(?:echo|printf|yes)\b")  # $(echo x) is a literal in disguise
TRAIL = set("`,;.)\"'")
KEYS = r"password|passwd|pwd|secret[_-]?key|secret|token|api[_-]?key|access[_-]?key|private[_-]?key"
V = r"(?P<v><[A-Za-z ]{1,80}>|\S+)"  # a value: a word placeholder with spaces, or one word
# (name, pattern, what to do with group "v"): None = the value must be a clean reference
VALUE_RULES = [
    # the name must END with a key word: --max_new_tokens=, --tokenizer=, key_path= are not keys
    ("password, token, or key with a value",
     re.compile(rf"(?i)(?<![A-Za-z0-9_-])(?P<k>[A-Za-z0-9_-]*(?:{KEYS}))[\"']?\s*[:=]\s*{V}"), None),
    ("Authorization header with a literal", re.compile(rf"(?i)\bAuthorization:\s*(?:Bearer|Basic|token)\s+{V}"), None),
    ("password in a URL", re.compile(r"(?<![A-Za-z0-9+.-])[A-Za-z][A-Za-z0-9+.-]*://[^\s/:@]+:(?P<v>[^\s/@]+)@"), None),
    ("--password with a literal", re.compile(rf"--password\s+{V}"), lambda v: "" if v.startswith("-") else v),
    ("sshpass with a literal password", re.compile(rf"\bsshpass\s+-p\s*{V}"), None),
    ("SSHPASS with a literal", re.compile(rf"(?i)(?<![A-Za-z0-9_])SSHPASS\s*=\s*{V}"), None),
    ("netrc password with a literal", re.compile(rf"(?i)(?:^|\t)[ ]*(?:[-*][ ]+)?`?password[ \t]+{V}"), None),
    ("netrc password with a literal", re.compile(rf"(?i)(?<!\S)login\s+\S+\s+password\s+{V}"), None),
]
# (name, command word, option pattern, post): checked only in the part of the line between | ; &
SEGMENT_RULES = [
    ("curl -u with a literal password", re.compile(r"\bcurl\b"),
     re.compile(r"(?<!\S)(?:-u|--user)(?:\s+|=)[\"']?(?P<v>[^\s\"']+)"), lambda v: v.partition(":")[2]),
    ("docker login with a literal password", re.compile(r"\bdocker\s+login\b"),
     re.compile(rf"(?<!\S)-p(?:\s+|=){V}"), None),
]
PATTERN_RULES = [
    ("private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("token prefix", re.compile(r"\b(?:ghp_|github_pat_|sk-|hf_|AKIA|xox[bp]-)[A-Za-z0-9_-]{10}")),
]
SUDO = re.compile(r"(?<![\w-])sudo(?![\w-])")
STDIN_FLAG = re.compile(r"(?<![^\s`'\"(])(?:-[A-RT-Za-z]*S[A-Za-z]*|--stdin)(?![^\s`'\");|&])")
CHPASSWD = re.compile(r"(?<![\w-])chpasswd(?![\w-])")
SPECIAL = re.compile(r"[\s$<>|&;()`]")
OPS = ("<<<", "<<", "<(", ">>", ">&", "<&", "&>", "&&", "||", "|&", "|", "&", ";", "(", ")", "`", "<", ">")
REDIRECTS = {"<<<", "<<", ">>", ">&", "<&", "&>", "<", ">"}
SOURCES = {"echo", "printf", "yes"}
ECHO_FLAG = re.compile(r"-[neE]+")
ECHO_FORMAT = re.compile(r"""(['"])%[sbd]?(?:\\n)?\1""")


def is_ref(v):
    opens, closes, i = v.count("{"), v.count("}"), len(v)
    while i > 0:  # drop punctuation after a value, and a closing } that is not part of it
        if v[i - 1] in TRAIL:
            i -= 1
        elif v[i - 1] == "}" and closes > opens:
            closes -= 1
            i -= 1
        else:
            break
    v = v[:i].lstrip('`"')
    if v.startswith("$("):
        return not SUBST_LITERAL.match(v)
    if len(v) > 2 and v[0] == "<" and v[-1] == ">" and WORDS.fullmatch(v[1:-1]) and len(v[1:-1].split()) >= 2:
        return True
    return REF.fullmatch(v) is not None


class StdinScan:
    """Finds a literal that echo, printf, yes, or <<< sends into sudo -S / --stdin or chpasswd.

    The line is split once into shell words and operators. Quotes stay inside words, so a command
    inside quotes (ssh h 'echo x | sudo -S true') is still seen. $( ... ) is one word, and its
    body is scanned on its own; a ( ) or { } group piped on counts for every command in it.
    Each character is tokenized once."""

    def __init__(self, line):
        self.line = line
        self.sudo = [m.start() for m in SUDO.finditer(line)]
        flags = [m.start() for m in STDIN_FLAG.finditer(line)]
        self.last_flag = flags[-1] if flags else -1
        chp = [m.start() for m in CHPASSWD.finditer(line)]
        self.last_chpasswd = chp[-1] if chp else -1
        self.match, stack = {}, []
        for i, c in enumerate(line):
            if c == "(":
                stack.append(i)
            elif c == ")" and stack:
                self.match[stack.pop()] = i

    def sudo_s_after(self, pos):
        """A sudo after pos, with -S or --stdin later on the line."""
        k = bisect.bisect_right(self.sudo, pos)
        return k < len(self.sudo) and self.sudo[k] < self.last_flag

    def tokens(self, lo, hi):
        toks, subs, i, start = [], [], lo, None
        line = self.line
        while i < hi:
            m = SPECIAL.search(line, i, hi)
            j = m.start() if m else hi
            if j > i and start is None:
                start = i
            i = j
            if i >= hi:
                break
            c = line[i]
            if c == "$":
                if line.startswith("$(", i) and i + 1 in self.match:  # an open $( with no ) is $ and (
                    end = min(self.match[i + 1], hi)
                    subs.append((i + 2, end))
                    i = end + 1
                else:
                    i += 1
                if start is None:
                    start = j
                continue
            if start is not None:
                toks.append(("w", line[start:i], start, i))
                start = None
            if c.isspace():
                i += 1
                continue
            op = next(o for o in OPS if line.startswith(o, i))
            toks.append(("op", op, i, i + len(op)))
            i += len(op)
        if start is not None:
            toks.append(("w", line[start:hi], start, hi))
        return toks, subs

    def literal(self, args, colon):
        for a in args:
            if ECHO_FLAG.fullmatch(a) or ECHO_FORMAT.fullmatch(a) or is_ref(a):
                continue
            if colon and is_ref(a.strip("`'\"").partition(":")[2]):
                continue
            return True
        return False

    def here_string(self, toks, k):
        """toks[k] is <<<: True if its value is a literal sent into sudo -S or chpasswd."""
        if k + 1 >= len(toks) or toks[k + 1][0] != "w":
            return False
        into_sudo, into_chp = self.sudo_s_after(-1), self.last_chpasswd >= 0
        return (into_sudo or into_chp) and self.literal([toks[k + 1][1]], into_chp)

    def group_hit(self, nxt, pending):
        """A group closed just before token nxt: True if a literal from inside it is piped into sudo -S."""
        if not pending or nxt is None or nxt[1] not in ("|", "|&"):
            return False
        into_sudo, into_chp = self.sudo_s_after(nxt[2]), self.last_chpasswd > nxt[2]
        return (into_sudo or into_chp) and any(self.literal(a, into_chp) for a in pending)

    def close_group(self, groups, nxt):
        pending = groups.pop() if groups else []
        if groups:
            groups[-1] += pending
        return self.group_hit(nxt, pending)

    def scan(self):
        work = [(0, len(self.line))]  # spans to scan: the line, then each $( ... ) body (no recursion)
        while work:
            toks, subs = self.tokens(*work.pop())
            work += subs
            if self.command_hit(toks):
                return True
        return False

    def command_hit(self, toks):
        k, prev, groups = 0, None, []  # groups: for each open ( or {, the source args inside it
        while k < len(toks):
            if toks[k][0] == "op":
                op = toks[k][1]
                if op == "<<<" and self.here_string(toks, k):
                    return True
                if op in ("(", "<("):
                    groups.append([])
                elif op == ")" and self.close_group(groups, toks[k + 1] if k + 1 < len(toks) else None):
                    return True
                prev = op
                k += 1
                continue
            words, before, out_at = [], prev, None
            while k < len(toks):  # one simple command: words up to an operator that is not a redirect
                kind, text, s, e = toks[k]
                if kind == "w":
                    words.append(text)
                    k += 1
                    continue
                if text not in REDIRECTS:
                    break
                if text == "<<<" and self.here_string(toks, k):
                    return True
                if text in (">", ">>", "&>") and out_at is None:
                    out_at = s  # echo x > file; sudo -S true < file
                if words and words[-1].isdigit() and toks[k - 1][3] == s:
                    words.pop()  # the 2 of 2>/dev/null
                k += 2 if k + 1 < len(toks) and toks[k + 1][0] == "w" else 1
            end = toks[k] if k < len(toks) else None
            if "{" in words:  # a { } group; words before it are a list marker or text
                groups.append([])
                words = words[words.index("{") + 1:]
            if words == ["}"]:
                if self.close_group(groups, end):
                    return True
                continue
            src = next((n for n, w in enumerate(words) if w.strip("'\"").rsplit("/", 1)[-1] in SOURCES), None)
            if src is None:
                continue
            piped = end is not None and end[1] in ("|", "|&")
            into_sudo = ((piped and self.sudo_s_after(end[2])) or (before == "<(" and self.sudo_s_after(-1))
                         or (out_at is not None and self.sudo_s_after(out_at)))
            into_chp = piped and self.last_chpasswd > end[2]
            if (into_sudo or into_chp) and self.literal(words[src + 1:], into_chp):
                return True
            if groups:
                groups[-1].append(words[src + 1:])
        return False


def secret_hit(line):
    for name, rx, post in VALUE_RULES:
        for m in rx.finditer(line):
            if m.groupdict().get("k") == "PWD":  # the shell's current folder
                continue
            v = post(m.group("v")) if post else m.group("v")
            if v and not is_ref(v):
                return name
    for seg in re.split(r"[|;&]", line):
        for name, cmd, rx, post in SEGMENT_RULES:
            c = cmd.search(seg)
            if c:
                for m in rx.finditer(seg, c.end()):
                    v = post(m.group("v")) if post else m.group("v")
                    if v and not is_ref(v):
                        return name
    for name, rx in PATTERN_RULES:
        if rx.search(line):
            return name
    if StdinScan(line).scan():
        return "literal piped into sudo -S or chpasswd"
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
        self.dir_real = Path(os.path.realpath(folder))
        self.root = self.dir_real.parent.parent
        self.today = today
        self.out = []
        self.fails = 0
        self.texts = {}  # name in the folder -> text, or None after a FAIL

    def fail(self, file, line, reason):
        self.out.append(f"FAIL: {file}:{line}: {reason}")
        self.fails += 1

    def hint(self, file, line, text):
        self.out.append(f"HINT: {file}:{line}: {text}")

    def read(self, name):
        """The text of a regular file in the folder, or None after a FAIL. Never opens a FIFO or a symlink."""
        if name not in self.texts:
            text = None
            try:
                if not stat.S_ISREG(os.lstat(self.dir / name).st_mode):
                    self.fail(name, 1, "not a regular file (symlink, folder, or special file)")
                else:
                    text = (self.dir / name).read_text(encoding="utf-8", errors="replace")
            except (OSError, ValueError) as e:
                self.fail(name, 1, f"cannot read: {getattr(e, 'strerror', None) or e}")
            self.texts[name] = text
        return self.texts[name]

    def names(self):
        """Every entry under the folder. Symlinked folders and folders named *.md are entries, not entered."""
        out = []

        def onerror(e):
            self.fail(self.rel(e.filename), 1, f"cannot list: {e.strerror or e}")

        for top, dirs, files in os.walk(self.dir, onerror=onerror):
            for d in list(dirs):
                if os.path.islink(os.path.join(top, d)) or d.endswith(".md"):
                    dirs.remove(d)
                    out.append(self.rel(os.path.join(top, d)))
            out += [self.rel(os.path.join(top, f)) for f in files]
        return sorted(out)

    def rel(self, path):
        try:
            return Path(path).relative_to(self.dir).as_posix()
        except ValueError:
            return str(path)

    def resolve(self, f, bases):
        """(real path, None) of the first existing f under bases, or (None, reason). Must be inside the project."""
        try:
            for base in bases:
                cand = os.path.join(base, f)
                if os.path.exists(cand):
                    real = os.path.realpath(cand)
                    if not Path(real).is_relative_to(self.root):
                        return None, f"{f} is outside the project"
                    return real, None
        except (OSError, ValueError):
            return None, f"{f} is not a usable path"
        return None, f"{f} does not exist"

    def caps(self, name, text, cap):
        n = len(text.splitlines())
        if n > cap[0]:
            self.fail(name, 1, f"{n} lines, cap is {cap[0]} lines")
        if len(text) > cap[1]:
            self.fail(name, 1, f"{len(text)} chars, cap is {cap[1]} chars")
        for i, l in enumerate(text.splitlines(), 1):
            if len(l) > LINE_CAP:
                self.fail(name, i, f"line has {len(l)} chars, cap is {LINE_CAP}")

    def run(self):
        names = self.names()
        listed = self.index(names)
        for name in names:
            text = self.read(name)
            if name in ("index.md", "log.tsv") or text is None:
                continue
            if not name.endswith(".md"):
                self.fail(name, 1, "not allowed here: only index.md, log.tsv, and .md topic files")
                continue
            if str(self.dir_real / name) not in listed:
                self.fail(name, 1, "topic file is not listed in index.md")
            self.topic(name, text)
        self.log(names)
        for name, text in self.texts.items():
            for i, l in enumerate((text or "").splitlines(), 1):
                hit = secret_hit(l)
                if hit:
                    self.fail(name, i, f"possible secret ({hit})")
        self.out.append("PASS" if not self.fails else f"FAIL ({self.fails})")
        return 0 if not self.fails else 1

    def index(self, names):
        if "index.md" not in names:
            self.fail("index.md", 1, "missing")
            return set()
        text = self.read("index.md")
        if text is None:
            return set()
        lines = text.splitlines()
        self.caps("index.md", text, INDEX_CAP)
        if lines[:3] != HEADER:
            self.fail("index.md", 1, "lines 1-3 are not the fixed header")
        listed = set()
        for i, line in enumerate(lines[3:], 4):
            cells = [c.strip() for c in line.strip().strip("|").split("|")] if line.startswith("|") else []
            if len(cells) < 4 or cells[2] == "File" or re.fullmatch(r"[-: ]+", cells[2]):
                continue
            f = cells[2].strip("`")
            real, err = self.resolve(f, (self.dir, self.root))
            if err is None and not os.path.isfile(real):
                err = f"{f} is not a file"
            if err is None and Path(real).is_relative_to(self.dir_real) and not real.endswith(".md"):
                err = f"{f} is inside the notes folder but is not a .md topic file"
            if err:
                self.fail("index.md", i, f"row file: {err}")
            else:
                listed.add(real)
        return listed

    def topic(self, name, text):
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
            elif d > self.today:
                self.hint(name, verified[0], f"Verified {d} is in the future; run its doctor before you trust it")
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
            see = l[4:].strip() if l.startswith("See:") else ""  # no regex: linear on a long line
            if see:
                _real, err = self.resolve(see, (self.root,))
                if err:
                    self.fail(name, i, f"See path: {err}")
            if "CONFLICT:" in l:
                self.hint(name, i, l.strip())

    def doctor(self, name, lines, heads):
        start = next(i for i, h in heads if h == "Doctor")
        end = next((i for i, _h in heads if i > start), len(lines) + 1)
        body = [(i, l) for i, l in enumerate(lines, 1) if start < i < end and l.strip()]
        if len(body) != 1 or not DOCTOR_LINE.match(body[0][1]):
            self.fail(name, start, "Doctor must have exactly one line: `cmd` -> expect <text>")

    def log(self, names):
        text = self.read("log.tsv") if "log.tsv" in names else None
        if text is None:
            return
        lines = text.splitlines()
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


def find_notes(start):
    """The nearest .gostack/verify from start up to the nearest folder with a .git (the project root).
    With no .git above start, only start itself. Returns (folder, found)."""
    d = Path(start).resolve()
    chain = [d, *d.parents]
    root = next((c for c in chain if (c / ".git").exists()), d)
    for cand in chain[:chain.index(root) + 1]:
        if (cand / ".gostack" / "verify").is_dir():
            return (cand / ".gostack" / "verify").resolve(), True
    return root / ".gostack" / "verify", False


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
    # a file name may hold bytes that are not UTF-8: print them escaped, never a traceback
    sys.stdout.reconfigure(errors="backslashreplace")
    if a.dir is None:
        folder, found = find_notes(Path.cwd())
        print(f"checking: {folder}")
        if not found:
            print("PASS (no notes)")
            return 0
    else:
        folder = a.dir
        print(f"checking: {Path(folder).resolve()}")
        if not Path(folder).is_dir():
            print(f"FAIL: {folder}: no such folder\nFAIL (1)")
            return 1
    lint = Lint(folder, today)
    code = lint.run()
    print("\n".join(lint.out))
    return code


if __name__ == "__main__":
    sys.exit(main())
