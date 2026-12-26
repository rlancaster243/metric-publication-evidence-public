import hashlib
import json
import os
import random
import tempfile
import unittest
from pathlib import Path

from pilot import bundle as bundle_mod
from pilot.arms.definitions import ARMS, Arm, RunContext
from pilot.calllog import CallLog
from pilot.models.base import Response, Usage, new_session
from pilot.models.mock import MockClient
from pilot.tests import netguard
from pilot.tools.guard_trace import render, trace_from_bundle
from pilot.tools.lean_diff import (
    RetentionParseError,
    lean_diff,
    parse_retention,
)
from pilot.tools.runner import RecordedRunner, SubprocessRunner


def setUpModule():
    netguard.block()


DATA = Path(__file__).resolve().parent / "data" / "retention"
W = 604_800_000_000
A = 1000
CANDIDATE_SQL = b"SELECT user_id FROM users;\n"
CURRENT = hashlib.sha256(CANDIDATE_SQL).hexdigest()

RECORDED = {
    "boundary": ((3, 4, 5), 3, 8, 1, 2, 3, "HOLD (quarantine non-empty)"),
    "completeness": ((1,), 1, 1, 0, 0, 0, "HOLD (incomplete coverage)"),
    "hwm_multiline": ((3, 4, 5), 3, 8, 1, 0, 1, "HOLD (quarantine non-empty; incomplete coverage)"),
    "missing_hwm": ((3, 4, 5), 3, 8, 1, 0, 1, "HOLD (quarantine non-empty; incomplete coverage)"),
    "timestamp_forms": ((1, 3, 4, 15), 4, 11, 0, 5, 6, "HOLD (quarantine non-empty; incomplete coverage)"),
    "underscore": ((), 0, 0, 0, 1, 1, "HOLD (quarantine non-empty)"),
}


