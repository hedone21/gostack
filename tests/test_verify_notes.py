"""Tests for scripts/verify_notes.py. Run: python3 -m unittest discover -s tests -p 'test_*.py'"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "verify_notes.py"
FIX = ROOT / "tests" / "fixtures" / "verify"
TODAY = "2026-12-02"
PAD = "2026-12-02\tphone\tc\t"
LOG_HEAD = "date\ttopic\tchange\tevidence\n"
INDEX_HEAD = ["# Verify notes",
              "Read only the topic you need. Run its Doctor first. Do not read log.tsv.",
              "If a run proves a note wrong, or a check works only after a failed try, "
              "fix it now with the gostack:verify-notes skill."]


def lint(folder, today=TODAY, cwd=None):
    args = [sys.executable, str(SCRIPT), "lint"] + ([str(folder)] if folder is not None else [])
    if today:
        args += ["--today", today]
    return subprocess.run(args, capture_output=True, text=True, timeout=60, cwd=cwd)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = Path(self.tmp.name) / "proj"
        shutil.copytree(FIX / "project", self.proj)
        self.dir = self.proj / ".gostack" / "verify"
        shutil.copytree(FIX / "notes", self.dir)

    def tearDown(self):
        self.tmp.cleanup()

    def reset(self):
        self.tearDown()
        self.setUp()

    def read(self, name):
        return (self.dir / name).read_text()

    def write(self, name, text):
        (self.dir / name).write_text(text)

    def edit(self, name, old, new):
        text = self.read(name)
        self.assertIn(old, text)
        self.write(name, text.replace(old, new, 1))

    def add_gotcha(self, line):
        self.edit("phone.md", "\n- sudo: ask the user", "\n" + line + "\n- sudo: ask the user")

    def add_log_row(self, evidence, change="c"):
        with open(self.dir / "log.tsv", "a") as f:
            f.write(f"2026-12-02\tphone\t{change}\t{evidence}\n")

    def fails(self, r):
        return [l for l in r.stdout.splitlines() if l.startswith("FAIL:")]

    def hints(self, r):
        return [l for l in r.stdout.splitlines() if l.startswith("HINT:")]

    def assert_pass(self, r):
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r.stdout.splitlines()[-1], "PASS", r.stdout)
        self.assertEqual(self.fails(r), [], r.stdout)

    def assert_fail(self, r, file, reason=None, n=1):
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        lines = r.stdout.splitlines()
        self.assertEqual(lines[-1], f"FAIL ({n})", r.stdout)
        got = self.fails(r)
        self.assertEqual(len(got), n, r.stdout)
        self.assertTrue(any(l.startswith(f"FAIL: {file}:") and (reason is None or reason in l.lower())
                            for l in got), r.stdout)


class BasicTests(Base):
    def test_good_fixture_passes(self):
        r = lint(self.dir)
        self.assert_pass(r)
        self.assertEqual(self.hints(r), [])

    def test_explicit_missing_folder_fails(self):
        missing = self.proj / "nothing-here"
        r = lint(missing)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertEqual(r.stdout.splitlines()[:2], [f"checking: {missing}", f"FAIL: {missing}: no such folder"])
        self.assertEqual(r.stdout.splitlines()[-1], "FAIL (1)")
        r = lint(self.dir / "index.md")  # a file is not a folder
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("no such folder", r.stdout)

    def test_first_line_names_the_checked_folder(self):
        r = lint(self.dir)
        self.assertEqual(r.stdout.splitlines()[0], f"checking: {self.dir.resolve()}")
        os.symlink(self.dir, self.proj / "notes-link")
        r = lint(self.proj / "notes-link")
        self.assertEqual(r.stdout.splitlines()[0], f"checking: {self.dir.resolve()}")
        (self.proj / ".git").mkdir()
        r = lint(None, cwd=self.proj / "docs")
        self.assertEqual(r.stdout.splitlines()[0], f"checking: {self.dir.resolve()}")
        real = Path(self.tmp.name) / "real-gostack"
        shutil.move(self.proj / ".gostack", real)
        os.symlink(real, self.proj / ".gostack")  # a symlinked .gostack: the line shows the real folder
        r = lint(None, cwd=self.proj)
        self.assertEqual(r.stdout.splitlines()[0], f"checking: {(real / 'verify').resolve()}")

    def test_no_argument_with_no_notes_is_pass(self):
        empty = Path(self.tmp.name) / "empty"
        empty.mkdir()
        r = lint(None, cwd=empty)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(r.stdout.splitlines(), [f"checking: {empty.resolve() / '.gostack' / 'verify'}",
                                                 "PASS (no notes)"])

    def test_no_argument_searches_upward_to_the_git_root(self):
        (self.proj / ".git").mkdir()
        self.assert_pass(lint(None, cwd=self.proj))
        self.add_gotcha("- password: hunter22")
        for sub in (".", "docs", ".gostack/verify"):
            with self.subTest(cwd=sub):
                self.assert_fail(lint(None, cwd=self.proj / sub), "phone.md", "secret")

    def test_no_git_checks_only_the_current_folder(self):
        self.add_gotcha("- password: hunter22")
        self.assert_fail(lint(None, cwd=self.proj), "phone.md", "secret")
        r = lint(None, cwd=self.proj / "docs")  # no .git: the search does not leave the current folder
        self.assertEqual(r.stdout.splitlines(), [f"checking: {(self.proj / 'docs').resolve() / '.gostack' / 'verify'}",
                                                 "PASS (no notes)"])

    def test_nearest_notes_folder_wins(self):
        (self.proj / ".git").mkdir()
        self.add_gotcha("- password: hunter22")
        sub = self.proj / "crates" / "x"
        shutil.copytree(FIX / "project", sub)
        shutil.copytree(FIX / "notes", sub / ".gostack" / "verify")
        r = lint(None, cwd=sub / "docs")
        self.assert_pass(r)
        self.assertEqual(r.stdout.splitlines()[0], f"checking: {(sub / '.gostack' / 'verify').resolve()}")

    def test_search_stops_at_the_git_root(self):
        (self.proj / "docs" / ".git").mkdir()  # docs is a repository inside the project
        r = lint(None, cwd=self.proj / "docs")
        self.assertEqual(r.stdout.splitlines()[-1], "PASS (no notes)")
        self.assertEqual(r.returncode, 0)

    def test_file_name_that_is_not_utf8_fails_cleanly(self):
        (self.dir / os.fsdecode(b"bad\xff.md")).write_text("x\n")
        r = subprocess.run([sys.executable, str(SCRIPT), "lint", str(self.dir), "--today", TODAY],
                           capture_output=True, timeout=60, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        out, err = r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")
        self.assertNotIn("Traceback", out + err)
        self.assertEqual(r.returncode, 1, out + err)
        self.assertTrue(any(l.startswith("FAIL: bad") for l in out.splitlines()), out)
        self.assertRegex(out.splitlines()[-1], r"^FAIL \(\d+\)$")


class CapTests(Base):
    def topic_lines(self, n):
        # pad Gotchas with short lines up to n lines in total
        cur = len(self.read("phone.md").splitlines())
        self.edit("phone.md", "\n- sudo: ask", "\n" + "- x\n" * (n - cur) + "- sudo: ask")
        self.assertEqual(len(self.read("phone.md").splitlines()), n)

    def test_topic_41_lines_fails_and_40_passes(self):
        self.topic_lines(40)
        self.assert_pass(lint(self.dir))
        self.topic_lines(41)
        self.assert_fail(lint(self.dir), "phone.md", "lines")

    def test_topic_over_2400_chars_in_few_lines_fails(self):
        self.add_gotcha("\n".join(["- " + "word " * 50] * 10))  # lines under the 300-char line cap
        self.assertLessEqual(len(self.read("phone.md").splitlines()), 40)
        self.assert_fail(lint(self.dir), "phone.md", "chars")

    def test_topic_char_cap_boundary(self):
        for _ in range(7):
            self.add_gotcha("- " + "b" * 250)  # lines under the 300-char line cap
        base = len(self.read("phone.md"))
        self.add_gotcha("- " + "a" * (2400 - base - 3))  # + "\n" and the "- " already counted
        self.assertEqual(len(self.read("phone.md")), 2400)
        self.assert_pass(lint(self.dir))
        self.edit("phone.md", "- aaa", "- aaaa")
        self.assertEqual(len(self.read("phone.md")), 2401)
        self.assert_fail(lint(self.dir), "phone.md", "chars")

    def test_index_31_lines_fails_and_30_passes(self):
        row = "| phone | again | phone.md | - |\n"
        n = len(self.read("index.md").splitlines())
        self.write("index.md", self.read("index.md") + row * (30 - n))
        self.assertEqual(len(self.read("index.md").splitlines()), 30)
        self.assert_pass(lint(self.dir))
        self.write("index.md", self.read("index.md") + row)
        self.assert_fail(lint(self.dir), "index.md", "lines")

    def test_index_over_1600_chars_fails(self):
        row = "| phone | " + "r" * 250 + " | phone.md | - |\n"  # rows under the 300-char line cap
        self.write("index.md", self.read("index.md") + row * 6)
        self.assert_fail(lint(self.dir), "index.md", "chars")


class IndexTests(Base):
    def test_header_edited_fails(self):
        for i in range(3):
            with self.subTest(line=i + 1):
                self.reset()
                lines = self.read("index.md").splitlines()
                lines[i] += " "
                self.write("index.md", "\n".join(lines) + "\n")
                self.assert_fail(lint(self.dir), "index.md", "header")

    def test_row_to_missing_file_fails(self):
        self.edit("index.md", "| phone.md |", "| nophone.md |")
        r = lint(self.dir)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertTrue(any(l.startswith("FAIL: index.md:") and "nophone.md" in l for l in self.fails(r)), r.stdout)

    def test_topic_not_in_index_fails(self):
        shutil.copy(self.dir / "phone.md", self.dir / "host.md")
        self.assert_fail(lint(self.dir), "host.md", "index")

    def test_pointer_to_project_doc_passes_and_missing_doc_fails(self):
        self.assert_pass(lint(self.dir))  # the fixture row points to docs/OPS.md
        (self.proj / "docs" / "OPS.md").unlink()
        self.assert_fail(lint(self.dir), "index.md", "docs/ops.md")

    def test_missing_index_fails(self):
        (self.dir / "index.md").unlink()
        r = lint(self.dir)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertTrue(any(l.startswith("FAIL: index.md:") for l in self.fails(r)), r.stdout)


class TopicTests(Base):
    def test_verified_missing_or_bad_fails(self):
        for bad in (None, "Verified: YYYY-MM-DD", "Verified: 2026-13-40", "Verified: 2026-02-30"):
            with self.subTest(bad=bad):
                self.reset()
                if bad is None:
                    self.edit("phone.md", "Verified: 2026-12-02\n", "")
                else:
                    self.edit("phone.md", "Verified: 2026-12-02", bad)
                self.assert_fail(lint(self.dir), "phone.md", "verified")

    def test_sections_out_of_order_or_missing_fail(self):
        text = self.read("phone.md")
        swapped = text.replace("## Commands", "## TMP").replace("## Doctor", "## Commands").replace("## TMP", "## Doctor")
        self.write("phone.md", swapped)
        r = lint(self.dir)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertTrue(any("section" in l.lower() for l in self.fails(r)), r.stdout)
        for name in ("Preconditions", "Doctor", "Commands", "Gotchas"):
            with self.subTest(missing=name):
                self.write("phone.md", text.replace(f"## {name}\n", ""))
                r = lint(self.dir)
                self.assertEqual(r.returncode, 1, r.stdout)
                self.assertTrue(any(l.startswith("FAIL: phone.md:") for l in self.fails(r)), r.stdout)

    def test_see_path_must_exist(self):
        self.edit("phone.md", "See: CLAUDE.md", "See: docs/NOPE.md")
        self.assert_fail(lint(self.dir), "phone.md", "docs/nope.md")
        self.edit("phone.md", "See: docs/NOPE.md", "See: docs/OPS.md")
        self.assert_pass(lint(self.dir))


class DoctorTests(Base):
    DOC = "`adb -s R3CY408S4HN get-state` -> expect device\n"

    def test_doctor_line_count_and_form(self):
        self.edit("phone.md", self.DOC, "")
        self.assert_fail(lint(self.dir), "phone.md", "doctor")
        self.edit("phone.md", "## Doctor\n", "## Doctor\n" + self.DOC + "`adb devices` -> expect R3CY\n")
        self.assert_fail(lint(self.dir), "phone.md", "doctor")
        self.edit("phone.md", "`adb devices` -> expect R3CY\n", "")
        self.assert_pass(lint(self.dir))

    def test_doctor_wrong_form_fails(self):
        for bad in ("adb get-state -> expect device", "`adb get-state` expect device",
                    "`adb get-state` -> device", "`adb get-state` -> expect", "``  -> expect device"):
            with self.subTest(bad=bad):
                self.reset()
                self.edit("phone.md", self.DOC, bad + "\n")
                self.assert_fail(lint(self.dir), "phone.md", "doctor")

    def test_doctor_simple_command_passes(self):
        self.edit("phone.md", self.DOC, "`adb devices` -> expect R3CY408S4HN device\n")
        self.assert_pass(lint(self.dir))


class SecretTests(Base):
    # raw strings: no real newline may enter a note line or a log row
    MUST_FAIL = [
        r"password: hunter22",
        r"token=abc123",
        r"SECRET_KEY=abc123",
        r"secret_key: x1y2z3",
        r"echo pw | sudo -S true",
        r"printf 'pw\n' | sudo -S true",
        r"sshpass -p pw ssh h",
        "-----BEGIN OPENSSH PRIVATE KEY-----",
        "-----BEGIN PRIVATE KEY-----",
        "ghp_" + "a1B2c3D4e5" * 2,
        "github_pat_" + "a1B2c3D4e5" * 2,
        "sk-" + "a1B2c3D4e5" * 2,
        "hf_" + "a1B2c3D4e5" * 2,
        "AKIA" + "A1B2C3D4E5" * 2,
        "xoxb-" + "1234567890" * 2,
        "xoxp-" + "1234567890" * 2,
        # the exemption takes only a clean reference, not a default value or a literal in disguise
        r'echo "${PW:-hunter22}" | sudo -S true',
        r"echo $'hunter22' | sudo -S true",
        r"password: ${PW:-hunter22}",
        r"token: ${HF_TOKEN:-abc123def456}",
        r"sshpass -p ${PW:-hunter22} ssh h",
        r"sshpass -p $'hunter22' ssh h",
        r"password: <hunter22>",
        r"password: <Password>",
        # sudo with flags, with or without arguments, -S anywhere in the flag list
        r"echo pw | sudo -u root -S true",
        r"echo pw | sudo -S -u root true",
        r"echo pw | sudo -k -S true",
        r"echo pw | sudo -nS true",
        r"echo pw | sudo --stdin true",
        r"echo pw | sudo -u root --stdin true",
        r"printf 'pw\n' | sudo -u root -S true",
        r"sudo -S true <<< hunter22",
        # names with a prefix or a suffix, quotes, export, JSON
        r"export FOO_TOKEN=abc123def456",
        r"HF_TOKEN=abc123 huggingface-cli download m",
        r"export DB_PASSWORD=hunter22",
        r"MYSQL_PWD=hunter22 mysql -u root",
        r"PGPASSWORD=hunter22 psql -h db",
        r"client_secret: s3cr3tvalue",
        r"aws_secret_access_key = wJalrXUtnFEMI/K7MDENGbPxRfiCYEXAMPLEKEY",
        r"""export API_KEY="abc123def" """,
        r"PRIVATE_KEY=abc123",
        r"access-key: abc123",
        r'{"password": "hunter22"}',
        r"Token: abc123",
        # other forms
        r"Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.abc",
        r"curl -H 'Authorization: Bearer abc123def456' https://h",
        r"Authorization: Basic dXNlcjpwYXNz",
        r"git clone https://user:hunter22@git.example.com/r.git",
        r"curl -u admin:hunter22 https://h/api",
        r"curl --user admin:hunter22 https://h/api",
        r"mysql --password hunter22",
        r"mysql --password=hunter22",
        # a literal from echo, printf, yes, or <<< into a line with sudo -S later on (also after ssh, a path)
        r"echo hunter22 | sudo -S",
        r"echo hunter22 | ssh pi@rpi4 sudo -S nvpmodel -q",
        r"echo hunter22 | /usr/bin/sudo -S true",
        r"ssh pi@rpi4 'echo hunter22 | sudo -S true'",
        r"yes hunter22 | sudo -S true",
        r"echo hunter22 2>/dev/null | sudo -S true",
        r"sudo -S true < <(echo hunter22)",
        r"echo hunter22 > /tmp/p; sudo -S true < /tmp/p",
        r"(echo hunter22) | sudo -S true",
        r"{ echo hunter22; } | sudo -S true",
        r"(cd /x && echo hunter22) | sudo -S true",
        r"echo 'root:hunter22' | sudo chpasswd",
        r"pwd=hunter22",
        r"password: <hunter>",
        # more literal forms
        r"curl -H 'Authorization: token abc123def456' https://api.github.com",
        r"SSHPASS=hunter22 sshpass -e ssh pi@rpi4",
        r"docker login -u u -p hunter22",
        r"docker login -u u --password hunter22",
        r"password hunter22",
        r"machine h login u password hunter22",
    ]
    ALLOWED = [
        r"""printf '%s\n' "$PW" | sudo -S true""",
        r"token: $HF_TOKEN",
        r"sudo: ask the user, pass by stdin",
        r"password: <PASSWORD>",
        r"token: <TOKEN>",
        r'token: "${HF_TOKEN}"',
        r'token: "$HF_TOKEN"',
        r"sshpass -p $PW ssh h",
        r"sshpass -p <PW> ssh h",
        r'sshpass -p "${PW}" ssh h',
        r"sudo -S reads the password from stdin",
        r"ghp_short",
        r'export HF_TOKEN="$HF_TOKEN"',
        r"HF_TOKEN=$HF_TOKEN huggingface-cli download m",
        r"export DB_PASSWORD=${DB_PASSWORD}",
        r'echo "$PW" | sudo -S true',
        r"""printf '%s\n' "$PW" | sudo -S -u root true""",
        r'sudo -S true <<< "$PW"',
        r'curl -H "Authorization: Bearer $TOKEN" https://h',
        r"curl -u admin:$PW https://h/api",
        r"git clone https://user:$TOKEN@git.example.com/r.git",
        r"mysql --password=$DB_PW",
        r"mysql --password $DB_PW",
        r'{"token": "$HF_TOKEN"}',
        r"echo pw | sudo true",
        r'echo "root:$PW" | sudo chpasswd',
        r"""(printf '%s\n' "$PW") | sudo -S true""",
        r'(echo done) ; sudo -S true <<< "$PW"',
        r"""printf '%s\n' "$PW" | ssh pi@rpi4 sudo -S nvpmodel -q""",
        r"yes | sudo apt install x",
        r"docker login -u u --password-stdin",
        r"docker login -u u -p $PW",
        r"SSHPASS=$PW sshpass -e ssh h",
        r"curl -H 'Authorization: token $GH_TOKEN' https://h",
        # names that only contain a key word, the shell's PWD, command substitution, word placeholders
        r"python bench.py --max_new_tokens=128",
        r"python bench.py --max-tokens=256",
        r"vllm serve m --tokenizer=meta-llama/Llama-3.1-8B",
        r"max_tokens: 512",
        r"tokenizer_path: /home/u/models/tok.json",
        r"private_key_path=~/.ssh/id_ed25519",
        r"PWD=/work make test",
        r"HF_TOKEN=$(cat ~/.hf_token) huggingface-cli download m",
        r'curl -H "Authorization: Bearer $(cat ~/.tok)" https://h',
        r"password: <ask the user>",
    ]

    def test_secret_in_topic_fails(self):
        for s in self.MUST_FAIL:
            with self.subTest(s=s):
                self.reset()
                self.add_gotcha("- " + s)
                self.assert_fail(lint(self.dir), "phone.md", "secret")

    def test_secret_in_log_fails(self):
        for s in self.MUST_FAIL:
            with self.subTest(s=s):
                self.reset()
                self.add_log_row(s)
                self.assert_fail(lint(self.dir), "log.tsv", "secret")

    def test_secret_in_index_fails(self):
        self.write("index.md", self.read("index.md") + "| phone | password: hunter22 | phone.md | - |\n")
        self.assert_fail(lint(self.dir), "index.md", "secret")

    def test_secret_in_doctor_fails(self):
        self.edit("phone.md", "-> expect device", "-> expect device with token=abc123")
        self.assert_fail(lint(self.dir), "phone.md", "secret")

    def test_allowed_text_passes(self):
        for s in self.ALLOWED:
            with self.subTest(s=s, where="topic"):
                self.reset()
                self.add_gotcha("- " + s)
                self.assert_pass(lint(self.dir))
            with self.subTest(s=s, where="log"):
                self.reset()
                self.add_log_row(s)
                self.assert_pass(lint(self.dir))

    def test_code_span_keeps_the_same_result(self):
        # topics put commands in backticks: the result must not change
        for s in self.ALLOWED:
            with self.subTest(s=s):
                self.reset()
                self.add_gotcha(f"- `{s}`")
                self.assert_pass(lint(self.dir))
        for s in self.MUST_FAIL:
            with self.subTest(s=s):
                self.reset()
                self.add_gotcha(f"- `{s}`")
                self.assert_fail(lint(self.dir), "phone.md", "secret")


class SlowLineTests(Base):
    """A crafted long line finishes fast (no regex backtracking) and fails."""
    LINES = {"sudo -S": "sudo -S " * 5000, "a.": "a." * 20000, "echo": "echo " * 8000,
             "token": "token" * 8000, "curl": "curl " * 8000, "echo x | sudo -S": "echo x | sudo -S " * 2000,
             "sk-": "sk-" * 13000, "}": "token: " + "}" * 40000, "See": "See: a" + " " * 40000 + "b",
             "-SSS": "- -" + "S" * 40000 + "!", "$( open": "$(" * 20000, "( open": "(" * 40000}

    def timed_lint(self):
        t = time.monotonic()
        try:
            r = subprocess.run([sys.executable, str(SCRIPT), "lint", str(self.dir), "--today", TODAY],
                               capture_output=True, text=True, timeout=10)
        except subprocess.TimeoutExpired:
            self.fail("lint takes over 10 s")
        return r, time.monotonic() - t

    def test_long_line_is_fast_and_fails(self):
        for name, line in self.LINES.items():
            for where in ("topic", "log"):
                with self.subTest(name=name, where=where):
                    self.reset()
                    if where == "topic":
                        self.add_gotcha("- " + line)
                    else:
                        self.add_log_row(line)
                    r, sec = self.timed_lint()
                    self.assertLess(sec, 2.0, name)
                    self.assertEqual(r.returncode, 1, r.stdout[-500:])
                    self.assertNotIn("Traceback", r.stderr)

    def test_line_cap_300_chars_in_topic_and_index(self):
        self.add_gotcha("- " + "a" * 298)
        self.assert_pass(lint(self.dir))
        self.edit("phone.md", "- aaa", "- aaaa")
        self.assert_fail(lint(self.dir), "phone.md", "300")
        self.reset()
        row = "| phone | " + "r" * 273 + " | phone.md | - |"
        self.write("index.md", self.read("index.md") + row + "\n")
        self.assertEqual(len(row), 300)
        self.assert_pass(lint(self.dir))
        self.edit("index.md", "| phone | rrr", "| phone | rrrr")
        self.assert_fail(lint(self.dir), "index.md", "300")


class StructureTests(Base):
    def add_row(self, f):
        self.write("index.md", self.read("index.md") + f"| x | y | {f} | - |\n")

    def fails_for(self, r, file):
        return [l for l in self.fails(r) if l.startswith(f"FAIL: {file}:")]

    def test_every_file_in_the_folder_is_checked(self):
        big = "\n".join(f"- line {i}" for i in range(512)) + "\n"
        cases = {"big.txt": big, "t/big.md": big, "t/small.md": self.read("phone.md")}
        for name, text in cases.items():
            for listed in (False, True):
                with self.subTest(name=name, listed=listed):
                    self.reset()
                    (self.dir / name).parent.mkdir(exist_ok=True)
                    (self.dir / name).write_text(text)
                    if listed:
                        self.add_row(name)
                    r = lint(self.dir)
                    if name == "t/small.md" and listed:
                        self.assert_pass(r)  # a topic in a subfolder is fine when it is listed and valid
                    else:
                        self.assertEqual(r.returncode, 1, r.stdout)
                        self.assertTrue(self.fails_for(r, name), r.stdout)
        self.reset()
        (self.dir / "t").mkdir()
        (self.dir / "t" / "big.md").write_text(big)
        self.add_row("t/big.md")
        r = lint(self.dir)
        self.assertTrue(any("lines" in l for l in self.fails_for(r, "t/big.md")), r.stdout)

    def test_index_row_dot_slash_is_normalized(self):
        self.edit("index.md", "| phone.md |", "| ./phone.md |")
        self.assert_pass(lint(self.dir))

    def test_paths_outside_the_project_fail(self):
        for f in ("/etc/passwd", "../../../../../../../../etc/passwd", "../.."):
            with self.subTest(row=f):
                self.reset()
                self.add_row(f)
                r = lint(self.dir)
                self.assertEqual(r.returncode, 1, r.stdout)
                self.assertTrue(self.fails_for(r, "index.md"), r.stdout)
        for f in ("/etc/passwd", "../../../../../../../../etc/passwd"):
            with self.subTest(see=f):
                self.reset()
                self.edit("phone.md", "See: CLAUDE.md", f"See: {f}")
                self.assert_fail(lint(self.dir), "phone.md", "project")

    def test_symlink_out_of_the_project_fails(self):
        os.symlink("/etc/hostname", self.proj / "docs" / "link.md")
        self.add_row("docs/link.md")
        r = lint(self.dir)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertTrue(self.fails_for(r, "index.md"), r.stdout)
        self.reset()
        os.symlink("/etc/hostname", self.proj / "docs" / "link.md")
        self.edit("phone.md", "See: CLAUDE.md", "See: docs/link.md")
        self.assert_fail(lint(self.dir), "phone.md", "project")

    def test_row_inside_the_folder_must_be_a_md_topic(self):
        (self.dir / "extra.txt").write_text("hi\n")
        self.add_row("extra.txt")
        r = lint(self.dir)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertTrue(self.fails_for(r, "index.md"), r.stdout)

    def test_symlinked_subfolder_fails(self):
        out = Path(self.tmp.name) / "outside"
        out.mkdir()
        (out / "x.md").write_text("password: hunter22\n")
        os.symlink(out, self.dir / "sub")
        r = lint(self.dir)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertTrue(self.fails_for(r, "sub"), r.stdout)

    def test_future_verified_gives_hint(self):
        self.edit("phone.md", "Verified: 2026-12-02", "Verified: 2099-01-01")
        r = lint(self.dir)
        self.assert_pass(r)
        self.assertEqual(len(self.hints(r)), 1, r.stdout)
        self.assertIn("future", self.hints(r)[0])


class RobustTests(Base):
    """Odd files never end in a traceback or a hang: each gives a FAIL line for that file."""

    def make(self, kind, path):
        if kind == "broken symlink":
            os.symlink(self.dir / "does-not-exist", path)
        elif kind == "symlink loop":
            os.symlink(path, path)
        elif kind == "folder":
            path.mkdir()
        elif kind == "fifo":
            os.mkfifo(path)
        elif kind == "unreadable":
            path.write_text("x\n")
            path.chmod(0)

    def check(self, kind, name, listed):
        self.make(kind, self.dir / name)
        if listed:
            self.write("index.md", self.read("index.md") + f"| x | y | {name} | - |\n")
        try:
            r = subprocess.run([sys.executable, str(SCRIPT), "lint", str(self.dir), "--today", TODAY],
                               capture_output=True, text=True, timeout=20)
        except subprocess.TimeoutExpired:
            self.fail(f"{kind}: lint hangs")
        finally:
            if kind == "unreadable":
                (self.dir / name).chmod(0o600)
        self.assertNotIn("Traceback", r.stdout + r.stderr)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertRegex(r.stdout.splitlines()[-1], r"^FAIL \(\d+\)$")
        self.assertTrue(any(l.startswith(f"FAIL: {name}:") for l in self.fails(r)), r.stdout)

    def test_odd_files_fail_cleanly(self):
        kinds = ["broken symlink", "symlink loop", "folder", "fifo"]
        if os.geteuid() != 0:
            kinds.append("unreadable")
        for kind in kinds:
            for listed in (False, True):
                with self.subTest(kind=kind, listed=listed):
                    self.reset()
                    self.check(kind, "odd.md", listed)

    def test_odd_log_and_index_fail_cleanly(self):
        for name in ("log.tsv", "index.md"):
            with self.subTest(name=name):
                self.reset()
                (self.dir / name).unlink()
                os.mkfifo(self.dir / name)
                try:
                    r = subprocess.run([sys.executable, str(SCRIPT), "lint", str(self.dir), "--today", TODAY],
                                       capture_output=True, text=True, timeout=20)
                except subprocess.TimeoutExpired:
                    self.fail("lint hangs")
                self.assertNotIn("Traceback", r.stdout + r.stderr)
                self.assertEqual(r.returncode, 1, r.stdout)
                self.assertTrue(any(l.startswith(f"FAIL: {name}:") for l in self.fails(r)), r.stdout)

    def test_fifo_in_the_project_is_not_opened(self):
        os.mkfifo(self.proj / "docs" / "pipe")
        self.edit("phone.md", "See: CLAUDE.md", "See: docs/pipe")
        r = lint(self.dir)  # exists, inside the project: fine, and never opened
        self.assert_pass(r)
        self.reset()
        os.mkfifo(self.proj / "docs" / "pipe")
        self.write("index.md", self.read("index.md") + "| x | y | docs/pipe | - |\n")
        r = lint(self.dir)
        self.assertNotIn("Traceback", r.stdout + r.stderr)
        self.assertEqual(r.returncode, 1, r.stdout)


class LogTests(Base):
    def test_bad_header_fails(self):
        self.edit("log.tsv", "evidence", "proof")
        self.assert_fail(lint(self.dir), "log.tsv", "header")

    def test_bad_rows_fail(self):
        rows = {"3 fields": "2026-12-02\tphone\tc\n", "5 fields": "2026-12-02\tphone\tc\te\tx\n",
                "bad date": "2026-13-02\tphone\tc\te\n", "placeholder date": "YYYY-MM-DD\tphone\tc\te\n",
                "401 chars": PAD + "e" * (401 - len(PAD)) + "\n"}
        for name, row in rows.items():
            with self.subTest(name):
                self.reset()
                with open(self.dir / "log.tsv", "a") as f:
                    f.write(row)
                self.assertEqual(len(row.rstrip("\n")) > 400, name == "401 chars")
                self.assert_fail(lint(self.dir), "log.tsv")

    def test_400_char_row_passes(self):
        row = PAD + "e" * (400 - len(PAD))
        self.assertEqual(len(row), 400)
        with open(self.dir / "log.tsv", "a") as f:
            f.write(row + "\n")
        self.assert_pass(lint(self.dir))

    def test_500_rows_pass(self):
        with open(self.dir / "log.tsv", "a") as f:
            f.write("2026-12-02\tphone\tchange\tevidence\n" * 500)
        self.assert_pass(lint(self.dir))


class HintTests(Base):
    def set_verified(self, day):
        self.edit("phone.md", "Verified: 2026-12-02", f"Verified: {day}")

    def test_old_verified_gives_hint_not_fail(self):
        self.set_verified("2026-11-01")  # 31 days before today
        r = lint(self.dir)
        self.assert_pass(r)
        self.assertEqual(len(self.hints(r)), 1, r.stdout)
        self.assertIn("phone.md", self.hints(r)[0])
        self.assertIn("doctor", self.hints(r)[0])

    def test_30_days_gives_no_hint(self):
        self.set_verified("2026-11-02")
        r = lint(self.dir)
        self.assert_pass(r)
        self.assertEqual(self.hints(r), [])

    def test_conflict_line_gives_hint_each_time(self):
        self.add_gotcha("- CONFLICT: docs/OPS.md:60 says model TBD; run showed Galaxy S25")
        self.add_gotcha("- CONFLICT: docs/OPS.md:70 says port 22; run showed 2222")
        r = lint(self.dir)
        self.assert_pass(r)
        hints = self.hints(r)
        self.assertEqual(len(hints), 2, r.stdout)
        self.assertTrue(all("CONFLICT" in h for h in hints), r.stdout)
        self.assertEqual(len(self.hints(lint(self.dir))), 2)  # reported again until the user fixes the doc

    def test_default_today_is_used_without_flag(self):
        self.set_verified("2000-01-01")
        r = lint(self.dir, today=None)
        self.assert_pass(r)
        self.assertEqual(len(self.hints(r)), 1, r.stdout)


class SkillTests(Base):
    SKILL = ROOT / "skills" / "verify-notes" / "SKILL.md"

    def body(self):
        text = self.SKILL.read_text()
        m = re.match(r"---\n(.*?)\n---\n(.*)\Z", text, re.S)
        self.assertTrue(m, "no frontmatter")
        return m.group(1), m.group(2).strip("\n")

    def test_skill_shape(self):
        front, body = self.body()
        self.assertNotIn("disable-model-invocation: true", front)
        self.assertRegex(front, r"(?m)^name: verify-notes$")
        self.assertRegex(front, r"(?m)^description: .+")
        self.assertLessEqual(len(body.splitlines()), 35)
        # no DIR argument: lint finds .gostack/verify from any folder of the project
        self.assertRegex(body, r'python3 "\$\{CLAUDE_PLUGIN_ROOT\}/scripts/verify_notes\.py" lint(?![ \w./-])')

    def test_log_row_command_keeps_arrows_out_of_the_shell(self):
        # run the command of skill step 3 with a value that holds "->": it must append one valid row
        _front, body = self.body()
        m = re.search(r"printf '%s\\t%s\\t%s\\t%s\\n'[^`]*?>> [^\s`]+", body)
        self.assertTrue(m, "no printf command in the skill")
        cmd = m.group(0).replace(".gostack/verify/log.tsv", "log.tsv")
        for ph, val in (("<date>", "2026-12-02"), ("<topic>", "phone"), ("<old -> new>", "OLD1 -> NEW1"),
                        ("<evidence>", "adb -s NEW1 get-state -> device")):
            self.assertIn(ph, cmd)
            cmd = cmd.replace(ph, val)
        before = sorted(os.listdir(self.dir))
        subprocess.run(["sh", "-c", cmd], cwd=self.dir, check=True)
        self.assertEqual(sorted(os.listdir(self.dir)), before)  # no file named "device" or "new"
        self.assertTrue(self.read("log.tsv").endswith("2026-12-02\tphone\tOLD1 -> NEW1\tadb -s NEW1 get-state -> device\n"))
        self.assert_pass(lint(self.dir))

    def test_go_skill_adds_the_index_only_for_steps_that_run_checks(self):
        text = (ROOT / "skills" / "go" / "SKILL.md").read_text()
        para = next(x for x in text.split("\n\n") if ".gostack/verify/index.md" in x)
        self.assertLess(para.index("runs checks"), para.index(".gostack/verify/index.md"))
        self.assertIn("`Read:`", para)
        self.assertIn("gostack:verify-notes", text)

    def test_templates_pass_the_lint(self):
        _front, body = self.body()
        blocks = re.findall(r"```[^\n]*\n(.*?)```", body, re.S)
        index = [b for b in blocks if b.startswith("# Verify notes\n")]
        topic = [b for b in blocks if "\n## Doctor\n" in b]
        self.assertEqual((len(index), len(topic)), (1, 1), "need one index and one topic template")
        shutil.rmtree(self.dir)
        self.dir.mkdir(parents=True)
        (self.dir / "index.md").write_text(index[0])
        (self.dir / "phone.md").write_text(topic[0])
        (self.dir / "log.tsv").write_text(LOG_HEAD)
        (self.proj / "CLAUDE.md").write_text("")
        (self.proj / "docs").mkdir(exist_ok=True)
        (self.proj / "docs" / "OPS.md").write_text("")
        r = lint(self.dir)
        self.assert_pass(r)


if __name__ == "__main__":
    unittest.main()
