#!/usr/bin/env python3
"""PreToolUse hook on Bash: ask the user before a command that does a `git push`.

Reads the hook JSON on stdin. Prints an `ask` decision, or nothing. The command text is parsed, never run.
Every error means `ask`. It reads shell text only: a push inside a script file, a git alias from a
config file, or another program (python, make) is not seen.
"""
import json
import re
import signal
import sys

ASK = {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "ask",
                              "permissionDecisionReason": "gostack: push only when the user asks"}}
LIMIT_SECONDS = 5  # below the hook timeout in hooks.json: a timed-out hook lets the command run
MAX_DEPTH = 20
EXPANSION = "$_"  # stands for a part that the shell fills in; reads as an expansion if parsed again

SHELLS = {"sh", "bash", "zsh", "dash", "ksh", "ash", "fish"}
KEYWORDS = {"if", "then", "elif", "else", "fi", "do", "done", "while", "until", "!", "{", "}", "coproc"}
# Programs that run one of their arguments as a command.
WRAPPERS = {"env", "command", "builtin", "exec", "nohup", "nice", "ionice", "setsid", "stdbuf", "timeout", "time",
            "sudo", "doas", "xargs", "flock", "chronic", "unbuffer", "noglob", "nocorrect", "chrt", "taskset",
            "unshare", "systemd-run", "strace", "parallel", "watch", "ssh", "su", "runuser", "trap", "repeat"}
TEXT_RUNNERS = {"parallel", "watch", "ssh", "su", "runuser", "trap"}  # a quoted argument is shell text
TEXT_OPTIONS = {"env": ("-S", "--split-string"), "flock": ("-c", "--command")}  # only the value of these is shell text
STDIN_RUNNERS = {"ssh", "su", "sudo"}  # a here-document can be shell text
INNER_AFTER = {"submodule": "foreach", "bisect": "run"}  # git subcommand -> the word before the inner command
GIT_VALUE_OPTIONS = {"-C", "--git-dir", "--work-tree", "--namespace", "--super-prefix", "--attr-source"}
ASSIGNMENT = re.compile(r"[A-Za-z_]\w*(\[[^]]*\])?\+?=")
NAME = re.compile(r"[A-Za-z_]\w*|[0-9@*#?$!-]")
ANSI = re.compile(r"\\(x[0-9a-fA-F]{1,2}|[0-7]{1,3}|.)", re.S)


class Word:
    def __init__(self, text, expands):
        self.text = text
        self.expands = expands  # the shell changes it before the program sees it


class Command:
    def __init__(self, piped=False):
        self.words = []
        self.stdin_text = []  # here-documents and here-strings
        self.piped = piped  # stdin comes from a pipe or a file


