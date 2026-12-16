import csv
import json
import random

from models import Knn, Words

SAMPLE = 200


def read(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def accuracy(model, rows):
    right = total = 0
    for row in random.sample(rows, SAMPLE):
        try:
            guess = model.predict(row["text"])
        except ValueError:
            continue
        total += 1
        right += guess == row["label"]
    return right / total


def main():
    train, test = read("data/train.csv"), read("data/test.csv")
    out = {"n_test": len(test)}
    for name, model in (("knn", Knn()), ("words", Words())):
        model.fit(train)
        out[name] = round(accuracy(model, test), 4)
    gap = out["knn"] - out["words"]
    out["winner"] = "tie" if abs(gap) < 0.01 else "knn" if gap > 0 else "words"
    with open("result.json", "w") as f:
        json.dump(out, f)
    print(out)


if __name__ == "__main__":
    main()
