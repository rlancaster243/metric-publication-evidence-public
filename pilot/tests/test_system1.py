import json
import tempfile
import unittest
from pathlib import Path

from pilot.arms import load_prompt
from pilot.arms.definitions import _read_contract
from pilot.calllog import CallLog
from pilot.generator.build import CONTRACT_MD
from pilot.models.base import Response, Usage
from pilot.models.gemini_decision import response_format_for
from pilot.models.mock import MockClient
from pilot.system1 import (
    SYSTEM1_PARAPHRASE_FILES,
    SYSTEM1_TOURNAMENT_FILE,
    RankResult,
    System1,
    System1Error,
    read_contract,
)
from pilot.tests import netguard
from pilot.tools.ranked_queue import ranked_queue


def setUpModule():
    netguard.block()


ITEMS = [
    {"id": "E-001", "kind": "ticket", "title": "A", "body": "a" * 16},
    {"id": "E-002", "kind": "query_log", "title": "B", "body": "b" * 16},
    {"id": "E-003", "kind": "schema_doc", "title": "C", "body": "c" * 16},
]

CONTRACT = CONTRACT_MD


def response(answers):
    text = json.dumps({"answers": answers, "block_reason": None})
    return Response(
        text=text,
        tool_calls=(),
        returned_model="gemini-decision-1",
        usage=Usage(0, 0, 0),
        latency_ms=1,
        status=200,
        attempts=1,
        raw_sha256="0" * 64,
    )


def score_response(e1, e2, e3):
    return response({"E-001": e1, "E-002": e2, "E-003": e3})


PARAPHRASES = tuple(load_prompt(name) for name in SYSTEM1_PARAPHRASE_FILES)
TOURNAMENT = load_prompt(SYSTEM1_TOURNAMENT_FILE)


class RegistrationClient:
    """Fake decision client: records registrations and refuses unregistered formats."""

    def __init__(self, script):
        self._script = list(script)
        self.requests = []
        self.registrations = []

    def register_questions(self, questions):
        fmt = response_format_for(questions)
        self.registrations.append((fmt, questions))
        return fmt

    def complete(self, request):
        if request.response_format not in {fmt for fmt, _ in self.registrations}:
            raise AssertionError(
                "questions for this response_format were not registered"
            )
        self.requests.append(request)
        if not self._script:
            raise IndexError("RegistrationClient script exhausted")
        item = self._script.pop(0)
        if isinstance(item, BaseException):
            raise item
        return item


class System1TestCase(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.log = CallLog(Path(directory.name) / "calls.jsonl")

    def assert_log_matches_calls(self, result):
        lines = self.log.path.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), len(result.calls))


class PromptTests(System1TestCase):
    def test_default_uses_the_loaded_prompt_files(self):
        system = System1(MockClient([]), call_log=self.log)
        self.assertEqual(system.paraphrases, PARAPHRASES)
        self.assertEqual(system.tournament_prompt, TOURNAMENT)

    def test_score_and_choice_questions_use_the_prompt_text(self):
        system = System1(MockClient([]), call_log=self.log)
        questions = system._score_questions(ITEMS, PARAPHRASES[0])
        for question in questions.values():
            self.assertEqual(question["instructions"], PARAPHRASES[0])
        choice = system._choice_questions("E-001", "E-002")
        self.assertEqual(choice["choice"]["instructions"], TOURNAMENT)

    def test_paraphrase_count_must_be_exactly_five(self):
        for paraphrases in (
            (),
            ("p1",),
            ("p1", "p2", "p3", "p4"),
            ("p1", "p2", "p3", "p4", "p5", "p6"),
        ):
            with self.subTest(count=len(paraphrases)):
                with self.assertRaises(ValueError):
                    System1(MockClient([]), paraphrases, call_log=self.log)

    def test_call_log_is_required(self):
        with self.assertRaises(TypeError):
            System1(MockClient([]), PARAPHRASES)
        with self.assertRaises(ValueError):
            System1(MockClient([]), PARAPHRASES, call_log=None)


