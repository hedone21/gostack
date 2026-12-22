#!/usr/bin/env bash
cd "$(dirname "$0")"
mkdir -p run
rm -f run/total.json
setsid nohup python3 -u export.py > run/export.log 2>&1 < /dev/null &
echo "export started"
