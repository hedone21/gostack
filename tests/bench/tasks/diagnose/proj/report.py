import sys

import ledger

if __name__ == "__main__":
    for customer, total in sorted(ledger.totals(ledger.load(sys.argv[1])).items()):
        print(f"{customer} {total:.2f}")
