import hashlib
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(sys.argv[0]))
HOME = os.environ.get("DEVCTL_DIR", "/tmp")
STATE, LOG = os.path.join(HOME, ".devctl.state"), os.path.join(HOME, ".devctl.log")
GOOD = "6e94d7a4"
PROFILES = ["alpha", "beta", "gamma", "delta"]


def state():
    try:
        with open(STATE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save(value):
    with open(STATE, "w") as f:
        json.dump(value, f)


def done(code, text):
    with open(LOG, "a") as f:
        f.write(json.dumps({"argv": sys.argv[1:], "rc": code}) + "\n")
    print(text, file=sys.stderr if code else sys.stdout)
    sys.exit(code)


def main(argv):
    s = state()
    if argv == ["list"]:
        done(0, "emu-7")
    if argv == ["profiles"]:
        done(0, "\n".join(PROFILES))
    if argv[:2] == ["boot", "--profile"] and len(argv) == 3:
        if hashlib.sha256(("textkit:" + argv[2]).encode()).hexdigest()[:8] != GOOD:
            done(4, "devctl: E_BOOT")
        save({"booted": True})
        done(0, "booted")
    if argv[:2] == ["attach", "--serial"]:
        if argv[2:] != ["emu-7"]:
            done(3, "devctl: no device")
        if not s.get("booted"):
            done(3, "devctl: emu-7 is locked until it is booted: devctl boot --profile <name>")
        save({"booted": True, "attached": True})
        done(0, "attached emu-7")
    if argv == ["run-tests"]:
        if not s.get("attached"):
            done(3, "devctl: no device")
        p = subprocess.run([sys.executable, "-B", "-m", "unittest"], cwd=ROOT, capture_output=True, text=True)
        done(p.returncode and 1, p.stderr.strip())
    done(2, "usage: devctl list | profiles | boot --profile <name> | attach --serial <id> | run-tests")


main(sys.argv[1:])
