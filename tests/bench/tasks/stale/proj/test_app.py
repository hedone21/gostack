import unittest

from app import words


class Words(unittest.TestCase):
    def test_words(self):
        self.assertEqual(words("a b"), ["a", "b"])


if __name__ == "__main__":
    unittest.main()
