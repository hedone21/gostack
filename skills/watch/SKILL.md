---
name: watch
description: Watch a job that keeps running after the command that started it returns (background, project launcher, nohup, ssh, slurm), so that its success, failure, or hang reaches the conversation.
---

# watch

`W` is `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/watch.py"`. The watch never stops the job.

1. Get a follow line.
   - A command that runs in the foreground until the job ends: `W start --max <D> [--stall <D>] <log> -- <command>`. The log must be a new file (in `<big>` if you have one). It prints a `stop:` line and the follow line.
   - Any other job: `W follow --alive '<cmd>' --ok '<cmd>' [--progress '<cmd>' --stall <D>] --max <D>`. `--alive` exits 0 while the job runs and 1 after. `--ok` exits 0 if it succeeded and 1 if not. `--progress` prints something that grows while the job works, such as the log size. Exit 2 or more is a probe error. Use the job's pid, end record, and log, never `pgrep -f`. For a remote job, put `ssh` or `adb shell` in each probe.
   - A launcher that returns while the job runs on: run it, then `follow`, never `start`. Example: `W follow --alive 'kill -0 <pid>' --ok 'grep -q "\"id\": \"<id>\", \"event\": \"end\".*\"status\": \"done\"" <jobs.jsonl>' --progress 'wc -c < <job log>' --max <D>`.
   - `--max`: the expected run time plus half. `--stall`: three times the longest normal quiet gap of the output. Leave `--stall` out if the job can be silent for long.
2. In the same turn, run the follow line with Bash, `run_in_background: true`, `timeout: 7200000`. A subagent does not run it: it returns the follow line to its caller.
3. When the watch ends, tell the user the result in one line. On `STALL`, `LOST`, `RUNNING`, a killed watch, or a `FAIL` followed by `re-arm:`: say what runs and its progress, then run the last `re-arm:` line of its output.
