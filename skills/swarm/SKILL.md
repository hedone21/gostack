---
name: swarm
description: Fan out parallel workers over independent slices, then have the gostack aggregator agent merge and verify the results. Use only when the slices share no files or state.
---

# swarm

1. Check that the slices are independent: no shared files and no shared state. A shared build folder or a shared GPU is shared state. If they are not independent, do the work in sequence. Give each worker that builds its own folder: `<rust>/<slice>` or `<cpp>/<slice>`. For experiment runs, first do the **Settings** step of the `gostack:experiment` skill, and say in each brief what allows the run.
2. Use the smallest number of workers that covers every slice. Each brief stands alone: the goal, the slice, how to verify, and the output file `<notes>/<slice>.md`. Give each worker the `Work:` lines of this task. Outside `/gostack:go`, if you have none, run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/work.py" start <slug>` first. Workers reply in at most 10 lines: `PASS`, `ISSUES`, or `BLOCKED`, with evidence.
3. Spawn all the workers in one message. Workers that edit code share the working tree, so each edits and tests only its own slice.
4. Dispatch `gostack:aggregator` with the result paths. Tell it what to check. Pick its model:
   - Code integration: opus, high. It checks that the slices fit together and runs the full tests.
   - Other results: the default (sonnet, medium). If it reports conflicts that need judgment, run it again with opus, high, on the conflicts only.
5. A missing result is a gap, not a pass. Give the gap to a new worker once. Report it if it fails again.
