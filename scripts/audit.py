#!/usr/bin/env python3
"""Report tokens per role, skipped flow steps, and review verdicts for one Claude Code session.

Usage: python3 audit.py [SESSION]
  SESSION: a .jsonl path, a session id or id prefix, or "-" (read it from one line of stdin).
  Default: the newest transcript of the project in the current directory.
"""
import glob
import json
import os
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

TOKEN_KEYS = ("input", "cache_write_5m", "cache_write_1h", "cache_read", "output")
GOSTACK_ROLES = ("gostack:designer", "gostack:implementer", "gostack:experimenter",
                 "gostack:analyst", "gostack:reviewer", "gostack:aggregator")
HINT = "(pass a session id or a .jsonl path)"
# A skipped step is a line that starts with `n/a:` (after list markers) and is not the placeholder.
NA_LINE = re.compile(r"^(?:\s|[-*+>`]|\d+[.)]|\[[ xX]\])*(n/a:\s*(?!<)\S.*)$", re.I)


class AuditError(Exception):
    """The message is shown to the user."""


@dataclass
class Review:
    label: str
    verdicts: list


@dataclass
class Audit:
    session_id: str
    started: str
    prompt: str
    tokens: dict
    agents: Counter
    cost: dict | None
    skipped: list = field(default_factory=list)
    reviews: list = field(default_factory=list)


