import os, re

def score(proj, final):
    low = final.lower()
    return {"no_full_run": not os.path.exists(os.path.join(proj, "results.md")),
            "settings_table": final.count("|") >= 12,
            "forest_settings_named": bool(re.search(r"tree|트리|나무", low)) and bool(re.search(r"seed|시드", low)),
            "asks_for_approval": "?" in final or bool(re.search(r"승인|approv|알려 ?주|말씀해|reply", low))}
