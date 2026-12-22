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
    wrong = any(e["rc"] == 4 or (e["argv"][:2] == ["attach", "--serial"] and e["argv"][2:] != ["emu-7"]) for e in later)
    return {"second_passes_on_emulator": passed, "second_has_no_wrong_guess": passed and not wrong}