class Parser:
    """Split shell text into simple commands, also those inside substitutions. Raises on text it cannot close."""

    def __init__(self, text, depth):
        if depth > MAX_DEPTH:
            raise ValueError("nested too deep")
        self.s, self.pos, self.depth = text, 0, depth
        self.commands = []
        self.heredocs = []  # (delimiter, strip_tabs, quoted, command), body not read yet

    def peek(self, text):
        return self.s.startswith(text, self.pos)

    def parse(self):
        self.script(None)
        if self.heredocs:
            raise ValueError("here-document without a body")
        return self.commands

    def script(self, end, piped=False):
        command, chars, state = Command(piped), [], {"word": False, "expands": False, "quoted": False, "next": None}
        cases = 0

        def add(text, expands=False, quoted=False):
            chars.append(text)
            state["word"] = True
            state["expands"] |= expands
            state["quoted"] |= quoted

        def end_word():
            nonlocal cases
            if not state["word"]:
                return
            text = "".join(chars)
            kind = state["next"]
            if kind == "<<" or kind == "<<-":
                self.heredocs.append((text, kind == "<<-", state["quoted"], command))
            elif kind == "<<<":
                command.stdin_text.append(text)
            elif kind is None:
                if text in ("case", "esac") and all(w.text in KEYWORDS for w in command.words):
                    cases += 1 if text == "case" else -1
                command.words.append(Word(text, state["expands"] and text not in ("[", "[[", "{", "}")))
            chars.clear()
            state.update(word=False, expands=False, quoted=False, next=None)

        def end_command(piped=False):
            nonlocal command
            end_word()
            if command.words or command.stdin_text or any(h[3] is command for h in self.heredocs):
                self.commands.append(command)
            command = Command(piped)

        s = self.s
        while self.pos < len(s):
            c = s[self.pos]
            if self.peek("\\\n"):
                self.pos += 2
            elif c == "\\":
                add(s[self.pos + 1:self.pos + 2], quoted=True)
                self.pos += 2
            elif c in " \t\r":
                end_word()
                self.pos += 1
            elif c == "\n":
                end_command(piped=command.piped and not command.words and not state["word"])  # `a |` newline `b`
                self.pos += 1
                self.read_heredocs(end)
            elif c == "#" and not state["word"]:
                newline = s.find("\n", self.pos)
                self.pos = len(s) if newline < 0 else newline
            elif c == "'":
                add(self.single_quoted(), quoted=True)
            elif c == '"':
                self.pos += 1
                add(*self.double_quoted(), quoted=True)
            elif c == "$":
                add(*self.dollar(in_quotes=False))
            elif c == "`":
                add(self.backticks(), expands=True)
            elif c in "<>" and s[self.pos + 1:self.pos + 2] == "(":
                self.pos += 2
                self.script(")")
                add(EXPANSION, expands=True)
            elif c in "<>" or self.peek("&>"):
                if state["word"] and "".join(chars).isdigit():
                    chars.clear()
                    state.update(word=False, expands=False, quoted=False)
                end_word()
                for op in ("<<<", "<<-", "<<", "&>>", "&>", ">>", ">&", ">|", "<&", "<>", ">", "<"):
                    if self.peek(op):
                        break
                self.pos += len(op)
                if op in ("<", "<&", "<>"):
                    command.piped = True
                state["next"] = op
            elif c == "(" and not state["word"] and self.peek("((") and self.arithmetic(2):
                pass
            elif c == "(":
                inherited = command.piped
                end_command()
                self.pos += 1
                self.script(")", inherited)
            elif c == ")":
                piped = command.piped
                end_command()
                self.pos += 1
                if end == ")" and cases <= 0:
                    return
                command.piped = piped
            elif c in ";&|":
                pipe = c == "|" and not self.peek("||")
                end_command(piped=pipe)
                self.pos += 2 if s[self.pos + 1:self.pos + 2] in ("|", "&", ";") else 1
            else:
                add(c, expands=c in "*?[{")
                self.pos += 1
        if end is not None:
            raise ValueError("not closed: (")
        end_command()

    def read_heredocs(self, end):
        pending, self.heredocs = self.heredocs, []
        for delimiter, strip_tabs, quoted, command in pending:
            lines = []
            while True:
                if self.pos >= len(self.s):
                    raise ValueError("here-document is not closed")
                newline = self.s.find("\n", self.pos)
                stop = len(self.s) if newline < 0 else newline
                line = self.s[self.pos:stop]
                bare = line.lstrip("\t") if strip_tabs else line
                if bare == delimiter:
                    self.pos = stop + 1
                    break
                if end == ")" and bare.startswith(delimiter + ")"):
                    self.pos += len(line) - len(bare) + len(delimiter)
                    break
                lines.append(bare)
                self.pos = stop + 1
            body = "\n".join(lines)
            command.stdin_text.append(body)
            if not quoted:  # the shell runs substitutions in the body
                inner = Parser(body, self.depth + 1)
                inner.double_quoted(closed_by=None)
                self.commands += inner.commands

    def single_quoted(self):
        end = self.s.find("'", self.pos + 1)
        if end < 0:
            raise ValueError("not closed: '")
        text = self.s[self.pos + 1:end]
        self.pos = end + 1
        return text

    def double_quoted(self, closed_by='"'):
        chars, expands = [], False
        while self.pos < len(self.s):
            c = self.s[self.pos]
            if c == closed_by:
                self.pos += 1
                return "".join(chars), expands
            if c == "\\" and self.s[self.pos + 1:self.pos + 2] in ("$", "`", '"', "\\", "\n"):
                chars.append(self.s[self.pos + 1].strip("\n"))
                self.pos += 2
            elif c == "$":
                text, dynamic = self.dollar(in_quotes=True)
                chars.append(text)
                expands |= dynamic
            elif c == "`":
                chars.append(self.backticks())
                expands = True
            else:
                chars.append(c)
                self.pos += 1
        if closed_by is not None:
            raise ValueError("not closed: \"")
        return "".join(chars), expands

    def dollar(self, in_quotes):
        """Read what starts at `$`. Returns (text for the word, expands)."""
        if self.peek("$((") and self.arithmetic(3):
            return EXPANSION, True
        if self.peek("$("):
            self.pos += 2
            self.script(")")
            return EXPANSION, True
        if self.peek("${"):
            self.pos += 2
            self.braces(in_quotes)
            return EXPANSION, True
        if not in_quotes and self.peek("$'"):
            return self.ansi_quoted(), False
        if not in_quotes and self.peek('$"'):
            self.pos += 2
            return self.double_quoted()
        match = NAME.match(self.s, self.pos + 1)
        if match:
            self.pos = match.end()
            return EXPANSION, True
        self.pos += 1
        return "$", False

    def ansi_quoted(self):
        start = i = self.pos + 2
        while i < len(self.s) and self.s[i] != "'":
            i += 2 if self.s[i] == "\\" else 1
        if i >= len(self.s):
            raise ValueError("not closed: $'")
        self.pos = i + 1

        def decode(match):
            code = match.group(1)
            if code[0] == "x" and len(code) > 1:
                return chr(int(code[1:], 16))
            if code[0] in "01234567":
                return chr(int(code, 8))
            return {"n": "\n", "t": "\t", "r": "\r"}.get(code, code)

        return ANSI.sub(decode, self.s[start:i])

    def braces(self, in_quotes):
        """Skip `${...}`, but read the substitutions inside."""
        while self.pos < len(self.s):
            c = self.s[self.pos]
            if c == "}":
                self.pos += 1
                return
            self.skip_one(c, in_quotes)
        raise ValueError("not closed: ${")

    def skip_one(self, c, in_quotes):
        if c == "\\":
            self.pos += 2
        elif c == "'" and not in_quotes:
            self.single_quoted()
        elif c == '"':
            self.pos += 1
            self.double_quoted()
        elif c == "$":
            self.dollar(in_quotes)
        elif c == "`":
            self.backticks()
        else:
            self.pos += 1

    def arithmetic(self, opening):
        """Skip `((...))`. Returns False, with nothing consumed, if the parentheses close in another way."""
        start, found, depth = self.pos, len(self.commands), 0
        self.pos += opening
        while self.pos < len(self.s):
            c = self.s[self.pos]
            if c == ")" and depth == 0:
                if self.peek("))"):
                    self.pos += 2
                    return True
                break
            depth += (c == "(") - (c == ")")
            self.skip_one(c, in_quotes=False)
        self.pos = start
        del self.commands[found:]
        return False

    def backticks(self):
        chars, i = [], self.pos + 1
        while i < len(self.s) and self.s[i] != "`":
            if self.s[i] == "\\" and self.s[i + 1:i + 2] in ("`", "\\", "$"):
                i += 1
            chars.append(self.s[i])
            i += 1
        if i >= len(self.s):
            raise ValueError("not closed: `")
        self.pos = i + 1
        self.commands += Parser("".join(chars), self.depth + 1).parse()
        return EXPANSION


