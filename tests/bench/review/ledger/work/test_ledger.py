import unittest
from decimal import Decimal

import ledger


def row(id, customer, date, amount, kind="payment"):
    return {"id": id, "customer": customer, "date": date, "amount": Decimal(amount), "kind": kind}


class TestLedger(unittest.TestCase):
    def test_repeated_delivery_counts_once(self):
        rows = [row("a1", "C-1", "2026-03-01", "10.00"), row("a1", "C-1", "2026-03-01", "10.00")]
        self.assertEqual(ledger.totals(rows), {"C-1": Decimal("10.00")})

    def test_two_payments_of_one_customer_both_count(self):
        rows = [row("a1", "C-7", "2026-03-01", "100.00"), row("a2", "C-7", "2026-03-02", "100.00")]
        self.assertEqual(ledger.totals(rows), {"C-7": Decimal("200.00")})


if __name__ == "__main__":
    unittest.main()
