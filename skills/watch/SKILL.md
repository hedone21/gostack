---
name: watch
description: Watch a job that keeps running after the command that started it returns (background, project launcher, nohup, ssh, slurm), so that its success, failure, or hang reaches the conversation.
---

# watch

`W` is `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/watch.py"`. The watch never stops the job.

1. Write the follow line: the command that is the watch.
   - A command that runs in the foreground until the job ends: run `W start --max <D> [--stall <D>] <log> -- <command>`. The log must be a new file (in `<big>` if you have one). It prints a `stop:` line and the follow line.
   - Any other job: the follow line is `W follow --alive '<cmd>' --ok '<cmd>' [--progress '<cmd>' --stall <D>] --max <D>`. `--alive` exits 0 while the job runs and 1 after. `--ok` exits 0 if it succeeded and 1 if not. `--progress` prints something that grows while the job works, such as the log size. Exit 2 or more is a probe error. Use the job's pid, end record, and log, never `pgrep -f`. For a remote job, put `ssh` or `adb shell` in each probe.
   - A launcher that returns while the job runs on: run it, then `follow`, never `start`. Example: `W follow --alive 'kill -0 <pid>' --ok 'grep -q "\"id\": \"<id>\", \"event\": \"end\".*\"status\": \"done\"" <jobs.jsonl>' --progress 'wc -c < <job log>' --stall <D> --max <D>`.
   - `--max`: the expected run time plus half. `--stall`: three times the longest normal quiet gap of the output, or `10m` if you do not know the gap. Leave it out only for a job known to be silent for long.
2. In the same turn, run the follow line once, with Bash, `run_in_background: true`, `timeout: 7200000`, and nothing before or after it: a chained command hides its exit code. A subagent does not run it: it returns the follow line to its caller.
3. When the watch ends, tell the user the result in one line. On `STALL`, `LOST`, `RUNNING`, or a killed watch: say what runs and its progress, then run the `re-arm:` line from its output, unchanged. On the job's second `STALL`, also ask the user whether to stop it, and remove `--stall` from that line: the watch then reports only the end and `--max`.
