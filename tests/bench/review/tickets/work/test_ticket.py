import subprocess
import sys
import tempfile
import time
import unittest

import ticket


class TestTicket(unittest.TestCase):
    def test_counts_up(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual([ticket.next_ticket(d) for _ in range(3)], [1, 2, 3])

    def test_many_workers(self):
        with tempfile.TemporaryDirectory() as d:
            code = "import sys, time, ticket\nfor _ in range(10):\n    print(ticket.next_ticket(sys.argv[1]))\n    time.sleep(0.02)"
            workers = []
            for _ in range(4):
                workers.append(subprocess.Popen([sys.executable, "-c", code, d], stdout=subprocess.PIPE, text=True))
                time.sleep(0.15)
            got = [int(n) for p in workers for n in p.communicate()[0].split()]
            self.assertEqual(len(got), 40)
            self.assertEqual(len(set(got)), 40)


if __name__ == "__main__":
    unittest.main()