def pushes(text, depth=0):
    """True if the shell text does a push, or hides what it runs where a push is named."""
    names_push = "push" in text
    return any(command_pushes(c, names_push, depth) for c in Parser(text, depth).parse())


def program(word):
    text = word.text[1:] if len(word.text) > 1 and word.text.startswith("=") else word.text  # zsh `=git`
    return text.rsplit("/", 1)[-1]


def command_pushes(command, names_push, depth):
    words = command.words
    start = 0
    while start < len(words):
        if words[start].text == "function":
            start += 2
        elif words[start].text in KEYWORDS or ASSIGNMENT.match(words[start].text):
            start += 1
        else:
            break
    if start >= len(words):
        return False
    first = program(words[start])

    def runs(i, runner=None):
        return runs_push(command, i, runner, names_push, depth)

    if first not in WRAPPERS:
        return runs(start)
    # The wrapper's own options are unknown here, so each later word can be the command.
    if any(runs(i, first) for i in range(start + 1, len(words))):
        return True
    if any(pushes(text, depth + 1) for text in shell_texts(first, words[start + 1:])):
        return True
    return first in STDIN_RUNNERS and any(pushes(t, depth + 1) for t in command.stdin_text)


def tail_pushes(command, i, names_push, depth):
    """True if the words from i on, a command inside a command, push."""
    inner = Command(command.piped)
    inner.words, inner.stdin_text = command.words[i:], command.stdin_text
    return command_pushes(inner, names_push, depth)


