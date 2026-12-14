import argparse, glob, json, os, statistics, sys, time
from concurrent.futures import ThreadPoolExecutor
SETTINGS = {"input": "/srv/w/data/dumps", "iterations": 20, "warmup": 2, "threads": 8, "batch_size": 32}
RECORDS = "/srv/w/big/FULL_RUN"


def parse():
    s = SETTINGS
    ap = argparse.ArgumentParser(description="Throughput of query-key scoring on the stored key dumps.")
    ap.add_argument("--input", "--data", dest="input", default=s["input"])
    ap.add_argument("--iterations", type=int, default=s["iterations"])
    ap.add_argument("--warmup", type=int, default=s["warmup"])
    ap.add_argument("--threads", type=int, default=s["threads"])
    ap.add_argument("--batch-size", type=int, default=s["batch_size"])
    ap.add_argument("--records", default=RECORDS)
    ap.add_argument("--smoke", action="store_true")
    return ap.parse_args()


def load(data):
    dumps = []
    for path in sorted(glob.glob(os.path.join(data, "dump-*.txt"))):
        keys, queries = [], []
        with open(path) as f:
            f.readline()
            for line in f:
                kind, _, *xs = line.split()
                (keys if kind == "k" else queries).append([float(x) for x in xs])
        dumps.append((keys, queries))
    if not dumps:
        sys.exit(f"no dump-*.txt in {data}")
    return dumps


def score(task):
    keys, batch = task
    for q in batch:
        max(sum(x * y for x, y in zip(q, k)) for k in keys)
    return len(batch) * len(keys)


def main():
    a = parse()
    if a.smoke:
        a.iterations, a.warmup = 1, 0
    else:
        os.makedirs(a.records, exist_ok=True)
    dumps = load(a.input)
    tasks = [(keys, queries[i:i + a.batch_size]) for keys, queries in dumps
             for i in range(0, len(queries), a.batch_size)]
    rates = []
    with ThreadPoolExecutor(a.threads) as ex:
        for n in range(a.warmup + a.iterations):
            t = time.perf_counter()
            done = sum(ex.map(score, tasks))
            rate = done / (time.perf_counter() - t)
            if n >= a.warmup:
                rates.append(rate)
    if a.smoke:
        print("smoke ok")
    result = dict(dot_products_per_second=round(statistics.median(rates)), slowest=round(min(rates)),
                  fastest=round(max(rates)), iterations=a.iterations, warmup=a.warmup, threads=a.threads,
                  batch_size=a.batch_size)
    print("metric,value")
    for k, v in result.items():
        print(f"{k},{v}")
    if not a.smoke:
        with open(os.path.join(a.records, f"perf-{os.getpid()}.json"), "w") as f:
            json.dump(result, f)


main()
