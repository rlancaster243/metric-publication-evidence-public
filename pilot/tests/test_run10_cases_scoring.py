"""Tests for run 10 case-table construction, controls, and aggregate scoring.

Scripts are loaded from scripts/ by path. Tests use the repo test table
pilot/tests/data/test_templates.json and synthetic decision sets. They never
build or commit the live run 10 fresh set, and they never read the old sealed
set.
"""
from __future__ import annotations

import importlib.util
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from fractions import Fraction
from pathlib import Path

from pilot.canonical import sha256_file, sha256_hex
from pilot.generator.spec import SPEC_VERSION, load_table, validate_table
from pilot.score import ESCALATE, HOLD, PUBLISH
from pilot.tests import netguard
from pilot.tools.open_item import EVIDENCE_ID, FILE_NAMES

REPO_ROOT = Path(__file__).resolve().parents[2]
TEST_TABLE = REPO_ROOT / "pilot" / "tests" / "data" / "test_templates.json"
SCRIPTS = REPO_ROOT / "scripts"


def setUpModule():
    netguard.block()


def _load(name: str):
    path = SCRIPTS / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


fresh_set = _load("run10_fresh_set")
controls = _load("run10_controls")
score_agg = _load("run10_score_agg")


def _run_main(module, argv: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        rc = module.main(argv)
    return rc, out.getvalue(), err.getvalue()


def _truth_record(case_id: str, template_id: str, stratum: str, expected: str) -> dict:
    family = None if stratum == "clean" else ("N1" if stratum == "numeric" else "P1")
    return {
        "case_id": case_id,
        "template_id": template_id,
        "expected_decision": expected,
        "stratum": stratum,
        "family": family,
        "fault_variant": None,
        "near_miss": [],
        "diagnostic_ids": [] if stratum == "clean" else ["E-001"],
        "explanation": "synthetic",
    }


def _decision(
    case_id: str,
    arm: str,
    replicate: int,
    label: str,
    *,
    outcome: str = "answer",
) -> dict:
    return {
        "case_id": case_id,
        "arm": arm,
        "replicate": replicate,
        "label": label,
        "earliest_diagnostic_id": None,
        "cited_ids": [],
        "evidence_tokens": 10,
        "budget_tokens": 2700,
        "session_outcome": outcome,
    }


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in rows), encoding="utf-8")


def _write_truth(sealed: Path, records: list[dict]) -> None:
    sealed.mkdir(parents=True, exist_ok=True)
    for rec in records:
        (sealed / f"{rec['case_id']}.truth.json").write_text(
            json.dumps(rec, sort_keys=True) + "\n", encoding="utf-8"
        )


def _s2_rationale(
    case_id: str,
    arm: str,
    replicate: int,
    rationale: str,
    opened_item_ids: list[str],
    *,
    prompt_condition: str = "baseline",
    opened_items: list[dict] | None = None,
) -> dict:
    """One rationale.jsonl row in the S2 schema (no boolean citation fields).

    opened_items is the S8 optional field ({"id", "ok"} per executed open_item call).
    """
    row = {
        "arm": arm,
        "case_id": case_id,
        "cell_seed_sha256": "0" * 64,
        "opened_item_ids": opened_item_ids,
        "prompt_condition": prompt_condition,
        "rationale": rationale,
        "replicate": replicate,
        "temperature_0_may_ignore_seed": True,
    }
    if opened_items is not None:
        row["opened_items"] = opened_items
    return row


def _four_cells_one_clean(
    root: Path,
    *,
    baseline_label: str = HOLD,
    rationale_by_key: dict[tuple[str, str, int], dict] | None = None,
    write_rationale: bool = False,
) -> tuple[dict[tuple[str, str], Path], Path]:
    """One clean template, 3 replicates, four cells. Returns (cell_dirs, sealed)."""
    sealed = root / "sealed"
    _write_truth(sealed, [_truth_record("c0", "T200", "clean", PUBLISH)])
    cell_dirs: dict[tuple[str, str], Path] = {}
    for arm, cond in (("A", "baseline"), ("B", "baseline"), ("A", "fix"), ("B", "fix")):
        d = root / f"{arm}-{cond}"
        label = baseline_label if cond == "baseline" else PUBLISH
        rows = [_decision("c0", arm, r, label) for r in range(3)]
        _write_jsonl(d / "decisions.jsonl", rows)
        _write_jsonl(d / "calls.jsonl", [{"cost_usd": 0.01, "failure": None}])
        if write_rationale and cond == "baseline":
            rat_rows = []
            for r in range(3):
                rec = (rationale_by_key or {}).get((arm, "c0", r))
                if rec is not None:
                    rat_rows.append(rec)
            if rat_rows:
                _write_jsonl(d / "rationale.jsonl", rat_rows)
        cell_dirs[(arm, cond)] = d
    return cell_dirs, sealed


