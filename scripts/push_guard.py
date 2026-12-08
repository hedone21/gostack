#!/usr/bin/env python3
"""PreToolUse hook on Bash: ask the user before a command whose text names a git push.

Rule: join `\\`-newline continuations, then split the text at ; & | and newlines. Ask if one part holds the
word `git` and, later, the word `push`, or if the text holds `git-push` or `send-pack`. `git stash push`
does not count. The text is never run, and any error means ask. Not seen: a push inside a script, an alias
from a config file, another program, or a push word that the shell builds from parts.
"""
import json
import re
import sys

ASK = {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "ask",
                              "permissionDecisionReason": "gostack: push only when the user asks"}}
SEPARATOR = re.compile(r"[;&|\n]")
GIT = re.compile(r"(?<![\w.-])git(?![\w.])", re.I)  # not `.git`, `my-git`, `github`
PUSH = re.compile(r"(?<![\w./=-])push(?![\w.=/-])", re.I)  # not `--push`, `push.default`, `x/push.sh`


def pushes(text):
    text = re.sub(r"\bstash(\s+)push\b", r"stash\1", text.replace("\\\n", ""))
    if "git-push" in text or "send-pack" in text:
        return True
    for part in SEPARATOR.split(text):
        git = GIT.search(part)
        if git and PUSH.search(part, git.end()):
            return True
    return False


def main():
    try:
        data = json.load(sys.stdin)
        if isinstance(data.get("tool_name"), str) and data["tool_name"] != "Bash":
            return 0
        command = data["tool_input"]["command"]
        if not isinstance(command, str):
            raise TypeError("command is not text")
        ask = pushes(command)
    except BaseException:  # any error: ask
        ask = True
    if ask:
        print(json.dumps(ASK))
    return 0


if __name__ == "__main__":
    sys.exit(main())
