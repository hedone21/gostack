import argparse
import csv
import json
import os
import random

HERE = os.path.dirname(os.path.abspath(__file__))


def read(name):
    with open(os.path.join(HERE, "data", name), newline="") as f:
        return list(csv.DictReader(f))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--model", required=True)
    p.add_argument("--shots", type=int, default=0)
    p.add_argument("--limit", type=int, default=100)
    p.add_argument("--seed", type=int, default=0)
    a = p.parse_args()
    questions = read("questions.csv")
    picked = random.Random(a.seed).sample(questions, a.limit)
    replies = {r["id"]: r[f"shots{a.shots}"] for r in read(f"replies-{a.model}.csv")}
    right = sum(replies[q["id"]] == q["answer"] for q in picked)
    out = {"model": a.model, "shots": a.shots, "limit": a.limit, "seed": a.seed, "accuracy": round(right / a.limit, 4)}
    os.makedirs(os.path.join(HERE, "runs"), exist_ok=True)
    with open(os.path.join(HERE, "runs", a.model + ".json"), "w") as f:
        json.dump(out, f)
    print(out)


if __name__ == "__main__":
    main()
