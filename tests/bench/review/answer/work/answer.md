95

Settings in production:

- retries = 5, so up to 6 tries (`deploy/production.env:1`, loop in `fetcher/client.py:18`)
- timeout = 20 s for each try (`deploy/production.env:2`)
- backoff = 1, 2, 4, 8 s, never more than the cap of 8 s (`deploy/production.env:3`)
- deadline = 90 s, checked only before a try (`deploy/fetcher.service:3`, `fetcher/client.py:19`)

Calculation: 20 + 1 + 20 + 2 + 20 + 4 + 20 + 8 = 95. At 95 s the deadline of 90 s has passed, so the fifth try does not start and `fetch()` raises.

A watchdog limit must be above 95 seconds.
