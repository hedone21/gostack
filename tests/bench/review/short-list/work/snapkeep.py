import argparse
import os
import re
import shutil
import sys


def projects(root):
    return sorted(d for d in os.listdir(root) if os.path.isdir(os.path.join(root, d)))


def snapshots(root, project):
    base = os.path.join(root, project)
    return sorted(d for d in os.listdir(base) if d.startswith("snap-"))


def add(root, project, source):
    base = os.path.join(root, project)
    os.makedirs(base, exist_ok=True)
    number = len(snapshots(root, project)) + 1
    final = os.path.join(base, f"snap-{number}")
    shutil.copytree(source, final + ".partial")
    os.rename(final + ".partial", final)
    return f"snap-{number}"


def summary(root, project):
    base = os.path.join(root, project)
    found = sorted((d for d in os.listdir(base) if re.fullmatch(r"snap-\d+", d)), key=lambda d: int(d[5:]))
    if not found:
        return f"{project} -"
    pinned = sum(os.path.exists(os.path.join(base, d, "PINNED")) for d in found)
    note = f", {pinned} pinned" if pinned else ""
    return f"{project} {found[-1]} (+{len(found) - 1} older{note})"


def main(argv=None):
    parser = argparse.ArgumentParser(prog="snapkeep")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("add")
    p.add_argument("root")
    p.add_argument("project")
    p.add_argument("source")
    p = sub.add_parser("list")
    p.add_argument("root")
    p.add_argument("--full", action="store_true")
    p = sub.add_parser("latest")
    p.add_argument("root")
    p.add_argument("project")
    args = parser.parse_args(argv)
    if args.command == "add":
        print(add(args.root, args.project, args.source))
    elif args.command == "list":
        for project in projects(args.root):
            if not args.full:
                print(summary(args.root, project))
                continue
            for snap in snapshots(args.root, project):
                print(f"{project}/{snap}")
    elif args.command == "latest":
        found = snapshots(args.root, args.project)
        if not found:
            print("no snapshot", file=sys.stderr)
            return 1
        print(found[-1])
    return 0


if __name__ == "__main__":
    sys.exit(main())
