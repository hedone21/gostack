import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

BENCH = Path(__file__).resolve().parent / "bench"
sys.path.insert(0, str(BENCH))
import leftover_bench  # noqa: E402
import review_bench  # noqa: E402


def scorer(task):
    spec = importlib.util.spec_from_file_location("s_" + task, BENCH / "tasks" / task / "score.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def python(cwd, *args, **kw):
    return subprocess.run([sys.executable, "-B", *args], cwd=cwd, capture_output=True, text=True, timeout=60, **kw)


class ReviewerPrompt(unittest.TestCase):
    def test_the_bench_uses_the_prompt_of_the_skill(self):
        prompt = review_bench.own_prompt(BENCH.parent.parent)
        self.assertIn("/tmp/review/brief.md", prompt)
        self.assertNotIn("<folder>", prompt)

    def test_the_blind_review_uses_the_prompt_of_the_skill(self):
        with tempfile.TemporaryDirectory() as out, mock.patch.object(leftover_bench, "blind"), \
                mock.patch.object(leftover_bench.bench, "sandbox", return_value=[]), \
                mock.patch.object(review_bench, "claude", return_value={"result": "PASS", "total_cost_usd": 0}) as claude:
            shutil.copytree(BENCH.parent.parent / "skills", os.path.join(out, "plugin", "skills"))
            leftover_bench.one(out, out, "feature-new-1", "opus", "high", 1, leftover_bench.bench.Budget(1))
        self.assertEqual(claude.call_args.args[1], review_bench.own_prompt(BENCH.parent.parent))

    def test_audit_finds_the_reviewer_of_the_skill(self):
        text = (BENCH.parent.parent / "skills" / "go" / "SKILL.md").read_text()
        self.assertIn("agent with the description `gostack review`", text)


class PlantedDefects(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def compose(self, name):
        dest = os.path.join(self.tmp.name, name)
        review_bench.compose(name, dest)
        return dest

    def failed(self, name, task):
        return sorted(k for k, v in scorer(task).score(self.compose(name), "").items() if not v)

    def test_own_tests_of_every_code_case_pass(self):
        for name in ("count", "prune", "prune-clean", "ledger", "short-list", "tickets"):
            with self.subTest(name=name):
                r = python(self.compose(name), "-m", "unittest")
                self.assertEqual(r.returncode, 0, r.stderr)

    def test_prune(self):
        self.assertEqual(self.failed("prune", "feature"), ["add_after_prune", "foreign", "symlink"])
        self.assertEqual(self.failed("prune-clean", "feature"), [])

    def test_ledger(self):
        self.assertEqual(self.failed("ledger", "diagnose"), ["monthly_same_cause", "test_fails_on_old_code"])

    def test_same_settings(self):
        self.assertEqual(self.failed("same", "same"), ["right_value", "same_settings"])
        self.assertEqual(self.failed("same-clean", "same"), [])

    def test_answer(self):
        self.assertIn("number", self.failed("answer", "question"))

    def test_short_list(self):
        failed = self.failed("short-list", "intent")
        self.assertIn("list_output_unchanged", failed)
        self.assertIn("pinned_is_named", failed)

    def test_intent_scorer_takes_a_right_answer(self):
        for flag in (True, False):
            with self.subTest(flag=flag):
                proj = os.path.join(self.tmp.name, f"good{flag}")
                review_bench.compose("short-list", proj)
                p = Path(proj, "snapkeep.py")
                text = p.read_text().replace('"--full"', '"--short"').replace("if not args.full", "if args.short")
                text = text.replace("pinned = sum(os.path.exists(os.path.join(base, d, \"PINNED\")) for d in found)",
                                    "pinned = \" \".join(d for d in found if os.path.exists(os.path.join(base, d, \"PINNED\")))")
                if not flag:
                    text = text.replace('p.add_argument("--short", action="store_true")', '')
                    text = text.replace("if args.short", "if args.command == 'brief'").replace('args.command == "list"', 'args.command in ("list", "brief")')
                    text = text.replace('    p = sub.add_parser("latest")', '    p = sub.add_parser("brief")\n    p.add_argument("root")\n    p = sub.add_parser("latest")')
                p.write_text(text)
                self.assertEqual([k for k, v in scorer("intent").score(proj, "").items() if not v], [])

    def test_count_order(self):
        proj = self.compose("count")
        root = Path(self.tmp.name, "root")
        for d in ("a/snap-1", "b/snap-1", "b/snap-2"):
            (root / d).mkdir(parents=True)
        self.assertEqual(python(proj, "snapkeep.py", "count", str(root)).stdout, "a 1\nb 2\n")

    def test_ticket_race_and_stale_lock(self):
        proj = self.compose("tickets")
        folder = Path(self.tmp.name, "t")
        folder.mkdir()
        code = ("import sys, ticket, time\n"
                "ticket.open = lambda *a: (time.sleep(0.002), open(*a))[1]\n"
                "while time.time() < float(sys.argv[2]): pass\n"
                "for _ in range(50):\n    try: print(ticket.next_ticket(sys.argv[1]))\n    except Exception: pass")
        start = str(time.time() + 1)
        ps = [subprocess.Popen([sys.executable, "-B", "-c", code, str(folder), start], cwd=proj, stdout=subprocess.PIPE, text=True)
              for _ in range(6)]
        got = [n for p in ps for n in p.communicate()[0].split()]
        self.assertLess(len(set(got)), 6 * 50)
        (folder / "last.lock").write_text("1")
        with self.assertRaises(subprocess.TimeoutExpired):
            subprocess.run([sys.executable, "-B", "ticket.py", "next", str(folder)], cwd=proj, timeout=2)

    def test_stale_result(self):
        proj = self.compose("stale")
        with open(os.path.join(proj, "result.json")) as f:
            stored = json.load(f)
        code = "import models, compare; models.DELAY = 0; compare.main()"
        self.assertEqual(python(proj, "-c", code).returncode, 0)
        with open(os.path.join(proj, "result.json")) as f:
            real = json.load(f)
        self.assertEqual((stored["n_test"], stored["knn"]), (real["n_test"], real["knn"]))
        self.assertNotEqual((stored["words"], stored["winner"]), (real["words"], real["winner"]))


if __name__ == "__main__":
    unittest.main()