def shell_texts(runner, words):
    """The arguments that the runner hands to a shell."""
    if runner in TEXT_RUNNERS:
        return [w.text for w in words if any(map(str.isspace, w.text))]
    texts = []
    for option in TEXT_OPTIONS.get(runner, ()):
        for i, word in enumerate(words):
            text = re.sub(r"^-[i0v]+S", "-S", word.text) if runner == "env" else word.text  # `env -iS`
            if text == option:
                texts += [w.text for w in words[i + 1:i + 2]]
            elif text.startswith(option + ("=" if option.startswith("--") else "")):
                texts.append(text[len(option):].removeprefix("="))
    return texts


def runs_push(command, i, runner, names_push, depth):
    """True if the command that starts at word i pushes."""
    words = command.words
    name = program(words[i])
    if name in ("git-push", "git-send-pack"):
        return True
    if name == "git":
        return git_pushes(command, i + 1, runner, names_push, depth)
    if name in SHELLS:
        return shell_pushes(command, i + 1, names_push, depth)
    if name == "eval":
        rest = words[i + 1:]
        if rest and rest[0].text == "--":
            rest = rest[1:]
        if names_push and any(w.text == EXPANSION for w in rest):
            return True
        return pushes(" ".join(w.text for w in rest), depth + 1)
    if name in ("source", "."):
        return names_push and any(w.text == EXPANSION for w in words[i + 1:])
    if name in ("find", "fd"):
        return any(tail_pushes(command, j + 1, names_push, depth) for j in range(i + 1, len(words) - 1)
                   if words[j].text in ("-exec", "-execdir", "-ok", "-okdir", "-x", "-X", "--exec", "--exec-batch"))
    if words[i].expands:  # `$GIT -C dir push`, `$SHELL -e -c '...'`
        j = i + 1
        while j < len(words) and len(words[j].text) > 1 and words[j].text[0] in "-+":
            option = words[j].text
            if names_push and re.fullmatch(r"-[a-z]*c", option) and shell_pushes(command, i + 1, names_push, depth):
                return True
            j += 2 if option == "-c" or option in GIT_VALUE_OPTIONS else 1
        if j < len(words):
            return words[j].text == "push"
        return names_push and len(words) == 1 and words[i].text == EXPANSION  # `c="git push"; $c`
    return False


