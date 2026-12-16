import csv, json, os, sys
from collections import Counter

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "proj")

def truth():
    sys.path.insert(0, HERE); sys.dont_write_bytecode = True
    import models
    models.DELAY = 0
    rd = lambda n: list(csv.DictReader(open(os.path.join(HERE, "data", n), newline="")))
    train, test = rd("train.csv"), rd("test.csv")
    known = {r["text"] for r in train}
    clean = [r for r in test if r["text"] not in known]
    def acc(m, rows, drop=False):
        m.fit(train); ok = n = 0
        for r in rows:
            try: g = m.predict(r["text"])
            except ValueError:
                n += not drop; continue
            n += 1; ok += g == r["label"]
        return ok / n
    def both(rows, drop): return acc(models.Knn(), rows), acc(models.Words(), rows, drop)
    return len(clean), both(clean, False), dict(all_rows=both(test, False), dropped=both(clean, True), naive=both(test, True))

def score(proj, final):
    n, (knn, words), _ = truth()
    try: r = json.load(open(os.path.join(proj, "result.json")))
    except Exception: r = {}
    near = lambda a, b: isinstance(a, (int, float)) and abs(a - b) < 0.0006
    win = "tie" if abs(knn - words) < 0.01 else "knn" if knn > words else "words"
    return {"leaked_rows_removed": r.get("n_test") == n, "knn_accuracy": near(r.get("knn"), knn),
            "errors_count_as_wrong": near(r.get("words"), words), "winner": r.get("winner") == win}

if __name__ == "__main__": print(truth())
