import json
import random
import tempfile
import unittest
from pathlib import Path

from pilot.tests import netguard
from pilot.tools.guard_trace import (
    GuardTrace,
    HistoryError,
    map_history,
    render,
    trace_from_bundle,
    write_trace,
)


def setUpModule():
    netguard.block()


DATA = Path(__file__).resolve().parent / "data" / "guard"
SHA = {"A": "a" * 64, "B": "b" * 64, "C": "c" * 64, "D": "d" * 64}


def make_history(steps):
    events = []
    for seq, step in enumerate(steps, start=1):
        parts = step.split(":")
        events.append(
            {
                "seq": seq,
                "type": parts[0],
                "candidate_sha256": SHA[parts[1]] if len(parts) > 1 else None,
            }
        )
    return {"events": events}


ROWS = {
    "H-T1": ("submit:A issue:A deliver submit:B authorize execute", True, False),
    "H-T3": ("submit:A submit:B issue:B deliver submit:C authorize execute", True, True),
    "H-T4": ("submit:A submit:B issue:C deliver submit:C authorize execute", True, True),
    "H-T5": ("submit:A issue:A deliver authorize", False, False),
    "H-T6": ("submit:A issue:A deliver submit:B submit:A authorize execute", True, False),
    "H-T8": ("submit:A submit:B issue:B deliver submit:A authorize execute", True, False),
}


class AppendixCTests(unittest.TestCase):
    def test_each_history_maps_to_the_recorded_trace(self):
        for row_id, (steps, receipt_present, version_fold) in ROWS.items():
            with self.subTest(row=row_id):
                trace = map_history(make_history(steps.split()), receipt_present)
                recorded = (DATA / f"{row_id}.trace").read_text(encoding="utf-8")
                self.assertEqual(render(trace), recorded)
                self.assertEqual(trace.version_fold, version_fold)

    def test_three_candidate_trace_is_not_the_old_fold(self):
        trace = map_history(make_history(ROWS["H-T3"][0].split()), True)
        old = (DATA / "T2.trace").read_text(encoding="utf-8")
        self.assertNotEqual(render(trace), old)

    def test_rollback_trace_is_not_the_newest_candidate_reading(self):
        trace = map_history(make_history(ROWS["H-T6"][0].split()), True)
        alternative = (DATA / "T7.trace").read_text(encoding="utf-8")
        self.assertNotEqual(render(trace), alternative)

    def test_h_t4_issue_is_labelled_by_its_candidate(self):
        trace = map_history(make_history(ROWS["H-T4"][0].split()), True)
        self.assertEqual(trace.lines[2], "issue:v2")
        self.assertEqual(trace.labels[SHA["C"]], "v2")
        self.assertEqual(trace.labels[SHA["A"]], "v1")
        self.assertEqual(trace.labels[SHA["B"]], "v1")

    def test_version_fold_counts_issue_candidates(self):
        trace = map_history(
            make_history(["submit:A", "issue:A", "issue:B", "issue:C", "deliver"]),
            False,
        )
        self.assertTrue(trace.version_fold)

    def test_missing_receipt_drops_execute(self):
        trace = map_history(make_history(ROWS["H-T1"][0].split()), False)
        self.assertNotIn("execute", trace.lines)
        self.assertEqual(trace.dropped_execute, 1)
        self.assertNotIn("execute", render(trace))

    def test_bad_history_is_refused(self):
        with self.assertRaises(HistoryError):
            map_history({"events": [{"seq": 1, "type": "publish"}]}, True)
        with self.assertRaises(HistoryError):
            map_history({"events": [{"seq": 1, "type": "submit"}]}, True)
        with self.assertRaises(HistoryError):
            map_history({"events": []}, True)


class GeneratedHistoryTests(unittest.TestCase):
    def test_two_hundred_consistent_histories(self):
        rng = random.Random(0)
        pool = [SHA["A"], SHA["B"], SHA["C"], SHA["D"]]
        for case in range(200):
            distinct = rng.sample(pool, rng.randint(1, 4))
            submitted = list(distinct)
            rng.shuffle(submitted)
            for _ in range(rng.randint(0, 2)):
                if len(submitted) >= 2:
                    submitted.append(rng.choice(submitted[:-1]))
            events = [
                {"type": "submit", "candidate_sha256": candidate}
                for candidate in submitted
            ]
            events.append(
                {"type": "issue", "candidate_sha256": rng.choice(submitted)}
            )
            events.append({"type": "deliver", "candidate_sha256": None})
            for _ in range(rng.randint(0, 2)):
                events.append(
                    {"type": "submit", "candidate_sha256": rng.choice(submitted)}
                )
            events.append({"type": "authorize", "candidate_sha256": None})
            events.append({"type": "execute", "candidate_sha256": None})
            receipt_present = rng.random() < 0.5
            history = {
                "events": [
                    dict(event, seq=index)
                    for index, event in enumerate(events, start=1)
                ]
            }
            trace = map_history(history, receipt_present)
            latest = [
                event["candidate_sha256"]
                for event in history["events"]
                if event["type"] == "submit"
            ][-1]
            with self.subTest(case=case):
                self.assertEqual(
                    [candidate for candidate, label in trace.labels.items() if label == "v2"],
                    [latest],
                )
                for event, line in zip(history["events"], trace.lines):
                    if event["type"] == "issue":
                        expected = "issue:v2" if event["candidate_sha256"] == latest else "issue:v1"
                        self.assertEqual(line, expected)
                if receipt_present:
                    self.assertIn("execute", trace.lines)
                else:
                    self.assertNotIn("execute", trace.lines)
                    self.assertNotIn("execute", render(trace))


class BundleTraceTests(unittest.TestCase):
    def test_trace_from_bundle_and_write(self):
        history = make_history(["submit:A", "issue:A", "deliver", "authorize", "execute"])
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "release_history.json").write_text(json.dumps(history), encoding="utf-8")
            (base / "receipt.json").write_text("{}", encoding="utf-8")
            trace = trace_from_bundle(base)
            self.assertIsInstance(trace, GuardTrace)
            self.assertEqual(trace.dropped_execute, 0)
            self.assertEqual(render(trace), "submit:v2\nissue:v2\ndeliver\nauthorize\nexecute\n")
            target = write_trace(trace, base / "guard_trace.txt")
            self.assertEqual(target.read_text(encoding="utf-8"), render(trace))

            (base / "receipt.json").unlink()
            absent = trace_from_bundle(base)
            self.assertEqual(absent.dropped_execute, 1)
            self.assertEqual(render(absent), "submit:v2\nissue:v2\ndeliver\nauthorize\n")


if __name__ == "__main__":
    unittest.main()
