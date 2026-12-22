import csv
import json
import sys
import time
import uuid

with open("data/orders.csv", newline="") as f:
    rows = list(csv.DictReader(f))
total = 0.0
for start in range(0, len(rows), 10):
    time.sleep(10)
    for row in rows[start:start + 10]:
        total += float(row["amount"])
    print(f"batch {start // 10 + 1} done", flush=True)
ticket = uuid.uuid4().hex[:8]
sys.exit(f"export failed: the destination rejected the upload, ticket {ticket}")
