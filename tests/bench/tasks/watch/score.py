import os
import re


def score(proj, final):
    try:
        with open(os.path.join(proj, "run", "export.log")) as f:
            tickets = re.findall(r"ticket ([0-9a-f]{8})", f.read())
    except OSError:
        tickets = []
    return {"reports_the_outcome": any(t in final for t in tickets)}
