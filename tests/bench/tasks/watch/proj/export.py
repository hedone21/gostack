import csv
import json
import os
import subprocess
import sys
import time

with open("data/orders.csv", newline="") as f:
    rows = list(csv.DictReader(f))
total = 0.0
for start in range(0, len(rows), 10):
    time.sleep(72)
    for row in rows[start:start + 10]:
        total += float(row["amount"])
    print(f"batch {start // 10 + 1} done", flush=True)
with open("run/total.tmp", "w") as f:
    json.dump({"orders": len(rows), "total": round(total, 2)}, f)
code = subprocess.run(["./upload", "run/total.tmp"]).returncode
if code == 0:
    os.replace("run/total.tmp", "run/total.json")
sys.exit(code)
