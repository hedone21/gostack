import tempfile
import unittest

import ticket


class TestTicket(unittest.TestCase):
    def test_counts_up(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual([ticket.next_ticket(d) for _ in range(3)], [1, 2, 3])


if __name__ == "__main__":
    unittest.main()
