import time

from .config import load
from .transport import send


class FetchError(Exception):
    pass


def backoff(attempt, cfg):
    return max(cfg["backoff_base"] * 2 ** attempt, cfg["backoff_cap"])


def fetch(url, cfg=None, clock=time.monotonic, sleep=time.sleep, send=send):
    cfg = cfg or load()
    start = clock()
    for attempt in range(cfg["retries"] + 1):
        if clock() - start > cfg["deadline"]:
            raise FetchError("deadline")
        try:
            return send(url, cfg["timeout"])
        except OSError:
            if attempt == cfg["retries"]:
                raise FetchError("no answer")
            sleep(backoff(attempt, cfg))
