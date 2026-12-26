import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from pilot import bundle as bundle_mod
from pilot.generator.build import generate
from pilot.generator.spec import load_table
from pilot.tests import netguard
from pilot.tools.run_check import run_check

DENIED = (
    "fault",
    "stale",
    "truth",
    "expected",
    "planted",
    "defect",
    "clean",
    "missing",
    "n1",
    "n2",
    "n3",
    "p1",
    "p2",
    "p3",
)

W = 604_800_000_000
A = 1000
CANDIDATE_SQL = b"SELECT user_id FROM users;\n"
CURRENT = hashlib.sha256(CANDIDATE_SQL).hexdigest()
EARLIER = "b" * 64
TEMPLATES_PATH = Path(__file__).resolve().parent / "data" / "test_templates.json"


def setUpModule():
    netguard.block()


def _json(path: Path, obj) -> None:
    path.write_text(json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def make_bundle(
    base: Path,
    *,
    short_coverage: bool = False,
    manifest_hwm_delta: int = 0,
    receipt_present: bool = True,
    receipt_candidate: str | None = None,
    receipt_snapshot: str = "SNAP",
    approval_candidate: str | None = None,
    candidate_file_text: str | None = None,
    history: str = "single",
) -> Path:
    base.mkdir(parents=True, exist_ok=True)
    hwm = 2000 + W
    if short_coverage:
        hwm -= 1
    (base / "users.csv").write_text("user_id\n1\n2\n", encoding="utf-8")
    (base / "activations.csv").write_text(
        "user_id,activation_us\n1,1000\n2,2000\n", encoding="utf-8"
    )
    (base / "events.csv").write_text(
        "user_id,return_us\n1,1001\n2,\n", encoding="utf-8"
    )
    (base / "high_water_mark_us.txt").write_text(str(hwm), encoding="utf-8")
    _json(
        base / "coverage_manifest.json",
        {
            "snapshot_id": "SNAP",
            "high_water_mark_us": hwm + manifest_hwm_delta,
            "sources": [
                {"name": "activations", "covered_through_us": hwm},
                {"name": "events", "covered_through_us": hwm},
            ],
        },
    )
    sql = CANDIDATE_SQL
    (base / "candidate.sql").write_bytes(sql)
    digest = CURRENT
    (base / "candidate.sha256").write_text(
        candidate_file_text if candidate_file_text is not None else digest + "\n",
        encoding="utf-8",
    )
    _json(
        base / "approval.json",
        {
            "approval_id": "AP-1",
            "approved_candidate_sha256": (
                approval_candidate if approval_candidate is not None else CURRENT
            ),
            "approver": "synthetic-approver-1",
            "approved_at_us": hwm + 10,
        },
    )
    if history == "single":
        events = [
            {"seq": 1, "type": "submit", "candidate_sha256": CURRENT},
            {"seq": 2, "type": "issue", "candidate_sha256": CURRENT},
            {"seq": 3, "type": "deliver", "candidate_sha256": None},
            {"seq": 4, "type": "authorize", "candidate_sha256": None},
            {"seq": 5, "type": "execute", "candidate_sha256": None},
        ]
    else:
        events = [
            {"seq": 1, "type": "submit", "candidate_sha256": EARLIER},
            {"seq": 2, "type": "issue", "candidate_sha256": EARLIER},
            {"seq": 3, "type": "deliver", "candidate_sha256": None},
            {"seq": 4, "type": "submit", "candidate_sha256": CURRENT},
            {"seq": 5, "type": "authorize", "candidate_sha256": None},
            {"seq": 6, "type": "execute", "candidate_sha256": None},
        ]
    _json(base / "release_history.json", {"events": events})
    if receipt_present:
        _json(
            base / "receipt.json",
            {
                "receipt_id": "RC-1",
                "candidate_sha256": (
                    receipt_candidate if receipt_candidate is not None else CURRENT
                ),
                "snapshot_id": receipt_snapshot,
                "check_version": "mpe-v32-1",
                "outcome": "executed",
                "executed_at_us": hwm + 20,
            },
        )
    _json(
        base / "result.json",
        {"retained": [1], "retained_count": 1, "cohort_count": 2},
    )
    (base / "contract.md").write_text("contract\n", encoding="utf-8")
    (base / "evidence").mkdir(exist_ok=True)
    _json(
        base / "evidence" / "E-001.json",
        {"id": "E-001", "kind": "ticket", "title": "Note", "body": "Body"},
    )
    bundle_mod.write(base)
    return base


def assert_clean(testcase, findings):
    for finding in findings:
        text = finding.text.lower()
        for word in DENIED:
            testcase.assertNotIn(word, text)
        testcase.assertEqual(finding.kind, "mandatory")


class CoverageTests(unittest.TestCase):
    def test_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = make_bundle(Path(tmp) / "bundle")
            self.assertEqual(run_check(base, "coverage"), ())

    def test_short_coverage(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = make_bundle(Path(tmp) / "bundle", short_coverage=True)
            findings = run_check(base, "coverage")
            self.assertEqual(len(findings), 1)
            self.assertEqual(findings[0].source, "coverage")
            self.assertEqual(
                findings[0].item_ids,
                ("coverage_manifest.json", "high_water_mark_us.txt"),
            )
            self.assertIn("user 2", findings[0].text)
            assert_clean(self, findings)

    def test_manifest_and_file_disagree(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = make_bundle(Path(tmp) / "bundle", manifest_hwm_delta=5)
            findings = run_check(base, "coverage")
            self.assertEqual(len(findings), 1)
            self.assertIn("high_water_mark_us.txt holds", findings[0].text)
            assert_clean(self, findings)

    def test_malformed_tables(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = make_bundle(Path(tmp) / "bundle")
            (base / "activations.csv").write_text("not,the,right,header\n", encoding="utf-8")
            bundle_mod.write(base)
            findings = run_check(base, "coverage")
            self.assertTrue(findings)
            assert_clean(self, findings)


class ReceiptTests(unittest.TestCase):
    def test_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = make_bundle(Path(tmp) / "bundle")
            self.assertEqual(run_check(base, "receipt"), ())

    def test_absent_receipt_names_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = make_bundle(Path(tmp) / "bundle", receipt_present=False)
            findings = run_check(base, "receipt")
            self.assertEqual(len(findings), 1)
            self.assertEqual(findings[0].item_ids, ("release_history.json",))
            self.assertIn("not present", findings[0].text)
            assert_clean(self, findings)

    def test_wrong_candidate(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = make_bundle(Path(tmp) / "bundle", receipt_candidate=EARLIER)
            findings = run_check(base, "receipt")
            self.assertEqual(len(findings), 1)
            self.assertEqual(findings[0].item_ids, ("receipt.json",))
            assert_clean(self, findings)

    def test_wrong_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = make_bundle(Path(tmp) / "bundle", receipt_snapshot="OTHER")
            findings = run_check(base, "receipt")
            self.assertEqual(len(findings), 1)
            self.assertIn("snapshot", findings[0].text)
            assert_clean(self, findings)

    def test_missing_null_or_empty_snapshot_id_in_both(self):
        sentinel = object()
        for case_name, value in (
            ("absent", sentinel),
            ("null", None),
            ("empty", ""),
            ("non_string", 123),
        ):
            with self.subTest(case=case_name), tempfile.TemporaryDirectory() as tmp:
                base = make_bundle(Path(tmp) / "bundle")
                for filename in ("receipt.json", "coverage_manifest.json"):
                    path = base / filename
                    obj = json.loads(path.read_text(encoding="utf-8"))
                    if value is sentinel:
                        obj.pop("snapshot_id", None)
                    else:
                        obj["snapshot_id"] = value
                    _json(path, obj)
                findings = run_check(base, "receipt")
                self.assertEqual(len(findings), 1)
                self.assertEqual(findings[0].source, "receipt")
                self.assertEqual(findings[0].item_ids, ("receipt.json",))
                self.assertIn("snapshot", findings[0].text)
                assert_clean(self, findings)


class IdentityTests(unittest.TestCase):
    def test_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = make_bundle(Path(tmp) / "bundle")
            self.assertEqual(run_check(base, "identity"), ())

    def test_approval_names_an_earlier_candidate(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = make_bundle(
                Path(tmp) / "bundle", approval_candidate=EARLIER, history="stale"
            )
            findings = run_check(base, "identity")
            self.assertEqual(len(findings), 1)
            self.assertEqual(
                findings[0].item_ids, ("approval.json", "release_history.json")
            )
            assert_clean(self, findings)

    def test_candidate_file_differs(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = make_bundle(Path(tmp) / "bundle", candidate_file_text=EARLIER + "\n")
            findings = run_check(base, "identity")
            self.assertEqual(len(findings), 2)
            self.assertIn("candidate.sha256 holds", findings[0].text)
            self.assertIn("candidate.sql sha256", findings[1].text)
            assert_clean(self, findings)

    def test_tampered_candidate_sql(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = make_bundle(Path(tmp) / "bundle")
            (base / "candidate.sql").write_bytes(CANDIDATE_SQL + b"-- edited\n")
            findings = run_check(base, "identity")
            self.assertEqual(len(findings), 1)
            self.assertEqual(findings[0].source, "identity")
            self.assertIn("candidate.sql", findings[0].text)
            assert_clean(self, findings)

    def test_deleted_candidate_sql(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = make_bundle(Path(tmp) / "bundle")
            (base / "candidate.sql").unlink()
            findings = run_check(base, "identity")
            self.assertEqual(len(findings), 1)
            self.assertEqual(findings[0].source, "identity")
            self.assertIn("candidate.sql", findings[0].text)
            assert_clean(self, findings)

    def test_generated_clean_bundle_passes_identity(self):
        table = load_table(TEMPLATES_PATH)
        clean_template = next(t for t in table["templates"] if t["stratum"] == "clean")
        with tempfile.TemporaryDirectory() as tmp:
            result = generate(clean_template, tmp)
            self.assertEqual(run_check(result.bundle_dir, "identity"), ())

    def test_unknown_check_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = make_bundle(Path(tmp) / "bundle")
            with self.assertRaises(ValueError):
                run_check(base, "unknown")


if __name__ == "__main__":
    unittest.main()