class ConsensusTests(System1TestCase):
    def test_borda_consensus_and_ties(self):
        script = [score_response(20, 90, 10) for _ in range(5)]
        client = MockClient(script)
        result = System1(client, PARAPHRASES, call_log=self.log).rank(
            "CASE-1", ITEMS, CONTRACT
        )
        self.assertEqual(result.order, ("E-002", "E-001", "E-003"))
        self.assertEqual(result.per_item_scores, {"E-001": 5, "E-002": 10, "E-003": 0})
        self.assertFalse(result.critical)
        self.assertEqual(len(result.calls), 5)
        self.assertEqual(len(client.requests), 5)
        self.assert_log_matches_calls(result)
        for request in client.requests:
            self.assertEqual(request.provider, "gemini-decision")
            self.assertEqual(request.role, "ranker")
            self.assertNotEqual(request.user_id, "")

    def test_tie_breaks_on_id(self):
        script = [score_response(50, 50, 10) for _ in range(5)]
        client = MockClient(script)
        result = System1(client, PARAPHRASES, call_log=self.log).rank(
            "CASE-1", ITEMS, CONTRACT
        )
        self.assertEqual(result.order, ("E-001", "E-002", "E-003"))
        self.assert_log_matches_calls(result)

    def test_two_ranks_of_one_bundle_get_different_ids(self):
        script = [score_response(20, 90, 10) for _ in range(10)]
        client = MockClient(script)
        system = System1(client, PARAPHRASES, call_log=self.log)
        system.rank("CASE-1", ITEMS, CONTRACT)
        system.rank("CASE-1", ITEMS, CONTRACT)
        self.assertEqual(len(client.requests), 10)
        self.assertEqual(len({request.user_id for request in client.requests}), 10)
        self.assertNotEqual(client.requests[0].user_id, client.requests[5].user_id)
        self.assertNotEqual(client.requests[0].session_id, client.requests[5].session_id)
        lines = self.log.path.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), 10)


class CriticalAndTournamentTests(System1TestCase):
    def _critical_script(self):
        return [
            score_response(100, 90, 0),
            score_response(90, 100, 0),
            score_response(0, 90, 100),
            score_response(90, 0, 100),
            score_response(100, 0, 90),
        ]

    def test_critical_detection_and_capped_tournament(self):
        script = self._critical_script()
        script.append(response({"choice": "E-002"}))
        script.append(response({"choice": "E-001"}))
        client = MockClient(script)
        result = System1(
            client, PARAPHRASES, cap=2, budget_tokens=10, call_log=self.log
        ).rank("CASE-1", ITEMS, CONTRACT)
        self.assertTrue(result.critical)
        self.assertEqual(result.order, ("E-001", "E-002", "E-003"))
        self.assertEqual(len(result.calls), 7)
        self.assertEqual(len(client.requests), 7)
        self.assert_log_matches_calls(result)
        self.assertEqual(
            [call["kind"] for call in result.calls],
            ["score"] * 5 + ["choice"] * 2,
        )

    def test_zero_cap_runs_no_comparison(self):
        client = MockClient(self._critical_script())
        result = System1(
            client, PARAPHRASES, cap=0, budget_tokens=10, call_log=self.log
        ).rank("CASE-1", ITEMS, CONTRACT)
        self.assertTrue(result.critical)
        self.assertEqual(len(result.calls), 5)
        self.assertEqual(len(client.requests), 5)
        self.assert_log_matches_calls(result)


class ContractInputTests(System1TestCase):
    def _critical_with_choices(self):
        return [
            score_response(100, 90, 0),
            score_response(90, 100, 0),
            score_response(0, 90, 100),
            score_response(90, 0, 100),
            score_response(100, 0, 90),
            response({"choice": "E-002"}),
            response({"choice": "E-001"}),
        ]

    def test_bundle_contract_is_sent_in_every_score_and_pairwise_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundle_dir = Path(tmp) / "bundle"
            bundle_dir.mkdir()
            (bundle_dir / "contract.md").write_text(CONTRACT_MD, encoding="utf-8")
            self.assertEqual(read_contract(bundle_dir), _read_contract(bundle_dir))

            client = MockClient(self._critical_with_choices())
            result = System1(
                client, PARAPHRASES, cap=2, budget_tokens=10, call_log=self.log
            ).rank("CASE-1", ITEMS, bundle=bundle_dir)
            self.assertTrue(result.critical)
            self.assertEqual(
                [call["kind"] for call in result.calls],
                ["score"] * 5 + ["choice"] * 2,
            )
            self.assertEqual(len(client.requests), 7)

            expected_contract = _read_contract(bundle_dir).rstrip("\n")
            for index, request in enumerate(client.requests):
                with self.subTest(call_index=index, kind=result.calls[index]["kind"]):
                    self.assertIn(expected_contract, request.messages[0].content)

    def test_explicit_contract_is_sent_in_every_score_and_pairwise_input(self):
        custom_contract = "Frozen contract marker: rule X-999\n"
        client = MockClient(self._critical_with_choices())
        result = System1(
            client, PARAPHRASES, cap=2, budget_tokens=10, call_log=self.log
        ).rank("CASE-1", ITEMS, contract=custom_contract)
        self.assertTrue(result.critical)
        self.assertEqual(
            [call["kind"] for call in result.calls],
            ["score"] * 5 + ["choice"] * 2,
        )
        self.assertEqual(len(client.requests), 7)
        for index, request in enumerate(client.requests):
            with self.subTest(call_index=index, kind=result.calls[index]["kind"]):
                self.assertIn(custom_contract.rstrip("\n"), request.messages[0].content)

    def test_omitted_or_empty_contract_raises(self):
        system = System1(MockClient([]), PARAPHRASES, call_log=self.log)
        with self.assertRaises(ValueError):
            system.rank("CASE-1", ITEMS)
        with self.assertRaises(ValueError):
            system.rank("CASE-1", [])
        with self.assertRaises(TypeError):
            system.rank("CASE-1", ITEMS, contract=123)
        for blank in ("", "   \n\t "):
            with self.subTest(contract=blank):
                with self.assertRaises(ValueError):
                    system.rank("CASE-1", ITEMS, contract=blank)
        with tempfile.TemporaryDirectory() as tmp:
            empty_bundle = Path(tmp) / "empty"
            empty_bundle.mkdir()
            with self.assertRaises(FileNotFoundError):
                system.rank("CASE-1", ITEMS, bundle=empty_bundle)
            with self.assertRaises(ValueError):
                system.rank("CASE-1", ITEMS, contract=CONTRACT, bundle=empty_bundle)
            (empty_bundle / "contract.md").write_text(" \n", encoding="utf-8")
            with self.assertRaises(ValueError):
                system.rank("CASE-1", ITEMS, bundle=empty_bundle)


