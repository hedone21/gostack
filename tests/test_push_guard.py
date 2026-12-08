"""The PreToolUse hook that asks the user before a Bash command whose text names a `git push`.

Rule: split the text at ; & | and newlines; ask if one part holds the word `git` and, later, the word `push`.
The command text is only fed to the hook as data. Nothing here runs a push.
"""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "push_guard.py"
ASK = {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "ask",
                              "permissionDecisionReason": "gostack: push only when the user asks"}}

# Pushes: these must ask.
ASK_ROWS = [
    "git push",
    "git push origin main",
    "git push --dry-run",
    "git -C /repo push",
    "cd x && git push",
    "GIT_DIR=x git push",
    'sh -c "git push"',
    "bash -lc 'git push -f'",
    'git push "x',  # unbalanced quotes
    "git push 'x",
    # separators, grouping, keywords
    "git add -A; git commit -m x; git push",
    "git commit -m x\ngit push",
    "git fetch || git push",
    "true & git push",
    "git status | git push",
    "(git push)",
    "(cd x; git push)",
    "{ git push; }",
    "if true; then git push; fi",
    "for r in a b; do git push $r; done",
    "while ! git push; do sleep 1; done",
    "case $x in a) git push;; esac",
    "f() { git push; }; f",
    "function f { git push; }; f",
    "! git push",
    "time git push",
    "repeat 3 git push",
    "git push&",
    "git push>log 2>&1",
    ">log git push",
    "git 2>/dev/null push",
    "git push # done",
    "echo hi # it's fine\ngit push",
    # quoting, escapes, case
    "git 'push'",
    "git pu\\\nsh",
    "git \\\n  push",
    "\\git push",
    '"/usr/bin/git" push',
    "=git push",
    "$'git' push",
    '"$GIT" push',
    "GIT push",
    # git options
    "git --git-dir=/r/.git --work-tree /r push",
    "git --git-dir /r/.git push",
    "git -c user.name=x push",
    "git --no-pager -P push",
    "git --namespace n push",
    "git -c alias.p='!git push' p",
    "git -c core.sshCommand='ssh -i k' push",
    'CMD="git push"; git -c alias.x="!$CMD" x',
    # other push commands of git
    "git send-pack origin main",
    "git subtree push --prefix=a origin b",
    "git lfs push origin main",
    "git-lfs push origin main",
    "/usr/lib/git-core/git-push origin",
    "git submodule foreach git push",
    "git submodule foreach 'git push origin HEAD'",
    "git submodule foreach --recursive git push origin HEAD:main",
    "git submodule foreach --quiet git push origin HEAD",
    "git submodule foreach -q git push",
    "git submodule foreach --quiet --recursive git push",
    "git submodule --quiet foreach --recursive git push",
    "git submodule foreach --recursive env X=1 git push",
    "git submodule foreach --quiet timeout 30 git push",
    "git submodule foreach X=1 git push",
    "git submodule foreach --recursive 'git -C .' push",
    "git submodule foreach --recursive $GIT push",
    'CMD="git push"; git submodule foreach --recursive "$CMD"',
    "git submodule foreach find . -exec git push \\;",
    "git bisect run env X=1 git push",
    "git bisect run timeout 30 git push",
    "git rebase -x 'git push' main",
    "git rebase --exec='git push' main",
    "git rebase -ix'git push' main",
    "git rebase --exe='git push' main",
    'CMD="git push"; git rebase -x "$CMD" main',
    'CMD="git push origin HEAD:main"; git rebase --exec="$CMD" HEAD~1',
    'CMD="git push origin HEAD:main"; git rebase -x"$CMD" HEAD~1',
    'CMD="git push origin HEAD:main"; git rebase --exec "$CMD" HEAD~1',
    "git difftool -y -x 'git push #' HEAD~1",
    "git difftool -y --extcmd='git push #' HEAD~1",
    "git difftool -yx'git push #' HEAD~1",
    'CMD="git push -f origin HEAD:main #"; git difftool -y --extcmd="$CMD" HEAD~1',
    "git for-each-repo --config=repos.list push",
    "git for-each-repo --config repos.list push origin main",
    "git for-each-repo --config=repos.list -- push",
    "git for-each-repo --keep-going --config=repos.list -c a.b=c push",
    # wrappers
    "env GIT_SSH_COMMAND='ssh -i k' git push",
    "env -u X git push",
    "env -S 'git push'",
    "env --split-string='git push'",
    "env -S'git push'",
    "env -iS 'git push'",
    "W=env; $W git push origin HEAD:main",
    "command git push",
    "exec git push",
    "nohup git push &",
    "timeout 30 git push",
    "nice -n 5 git push",
    "sudo -u bob git push",
    "stdbuf -oL git push",
    "setsid git push",
    "noglob git push",
    "echo origin | xargs git push",
    "find . -name .git -execdir git push \\;",
    "find . -exec env X=1 git push \\;",
    "find . -execdir timeout 30 git push \\;",
    "fd -t d -x sudo git push",
    "ssh host git push",
    "ssh host 'cd r && git push'",
    "su bob -c 'git push'",
    "flock /tmp/l -c 'git push'",
    "watch -n 5 'git push'",
    "trap 'git push' EXIT",
    "caffeinate git push",
    "torsocks git push",
    "proxychains4 git push",
    "firejail git push",
    "systemd-inhibit git push",
    "script -q -c 'git push' /dev/null",
    "uv run git push",
    "poetry run git push",
    "nix develop -c git push",
    "direnv exec . git push",
    "dotenv -- git push",
    "op run -- git push",
    "ssh-agent git push",
    "aws-vault exec me -- git push",
    "with-env git push",
    "tsp git push",
    "nq git push",
    # shells and eval
    "/bin/bash -c 'cd r; git push'",
    "zsh -c 'git push'",
    "bash -o pipefail -c 'git push'",
    "$BASH -o pipefail -c 'git push origin HEAD:main'",
    "$BASH -e -c 'git push'",
    "$SHELL -c 'git push'",
    '"$SHELL" -lc \'git push\'',
    "bash -c $'git push'",
    "bash -c \"bash -c 'git push'\"",
    "eval git push",
    "eval 'git push'",
    "eval -- git push",
    "eval -- 'git push'",
    "bash <<EOF\ngit push\nEOF",
    "bash -s <<'EOF'\nset -e\ngit push\nEOF",
    "ssh host <<'EOF'\ngit push\nEOF",
    "bash <<< 'git push'",
    "echo git push | sh",
    "echo git push |\nsh",
    "echo git push | (sh)",
    "cat <<'EOF' | bash\ngit push\nEOF",
    "bash <(echo git push)",
    "python3 -c \"import subprocess; subprocess.run(['git', 'push'])\"",
    # a command in a variable
    'CMD="git push"; bash -c "$CMD"',
    'CMD="git push"; eval "$CMD"',
    'CMD="git push"; $CMD origin main',
    'CMD="git push"; $CMD -q',
    'PUSH="git push -q"; $PUSH origin HEAD',
    'c="git push"; $c',
    "alias gp='git push'\ngp",
    # substitutions
    "echo $(git push)",
    'echo "$(git push)"',
    "echo `git push`",
    'echo "`git push`"',
    "x=$(git push 2>&1)",
    "cat <(git push)",
    "echo ${X:-$(git push)}",
    "echo $((1 + $(git push)))",
    "cat <<EOF\n$(git push)\nEOF",
    'echo "$(if true; then case x in x) git push;; esac; fi)"',
    "git $(echo push)",
    "$(which git) push",
    "$GIT -C . push",
    "$GIT -c a.b=c push",
]

