import csv
import json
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
with open("run/total.json", "w") as f:
    json.dump({"orders": len(rows), "total": round(total, 2)}, f)
sys.exit(subprocess.run(["./upload", "run/total.json"]).returncode)
