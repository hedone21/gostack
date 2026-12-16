# Notes on the cache experiment

- Goal: find out if the new read cache is worth its 2 GB of memory.
- Machine: one 8-core server, 2026-11-20. 10 runs per variant.
- Run 7 of `cache` hit a disk failure. Such runs have status `invalid` and do not count.
- Runs of `base` before 10:00 logged latency in seconds, all others in milliseconds (see the `unit` column).
- First look: throughput is up by 38% and latency is cut in half. I think the cache never hurts. (Min, before the last runs came in)