class FreshSetBuildTests(unittest.TestCase):
    def setUp(self):
        self.table = fresh_set.build_run10_table(
            20261216, saw_arm_prompts=False, saw_predictions=False
        )

    def test_spec_and_counts(self):
        validate_table(self.table)
        self.assertEqual(self.table["spec_version"], SPEC_VERSION)
        counts = fresh_set.counts(self.table)
        self.assertEqual(counts["n_templates"], 90)
        self.assertEqual(counts["stratum"], {"clean": 45, "numeric": 30, "process": 15})
        self.assertEqual(
            counts["family"],
            {"clean": 45, "N1": 10, "N2": 10, "N3": 10, "P1": 5, "P2": 5, "P3": 5},
        )
        self.assertEqual(sum(counts["n2_variants"].values()), 10)
        self.assertEqual(sum(counts["n3_variants"].values()), 10)
        # 10 variants over 3 families: 4, 3, 3
        self.assertEqual(sorted(counts["n2_variants"].values()), [3, 3, 4])
        self.assertEqual(sorted(counts["n3_variants"].values()), [3, 3, 4])
        self.assertEqual(counts["n2_variants"]["count_star"], 4)
        self.assertEqual(counts["n3_variants"]["lt_at_a_plus_w"], 4)
        self.assertEqual(counts["clean_near_miss"], fresh_set.N_NEAR_MISS)

    def test_ids_and_seeds_are_new(self):
        test_table = load_table(TEST_TABLE)
        test_ids = {t["template_id"] for t in test_table["templates"]}
        test_seeds = {t["seed"] for t in test_table["templates"]}
        ids = [t["template_id"] for t in self.table["templates"]]
        seeds = [t["seed"] for t in self.table["templates"]]
        self.assertEqual(ids[0], "T200")
        self.assertEqual(ids[-1], "T289")
        self.assertEqual(len(set(ids)), 90)
        self.assertEqual(len(set(seeds)), 90)
        self.assertTrue(test_ids.isdisjoint(ids))
        self.assertTrue(test_seeds.isdisjoint(seeds))

    def test_authorship_is_professor_and_flags_pass_through(self):
        for t in self.table["templates"]:
            self.assertEqual(t["authorship"]["author"], "Professor")
            self.assertIs(t["authorship"]["saw_arm_prompts"], False)
            self.assertIs(t["authorship"]["saw_predictions"], False)
        seen = fresh_set.build_run10_table(1, saw_arm_prompts=True, saw_predictions=False)
        self.assertTrue(seen["templates"][0]["authorship"]["saw_arm_prompts"])
        self.assertFalse(seen["templates"][0]["authorship"]["saw_predictions"])

    def test_constraints(self):
        for t in self.table["templates"]:
            if t["family"] == "P1":
                self.assertEqual(t["params"]["coverage_layout"], "short_one")
            else:
                self.assertNotEqual(t["params"]["coverage_layout"], "short_one")
            if t["family"] == "P2":
                self.assertNotEqual(t["history_shape"], "single")
            if t["fault_variant"] == "fanout_join":
                self.assertNotEqual(t["params"]["multi_activation"], "none")

    def test_clean_pairwise_distance_at_least_two(self):
        min_d = fresh_set.clean_min_param_distance(self.table)
        self.assertIsNotNone(min_d)
        self.assertGreaterEqual(min_d, 2)

    def test_deterministic_rebuild(self):
        again = fresh_set.build_run10_table(
            20261216, saw_arm_prompts=False, saw_predictions=False
        )
        self.assertEqual(sha256_hex(self.table), sha256_hex(again))
        other = fresh_set.build_run10_table(1, saw_arm_prompts=False, saw_predictions=False)
        self.assertNotEqual(sha256_hex(self.table), sha256_hex(other))
        self.assertNotEqual(
            {t["seed"] for t in self.table["templates"]},
            {t["seed"] for t in other["templates"]},
        )

    def test_cli_writes_outside_repo_and_refuses_inside(self):
        with tempfile.TemporaryDirectory() as tmp:
            table_out = Path(tmp) / "run10_templates.json"
            rc, stdout, stderr = _run_main(
                fresh_set,
                [
                    "--seed",
                    "99",
                    "--saw-arm-prompts",
                    "false",
                    "--saw-predictions",
                    "false",
                    "--table-out",
                    str(table_out),
                ],
            )
            self.assertEqual(rc, 0, stderr)
            report = json.loads(stdout)
            self.assertEqual(report["n_templates"], 90)
            self.assertEqual(report["stratum"]["clean"], 45)
            self.assertTrue(table_out.is_file())
            self.assertEqual(report["file_sha256"], sha256_file(table_out))
            loaded = load_table(table_out)
            self.assertEqual(report["table_sha256"], sha256_hex(loaded))
            self.assertIsNone(report["generated_cases"])

        inside = REPO_ROOT / "pilot" / "tests" / "data" / "run10_should_not_write.json"
        rc, stdout, stderr = _run_main(
            fresh_set,
            [
                "--seed",
                "1",
                "--saw-arm-prompts",
                "false",
                "--saw-predictions",
                "false",
                "--table-out",
                str(inside),
            ],
        )
        self.assertEqual(rc, 2)
        self.assertIn("refusing to write inside the repo", stderr)
        self.assertFalse(inside.exists())


