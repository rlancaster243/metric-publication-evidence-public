#!/usr/bin/env python3
"""Tests for the Phase 3 changed-lines STE wrapper.

Run from the repository root:
  python3 -I tools/ste/test_ste_changed.py
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
WRAPPER = HERE / "ste_changed.py"
LINTER = HERE / "ste_lint.py"
APPROVED_LINT_SHA256 = (
    "da04168347e59c8097b236466bcdde0ee18ad7f4dd75fd2bbf8cf532e5ea7f00"
)

_spec = importlib.util.spec_from_file_location("ste_changed", WRAPPER)
assert _spec is not None and _spec.loader is not None
ste_changed = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ste_changed)


def run_git(cwd, *args):
    env_git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    proc = subprocess.run(
        env_git + list(args), cwd=cwd, check=True, capture_output=True, text=True
    )
    return proc.stdout


def run_wrapper(cwd, *args):
    return subprocess.run(
        [sys.executable, "-I", str(WRAPPER), *args],
        cwd=cwd,
        capture_output=True,
        text=True,
    )


class SteLintPinnedTest(unittest.TestCase):
    def test_linter_bytes_match_approved_hash(self):
        digest = hashlib.sha256(LINTER.read_bytes()).hexdigest()
        self.assertEqual(digest, APPROVED_LINT_SHA256)


class SteChangedTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name
        run_git(self.d, "init", "-q", "-b", "main")
        Path(self.d, "legacy.md").write_text(
            "| col | val |\n"
            "| --- | --- |\n"
            "| old | a; b |\n"
            "\n"
            "Short legacy line.\n",
            encoding="utf-8",
        )
        Path(self.d, "notes.py").write_text("x = 1; y = 2\n", encoding="utf-8")
        run_git(self.d, "add", "-A")
        run_git(self.d, "commit", "-qm", "base")
        self.base = run_git(self.d, "rev-parse", "HEAD").strip()

    def tearDown(self):
        self.tmp.cleanup()

    def commit_head(self, message="head"):
        run_git(self.d, "add", "-A")
        run_git(self.d, "commit", "-qm", message)
        return run_git(self.d, "rev-parse", "HEAD").strip()

    def test_report_only_exits_0_when_hard_errors_exist(self):
        Path(self.d, "legacy.md").write_text(
            "| col | val |\n"
            "| --- | --- |\n"
            "| old | a; b |\n"
            "| new | c; d |\n"
            "\n"
            "Short legacy line.\n",
            encoding="utf-8",
        )
        head = self.commit_head("add table row with semicolon")
        proc = run_wrapper(self.d, self.base, head, "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["files_with_hard_errors"], 1)
        self.assertEqual(len(data["files"]), 1)
        row = data["files"][0]
        self.assertEqual(row["path"], "legacy.md")
        self.assertEqual(row["added_lines"], 1)
        self.assertGreater(row["hard_errors"], 0)

    def test_legacy_semicolon_not_counted(self):
        Path(self.d, "legacy.md").write_text(
            "| col | val |\n"
            "| --- | --- |\n"
            "| old | a; b |\n"
            "\n"
            "Short legacy line.\n"
            "A new clean sentence.\n",
            encoding="utf-8",
        )
        head = self.commit_head("add clean line")
        proc = run_wrapper(self.d, self.base, head, "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["files_with_hard_errors"], 0)
        row = data["files"][0]
        self.assertEqual(row["added_lines"], 1)
        self.assertEqual(row["hard_errors"], 0)

    def test_non_markdown_ignored(self):
        Path(self.d, "notes.py").write_text("x = 1; y = 2; z = 3\n", encoding="utf-8")
        head = self.commit_head("python only")
        proc = run_wrapper(self.d, self.base, head, "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["files"], [])
        self.assertIn("no changed Markdown prose", run_wrapper(
            self.d, self.base, head).stdout)

    def test_strict_exits_1_when_hard_errors_exist(self):
        Path(self.d, "legacy.md").write_text(
            "| col | val |\n"
            "| --- | --- |\n"
            "| old | a; b |\n"
            "| new | c; d |\n"
            "\n"
            "Short legacy line.\n",
            encoding="utf-8",
        )
        head = self.commit_head("semicolon row")
        proc = run_wrapper(self.d, self.base, head, "--strict")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)

    def test_non_adjacent_added_lines_are_not_joined(self):
        # Two added fragments that would exceed 25 words if concatenated.
        Path(self.d, "spread.md").write_text(
            "Alpha one two three four five six seven eight nine ten eleven twelve.\n"
            "Keep this middle line unchanged for the rest of the file.\n"
            "Omega one two three four five six seven eight nine ten eleven twelve.\n",
            encoding="utf-8",
        )
        run_git(self.d, "add", "-A")
        run_git(self.d, "commit", "-qm", "spread base")
        base = run_git(self.d, "rev-parse", "HEAD").strip()
        Path(self.d, "spread.md").write_text(
            "Alpha one two three four five six seven eight nine ten eleven twelve\n"
            "Keep this middle line unchanged for the rest of the file.\n"
            "Omega one two three four five six seven eight nine ten eleven twelve\n",
            encoding="utf-8",
        )
        head = self.commit_head("two distant edits")
        proc = run_wrapper(self.d, base, head, "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        row = data["files"][0]
        self.assertEqual(row["added_lines"], 2)
        self.assertEqual(
            row["hard_errors"], 0,
            "concatenating non-adjacent added lines must not invent a long sentence",
        )

    def test_checker_error_exits_0_unless_strict(self):
        proc = run_wrapper(self.d, "not-a-sha", "also-not-a-sha")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("report-only", proc.stderr)
        proc_strict = run_wrapper(
            self.d, "not-a-sha", "also-not-a-sha", "--strict")
        self.assertEqual(proc_strict.returncode, 1, proc_strict.stderr)

    def test_pure_rename_does_not_count_legacy_lines(self):
        run_git(self.d, "mv", "legacy.md", "renamed.md")
        head = self.commit_head("pure rename")
        proc = run_wrapper(self.d, self.base, head, "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["files_with_hard_errors"], 0)
        self.assertEqual(data["files"], [])

    def test_rename_with_edits_reports_only_changed_lines(self):
        Path(self.d, "renamed.md").write_text(
            "| col | val |\n"
            "| --- | --- |\n"
            "| old | a; b |\n"
            "| new | c; d |\n"
            "\n"
            "Short legacy line.\n",
            encoding="utf-8",
        )
        Path(self.d, "legacy.md").unlink()
        head = self.commit_head("rename and add semicolon row")
        proc = run_wrapper(self.d, self.base, head, "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["files_with_hard_errors"], 1)
        self.assertEqual(len(data["files"]), 1)
        row = data["files"][0]
        self.assertEqual(row["path"], "renamed.md")
        self.assertEqual(row["added_lines"], 1)
        self.assertGreater(row["hard_errors"], 0)
        error_lines = {
            f["line"] for f in row["findings"] if f.get("severity") == "error"
        }
        self.assertEqual(error_lines, {4})


class ParseAddedLinesTests(unittest.TestCase):
    def test_hunk_header_and_skip_banners(self):
        diff = """diff --git a/f.md b/f.md
--- a/f.md
+++ b/f.md
@@ -3,0 +4,2 @@
+added one
+added two
"""
        got = ste_changed.parse_added_lines(diff)
        self.assertEqual(got, [(4, "added one"), (5, "added two")])


class ParseNameStatusTests(unittest.TestCase):
    def test_add_modify_and_rename(self):
        payload = "A\0add.md\0M\0keep.md\0R100\0old.md\0new.md\0"
        got = ste_changed.parse_name_status(payload)
        self.assertEqual(
            got,
            [("add.md", "add.md"), ("keep.md", "keep.md"), ("new.md", "old.md")],
        )


if __name__ == "__main__":
    unittest.main()
