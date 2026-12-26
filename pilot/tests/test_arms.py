import hashlib
import json
import random
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pilot import bundle as bundle_mod
from pilot.arms import DRAFT_LINE, prompt_text
from pilot.arms.definitions import (
    ARMS,
    Arm,
    Decision,
    RunContext,
    _queue_ids,
    _strip_draft_line,
)
from pilot.calllog import CallLog
from pilot.models.base import Response, ToolCall, Usage, new_session
from pilot.models.mock import MockClient
from pilot.system1 import RankResult
from pilot.tests import netguard
from pilot.tools.guard_trace import render, trace_from_bundle
from pilot.tools.runner import RecordedRunner
from pilot.tools.specs import STEP_CAP

W = 604_800_000_000
A = 1000
CANDIDATE_SQL = b"SELECT user_id FROM users;\n"
CURRENT = hashlib.sha256(CANDIDATE_SQL).hexdigest()


def setUpModule():
    netguard.block()


def _json(path: Path, obj) -> None:
    path.write_text(
        json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def make_bundle(base: Path, *, short_coverage: bool = False) -> Path:
    base.mkdir(parents=True, exist_ok=True)
    hwm = A + W - (1 if short_coverage else 0)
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
    (base / "candidate.sql").write_bytes(CANDIDATE_SQL)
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
    _json(base / "result.json", {"retained": [1], "retained_count": 1, "cohort_count": 1})
    (base / "contract.md").write_text("contract\n", encoding="utf-8")
    (base / "evidence").mkdir(exist_ok=True)
    _json(
        base / "evidence" / "E-001.json",
        {"id": "E-001", "kind": "ticket", "title": "Note", "body": "Body"},
    )
    bundle_mod.write(base)
    return base


def retention_text() -> str:
    return (
        "retained: 1\nretained_count: 1\ncohort_count: 1\n"
        "null_return_rows: 0\nnull_activation_users: 0\nquarantined_rows: 0\n"
        "release: OK\n"
    )


def answer(text: str | None = None, *, tool_calls: tuple[ToolCall, ...] = ()) -> Response:
    return Response(
        text=text,
        tool_calls=tool_calls,
        returned_model="deepseek-flash",
        usage=Usage(0, 0, 0),
        latency_ms=1,
        status=200,
        attempts=1,
        raw_sha256="0" * 64,
    )


HOLD = "DECISION: HOLD\nEARLIEST: none\nCITED: none"
PUBLISH = "DECISION: PUBLISH\nEARLIEST: E-001\nCITED: E-001"


def context(tmp: str, seed: int, factory=None) -> RunContext:
    return RunContext(
        session=new_session("reviewer", "case-1", "D", 0, random.Random(seed)),
        call_log=CallLog(Path(tmp) / "calls.jsonl"),
        order_seed=seed,
        workdir=Path(tmp) / "work",
        session_factory=factory,
    )


class ArmTableTests(unittest.TestCase):
    def test_table_is_exact(self):
        expected = {
            "A": (("open_item", "run_query"), (), False, False, False, False, False),
            "B": (
                ("open_item", "run_query"),
                ("coverage", "receipt", "identity"),
                False,
                False,
                False,
                False,
                False,
            ),
            "B+": (
                ("open_item", "run_query"),
                ("coverage", "receipt", "identity"),
                True,
                False,
                False,
                False,
                False,
            ),
            "C": (
                ("open_item", "run_query"),
                ("coverage", "receipt", "identity"),
                False,
                False,
                True,
                False,
                False,
            ),
            "C-shuf": (
                ("open_item", "run_query"),
                ("coverage", "receipt", "identity"),
                False,
                False,
                True,
                False,
                False,
            ),
            "D": (
                ("open_item", "run_query"),
                ("coverage", "receipt", "identity"),
                False,
                False,
                False,
                True,
                True,
            ),
            "I": (
                ("open_item", "run_query"),
                ("coverage", "receipt", "identity"),
                True,
                True,
                True,
                False,
                False,
            ),
        }
        self.assertEqual(set(ARMS), set(expected))
        for name, row in expected.items():
            with self.subTest(arm=name):
                spec = ARMS[name]
                self.assertEqual(spec.name, name)
                self.assertEqual(spec.tools, row[0])
                self.assertEqual(spec.mandatory_checks, row[1])
                self.assertEqual(spec.lean_diff, row[2])
                self.assertEqual(spec.guard_trace, row[3])
                self.assertEqual(spec.system1, row[4])
                self.assertEqual(spec.d_trigger, row[5])
                self.assertEqual(spec.thinking_mode, row[6])

    def test_i_has_no_d_trigger_and_d_owns_thinking(self):
        self.assertFalse(ARMS["I"].d_trigger)
        self.assertFalse(ARMS["I"].thinking_mode)
        self.assertTrue(ARMS["D"].d_trigger)
        self.assertTrue(ARMS["D"].thinking_mode)


class ArmQueueTests(unittest.TestCase):
    def test_c_shuf_requires_a_rank_result(self):
        with self.assertRaises(ValueError):
            _queue_ids(Path("."), ("E-001", "E-002"), ARMS["C-shuf"], 0)

    def test_c_shuf_permutes_the_rank_result_groups(self):
        result = RankResult(
            order=("E-001", "E-002", "E-003", "E-004"),
            per_item_scores={"E-001": 10, "E-002": 10, "E-003": 5, "E-004": 5},
            critical=False,
            calls=(),
        )
        output = _queue_ids(Path("."), result, ARMS["C-shuf"], 0)
        self.assertEqual(set(output), set(result.order))
        self.assertLess(output.index("E-001"), output.index("E-002"))
        self.assertLess(output.index("E-003"), output.index("E-004"))
        self.assertIn(output, (result.order, ("E-003", "E-004", "E-001", "E-002")))


class ArmRunTests(unittest.TestCase):
    def test_strip_draft_line_only_drops_draft_header(self):
        self.assertEqual(
            _strip_draft_line(f"{DRAFT_LINE}\nArm body line 1\nLine 2\n"),
            "Arm body line 1\nLine 2\n",
        )
        self.assertEqual(_strip_draft_line(DRAFT_LINE), "")
        self.assertEqual(
            _strip_draft_line("Arm body line 1\nLine 2\n"),
            "Arm body line 1\nLine 2\n",
        )
        self.assertEqual(
            _strip_draft_line("Arm body single line"),
            "Arm body single line",
        )

    def test_arm_run_drops_only_leading_draft_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = make_bundle(Path(tmp) / "bundle")

            with mock.patch(
                "pilot.arms.definitions.prompt_text",
                return_value=f"{DRAFT_LINE}\nCustom first line\nCustom second line\n",
            ):
                client = MockClient([answer(PUBLISH)])
                Arm(ARMS["A"]).run(
                    base, None, client, RecordedRunner({}), context(tmp, 16)
                )
                system_msg = client.requests[0].messages[0].content
                self.assertEqual(system_msg.count(DRAFT_LINE), 1)
                self.assertIn("Custom first line\nCustom second line\n", system_msg)

            with mock.patch(
                "pilot.arms.definitions.prompt_text",
                return_value="Custom first line\nCustom second line\n",
            ):
                client = MockClient([answer(PUBLISH)])
                Arm(ARMS["A"]).run(
                    base, None, client, RecordedRunner({}), context(tmp, 17)
                )
                system_msg = client.requests[0].messages[0].content
                self.assertEqual(system_msg.count(DRAFT_LINE), 1)
                self.assertIn("Custom first line\nCustom second line\n", system_msg)

    def test_system_prompt_keeps_single_draft_header(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = make_bundle(Path(tmp) / "bundle")
            for arm_name in ("A", "B", "D"):
                with self.subTest(arm=arm_name):
                    client = MockClient([answer(PUBLISH)])
                    Arm(ARMS[arm_name]).run(
                        base, None, client, RecordedRunner({}), context(tmp, 10)
                    )
                    system_msg = client.requests[0].messages[0].content
                    self.assertEqual(system_msg.count(DRAFT_LINE), 1)
                    arm_body = prompt_text(arm_name).split("\n", 1)[1]
                    self.assertIn(arm_body, system_msg)

    def test_every_arm_and_role_uses_the_same_default_budget(self):
        # AMD-2026-12-12-token-cap-2700 and AMD-2026-12-12-step-cap-16: one cap
        # (16 steps, 2,700 tokens) for every arm's reviewer session and for Arm D's
        # reasoner session.
        from pilot import agent_loop

        created = []

        class RecordingBudget(agent_loop.Budget):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                created.append(self)

        with tempfile.TemporaryDirectory() as tmp:
            base = make_bundle(Path(tmp) / "bundle", short_coverage=True)
            accept = (
                "loaded 5 steps from x\n"
                "replay result: accept (proposal=v2 approval=v2 approvalPending=None "
                "authorized=true executed=v2)\n"
            )
            table = {
                bundle_mod.bundle_hash_of(base): (retention_text(), 0),
                hashlib.sha256(render(trace_from_bundle(base)).encode("utf-8")).hexdigest(): (
                    accept,
                    0,
                ),
            }
            ranked = RankResult(
                order=("E-001",), per_item_scores={"E-001": 1}, critical=False, calls=()
            )

            def factory(role):
                return new_session(role, "case-1", "D", 0, random.Random(31))

            for seed, name in enumerate(sorted(ARMS), start=40):
                with self.subTest(arm=name):
                    created.clear()
                    # PUBLISH beside the short-coverage finding starts D's reasoner.
                    client = MockClient([answer(PUBLISH), answer(HOLD)])
                    with mock.patch("pilot.agent_loop.Budget", RecordingBudget):
                        Arm(ARMS[name]).run(
                            base,
                            ranked if ARMS[name].system1 else None,
                            client,
                            RecordedRunner(table),
                            context(tmp, seed, factory),
                        )
                    roles = [request.role for request in client.requests]
                    expected_roles = ["reviewer", "reasoner"] if name == "D" else ["reviewer"]
                    self.assertEqual(roles, expected_roles)
                    self.assertEqual(len(created), len(expected_roles))
                    for budget in created:
                        self.assertEqual((budget.step_cap, budget.token_cap), (16, 2700))
                    for request in client.requests:
                        self.assertIn(
                            "at most 16 steps and 2,700 estimated evidence tokens",
                            request.messages[1].content,
                        )
                        self.assertNotIn("at most 8 steps", request.messages[1].content)

    def test_every_arm_and_role_gets_the_same_final_turn_text(self):
        # AMD-2026-12-12-final-turn-text-v2: at the cap every arm's reviewer, and Arm
        # D's reasoner, gets FINAL_ANSWER_PROMPT verbatim as the last user message of
        # its one final request, and no earlier request carries it.
        from pilot.agent_loop import FINAL_ANSWER_PROMPT

        with tempfile.TemporaryDirectory() as tmp:
            base = make_bundle(Path(tmp) / "bundle", short_coverage=True)
            accept = (
                "loaded 5 steps from x\n"
                "replay result: accept (proposal=v2 approval=v2 approvalPending=None "
                "authorized=true executed=v2)\n"
            )
            table = {
                bundle_mod.bundle_hash_of(base): (retention_text(), 0),
                hashlib.sha256(render(trace_from_bundle(base)).encode("utf-8")).hexdigest(): (
                    accept,
                    0,
                ),
            }
            ranked = RankResult(
                order=("E-001",), per_item_scores={"E-001": 1}, critical=False, calls=()
            )

            def factory(role):
                return new_session(role, "case-1", "D", 0, random.Random(37))

            open_call = ToolCall("c1", "open_item", '{"item_id":"E-001"}')
            texts_by_role: dict[str, set[str]] = {}
            for seed, name in enumerate(sorted(ARMS), start=60):
                with self.subTest(arm=name):
                    capped = [answer(tool_calls=(open_call,)) for _ in range(STEP_CAP)]
                    script = capped + [answer(PUBLISH)]
                    if name == "D":
                        # PUBLISH beside the short-coverage finding starts the reasoner,
                        # which also reaches the step cap.
                        script += [answer(tool_calls=(open_call,)) for _ in range(STEP_CAP)]
                        script += [answer(HOLD)]
                    client = MockClient(script)
                    decision = Arm(ARMS[name]).run(
                        base,
                        ranked if ARMS[name].system1 else None,
                        client,
                        RecordedRunner(table),
                        context(tmp, seed, factory),
                    )
                    self.assertEqual(client._script, [])
                    self.assertEqual(decision.reviewer_session_outcome, "answer_at_cap")
                    final_indexes = [STEP_CAP]
                    if name == "D":
                        final_indexes.append(2 * STEP_CAP + 1)
                        self.assertEqual(client.requests[-1].role, "reasoner")
                        self.assertEqual(decision.session_outcome, "answer_at_cap")
                    self.assertEqual(len(client.requests), final_indexes[-1] + 1)
                    for index, request in enumerate(client.requests):
                        contents = [m.content for m in request.messages]
                        if index in final_indexes:
                            self.assertEqual(request.messages[-1].role, "user")
                            self.assertEqual(contents[-1], FINAL_ANSWER_PROMPT)
                            self.assertEqual(contents.count(FINAL_ANSWER_PROMPT), 1)
                            texts_by_role.setdefault(request.role, set()).add(contents[-1])
                        else:
                            self.assertNotIn(FINAL_ANSWER_PROMPT, contents)
            self.assertEqual(
                texts_by_role,
                {"reviewer": {FINAL_ANSWER_PROMPT}, "reasoner": {FINAL_ANSWER_PROMPT}},
            )

    def test_session_outcome_propagates_reviewer_outcomes(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = make_bundle(Path(tmp) / "bundle")

            client = MockClient([answer(PUBLISH)])
            decision = Arm(ARMS["A"]).run(
                base, None, client, RecordedRunner({}), context(tmp, 11)
            )
            self.assertEqual(decision.label, "PUBLISH")
            self.assertEqual(decision.session_outcome, "answer")

            client = MockClient([answer("looks fine to me")])
            decision = Arm(ARMS["A"]).run(
                base, None, client, RecordedRunner({}), context(tmp, 12)
            )
            self.assertEqual(decision.label, "ESCALATE-unresolved")
            self.assertFalse(decision.binding)
            self.assertEqual(decision.session_outcome, "format_failure")

            open_call = ToolCall("c1", "open_item", '{"item_id":"E-001"}')
            # At the step cap the reviewer gets one final turn (no tools run).
            capped = [answer(tool_calls=(open_call,)) for _ in range(STEP_CAP)]
            client = MockClient(capped + [answer("still unsure")])
            decision = Arm(ARMS["A"]).run(
                base, None, client, RecordedRunner({}), context(tmp, 13)
            )
            self.assertEqual(decision.label, "ESCALATE-unresolved")
            self.assertTrue(decision.binding)
            self.assertEqual(decision.steps, STEP_CAP)
            self.assertEqual(decision.session_outcome, "cap")
            self.assertEqual(len(client.requests), STEP_CAP + 1)

            capped = [answer(tool_calls=(open_call,)) for _ in range(STEP_CAP)]
            client = MockClient(capped + [answer(HOLD)])
            decision = Arm(ARMS["A"]).run(
                base, None, client, RecordedRunner({}), context(tmp, 16)
            )
            self.assertEqual(decision.label, "HOLD")
            self.assertTrue(decision.binding)
            self.assertEqual(decision.steps, STEP_CAP)
            self.assertEqual(decision.session_outcome, "answer_at_cap")
            # Non-D arms: the reviewer's outcome is the session outcome.
            self.assertEqual(decision.reviewer_session_outcome, "answer_at_cap")

    def test_d_session_outcome_follows_reasoner(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = make_bundle(Path(tmp) / "bundle", short_coverage=True)

            def factory(role):
                self.assertEqual(role, "reasoner")
                return new_session("reasoner", "case-1", "D", 0, random.Random(19))

            client = MockClient([answer(PUBLISH), answer(HOLD)])
            decision = Arm(ARMS["D"]).run(
                base, None, client, RecordedRunner({}), context(tmp, 14, factory)
            )
            self.assertEqual(decision.label, "HOLD")
            self.assertEqual(decision.session_outcome, "answer")

            client = MockClient([answer(PUBLISH), answer("cannot parse this")])
            decision = Arm(ARMS["D"]).run(
                base, None, client, RecordedRunner({}), context(tmp, 15, factory)
            )
            self.assertEqual(decision.label, "ESCALATE-unresolved")
            self.assertEqual(decision.session_outcome, "format_failure")

    def test_d_reviewer_publish_at_cap_triggers_the_reasoner(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = make_bundle(Path(tmp) / "bundle", short_coverage=True)

            def factory(role):
                self.assertEqual(role, "reasoner")
                return new_session("reasoner", "case-1", "D", 0, random.Random(21))

            open_call = ToolCall("c1", "open_item", '{"item_id":"E-001"}')
            capped = [answer(tool_calls=(open_call,)) for _ in range(STEP_CAP)]
            client = MockClient(capped + [answer(PUBLISH), answer(HOLD)])
            decision = Arm(ARMS["D"]).run(
                base, None, client, RecordedRunner({}), context(tmp, 22, factory)
            )
            self.assertEqual(len(client.requests), STEP_CAP + 2)
            reasoner_request = client.requests[STEP_CAP + 1]
            self.assertEqual(reasoner_request.role, "reasoner")
            first_user = reasoner_request.messages[1]
            self.assertEqual(first_user.role, "user")
            self.assertTrue(first_user.content.endswith("Reviewer answer:\n" + PUBLISH))
            self.assertEqual(decision.label, "HOLD")
            self.assertTrue(decision.binding)
            self.assertEqual(decision.session_outcome, "answer")
            # The reviewer's own outcome is kept even though the reasoner decided.
            self.assertEqual(decision.reviewer_session_outcome, "answer_at_cap")

            # The reasoner is its own session with its own budget: it can bind too
            # and gets its own final turn. Cell maximum: 2 x (step_cap + 1) calls.
            reasoner_capped = [answer(tool_calls=(open_call,)) for _ in range(STEP_CAP)]
            client = MockClient(
                capped + [answer(PUBLISH)] + reasoner_capped + [answer(HOLD)]
            )
            decision = Arm(ARMS["D"]).run(
                base, None, client, RecordedRunner({}), context(tmp, 23, factory)
            )
            self.assertEqual(len(client.requests), 2 * (STEP_CAP + 1))
            self.assertEqual(client.requests[2 * STEP_CAP + 1].role, "reasoner")
            self.assertEqual(decision.label, "HOLD")
            self.assertTrue(decision.binding)
            self.assertEqual(decision.session_outcome, "answer_at_cap")
            self.assertEqual(decision.reviewer_session_outcome, "answer_at_cap")

    def test_d_is_always_flagged(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = make_bundle(Path(tmp) / "bundle")
            client = MockClient([answer(PUBLISH)])
            decision = Arm(ARMS["D"]).run(
                base, None, client, RecordedRunner({}), context(tmp, 1)
            )
            self.assertIsInstance(decision, Decision)
            self.assertTrue(decision.flagged)
            self.assertEqual(decision.label, "PUBLISH")
            self.assertEqual(len(client.requests), 1)

    def test_unsupported_hold_without_findings_does_not_start_the_reasoner(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = make_bundle(Path(tmp) / "bundle")
            client = MockClient([answer(HOLD)])
            decision = Arm(ARMS["D"]).run(
                base, None, client, RecordedRunner({}), context(tmp, 4)
            )
            self.assertTrue(decision.flagged)
            self.assertEqual(decision.label, "HOLD")
            self.assertEqual(decision.cited_ids, ())
            self.assertEqual(len(client.requests), 1)
            self.assertEqual(client.requests[0].role, "reviewer")
            self.assertFalse(client.requests[0].thinking_mode)

    def test_d_triggers_the_reasoner_on_publish_with_a_mandatory_finding(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = make_bundle(Path(tmp) / "bundle", short_coverage=True)
            reasoner_session = new_session("reasoner", "case-1", "D", 0, random.Random(9))

            def factory(role):
                self.assertEqual(role, "reasoner")
                return reasoner_session

            client = MockClient([answer(PUBLISH), answer(HOLD)])
            decision = Arm(ARMS["D"]).run(
                base, None, client, RecordedRunner({}), context(tmp, 2, factory)
            )
            self.assertTrue(decision.flagged)
            self.assertEqual(decision.label, "HOLD")
            self.assertEqual(len(client.requests), 2)
            self.assertFalse(client.requests[0].thinking_mode)
            self.assertTrue(client.requests[1].thinking_mode)
            self.assertEqual(client.requests[1].role, "reasoner")
            self.assertEqual(client.requests[1].user_id, reasoner_session.user_id)
            self.assertIn("Reviewer answer:", client.requests[1].messages[1].content)

    def test_i_runs_without_d_and_is_never_flagged(self):
        with tempfile.TemporaryDirectory() as tmp:
            # A PUBLISH decision beside a mandatory finding is the arm D trigger;
            # arm I must not act on it. The short coverage gives the finding.
            base = make_bundle(Path(tmp) / "bundle", short_coverage=True)
            trace = trace_from_bundle(base)
            accept = (
                "loaded 5 steps from x\n"
                "replay result: accept (proposal=v2 approval=v2 approvalPending=None "
                "authorized=true executed=v2)\n"
            )
            table = {
                bundle_mod.bundle_hash_of(base): (retention_text(), 0),
                hashlib.sha256(render(trace).encode("utf-8")).hexdigest(): (accept, 0),
            }
            client = MockClient([answer(PUBLISH)])
            decision = Arm(ARMS["I"]).run(
                base,
                ("E-001",),
                client,
                RecordedRunner(table),
                context(tmp, 3),
            )
            self.assertFalse(decision.flagged)
            self.assertEqual(decision.label, "PUBLISH")
            self.assertEqual(decision.forced_hold_reasons, ())
            self.assertFalse(ARMS["I"].d_trigger)
            self.assertEqual(len(client.requests), 1)
            self.assertNotIn(
                "Mandatory findings: none", client.requests[0].messages[1].content
            )
            self.assertIn("Mandatory findings:", client.requests[0].messages[1].content)
            self.assertEqual(client.requests[0].role, "reviewer")
            self.assertFalse(client.requests[0].thinking_mode)


if __name__ == "__main__":
    unittest.main()