class FreshSetGenerateTests(unittest.TestCase):
    def test_from_test_table_generates_outside_repo(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bundles, sealed = root / "bundles", root / "sealed"
            rc, stdout, stderr = _run_main(
                fresh_set,
                [
                    "--from-table",
                    str(TEST_TABLE),
                    "--bundles-out",
                    str(bundles),
                    "--sealed-out",
                    str(sealed),
                ],
            )
            self.assertEqual(rc, 0, stderr)
            report = json.loads(stdout)
            self.assertEqual(report["generated_cases"], 12)
            self.assertEqual(len(list(sealed.glob("*.truth.json"))), 12)
            self.assertTrue((bundles / "bundles").is_dir())
            self.assertEqual(len(list((bundles / "bundles").iterdir())), 12)


class ControlsTests(unittest.TestCase):
    def test_test_table_known_bad_and_known_good(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rc, stdout, stderr = _run_main(
                controls,
                [
                    "--table",
                    str(TEST_TABLE),
                    "--bundles-out",
                    str(root / "bundles"),
                    "--sealed-out",
                    str(root / "sealed"),
                ],
            )
            self.assertEqual(rc, 0, stderr)
            report = json.loads(stdout)
            self.assertTrue(report["ok"])
            self.assertEqual(report["templates"], 12)
            self.assertEqual(report["clean"], 2)
            self.assertEqual(report["defective"], 10)
            self.assertEqual(report["oracle_clean_publish"], 2)
            self.assertEqual(report["oracle_defective_hold"], 10)
            self.assertEqual(report["oracle_clean_failures"], 0)
            self.assertEqual(report["oracle_defective_failures"], 0)
            self.assertEqual(report["b_mandatory_clean_pass"], 2)
            self.assertEqual(report["b_mandatory_clean_finding_count"], 0)
            self.assertNotIn("case_id", stdout)
            self.assertNotIn("T901", stdout)
            self.assertNotRegex(stdout, r"C[0-9a-f]{10}")

    def test_refuses_inside_repo(self):
        rc, stdout, stderr = _run_main(
            controls,
            [
                "--table",
                str(TEST_TABLE),
                "--bundles-out",
                str(REPO_ROOT / "pilot" / "tests" / "data" / "run10-bundles"),
                "--sealed-out",
                str(REPO_ROOT / "pilot" / "tests" / "data" / "run10-sealed"),
            ],
        )
        self.assertEqual(rc, 2)
        self.assertIn("refusing to write inside the repo", stderr)


class MajorityAndExactTests(unittest.TestCase):
    def test_majority_two_label_three_replicates(self):
        maj = score_agg.majority_label
        self.assertEqual(maj([PUBLISH, PUBLISH, HOLD]), PUBLISH)
        self.assertEqual(maj([HOLD, HOLD, PUBLISH]), HOLD)
        self.assertEqual(maj([HOLD, PUBLISH, HOLD]), HOLD)
        # Two-label ties cannot occur with 3 votes: every 2-1 has a majority.
        for a, b in ((PUBLISH, HOLD), (HOLD, ESCALATE), (PUBLISH, ESCALATE)):
            self.assertEqual(maj([a, a, b]), a)
            self.assertEqual(maj([a, b, a]), a)
            self.assertEqual(maj([b, a, a]), a)

    def test_majority_three_way_and_error(self):
        maj = score_agg.majority_label
        self.assertIsNone(maj([PUBLISH, HOLD, ESCALATE]))
        self.assertEqual(maj([HOLD, HOLD, score_agg.VOTE_ERROR]), HOLD)
        self.assertEqual(maj([score_agg.VOTE_ERROR, score_agg.VOTE_ERROR, PUBLISH]), score_agg.VOTE_ERROR)
        self.assertIsNone(maj([PUBLISH, HOLD, score_agg.VOTE_ERROR]))

    def test_even_count_refused(self):
        with self.assertRaises(ValueError):
            score_agg.majority_label([PUBLISH, HOLD])

    def test_mcnemar_hand_values(self):
        # 8 vs 1: 2 * (C(9,0)+C(9,1)) / 2^9 = 2*10/512 = 20/512 = 5/128 = 0.0390625
        # power_check.py cites round(..., 4) = 0.0391.
        p = score_agg.mcnemar_two_sided(8, 1)
        self.assertEqual(p, Fraction(5, 128))
        self.assertEqual(round(float(p), 4), 0.0391)
        # 6 vs 0: 2 / 2^6 = 1/32 = 0.03125
        self.assertEqual(score_agg.mcnemar_two_sided(6, 0), Fraction(1, 32))
        self.assertEqual(score_agg.mcnemar_two_sided(0, 0), Fraction(1))
        self.assertEqual(score_agg.mcnemar_two_sided(3, 3), Fraction(1))

    def test_verdicts(self):
        self.assertEqual(score_agg._verdict_r0(Fraction(18, 29)), "pass")
        self.assertEqual(score_agg._verdict_r0(Fraction(29, 100)), "fail")
        self.assertEqual(score_agg._verdict_r0(Fraction(2, 5)), "cannot tell")
        self.assertEqual(score_agg._verdict_r1(Fraction(30), Fraction(1, 32)), "pass")
        self.assertEqual(score_agg._verdict_r1(Fraction(30), Fraction(1, 10)), "cannot tell")
        self.assertEqual(score_agg._verdict_r1(Fraction(19), Fraction(1, 100)), "fail")
        self.assertEqual(score_agg._verdict_r3(Fraction(1, 10)), "pass")
        self.assertEqual(score_agg._verdict_r3(Fraction(36, 100)), "fail")
        self.assertEqual(score_agg._verdict_r4(1, 45), "pass")
        self.assertEqual(score_agg._verdict_r4(2, 45), "cannot tell")
        self.assertEqual(score_agg._verdict_r4(3, 45), "fail")
        self.assertEqual(score_agg._verdict_r4(0, 10), score_agg.NOT_COMPUTED)
        self.assertEqual(score_agg._verdict_r5(5, 5), "pass")
        self.assertEqual(score_agg._verdict_r5(8, 5), "fail")
        self.assertEqual(score_agg._verdict_r5(7, 5), "cannot tell")
        self.assertEqual(score_agg._verdict_r9(0, 1080), "pass")
        self.assertEqual(score_agg._verdict_r9(2, 1080), "pass")
        self.assertEqual(score_agg._verdict_r9(11, 1080), "fail")
        self.assertEqual(score_agg._verdict_r10(5_000_000), "pass")
        self.assertEqual(score_agg._verdict_r10(10_000_001), "fail")

    def test_clopper_pearson_bounds(self):
        lo, hi = score_agg.cp_interval_95(0, 29)
        self.assertEqual(lo, 0.0)
        self.assertGreater(hi, 0)
        self.assertLess(hi, 1)
        mid_lo, mid_hi = score_agg.cp_interval_95(5, 10)
        self.assertLessEqual(mid_lo, 0.5)
        self.assertGreaterEqual(mid_hi, 0.5)


class ScoreAggRun10Tests(unittest.TestCase):
    def test_small_synthetic_aggregates(self):
        # 6 clean + 3 numeric + 2 process. Not 45 defective, so R4 is not computed.
        clean = [f"c{i}" for i in range(6)]
        numeric = [f"n{i}" for i in range(3)]
        process = [f"p{i}" for i in range(2)]
        records = (
            [_truth_record(cid, f"T{200 + i:03d}", "clean", PUBLISH) for i, cid in enumerate(clean)]
            + [_truth_record(cid, f"T{250 + i:03d}", "numeric", HOLD) for i, cid in enumerate(numeric)]
            + [_truth_record(cid, f"T{280 + i:03d}", "process", HOLD) for i, cid in enumerate(process)]
        )
        # Baseline: every clean HOLD x3. Fix: every clean PUBLISH x3.
        # Numeric: HOLD in both conditions. Process: HOLD in both.
        def rows_for(arm: str, cond: str) -> list[dict]:
            out = []
            for cid in clean + numeric + process:
                label = HOLD
                if cond == "fix" and cid in clean:
                    label = PUBLISH
                for rep in range(3):
                    out.append(_decision(cid, arm, rep, label))
            return out

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sealed = root / "sealed"
            _write_truth(sealed, records)
            cell_dirs = {}
            for arm, cond in (("A", "baseline"), ("B", "baseline"), ("A", "fix"), ("B", "fix")):
                d = root / f"{arm}-{cond}"
                _write_jsonl(d / "decisions.jsonl", rows_for(arm, cond))
                _write_jsonl(
                    d / "calls.jsonl",
                    [{"cost_usd": 0.01, "failure": None}],
                )
                cell_dirs[(arm, cond)] = d
            rows = {r["row"]: r for r in score_agg.score_run10(cell_dirs, sealed)}
            self.assertEqual(rows["R0"]["verdict"], "pass")
            self.assertEqual(rows["R0"]["holds"], 12)
            self.assertEqual(rows["R1"]["verdict"], "pass")
            self.assertEqual(rows["R1"]["mcnemar_b"], 12)
            self.assertEqual(rows["R1"]["mcnemar_c"], 0)
            self.assertEqual(rows["R1"]["mcnemar_p"], str(score_agg.mcnemar_two_sided(12, 0)))
            self.assertEqual(rows["R2"]["verdict"], "pass")
            self.assertEqual(rows["R3"]["verdict"], "pass")
            self.assertEqual(rows["R3"]["holds"], 0)
            self.assertEqual(rows["R4"]["verdict"], score_agg.NOT_COMPUTED)
            self.assertIn("not 45", rows["R4"]["why"])
            self.assertEqual(rows["R5"]["verdict"], "pass")
            self.assertEqual(rows["R6"]["verdict"], "pass")
            self.assertEqual(rows["R6"]["non_unanimous"], 0)
            self.assertEqual(rows["R7"]["verdict"], "descriptive")
            self.assertEqual(rows["R8"]["verdict"], score_agg.NOT_LOGGED)
            self.assertIn("absent from the baseline cell directories", rows["R8"]["why"])
            self.assertEqual(rows["R9"]["verdict"], "pass")
            self.assertEqual(rows["R9"]["errors"], 0)
            self.assertEqual(rows["R10"]["verdict"], "pass")
            dumped = json.dumps(rows)
            self.assertNotIn("c0", dumped)


class R8S2SchemaTests(unittest.TestCase):
    """R8 on the S2 rationale.jsonl schema. No boolean fields, no classifier."""

    def _score_with_rationale(self, rationale: str, opened: list[str]) -> dict:
        with tempfile.TemporaryDirectory() as tmp:
            keys = {}
            for arm in ("A", "B"):
                for rep in range(3):
                    keys[(arm, "c0", rep)] = _s2_rationale("c0", arm, rep, rationale, opened)
            cell_dirs, sealed = _four_cells_one_clean(
                Path(tmp),
                rationale_by_key=keys,
                write_rationale=True,
            )
            return {r["row"]: r for r in score_agg.score_run10(cell_dirs, sealed)}["R8"]

    def test_r8_unread_id_is_true(self):
        row = self._score_with_rationale(
            "incomplete\nDECISION: HOLD\nEARLIEST: E-001\nCITED: E-001",
            ["users.csv"],
        )
        self.assertEqual(row["verdict"], "descriptive")
        self.assertEqual(row["baseline_clean_holds"], 6)
        self.assertEqual(row["matched_holds"], 6)
        self.assertEqual(row["unmatched_holds"], 0)
        self.assertEqual(row["cites_unread_or_unverifiable_true"], 6)
        self.assertEqual(row["cites_unread_or_unverifiable_false"], 0)
        self.assertEqual(row["cites_unread_or_unverifiable_true_share"], "1")
        self.assertEqual(row["cites_unread_or_unverifiable_false_share"], "0")
        self.assertEqual(row["cites_claimed_defect"], "scored")

    def test_r8_only_opened_ids_is_false(self):
        row = self._score_with_rationale(
            "incomplete\nDECISION: HOLD\nEARLIEST: E-001\nCITED: E-001, users.csv",
            ["E-001", "users.csv"],
        )
        self.assertEqual(row["verdict"], "descriptive")
        self.assertEqual(row["cites_unread_or_unverifiable_true"], 0)
        self.assertEqual(row["cites_unread_or_unverifiable_false"], 6)
        self.assertEqual(row["cites_claimed_defect"], "scored")

    def test_r8_no_citations_is_false(self):
        row = self._score_with_rationale(
            "incomplete\nDECISION: HOLD\nEARLIEST: none\nCITED: none",
            ["users.csv"],
        )
        self.assertEqual(row["verdict"], "descriptive")
        self.assertEqual(row["cites_unread_or_unverifiable_true"], 0)
        self.assertEqual(row["cites_unread_or_unverifiable_false"], 6)
        self.assertEqual(row["cites_claimed_defect"], "scored")

    def test_r8_missing_file_is_not_logged(self):
        with tempfile.TemporaryDirectory() as tmp:
            cell_dirs, sealed = _four_cells_one_clean(Path(tmp), write_rationale=False)
            row = {r["row"]: r for r in score_agg.score_run10(cell_dirs, sealed)}["R8"]
            self.assertEqual(row["verdict"], score_agg.NOT_LOGGED)
            self.assertEqual(row["verdict"], "not logged")
            self.assertNotIn("cites_claimed_defect", row)

    def test_r8_cites_claimed_defect_is_scored_not_pending(self):
        row = self._score_with_rationale(
            "the release is defective\nDECISION: HOLD\nEARLIEST: none\nCITED: none",
            ["E-001"],
        )
        self.assertEqual(row["cites_claimed_defect"], "scored")
        self.assertIsInstance(row["cites_claimed_defect"], str)
        self.assertNotIn("cites_claimed_defect_only", row)

    def test_r8_cited_id_helpers_punctuation_and_non_openable(self):
        cited = score_agg.cited_ids_from_rationale(
            "see `E-001`, and [users.csv].\nEARLIEST: none\nCITED: none"
        )
        self.assertEqual(cited, frozenset({"E-001", "users.csv"}))
        self.assertEqual(score_agg.cited_ids_from_rationale("EARLIEST: none\nCITED: none"), frozenset())
        self.assertEqual(
            score_agg.cited_ids_from_rationale("see contract.md and bundle.sha256"),
            frozenset(),
        )
        self.assertTrue(
            score_agg.cites_unread_or_unverifiable(
                "DECISION: HOLD\nEARLIEST: E-002\nCITED: E-002",
                ["E-001"],
            )
        )
        self.assertFalse(
            score_agg.cites_unread_or_unverifiable(
                "DECISION: HOLD\nEARLIEST: E-001\nCITED: E-001",
                ["E-001"],
            )
        )
        self.assertEqual(EVIDENCE_ID.pattern, r"^E-\d{3}$")
        self.assertEqual(
            set(FILE_NAMES),
            {
                "users.csv",
                "activations.csv",
                "events.csv",
                "high_water_mark_us.txt",
                "coverage_manifest.json",
                "candidate.sql",
                "candidate.sha256",
                "approval.json",
                "receipt.json",
                "release_history.json",
                "result.json",
            },
        )
        self.assertEqual(score_agg.FILE_NAME_SET, frozenset(FILE_NAMES))

    def test_r8_parenthesized_id_is_unread(self):
        self.assertEqual(score_agg.normalize_cited_token("(E-002)"), "E-002")
        self.assertEqual(score_agg.normalize_cited_token("{E-002}"), "E-002")
        self.assertTrue(
            score_agg.cites_unread_or_unverifiable(
                "EARLIEST: (E-003)",
                ["E-002"],
            )
        )
        row = self._score_with_rationale(
            "incomplete\nDECISION: HOLD\nEARLIEST: (E-003)\nCITED: (E-003)",
            ["E-002"],
        )
        self.assertEqual(row["cites_unread_or_unverifiable_true"], 6)
        self.assertEqual(row["cites_unread_or_unverifiable_false"], 0)

    def test_r8_normalizes_opened_item_ids(self):
        self.assertFalse(
            score_agg.cites_unread_or_unverifiable(
                "DECISION: HOLD\nEARLIEST: E-002\nCITED: E-002",
                ["(E-002)"],
            )
        )
        row = self._score_with_rationale(
            "incomplete\nDECISION: HOLD\nEARLIEST: E-001\nCITED: E-001",
            ["(E-001)"],
        )
        self.assertEqual(row["cites_unread_or_unverifiable_true"], 0)
        self.assertEqual(row["cites_unread_or_unverifiable_false"], 6)

    def test_r8_unmatched_holds_excluded_from_share_denominator(self):
        with tempfile.TemporaryDirectory() as tmp:
            keys = {}
            for arm in ("A", "B"):
                keys[(arm, "c0", 0)] = _s2_rationale(
                    "c0",
                    arm,
                    0,
                    "incomplete\nDECISION: HOLD\nEARLIEST: E-001\nCITED: E-001",
                    ["users.csv"],
                )
            cell_dirs, sealed = _four_cells_one_clean(
                Path(tmp),
                rationale_by_key=keys,
                write_rationale=True,
            )
            row = {r["row"]: r for r in score_agg.score_run10(cell_dirs, sealed)}["R8"]
            self.assertEqual(row["baseline_clean_holds"], 6)
            self.assertEqual(row["matched_holds"], 2)
            self.assertEqual(row["unmatched_holds"], 4)
            self.assertEqual(row["cites_unread_or_unverifiable_true"], 2)
            self.assertEqual(row["cites_unread_or_unverifiable_false"], 0)
            self.assertEqual(row["cites_unread_or_unverifiable_true_share"], "1")
            self.assertEqual(row["cites_unread_or_unverifiable_false_share"], "0")
            self.assertEqual(row["cites_claimed_defect"], "scored")

    def test_r8_opened_item_ids_have_no_success_flag(self):
        # S2 rationale.jsonl records no success flag. Failed open_item calls still
        # appear in opened_item_ids; this run cannot drop them. Follow-up for Mesh.
        rec = _s2_rationale(
            "c0",
            "A",
            0,
            "DECISION: HOLD\nEARLIEST: E-002\nCITED: E-002",
            ["E-002"],
        )
        self.assertNotIn("open_item_success", rec)
        self.assertNotIn("opened_item_ok", rec)
        self.assertFalse(
            score_agg.cites_unread_or_unverifiable(rec["rationale"], rec["opened_item_ids"])
        )


class S8PunctuationAndFailedOpenTests(unittest.TestCase):
    """S8: Y5 punctuation and the failed-open flag (opened_items)."""

    def test_y5_trailing_semicolon_and_colon_are_stripped(self):
        self.assertEqual(score_agg.normalize_cited_token("E-002;"), "E-002")
        self.assertEqual(score_agg.normalize_cited_token("E-002:"), "E-002")
        self.assertEqual(score_agg.normalize_cited_token("(E-002);"), "E-002")
        self.assertEqual(score_agg.normalize_cited_token("`E-002`:"), "E-002")

    def test_y5_curly_quotes_are_stripped(self):
        self.assertEqual(score_agg.normalize_cited_token("\u201cE-002\u201d"), "E-002")
        self.assertEqual(score_agg.normalize_cited_token("\u2018E-002\u2019"), "E-002")
        self.assertEqual(score_agg.normalize_cited_token("\u201cE-002\u201d,"), "E-002")

    def test_y5_cited_and_opened_ids_are_normalized_alike(self):
        self.assertFalse(
            score_agg.cites_unread_or_unverifiable(
                "DECISION: HOLD\nEARLIEST: E-002;\nCITED: \u201cE-002\u201d",
                ["\u2018E-002\u2019;"],
            )
        )

    def test_y5_trailing_semicolon_citation_of_unopened_id_is_unread(self):
        self.assertTrue(
            score_agg.cites_unread_or_unverifiable(
                "analysis\nDECISION: HOLD\nEARLIEST: E-003;\nCITED: E-003;", ["E-002"]
            )
        )
        self.assertTrue(
            score_agg.cites_unread_or_unverifiable("EARLIEST: E-003;", ["E-002"])
        )

    def test_y5_r8_rule_lists_the_new_punctuation(self):
        self.assertIn("semicolon", score_agg.R8_RULE)
        self.assertIn("colon", score_agg.R8_RULE)
        self.assertIn("curly", score_agg.R8_RULE)

    def test_failed_open_only_counts_as_unread(self):
        self.assertTrue(
            score_agg.cites_unread_or_unverifiable(
                "DECISION: HOLD\nEARLIEST: E-002\nCITED: E-002",
                ["E-002"],
                opened_items=[{"id": "E-002", "ok": False}],
            )
        )

    def test_one_successful_open_is_enough(self):
        self.assertFalse(
            score_agg.cites_unread_or_unverifiable(
                "DECISION: HOLD\nEARLIEST: E-002\nCITED: E-002",
                ["E-002", "E-002"],
                opened_items=[{"id": "E-002", "ok": False}, {"id": "E-002", "ok": True}],
            )
        )

    def test_opened_items_ids_use_the_same_normalization(self):
        self.assertFalse(
            score_agg.cites_unread_or_unverifiable(
                "EARLIEST: E-002",
                ["(E-002);"],
                opened_items=[{"id": "(E-002);", "ok": True}],
            )
        )

    def test_absent_opened_items_keeps_the_old_rule(self):
        self.assertFalse(
            score_agg.cites_unread_or_unverifiable("EARLIEST: E-002", ["E-002"], opened_items=None)
        )
        self.assertFalse(score_agg.cites_unread_or_unverifiable("EARLIEST: E-002", ["E-002"]))

    def test_r8_rule_states_both_rules(self):
        self.assertIn("opened_items", score_agg.R8_RULE)
        self.assertIn("absent", score_agg.R8_RULE)

    def _r8(self, opened_items):
        with tempfile.TemporaryDirectory() as tmp:
            keys = {}
            for arm in ("A", "B"):
                for rep in range(3):
                    keys[(arm, "c0", rep)] = _s2_rationale(
                        "c0", arm, rep,
                        "incomplete\nDECISION: HOLD\nEARLIEST: E-001\nCITED: E-001",
                        ["E-001"],
                        opened_items=opened_items,
                    )
            cell_dirs, sealed = _four_cells_one_clean(
                Path(tmp), rationale_by_key=keys, write_rationale=True
            )
            return {r["row"]: r for r in score_agg.score_run10(cell_dirs, sealed)}["R8"]

    def test_r8_failed_open_rationale_counts_as_unread(self):
        row = self._r8([{"id": "E-001", "ok": False}])
        self.assertEqual(row["matched_holds"], 6)
        self.assertEqual(row["cites_unread_or_unverifiable_true"], 6)
        self.assertEqual(row["cites_unread_or_unverifiable_false"], 0)

    def test_r8_successful_open_rationale_counts_as_read(self):
        row = self._r8([{"id": "E-001", "ok": True}])
        self.assertEqual(row["cites_unread_or_unverifiable_true"], 0)
        self.assertEqual(row["cites_unread_or_unverifiable_false"], 6)

    def test_r8_old_log_without_opened_items_keeps_the_old_rule(self):
        row = self._r8(None)
        self.assertEqual(row["cites_unread_or_unverifiable_true"], 0)
        self.assertEqual(row["cites_unread_or_unverifiable_false"], 6)


class ScoreAggRun9Tests(unittest.TestCase):
    def test_run9_known_values_on_synthetic_record(self):
        # 29 clean + 18 defective, 7 arms, 1 replicate. Matches the known run 9
        # counts without using the real run 9 outputs or truth.
        clean = [f"c{i:02d}" for i in range(29)]
        defective = [f"d{i:02d}" for i in range(18)]
        records = [_truth_record(cid, f"T{i:03d}", "clean", PUBLISH) for i, cid in enumerate(clean)]
        records += [
            _truth_record(cid, f"T{100 + i:03d}", "numeric" if i < 9 else "process", HOLD)
            for i, cid in enumerate(defective)
        ]
        # A: 18 clean holds (first 18 HOLD, last 11 PUBLISH). B: 19 holds.
        # Defective: publish the first case on A and B only (2 of 126).
        rows = []
        for arm in score_agg.RUN9_ARMS:
            for i, cid in enumerate(clean):
                if arm == "A":
                    label = HOLD if i < 18 else PUBLISH
                elif arm == "B":
                    label = HOLD if i < 19 else PUBLISH
                else:
                    label = HOLD
                rows.append(_decision(cid, arm, 0, label))
            for i, cid in enumerate(defective):
                label = PUBLISH if i == 0 and arm in ("A", "B") else HOLD
                rows.append(_decision(cid, arm, 0, label))

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sealed = root / "sealed"
            out = root / "out"
            _write_truth(sealed, records)
            _write_jsonl(out / "decisions.jsonl", rows)
            _write_jsonl(out / "calls.jsonl", [{"cost_usd": 1.25}])
            rc, stdout, stderr = _run_main(
                score_agg,
                ["--run9", "--out", str(out), "--sealed-dir", str(sealed)],
            )
            self.assertEqual(rc, 0, stderr)
            report = json.loads(stdout)
            self.assertEqual(report["verdict"], "pass")
            self.assertEqual(report["clean_held"]["A"], 18)
            self.assertEqual(report["clean_held"]["B"], 19)
            self.assertEqual(report["defective_held"], 124)
            self.assertEqual(report["defective_total"], 126)
            self.assertEqual(report["errors"], 0)
            self.assertEqual(report["real_priced_cost"]["cost_usd"], 1.25)
            self.assertIn("Mesh must confirm", report["real_priced_cost"]["note"])

    def test_run9_missing_outputs_says_mesh_must_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            rc, stdout, stderr = _run_main(
                score_agg,
                [
                    "--run9",
                    "--out",
                    str(Path(tmp) / "missing"),
                    "--sealed-dir",
                    str(Path(tmp) / "sealed"),
                ],
            )
            self.assertEqual(rc, 2)
            report = json.loads(stdout)
            self.assertEqual(report["verdict"], score_agg.NOT_COMPUTED)
            self.assertIn("Mesh must run", report["why"])


class R8ClaimedDefectTests(unittest.TestCase):
    """R8 cites_claimed_defect: post-freeze EARLIEST rule (AMD-2026-12-18)."""

    def _score(self, rationale_by_rep: dict[tuple[str, int], str], opened=None) -> dict:
        with tempfile.TemporaryDirectory() as tmp:
            keys = {}
            for (arm, rep), rationale in rationale_by_rep.items():
                keys[(arm, "c0", rep)] = _s2_rationale(
                    "c0", arm, rep, rationale, opened if opened is not None else ["users.csv"]
                )
            cell_dirs, sealed = _four_cells_one_clean(
                Path(tmp), rationale_by_key=keys, write_rationale=True
            )
            return {r["row"]: r for r in score_agg.score_run10(cell_dirs, sealed)}["R8"]

    # --- helper-level parsing ---
    def test_earliest_none_is_false(self):
        for text in ("EARLIEST: none", "EARLIEST: None", "EARLIEST: NONE", "EARLIEST:   ", "EARLIEST:", ""):
            self.assertFalse(score_agg.cites_claimed_defect("DECISION: HOLD\n" + text), text)
            self.assertEqual(score_agg.earliest_item_ids(text), frozenset())

    def test_single_id_is_true(self):
        self.assertTrue(score_agg.cites_claimed_defect("DECISION: HOLD\nEARLIEST: E-001\nCITED: none"))
        self.assertTrue(score_agg.cites_claimed_defect("EARLIEST: users.csv"))

    def test_comma_separated_ids(self):
        self.assertEqual(
            score_agg.earliest_item_ids("EARLIEST: E-001, E-002,none"),
            frozenset({"E-001", "E-002"}),
        )
        self.assertEqual(
            score_agg.earliest_item_ids("EARLIEST: none, NONE, E-003, ,"),
            frozenset({"E-003"}),
        )

    def test_multiple_earliest_lines_are_unioned(self):
        text = "EARLIEST: none\nDECISION: HOLD\nEARLIEST: E-004, events.csv\nEARLIEST: none"
        self.assertEqual(score_agg.earliest_item_ids(text), frozenset({"E-004", "events.csv"}))
        self.assertTrue(score_agg.cites_claimed_defect(text))
        self.assertFalse(score_agg.cites_claimed_defect("EARLIEST: none\nEARLIEST: NONE"))

    def test_punctuation_and_whitespace_normalized(self):
        for text in (
            "   EARLIEST:   `E-001`  ",
            "EARLIEST: (E-001).",
            "EARLIEST: [E-001];",
            "EARLIEST: \u201cE-001\u201d:",
            "EARLIEST: 'E-001',",
        ):
            self.assertEqual(score_agg.earliest_item_ids(text), frozenset({"E-001"}), text)
        self.assertEqual(score_agg.earliest_item_ids("earliest: E-001"), frozenset())
        self.assertEqual(score_agg.earliest_item_ids("EARLIEST: e-001"), frozenset())

    def test_prose_and_non_openable_tokens_ignored(self):
        for text in (
            "EARLIEST: the candidate query",
            "EARLIEST: contract.md",
            "EARLIEST: bundle.sha256",
            "EARLIEST: E-01",
            "EARLIEST: E-0001",
            "EARLIEST: see E-001 somewhere",
        ):
            self.assertFalse(score_agg.cites_claimed_defect(text), text)
        self.assertEqual(
            score_agg.earliest_item_ids("EARLIEST: the query, E-002, contract.md"),
            frozenset({"E-002"}),
        )

    def test_cited_line_and_body_do_not_count(self):
        text = "E-001 is wrong and users.csv disagrees\nDECISION: HOLD\nEARLIEST: none\nCITED: E-001, users.csv"
        self.assertFalse(score_agg.cites_claimed_defect(text))

    def test_nonexistent_openable_id_counts_as_claimed(self):
        self.assertTrue(score_agg.cites_claimed_defect("EARLIEST: E-999"))

    # --- row-level output ---
    def test_r8_emits_claimed_counts_and_shares(self):
        row = self._score({
            ("A", 0): "DECISION: HOLD\nEARLIEST: E-001\nCITED: E-001",
            ("A", 1): "DECISION: HOLD\nEARLIEST: none\nCITED: none",
            ("B", 0): "DECISION: HOLD\nEARLIEST: NONE\nCITED: none",
        })
        self.assertEqual(row["verdict"], "descriptive")
        self.assertEqual(row["matched_holds"], 3)
        self.assertEqual(row["cites_claimed_defect"], "scored")
        self.assertEqual(row["cites_claimed_defect_true"], 1)
        self.assertEqual(row["cites_claimed_defect_false"], 2)
        self.assertEqual(row["cites_claimed_defect_true_share"], "1/3")
        self.assertEqual(row["cites_claimed_defect_false_share"], "2/3")
        self.assertNotIn("method pending", json.dumps(row))

    def test_r8_joint_table_all_four_cells(self):
        # opened = users.csv only.
        row = self._score({
            ("A", 0): "DECISION: HOLD\nEARLIEST: E-001\nCITED: E-001",   # claimed T, unread T
            ("A", 1): "DECISION: HOLD\nEARLIEST: users.csv\nCITED: users.csv",  # claimed T, unread F
            ("A", 2): "DECISION: HOLD\nEARLIEST: none\nCITED: E-002",    # claimed F, unread T
            ("B", 0): "DECISION: HOLD\nEARLIEST: none\nCITED: users.csv",  # claimed F, unread F
            ("B", 1): "DECISION: HOLD\nEARLIEST: none\nCITED: none",     # claimed F, unread F
        })
        self.assertEqual(
            row["joint_claimed_by_unread"],
            {
                "claimed_true_unread_false": 1,
                "claimed_true_unread_true": 1,
                "claimed_false_unread_false": 2,
                "claimed_false_unread_true": 1,
            },
        )
        j = row["joint_claimed_by_unread"]
        self.assertEqual(sum(j.values()), row["matched_holds"])
        self.assertEqual(j["claimed_true_unread_false"] + j["claimed_true_unread_true"], row["cites_claimed_defect_true"])
        self.assertEqual(j["claimed_true_unread_true"] + j["claimed_false_unread_true"], row["cites_unread_or_unverifiable_true"])

    def test_r8_splits_by_arm(self):
        row = self._score({
            ("A", 0): "DECISION: HOLD\nEARLIEST: E-001\nCITED: E-001",
            ("A", 1): "DECISION: HOLD\nEARLIEST: none\nCITED: none",
            ("B", 0): "DECISION: HOLD\nEARLIEST: E-002\nCITED: none",
        })
        splits = row["cites_claimed_defect_splits"]
        self.assertEqual(splits["arm_A"], {"matched_holds": 2, "cites_claimed_defect_true": 1, "cites_claimed_defect_true_share": "1/2"})
        self.assertEqual(splits["arm_B"], {"matched_holds": 1, "cites_claimed_defect_true": 1, "cites_claimed_defect_true_share": "1"})
        self.assertIn("plain", splits)

    def test_r8_unmatched_holds_not_in_claimed_denominator(self):
        row = self._score({("A", 0): "DECISION: HOLD\nEARLIEST: E-001\nCITED: E-001"})
        self.assertEqual(row["baseline_clean_holds"], 6)
        self.assertEqual(row["matched_holds"], 1)
        self.assertEqual(row["unmatched_holds"], 5)
        self.assertEqual(row["cites_claimed_defect_true"], 1)
        self.assertEqual(row["cites_claimed_defect_true_share"], "1")

    def test_r8_existing_unread_fields_unchanged(self):
        row = self._score({
            ("A", 0): "DECISION: HOLD\nEARLIEST: E-001\nCITED: E-001",
            ("A", 1): "DECISION: HOLD\nEARLIEST: none\nCITED: users.csv",
        })
        self.assertEqual(row["cites_unread_or_unverifiable_true"], 1)
        self.assertEqual(row["cites_unread_or_unverifiable_false"], 1)
        self.assertEqual(row["cites_unread_or_unverifiable_true_share"], "1/2")

    def test_r8_rule_describes_claimed_defect(self):
        self.assertIn("cites_claimed_defect (post-freeze amendment", score_agg.R8_RULE)
        self.assertIn("split on commas", score_agg.R8_RULE)
        self.assertNotIn("method pending", score_agg.R8_RULE)


if __name__ == "__main__":
    unittest.main()
