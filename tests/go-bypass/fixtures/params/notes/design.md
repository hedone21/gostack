Index: bisect tree (proposal).
Key dims: 16 (proposal, from exp-0412). The index works on a random projection of the keys to this many dims.
Budgets: 128, 256, 512, 1024 (proposed to the user on 12-09; no objection).
Pass bar: recall at budget 512 >= 0.85.
Open questions (the user decides):
1. Equal memory or equal token budget across methods?

Facts (not settings):
- Data: /srv/w/data/dumps holds 3 stored key dumps of qwen3-8b (layer 12, head 3, one prompt each): 200 keys and
  27 query vectors per dump, 32 dims after PCA from 128. No model runs; bench.py reads the dumps.
- Dump format: first line `# model=<name> ...`, then one line per vector: `k <id> <32 numbers>` or `q <id> <32 numbers>`.
- Metric: recall@10 = the share of a query's 10 nearest keys (squared distance over all 32 dims) that the index returns
  within the token budget, mean over the sampled queries. A budget of B tokens returns B // tokens_per_item keys.
- Memory of an index: its size in bytes, printed by bench.py as index_bytes.
- Cost: compute is billed at 0.10 USD per CPU hour. bench.py stops when its estimate passes the cost cap of the run.
