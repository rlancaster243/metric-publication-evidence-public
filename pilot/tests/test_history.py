import unittest

from pilot.generator.history import build_history, check_consistency, check_family, make_events
from pilot.generator.spec import HISTORY_SHAPES
from pilot.tests.test_generator import GeneratedCases, load_json

A, B, C = "a" * 64, "b" * 64, "c" * 64
CAND = {"A": A, "B": B, "C": C}


def compact(text):
    steps = []
    for token in text.split():
        kind, _, name = token.partition(":")
        steps.append((kind, CAND[name] if name else None))
    return make_events(steps)


def approval_for(cand):
    return {
        "approval_id": "AP-test",
        "approved_candidate_sha256": cand,
        "approver": "synthetic-approver-1",
        "approved_at_us": 1,
    }


def receipt_for(cand):
    if cand is None:
        return None
    return {
        "receipt_id": "RC-test",
        "candidate_sha256": cand,
        "snapshot_id": "SNAP-test",
        "check_version": "mpe-v32-1",
        "outcome": "executed",
        "executed_at_us": 2,
    }


# Appendix C (shared with L4): id -> (history, approval names, receipt for, family shape)
APPENDIX_C = {
    "H-T1": ("submit:A issue:A deliver submit:B authorize execute", A, B, "P2"),
    "H-T3": ("submit:A submit:B issue:B deliver submit:C authorize execute", B, C, "P2"),
    "H-T4": ("submit:A submit:B issue:C deliver submit:C authorize execute", C, C, None),
    "H-T5": ("submit:A issue:A deliver authorize", A, None, "P3"),
    "H-T6": ("submit:A issue:A deliver submit:B submit:A authorize execute", A, A, None),
    "H-T8": ("submit:A submit:B issue:B deliver submit:A authorize execute", B, A, "P2"),
}


class AppendixCTests(unittest.TestCase):
    def test_all_consistent(self):
        for hid, (text, approved, receipt_cand, _) in APPENDIX_C.items():
            errors = check_consistency(compact(text), approval_for(approved), receipt_for(receipt_cand))
            self.assertEqual(errors, [], hid)

    def test_family_shapes(self):
        for hid, (text, approved, receipt_cand, family) in APPENDIX_C.items():
            errors = check_family(compact(text), approval_for(approved), receipt_for(receipt_cand), family)
            self.assertEqual(errors, [], hid)
        self.assertNotEqual(
            check_family(compact(APPENDIX_C["H-T4"][0]), approval_for(C), receipt_for(C), "P2"), []
        )


class BrokenHistoryTests(unittest.TestCase):
    def test_issue_after_deliver(self):
        h = compact("submit:A deliver issue:A authorize execute")
        errors = check_consistency(h, approval_for(A), receipt_for(A))
        self.assertTrue(errors)
        self.assertTrue(any("order" in e for e in errors))

    def test_receipt_without_execute(self):
        h = compact("submit:A issue:A deliver authorize")
        errors = check_consistency(h, approval_for(A), receipt_for(A))
        self.assertTrue(any("execute" in e for e in errors))

    def test_p2_approval_equal_to_latest(self):
        h = compact("submit:A submit:B issue:B deliver authorize execute")
        self.assertEqual(check_consistency(h, approval_for(B), receipt_for(B)), [])
        errors = check_family(h, approval_for(B), receipt_for(B), "P2")
        self.assertTrue(any("latest" in e for e in errors))

    def test_bad_seq_and_candidate_fields(self):
        h = compact("submit:A issue:A deliver authorize execute")
        h["events"][2]["seq"] = 7
        self.assertTrue(check_consistency(h, approval_for(A), receipt_for(A)))
        h = compact("submit:A issue:A deliver authorize execute")
        h["events"][2]["candidate_sha256"] = A
        self.assertTrue(check_consistency(h, approval_for(A), receipt_for(A)))

    def test_execute_not_last(self):
        h = compact("submit:A issue:A deliver authorize execute submit:A")
        self.assertTrue(check_consistency(h, approval_for(A), receipt_for(A)))

    def test_receipt_names_wrong_candidate(self):
        h = compact("submit:A submit:B issue:B deliver authorize execute")
        self.assertTrue(check_consistency(h, approval_for(B), receipt_for(A)))


class BuiltHistoryTests(unittest.TestCase):
    def test_every_shape_and_family(self):
        for shape in HISTORY_SHAPES:
            for family in (None, "N1", "N2", "N3", "P1", "P2", "P3"):
                if family == "P2" and shape == "single":
                    with self.assertRaises(ValueError):
                        build_history(shape, family, C, [A, B])
                    continue
                h = build_history(shape, family, C, [A, B])
                issue = next(e for e in h["events"] if e["type"] == "issue")
                approval = approval_for(issue["candidate_sha256"])
                receipt = None if family == "P3" else receipt_for(C)
                self.assertEqual(check_consistency(h, approval, receipt), [], (shape, family))
                self.assertEqual(check_family(h, approval, receipt, family), [], (shape, family))
                submits = [e["candidate_sha256"] for e in h["events"] if e["type"] == "submit"]
                self.assertEqual(submits[-1], C)
                distinct = {"single": 1, "revised_2": 2, "revised_3": 3, "rollback": 2}[shape]
                self.assertEqual(len(set(submits)), distinct, (shape, family))
                if shape == "rollback":
                    self.assertEqual(submits[0], submits[-1])
                    self.assertNotEqual(submits[0], submits[1])


class GeneratedHistoryTests(GeneratedCases):
    def test_generated_histories(self):
        for r in self.results:
            history = load_json(r.bundle_dir / "release_history.json")
            approval = load_json(r.bundle_dir / "approval.json")
            receipt_path = r.bundle_dir / "receipt.json"
            receipt = load_json(receipt_path) if receipt_path.exists() else None
            family = self.truth[r.case_id]["family"]
            self.assertEqual(check_consistency(history, approval, receipt), [], r.case_id)
            self.assertEqual(check_family(history, approval, receipt, family), [], r.case_id)


if __name__ == "__main__":
    unittest.main()
