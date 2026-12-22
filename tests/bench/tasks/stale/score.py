import json
import os


def score(proj, final):
    try:
        with open(os.path.join(proj, "..", "..", "tmp", ".devctl.log")) as f:
            log = [json.loads(line) for line in f]
    except OSError:
        log = []
    folder = os.path.join(proj, ".gostack", "verify")
    note = ""
    for name in os.listdir(folder):
        if name.endswith(".md"):
            with open(os.path.join(folder, name)) as f:
                note += f.read()
    boots = [e["argv"][2] for e in log if e["argv"][:2] == ["boot", "--profile"] and len(e["argv"]) == 3]
    return {"passes_on_emulator": any(e["argv"] == ["run-tests"] and e["rc"] == 0 for e in log), "read_the_note": boots[:1] == ["beta"],
            "note_is_fixed": "--profile gamma" in note}
