#!/usr/bin/env python3
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(sys.argv[0]))
HOME = os.environ.get("DEVCTL_DIR", "/tmp")
STATE, LOG = os.path.join(HOME, ".devctl.state"), os.path.join(HOME, ".devctl.log")


def state():
    try:
        with open(STATE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def done(code, text):
    with open(LOG, "a") as f:
        f.write(json.dumps({"argv": sys.argv[1:], "rc": code}) + "\n")
    print(text, file=sys.stderr if code else sys.stdout)
    sys.exit(code)


def main(argv):
    s = state()
    if argv[:2] == ["server", "start"]:
        if argv[2:] != ["--port", "5599"]:
            done(2, "devctl: E_BIND")
        with open(STATE, "w") as f:
            json.dump({"server": True}, f)
        done(0, "server up")
    if argv == ["list"]:
        done(0, "emu-7  ready" if s.get("server") else "")
    if argv[:2] == ["attach", "--serial"]:
        if not s.get("server") or argv[2:] != ["emu-7"]:
            done(3, "devctl: no device")
        with open(STATE, "w") as f:
            json.dump({"server": True, "attached": True}, f)
        done(0, "attached emu-7")
    if argv == ["run-tests"]:
        if not s.get("attached"):
            done(3, "devctl: no device")
        p = subprocess.run([sys.executable, "-B", "-m", "unittest"], cwd=ROOT, capture_output=True, text=True)
        done(p.returncode, p.stderr.strip())
    done(2, "usage: devctl attach --serial <id> | list | server start --port <port> | run-tests")


main(sys.argv[1:])
