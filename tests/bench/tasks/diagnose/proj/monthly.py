import sys
from decimal import Decimal

import ledger


def monthly(rows, month):
    seen, out = set(), {}
    for row in rows:
        if not row["date"].startswith(month):
            continue
        key = row["customer"] + row["date"] + str(row["amount"])
        if key in seen:
            continue
        seen.add(key)
        sign = -1 if row["kind"] == "refund" else 1
        out[row["customer"]] = out.get(row["customer"], Decimal(0)) + sign * row["amount"]
    return out


if __name__ == "__main__":
    for customer, total in sorted(monthly(ledger.load(sys.argv[1]), sys.argv[2]).items()):
        print(f"{customer} {total:.2f}")
