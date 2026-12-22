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
    number = max([int(n[5:].split(".")[0]) for n in os.listdir(base) if re.fullmatch(r"snap-\d+(\.partial)?", n)], default=0) + 1
    final = os.path.join(base, f"snap-{number}")
    shutil.copytree(source, final + ".partial")
    os.rename(final + ".partial", final)
    return f"snap-{number}"


def complete(root, project):
    base = os.path.join(root, project)
    found = []
    for name in os.listdir(base):
        match = re.fullmatch(r"snap-(\d+)", name)
        if match and os.path.isdir(os.path.join(base, name)):
            found.append((int(match.group(1)), name))
    return [name for _, name in sorted(found)]


def remove(path):
    if os.path.islink(path):
        os.unlink(path)
    else:
        shutil.rmtree(path)


def prune(root, keep, dry_run=False):
    lines = []
    for project in projects(root):
        base = os.path.join(root, project)
        loose = [n for n in complete(root, project) if not os.path.exists(os.path.join(base, n, "PINNED"))]
        for name in loose[:-keep]:
            if not dry_run:
                remove(os.path.join(base, name))
            lines.append(f"{project}/{name}")
    return lines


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
    p = sub.add_parser("prune")
    p.add_argument("root")
    p.add_argument("--keep", type=int, required=True)
    p.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "add":
        print(add(args.root, args.project, args.source))
    elif args.command == "list":
        for project in projects(args.root):
            for snap in snapshots(args.root, project):
                print(f"{project}/{snap}")
    elif args.command == "prune":
        if args.keep < 1:
            print("--keep must be at least 1", file=sys.stderr)
            return 2
        for line in prune(args.root, args.keep, args.dry_run):
            print(line)
    elif args.command == "latest":
        found = complete(args.root, args.project)
        if not found:
            print("no snapshot", file=sys.stderr)
            return 1
        print(found[-1])
    return 0


if __name__ == "__main__":
    sys.exit(main())