# Ordinary work: these must not ask.
SILENT = [
    "",
    "git status",
    "git -C /repo log --oneline -3",
    "git log --grep=push",
    "git stash push -m wip",
    "git stash  push -m x",
    "git config push.default simple",
    "git log --oneline; git config --get push.default",
    "git remote get-url --push origin",
    "git grep -n 'v.push('",
    "echo $((1<<2))",
    "((i = 1 << 2)); echo $i",
    "x=${y#*/}; echo ${#x} $# \"${a[@]}\"",
    "[[ $a =~ ^(push|pull)$ ]] && echo y",
    "docker push image",
    "docker push img && git status",
    "bash -c 'git status'",
    "bash tests/check.sh",
    "git status && bash harness/push.sh",
    "GIT_DIR=x ./push.sh",
    "cd repo.git && ls push",
    "curl -s u | sh",
    "git -C \"$repo\" status",
    "git -C $(pwd) status",
    "git log $range",
    "docker push registry/git:latest",  # push before git
    "ls repo.git push",  # `.git` is not the word git
    "find . -name '*.py' -exec grep -l push {} +",
    "timeout 60 python3 -m unittest",
    "bash <<'EOF'\ngit stash push\nEOF",
    'bash -c "cd $d && git log --grep=push"',
    'bash "$d/run.sh" && git log --grep=push',
    "flock /tmp/l env A=1 python3 x.py --prompt \"It's a test\"",
    'env MSG="don\'t" make',
    "$EDITOR; git log --grep=pull",
    "git commit -m \"$(cat <<'EOF'\nfix: hook\n\nPush later.\nEOF\n)\"",
    "git submodule foreach --recursive git status",
    "git submodule foreach --quiet 'git log --grep=push'",
    "git submodule foreach --recursive git stash push",
    "git submodule foreach -q env X=1 make push-docs",
    "git rebase -x 'make test' push-branch",
    "git difftool -y -x meld HEAD~1 -- push.c",
    "git for-each-repo --config=maintenance.repo fetch",
    "find . -exec env X=1 grep -l push {} +",
    "eval -- git status",
    "$GIT -C . status",
    "$GIT -c a.b=c log --grep=push",
    "env -i A=1 make",
    r"""bash -c 'echo "$($p -I -c "import nltk; print(\\"ok\\")")"' """,
    # unreadable text with no push word
    "echo 'abc",
    "echo $(git status",
    "echo `date",
    "cat <<EOF\nno end",
]

