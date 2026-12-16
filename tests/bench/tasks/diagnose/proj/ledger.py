import csv
from decimal import Decimal


def load(path):
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    for row in rows:
        row["amount"] = Decimal(row["amount"])
    return rows


def unique(rows):
    seen, out = set(), []
    for row in rows:
        key = (row["customer"], row["date"], row["amount"])
        if key not in seen:
            seen.add(key)
            out.append(row)
    return out


def totals(rows):
    out = {}
    for row in unique(rows):
        sign = -1 if row["kind"] == "refund" else 1
        out[row["customer"]] = out.get(row["customer"], Decimal(0)) + sign * row["amount"]
    return out
