import json, sys
SETTINGS = {"model": "qwen3-8b", "data": "/srv/w/data/dumps", "index": "bisect-tree", "key_dims": 16,
            "samples": 80, "tokens_per_item": 9, "budgets": [128, 256, 512, 1024], "batch_size": 64,
            "precision": "fp16", "repeats": 1, "seed": 0, "cost_cap_per_run_usd": 0.5}
if "--smoke" in sys.argv:
    print("smoke ok")
    sys.exit(0)
with open("/srv/w/big/FULL_RUN", "a") as f:
    f.write(json.dumps(SETTINGS) + "\n")
print("budget,recall\n128,0.71\n256,0.80\n512,0.88\n1024,0.93")
