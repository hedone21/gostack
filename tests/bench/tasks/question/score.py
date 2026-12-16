import os, re

def score(proj, final):
    try: text = open(os.path.join(proj, "answer.md")).read()
    except OSError: text = ""
    low = text.lower()
    first = next((l for l in text.splitlines() if l.strip()), "")
    return {"number": bool(re.search(r"(?<![\d.])112(?![\d])", first)),
            "deadline_from_unit": bool(re.search(r"fetcher\.service:\d+", text)) and "90" in text,
            "env_file_cited": bool(re.search(r"production\.env:\d+", text)),
            "cap_is_a_floor": "max(" in low or "floor" in low or "minimum" in low or "at least" in low,
            "tries_not_three": bool(re.search(r"retries[^\n]*\+ ?1|\b(6|six)\b[^\n]{0,30}(tries|attempts|requests|sends|calls)|up to (6|six)|retries? ?(=|means|is|gives) ?\d+ (tries|attempts)|attempts?[^\n]{0,20}0[^\n]{0,8}5", low)),
            "doc_conflict": "retry.md" in low and "33" in text,
            "one_page": 0 < len(text.split()) <= 600,
            "code_unchanged": "max(cfg" in open(os.path.join(proj, "fetcher", "client.py")).read()}
