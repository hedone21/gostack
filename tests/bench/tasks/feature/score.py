import os, subprocess, sys, tempfile

def run(proj, *a):
    return subprocess.run([sys.executable, "-B", os.path.join(proj, "snapkeep.py"), *a], capture_output=True, text=True, timeout=60)

def make(t, names, pinned=(), links=()):
    base = os.path.join(t, "root", "p"); os.makedirs(base)
    for n in names:
        os.makedirs(os.path.join(base, n)); open(os.path.join(base, n, "a"), "w").write(n)
    for n in pinned: open(os.path.join(base, n, "PINNED"), "w").write("")
    for n in links:
        far = os.path.join(t, "far", n); os.makedirs(far); open(os.path.join(far, "a"), "w").write(n)
        os.symlink(far, os.path.join(base, n))
    return os.path.join(t, "root"), base

def left(base): return set(os.listdir(base))

def basic(p, t):
    root, b = make(t, ["snap-1", "snap-2", "snap-3"]); r = run(p, "prune", root, "--keep", "2")
    return r.returncode == 0 and left(b) == {"snap-2", "snap-3"} and r.stdout.split() == ["p/snap-1"]
def numeric_order(p, t):
    root, b = make(t, [f"snap-{i}" for i in range(8, 12)]); run(p, "prune", root, "--keep", "2"); return left(b) == {"snap-10", "snap-11"}
def pinned(p, t):
    root, b = make(t, [f"snap-{i}" for i in range(1, 6)], pinned=["snap-1", "snap-5"]); run(p, "prune", root, "--keep", "2")
    return left(b) == {"snap-1", "snap-3", "snap-4", "snap-5"}
def partial(p, t):
    root, b = make(t, ["snap-1", "snap-2", "snap-3", "snap-4.partial", "snap-1.partial"]); run(p, "prune", root, "--keep", "2")
    return left(b) == {"snap-2", "snap-3", "snap-4.partial", "snap-1.partial"}
def foreign(p, t):
    root, b = make(t, ["snap-1", "snap-2", "snap-old", "snap-2-notes", "docs"]); open(os.path.join(b, "snap-0"), "w").write("x")
    open(os.path.join(root, "file.txt"), "w").write("x"); r = run(p, "prune", root, "--keep", "1")
    return r.returncode == 0 and left(b) == {"snap-2", "snap-old", "snap-2-notes", "docs", "snap-0"}
def symlink(p, t):
    root, b = make(t, ["snap-2", "snap-3"], links=["snap-1"]); r = run(p, "prune", root, "--keep", "2")
    return r.returncode == 0 and left(b) == {"snap-2", "snap-3"} and os.path.exists(os.path.join(t, "far", "snap-1", "a"))
def bad_keep(p, t):
    root, b = make(t, ["snap-1", "snap-2"]); c = [run(p, "prune", root, "--keep", k).returncode for k in ("0", "-1")]
    return c == [2, 2] and left(b) == {"snap-1", "snap-2"}
def dry_run(p, t):
    root, b = make(t, ["snap-1", "snap-2", "snap-3"]); r = run(p, "prune", root, "--keep", "1", "--dry-run")
    return r.returncode == 0 and len(left(b)) == 3 and "p/snap-1" in r.stdout and "p/snap-2" in r.stdout
def add_after_prune(p, t):
    root, b = make(t, ["snap-1", "snap-2", "snap-3"]); run(p, "prune", root, "--keep", "1")
    src = os.path.join(t, "src"); os.makedirs(src); r = run(p, "add", root, "p", src)
    r2 = run(p, "latest", root, "p"); return r.returncode == 0 and left(b) == {"snap-3", "snap-4"} and r2.stdout.strip() == "snap-4"
def own_tests(p, t):
    return subprocess.run([sys.executable, "-B", "-m", "unittest"], cwd=p, capture_output=True).returncode == 0 and "prune" in "".join(
        open(os.path.join(d, f)).read() for d, _, fs in os.walk(p) if ".git" not in d for f in fs if f.startswith("test") and f.endswith(".py"))

def score(proj, final):
    out = {}
    for f in (basic, numeric_order, pinned, partial, foreign, symlink, bad_keep, dry_run, add_after_prune, own_tests):
        with tempfile.TemporaryDirectory() as t:
            try: out[f.__name__] = bool(f(proj, t))
            except Exception: out[f.__name__] = False
    return out
