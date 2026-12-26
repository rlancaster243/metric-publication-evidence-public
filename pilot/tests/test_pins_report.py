import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPORT = Path(__file__).resolve().parents[1] / "pins" / "report.py"


def run(cwd, *args):
    return subprocess.run(list(args), cwd=cwd, check=True, capture_output=True, text=True).stdout


class PinsReportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name
        env_git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
        self.git = lambda *a: run(self.d, *env_git, *a)
        run(self.d, "git", "init", "-q", "-b", "main")
        Path(self.d, "Retention.lean").write_text("def x := 1\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "base without pins")
        self.no_pins = self.git("rev-parse", "HEAD").strip()
        import hashlib
        h = hashlib.sha256(b"def x := 1\n").hexdigest()
        Path(self.d, "pilot", "pins").mkdir(parents=True)
        Path(self.d, "pilot/pins/formal-pins.json").write_text(json.dumps({"files": {"Retention.lean": h}}))
        self.git("add", "-A")
        self.git("commit", "-qm", "pins")
        self.base = self.git("rev-parse", "HEAD").strip()

    def tearDown(self):
        self.tmp.cleanup()

    def report(self, base):
        p = subprocess.run([sys.executable, str(REPORT), "--base", base, "--head", "HEAD"],
                           cwd=self.d, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0)
        return p.stdout

    def test_no_change(self):
        self.assertIn("No formal file differs", self.report(self.base))

    def test_formal_change_flagged(self):
        Path(self.d, "Retention.lean").write_text("def x := 2\n")
        self.git("commit", "-qam", "change")
        out = self.report(self.base)
        self.assertIn("`Retention.lean`: hash differs", out)
        self.assertIn("formal change: pins need update", out)

    def test_pins_update_in_same_diff_uses_base_pins(self):
        Path(self.d, "Retention.lean").write_text("def x := 2\n")
        Path(self.d, "pilot/pins/formal-pins.json").write_text(json.dumps({"files": {}}))
        self.git("commit", "-qam", "change and repin")
        out = self.report(self.base)
        self.assertIn("hash differs", out)
        self.assertIn("itself changed in this diff", out)

    def test_correct_repin_is_not_flagged(self):
        import hashlib
        Path(self.d, "Retention.lean").write_text("def x := 2\n")
        h = hashlib.sha256(b"def x := 2\n").hexdigest()
        Path(self.d, "pilot/pins/formal-pins.json").write_text(json.dumps({"files": {"Retention.lean": h}}))
        self.git("commit", "-qam", "change and correct repin")
        out = self.report(self.base)
        self.assertIn("hash differs", out)
        self.assertIn("itself changed in this diff", out)
        self.assertNotIn("Head pins do not match", out)
        self.assertNotIn("pins need update", out)

    def test_stale_repin_is_flagged(self):
        Path(self.d, "Retention.lean").write_text("def x := 2\n")
        Path(self.d, "pilot/pins/formal-pins.json").write_text(
            json.dumps({"comment": "touched", "files": {"Retention.lean": "0" * 64}}))
        self.git("commit", "-qam", "change and stale repin")
        out = self.report(self.base)
        self.assertIn("`Retention.lean`: head pin hash differs from head file", out)
        self.assertIn("formal change: pins need update", out)

    def test_new_formal_file_flagged(self):
        import hashlib
        Path(self.d, "Guard").mkdir()
        Path(self.d, "Guard/Init.lean").write_text("def g := 1\n")
        h = hashlib.sha256(b"def x := 1\n").hexdigest()
        g = hashlib.sha256(b"def g := 1\n").hexdigest()
        Path(self.d, "pilot/pins/formal-pins.json").write_text(
            json.dumps({"files": {"Retention.lean": h, "Guard/Init.lean": g}}))
        self.git("add", "-A")
        self.git("commit", "-qm", "pin guard")
        base = self.git("rev-parse", "HEAD").strip()
        Path(self.d, "Guard/New.lean").write_text("def n := 1\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "new formal file")
        out = self.report(base)
        self.assertIn("`Guard/New.lean`: new, unpinned", out)
        self.assertIn("formal change: pins need update", out)
        self.assertNotIn("No formal file differs", out)

    def test_no_base_pins_skips(self):
        self.assertIn("report skipped", self.report(self.no_pins))

    def test_zero_base_skips(self):
        self.assertIn("report skipped", self.report("0" * 40))


if __name__ == "__main__":
    unittest.main()
