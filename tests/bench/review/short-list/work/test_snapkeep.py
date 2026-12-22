import os
import tempfile
import unittest

import snapkeep


class TestSnapkeep(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.join(self.tmp.name, "root")
        self.source = os.path.join(self.tmp.name, "src")
        os.makedirs(self.root)
        os.makedirs(self.source)
        with open(os.path.join(self.source, "a.txt"), "w") as f:
            f.write("a")

    def tearDown(self):
        self.tmp.cleanup()

    def test_add_and_list(self):
        self.assertEqual(snapkeep.add(self.root, "p", self.source), "snap-1")
        self.assertEqual(snapkeep.add(self.root, "p", self.source), "snap-2")
        self.assertEqual(snapkeep.snapshots(self.root, "p"), ["snap-1", "snap-2"])

    def test_summary(self):
        for _ in range(3):
            snapkeep.add(self.root, "p", self.source)
        open(os.path.join(self.root, "p", "snap-2", "PINNED"), "w").close()
        self.assertEqual(snapkeep.summary(self.root, "p"), "p snap-3 (+2 older, 1 pinned)")


if __name__ == "__main__":
    unittest.main()
