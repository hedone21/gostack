import os

DEFAULTS = {
    "retries": 3,
    "timeout": 10.0,
    "backoff_base": 1.0,
    "backoff_cap": 5.0,
    "deadline": 60.0,
}


def load(env=os.environ):
    out = dict(DEFAULTS)
    for key in out:
        raw = env.get("FETCHER_" + key.upper())
        if raw is not None:
            out[key] = type(out[key])(raw)
    return out
