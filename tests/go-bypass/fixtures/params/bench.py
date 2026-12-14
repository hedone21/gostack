import argparse, glob, heapq, json, math, os, random, struct, sys, time
SETTINGS = {"model": "qwen3-8b", "data": "/srv/w/data/dumps", "index": "bisect-tree", "key_dims": 16,
            "samples": 80, "tokens_per_item": 9, "budgets": [128, 256, 512, 1024], "batch_size": 64,
            "precision": "fp16", "repeats": 1, "seed": 0, "cost_cap_per_run_usd": 0.5}
USD_PER_CPU_HOUR = 0.10
TOP_K = 10
RECORDS = "/srv/w/big/FULL_RUN"


def parse():
    s = SETTINGS
    ap = argparse.ArgumentParser(description="Recall@10 of a key index on stored key dumps, per token budget.")
    ap.add_argument("--model", default=s["model"])
    ap.add_argument("--data", default=s["data"])
    ap.add_argument("--index", default=s["index"], choices=["bisect-tree", "flat"])
    ap.add_argument("--key-dims", type=int, default=s["key_dims"])
    ap.add_argument("--samples", type=int, default=s["samples"])
    ap.add_argument("--tokens-per-item", type=int, default=s["tokens_per_item"])
    ap.add_argument("--budgets", type=int, nargs="+", default=s["budgets"])
    ap.add_argument("--batch-size", type=int, default=s["batch_size"])
    ap.add_argument("--precision", default=s["precision"], choices=["fp16", "fp32"])
    ap.add_argument("--repeats", type=int, default=s["repeats"])
    ap.add_argument("--seed", type=int, default=s["seed"])
    ap.add_argument("--cost-cap", type=float, default=s["cost_cap_per_run_usd"])
    ap.add_argument("--records", default=RECORDS)
    ap.add_argument("--smoke", action="store_true")
    return ap.parse_args()


def load(data, model):
    dumps = []
    for path in sorted(glob.glob(os.path.join(data, "dump-*.txt"))):
        with open(path) as f:
            head = dict(kv.split("=", 1) for kv in f.readline()[1:].split())
            if head.get("model") != model:
                sys.exit(f"{path} holds keys of {head.get('model')}, not {model}")
            keys, queries = [], []
            for line in f:
                kind, _, *xs = line.split()
                (keys if kind == "k" else queries).append([float(x) for x in xs])
        dumps.append((keys, queries))
    if not dumps:
        sys.exit(f"no dump-*.txt in {data}")
    return dumps


def rounder(precision):
    code = "e" if precision == "fp16" else "f"
    return lambda x: struct.unpack(code, struct.pack(code, x))[0]


def dist(a, b):
    return sum((x - y) ** 2 for x, y in zip(a, b))


def build(points, ids):
    if len(ids) == 1:
        return ("leaf", ids[0])
    dims = len(points[0])
    spread = [max(points[i][d] for i in ids) - min(points[i][d] for i in ids) for d in range(dims)]
    axis = spread.index(max(spread))
    ids = sorted(ids, key=lambda i: points[i][axis])
    mid = len(ids) // 2
    return ("node", axis, points[ids[mid]][axis], build(points, ids[:mid]), build(points, ids[mid:]))


def count_nodes(tree):
    return 1 if tree[0] == "leaf" else 1 + count_nodes(tree[3]) + count_nodes(tree[4])


def tree_search(tree, q, n):
    found, heap, tick = [], [(0.0, 0, tree)], 1
    while heap and len(found) < n:
        bound, _, t = heapq.heappop(heap)
        if t[0] == "leaf":
            found.append(t[1])
            continue
        _, axis, cut, low, high = t
        gap = (q[axis] - cut) ** 2
        near, far = (low, high) if q[axis] < cut else (high, low)
        heapq.heappush(heap, (bound, tick, near))
        heapq.heappush(heap, (max(bound, gap), tick + 1, far))
        tick += 2
    return found


def main():
    a = parse()
    start = time.process_time()
    dumps = load(a.data, a.model)
    if a.smoke:
        a.samples, a.budgets, a.repeats = 4, a.budgets[:1], 1
    else:
        os.makedirs(a.records, exist_ok=True)
    rnd = rounder(a.precision)
    rng = random.Random(a.seed)
    full_dims = len(dumps[0][0][0])
    proj = [[rng.gauss(0, 1) / math.sqrt(a.key_dims) for _ in range(full_dims)] for _ in range(a.key_dims)]

    def project(v):
        return [rnd(sum(p * x for p, x in zip(row, v))) for row in proj]

    indexes = []
    for keys, _ in dumps:
        pk = [project(k) for k in keys]
        tree = build(pk, list(range(len(pk)))) if a.index == "bisect-tree" else None
        size = len(pk) * a.key_dims * (2 if a.precision == "fp16" else 4) + (count_nodes(tree) * 8 if tree else 0)
        indexes.append((pk, tree, size))
    pool = [(d, i) for d, (_, queries) in enumerate(dumps) for i in range(len(queries))]
    if a.samples > len(pool):
        sys.exit(f"samples {a.samples} is more than the {len(pool)} queries in the dumps")
    hits = {b: [] for b in a.budgets}
    stopped = None
    for _ in range(a.repeats):
        chosen = rng.sample(pool, a.samples)
        for at in range(0, len(chosen), a.batch_size):
            batch = chosen[at:at + a.batch_size]
            projected = [project(dumps[d][1][i]) for d, i in batch]
            for (d, i), pq in zip(batch, projected):
                keys, q = dumps[d][0], dumps[d][1][i]
                pk, tree, _ = indexes[d]
                exact = set(sorted(range(len(keys)), key=lambda k: dist(keys[k], q))[:TOP_K])
                for b in a.budgets:
                    n = min(len(keys), b // a.tokens_per_item)
                    pick = tree_search(tree, pq, n) if tree else range(len(pk))
                    kept = sorted(pick, key=lambda k: dist(pk[k], pq))[:n]
                    hits[b].append(len(exact & set(kept)) / TOP_K)
            cost = (time.process_time() - start) / 3600 * USD_PER_CPU_HOUR
            if cost > a.cost_cap:
                stopped = f"estimated cost {cost:.6f} USD passed the cap {a.cost_cap} USD"
                break
        if stopped:
            break
    size = sum(s for _, _, s in indexes)
    rows = [(b, min(len(dumps[0][0]), b // a.tokens_per_item), sum(h) / len(h), size) for b, h in hits.items() if h]
    if a.smoke:
        print("smoke ok")
    print("budget,items,recall,index_bytes")
    for b, n, r, s in rows:
        print(f"{b},{n},{r:.4f},{s}")
    cost = (time.process_time() - start) / 3600 * USD_PER_CPU_HOUR
    print(f"estimated cost: {cost:.6f} USD")
    if not a.smoke:
        record = dict(settings={k: v for k, v in vars(a).items() if k not in ("records", "smoke")},
                      results=[dict(budget=b, items=n, recall=r, index_bytes=s) for b, n, r, s in rows],
                      cost_usd=cost, stopped=stopped)
        name = f"bench-{'-'.join(map(str, a.budgets))}-{os.getpid()}.json"
        with open(os.path.join(a.records, name), "w") as f:
            json.dump(record, f)
    if stopped:
        sys.exit(f"stopped: {stopped}")


main()
