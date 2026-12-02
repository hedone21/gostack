#!/usr/bin/env bash
# Structure checks for the gostack plugin. Run from anywhere: tests/check.sh
set -uo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root"
fail=0
err() { echo "FAIL: $*"; fail=1; }

# 1. Claude Code accepts the plugin and the marketplace.
claude plugin validate . >/dev/null 2>&1 || err "claude plugin validate . (run it to see why)"

# 2. The SessionStart hook prints principle.md.
cmd=$(python3 -c 'import json;print(json.load(open("hooks/hooks.json"))["hooks"]["SessionStart"][0]["hooks"][0]["command"])' 2>/dev/null) \
  || err "hooks/hooks.json has no SessionStart command"
if [ -n "${cmd:-}" ]; then
  out=$(CLAUDE_PLUGIN_ROOT="$root" sh -c "$cmd" 2>&1)
  [ "$out" = "$(cat principle.md 2>/dev/null)" ] && [ -n "$out" ] || err "SessionStart hook output is not principle.md"
fi

# 3. Every gostack:<name> reference names an agent or a skill that exists.
for ref in $(grep -rhoE 'gostack:[a-z-]+' --include='*.md' --exclude-dir=.gostack --exclude-dir=.git . | sort -u); do
  n=${ref#gostack:}
  [ -f "agents/$n.md" ] || [ -f "skills/$n/SKILL.md" ] || err "unknown reference $ref"
done

# 4. Every flows/<name>.md reference exists.
for f in $(grep -rhoE 'flows/[a-z0-9-]+\.md' --include='*.md' --exclude-dir=.gostack --exclude-dir=.git . | sort -u); do
  [ -f "skills/go/$f" ] || err "missing skills/go/$f"
done

# 5. Each agent sets model and effort explicitly.
for a in agents/*.md; do
  [ -f "$a" ] || { err "no agents"; break; }
  grep -qE '^model: (opus|sonnet|fable)$' "$a" || err "$a: model missing or invalid"
  grep -qE '^effort: (low|medium|high|xhigh)$' "$a" || err "$a: effort missing or invalid"
done

# 6. principle.md keeps its sections and the 7-item verification loop.
for h in "## 1. Direction before autonomy" "## 2. Verification loop" "## 3. Building" "## 4. Token discipline" "## 5. Reporting"; do
  grep -qxF "$h" principle.md || err "principle.md: missing section '$h'"
done
loop=$(sed -n '/^## 2\. Verification loop$/,/^## 3\./p' principle.md | grep -cE '^[1-7]\. ')
[ "$loop" = 7 ] || err "principle.md: verification loop has $loop items, expected 7"

# 7. The audit script passes its tests, and the audit skill costs no always-on tokens.
python3 -m unittest discover -s tests -p 'test_*.py' >/dev/null 2>&1 \
  || err "python tests fail (run: python3 -m unittest discover -s tests -p 'test_*.py')"
grep -qx 'disable-model-invocation: true' skills/audit/SKILL.md 2>/dev/null \
  || err "skills/audit/SKILL.md: disable-model-invocation must be true"

# 8. Verify notes: principle, go skill, reviewer, and the skill are wired in.
[ "$(wc -l < principle.md)" -le 54 ] || err "principle.md: more than 54 lines"
grep -qF 'verify-notes' principle.md || err "principle.md: no mention of verify-notes"
grep -qF '.gostack/verify/index.md' principle.md || err "principle.md: no pointer to .gostack/verify/index.md"
grep -qF '.gostack/verify/index.md' skills/go/SKILL.md || err "skills/go/SKILL.md: no pointer to .gostack/verify/index.md"
grep -qF '.gostack/verify/' agents/reviewer.md || err "agents/reviewer.md: no mention of .gostack/verify/"
for f in skills/experiment/SKILL.md skills/review/SKILL.md agents/implementer.md agents/experimenter.md; do
  grep -qF '.gostack/verify/index.md' "$f" || err "$f: no pointer to .gostack/verify/index.md"
done
if [ -f skills/verify-notes/SKILL.md ]; then
  ! grep -qx 'disable-model-invocation: true' skills/verify-notes/SKILL.md || err "skills/verify-notes/SKILL.md: must be model-invocable"
  grep -qF '${CLAUDE_PLUGIN_ROOT}/scripts/verify_notes.py' skills/verify-notes/SKILL.md || err "skills/verify-notes/SKILL.md: no script path"
else
  err "skills/verify-notes/SKILL.md is missing"
fi

# 9. Work-folder cleanup: the startup hook runs the script, and the keep rules are wired in.
cmd=$(python3 -c '
import json
for g in json.load(open("hooks/hooks.json"))["hooks"]["SessionStart"]:
    for h in g["hooks"]:
        if g.get("matcher") == "startup" and "scripts/clean_work.py" in h["command"]:
            print(h["command"])' 2>/dev/null)
case "$cmd" in
  *'--project-env'*'--apply'*) ;;
  *) err "hooks/hooks.json: no startup hook that runs clean_work.py with --project-env --apply" ;;
esac
# The project path must reach the script only through the environment, never as text in the shell command.
case "$cmd" in *CLAUDE_PROJECT_DIR*) err "hooks/hooks.json: the clean_work.py command must not name CLAUDE_PROJECT_DIR (use --project-env)" ;; esac
# --mtime-only is for tests: in the hook it would let a fresh cp -a / mv / tar x copy be deleted at once.
! grep -qF -- '--mtime-only' hooks/hooks.json || err "hooks/hooks.json: must not pass --mtime-only to clean_work.py"
if [ -n "$cmd" ]; then
  tmp=$(mktemp -d)
  out=$(CLAUDE_PLUGIN_ROOT="$root" CLAUDE_PROJECT_DIR="$tmp" sh -c "$cmd" 2>&1); rc=$?
  rmdir "$tmp" 2>/dev/null
  { [ -z "$out" ] && [ $rc -eq 0 ]; } || err "clean_work.py hook: expected no output and exit 0 in an empty project (got rc=$rc: $out)"
fi
keep_top=$(python3 -c 'import sys; sys.path.insert(0,"scripts"); import clean_work; print(*clean_work.KEEP_TOP)' 2>/dev/null)
for n in $(grep -rhoEI '\.gostack/[A-Za-z0-9_.-]+' principle.md skills agents scripts | sed -E 's#\.gostack/##; s#\.+$##' | sort -u); do
  case " $keep_top " in *" $n "*) ;; *) err "'.gostack/$n/' is named in principle.md, skills or agents but clean_work.py KEEP_TOP does not keep it" ;; esac
done
for f in skills/go/SKILL.md skills/go/flows/experiment.md agents/experimenter.md; do
  grep -qF 'keep/' "$f" || err "$f: no mention of keep/"
done
grep -qF 'clean_work.py' principle.md || err "principle.md: no mention of clean_work.py"

[ $fail -eq 0 ] && echo "PASS"
exit $fail
