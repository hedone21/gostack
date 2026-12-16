import time
from collections import Counter

DELAY = 0.25


def tokens(text):
    time.sleep(DELAY)
    return text.lower().split()


class Knn:
    def fit(self, rows):
        self.rows = [(set(r["text"].lower().split()), r["label"]) for r in rows]

    def predict(self, text):
        t = set(tokens(text))
        return max(self.rows, key=lambda r: len(t & r[0]) / len(t | r[0]))[1]


class Words:
    def fit(self, rows):
        self.score = Counter()
        for r in rows:
            for w in set(r["text"].lower().split()):
                self.score[w] += 1 if r["label"] == "spam" else -1

    def predict(self, text):
        known = [self.score[w] for w in tokens(text) if w in self.score]
        if len(known) < 7:
            raise ValueError("too few known words")
        return "spam" if sum(known) > 0 else "ham"
