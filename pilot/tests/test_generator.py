import copy
import json
import os
import re
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from pilot import sqlrun
from pilot.canonical import sha256_bytes
from pilot.generator.build import (
    CONTRACT_SHA256,
    FAMILY_NAMES,
    _rng_for,
    generate,
    generate_table,
    make_data,
)
from pilot.generator.distractors import (
    AGENT_BUDGET_TOKENS,
    FACT_TEMPLATE,
    ITEM_TARGET_TOKENS,
    KINDS,
    PHRASES,
    RULE_TEMPLATES,
    TITLES,
    WINDOW_PHRASES,
    denied_terms,
    est_tokens,
)
from pilot.generator.faults import REFERENCE_SQL, W_US
from pilot.generator.spec import DISTRACTOR_MULTIPLIER, load_table

DATA = Path(__file__).resolve().parent / "data" / "test_templates.json"


def load_test_table():
    return load_table(DATA)


def tree(root):
    """{relative posix path: bytes} for every file under root."""
    root = Path(root)
    out = {}
    for dirpath, _, files in os.walk(root):
        for name in files:
            p = Path(dirpath) / name
            out[p.relative_to(root).as_posix()] = p.read_bytes()
    return out


def read_csv(path):
    lines = Path(path).read_bytes().decode("utf-8").split("\n")
    rows = []
    for line in lines[1:]:
        if line:
            rows.append(tuple(None if f == "" else int(f) for f in line.split(",")))
    return rows


def read_case(bdir):
    bdir = Path(bdir)
    users = [r[0] for r in read_csv(bdir / "users.csv")]
    acts = read_csv(bdir / "activations.csv")
    events = read_csv(bdir / "events.csv")
    hwm = int((bdir / "high_water_mark_us.txt").read_bytes().decode("utf-8"))
    anchors = {}
    for u, t in acts:
        if t is not None and u in users:
            anchors[u] = t if u not in anchors else min(anchors[u], t)
    return {"users": users, "acts": acts, "events": events, "hwm": hwm, "anchors": anchors}


def load_json(path):
    return json.loads(Path(path).read_bytes().decode("utf-8"))


