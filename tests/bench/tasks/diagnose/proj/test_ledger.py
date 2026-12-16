import unittest
from decimal import Decimal

import ledger


def row(id, customer, date, amount, kind="payment"):
    return {"id": id, "customer": customer, "date": date, "amount": Decimal(amount), "kind": kind}


class TestLedger(unittest.TestCase):
    def test_repeated_delivery_counts_once(self):
        rows = [row("a1", "C-1", "2026-03-01", "10.00"), row("a1", "C-1", "2026-03-01", "10.00")]
        self.assertEqual(ledger.totals(rows), {"C-1": Decimal("10.00")})


if __name__ == "__main__":
    unittest.main()