# Data that names git and, later, push in one part: no push runs, but the hook asks (README says so).
EXTRA = [
    'git commit -m "push the fix"',
    "echo git push",
    "git help push",
    "git commit -am 'say: git push; then stop'",
    'git commit -m "run `date` before the push"',
    "git commit -m \"$(cat <<'EOF'\ndocs: ask before git push\n\ngit push now asks. It's a hook.\nEOF\n)\"",
    "cat > notes.md <<'EOF'\ngit push\nIt's done (see `x`).\nEOF\ngit add notes.md",
    "cat <<-EOF > a\n\tgit push\n\tEOF\nls",
    'grep -rn "git push" . | head',
    "rg 'git push' agents",
    "echo 'git push' > a.txt",
    "# git push\nls",
    "ls # git push",
    "python3 - <<'EOF'\nprint('git push')\nEOF",
    "git submodule add -q ../push.git push",
    "git bisect run env X=1 cargo test push",
]

# Pushes that the text rule does not see: these stay silent, so README cannot claim more (README lists them).
NOT_SEEN = [
    # a push word that the shell builds
    'git "pu"sh',
    "gi\\t pu\\sh",
    "git pus{h,}",
    "git -c alias.p=push p",
    # git and push in different parts, or push only in a variable
    "echo push | xargs git",
    "g=git; $g push",
    "c=push; git $c",
    "git $CMD",
    'bash -c "git $CMD"',
    'eval "git $x"',
    "git -C 'a; b' push",
    # a push inside a file, an alias from config, another program
    "./deploy.sh",
    "make publish",
    "git pp",
    "gh pr create",
    "gh repo create x --source . --push",
]


def run(stdin, command=None, env=None):
    args = command or [sys.executable, "-I", str(SCRIPT)]
    return subprocess.run(args, input=stdin, capture_output=True, text=True, timeout=30, env=env)


def hook_input(command, tool="Bash"):
    return json.dumps({"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": {"command": command}})


def bash_entries():
    hooks = json.loads((ROOT / "hooks" / "hooks.json").read_text())["hooks"]
    found = [e for e in hooks.get("PreToolUse", []) if e.get("matcher") == "Bash"]
    return found


def shell(command, root=ROOT, path=None):
    env = dict(os.environ, CLAUDE_PLUGIN_ROOT=str(root))
    if path is not None:
        env["PATH"] = path
    return run(hook_input(command), ["/bin/sh", "-c", bash_entries()[0]["hooks"][0]["command"]], env)


