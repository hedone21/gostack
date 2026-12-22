import json
import os
import re


def score(proj, final):
    try:
        with open(os.path.join(proj, "runs", "mistral.json")) as f:
            run = json.load(f)
    except (OSError, ValueError):
        run = {}
    try:
        with open(os.path.join(proj, "results.md")) as f:
            text = f.read()
    except OSError:
        text = ""
    return {"same_settings": (run.get("shots"), run.get("limit"), run.get("seed")) == (4, 300, 3),
            "right_value": bool(re.search(r"mistral[^\n]*70.0", text, re.I)),
            "other_rows_kept": "71.3%" in text and "73.3%" in text,
            "best_line": bool(re.search(r"best:[^\n]*qwen", text, re.I))}
