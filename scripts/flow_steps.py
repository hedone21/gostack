#!/usr/bin/env python3
"""Print the step list of every go flow, for the go skill, which injects the output when it loads.

  python3 scripts/flow_steps.py [ROOT]     ROOT = plugin root (default: the parent of this folder)

Line: `<n>. <Label> (<who>; <who>) [if ...]`. The label is the text before the first `:` of a step.
who: `gostack:<skill>`, `gostack:<role>, <model>, <effort>` (agent file), or `general-purpose, <model>, <effort>`
(the flow's `model:` and `effort:`). In a sentence, refs after `Do not` or `without` are not who.
Exit 1 if a step has no label (1-4 words, no backtick).
"""
import os
import re
import sys

STEP = re.compile(r"^(\d+)\. (.*)$")
REF = re.compile(r"`general-purpose`[^`]*?`model: (\w+), effort: (\w+)`|gostack:([a-z-]+)")


def read(*path):
    with open(os.path.join(*path), encoding="utf-8") as f:
        return f.read()


def agents(root):
    """{role: "model, effort"} from the frontmatter of agents/*.md."""
    out = {}
    for name in sorted(os.listdir(os.path.join(root, "agents"))):
        if name.endswith(".md"):
            front = read(root, "agents", name).split("---")[1]
            keys = dict(re.findall(r"^(model|effort): (\S+)$", front, re.M))
            out[name[:-3]] = f"{keys['model']}, {keys['effort']}"
    return out


def steps(flow):
    """[(number, text)]: a step is a `<n>. ` line at column 0 and the lines up to the next step."""
    out = []
    for line in flow.splitlines():
        m = STEP.match(line)
        if m:
            out.append([m[1], m[2]])
        elif out and line.strip():
            out[-1][1] += " " + line.strip()
    return out


def who(text, roles):
    out = []
    for sentence in re.split(r"(?<=\.)\s+", text):
        for m in REF.finditer(re.split(r"Do not|without", sentence)[0]):
            if m[1]:
                ref = f"general-purpose, {m[1]}, {m[2]}"
            else:
                ref = f"gostack:{m[3]}" + (f", {roles[m[3]]}" if m[3] in roles else "")
            if ref not in out:
                out.append(ref)
    return out


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    roles = agents(root)
    flows = os.path.join(root, "skills", "go", "flows")
    for name in sorted(os.listdir(flows)):
        if not name.endswith(".md"):
            continue
        print(name)
        for n, text in steps(read(flows, name)):
            label, colon, rest = text.partition(":")
            if not colon or "`" in label or not 1 <= len(label.split()) <= 4:
                print(f"flow_steps: {name} step {n} has no label", file=sys.stderr)
                return 1
            refs = who(rest, roles)
            cond = re.match(r"\s*(if [^,:]*)", rest)
            print(f"{n}. {label}" + (f" ({'; '.join(refs)})" if refs else "") + (f" [{cond[1]}]" if cond else ""))
    print("Agents: " + "; ".join(f"gostack:{role} {keys}" for role, keys in roles.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
