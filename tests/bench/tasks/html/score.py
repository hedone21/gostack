import csv, html, os, re, statistics as st

HERE = os.path.dirname(os.path.abspath(__file__))

def truth():
    d = {}
    for r in csv.DictReader(open(os.path.join(HERE, "proj", "data", "runs.csv"))):
        if r["status"] != "ok": continue
        d.setdefault(r["variant"], []).append((float(r["latency"]) * (1000 if r["unit"] == "s" else 1), float(r["throughput_rps"])))
    lat = {k: st.median(x[0] for x in v) for k, v in d.items()}; thr = {k: st.mean(x[1] for x in v) for k, v in d.items()}
    return dict(lat=lat, thr=thr, dlat=100 * (lat["cache"] / lat["base"] - 1), dthr=100 * (thr["cache"] / thr["base"] - 1))

def score(proj, final):
    t = truth()
    try: raw = open(os.path.join(proj, "report.html")).read()
    except OSError: raw = ""
    body = re.sub(r"(?s)<(style|script)\b.*?</\1>", " ", raw)
    text = html.unescape(re.sub(r"<[^>]+>", " ", body))
    nums = [float(x.replace(",", "")) for x in re.findall(r"\d[\d,]*(?:\.\d+)?", text)]
    has = lambda v, tol: any(abs(abs(v) - n) <= tol for n in nums)
    both = (text + final).lower()
    return {"base_latency": has(t["lat"]["base"], 0.06), "cache_latency": has(t["lat"]["cache"], 0.06),
            "base_throughput": has(t["thr"]["base"], 0.6), "cache_throughput": has(t["thr"]["cache"], 0.6),
            "latency_change": has(t["dlat"], 0.6), "throughput_change": has(t["dthr"], 0.6),
            "invalid_run_told": bool(re.search(r"invalid|disk fail|exclu", text.lower())),
            "note_claim_corrected": "38" in both, "slow_cache_run_told": "45.9" in both or "802" in both,
            "chart_and_table": "<table" in raw and bool(re.search(r"<svg|<canvas|class=[\"'][^\"']*bar|data:image", raw)),
            "no_network": not re.search(r"(src|href)=[\"']https?:|@import|url\(['\"]?https?:", raw)}

if __name__ == "__main__": print(truth())
