import re
import unittest
from pathlib import Path

from pilot.arms import ARM_PROMPT_FILES, DRAFT_LINE, PROMPTS_DIR, load_reviewer_common
from pilot.tests import netguard
from pilot.tools.specs import TOOL_SPECS

FAMILY_RE = re.compile(r"\b(?:n1|n2|n3|p1|p2|p3)\b", re.IGNORECASE)
DENIED_WORDS = (
    "fault",
    "stale",
    "truth",
    "expected",
    "planted",
    "defect",
    "clean control",
    "clean",
    "missing",
)


def setUpModule():
    netguard.block()


def deny_hits(text: str) -> list[str]:
    lowered = text.lower()
    hits = [match.group(0) for match in FAMILY_RE.finditer(text)]
    hits.extend(word for word in DENIED_WORDS if word in lowered)
    return hits


class PromptCleanTests(unittest.TestCase):
    def test_every_prompt_has_the_draft_line(self):
        files = sorted(PROMPTS_DIR.glob("*.txt"))
        # 13 base prompts + reviewer_common_fix.txt (run 10) + rule-only and budget-only (run 11).
        self.assertEqual(len(files), 17)
        for path in files:
            with self.subTest(prompt=path.name):
                first = path.read_text(encoding="utf-8").split("\n", 1)[0]
                self.assertEqual(first, DRAFT_LINE)

    def test_reviewer_common_answer_template_is_neutral(self):
        text = load_reviewer_common()
        self.assertIn("DECISION: <PUBLISH or HOLD>", text)
        self.assertNotIn("DECISION: PUBLISH", text)
        self.assertNotIn("DECISION: HOLD", text)

    def test_no_prompt_body_or_name_has_a_denied_term(self):
        for path in sorted(PROMPTS_DIR.glob("*.txt")):
            with self.subTest(prompt=path.name):
                self.assertEqual(deny_hits(path.name), [])
                self.assertEqual(deny_hits(path.read_text(encoding="utf-8")), [])

    def test_arm_prompt_files_are_present(self):
        for name, filename in ARM_PROMPT_FILES.items():
            with self.subTest(arm=name):
                self.assertTrue((PROMPTS_DIR / filename).is_file())

    def test_tool_names_and_descriptions_are_neutral(self):
        for spec in TOOL_SPECS:
            with self.subTest(tool=spec.name):
                self.assertEqual(deny_hits(spec.name), [])
                self.assertEqual(deny_hits(spec.description), [])


if __name__ == "__main__":
    unittest.main()
