import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path

from pilot.tests import netguard
from pilot.tools.guard_trace import render, trace_from_bundle
from pilot.tools.guard_wrapper import (
    GuardOutputError,
    guard_findings,
    parse_replay,
    wrap,
)
from pilot.tools.runner import RecordedRunner, SubprocessRunner


def setUpModule():
    netguard.block()


DATA = Path(__file__).resolve().parent / "data" / "guard"


def recorded():
    return json.loads((DATA / "recorded.json").read_text(encoding="utf-8"))


def replay(row):
    item = recorded()[row]
    stdout = "loaded 3 steps from /tmp/trace\n" + item["line2"] + "\n"
    return parse_replay(stdout, int(item["exit"]))


EXPECTED = {
    "H-T1": (False, None),
    "H-T3": (False, None),
    "H-T4": (True, "v2"),
    "H-T5": (True, None),
    "H-T6": (True, "v2"),
    "H-T8": (False, None),
    "T2": (True, "v2"),
    "T7": (True, "v1"),
    "PA-Mprime": (True, "v1"),
    "PA-byorder": (False, None),
}


class ReplayParseTests(unittest.TestCase):
    def test_every_appendix_c_row_parses(self):
        for row, (accepted, executed) in EXPECTED.items():
            with self.subTest(row=row):
                result = replay(row)
                self.assertEqual(result.accepted, accepted)
                self.assertEqual(result.executed, executed)
                if not accepted:
                    self.assertIsNotNone(result.reason)
                    self.assertIn("authorize rejected", result.reason)

    def test_accept_fields_are_parsed(self):
        result = replay("H-T4")
        self.assertEqual((result.proposal, result.approval), ("v2", "v2"))
        result = replay("H-T5")
        self.assertIsNone(result.executed)
        self.assertEqual(result.proposal, "v2")

    def test_mismatched_exit_codes_raise(self):
        item = recorded()["H-T4"]
        stdout = "loaded 3 steps from /tmp/trace\n" + item["line2"] + "\n"
        with self.assertRaises(GuardOutputError):
            parse_replay(stdout, 1)
        reject = recorded()["H-T1"]
        stdout = "loaded 3 steps from /tmp/trace\n" + reject["line2"] + "\n"
        with self.assertRaises(GuardOutputError):
            parse_replay(stdout, 0)

    def test_extra_or_missing_lines_raise(self):
        item = recorded()["H-T4"]
        line = item["line2"]
        with self.assertRaises(GuardOutputError):
            parse_replay("loaded 3 steps from /tmp/trace\n" + line + "\nextra\n", 0)
        with self.assertRaises(GuardOutputError):
            parse_replay(line + "\n", 0)
        with self.assertRaises(GuardOutputError):
            parse_replay("not a loaded line\n" + line + "\n", 0)
        with self.assertRaises(GuardOutputError):
            parse_replay("loaded 3 steps from /tmp/trace\nnot a result\n", 0)


class WrapTests(unittest.TestCase):
    def test_rejections_are_mandatory(self):
        for row in ("H-T1", "H-T3", "H-T8", "PA-byorder"):
            with self.subTest(row=row):
                findings = wrap(replay(row), True)
                self.assertEqual(len(findings), 1)
                self.assertEqual(findings[0].kind, "mandatory")
                self.assertTrue(findings[0].text.startswith("guard replay rejected: "))

    def test_accepted_without_execution_with_and_without_receipt(self):
        absent = wrap(replay("H-T5"), False)
        self.assertEqual(
            [finding.text for finding in absent],
            ["guard replay accepted with no execution", "no execution recorded"],
        )
        present = wrap(replay("H-T5"), True)
        self.assertEqual(
            [finding.text for finding in present],
            ["guard replay accepted with no execution"],
        )

    def test_successful_executions_give_no_finding(self):
        for row in ("T2", "H-T4", "H-T6", "T7", "PA-Mprime"):
            with self.subTest(row=row):
                self.assertEqual(wrap(replay(row), True), ())


