import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class Isolation(unittest.TestCase):
    def test_nothing_runs_at_session_start(self):
        self.assertFalse((ROOT / "hooks").exists())
        manifest = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text())
        self.assertNotIn("hooks", manifest)

    def test_the_model_cannot_call_a_skill(self):
        for skill in sorted((ROOT / "skills").glob("*/SKILL.md")):
            with self.subTest(skill=skill.parent.name):
                self.assertRegex(skill.read_text().split("\n---\n")[0], r"(?m)^disable-model-invocation: true$")

    def test_no_agent_is_listed_in_a_session(self):
        self.assertEqual(sorted(p.name for p in ROOT.glob("agents/*.md")), [])
        self.assertEqual(sorted(p.name for p in ROOT.glob("commands/*.md")), [])


if __name__ == "__main__":
    unittest.main()