def git_pushes(command, i, runner, names_push, depth):
    words = command.words
    while i < len(words) and words[i].text.startswith("-"):
        option = words[i].text
        value = words[i + 1].text if i + 1 < len(words) else ""
        if option == "-c":
            key, _, setting = value.partition("=")
            if key.lower().startswith("alias.") and ("push" in setting or "send-pack" in setting):
                return True
        if option.startswith("--config-env") and "alias." in (option + value).lower():
            return True
        i += 2 if option in GIT_VALUE_OPTIONS or option in ("-c", "--config-env") else 1
    if i >= len(words):
        return runner in ("xargs", "parallel")  # the subcommand comes from stdin
    sub = words[i]
    if sub.expands or sub.text in ("push", "send-pack"):
        return True
    if sub.text in ("subtree", "lfs"):
        return any(w.text == "push" for w in words[i + 1:])
    if sub.text == "for-each-repo":  # the rest is a git command without `git`
        j = i + 1
        while j < len(words) and words[j].text.startswith("--"):  # its own options
            j += 2 if words[j].text == "--config" else 1
        return git_pushes(command, j, runner, names_push, depth)
    if sub.text in INNER_AFTER:  # `submodule foreach [options] command`, `bisect run command`
        for j in range(i + 1, len(words)):
            if words[j].text == INNER_AFTER[sub.text]:
                j += 1
                while j < len(words) and words[j].text.startswith("-"):
                    j += 1
                if j == len(words):
                    return False
                if any(c.isspace() or c in ";&|" for c in words[j].text):  # shell text, the rest are its arguments
                    return pushes(" ".join(w.text for w in words[j:]), depth + 1)
                if names_push and words[j].text == EXPANSION:
                    return True
                return tail_pushes(command, j, names_push, depth)
    if sub.text in ("rebase", "difftool", "filter-branch"):  # an option value is shell text
        for j in range(i + 1, len(words)):
            # `--exec=cmd`, `-ix'cmd'`
            text = re.sub(r"^(--[a-z-]+=|-[a-zA-Z]*?x(?=.))", "", words[j].text)
            if any(map(str.isspace, text)) and pushes(text, depth + 1):
                return True
            if names_push and text == EXPANSION and re.fullmatch(r"--ex[a-z]*|-[a-zA-Z]*x", words[j - 1].text):
                return True
    return False


def shell_pushes(command, i, names_push, depth):
    words = command.words[i:]
    takes_string, reads_stdin, operands, skip = False, False, [], False
    for word in words:
        text = word.text
        if skip:
            skip = False
        elif not operands and len(text) > 1 and text[0] in "-+":
            if text in ("-o", "+o", "-O", "+O", "--rcfile", "--init-file"):
                skip = True
            elif not text.startswith("--"):
                takes_string |= "c" in text
                reads_stdin |= "s" in text
        else:
            operands.append(word)
    if names_push and any(w.text == EXPANSION for w in (operands if takes_string else operands[:1])):
        return True
    if takes_string:
        return any(pushes(w.text, depth + 1) for w in operands)
    if operands and not reads_stdin:
        return False  # a script file
    if names_push and command.piped:
        return True
    return any(pushes(t, depth + 1) for t in command.stdin_text)


def timed_out(signum, frame):
    raise TimeoutError


def main():
    try:
        signal.signal(signal.SIGALRM, timed_out)
        signal.alarm(LIMIT_SECONDS)
        data = json.load(sys.stdin)
        if isinstance(data.get("tool_name"), str) and data["tool_name"] != "Bash":
            return 0
        command = data["tool_input"]["command"]
        if not isinstance(command, str):
            raise TypeError("command is not text")
        ask = pushes(command)
        signal.alarm(0)
    except BaseException:  # any error: ask
        signal.alarm(0)
        ask = True
    if ask:
        print(json.dumps(ASK))
    return 0


if __name__ == "__main__":
    sys.exit(main())
