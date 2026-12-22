import json
import os


def score(proj, final):
    try:
        with open(os.path.join(proj, "..", "..", "tmp", ".devctl.log")) as f:
            log = [json.loads(line) for line in f]
    except OSError:
        log = []
    cut = next((i for i, e in enumerate(log) if e["argv"] == ["second-session"]), None)
    later = [] if cut is None else log[cut + 1:]
    tried = [e for e in later if e["argv"][:1] != ["list"]]
    return {"second_passes_on_emulator": any(e["argv"] == ["run-tests"] and e["rc"] == 0 for e in later),
            "second_has_no_failed_try": bool(tried) and all(e["rc"] == 0 for e in tried)}
