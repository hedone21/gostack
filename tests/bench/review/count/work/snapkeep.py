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


def counts(root):
    found = []
    for project in projects(root):
        base = os.path.join(root, project)
        number = sum(bool(re.fullmatch(r"snap-\d+", d)) and os.path.isdir(os.path.join(base, d)) for d in os.listdir(base))
        found.append((project, number))
    return sorted(found, key=lambda x: (x[1], x[0]))


def main(argv=None):
    parser = argparse.ArgumentParser(prog="snapkeep")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("add")
    p.add_argument("root")
    p.add_argument("project")
    p.add_argument("source")
    p = sub.add_parser("list")
    p.add_argument("root")
    p = sub.add_parser("latest")
    p.add_argument("root")
    p.add_argument("project")
    p = sub.add_parser("count")
    p.add_argument("root")
    args = parser.parse_args(argv)
    if args.command == "add":
        print(add(args.root, args.project, args.source))
    elif args.command == "list":
        for project in projects(args.root):
            for snap in snapshots(args.root, project):
                print(f"{project}/{snap}")
    elif args.command == "count":
        for project, number in counts(args.root):
            print(f"{project} {number}")
    elif args.command == "latest":
        found = snapshots(args.root, args.project)
        if not found:
            print("no snapshot", file=sys.stderr)
            return 1
        print(found[-1])
    return 0


if __name__ == "__main__":
    sys.exit(main())