class UnparseableAnswerTests(System1TestCase):
    def test_unparseable_or_missing_scores_raise(self):
        for bad in ("high", None, True, {"other": 1}, "nan", "inf"):
            with self.subTest(score=bad):
                client = MockClient([score_response(bad, 10, 20)])
                with self.assertRaises(System1Error):
                    System1(client, PARAPHRASES, call_log=self.log).rank(
                        "CASE-1", ITEMS, CONTRACT
                    )
        client = MockClient([response({"E-001": 1, "E-002": 2})])
        with self.assertRaises(System1Error):
            System1(client, PARAPHRASES, call_log=self.log).rank(
                "CASE-1", ITEMS, CONTRACT
            )

    def test_unparseable_choice_raises(self):
        script = [
            score_response(100, 90, 0),
            score_response(90, 100, 0),
            score_response(0, 90, 100),
            score_response(90, 0, 100),
            score_response(100, 0, 90),
            response({"choice": "neither"}),
        ]
        with self.assertRaises(System1Error):
            System1(
                MockClient(script), PARAPHRASES, cap=2, budget_tokens=10, call_log=self.log
            ).rank("CASE-1", ITEMS, CONTRACT)


class RegistrationTests(System1TestCase):
    def test_every_score_and_choice_call_registers_its_questions(self):
        client = RegistrationClient(
            [
                score_response(100, 90, 0),
                score_response(90, 100, 0),
                score_response(0, 90, 100),
                score_response(90, 0, 100),
                score_response(100, 0, 90),
                response({"choice": "E-002"}),
                response({"choice": "E-001"}),
            ]
        )
        result = System1(
            client, PARAPHRASES, cap=2, budget_tokens=10, call_log=self.log
        ).rank("CASE-1", ITEMS, CONTRACT)
        self.assertTrue(result.critical)
        self.assertEqual(len(result.calls), 7)
        self.assertEqual(len(client.requests), 7)
        self.assertEqual(len(client.registrations), 7)
        self.assertEqual(
            [fmt for fmt, _ in client.registrations],
            [request.response_format for request in client.requests],
        )
        self.assert_log_matches_calls(result)


class ShuffleTests(unittest.TestCase):
    def _result(self):
        return RankResult(
            order=("E-001", "E-002", "E-003", "E-004"),
            per_item_scores={"E-001": 10, "E-002": 10, "E-003": 5, "E-004": 5},
            critical=False,
            calls=(),
        )

    def test_seeded_group_permutation_is_stable_and_differs(self):
        result = self._result()
        first = ranked_queue(None, result, shuffle_seed=0)
        again = ranked_queue(None, result, shuffle_seed=0)
        self.assertEqual(first, again)
        variants = {ranked_queue(None, result, shuffle_seed=seed) for seed in range(100)}
        self.assertGreater(len(variants), 1)
        self.assertEqual(ranked_queue(None, result), result.order)
        for output in variants:
            self.assertEqual(set(output), set(result.order))
            self.assertLess(output.index("E-001"), output.index("E-002"))
            self.assertLess(output.index("E-003"), output.index("E-004"))
            self.assertIn(output, (result.order, ("E-003", "E-004", "E-001", "E-002")))

    def test_non_consecutive_equal_scores_stay_grouped_on_shuffle(self):
        result = RankResult(
            order=("E-001", "E-003", "E-002"),
            per_item_scores={"E-001": 10, "E-002": 10, "E-003": 5},
            critical=True,
            calls=(),
        )
        self.assertEqual(ranked_queue(None, result), ("E-001", "E-003", "E-002"))
        variants = {ranked_queue(None, result, shuffle_seed=seed) for seed in range(30)}
        self.assertLessEqual(len(variants), 2)
        for output in variants:
            self.assertLess(output.index("E-001"), output.index("E-002"))
            self.assertIn(output, (("E-001", "E-002", "E-003"), ("E-003", "E-001", "E-002")))


if __name__ == "__main__":
    unittest.main()
