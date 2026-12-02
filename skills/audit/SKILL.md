---
name: audit
description: Report tokens per role, flow steps marked n/a, and review verdicts for a Claude Code session of this project. A script makes the report.
disable-model-invocation: true
argument-hint: "[session-id | transcript path]"
allowed-tools: Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/audit.py:*)
---

# audit

```!
python3 ${CLAUDE_PLUGIN_ROOT}/scripts/audit.py - <<'GOSTACK_AUDIT_ARG'
$ARGUMENTS
GOSTACK_AUDIT_ARG
```

Show the report above to the user as it is, in a code block. Do not read the transcript or add analysis.
