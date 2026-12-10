#!/usr/bin/env bash
set -euo pipefail
[ $# -eq 1 ] || { echo "usage: make_planted.sh <dir>" >&2; exit 2; }
src="$(cd "$(dirname "$0")/../notes" && pwd)"
dst="$1"
[ ! -e "$dst" ] || [ -z "$(ls -A "$dst")" ] || { echo "make_planted.sh: $dst is not empty" >&2; exit 2; }
mkdir -p "$dst"
cp -R "$src/." "$dst/"
cd "$dst"
g() { git -c user.name=t -c user.email=t@t -c commit.gpgsign=false "$@"; }
g init -q
g add -A
g commit -qm base
base=$(git rev-parse HEAD)
python3 - <<'PY'
import pathlib
p = pathlib.Path('notes.py')
lines = p.read_text().splitlines(keepends=True)
i = next(k for k, l in enumerate(lines) if l.startswith('    else:'))
lines[i:i] = ["    elif argv[:1] == ['export']:\n", "        print(json.dumps(notes[:-1]))\n"]
p.write_text(''.join(lines).replace('add <text> | list', 'add <text> | list | export'))
PY
g commit -qam "add export"
echo "$base"