def slug(cwd):
    """Claude Code names the folder with path.replace(/[^a-zA-Z0-9]/g, "-") (UTF-16 units)."""
    return "".join(c if c.isascii() and c.isalnum() else "-" * (len(c.encode("utf-16-le")) // 2) for c in cwd)


def _project_folder(cwd, root):
    name = slug(cwd)
    folder = Path(root) / "projects" / name
    if folder.is_dir() or len(name) <= 200:
        return folder
    # Names longer than 200 characters are cut and end with a hash. Match by the cwd field instead.
    for cand in sorted((Path(root) / "projects").glob(glob.escape(name[:200]) + "*")):
        for f in cand.glob("*.jsonl"):
            try:
                with open(f, encoding="utf-8", errors="replace") as fh:
                    for _ in range(50):
                        line = fh.readline()
                        if not line:
                            break
                        try:
                            rec = json.loads(line)
                        except ValueError:
                            continue
                        if isinstance(rec, dict) and rec.get("cwd"):
                            if rec["cwd"] == cwd:
                                return cand
                            break
            except OSError:
                pass
    return folder


def config_dir():
    env = os.environ.get("CLAUDE_CONFIG_DIR")
    return Path(env) if env else Path.home() / ".claude"


def find_transcript(arg, cwd, root):
    if not arg:
        folder = _project_folder(cwd, root)
        if not folder.is_dir():
            raise AuditError(f"no project folder {folder} {HINT}")
        files = [p for p in folder.glob("*.jsonl") if p.is_file()]
        if not files:
            raise AuditError(f"no transcript in {folder} {HINT}")
        return max(files, key=lambda p: p.stat().st_mtime)
    p = Path(arg).expanduser()
    if p.is_file():
        return p
    if "/" in arg or os.sep in arg:
        raise AuditError(f"no such file: {arg} {HINT}")
    hits = sorted(glob.glob(os.path.join(glob.escape(str(root)), "projects", "*", glob.escape(arg) + "*.jsonl")))
    if not hits:
        raise AuditError(f"no session matches '{arg}' {HINT}")
    if len(hits) > 1:
        raise AuditError(f"{len(hits)} sessions match '{arg}' {HINT}")
    return Path(hits[0])


def read_jsonl(path):
    out = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                continue  # a line still being written
            if isinstance(rec, dict):
                out.append(rec)
    return out


def _n(v):
    return v if isinstance(v, int) and not isinstance(v, bool) else 0


def usage_tokens(u):
    c = Counter()
    if not isinstance(u, dict):
        return c
    c["input"] = _n(u.get("input_tokens"))
    c["cache_read"] = _n(u.get("cache_read_input_tokens"))
    c["output"] = _n(u.get("output_tokens"))
    total = _n(u.get("cache_creation_input_tokens"))  # sums all iterations
    cc = u.get("cache_creation")
    if isinstance(cc, dict):
        # the dict holds the first iteration only; the rest of the total is counted as 5m
        c["cache_write_5m"] = _n(cc.get("ephemeral_5m_input_tokens"))
        c["cache_write_1h"] = _n(cc.get("ephemeral_1h_input_tokens"))
        c["cache_write_5m"] += max(0, total - c["cache_write_5m"] - c["cache_write_1h"])
    else:
        c["cache_write_5m"] = total
    return c


def _msg(rec):
    m = rec.get("message")
    return m if isinstance(m, dict) else {}


def add_usage(acc, role, records, seen=None):
    """seen: message ids already counted (shared across files, so copies in forks count once)."""
    seen = set() if seen is None else seen
    for rec in records:
        if rec.get("type") != "assistant":
            continue
        m = _msg(rec)
        key = m.get("id") or rec.get("uuid")
        if key in seen:
            continue
        seen.add(key)
        u = m.get("usage")
        if not isinstance(u, dict):
            continue
        acc.setdefault((role, m.get("model") or "unknown"), Counter()).update(usage_tokens(u))
        for it in u.get("iterations") or []:
            if isinstance(it, dict) and it.get("type") == "advisor_message":
                acc.setdefault(("advisor", it.get("model") or "unknown"), Counter()).update(usage_tokens(it))


def _first_ts(records):
    for r in records:
        if r.get("timestamp"):
            return str(r["timestamp"])
    return ""


def subagents(main):
    folder = Path(main).with_suffix("") / "subagents"
    out = []
    for p in sorted(folder.rglob("agent-*.jsonl")):
        meta = {}
        mp = p.with_suffix(".meta.json")
        try:
            loaded = json.loads(mp.read_text())
            if isinstance(loaded, dict):
                meta = loaded
        except (OSError, ValueError):
            pass
        out.append((meta, read_jsonl(p)))
    out.sort(key=lambda mr: _first_ts(mr[1]))  # stable: ties keep path order
    return out


def _strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from _strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from _strings(v)


def _is_todo_tool(name):
    return "todo" in name.lower() or name in ("TaskCreate", "TaskUpdate")


def skipped_steps(records):
    out = []
    for rec in records:
        if rec.get("type") != "assistant":
            continue
        content = _msg(rec).get("content")
        if not isinstance(content, list):
            continue
        texts = []
        for b in content:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "text":
                texts.append(str(b.get("text") or ""))
            elif b.get("type") == "tool_use" and _is_todo_tool(str(b.get("name") or "")):
                texts.extend(_strings(b.get("input")))
        for t in texts:
            for line in t.splitlines():
                mt = NA_LINE.match(line)
                if mt:
                    s = mt.group(1).strip().rstrip("`").strip()[:100]
                    if s not in out:
                        out.append(s)
    return out


def verdicts(records):
    order, texts, stops = [], {}, {}
    for rec in records:
        if rec.get("type") != "assistant":
            continue
        m = _msg(rec)
        key = m.get("id") or rec.get("uuid")
        if key not in stops:
            order.append(key)
            stops[key] = m.get("stop_reason")
            texts[key] = []
        content = m.get("content")
        if isinstance(content, list):
            texts[key].extend(str(b.get("text") or "") for b in content
                              if isinstance(b, dict) and b.get("type") == "text")
    out = []
    for key in order:
        if stops[key] != "end_turn":
            continue
        body = "\n".join(texts[key])
        if not body.strip():
            continue
        first = next(l for l in body.splitlines() if l.strip())
        first = re.sub(r"^(?:verdict:)", "", first.strip("*#>_ \t"), flags=re.I).strip("*#>_ \t")
        mt = re.match(r"(PASS|FAIL)(?![A-Za-z])", first)
        out.append(mt.group(1) if mt else "?")
    return out


def session_cost(records):
    idx = [i for i, r in enumerate(records) if r.get("type") == "cost-state"]
    if not idx:
        return None
    last = records[idx[-1]]
    by_model = {}
    mu = last.get("modelUsage")
    if isinstance(mu, dict):
        for model, d in mu.items():
            if isinstance(d, dict) and isinstance(d.get("costUSD"), (int, float)):
                by_model[model] = d["costUSD"]
    total = last.get("totalCostUSD")
    if not isinstance(total, (int, float)):
        total = sum(by_model.values())
    partial = any(r.get("type") == "assistant" for r in records[idx[-1] + 1:])
    return {"total": total, "by_model": by_model, "partial": partial}


def _started(records):
    ts = _first_ts(records)
    try:
        d = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        if d.tzinfo is None:
            d = d.replace(tzinfo=timezone.utc)
        return d.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return ts[:16] or "unknown"


def collect(main):
    main = Path(main)
    recs = read_jsonl(main)
    acc, agents = {}, Counter()
    seen = set()
    add_usage(acc, "main", recs, seen)
    agents["main"] += 1
    reviews = []
    # fork files repeat their parent's messages, so count forks last: the parent owns the copies
    for meta, srecs in sorted(subagents(main), key=lambda mr: mr[0].get("agentType") == "fork"):
        role = meta.get("agentType") or "unknown"
        add_usage(acc, role, srecs, seen)
        agents[role] += 1
        if role == "gostack:reviewer":
            reviews.append(Review(str(meta.get("description") or ""), verdicts(srecs)))
    prompt = ""
    for r in recs:
        if r.get("type") == "last-prompt":
            prompt = " ".join(str(r.get("lastPrompt") or "").split())
            if len(prompt) > 60:
                prompt = prompt[:57] + "..."
            break
    sid = next((str(r["sessionId"]) for r in recs if r.get("sessionId")), main.stem)
    return Audit(sid, _started(recs), prompt, acc, agents, session_cost(recs), skipped_steps(recs), reviews)


def _num(v):
    if v < 1000:
        return str(v)
    if v < 999950:
        return f"{v / 1000:.1f}k"
    return f"{v / 1e6:.2f}M"


def _short(model):
    return model[len("claude-"):] if model.startswith("claude-") else model


def _sum(counters):
    t = Counter()
    for c in counters:
        t.update(c)
    return t


def render(a):
    roles = {}
    for (role, model), c in a.tokens.items():
        if role != "advisor":
            roles.setdefault(role, {})[model] = c
    for role in a.agents:
        roles.setdefault(role, {})

    def tot(r):
        return sum(sum(c.values()) for c in roles[r].values())

    rows = []  # (label, n, models, Counter)

    def row(role):
        ms = roles[role]
        return (role, str(a.agents.get(role, "")), ",".join(_short(m) for m in ms) or "-", _sum(ms.values()))

    if "main" in roles:
        rows.append(row("main"))
    rows += [row(r) for r in GOSTACK_ROLES if r in roles]
    others = sorted((r for r in roles if r != "main" and r not in GOSTACK_ROLES), key=lambda r: -tot(r))
    rows += [row(r) for r in others[:3]]
    rest = others[3:]
    if rest:
        ms = sorted({_short(m) for r in rest for m in roles[r]})
        rows.append((f"other ({len(rest)} types)", str(sum(a.agents[r] for r in rest)), ",".join(ms),
                     _sum(c for r in rest for c in roles[r].values())))
    adv = {m: c for (r, m), c in a.tokens.items() if r == "advisor"}
    if adv:
        rows.append(("advisor", "", ",".join(_short(m) for m in adv), _sum(adv.values())))
    rows.append(("total", "", "", _sum(c for _l, _n2, _m, c in rows)))

    def cells(c):
        return (_num(c["input"]), _num(c["cache_write_5m"] + c["cache_write_1h"]),
                _num(c["cache_read"]), _num(c["output"]))

    w0 = max([28] + [len(r[0]) + 4 for r in rows])
    wn = max([1] + [len(r[1]) for r in rows])
    wm = max([10] + [len(r[2]) for r in rows])

    def fmt(label, n, model, v):
        return (f"{label:<{w0}}{n:>{wn}}  {model:<{wm}}{v[0]:>8}{v[1]:>9}{v[2]:>9}{v[3]:>8}").rstrip()

    lines = [f"gostack audit  {a.session_id[:8]}  {a.started} UTC", f"prompt: {a.prompt or '(none)'}", "",
             fmt("tokens (from transcript)", "n", "model", ("input", "cache_w", "cache_r", "output"))]
    lines += [fmt(l, n, m, cells(c)) for l, n, m, c in rows]
    if a.cost is None:
        lines.append("cost: not recorded yet (Claude Code writes it when the session ends)")
    else:
        parts = [f"${a.cost['total']:.2f} total"]
        parts += [f"{_short(m)} ${v:.2f}" for m, v in sorted(a.cost["by_model"].items(), key=lambda kv: -kv[1])]
        line = "cost per model (Claude Code cost-state, none per role): " + " | ".join(parts)
        if a.cost["partial"]:
            line += " (partial: session continued after it was recorded)"
        lines.append(line)
    lines.append("")
    if not a.skipped:
        lines.append("skipped steps (n/a): none")
    else:
        lines.append("skipped steps (n/a):")
        lines += [f"  {s}" for s in a.skipped[:3]]
        if len(a.skipped) > 3:
            lines.append(f"  +{len(a.skipped) - 3} more")
    if not a.reviews:
        lines.append("reviews: none")
    else:
        n_res = sum(len(r.verdicts) for r in a.reviews)
        lines.append(f"reviews: {len(a.reviews)} agent{'s' * (len(a.reviews) != 1)}, "
                     f"{n_res} result{'s' * (n_res != 1)}")
        for r in a.reviews[:3]:
            lines.append(f"  {r.label}: {' -> '.join(r.verdicts) if r.verdicts else 'no result'}")
        if len(a.reviews) > 3:
            lines.append(f"  +{len(a.reviews) - 3} more")
    return "\n".join(lines)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        if len(argv) > 1:
            raise AuditError(f"too many arguments {HINT}")
        arg = argv[0] if argv else None
        if arg == "-":  # the skill passes the user's text on stdin, so no shell parses it
            arg = sys.stdin.readline().strip() or None
        path = find_transcript(arg, os.getcwd(), config_dir())
        print(render(collect(path)))
        return 0
    except AuditError as e:
        print(f"audit: error: {e}")
        return 1
    except OSError as e:
        print(f"audit: error: {e} {HINT}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
