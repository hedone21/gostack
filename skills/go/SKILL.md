---
name: go
description: Main entry point of gostack. The model chooses the method; independent reviewers prove the result against the user's own words.
disable-model-invocation: true
argument-hint: "[task]"
allowed-tools: Bash(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/gemini_review.py":*)
---

# go

The text after `/gostack:go` is the task. How you do it is yours to choose.

**Ask first** if something left open changes what the user gets. The user approves the settings of an experiment before the full run, unless they told you to choose them.

**Setup notes.** Before you use a device, a remote host, or another special setup, read `.gostack/verify/index.md` in the project, if it exists, then the topic you need. When a run works only after a failed try, or proves a note wrong, write what works in `<topic>.md` and one line in the index. No secrets, and keep a new `.gostack/` out of git (`git rev-parse --git-path info/exclude`). An index that names a `verify-notes` skill means this section.

**Independent review.** Commit the code, then write `brief.md` in a new temporary folder: the user's words, verbatim, the result or where it is, how to run it, and what you did not prove. Start both at once, do not edit the work until the agent ends, and wait for both before you report:

- A `general-purpose` agent with the description `gostack review`, `model: opus`, `effort: medium` (`high` if a mistake can lose data, open a security hole, or depends on timing): "You did not make this work. Prove that it is not what the user meant. The user's words in <folder>/brief.md are the standard; the author's notes and tests are claims. Run the real result, also with inputs that the author did not think of. Do not edit the project. Reply PASS or FAIL, then each finding with its proof; what you could not prove, or what only a constructed case meets, is a concern."
- In the background: `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/gemini_review.py" --out <folder>/gemini.json --goal '<the user's words>' --finish '<what proves it>'` with `--range <first commit>^..HEAD` or `--path <file>`. Never a file that holds secrets.

Fix each finding whose proof holds. Then a new agent of the same kind checks only the fix: is each finding gone, and did the fix break something? Report what stays open or unproven, and what you rejected.

**Preferences.** No comments or docstrings in new code, except public API docs. Commit in small units; push only when asked. `.gostack/style/<format>.md` sets the look of documents.
