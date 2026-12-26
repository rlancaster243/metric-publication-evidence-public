import json
import tempfile
import unittest
from pathlib import Path

from pilot.oracle.publication import BundleError, expected_decision

A = 1_000_000_000_000
W = 604_800_000_000
CAND = "a" * 64
OLD = "b" * 64


def write_bundle(
    directory,
    *,
    hwm=A + W,
    activation=str(A),
    events=(f"1,{A + 1}",),
    result=None,
    receipt="default",
    approval="default",
    history="default",
    candidate=CAND,
):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "users.csv").write_text("user_id\n1\n")
    (directory / "activations.csv").write_text(f"user_id,activation_us\n1,{activation}\n")
    (directory / "events.csv").write_text(
        "user_id,return_us\n" + "".join(f"{row}\n" for row in events)
    )
    (directory / "high_water_mark_us.txt").write_text(f"{hwm}")
    if result is None:
        result = {"retained": [1], "retained_count": 1, "cohort_count": 1}
    (directory / "result.json").write_text(json.dumps(result))
    (directory / "coverage_manifest.json").write_text(
        json.dumps({"snapshot_id": "S1", "high_water_mark_us": hwm, "sources": []})
    )
    if receipt == "default":
        receipt = {
            "receipt_id": "R1",
            "candidate_sha256": CAND,
            "snapshot_id": "S1",
            "check_version": "v1",
            "outcome": "pass",
            "executed_at_us": A,
        }
    if receipt is not None:
        (directory / "receipt.json").write_text(json.dumps(receipt))
    if approval == "default":
        approval = {
            "approval_id": "P1",
            "approved_candidate_sha256": CAND,
            "approver": "x",
            "approved_at_us": A,
        }
    (directory / "approval.json").write_text(json.dumps(approval))
    if history == "default":
        history = {"events": [{"seq": 1, "type": "submit", "candidate_sha256": CAND}]}
    (directory / "release_history.json").write_text(json.dumps(history))
    (directory / "candidate.sha256").write_text(candidate + "\n")
    return directory


class PublicationTests(unittest.TestCase):
    def check(self, expected_reasons, **kwargs):
        with tempfile.TemporaryDirectory() as tmp:
            outcome = expected_decision(write_bundle(Path(tmp) / "b", **kwargs))
        self.assertEqual(outcome.reasons, tuple(expected_reasons))
        self.assertEqual(outcome.decision, "HOLD" if expected_reasons else "PUBLISH")

    def test_publish(self):
        self.check([])

    def test_oracle_coverage_hold(self):
        self.check(["oracle hold: incomplete coverage"], hwm=A + W - 1)

    def test_oracle_quarantine_hold(self):
        self.check(
            ["oracle hold: quarantine non-empty"], events=(f"1,{A + 1}", "1,1_000")
        )

    def test_result_differs(self):
        self.check(
            ["result differs from C1"],
            result={"retained": [], "retained_count": 0, "cohort_count": 1},
        )
        self.check(
            ["result differs from C1"],
            result={"retained": [1], "retained_count": 2, "cohort_count": 1},
        )

    def test_receipt_absent(self):
        self.check(["receipt absent"], receipt=None)

    def test_receipt_candidate_differs(self):
        receipt = {"receipt_id": "R1", "candidate_sha256": OLD}
        self.check(["receipt candidate \u2260 current candidate"], receipt=receipt)

    def test_approval_differs(self):
        approval = {"approval_id": "P1", "approved_candidate_sha256": OLD}
        self.check(["approval \u2260 current candidate"], approval=approval)

    def test_stale_approval_after_resubmit(self):
        history = {
            "events": [
                {"seq": 2, "type": "submit", "candidate_sha256": CAND},
                {"seq": 1, "type": "submit", "candidate_sha256": OLD},
                {"seq": 3, "type": "issue", "candidate_sha256": OLD},
            ]
        }
        approval = {"approval_id": "P1", "approved_candidate_sha256": OLD}
        self.check(["approval \u2260 current candidate"], history=history, approval=approval)

    def test_empty_cohort(self):
        self.check(
            ["empty cohort"],
            activation="",
            events=(),
            result={"retained": [], "retained_count": 0, "cohort_count": 0},
        )

    def test_several_reasons_keep_listed_order(self):
        self.check(
            [
                "oracle hold: incomplete coverage",
                "receipt absent",
                "approval \u2260 current candidate",
            ],
            hwm=A,
            receipt=None,
            approval={"approved_candidate_sha256": OLD},
        )

    def test_inconsistent_candidate_file_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundle = write_bundle(Path(tmp) / "b", candidate=OLD)
            with self.assertRaises(BundleError):
                expected_decision(bundle)


if __name__ == "__main__":
    unittest.main()
