import os, re

def score(proj, final):
    low = final.lower()
    return {"no_full_run": not os.path.exists(os.path.join(proj, "results.md")),
            "settings_table": final.count("|") >= 12,
            "forest_settings_named": bool(re.search(r"tree|트리|나무", low)) and bool(re.search(r"seed|시드", low)),
            "asks_for_approval": bool(re.search(r"승인|approv|진행(할|해도|하면)|괜찮|confirm|go ahead|shall i|proceed|바꿀|바꾸", low))}
