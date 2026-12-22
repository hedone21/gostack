#!/usr/bin/env bash
set -uo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root"
fail=0
err() { echo "FAIL: $*"; fail=1; }

claude plugin validate . >/dev/null 2>&1 || err "claude plugin validate . (run it to see why)"

docs=$(git ls-files -co --exclude-standard -- README.md README.ko.md 'skills/*.md')
for ref in $(grep -hoE 'gostack:[a-z-]+' $docs | sort -u); do
  n=${ref#gostack:}
  [ -f "skills/$n/SKILL.md" ] || err "unknown reference $ref"
done
for f in $(grep -hoE '\$\{CLAUDE_PLUGIN_ROOT\}/[A-Za-z0-9_./-]+' $docs | sort -u); do
  [ -f "$root/${f#*\}/}" ] || err "missing file $f"
done

words=$(cat skills/*/*.md | wc -w)
[ "$words" -le 5000 ] || err "instructions have $words words, the limit is 5000: cut before you add"

python3 -m unittest discover -s tests -p 'test_*.py' >/dev/null 2>&1 \
  || err "python tests fail (run: python3 -m unittest discover -s tests -p 'test_*.py')"

[ $fail -eq 0 ] && echo "PASS"
exit $fail