class GuardFindingsTests(unittest.TestCase):
    def test_accepted_bundle_and_missing_receipt(self):
        history = {
            "events": [
                {"seq": 1, "type": "submit", "candidate_sha256": "a" * 64},
                {"seq": 2, "type": "issue", "candidate_sha256": "a" * 64},
                {"seq": 3, "type": "deliver", "candidate_sha256": None},
                {"seq": 4, "type": "authorize", "candidate_sha256": None},
                {"seq": 5, "type": "execute", "candidate_sha256": None},
            ]
        }
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "release_history.json").write_text(
                json.dumps(history, sort_keys=True), encoding="utf-8"
            )
            (base / "receipt.json").write_text("{}", encoding="utf-8")
            trace = trace_from_bundle(base)
            key = hashlib.sha256(render(trace).encode("utf-8")).hexdigest()
            line2 = (
                "replay result: accept (proposal=v2 approval=v2 approvalPending=None "
                "authorized=true executed=v2)"
            )
            runner = RecordedRunner({key: ("loaded 5 steps from x\n" + line2 + "\n", 0)})
            workdir = base / "work"
            self.assertEqual(guard_findings(base, runner, workdir), ())

            (base / "receipt.json").unlink()
            trace = trace_from_bundle(base)
            key = hashlib.sha256(render(trace).encode("utf-8")).hexdigest()
            no_exec = (
                "replay result: accept (proposal=v2 approval=v2 approvalPending=None "
                "authorized=true executed=None)"
            )
            runner = RecordedRunner({key: ("loaded 4 steps from x\n" + no_exec + "\n", 0)})
            findings = guard_findings(base, runner, workdir)
            self.assertEqual(
                [finding.text for finding in findings],
                ["guard replay accepted with no execution", "no execution recorded"],
            )

    def test_unreadable_output_is_a_mandatory_finding(self):
        history = {
            "events": [
                {"seq": 1, "type": "submit", "candidate_sha256": "a" * 64},
                {"seq": 2, "type": "issue", "candidate_sha256": "a" * 64},
                {"seq": 3, "type": "deliver", "candidate_sha256": None},
            ]
        }
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "release_history.json").write_text(json.dumps(history), encoding="utf-8")
            trace = trace_from_bundle(base)
            key = hashlib.sha256(render(trace).encode("utf-8")).hexdigest()
            runner = RecordedRunner({key: ("garbage\n", 0)})
            findings = guard_findings(base, runner, base / "work")
            self.assertEqual(len(findings), 1)
            self.assertEqual(findings[0].text, "guard output unreadable")
            self.assertEqual(findings[0].kind, "mandatory")


    def test_absent_or_malformed_history_is_a_mandatory_finding(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            runner = RecordedRunner({})
            for content in (None, "not json", json.dumps({"events": []})):
                with self.subTest(content=content):
                    path = base / "release_history.json"
                    if content is None:
                        if path.exists():
                            path.unlink()
                    else:
                        path.write_text(content, encoding="utf-8")
                    findings = guard_findings(base, runner, base / "work")
                    self.assertEqual(len(findings), 1)
                    self.assertEqual(findings[0].text, "release history unreadable")
                    self.assertEqual(findings[0].kind, "mandatory")


class LiveGuardTests(unittest.TestCase):
    @unittest.skipUnless("MPE_GUARD_BIN" in os.environ, "MPE_GUARD_BIN is not set")
    def test_every_recorded_trace_against_the_binary(self):
        runner = SubprocessRunner("unused", os.environ["MPE_GUARD_BIN"])
        for row, item in recorded().items():
            with self.subTest(row=row):
                stdout, exit_code = runner.guard_replay(DATA / f"{row}.trace")
                lines = stdout.splitlines()
                self.assertGreaterEqual(len(lines), 2)
                self.assertTrue(lines[0].startswith("loaded "))
                self.assertEqual(lines[1], item["line2"])
                self.assertEqual(exit_code, int(item["exit"]))


if __name__ == "__main__":
    unittest.main()
