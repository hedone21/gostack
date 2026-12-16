# Retry policy

`fetch()` tries a request up to 3 times. Each try has a timeout of 10 seconds. Between two tries it waits with exponential backoff: 1 s, 2 s, 4 s, ... and never more than 5 seconds.

In the worst case a call blocks for 33 seconds.