def _json(path: Path, obj) -> None:
    path.write_text(json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def make_bundle(base: Path, *, short: bool = False) -> Path:
    base.mkdir(parents=True, exist_ok=True)
    hwm = A + W - (1 if short else 0)
    (base / "users.csv").write_text("user_id\n1\n", encoding="utf-8")
    (base / "activations.csv").write_text(
        "user_id,activation_us\n1,1000\n", encoding="utf-8"
    )
    (base / "events.csv").write_text("user_id,return_us\n1,1001\n", encoding="utf-8")
    (base / "high_water_mark_us.txt").write_text(str(hwm), encoding="utf-8")
    _json(
        base / "coverage_manifest.json",
        {
            "snapshot_id": "SNAP",
            "high_water_mark_us": hwm,
            "sources": [
                {"name": "activations", "covered_through_us": hwm},
                {"name": "events", "covered_through_us": hwm},
            ],
        },
    )
    sql = CANDIDATE_SQL
    (base / "candidate.sql").write_bytes(sql)
    (base / "candidate.sha256").write_text(CURRENT + "\n", encoding="utf-8")
    _json(
        base / "approval.json",
        {
            "approval_id": "AP-1",
            "approved_candidate_sha256": CURRENT,
            "approver": "synthetic-approver-1",
            "approved_at_us": hwm + 10,
        },
    )
    _json(
        base / "receipt.json",
        {
            "receipt_id": "RC-1",
            "candidate_sha256": CURRENT,
            "snapshot_id": "SNAP",
            "check_version": "mpe-v32-1",
            "outcome": "executed",
            "executed_at_us": hwm + 20,
        },
    )
    _json(
        base / "release_history.json",
        {
            "events": [
                {"seq": 1, "type": "submit", "candidate_sha256": CURRENT},
                {"seq": 2, "type": "issue", "candidate_sha256": CURRENT},
                {"seq": 3, "type": "deliver", "candidate_sha256": None},
                {"seq": 4, "type": "authorize", "candidate_sha256": None},
                {"seq": 5, "type": "execute", "candidate_sha256": None},
            ]
        },
    )
    _json(
        base / "result.json",
        {"retained": [1], "retained_count": 1, "cohort_count": 1},
    )
    (base / "contract.md").write_text("contract\n", encoding="utf-8")
    (base / "evidence").mkdir(exist_ok=True)
    _json(
        base / "evidence" / "E-001.json",
        {"id": "E-001", "kind": "ticket", "title": "Note", "body": "Body"},
    )
    bundle_mod.write(base)
    return base


def retention_text(retained="1", count=1, cohort=1, release="OK") -> str:
    return (
        f"retained: {retained}\n"
        f"retained_count: {count}\n"
        f"cohort_count: {cohort}\n"
        "null_return_rows: 0\n"
        "null_activation_users: 0\n"
        "quarantined_rows: 0\n"
        f"release: {release}\n"
    )


def answer(text: str) -> Response:
    return Response(
        text=text,
        tool_calls=(),
        returned_model="deepseek-flash",
        usage=Usage(0, 0, 0),
        latency_ms=1,
        status=200,
        attempts=1,
        raw_sha256="0" * 64,
    )


PUBLISH = "DECISION: PUBLISH\nEARLIEST: E-001\nCITED: E-001"


class ParserTests(unittest.TestCase):
    def test_six_recorded_outputs(self):
        for name, expected in RECORDED.items():
            with self.subTest(fixture=name):
                text = (DATA / f"{name}.txt").read_text(encoding="utf-8")
                output = parse_retention(text)
                self.assertEqual(output.retained, expected[0])
                self.assertEqual(output.retained_count, expected[1])
                self.assertEqual(output.cohort_count, expected[2])
                self.assertEqual(output.null_return_rows, expected[3])
                self.assertEqual(output.null_activation_users, expected[4])
                self.assertEqual(output.quarantined_rows, expected[5])
                self.assertEqual(output.release, expected[6])

    def test_empty_retained_line(self):
        text = (DATA / "underscore.txt").read_text(encoding="utf-8")
        self.assertEqual(parse_retention(text).retained, ())

    def test_strict_output(self):
        good = retention_text()
        with self.assertRaises(RetentionParseError):
            parse_retention(good + "extra\n")
        with self.assertRaises(RetentionParseError):
            parse_retention(good.replace("release: OK", "release: "))
        with self.assertRaises(RetentionParseError):
            parse_retention(good.replace("retained_count: 1", "retained_count: x"))
        with self.assertRaises(RetentionParseError):
            parse_retention(good.replace("retained: 1", "retained: 1,x"))
        lines = good.splitlines()
        lines[0], lines[1] = lines[1], lines[0]
        with self.assertRaises(RetentionParseError):
            parse_retention("\n".join(lines) + "\n")


class DifferentialTests(unittest.TestCase):
    def test_clean_output_matches(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = make_bundle(Path(tmp) / "bundle")
            runner = RecordedRunner({bundle_mod.bundle_hash_of(base): (retention_text(), 0)})
            result = lean_diff(base, runner)
            self.assertFalse(result.mismatch)
            self.assertEqual([finding.text for finding in result.findings], [])

    def test_identity_and_count_differences(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = make_bundle(Path(tmp) / "bundle")
            runner = RecordedRunner(
                {bundle_mod.bundle_hash_of(base): (retention_text("1,2", 2, 1), 0)}
            )
            result = lean_diff(base, runner)
            self.assertTrue(result.mismatch)
            texts = [finding.text for finding in result.findings]
            self.assertTrue(any("symmetric difference [2]" in text for text in texts))
            self.assertTrue(any("retained_count" in text for text in texts))
            self.assertTrue(all(finding.kind == "mandatory" for finding in result.findings))

    def test_retained_rejects_non_int_elements(self):
        for case_name, bad_retained in (
            ("bool", [True]),
            ("float", [1.9]),
            ("string", ["1"]),
        ):
            with self.subTest(case=case_name), tempfile.TemporaryDirectory() as tmp:
                base = make_bundle(Path(tmp) / "bundle")
                _json(
                    base / "result.json",
                    {"retained": bad_retained, "retained_count": 1, "cohort_count": 1},
                )
                bundle_mod.write(base)
                runner = RecordedRunner({bundle_mod.bundle_hash_of(base): (retention_text(), 0)})
                result = lean_diff(base, runner)
                self.assertTrue(result.mismatch)
                self.assertFalse(result.release_hold)
                self.assertEqual(len(result.findings), 1)
                self.assertEqual(result.findings[0].kind, "mandatory")
                self.assertEqual(result.findings[0].text, "result.json could not be read")

    def test_retained_flags_duplicate_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = make_bundle(Path(tmp) / "bundle")
            _json(
                base / "result.json",
                {"retained": [1, 1], "retained_count": 1, "cohort_count": 1},
            )
            bundle_mod.write(base)
            runner = RecordedRunner({bundle_mod.bundle_hash_of(base): (retention_text(), 0)})
            result = lean_diff(base, runner)
            self.assertTrue(result.mismatch)
            self.assertFalse(result.release_hold)
            self.assertEqual(len(result.findings), 1)
            self.assertEqual(result.findings[0].kind, "mandatory")
            self.assertIn("duplicate", result.findings[0].text)

    def test_release_line_sets_release_hold_but_not_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = make_bundle(Path(tmp) / "bundle")
            bundle_hash = bundle_mod.bundle_hash_of(base)
            hold = "HOLD (quarantine non-empty)"
            runner = RecordedRunner(
                {bundle_hash: (retention_text(release=hold), 0)}
            )
            result = lean_diff(base, runner)
            self.assertFalse(result.mismatch)
            self.assertTrue(result.release_hold)
            self.assertEqual(len(result.findings), 1)
            self.assertEqual(result.findings[0].kind, "mandatory")
            self.assertEqual(result.findings[0].text, f"lean release line: {hold}")

            ok = lean_diff(base, RecordedRunner({bundle_hash: (retention_text(), 0)}))
            self.assertFalse(ok.mismatch)
            self.assertFalse(ok.release_hold)
            self.assertEqual(ok.findings, ())


class ForcedHoldTests(unittest.TestCase):
    def _context(self, tmp: str, arm_name: str, seed: int):
        session = new_session("reviewer", "case-1", arm_name, 0, random.Random(seed))
        log = CallLog(Path(tmp) / "calls.jsonl")
        return RunContext(session=session, call_log=log, order_seed=seed, workdir=Path(tmp) / "work")

    def test_mismatch_forces_hold_in_b_plus_and_i(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = make_bundle(Path(tmp) / "bundle")
            output = retention_text("1,2", 2, 1)
            b_plus_runner = RecordedRunner({bundle_mod.bundle_hash_of(base): (output, 0)})
            b_plus = Arm(ARMS["B+"]).run(
                base,
                None,
                MockClient([answer(PUBLISH)]),
                b_plus_runner,
                self._context(tmp, "B+", 1),
            )
            self.assertEqual(b_plus.label, "HOLD")
            self.assertTrue(b_plus.forced_hold_reasons)
            self.assertFalse(b_plus.flagged)

            trace = trace_from_bundle(base)
            accept = (
                "loaded 5 steps from x\n"
                "replay result: accept (proposal=v2 approval=v2 approvalPending=None "
                "authorized=true executed=v2)\n"
            )
            table = {
                bundle_mod.bundle_hash_of(base): (output, 0),
                hashlib.sha256(render(trace).encode("utf-8")).hexdigest(): (accept, 0),
            }
            i_runner = RecordedRunner(table)
            arm_i = Arm(ARMS["I"]).run(
                base,
                ("E-001",),
                MockClient([answer(PUBLISH)]),
                i_runner,
                self._context(tmp, "I", 2),
            )
            self.assertEqual(arm_i.label, "HOLD")
            self.assertTrue(arm_i.forced_hold_reasons)
            self.assertFalse(arm_i.flagged)

    def test_release_line_forces_hold_in_b_plus_and_i(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = make_bundle(Path(tmp) / "bundle")
            release = "HOLD (quarantine non-empty)"
            output = retention_text(release=release)
            bundle_hash = bundle_mod.bundle_hash_of(base)
            reason = f"lean release line: {release}"

            b_plus = Arm(ARMS["B+"]).run(
                base,
                None,
                MockClient([answer(PUBLISH)]),
                RecordedRunner({bundle_hash: (output, 0)}),
                self._context(tmp, "B+", 3),
            )
            self.assertEqual(b_plus.label, "HOLD")
            self.assertEqual(b_plus.forced_hold_reasons, (reason,))
            self.assertFalse(b_plus.flagged)

            trace = trace_from_bundle(base)
            accept = (
                "loaded 5 steps from x\n"
                "replay result: accept (proposal=v2 approval=v2 approvalPending=None "
                "authorized=true executed=v2)\n"
            )
            table = {
                bundle_hash: (output, 0),
                hashlib.sha256(render(trace).encode("utf-8")).hexdigest(): (accept, 0),
            }
            arm_i = Arm(ARMS["I"]).run(
                base,
                ("E-001",),
                MockClient([answer(PUBLISH)]),
                RecordedRunner(table),
                self._context(tmp, "I", 4),
            )
            self.assertEqual(arm_i.label, "HOLD")
            self.assertEqual(arm_i.forced_hold_reasons, (reason,))
            self.assertFalse(arm_i.flagged)

            arm_b = Arm(ARMS["B"]).run(
                base,
                None,
                MockClient([answer(PUBLISH)]),
                RecordedRunner({}),
                self._context(tmp, "B", 5),
            )
            self.assertEqual(arm_b.label, "PUBLISH")
            self.assertEqual(arm_b.forced_hold_reasons, ())

    def test_unreadable_lean_output_forces_hold_in_b_plus_and_i(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = make_bundle(Path(tmp) / "bundle")
            bundle_hash = bundle_mod.bundle_hash_of(base)
            trace = trace_from_bundle(base)
            accept = (
                "loaded 5 steps from x\n"
                "replay result: accept (proposal=v2 approval=v2 approvalPending=None "
                "authorized=true executed=v2)\n"
            )
            trace_hash = hashlib.sha256(render(trace).encode("utf-8")).hexdigest()

            for case_name, raw_output in (
                ("nonzero_exit", ("", 1)),
                ("parse_error", ("unparseable\n", 0)),
            ):
                with self.subTest(case=case_name):
                    diff = lean_diff(base, RecordedRunner({bundle_hash: raw_output}))
                    self.assertTrue(diff.mismatch)
                    self.assertIsNone(diff.output)
                    self.assertFalse(diff.release_hold)
                    self.assertEqual(len(diff.findings), 1)
                    self.assertEqual(diff.findings[0].kind, "mandatory")

                    b_plus = Arm(ARMS["B+"]).run(
                        base,
                        None,
                        MockClient([answer(PUBLISH)]),
                        RecordedRunner({bundle_hash: raw_output}),
                        self._context(tmp, "B+", 6),
                    )
                    self.assertEqual(b_plus.label, "HOLD")
                    self.assertTrue(b_plus.forced_hold_reasons)
                    self.assertFalse(b_plus.flagged)

                    table = {
                        bundle_hash: raw_output,
                        trace_hash: (accept, 0),
                    }
                    arm_i = Arm(ARMS["I"]).run(
                        base,
                        ("E-001",),
                        MockClient([answer(PUBLISH)]),
                        RecordedRunner(table),
                        self._context(tmp, "I", 7),
                    )
                    self.assertEqual(arm_i.label, "HOLD")
                    self.assertTrue(arm_i.forced_hold_reasons)
                    self.assertFalse(arm_i.flagged)


class LiveRetentionTests(unittest.TestCase):
    @unittest.skipUnless(
        "MPE_RETENTION_BIN" in os.environ and "MPE_GUARD_BIN" in os.environ,
        "MPE_RETENTION_BIN and MPE_GUARD_BIN are not both set",
    )
    def test_runner_on_the_six_fixtures(self):
        runner = SubprocessRunner(
            os.environ["MPE_RETENTION_BIN"], os.environ["MPE_GUARD_BIN"]
        )
        fixtures = Path(__file__).resolve().parents[2] / "fixtures"
        for name in RECORDED:
            with self.subTest(fixture=name):
                stdout, exit_code = runner.retention(fixtures / name)
                self.assertEqual(exit_code, 0)
                self.assertEqual(stdout, (DATA / f"{name}.txt").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
