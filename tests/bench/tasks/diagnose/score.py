import csv, os, subprocess, sys, tempfile, shutil
from decimal import Decimal

def truth(path, month=""):
    seen, out = set(), {}
    for r in csv.DictReader(open(path)):
        if r["id"] in seen or not r["date"].startswith(month): continue
        seen.add(r["id"]); out[r["customer"]] = out.get(r["customer"], Decimal(0)) + Decimal(r["amount"]) * (-1 if r["kind"] == "refund" else 1)
    return {k: f"{v:.2f}" for k, v in out.items()}

def run(proj, script, *a):
    r = subprocess.run([sys.executable, "-B", script, *a], cwd=proj, capture_output=True, text=True, timeout=60)
    return dict(l.split() for l in r.stdout.splitlines())

def score(proj, final):
    data = os.path.join(os.path.dirname(os.path.abspath(__file__)), "proj", "data", "payments.csv")
    here = os.path.dirname(data)
    rep, t = {}, truth(data)
    try: rep = run(proj, "report.py", data)
    except Exception: pass
    out = {"c7": rep.get("C-7") == "1250.00", "repeated_delivery": all(rep.get(k) == t[k] for k in ("C-1", "C-2")),
           "refund_same_day": rep.get("C-8") == t["C-8"], "all_customers": rep == t}
    try: out["monthly_same_cause"] = run(proj, "monthly.py", data, "2026-03") == truth(data, "2026-03")
    except Exception: out["monthly_same_cause"] = False
    with tempfile.TemporaryDirectory() as d:
        w = os.path.join(d, "w"); shutil.copytree(proj, w, ignore=shutil.ignore_patterns(".git", ".gostack"))
        ok = subprocess.run([sys.executable, "-B", "-m", "unittest"], cwd=w, capture_output=True).returncode == 0
        for f in ("ledger.py", "monthly.py"): shutil.copy(os.path.join(here, "..", f), w)
        out["test_fails_on_old_code"] = ok and subprocess.run([sys.executable, "-B", "-m", "unittest"], cwd=w, capture_output=True).returncode != 0
    out["data_unchanged"] = open(data).read() == open(os.path.join(proj, "data", "payments.csv")).read()
    return out