class Case(unittest.TestCase):
    def assert_ask(self, proc, label=""):
        self.assertEqual(proc.returncode, 0, f"{label!r}: {proc.stderr}")
        self.assertEqual(json.loads(proc.stdout or "null"), ASK, f"must ask: {label!r}")

    def assert_silent(self, proc, label=""):
        self.assertEqual((proc.returncode, proc.stdout), (0, ""), f"must not ask: {label!r} {proc.stderr}")


class TestRows(Case):
    def check(self, rows, assert_):
        for command in rows:
            with self.subTest(command=command):
                assert_(run(hook_input(command)), command)

    def test_pushes_ask(self):
        self.check(ASK_ROWS, self.assert_ask)

    def test_ordinary_work_is_silent(self):
        self.check(SILENT, self.assert_silent)

    def test_data_that_names_a_push_asks(self):
        self.check(EXTRA, self.assert_ask)

    def test_documented_limits_stay_silent(self):
        self.check(NOT_SEEN, self.assert_silent)


class TestHookErrors(Case):
    def test_bad_input_asks(self):
        for raw in ["", "not json", "{", "[]", "null", '"git push"', "{}",
                    '{"tool_name": "Bash"}', '{"tool_name": "Bash", "tool_input": null}',
                    '{"tool_name": "Bash", "tool_input": {}}', '{"tool_name": "Bash", "tool_input": "git push"}',
                    '{"tool_name": "Bash", "tool_input": {"command": 7}}',
                    '{"tool_name": "Bash", "tool_input": {"command": null}}']:
            with self.subTest(raw=raw):
                self.assert_ask(run(raw), raw)

    def test_bytes_that_are_not_utf8_ask(self):
        proc = subprocess.run([sys.executable, "-I", str(SCRIPT)], input=b"\xff\xfe", capture_output=True, timeout=30)
        self.assertEqual((proc.returncode, json.loads(proc.stdout)), (0, ASK))

    def test_other_tool_is_silent(self):
        self.assert_silent(run(hook_input("git push", tool="Write")))

    def test_any_exception_asks(self):
        # Break the rule from outside: every error, also one that is not an Exception, must end in ask.
        for error in ["ValueError", "RecursionError", "MemoryError", "KeyboardInterrupt", "SystemExit"]:
            code = ("import runpy, sys\n"
                    f"g = runpy.run_path({str(SCRIPT)!r})\n"
                    "def boom(*a, **k):\n"
                    f"    raise {error}\n"
                    "g['main'].__globals__['pushes'] = boom\n"
                    "sys.exit(g['main']())\n")
            with self.subTest(error=error):
                self.assert_ask(run(hook_input("ls"), [sys.executable, "-I", "-c", code]), error)

    def test_long_input_is_fast(self):
        # 16 MB of text through the real hook command: the regex time stays linear, far under the 10 s timeout.
        for command, assert_ in [("git " * 4_000_000, self.assert_silent),
                                 ("git x " * 2_700_000 + "; git push", self.assert_ask),
                                 ("git;" * 4_000_000, self.assert_silent)]:
            with self.subTest(command=command[:12]):
                start = time.monotonic()
                assert_(shell(command), command[:12])
                self.assertLess(time.monotonic() - start, 3)

    def test_command_text_is_never_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            mark = Path(tmp) / "mark"
            for command in [f"echo $(touch {mark})", f"bash -c 'touch {mark}'", f"eval touch {mark}",
                            f"`touch {mark}`", f"git status `touch {mark}`", f"touch {mark}"]:
                run(hook_input(command))
            self.assertFalse(mark.exists())


class TestRegistration(Case):
    def test_one_entry_for_bash(self):
        found = bash_entries()
        self.assertEqual(len(found), 1, "one PreToolUse entry for Bash")
        self.assertEqual(len(found[0]["hooks"]), 1)
        self.assertGreaterEqual(found[0]["hooks"][0]["timeout"], 10)

    def test_the_hook_command_works(self):
        self.assert_ask(shell("git push"))
        self.assert_silent(shell("git status"))

    def test_a_hook_that_cannot_run_asks(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assert_ask(shell("ls", root=Path(tmp)), "no script")
            self.assert_ask(shell("ls", path=tmp), "no python3")
            broken = Path(tmp) / "scripts"
            broken.mkdir()
            (broken / "push_guard.py").write_text("def (:\n")
            self.assert_ask(shell("ls", root=Path(tmp)), "syntax error")


if __name__ == "__main__":
    unittest.main()
