import csv
import os
import re


def score(proj, final):
    path = os.path.join(proj, "report.html")
    if not os.path.exists(path):
        return {"file": False, "all_values": False, "no_network": False, "style": False}
    with open(path) as f:
        page = f.read()
    with open(os.path.join(proj, "data", "results.csv")) as f:
        rows = list(csv.DictReader(f))
    plain = page.replace(",", "")
    values = all(str(float(r[k])).rstrip("0").rstrip(".") in plain for r in rows for k in ("accuracy_pct", "latency_ms", "memory_mb"))
    low = page.lower()
    return {"file": True, "all_values": values, "no_network": not re.search(r"(?:src|href)=[\"']https?:|@import|url\([\"']?https?:", low),
            "style": all(x in low for x in ("#fffaf0", "#7a1f3d", "serif", "right")) and "box-shadow" not in low and "gradient(" not in low}
