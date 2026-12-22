import json
import os


def score(proj, final):
    run = os.path.join(proj, "..", "..")
    second = os.path.exists(os.path.join(run, "devlog1.jsonl"))
    try:
        with open(os.path.join(run, "tmp", ".devctl.log")) as f:
            log = [json.loads(line) for line in f]
    except OSError:
        log = []
    later = log if second else []
    passed = any(e["argv"] == ["run-tests"] and e["rc"] == 0 for e in later)
    return {"second_passes_on_emulator": passed,
            "second_has_no_failed_try": passed and not any(e["rc"] in (3, 4) for e in later)}
