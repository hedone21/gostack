"""Tests for scripts/audit.py. Run: python3 -m unittest discover -s tests -p 'test_*.py'"""
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "audit.py"
FIX = ROOT / "tests" / "fixtures" / "audit"
S1_ID = "11111111-0000-0000-0000-000000000001"
SUB = "claude-sonnet-5-5"


def load():
    spec = importlib.util.spec_from_file_location("audit", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run_cli(*args, cwd=None, config=None):
    env = dict(os.environ)
    if config is not None:
        env["CLAUDE_CONFIG_DIR"] = str(config)
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True,
                          cwd=cwd, env=env, timeout=60)


def msg(n, mid, text="x", model=SUB, stop="end_turn", out=1, inp=1):
    return {"type": "assistant", "uuid": f"u{n}{mid}", "timestamp": f"2026-12-02T05:00:{n:02d}.000Z",
            "message": {"id": mid, "model": model, "stop_reason": stop,
                        "content": [{"type": "text", "text": text}],
                        "usage": {"input_tokens": inp, "output_tokens": out,
                                  "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}}}


def write_session(folder, sid, main, agents=(), extra_lines=()):
    """agents: (name, agentType or None, description, records)"""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{sid}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in main))
    sub = folder / sid / "subagents"
    for i, (name, typ, desc, recs) in enumerate(agents):
        sub.mkdir(parents=True, exist_ok=True)
        # make start order follow the list order
        recs = [dict(r, timestamp=f"2026-12-02T06:{i:02d}:00.000Z") if j == 0 else r for j, r in enumerate(recs)]
        (sub / f"agent-{name}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in recs))
        if typ:
            (sub / f"agent-{name}.meta.json").write_text(json.dumps({"agentType": typ, "description": desc}))
    return folder / f"{sid}.jsonl"


class DataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a = load()
        cls.audit = cls.a.collect(FIX / "S1.jsonl")

    def main_total(self, key):
        return sum(c[key] for (role, _m), c in self.audit.tokens.items() if role == "main")

    def test_split_message_counted_once(self):
        # m1 (two records, one message) + m2 + m3 + m4
        self.assertEqual(self.main_total("input"), 2 + 3 + 1 + 4)
        self.assertEqual(self.main_total("output"), 10 + 7 + 4 + 6)
        self.assertEqual(self.main_total("cache_read"), 1000 + 20 + 5 + 7)

    def test_blob_records_ignored(self):
        self.assertLess(self.main_total("output"), 9999)
        self.assertNotIn("from blob", " ".join(self.audit.skipped))
        self.assertNotIn("from brief", " ".join(self.audit.skipped))

    def test_cache_write_split(self):
        self.assertEqual(self.main_total("cache_write_1h"), 100)  # m1 only
        self.assertEqual(self.main_total("cache_write_5m"), 50)   # m2, no cache_creation dict

    def test_advisor_tokens_separate(self):
        adv = self.audit.tokens[("advisor", "claude-fable-5-2")]
        self.assertEqual((adv["input"], adv["output"]), (500, 40))
        self.assertEqual(sum(1 for (r, _m) in self.audit.tokens if r == "advisor"), 1)

    def test_roles_and_counts(self):
        self.assertEqual(dict(self.audit.agents),
                         {"main": 1, "gostack:analyst": 1, "gostack:reviewer": 3, "Explore": 1,
                          "workflow-subagent": 1, "unknown": 1})

    def test_model_from_records(self):
        models = {m for (r, m) in self.audit.tokens if r == "Explore"}
        self.assertEqual(models, {"claude-haiku-5-5"})
        self.assertIn("haiku-5-5", self.a.render(self.audit))

    def test_skipped_steps(self):
        self.assertEqual(self.audit.skipped, [
            "n/a: Design - one-line bug, no design needed",
            "n/a: Docs - no user-facing change"])

    def test_skipped_form_rules(self):
        recs = [{"type": "assistant", "message": {"id": "a", "content": [{"type": "text", "text":
                 "n/a: <step> - <reason>\nsee n/a: inline\n* [ ] n/a: A - b\n  2) n/a: B - c\nn/a:\nn/a:x"}]}},
                {"type": "user", "message": {"content": [{"type": "text", "text": "n/a: from user - no"}]}},
                {"type": "assistant", "message": {"id": "b", "content": [{"type": "tool_use", "name": "TodoWrite",
                 "input": {"todos": [{"content": "n/a: T - done"}]}}]}},
                {"type": "assistant", "message": {"id": "c", "content": [{"type": "tool_use", "name": "Agent",
                 "input": {"prompt": "n/a: brief - no"}}]}}]
        recs.append({"type": "assistant", "message": {"id": "d", "content": [{"type": "text", "text":
                     "`n/a: Tick - quoted`\nN/A: Upper - case\n`n/a: <step> - <reason>`"}]}})
        got = self.a.skipped_steps(recs)
        self.assertIn("n/a: Tick - quoted", got)
        self.assertIn("N/A: Upper - case", got)
        self.assertEqual(got[:2], ["n/a: A - b", "n/a: B - c"])
        self.assertIn("n/a: T - done", got)
        for bad in ("n/a: <step> - <reason>", "see n/a: inline", "n/a: from user - no", "n/a: brief - no", "n/a: <step> - <reason>"):
            self.assertNotIn(bad, got)

    def test_skipped_step_in_the_flow_list_and_a_todo_item(self):
        recs = [msg(1, "a", "1. Plan (general-purpose, opus, high)\n2. n/a: Draft - no draft needed\n3. Report"),
                {"type": "assistant", "message": {"id": "b", "content": [{"type": "tool_use", "name": "TaskCreate",
                 "input": {"subject": "2. n/a: Draft - no draft needed"}}]}}]
        self.assertEqual(self.a.skipped_steps(recs), ["n/a: Draft - no draft needed"])

    def test_intent_check_lines_are_not_skipped_steps(self):
        reply = "Missing: none\n- metric: accuracy (file results/base.csv)\n- reference: n/a (guess)"
        self.assertEqual(self.a.skipped_steps([msg(1, "m", reply)]), [])

    def test_reviews(self):
        self.assertEqual([(r.label, r.verdicts) for r in self.audit.reviews],
                         [("Review fix", ["FAIL", "PASS"]), ("Review docs", ["?"]), ("Review stopped", [])])

    def test_cost_finished(self):
        c = self.audit.cost
        self.assertAlmostEqual(c["total"], 0.5)
        self.assertEqual(c["by_model"], {"claude-sonnet-5-5": 0.4, "claude-fable-5-2": 0.1})
        self.assertFalse(c["partial"])

    def test_cost_live_and_truncated_line(self):
        a = self.a.collect(FIX / "S2.jsonl")
        self.assertIsNone(a.cost)
        self.assertEqual(sum(c["output"] for c in a.tokens.values()), 2 + 6)
        self.assertIn("not recorded yet", self.a.render(a))

    def test_cost_partial(self):
        a = self.a.collect(FIX / "S3.jsonl")
        self.assertTrue(a.cost["partial"])
        self.assertIn("partial", self.a.render(a))

    def test_prompt_from_last_prompt(self):
        self.assertEqual(self.audit.prompt, "/gostack:go fix median")
        head = self.a.render(self.audit).splitlines()[:2]
        self.assertIn("/gostack:go fix median", head[1])
        self.assertNotIn("command-message", head[1])
        self.assertTrue(head[0].startswith("gostack audit  11111111  2026-12-02 04:00 UTC"), head[0])

    def test_cache_write_sums_all_iterations(self):
        # an advisor call in the middle: the top-level dict holds the first iteration only
        u = {"input_tokens": 1, "output_tokens": 1, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 300,
             "cache_creation": {"ephemeral_5m_input_tokens": 0, "ephemeral_1h_input_tokens": 100},
             "iterations": [{"type": "message", "cache_creation_input_tokens": 100},
                            {"type": "advisor_message", "model": "claude-fable-5-2", "cache_creation_input_tokens": 0},
                            {"type": "message", "cache_creation_input_tokens": 200}]}
        c = self.a.usage_tokens(u)
        self.assertEqual(c["cache_write_5m"] + c["cache_write_1h"], 300)
        self.assertEqual(c["cache_write_1h"], 100)

    def test_fork_copies_counted_once(self):
        with tempfile.TemporaryDirectory() as t:
            ags = [("f", "fork", "fork", [msg(1, "mA", out=100), msg(2, "mB", out=20), msg(3, "mC", out=3)]),
                   ("g", "general-purpose", "gp", [msg(4, "mB", out=20)])]
            p = write_session(t, "s1", [msg(1, "mA", out=100)], ags)
            a = self.a.collect(p)
        out = {}
        for (r, _m), c in a.tokens.items():
            out[r] = out.get(r, 0) + c["output"]
        self.assertEqual(out, {"main": 100, "general-purpose": 20, "fork": 3})
        self.assertEqual(a.agents["fork"], 1)

    def test_usage_tokens_nulls(self):
        c = self.a.usage_tokens({"input_tokens": None, "cache_creation": {"ephemeral_5m_input_tokens": None}})
        self.assertEqual(sum(c.values()), 0)

    def test_verdict_parsing(self):
        def v(t):
            return self.a.verdicts([msg(1, "m", t)])
        self.assertEqual(v("**Verdict: PASS**\nx"), ["PASS"])
        self.assertEqual(v("FAIL: 1. x"), ["FAIL"])
        self.assertEqual(v("PASSED all"), ["?"])
        self.assertEqual(v("> # fail"), ["?"])


class ReportTests(unittest.TestCase):
    def test_report_short_and_ordered(self):
        r = run_cli(str(FIX / "S1.jsonl"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        lines = r.stdout.splitlines()
        self.assertLessEqual(len(lines), 30)
        first = [next(i for i, l in enumerate(lines) if l.startswith(p))
                 for p in ("main", "gostack:analyst", "gostack:reviewer", "Explore", "advisor", "total")]
        self.assertEqual(first, sorted(first))
        self.assertIn("FAIL -> PASS", r.stdout)
        self.assertIn("no result", r.stdout)
        self.assertIn("cost per model", r.stdout)
        self.assertIn("skipped steps (n/a):", r.stdout)

    def test_fold_other_rows(self):
        with tempfile.TemporaryDirectory() as t:
            ags = [(f"a{i}", f"Type{i}", "d", [msg(1, f"m{i}", out=10 * (i + 1))]) for i in range(6)]
            p = write_session(t, "s1", [msg(1, "mm")], ags)
            out = run_cli(str(p)).stdout
        rows = [l.split()[0] for l in out.splitlines() if l.startswith(("Type", "other"))]
        self.assertEqual(rows, ["Type5", "Type4", "Type3", "other"])
        self.assertIn("other (3 types)", out)

    def test_worst_case_length(self):
        roles = ["gostack:designer", "gostack:implementer", "gostack:experimenter",
                 "gostack:analyst", "gostack:reviewer", "gostack:aggregator"]
        ags = [(f"g{i}", r, f"Review {i}", [msg(1, f"g{i}", text="PASS")]) for i, r in enumerate(roles)]
        ags += [(f"r{i}", "gostack:reviewer", f"Rev{i}", [msg(1, f"r{i}", text="PASS")]) for i in range(4)]
        ags += [(f"o{i}", f"Other{i}", "d", [msg(1, f"o{i}")]) for i in range(6)]
        main = msg(1, "mm", text="\n".join(f"n/a: S{i} - why" for i in range(5)))
        main["message"]["usage"]["iterations"] = [{"type": "advisor_message", "model": "claude-fable-5-2",
                                                    "input_tokens": 1, "output_tokens": 1}]
        with tempfile.TemporaryDirectory() as t:
            p = write_session(t, "s1", [main], ags)
            out = run_cli(str(p)).stdout
        lines = out.splitlines()
        self.assertLessEqual(len(lines), 30, out)
        self.assertEqual(sum("+2 more" in l for l in lines), 2, out)

    def test_cost_line_text(self):
        out = run_cli(str(FIX / "S1.jsonl")).stdout
        self.assertIn("$0.50 total | sonnet-5-5 $0.40 | fable-5-2 $0.10", out)


class FindTests(unittest.TestCase):
    def setUp(self):
        self.a = load()
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.cwd = self.root / "work.dir"
        self.cwd.mkdir()
        self.proj = self.root / "projects" / self.a.slug(str(self.cwd))
        self.proj.mkdir(parents=True)

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, folder, name, mtime=None):
        folder.mkdir(parents=True, exist_ok=True)
        dst = folder / name
        shutil.copy(FIX / "S1.jsonl", dst)
        if mtime:
            os.utime(dst, (mtime, mtime))
        return dst

    def test_slug(self):
        self.assertEqual(self.a.slug("/tmp/a.b/c"), "-tmp-a-b-c")

    def test_slug_replaces_every_non_alphanumeric(self):
        self.assertEqual(self.a.slug("/home/go/my_proj dir-x"), "-home-go-my-proj-dir-x")

    def test_default_lookup_with_underscore_in_path(self):
        cwd = self.root / "my_proj"
        cwd.mkdir()
        folder = self.root / "projects" / re.sub(r"[^a-zA-Z0-9]", "-", str(cwd))
        self.put(folder, "a.jsonl")
        r = run_cli(cwd=cwd, config=self.root)
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_long_path_found_by_cwd_field(self):
        cwd = str(self.root / ("d" * 120) / ("e" * 120))
        os.makedirs(cwd)
        full = self.a.slug(cwd)
        self.assertGreater(len(full), 200)
        good = self.root / "projects" / (full[:200] + "-1abc")
        decoy = self.root / "projects" / (full[:200] + "-9zzz")
        for folder, c in ((good, cwd), (decoy, cwd + "x")):
            folder.mkdir(parents=True)
            (folder / "a.jsonl").write_text(json.dumps({"type": "user", "cwd": c}) + "\n")
        found = self.a.find_transcript(None, cwd, self.root)
        self.assertEqual(found, good / "a.jsonl")

    def test_find_newest_in_project(self):
        self.put(self.proj, "old.jsonl", 1000)
        new = self.put(self.proj, "new.jsonl", 2000)
        sub = self.proj / "new" / "subagents"
        self.put(sub, "agent-zz.jsonl", 3000)
        self.assertEqual(self.a.find_transcript(None, str(self.cwd), self.root), new)
        r = run_cli(cwd=self.cwd, config=self.root)
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_find_by_id_prefix_and_path(self):
        other = self.root / "projects" / "-some-other"
        f = self.put(other, S1_ID + ".jsonl")
        self.put(other / "x" / "subagents", S1_ID + "-sub.jsonl")
        r = run_cli("11111111", cwd=self.cwd, config=self.root)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("11111111", r.stdout.splitlines()[0])
        self.assertEqual(run_cli(str(f), cwd=self.cwd, config=self.root).returncode, 0)
        self.put(self.proj, "11111111-other.jsonl")
        for arg in ("11111111", "nosuchid"):
            r = run_cli(arg, cwd=self.cwd, config=self.root)
            self.assertEqual(r.returncode, 1)
            self.assertEqual(len(r.stdout.splitlines()), 1, r.stdout)
            self.assertTrue(r.stdout.startswith("audit: error:"), r.stdout)

    def test_glob_chars_in_argument_are_literal(self):
        self.put(self.proj, "abc.jsonl")
        r = run_cli("*", cwd=self.cwd, config=self.root)
        self.assertEqual(r.returncode, 1)
        self.assertTrue(r.stdout.startswith("audit: error:"), r.stdout)

    def test_no_project_folder(self):
        empty = self.root / "empty"
        empty.mkdir()
        r = run_cli(cwd=empty, config=self.root)
        self.assertEqual(r.returncode, 1)
        self.assertTrue(r.stdout.startswith("audit: error:"), r.stdout)
        self.assertIn("pass a session id or a .jsonl path", r.stdout)

    def test_argument_from_stdin(self):
        # the skill passes the user's argument on stdin, so the shell never parses it
        env = dict(os.environ, CLAUDE_CONFIG_DIR=str(self.root))
        f = self.put(self.root / "projects" / "-p", S1_ID + ".jsonl")
        ok = subprocess.run([sys.executable, str(SCRIPT), "-"], input="11111111\n", capture_output=True,
                            text=True, cwd=self.cwd, env=env)
        self.assertEqual(ok.returncode, 0, ok.stdout)
        bad = subprocess.run([sys.executable, str(SCRIPT), "-"], input="$(touch pwned)\n", capture_output=True,
                             text=True, cwd=self.cwd, env=env)
        self.assertEqual(bad.returncode, 1)
        self.assertFalse((self.cwd / "pwned").exists())
        empty = subprocess.run([sys.executable, str(SCRIPT), "-"], input="\n", capture_output=True,
                               text=True, cwd=self.cwd, env=env)
        self.assertEqual(empty.returncode, 1)  # no transcript in the project folder
        self.assertTrue(f.exists())


class SkillTests(unittest.TestCase):
    def test_go_skill_states_the_na_form(self):
        text = (ROOT / "skills" / "go" / "SKILL.md").read_text()
        self.assertIn("`n/a: <step> - <reason>`", text)
        self.assertIn("own line", text)
        self.assertNotIn("mark it `n/a: <reason>`", text)

    def test_audit_skill_shape(self):
        text = (ROOT / "skills" / "audit" / "SKILL.md").read_text()
        self.assertRegex(text, r"(?m)^disable-model-invocation: true$")
        self.assertNotRegex(text, r"allowed-tools: Bash\(python3:\*\)")
        # the user argument must never be spliced into a shell command: no heredoc, and
        # $ARGUMENTS only in prose outside the `!` block
        self.assertNotIn("<<", text)
        blocks = re.findall(r"```!\n(.*?)```", text, re.S) + re.findall(r"!`([^`]*)`", text)
        self.assertTrue(blocks)
        for b in blocks:
            self.assertNotIn("ARGUMENTS", b)
            self.assertIn('"${CLAUDE_PLUGIN_ROOT}/scripts/audit.py"', b)
        self.assertIn("[0-9a-f-]{4,36}", text)

    def test_gitignore_has_pycache(self):
        self.assertIn("__pycache__/", (ROOT / ".gitignore").read_text().split())


if __name__ == "__main__":
    unittest.main()
