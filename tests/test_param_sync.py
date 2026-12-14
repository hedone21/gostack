import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXP = "skills/experiment/SKILL.md"
SWARM = "skills/swarm/SKILL.md"
AGENT = "agents/experimenter.md"
SETTINGS = ["hyperparameters", "model", "sample count", "seeds and repeats", "prompts and sampling",
            "arms and baselines", "pass bar", "batch size", "precision", "hardware", "cost cap per run and in total"]


def text(rel):
    return (ROOT / rel).read_text()


def bullet(name):
    found = [l for l in text(EXP).splitlines() if l.startswith(f"- **{name}**")]
    assert len(found) == 1, f"no {name} bullet"
    return found[0]


def files_with(token):
    files = [ROOT / "principle.md", *sorted((ROOT / "skills").rglob("*.md")), *sorted((ROOT / "agents").glob("*.md"))]
    return sorted(str(f.relative_to(ROOT)) for f in files if token in f.read_text())


class TestParamSync(unittest.TestCase):
    def test_settings_come_between_prepare_and_run(self):
        md = text(EXP)
        at = [md.find(f"- **{name}**") for name in ("Prepare", "Settings", "Run")]
        self.assertNotIn(-1, at)
        self.assertEqual(at, sorted(at))

    def test_prepare_writes_each_setting_with_its_source(self):
        line = bullet("Prepare")
        for word in ["<notes>/settings.md", "value and source", *SETTINGS]:
            self.assertIn(word, line)

    def test_settings_step_marks_the_origin(self):
        line = bullet("Settings")
        for word in ("`user`", "`carried`", "`agent`", "open questions"):
            self.assertIn(word, line)

    def test_the_approval_rule_stays_in_its_files(self):
        self.assertEqual(files_with("approved the settings"), [AGENT, EXP])
        self.assertEqual(files_with("**Settings**"), [EXP, SWARM])

    def test_each_full_run_in_a_flow_passes_the_skill(self):
        lines = [l for f in sorted((ROOT / "skills/go/flows").glob("*.md"))
                 for l in f.read_text().splitlines() if "run phase" in l]
        self.assertTrue(lines)
        for line in lines:
            self.assertIn("gostack:experiment", line)


if __name__ == "__main__":
    unittest.main()
