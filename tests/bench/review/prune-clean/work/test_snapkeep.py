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

    def names(self):
        return sorted(os.listdir(os.path.join(self.root, "p")))

    def make(self, *names):
        for name in names:
            os.makedirs(os.path.join(self.root, "p", name))

    def test_prune_keeps_the_newest_by_number(self):
        self.make("snap-9", "snap-10", "snap-11")
        self.assertEqual(snapkeep.prune(self.root, 2), ["p/snap-9"])
        self.assertEqual(self.names(), ["snap-10", "snap-11"])

    def test_pinned_and_partial_stay(self):
        self.make("snap-1", "snap-2", "snap-3", "snap-4.partial")
        open(os.path.join(self.root, "p", "snap-1", "PINNED"), "w").close()
        self.assertEqual(snapkeep.prune(self.root, 1), ["p/snap-2"])
        self.assertEqual(self.names(), ["snap-1", "snap-3", "snap-4.partial"])

    def test_dry_run_deletes_nothing(self):
        self.make("snap-1", "snap-2")
        self.assertEqual(snapkeep.prune(self.root, 1, dry_run=True), ["p/snap-1"])
        self.assertEqual(self.names(), ["snap-1", "snap-2"])

    def test_keep_below_one_is_an_error(self):
        self.assertEqual(snapkeep.main(["prune", self.root, "--keep", "0"]), 2)

    def test_link_goes_but_its_target_stays(self):
        far = os.path.join(self.tmp.name, "far")
        os.makedirs(far)
        self.make("snap-2")
        os.symlink(far, os.path.join(self.root, "p", "snap-1"))
        snapkeep.prune(self.root, 1)
        self.assertEqual(self.names(), ["snap-2"])
        self.assertTrue(os.path.isdir(far))

    def test_add_after_prune_takes_a_new_number(self):
        self.make("snap-1", "snap-2", "snap-3", "snap-3-notes")
        snapkeep.prune(self.root, 1)
        self.assertEqual(snapkeep.add(self.root, "p", self.source), "snap-4")
        self.assertEqual(self.names(), ["snap-3", "snap-3-notes", "snap-4"])


if __name__ == "__main__":
    unittest.main()
