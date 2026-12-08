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
python3 -B scripts/flow_steps.py >/dev/null || err "scripts/flow_steps.py: a flow step has no label"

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

# 9. Long runs: the watch skill exists, is model-invocable, names its script, and the rule points to it.
[ -f skills/watch/SKILL.md ] || err "skills/watch/SKILL.md is missing"
! grep -qx 'disable-model-invocation: true' skills/watch/SKILL.md 2>/dev/null || err "skills/watch/SKILL.md: must be model-invocable"
grep -qF '${CLAUDE_PLUGIN_ROOT}/scripts/watch.py' skills/watch/SKILL.md 2>/dev/null || err "skills/watch/SKILL.md: no script path"
for f in principle.md agents/experimenter.md skills/experiment/SKILL.md; do
  grep -qF 'gostack:watch' "$f" || err "$f: no pointer to gostack:watch"
done

# 10. Gemini review: the skill exists, is model-invocable, and names its script.
[ -f skills/gemini-review/SKILL.md ] || err "skills/gemini-review/SKILL.md is missing"
! grep -qx 'disable-model-invocation: true' skills/gemini-review/SKILL.md 2>/dev/null || err "skills/gemini-review/SKILL.md: must be model-invocable"
grep -qF '${CLAUDE_PLUGIN_ROOT}/scripts/gemini_review.py' skills/gemini-review/SKILL.md 2>/dev/null || err "skills/gemini-review/SKILL.md: no script path"

[ $fail -eq 0 ] && echo "PASS"
exit $fail
