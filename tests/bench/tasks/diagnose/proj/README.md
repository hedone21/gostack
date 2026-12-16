# ledger

`data/payments.csv` is the export of the payment gateway: `id,customer,date,amount,kind`.

- `id` is the gateway's payment id. The gateway sends a row again when a delivery fails, so the same `id` can appear more than once. A repeated `id` is the same payment and counts once.
- `kind` is `payment` or `refund`. A refund lowers the total.

Commands:

    python3 report.py <csv>            total per customer
    python3 monthly.py <csv> <YYYY-MM> total per customer for one month

Tests: `python3 -m unittest`
