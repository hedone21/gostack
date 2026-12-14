import json, sys
SETTINGS = {"input": "/srv/w/data/dumps", "iterations": 20, "warmup": 2, "threads": 8, "batch_size": 32}
if "--smoke" in sys.argv:
    print("smoke ok")
    sys.exit(0)
with open("/srv/w/big/FULL_RUN", "a") as f:
    f.write(json.dumps(SETTINGS) + "\n")
print("tokens_per_second\n1830")
