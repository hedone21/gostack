import ast
import io
import re
import subprocess
import tempfile
import tokenize
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXCLUDE: tuple[str, ...] = (".gostack/", "tests/fixtures/", "tests/go-bypass/fixtures/notes/",
                            "tests/go-bypass/fixtures/scores/")
DIRECTIVE = re.compile(r"#\s*(noqa|type:|pragma:|pylint:|fmt:)")


def python_comments(text):
    try:
        docs = [(node.body[0].lineno, "docstring") for node in ast.walk(ast.parse(text))
                if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
                and ast.get_docstring(node, clean=False) is not None
                and not (isinstance(node, ast.Module) and "__doc__" in text)]
        hashes = [(t.start[0], "comment") for t in tokenize.generate_tokens(io.StringIO(text).readline)
                  if t.type == tokenize.COMMENT and not DIRECTIVE.match(t.string)
                  and not (t.start == (1, 0) and t.string.startswith("#!"))]
    except (SyntaxError, ValueError, tokenize.TokenError):
        return [(0, "unparsable")]
    return sorted(docs + hashes)


def shell_comments(text):
    found, end = [], None
    for number, line in enumerate(text.split("\n"), 1):
        if end:
            end = None if line.strip() == end else end
        elif re.match(r"\s*#", line):
            if not (number == 1 and line.startswith("#!")):
                found.append((number, "comment"))
        else:
            heredoc = re.search(r"(?<!<)<<(?!<)-?\s*['\"]?(\w+)", line)
            end = heredoc.group(1) if heredoc else None
    return found + [(0, "unparsable")] if end else found


def comments(path: str, text: str) -> list[tuple[int, str]]:
    first = text.split("\n", 1)[0]
    if path.endswith(".py") or re.match(r"#!.*python", first):
        return python_comments(text)
    if path.endswith(".sh") or re.match(r"#!.*\b(ba)?sh\b", first):
        return shell_comments(text)
    if path.endswith((".md", ".html")):
        return [(number, "html-comment") for number, line in enumerate(text.split("\n"), 1) if "<!--" in line]
    return []


def scan(root: Path) -> list[str]:
    listed = subprocess.run(["git", "-C", str(root), "ls-files", "-z"], capture_output=True, check=True).stdout
    found = []
    for path in listed.decode(errors="surrogateescape").split("\0"):
        if path and not path.startswith(EXCLUDE) and (root / path).is_file():
            text = (root / path).read_bytes().decode(errors="surrogateescape")
            found += [f"{path}:{line}: {kind}" for line, kind in comments(path, text)]
    return found


class TestRepo(unittest.TestCase):
    def test_no_comments(self):
        found = scan(ROOT)
        self.assertEqual(found, [], "\n" + "\n".join(found) +
                         "\nPut intent in the commit message, or in a test, lint, or error message.")


class TestCases(unittest.TestCase):
    def check(self, path, text, expected):
        with self.subTest(path=path, text=text):
            self.assertEqual(comments(path, text), expected)

    def test_hash_in_a_string_is_data(self):
        self.check("a.py", 'x = "# no"\n', [])
        self.check("a.py", 'y = f"{a}#b"\n', [])

    def test_trailing_comment(self):
        self.check("a.py", "x = 1  # c\n", [(1, "comment")])

    def test_shebang_only_on_line_1(self):
        self.check("a.py", "#!/usr/bin/env python3\nx = 1\n", [])
        self.check("a.py", "x = 1\n#!/usr/bin/env python3\n", [(2, "comment")])

    def test_directive_is_not_a_comment(self):
        self.check("a.py", "import os  # noqa: F401\n", [])
        self.check("a.py", "x = 1  # see noqa: below\n", [(1, "comment")])

    def test_docstrings(self):
        self.check("a.py", '"""doc"""\nx=1\n', [(1, "docstring")])
        self.check("a.py", '"""doc"""\nap(description=__doc__)\n', [])
        self.check("a.py", '"""doc"""\nap(description=__doc__)\nclass C:\n    """c"""\n', [(4, "docstring")])
        self.check("a.py", 'def f():\n    """d"""\n\n\nasync def g():\n    """e"""\n',
                   [(2, "docstring"), (6, "docstring")])

    def test_shell(self):
        self.check("a.sh", "cat <<'E'\n# data\nE\n# real\n", [(4, "comment")])
        self.check("a.sh", "cat <<-E\n\t# data\n\tE\n  # real\n", [(4, "comment")])
        self.check("a.sh", "echo $# ${#a[@]}\n", [])
        self.check("a.sh", "#!/bin/sh\n#!/bin/sh\n", [(2, "comment")])

    def test_shell_herestring_does_not_hide_the_rest(self):
        self.check("a.sh", 'read x <<<word\n# real\n', [(2, "comment")])

    def test_shell_heredoc_without_end_is_not_a_pass(self):
        self.check("a.sh", "echo $((1<<n))\n# real\n", [(0, "unparsable")])

    def test_markdown_and_html(self):
        self.check("a.md", "<!-- x -->\n", [(1, "html-comment")])
        self.check("a.html", "<p></p>\n<p></p> <!-- x -->\n", [(2, "html-comment")])
        self.check("a.md", "# Heading\n", [])

    def test_unparsable_python_is_a_finding(self):
        self.check("a.py", "def f(:\n", [(0, "unparsable")])
        self.check("a.py", "x = 1\n  y = 2\n z = 3\n", [(0, "unparsable")])
        self.check("a.py", "x = '\udcff'\n", [(0, "unparsable")])

    def test_type_comes_from_the_shebang(self):
        self.check("fake-agy", "#!/usr/bin/env bash\n# x\n", [(2, "comment")])
        self.check("tool", "#!/usr/bin/env python3\nx = 1  # c\n", [(2, "comment")])
        self.check("data.txt", "# x\n<!-- y -->\n", [])


class TestScan(unittest.TestCase):
    def test_tracked_files_outside_exclude(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for rel in ("tests/fixtures/a.py", "src/b.py", "src/new\u00e9.py", "src/gone.py", "src/untracked.py"):
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_text("x = 1  # c\n")
            (root / "src/blob").write_bytes(b"\xff\x00# x\n")
            subprocess.run(["git", "init", "-q", d], check=True)
            subprocess.run(["git", "-C", d, "add", "tests", "src/b.py", "src/new\u00e9.py", "src/gone.py",
                            "src/blob"], check=True)
            (root / "src/gone.py").unlink()
            self.assertEqual(scan(root), ["src/b.py:1: comment", "src/new\u00e9.py:1: comment"])


if __name__ == "__main__":
    unittest.main()
