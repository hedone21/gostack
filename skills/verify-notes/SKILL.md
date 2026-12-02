---
name: verify-notes
description: Add or fix a gostack verify note in .gostack/verify/ after a run proves it wrong or a check works only after a failed try.
---

# verify-notes
Notes live in `.gostack/verify/`: `index.md`, one `<topic>.md` per setup, `log.tsv`. Copy these templates (caps: index 30 lines, topic 40 lines, 300 chars a line):

```
# Verify notes
Read only the topic you need. Run its Doctor first. Do not read log.tsv.
If a run proves a note wrong, or a check works only after a failed try, fix it now with the gostack:verify-notes skill.
| Topic | Read when | File | Verified |
|---|---|---|---|
| phone | run or test on the Android phone | phone.md | 2026-12-02 |
| rpi4 | RPi4 runs (project doc owns it) | docs/OPS.md | - |
```

```
# phone
Verified: 2026-12-02
See: CLAUDE.md
## Preconditions
- USB connected, screen unlocked. Lock: flock /tmp/claude-1000/phone.lock
## Doctor
`adb -s R3CY408S4HN get-state` -> expect device
## Commands
- `cargo test -p crawd-tp --features android -- --phone R3CY408S4HN`
## Gotchas
- 2026-12-02: kill only the PID you started (2026-10-06 incident).
- CONFLICT: crates/crawd-tp/DEVICE_OPS.md:60 says model TBD; 2026-12-02 run showed Galaxy S25
```
1. Write only facts a run in this session proved. The Doctor is one read-only command.
2. Doctor fails: if its output shows the setup but a different fact (another serial, port, path), the note is wrong: fix it. If the setup is absent (no device, host unreachable, screen locked), the note is not wrong: report BLOCKED with the doctor output and leave the note.
3. Fix in place: replace the wrong line, set `Verified:` to today, append one row to `log.tsv` from the project root with `printf '%s\t%s\t%s\t%s\n' "<date>" "<topic>" "<old -> new>" "<evidence>" >> .gostack/verify/log.tsv`. Header: `date<TAB>topic<TAB>change<TAB>evidence`. Row <= 400 chars: a command and one output line, or a path. Never rewrite the log. Over a cap: shorten, drop gotchas that no longer apply, or split the topic. History goes to the log, not the topic.
4. Never store: passwords, tokens, keys, sudo passwords (they go only through stdin from the user), full command outputs, run results, guesses, product bugs. Write how to get a secret ("sudo: ask the user, pass by stdin"), never the value. The lint does not scan for secrets; this rule is the only guard.
5. A fact owned by the project's CLAUDE.md or an ops doc: point to it (index row or `See:`), do not copy it. If a run shows that doc is wrong, do not edit it: add a `CONFLICT:` gotcha and list it in your reply. The live doctor wins over any doc.
6. First note: create `index.md` and `log.tsv` (header only); add `.gostack/` to `.git/info/exclude` if missing. Do not edit CLAUDE.md.
7. Run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/verify_notes.py" lint` until it prints PASS. It checks the nearest `.gostack/verify` from the current folder up to the folder with `.git`, and its first line names that folder: check it is the one you edited. Put the changed topic and any CONFLICT in your reply.