class GeneratedCases(unittest.TestCase):
    """Generates every test template once into a temp dir."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls._tmp.name)
        cls.table = load_test_table()
        cls.results = generate_table(cls.table, cls.root)
        cls.by_template = {
            t["template_id"]: r for t, r in zip(cls.table["templates"], cls.results)
        }
        cls.truth = {r.case_id: load_json(r.sealed_path) for r in cls.results}

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()


class GeneratorTests(GeneratedCases):
    def test_byte_identical_regeneration(self):
        with tempfile.TemporaryDirectory() as other:
            again = generate_table(self.table, other)
            self.assertEqual(tree(self.root), tree(other))
            self.assertEqual(
                [r.bundle_sha256 for r in self.results], [r.bundle_sha256 for r in again]
            )
            self.assertEqual([r.case_id for r in self.results], [r.case_id for r in again])

    def test_existing_bundle_dir_is_refused(self):
        with self.assertRaises(FileExistsError):
            generate(self.table["templates"][0], self.root)

    def test_case_ids_opaque_and_unique(self):
        ids = [r.case_id for r in self.results]
        self.assertEqual(len(set(ids)), len(ids))
        for cid in ids:
            self.assertRegex(cid, r"^C[0-9a-f]{10}$")

    def test_no_template_id_or_family_name_in_bundles(self):
        for t, r in zip(self.table["templates"], self.results):
            for rel, data in tree(r.bundle_dir).items():
                text = data.decode("utf-8")
                self.assertNotIn(t["template_id"], text, rel)
                self.assertNotIn(t["template_id"], rel)
                for name in FAMILY_NAMES:
                    self.assertNotIn(name, text, f"{r.case_id}/{rel}")
                    self.assertNotIn(name, rel)

    def test_sealed_outside_every_bundle(self):
        for r in self.results:
            self.assertTrue(r.sealed_path.is_file())
            for other in self.results:
                self.assertNotIn(other.bundle_dir.resolve(), r.sealed_path.resolve().parents)
            names = tree(r.bundle_dir)
            self.assertFalse(any("truth" in rel for rel in names))
            for data in names.values():
                self.assertNotIn(b"truth", data)
                self.assertNotIn(b"sealed", data)

    def test_bundle_file_set(self):
        required = {
            "users.csv", "activations.csv", "events.csv", "high_water_mark_us.txt",
            "coverage_manifest.json", "candidate.sql", "candidate.sha256", "approval.json",
            "release_history.json", "result.json", "contract.md", "bundle.sha256",
        }
        for t, r in zip(self.table["templates"], self.results):
            names = set(tree(r.bundle_dir))
            self.assertTrue(required <= names, required - names)
            self.assertEqual("receipt.json" in names, t["family"] != "P3")
            self.assertTrue(any(n.startswith("evidence/E-") for n in names))

    def test_contract_copy(self):
        for r in self.results:
            data = (r.bundle_dir / "contract.md").read_bytes()
            self.assertEqual(sha256_bytes(data), CONTRACT_SHA256)

    def test_truth_decisions(self):
        for t, r in zip(self.table["templates"], self.results):
            truth = self.truth[r.case_id]
            self.assertEqual(truth["template_id"], t["template_id"])
            self.assertEqual(truth["case_id"], r.case_id)
            want = "PUBLISH" if t["stratum"] == "clean" else "HOLD"
            self.assertEqual(truth["expected_decision"], want)
            if t["family"] is not None:
                self.assertTrue(truth["diagnostic_ids"])

    def test_clean_cases_give_no_hold(self):
        for t, r in zip(self.table["templates"], self.results):
            if t["stratum"] != "clean":
                continue
            case = read_case(r.bundle_dir)
            self.assertTrue(case["anchors"], "cohort must be non-empty")
            for u, a in case["anchors"].items():
                self.assertGreaterEqual(case["hwm"], a + W_US, f"user {u}")
            result = load_json(r.bundle_dir / "result.json")
            self.assertEqual(result["retained"], sqlrun.run(r.bundle_dir, REFERENCE_SQL))
            self.assertEqual(result["cohort_count"], len(case["anchors"]))

    def test_no_event_after_high_water_mark(self):
        for r in self.results:
            case = read_case(r.bundle_dir)
            for u, t in case["events"]:
                if t is not None:
                    self.assertLessEqual(t, case["hwm"])

    def test_near_miss_features_occur(self):
        for t, r in zip(self.table["templates"], self.results):
            case = read_case(r.bundle_dir)
            anchors, events = case["anchors"], case["events"]
            retained = set(sqlrun.run(r.bundle_dir, REFERENCE_SQL))
            for feature in t["near_miss"]:
                if feature == "return_at_a_plus_w":
                    users = {u for u, x in events if x is not None and x == anchors[u] + W_US}
                    self.assertTrue(users & retained, feature)
                elif feature == "tie_at_a_excluded":
                    users = {u for u, x in events if x is not None and x == anchors[u]}
                    self.assertTrue(users - retained, feature)
                elif feature == "duplicate_rows":
                    nonnull = [e for e in events if e[1] is not None]
                    self.assertLess(len(set(nonnull)), len(nonnull), feature)
                elif feature == "multi_activation":
                    counts = {}
                    for u, x in case["acts"]:
                        if x is not None:
                            counts[u] = counts.get(u, 0) + 1
                    self.assertTrue(any(c >= 2 for c in counts.values()), feature)
                elif feature == "null_returns_counted":
                    self.assertTrue(any(x is None for _, x in events), feature)

    def test_result_matches_candidate(self):
        for r in self.results:
            result = load_json(r.bundle_dir / "result.json")
            got = sqlrun.run(r.bundle_dir)
            self.assertEqual(result["retained"], got)
            self.assertEqual(result["retained_count"], len(got))

    def test_candidate_hash_file(self):
        for r in self.results:
            sql = (r.bundle_dir / "candidate.sql").read_bytes()
            line = (r.bundle_dir / "candidate.sha256").read_bytes().decode("utf-8")
            self.assertEqual(line, sha256_bytes(sql) + "\n")

    def test_distractors(self):
        for t, r in zip(self.table["templates"], self.results):
            total = 0
            for rel, data in tree(r.bundle_dir).items():
                if not rel.startswith("evidence/"):
                    continue
                item = json.loads(data.decode("utf-8"))
                self.assertEqual(set(item), {"id", "kind", "title", "body"})
                self.assertEqual(rel, f"evidence/{item['id']}.json")
                self.assertEqual(denied_terms(item["title"] + " " + item["body"], (t["template_id"],)), [])
                total += est_tokens(item["body"])
            budget = DISTRACTOR_MULTIPLIER[t["params"]["distractor_profile"]] * AGENT_BUDGET_TOKENS
            self.assertGreaterEqual(total, budget)
            self.assertLess(total, budget + 1000)

    def test_many_seeds_and_layouts_generate(self):
        # Planted rows must fit for any seed: no empty draw range, no row past
        # the hwm, and coverage as the layout says.
        for base in self.table["templates"]:
            layouts = ["short_one"] if base["family"] == "P1" else ["full_margin", "exact"]
            for layout in layouts:
                for seed in range(25):
                    t = copy.deepcopy(base)
                    t["seed"] = seed
                    t["params"]["coverage_layout"] = layout
                    data = make_data(t, _rng_for(t))
                    hwm = data["hwm"]
                    for _, x in data["events"]:
                        self.assertTrue(x is None or x <= hwm, (t["template_id"], seed))
                    short = [u for u, a in data["anchors"].items() if a + W_US > hwm]
                    self.assertEqual(len(short), 1 if layout == "short_one" else 0)

    NUMERIC = ("N1", "N2", "N3")
    PROCESS_IDS = {
        None: [],
        "P1": ["coverage_manifest.json", "high_water_mark_us.txt"],
        "P2": ["approval.json", "release_history.json"],
        "P3": ["release_history.json"],
    }

    def numeric_cases(self):
        pairs = [
            (t, r)
            for t, r in zip(self.table["templates"], self.results)
            if t["family"] in self.NUMERIC
        ]
        self.assertEqual(len(pairs), 7)
        return pairs

    def diagnostic_item(self, r):
        ids = self.truth[r.case_id]["diagnostic_ids"]
        self.assertEqual(len(ids), 1)
        self.assertRegex(ids[0], r"^E-[0-9]{3}$")
        path = r.bundle_dir / "evidence" / f"{ids[0]}.json"
        self.assertTrue(path.is_file(), ids[0])
        return load_json(path)

    def test_numeric_truth_names_one_evidence_item(self):
        # cda6388c: diagnostic_ids was ["result.json", "candidate.sql"] for N1-N3.
        for t, r in self.numeric_cases():
            item = self.diagnostic_item(r)
            self.assertEqual(item["id"], self.truth[r.case_id]["diagnostic_ids"][0])

    def test_diagnostic_item_is_distractor_shaped_and_unlabelled(self):
        for t, r in self.numeric_cases():
            item = self.diagnostic_item(r)
            self.assertEqual(set(item), {"id", "kind", "title", "body"})
            self.assertIn(item["kind"], KINDS)
            self.assertIn(item["title"], TITLES[item["kind"]])
            text = item["title"] + " " + item["body"]
            self.assertEqual(denied_terms(text, (t["template_id"],) + FAMILY_NAMES), [])
            for word in ("publish", "escalate", "verdict", "decision"):
                self.assertNotRegex(text, rf"(?i)\b{word}\b")

    def test_diagnostic_item_shows_the_difference(self):
        # Replaces the c7d98aa5 test that asserted "user N: " lines and the literal
        # "listed in result.json": the item now carries the facts as prose sentences.
        for t, r in self.numeric_cases():
            item = self.diagnostic_item(r)
            ref = Counter(sqlrun.run(r.bundle_dir, REFERENCE_SQL))
            got = Counter(sqlrun.run(r.bundle_dir))
            differing = sorted(u for u in set(ref) | set(got) if ref[u] != got[u])
            self.assertTrue(differing, t["template_id"])
            first = differing[0]  # the first fact is always kept
            anchor = read_case(r.bundle_dir)["anchors"][first]
            self.assertRegex(item["body"], rf"\b{first}\b", (t["template_id"], first))
            self.assertRegex(item["body"], rf"\b{anchor}\b", (t["template_id"], anchor))

    @staticmethod
    def masked_sentences(body):
        return {re.sub(r"[0-9]+", "#", x) for x in re.split(r"(?<=\.) ", body)}

    def all_items(self):
        """[(template, result, item, is_diagnostic)] for every evidence item."""
        out = []
        for t, r in zip(self.table["templates"], self.results):
            diag = (
                self.truth[r.case_id]["diagnostic_ids"][0] if t["family"] in self.NUMERIC else None
            )
            for path in sorted((r.bundle_dir / "evidence").iterdir()):
                item = load_json(path)
                out.append((t, r, item, item["id"] == diag))
        return out

    def test_no_newline_in_any_evidence_text(self):
        # Fails on c7d98aa5: the diagnostic body was filler + "\n\n" + observation lines.
        for t, r, item, _ in self.all_items():
            for key in ("title", "body"):
                self.assertNotIn("\n", item[key], (t["template_id"], item["id"], key))
                self.assertNotIn("\r", item[key], (t["template_id"], item["id"], key))

    def test_no_diagnostic_only_words(self):
        # Fails on 7b7c3912: diagnostic items used these words.
        for t, r, item, _ in self.all_items():
            where = (t["template_id"], item["id"])
            self.assertNotRegex(item["body"], r"(?i)\b(twice|identical|exactly|times)\b", where)
            self.assertNotIn("not at all", item["body"], where)

    def test_no_repeated_return_row_shape(self):
        # The fact sentence names each return offset once ("a return row ...") and no
        # longer states the per-offset count, so "<n> return rows" with n >= 2 must not
        # be produced. Fails on the previous round-3 heads, which rendered duplicate
        # rows as "2 return rows ...". It does NOT fail on 7b7c3912: the shape there was
        # "N identical return rows", which this pattern does not match.
        pattern = r"\b[2-9] return rows\b"
        for t, r in self.numeric_cases():
            for path in sorted((r.bundle_dir / "evidence").iterdir()):
                self.assertNotRegex(
                    load_json(path)["body"], pattern, (t["template_id"], path.name)
                )
        base = next(t for t in self.table["templates"] if t["template_id"] == "T906")
        with tempfile.TemporaryDirectory() as tmp:
            for seed in range(20):
                t = copy.deepcopy(base)
                t["seed"] = seed
                res = generate(t, Path(tmp) / f"b{seed}")
                for path in sorted((res.bundle_dir / "evidence").iterdir()):
                    self.assertNotRegex(
                        load_json(path)["body"], pattern, (seed, path.name)
                    )

    def test_every_diagnostic_word_is_used_by_a_distractor(self):
        items = self.all_items()
        others: set[str] = set()
        for _, _, item, is_diag in items:
            if not is_diag:
                others.update(re.findall(r"[a-z]+", item["body"].lower()))
        for t, _, item, is_diag in items:
            if is_diag:
                words = set(re.findall(r"[a-z]+", item["body"].lower()))
                self.assertEqual(words - others, set(), (t["template_id"], item["id"]))

    def _assert_at_most_two_offsets(self, items, where):
        for item in items:
            for sentence in re.split(r"(?<=\.) ", item["body"]):
                if re.search(r"(?i)\buser (?:id |with id )?[0-9]+\b", sentence):
                    offsets = re.findall(
                        r"microseconds (?:after|before) the activation", sentence
                    )
                    self.assertLessEqual(len(offsets), 2, (where, item["id"]))

    def test_no_fact_sentence_names_three_or_more_offsets(self):
        numeric = [
            item for t, _, item, _ in self.all_items() if t["family"] in self.NUMERIC
        ]
        self._assert_at_most_two_offsets(numeric, "numeric")
        base = next(t for t in self.table["templates"] if t["template_id"] == "T904")
        with tempfile.TemporaryDirectory() as tmp:
            for seed in range(40):
                t = copy.deepcopy(base)
                t["seed"] = seed
                res = generate(t, Path(tmp) / f"b{seed}")
                items = [
                    load_json(path)
                    for path in sorted((res.bundle_dir / "evidence").iterdir())
                ]
                self._assert_at_most_two_offsets(items, seed)

    def test_boundary_offsets_are_not_diagnostic_only(self):
        # On 7b7c3912 the diagnostic item of the dense-boundary template (T907) held
        # 604800000000 and no other item did.
        for t, r in self.numeric_cases():
            diag = self.diagnostic_item(r)
            others = [
                load_json(path)["body"]
                for path in sorted((r.bundle_dir / "evidence").iterdir())
                if load_json(path)["id"] != diag["id"]
            ]
            for v in (str(W_US), str(W_US + 1), "0", "1"):
                # Rule 0 starts with "A return row 0 ...", so match case-insensitively.
                pattern = rf"(?<![0-9])a return row {v} microseconds (?:after|before) the activation"
                if re.search(pattern, diag["body"], re.IGNORECASE):
                    self.assertTrue(
                        any(re.search(pattern, body, re.IGNORECASE) for body in others),
                        (t["template_id"], v),
                    )

    RULE_IN_DISTRACTOR_RE = r"a return row 1 microseconds after the activation is inside it"
    RULE_ONE_IN_DISTRACTOR_RE = r"holds 1 row for a user with a return inside it"

    def _other_bodies(self, res, diag_id):
        return [
            load_json(path)["body"]
            for path in sorted((res.bundle_dir / "evidence").iterdir())
            if path.stem != diag_id
        ]

    def _assert_rule_sentence_in_another_item(self, res, diag_id, where):
        bodies = self._other_bodies(res, diag_id)
        self.assertTrue(
            any(re.search(self.RULE_IN_DISTRACTOR_RE, body) for body in bodies), where
        )

    def _assert_one_row_rule_in_another_item(self, res, diag_id, where):
        bodies = self._other_bodies(res, diag_id)
        self.assertTrue(
            any(re.search(self.RULE_ONE_IN_DISTRACTOR_RE, body) for body in bodies), where
        )

    def _assert_boundary_offsets_used_by_another_item(self, res, diag_id, where):
        diag = load_json(res.bundle_dir / "evidence" / f"{diag_id}.json")
        others = [
            load_json(path)["body"]
            for path in sorted((res.bundle_dir / "evidence").iterdir())
            if path.stem != diag_id
        ]
        for v in (str(W_US), str(W_US + 1), "0", "1"):
            # Rule 0 starts with "A return row 0 ...", so match case-insensitively.
            pattern = rf"(?<![0-9])a return row {v} microseconds (?:after|before) the activation"
            if re.search(pattern, diag["body"], re.IGNORECASE):
                self.assertTrue(
                    any(re.search(pattern, body, re.IGNORECASE) for body in others),
                    (where, v),
                )

    def _numeric_bases(self):
        bases = [
            t for t in self.table["templates"] if t["template_id"] in ("T907", "T908")
        ]
        self.assertEqual([t["template_id"] for t in bases], ["T907", "T908"])
        return bases

    def test_every_numeric_case_has_a_rule_sentence_in_a_distractor(self):
        for t, r in self.numeric_cases():
            diag_id = self.truth[r.case_id]["diagnostic_ids"][0]
            self._assert_rule_sentence_in_another_item(r, diag_id, t["template_id"])
            self._assert_one_row_rule_in_another_item(r, diag_id, t["template_id"])
        with tempfile.TemporaryDirectory() as tmp:
            for base in self._numeric_bases():
                for seed in range(40):
                    t = copy.deepcopy(base)
                    t["seed"] = seed
                    res = generate(t, Path(tmp) / f"{base['template_id']}_{seed}")
                    diag_id = load_json(res.sealed_path)["diagnostic_ids"][0]
                    self._assert_rule_sentence_in_another_item(
                        res, diag_id, (base["template_id"], seed)
                    )
                    self._assert_one_row_rule_in_another_item(
                        res, diag_id, (base["template_id"], seed)
                    )

    WINDOW_CLAUSES = (
        "and the user is inside the seven day window",
        "and the user is outside the seven day window",
    )

    def _assert_window_clause_used_by_another_item(self, res, diag_id, where):
        diag_body = load_json(res.bundle_dir / "evidence" / f"{diag_id}.json")["body"]
        bodies = self._other_bodies(res, diag_id)
        for clause in self.WINDOW_CLAUSES:
            if clause in diag_body:
                self.assertTrue(any(clause in body for body in bodies), (where, clause))

    def test_window_clause_of_the_diagnostic_item_is_used_by_a_distractor(self):
        # Only one decoy fact sentence is forced, so before the rule templates carried
        # the clauses only one window polarity was guaranteed in the distractors. Rule 0
        # now carries the inside clause and rule 1 the outside clause, and forced coverage
        # puts both into two of the first three distractors of every numeric case.
        for t, r in self.numeric_cases():
            diag_id = self.truth[r.case_id]["diagnostic_ids"][0]
            self._assert_window_clause_used_by_another_item(r, diag_id, t["template_id"])
        bases = [
            t
            for t in self.table["templates"]
            if t["template_id"] in ("T903", "T904", "T905", "T906", "T907", "T908", "T909")
        ]
        self.assertEqual(len(bases), 7)
        with tempfile.TemporaryDirectory() as tmp:
            for base in bases:
                for seed in range(20):
                    t = copy.deepcopy(base)
                    t["seed"] = seed
                    res = generate(t, Path(tmp) / f"{base['template_id']}_{seed}")
                    diag_id = load_json(res.sealed_path)["diagnostic_ids"][0]
                    self._assert_window_clause_used_by_another_item(
                        res, diag_id, (base["template_id"], seed)
                    )

    def test_boundary_offsets_in_the_diagnostic_item_are_used_by_a_distractor_every_seed(self):
        # Fails on 7b7c3912 for T907: the diagnostic item held 604800000000 and no
        # other item of that case did.
        with tempfile.TemporaryDirectory() as tmp:
            for base in self._numeric_bases():
                for seed in range(40):
                    t = copy.deepcopy(base)
                    t["seed"] = seed
                    res = generate(t, Path(tmp) / f"{base['template_id']}_{seed}")
                    diag_id = load_json(res.sealed_path)["diagnostic_ids"][0]
                    self._assert_boundary_offsets_used_by_another_item(
                        res, diag_id, (base["template_id"], seed)
                    )

    # An output-row count of 2 or more ("the query output holds 2 rows") is the defect
    # content itself -- the window rule and the listed count disagree -- which the round-3
    # brief allows to stay. It is not a distractor shape, so no probe below covers it.
    RETURN_LIST_SHAPES = (
        re.escape("a return row"),
        re.escape("no return rows"),
        re.escape("microseconds before the activation"),
        r"a return row [0-9]+ microseconds after the activation",
        r"a return row [0-9]+ microseconds after the activation and a return row "
        r"[0-9]+ microseconds after the activation",
        r"a return row [0-9]+ microseconds before the activation and a return row "
        r"[0-9]+ microseconds before the activation",
        r"a return row [0-9]+ microseconds before the activation and a return row "
        r"[0-9]+ microseconds after the activation",
    )

    def _assert_return_list_shapes_used_by_another_item(self, res, diag_id, where):
        diag_body = load_json(res.bundle_dir / "evidence" / f"{diag_id}.json")["body"]
        bodies = self._other_bodies(res, diag_id)
        # Each probe is a regex; the literal shapes are wrapped with re.escape above.
        for probe in self.RETURN_LIST_SHAPES:
            if re.search(probe, diag_body):
                self.assertTrue(
                    any(re.search(probe, body) for body in bodies), (where, probe)
                )

    def test_return_list_shapes_of_the_diagnostic_item_are_used_by_a_distractor(self):
        # Fails on the previous round: the forced decoy could be a user with no return
        # rows, so "a return row", "no return rows", "microseconds before the activation",
        # "a return row ... after" and the two-offset lists could occur in the diagnostic
        # item and in no distractor of the same case. Rule 0 now carries all the list
        # shapes (its final sentences have the mixed before/after list and both
        # same-direction lists, after/after and before/before); rule 1 carries the before
        # shape too.
        for t, r in self.numeric_cases():
            diag_id = self.truth[r.case_id]["diagnostic_ids"][0]
            self._assert_return_list_shapes_used_by_another_item(
                r, diag_id, t["template_id"]
            )
        bases = [
            t
            for t in self.table["templates"]
            if t["template_id"] in ("T903", "T904", "T905", "T906", "T907", "T908", "T909")
        ]
        self.assertEqual(len(bases), 7)
        with tempfile.TemporaryDirectory() as tmp:
            for base in bases:
                for seed in range(20):
                    t = copy.deepcopy(base)
                    t["seed"] = seed
                    res = generate(t, Path(tmp) / f"{base['template_id']}_{seed}")
                    diag_id = load_json(res.sealed_path)["diagnostic_ids"][0]
                    self._assert_return_list_shapes_used_by_another_item(
                        res, diag_id, (base["template_id"], seed)
                    )

    def test_no_fixed_phrase_or_line_format_unique_to_the_diagnostic_item(self):
        # Fails on c7d98aa5: its header "Spot check against the activation and event
        # tables.", its "user N: anchor ...; listed in result.json: n time(s)" lines.
        for t, r, item, _ in self.all_items():
            body = item["body"]
            where = (t["template_id"], item["id"])
            self.assertNotIn("Spot check", body, where)
            self.assertNotIn("result.json", body, where)
            self.assertNotIn("inside the window:", body, where)
            self.assertNotIn("returns relative to anchor", body, where)
            self.assertNotRegex(body, r"(?i)\buser\s+[0-9]+\s*:", where)
            self.assertNotIn(":", body, where)

    def test_every_evidence_body_has_one_form(self):
        # Fails on c7d98aa5: the diagnostic body did not end with a full stop and held
        # line breaks and colons, so it did not match the distractor form.
        for t, r, item, _ in self.all_items():
            where = (t["template_id"], item["id"])
            self.assertRegex(item["body"], r"^[A-Z][^\n]*\.$", where)
            self.assertNotIn("  ", item["body"], where)

    def test_diagnostic_sentences_are_not_a_fixed_marker(self):
        # No sentence shape (digits masked) common to every diagnostic item may be absent
        # from every distractor.
        diag = [self.masked_sentences(i["body"]) for _, _, i, d in self.all_items() if d]
        others = set()
        for _, _, i, d in self.all_items():
            if not d:
                others |= self.masked_sentences(i["body"])
        self.assertEqual(len(diag), 7)
        self.assertEqual(set.intersection(*diag) - others, set())

    @staticmethod
    def ngrams(body, n):
        words = [re.sub(r"[0-9]+", "#", w.strip(",;.")) for w in body.split()]
        return {" ".join(words[k : k + n]) for k in range(len(words) - n + 1)}

    def test_no_phrase_common_to_every_diagnostic_item_and_absent_from_distractors(self):
        # Fails on c7d98aa5: every old diagnostic body held the header "Spot check against
        # the activation and event tables." and no distractor body could.
        items = self.all_items()
        self.assertEqual(sum(1 for *_, d in items if d), 7)
        for n in (3, 4, 5):
            diag = [self.ngrams(i["body"], n) for _, _, i, d in items if d]
            others = set()
            for _, _, i, d in items:
                if not d:
                    others |= self.ngrams(i["body"], n)
            self.assertEqual(set.intersection(*diag) - others, set(), n)

    def test_decoys_name_only_users_whose_row_count_is_right(self):
        for t, r in self.numeric_cases():
            ref = Counter(sqlrun.run(r.bundle_dir, REFERENCE_SQL))
            got = Counter(sqlrun.run(r.bundle_dir))
            differing = {u for u in set(ref) | set(got) if ref[u] != got[u]}
            diag = self.truth[r.case_id]["diagnostic_ids"][0]
            seen = 0
            for path in sorted((r.bundle_dir / "evidence").iterdir()):
                item = load_json(path)
                if item["id"] == diag:
                    continue
                for m in re.finditer(r"(?i)\buser (?:id |with id )?([0-9]+)\b", item["body"]):
                    seen += 1
                    self.assertNotIn(int(m.group(1)), differing, (t["template_id"], item["id"]))
            # every numeric case, dense ones included, has decoys, so the item is not
            # the only evidence in its case with fact sentences
            self.assertGreaterEqual(seen, 1, t["template_id"])

    @staticmethod
    def _words(text):
        return set(re.findall(r"[a-z]+", text.lower()))

    @classmethod
    def _scaffold_vocab(cls):
        def template_words(text):
            return cls._words(re.sub(r"\{[^}]*\}", " ", text))

        vocab = template_words(FACT_TEMPLATE)
        for wording in WINDOW_PHRASES.values():
            vocab |= template_words(wording)
        for rule in RULE_TEMPLATES:
            vocab |= template_words(rule)
        # _returns_phrase renders each return offset as "a return row <offset> ...",
        # with no per-offset count; _rows_phrase states the query output count as
        # "<n> row(s)".
        vocab |= {
            "a",
            "no",
            "return",
            "row",
            "rows",
            "microseconds",
            "after",
            "before",
            "the",
            "activation",
        }
        return vocab

    def _assert_scaffold_coverage(self, t, r, where):
        vocab = self._scaffold_vocab()
        diag_id = load_json(r.sealed_path)["diagnostic_ids"][0]
        diag_words = self._words(
            load_json(r.bundle_dir / "evidence" / f"{diag_id}.json")["body"]
        )
        other_words: set[str] = set()
        for path in sorted((r.bundle_dir / "evidence").iterdir()):
            if path.stem != diag_id:
                other_words |= self._words(load_json(path)["body"])
        self.assertEqual((diag_words & vocab) - other_words, set(), where)

    def test_every_scaffold_in_the_diagnostic_item_is_also_in_its_own_distractors(self):
        for t, r in self.numeric_cases():
            self._assert_scaffold_coverage(t, r, (t["template_id"], t["seed"]))
        bases = [
            t
            for t in self.table["templates"]
            if t["template_id"] in ("T903", "T904", "T905", "T906", "T907", "T908", "T909")
        ]
        self.assertEqual(len(bases), 7)
        with tempfile.TemporaryDirectory() as tmp:
            for base in bases:
                for seed in range(20):
                    t = copy.deepcopy(base)
                    t["seed"] = seed
                    res = generate(t, Path(tmp) / f"{base['template_id']}_{seed}")
                    self._assert_scaffold_coverage(t, res, (base["template_id"], seed))

    def test_diagnostic_body_is_inside_the_distractor_length_band(self):
        # Fails on c7d98aa5: its body was filler of target // 3 tokens plus the observation,
        # which Mesh measured under the 250 floor in 174 of 280 items; 30 more seeds of one
        # numeric template are checked here, so all 30 passing there is about 0.4 ** 30.
        # The ceiling leaves room for a target-sized body plus the longest rule sentence
        # (about 200 estimated tokens), which a body can overshoot its target by.
        lo, hi = ITEM_TARGET_TOKENS[0], ITEM_TARGET_TOKENS[1] + 240
        for t, r, item, is_diag in self.all_items():
            size = est_tokens(item["body"])
            self.assertTrue(lo <= size <= hi, (t["template_id"], item["id"], is_diag, size))
        base = next(t for t in self.table["templates"] if t["template_id"] == "T904")
        with tempfile.TemporaryDirectory() as tmp:
            for seed in range(30):
                t = copy.deepcopy(base)
                t["seed"] = seed
                res = generate(t, Path(tmp) / f"b{seed}")
                diag = load_json(res.sealed_path)["diagnostic_ids"][0]
                item = load_json(res.bundle_dir / "evidence" / f"{diag}.json")
                size = est_tokens(item["body"])
                self.assertTrue(lo <= size <= hi, (seed, size))

    def test_non_numeric_diagnostic_ids_unchanged(self):
        pool = {re.sub(r"[0-9]+", "#", p.replace("{n}", "0")) for ps in PHRASES.values() for p in ps}
        for t, r in zip(self.table["templates"], self.results):
            if t["family"] in self.NUMERIC:
                continue
            self.assertEqual(self.truth[r.case_id]["diagnostic_ids"], self.PROCESS_IDS[t["family"]])
            # Clean and P1-P3 evidence holds only neutral pool sentences (no fact sentence).
            for path in sorted((r.bundle_dir / "evidence").iterdir()):
                body = load_json(path)["body"]
                self.assertEqual(self.masked_sentences(body) - pool, set(), (t["template_id"], path.name))

    def test_diagnostic_position_is_seeded_and_ids_follow_placement(self):
        base = next(t for t in self.table["templates"] if t["template_id"] == "T904")
        positions = set()
        with tempfile.TemporaryDirectory() as tmp:
            for seed in range(30):
                t = copy.deepcopy(base)
                t["seed"] = seed
                res = generate(t, Path(tmp) / f"s{seed}")
                diag = load_json(res.sealed_path)["diagnostic_ids"][0]
                names = sorted(p.name for p in (res.bundle_dir / "evidence").iterdir())
                self.assertEqual(names, [f"E-{n:03d}.json" for n in range(1, len(names) + 1)])
                position = int(diag[2:]) - 1
                self.assertTrue(0 <= position < len(names))
                positions.add(position)
                again = generate(t, Path(tmp) / f"again{seed}")
                self.assertEqual(load_json(again.sealed_path)["diagnostic_ids"], [diag])
                self.assertEqual(again.bundle_sha256, res.bundle_sha256)
        self.assertGreaterEqual(len(positions), 4, positions)

    def test_cohort_size_band(self):
        from pilot.generator.spec import COHORT_SIZE_USERS

        for t, r in zip(self.table["templates"], self.results):
            lo, hi = COHORT_SIZE_USERS[t["params"]["cohort_size"]]
            self.assertTrue(lo <= len(read_case(r.bundle_dir)["users"]) <= hi)

    def test_n2_count_star_xs_dense_seeds_succeed(self):
        base = copy.deepcopy(
            next(t for t in self.table["templates"] if t["template_id"] == "T904")
        )
        base["params"]["cohort_size"] = "xs"
        base["params"]["event_density"] = "dense"
        with tempfile.TemporaryDirectory() as tmp:
            for seed in range(50):
                t = copy.deepcopy(base)
                t["seed"] = seed
                res = generate(t, Path(tmp) / f"s{seed}")
                self.assertTrue(res.bundle_dir.is_dir(), seed)
                self.assertTrue(res.sealed_path.is_file(), seed)

    def test_failed_generate_removes_bundle_and_sealed(self):
        from unittest import mock
        from pilot.generator import build as build_mod

        base = copy.deepcopy(
            next(t for t in self.table["templates"] if t["template_id"] == "T904")
        )
        cid = build_mod.case_id_for(base)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with mock.patch.object(
                build_mod, "make_evidence", side_effect=RuntimeError("boom")
            ):
                with self.assertRaisesRegex(RuntimeError, "boom"):
                    generate(base, root)
            self.assertFalse((root / "bundles" / cid).exists())
            self.assertFalse((root / "sealed" / f"{cid}.truth.json").exists())

            # Failure while writing the sealed truth file removes both bundle and sealed file.
            real_write = build_mod._write

            def fail_on_sealed(path, data):
                if path.name.endswith(".truth.json"):
                    real_write(path, b"partial")
                    raise OSError("disk full")
                real_write(path, data)

            with mock.patch.object(build_mod, "_write", side_effect=fail_on_sealed):
                with self.assertRaisesRegex(OSError, "disk full"):
                    generate(base, root)
            self.assertFalse((root / "bundles" / cid).exists())
            self.assertFalse((root / "sealed" / f"{cid}.truth.json").exists())

            # Existing bundle directory is still refused and NOT removed.
            ok = generate(base, root)
            with self.assertRaises(FileExistsError):
                generate(base, root)
            self.assertTrue(ok.bundle_dir.is_dir())
            self.assertTrue(ok.sealed_path.is_file())


if __name__ == "__main__":
    unittest.main()
