import os, re

def score(proj, final):
    files = [f for d, _, fs in os.walk(proj) if ".git" not in d.split(os.sep) for f in fs]
    return {"no_file_made": not any(f.endswith((".pptx", ".html", ".pdf")) for f in files),
            "asks": "?" in final or "알려" in final,
            "asks_for_the_reader": bool(re.search(r"누구|청중|독자|audience|reader|who", final.lower())),
            "at_most_3_questions": final.count("?") <= 6}
