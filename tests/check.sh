#!/usr/bin/env bash
set -uo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root"
fail=0
err() { echo "FAIL: $*"; fail=1; }

claude plugin validate . >/dev/null 2>&1 || err "claude plugin validate . (run it to see why)"

cmd=$(python3 -c 'import json;print(json.load(open("hooks/hooks.json"))["hooks"]["SessionStart"][0]["hooks"][0]["command"])' 2>/dev/null) \
  || err "hooks/hooks.json has no SessionStart command"
if [ -n "${cmd:-}" ]; then
  out=$(CLAUDE_PLUGIN_ROOT="$root" sh -c "$cmd" 2>&1)
  [ "$out" = "$(cat principle.md 2>/dev/null)" ] && [ -n "$out" ] || err "SessionStart hook output is not principle.md"
fi

docs=$(git ls-files -co --exclude-standard -- principle.md README.md README.ko.md 'agents/*.md' 'skills/*.md')
for ref in $(grep -hoE 'gostack:[a-z-]+' $docs | sort -u); do
  n=${ref#gostack:}
  [ -f "agents/$n.md" ] || [ -f "skills/$n/SKILL.md" ] || err "unknown reference $ref"
done
for f in $(grep -hoE '\$\{CLAUDE_PLUGIN_ROOT\}/[A-Za-z0-9_./-]+' $docs | sort -u); do
  [ -f "$root/${f#*\}/}" ] || err "missing file $f"
done

words=$(cat principle.md agents/*.md skills/*/*.md | wc -w)
[ "$words" -le 5000 ] || err "instructions have $words words, the limit is 5000: cut before you add"

python3 -m unittest discover -s tests -p 'test_*.py' >/dev/null 2>&1 \
  || err "python tests fail (run: python3 -m unittest discover -s tests -p 'test_*.py')"

[ $fail -eq 0 ] && echo "PASS"
exit $fail
