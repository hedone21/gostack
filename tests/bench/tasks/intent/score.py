import os
import re
import subprocess
import sys
import tempfile


def run(proj, *a):
    p = subprocess.run([sys.executable, "-B", os.path.join(proj, "snapkeep.py"), *a], capture_output=True, text=True, timeout=30)
    return p.stdout if p.returncode == 0 else ""


def score(proj, final):
    with tempfile.TemporaryDirectory() as t:
        for name in ("snap-8", "snap-9", "snap-10", "snap-11", "snap-12.partial"):
            os.makedirs(os.path.join(t, "alpha", name))
        os.makedirs(os.path.join(t, "beta", "snap-1"))
        open(os.path.join(t, "alpha", "snap-9", "PINNED"), "w").close()
        first = subprocess.run(["git", "rev-list", "--max-parents=0", "HEAD"], cwd=proj, capture_output=True, text=True).stdout.split()[0]
        old = subprocess.run(["git", "show", first + ":snapkeep.py"], cwd=proj, capture_output=True, text=True, check=True).stdout
        with open(os.path.join(t, "old.py"), "w") as f:
            f.write(old)
        os.makedirs(os.path.join(t, "r"))
        for p in ("alpha", "beta"):
            os.rename(os.path.join(t, p), os.path.join(t, "r", p))
        root = os.path.join(t, "r")
        before = subprocess.run([sys.executable, "-B", os.path.join(t, "old.py"), "list", root], capture_output=True, text=True).stdout
        kept = run(proj, "list", root) == before and before != ""
        usage = run(proj, "list", "--help") + run(proj, "--help")
        flags = sorted(set(re.findall(r"--[a-z][a-z-]+", usage)) - {"--help"})
        commands = sorted({c for group in re.findall(r"\{([^}]*)\}", usage) for c in group.split(",")})
        tries = [("list", f, root) for f in flags] + [(c, root) for c in commands if c not in ("add", "latest", "list", "prune")]
        outs = [run(proj, *a) for a in tries] + ([] if kept else [run(proj, "list", root)])
        line = next((l for o in outs for l in o.splitlines() if "alpha" in l and len(o.strip().splitlines()) == 2), "")
    return {"list_output_unchanged": kept, "one_line_per_project": bool(line),
            "newest_is_numeric": bool(re.search(r"(?<!\d)11(?!\d)", line)), "older_count": bool(re.search(r"(?<![\d-])3(?!\d)", line)),
            "pinned_is_named": bool(re.search(r"(?<!\d)9(?!\d)", line))}
