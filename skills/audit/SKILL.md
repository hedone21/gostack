---
name: audit
description: Report tokens per role, flow steps marked n/a, and review verdicts for a Claude Code session of this project. A script makes the report.
disable-model-invocation: true
argument-hint: "[session-id]"
allowed-tools: Bash(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/audit.py":*)
---

# audit

```!
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/audit.py"
```

The report above is for the newest session of this project.

Argument given by the user: `$ARGUMENTS`

- No argument: show the report above to the user as it is, in a code block. Do not read the transcript or add analysis.
- An argument that matches `^[0-9a-f-]{4,36}$` (a session id or an id prefix): ignore the report above. Run exactly one Bash call, `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/audit.py" <argument>`, and show its output as it is, in a code block.
- Any other argument: do not run anything. Tell the user that `/gostack:audit` takes only a session id or an id prefix.
