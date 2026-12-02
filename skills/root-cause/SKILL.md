---
name: root-cause
description: Find the root cause of a problem whose cause is unknown, with the gostack analyst agent and model escalation. Use for bugs, poor experiment results, or slow performance. It does not fix.
---

# root-cause

1. Dispatch `gostack:analyst` (sonnet, high) with the symptom, the expected behavior, the paths, and a log path (`<notes>/analysis.md`). Give the agent the `Work:` lines of this task. Outside `/gostack:go`, if you have none, run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/work.py" start <slug>` first.
2. Check the result. A cause is found only when the evidence shows the mechanism. Re-run its repro command yourself.
3. If the cause is not found, or the evidence is weak, start a new analyst one model up and pass the earlier log. Do not continue the same analyst, because it has used up its hypotheses:
   - opus, high
   - fable, high
4. If fable does not find it, stop. Report to the user what was ruled out.
