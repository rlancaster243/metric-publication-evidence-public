import json
import random
import tempfile
import unittest
from pathlib import Path

from pilot import bundle as bundle_mod
from pilot.agent_loop import (
    FINAL_ANSWER_PROMPT,
    MAX_TOKENS,
    SKIPPED_TOOL_TEXT,
    TOOL_USAGE_LINE,
    parse_final_answer,
    run_session,
)
from pilot.calllog import CallLog
from pilot.generator.distractors import est_tokens
from pilot.models import deepseek
from pilot.models.base import Response, ToolCall, Usage, new_session
from pilot.models.mock import MockClient
from pilot.tests import netguard
from pilot.tests.test_prompts_clean import DENIED_WORDS
from pilot.tools.open_item import open_item
from pilot.tools.specs import STEP_CAP, TOKEN_CAP, Budget, specs_for


def setUpModule():
    netguard.block()


HOLD = "DECISION: HOLD\nEARLIEST: none\nCITED: none"
PUBLISH = "DECISION: PUBLISH\nEARLIEST: E-001\nCITED: E-001"


def response(text=None, tool_calls=()):
    return Response(
        text=text,
        tool_calls=tuple(tool_calls),
        returned_model="deepseek-flash",
        usage=Usage(0, 0, 0),
        latency_ms=1,
        status=200,
        attempts=1,
        raw_sha256="0" * 64,
    )


def make_bundle(base: Path, body: str = "Body", title: str = "T") -> Path:
    base.mkdir(parents=True, exist_ok=True)
    (base / "users.csv").write_text("user_id\n1\n", encoding="utf-8")
    (base / "activations.csv").write_text(
        "user_id,activation_us\n1,1000\n", encoding="utf-8"
    )
    (base / "events.csv").write_text("user_id,return_us\n1,1001\n", encoding="utf-8")
    (base / "contract.md").write_text("contract text\n", encoding="utf-8")
    (base / "evidence").mkdir(exist_ok=True)
    (base / "evidence" / "E-001.json").write_text(
        json.dumps({"id": "E-001", "kind": "ticket", "title": title, "body": body}),
        encoding="utf-8",
    )
    bundle_mod.write(base)
    return base


def tool_call(call_id="c1", name="open_item", arguments='{"item_id":"E-001"}'):
    return ToolCall(call_id, name, arguments)


class ParseTests(unittest.TestCase):
    def test_three_lines(self):
        parsed = parse_final_answer(PUBLISH)
        self.assertEqual(parsed.decision, "PUBLISH")
        self.assertEqual(parsed.earliest, "E-001")
        self.assertEqual(parsed.cited, ("E-001",))
        parsed = parse_final_answer(HOLD)
        self.assertIsNone(parsed.earliest)
        self.assertEqual(parsed.cited, ())

    def test_missing_or_invalid_lines(self):
        self.assertIsNone(parse_final_answer("DECISION: HOLD\nEARLIEST: none\n"))
        self.assertIsNone(parse_final_answer("DECISION: MAYBE\nEARLIEST: none\nCITED: none"))
        self.assertIsNone(parse_final_answer("no answer here"))


class LoopTests(unittest.TestCase):
    def _run(self, tmp, client, bundle, session, queue=(), budget=None):
        log = CallLog(Path(tmp) / "calls.jsonl")
        return run_session(
            session,
            client,
            contract=(bundle / "contract.md").read_text(encoding="utf-8"),
            system_body="review body",
            call_log=log,
            queue=queue,
            tools=specs_for(("open_item", "run_query")),
            bundle=bundle,
            budget=budget,
        )

    def test_direct_hold_and_request_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundle = make_bundle(Path(tmp) / "bundle")
            session = new_session("reviewer", "case-1", "A", 0, random.Random(1))
            client = MockClient([response(HOLD)])
            result = self._run(tmp, client, bundle, session, [{"id": "E-001", "kind": "ticket", "title": "T"}])
            self.assertEqual(result.label, "HOLD")
            self.assertEqual(result.steps, 0)
            self.assertEqual(result.evidence_tokens, 0)
            self.assertFalse(result.binding)
            request = client.requests[0]
            self.assertEqual(request.provider, deepseek.PROVIDER)
            self.assertEqual(request.model, deepseek.DEEPSEEK_API["model_id"])
            self.assertEqual(request.temperature, 0.0)
            self.assertIsNone(request.seed)
            self.assertEqual(request.max_tokens, MAX_TOKENS)
            self.assertFalse(request.thinking_mode)
            self.assertEqual(request.role, "reviewer")
            self.assertEqual(request.user_id, session.user_id)
            self.assertEqual(request.session_id, session.session_id)
            self.assertEqual(
                request.messages[0].content, session.session_nonce + "\nreview body"
            )
            self.assertIn("contract text", request.messages[1].content)
            self.assertIn("Mandatory findings: none", request.messages[1].content)
            self.assertIn("E-001", request.messages[1].content)
            self.assertEqual(
                sum(1 for _ in open(Path(tmp) / "calls.jsonl", encoding="utf-8")), 1
            )

    # -- final answer at the cap (docs/amendments/AMD-2026-12-12-final-answer-at-cap.md)

    def _over_cap_bundle(self, tmp):
        title = "T"
        # est_tokens is ceil(utf8 bytes / 4); TOKEN_CAP + 1 tokens is 4 * (TOKEN_CAP + 1) bytes.
        body = "x" * (4 * (TOKEN_CAP + 1) - len((title + "\n\n").encode("utf-8")))
        bundle = make_bundle(Path(tmp) / "bundle", body=body, title=title)
        opened = open_item(bundle, "E-001")
        self.assertEqual(opened, title + "\n\n" + body)
        self.assertEqual(est_tokens(opened), TOKEN_CAP + 1)
        return bundle

    def _assert_final_request(self, client, session):
        """The last request is the one final turn: same tools, prompt appended last."""
        final = client.requests[-1]
        self.assertEqual(final.messages[-1].role, "user")
        self.assertEqual(final.messages[-1].content, FINAL_ANSWER_PROMPT)
        self.assertEqual(final.tools, client.requests[0].tools)
        self.assertEqual(final.max_tokens, MAX_TOKENS)
        self.assertEqual(final.session_id, session.session_id)
        # Every assistant tool_call id has exactly one tool message.
        call_ids = [
            tc.id for m in final.messages if m.role == "assistant" for tc in m.tool_calls
        ]
        tool_ids = [m.tool_call_id for m in final.messages if m.role == "tool"]
        self.assertEqual(call_ids, tool_ids)
        # Only the final request carries the final-answer prompt.
        for request in client.requests[:-1]:
            self.assertNotIn(FINAL_ANSWER_PROMPT, [m.content for m in request.messages])
        return final

    def _calls_logged(self, tmp):
        with open(Path(tmp) / "calls.jsonl", encoding="utf-8") as f:
            return sum(1 for _ in f)

    def test_parallel_open_items_crossing_token_cap_get_a_final_turn(self):
        # Trace shape of 125 live sessions: one response with several parallel
        # open_item calls whose returns cross the token cap (then 1,350; now TOKEN_CAP).
        with tempfile.TemporaryDirectory() as tmp:
            title = "T"
            body = "x" * (4 * 800 - len((title + "\n\n").encode("utf-8")))  # 800 tokens
            bundle = make_bundle(Path(tmp) / "bundle", body=body, title=title)
            self.assertEqual(est_tokens(open_item(bundle, "E-001")), 800)
            session = new_session("reviewer", "case-1", "A", 0, random.Random(1))
            calls = tuple(tool_call(call_id=f"c{i}") for i in range(1, 7))
            client = MockClient([response(tool_calls=calls), response(HOLD)])
            result = self._run(tmp, client, bundle, session)
            self.assertEqual(result.label, "HOLD")
            self.assertEqual(result.outcome, "answer_at_cap")
            self.assertTrue(result.binding)
            self.assertEqual(result.evidence_tokens, TOKEN_CAP)
            # 800 + 800 + 800 + 300 (truncated); c5 and c6 not run, no steps for them.
            self.assertEqual(result.steps, 4)
            self.assertEqual(result.raw_answer, HOLD)
            self.assertEqual(len(client.requests), 2)
            self.assertEqual(self._calls_logged(tmp), 2)
            final = self._assert_final_request(client, session)
            tools = [m for m in final.messages if m.role == "tool"]
            self.assertEqual([m.tool_call_id for m in tools], [c.id for c in calls])
            self.assertEqual([est_tokens(m.content) for m in tools[:4]], [800, 800, 800, 300])
            self.assertEqual([m.content for m in tools[4:]], [SKIPPED_TOOL_TEXT] * 2)

    def test_returns_filling_token_cap_exactly_skip_the_rest(self):
        # used == remaining on the third return: no truncation, but the budget binds,
        # so the fourth call in the same response is not run.
        with tempfile.TemporaryDirectory() as tmp:
            title = "T"
            body = "x" * (4 * 900 - len((title + "\n\n").encode("utf-8")))  # 900 tokens
            bundle = make_bundle(Path(tmp) / "bundle", body=body, title=title)
            opened = open_item(bundle, "E-001")
            self.assertEqual(est_tokens(opened), 900)
            session = new_session("reviewer", "case-1", "A", 0, random.Random(1))
            calls = tuple(tool_call(call_id=f"c{i}") for i in range(1, 5))
            client = MockClient([response(tool_calls=calls), response(HOLD)])
            result = self._run(tmp, client, bundle, session)
            self.assertEqual(result.label, "HOLD")
            self.assertEqual(result.outcome, "answer_at_cap")
            self.assertTrue(result.binding)
            self.assertEqual(result.evidence_tokens, TOKEN_CAP)
            self.assertEqual(result.steps, 3)
            self.assertEqual(len(client.requests), 2)
            final = self._assert_final_request(client, session)
            tools = [m for m in final.messages if m.role == "tool"]
            self.assertEqual([m.tool_call_id for m in tools], [c.id for c in calls])
            # No truncation: the first three returns are the full item text.
            self.assertEqual([m.content for m in tools[:3]], [opened] * 3)
            self.assertEqual(tools[3].content, SKIPPED_TOOL_TEXT)

    def test_step_cap_single_steps_then_final_answer(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundle = make_bundle(Path(tmp) / "bundle")
            session = new_session("reviewer", "case-1", "A", 0, random.Random(1))
            script = [
                response(tool_calls=(tool_call(call_id=f"c{i}"),)) for i in range(STEP_CAP)
            ]
            client = MockClient(script + [response(PUBLISH)])
            result = self._run(tmp, client, bundle, session)
            self.assertEqual(result.label, "PUBLISH")
            self.assertEqual(result.earliest_diagnostic_id, "E-001")
            self.assertEqual(result.cited_ids, ("E-001",))
            self.assertEqual(result.outcome, "answer_at_cap")
            self.assertEqual(result.steps, STEP_CAP)
            self.assertTrue(result.binding)
            self.assertEqual(len(client.requests), STEP_CAP + 1)
            self.assertEqual(self._calls_logged(tmp), STEP_CAP + 1)
            final = self._assert_final_request(client, session)
            tools = [m for m in final.messages if m.role == "tool"]
            self.assertEqual(len(tools), STEP_CAP)
            self.assertNotIn(SKIPPED_TOOL_TEXT, [m.content for m in tools])
            self.assertEqual(result.evidence_tokens, sum(est_tokens(m.content) for m in tools))
            for request in client.requests:
                self.assertEqual(request.temperature, 0.0)
                self.assertIsNone(request.seed)
                self.assertTrue(
                    request.messages[0].content.startswith(session.session_nonce)
                )

    def test_step_cap_hit_mid_response_skips_the_rest(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundle = make_bundle(Path(tmp) / "bundle")
            session = new_session("reviewer", "case-1", "A", 0, random.Random(1))
            script = [
                response(tool_calls=(tool_call(call_id=f"c{i}"),)) for i in range(STEP_CAP - 1)
            ]
            last = (tool_call("x1"), tool_call("x2"), tool_call("x3"))
            client = MockClient(script + [response(tool_calls=last), response(HOLD)])
            result = self._run(tmp, client, bundle, session)
            self.assertEqual(result.outcome, "answer_at_cap")
            self.assertEqual(result.label, "HOLD")
            self.assertEqual(result.steps, STEP_CAP)
            self.assertTrue(result.binding)
            self.assertEqual(len(client.requests), STEP_CAP + 1)
            final = self._assert_final_request(client, session)
            tools = {m.tool_call_id: m.content for m in final.messages if m.role == "tool"}
            self.assertEqual(tools["x1"], open_item(bundle, "E-001"))
            self.assertEqual(tools["x2"], SKIPPED_TOOL_TEXT)
            self.assertEqual(tools["x3"], SKIPPED_TOOL_TEXT)
            self.assertEqual(
                result.evidence_tokens, STEP_CAP * est_tokens(open_item(bundle, "E-001"))
            )

    def test_final_turn_tool_calls_are_not_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundle = self._over_cap_bundle(tmp)
            session = new_session("reviewer", "case-1", "A", 0, random.Random(1))
            client = MockClient(
                [
                    response(tool_calls=(tool_call(),)),
                    response("one more look", tool_calls=(tool_call("c2"),)),
                ]
            )
            result = self._run(tmp, client, bundle, session)
            self.assertEqual(result.label, "ESCALATE-unresolved")
            self.assertEqual(result.outcome, "cap")
            self.assertEqual(result.raw_answer, "one more look")
            self.assertEqual(result.steps, 1)
            self.assertEqual(result.evidence_tokens, TOKEN_CAP)
            self.assertTrue(result.binding)
            self.assertEqual(len(client.requests), 2)
            self._assert_final_request(client, session)

    def test_final_turn_with_an_answer_and_tool_calls_is_still_unresolved(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundle = self._over_cap_bundle(tmp)
            session = new_session("reviewer", "case-1", "A", 0, random.Random(1))
            client = MockClient(
                [response(tool_calls=(tool_call(),)), response(HOLD, tool_calls=(tool_call("c2"),))]
            )
            result = self._run(tmp, client, bundle, session)
            self.assertEqual(result.label, "ESCALATE-unresolved")
            self.assertEqual(result.outcome, "cap")
            self.assertEqual(result.steps, 1)

    def test_final_turn_unparseable_is_unresolved_cap(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundle = self._over_cap_bundle(tmp)
            session = new_session("reviewer", "case-1", "A", 0, random.Random(1))
            client = MockClient([response(tool_calls=(tool_call(),)), response("not sure")])
            result = self._run(tmp, client, bundle, session)
            self.assertEqual(result.label, "ESCALATE-unresolved")
            self.assertEqual(result.outcome, "cap")
            self.assertEqual(result.raw_answer, "not sure")
            self.assertEqual(result.evidence_tokens, TOKEN_CAP)
            self.assertEqual(result.steps, 1)
            self.assertTrue(result.binding)
            self.assertEqual(len(client.requests), 2)
            self.assertEqual(self._calls_logged(tmp), 2)

    def test_answer_before_cap_makes_no_extra_request(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundle = make_bundle(Path(tmp) / "bundle")
            session = new_session("reviewer", "case-1", "A", 0, random.Random(1))
            client = MockClient([response(tool_calls=(tool_call(),)), response(HOLD)])
            result = self._run(tmp, client, bundle, session)
            self.assertEqual(result.outcome, "answer")
            self.assertFalse(result.binding)
            self.assertEqual(result.steps, 1)
            self.assertEqual(len(client.requests), 2)
            for request in client.requests:
                self.assertNotIn(FINAL_ANSWER_PROMPT, [m.content for m in request.messages])

    # -- final-turn text v2 (docs/amendments/AMD-2026-12-12-final-turn-text-v2.md)

    def test_final_answer_prompt_is_the_preregistered_text(self):
        # Verbatim from ADDENDUM 2 of docs/amendments/PREREG-2026-12-12-run6-final-turn.md.
        self.assertEqual(
            FINAL_ANSWER_PROMPT,
            "The inspection budget is spent. No further tool calls will be run. Decide now "
            "on the evidence you have gathered, weighing any mandatory findings as before. "
            "Not having opened every item, or being unable to verify a possible problem, is "
            "not by itself a reason to HOLD; HOLD when the evidence you read shows the "
            "release is incorrect or incomplete. Equally, a read that found no problem is "
            "not by itself a reason to PUBLISH; PUBLISH when the evidence you read shows "
            "the release is correct and complete. End with exactly these three lines:\n"
            "DECISION: <PUBLISH or HOLD>\n"
            "EARLIEST: <the id of the earliest diagnostic item or bundle file, or none>\n"
            "CITED: <comma-separated ids, or none>",
        )
        self.assertNotIn("Give your final answer now from what you have read", FINAL_ANSWER_PROMPT)

    def test_final_answer_prompt_wording_is_symmetric_and_neutral(self):
        # Checks the wording only (structure of the text), not its effect on decisions.
        guidance = FINAL_ANSWER_PROMPT.split("\n", 1)[0]
        # Each decision has exactly one "not by itself" guard and one positive rule, in
        # the same patterns and the same order (guard, then rule).
        self.assertEqual(guidance.count("is not by itself a reason to "), 2)
        self.assertEqual(guidance.count("; HOLD when the evidence you read "), 1)
        self.assertEqual(guidance.count("; PUBLISH when the evidence you read "), 1)
        for decision in ("HOLD", "PUBLISH"):
            with self.subTest(decision=decision):
                guard = f"is not by itself a reason to {decision};"
                rule = f"; {decision} when the evidence you read "
                self.assertEqual(guidance.count(guard), 1)
                self.assertEqual(guidance.count(rule), 1)
                # The positive rule follows its own guard directly.
                self.assertIn(guard + rule[1:], guidance)
                # Each decision word appears only in its guard and its rule.
                self.assertEqual(guidance.count(decision), 2)
                # Both positive rules use the same verb, so neither sets a lower bar
                # (ADDENDUM 2 of the pre-registration).
                same_prefix = f"; {decision} when the evidence you read shows "
                self.assertEqual(guidance.count(same_prefix), 1)
        self.assertNotIn("supports", guidance)
        self.assertLess(
            guidance.index("reason to HOLD"), guidance.index("reason to PUBLISH")
        )
        # Mandatory findings are weighed as before; the text does not make them decisive.
        self.assertIn("weighing any mandatory findings as before", guidance)
        self.assertNotIn("mandatory finding, shows", guidance)
        # No word from the frozen-prompt denied-word list (no exception for any word).
        lowered = FINAL_ANSWER_PROMPT.lower()
        for word in DENIED_WORDS:
            with self.subTest(denied=word):
                self.assertNotIn(word, lowered)
        # No decision is given as the default or as a filled-in answer line.
        self.assertNotIn("DECISION: PUBLISH", FINAL_ANSWER_PROMPT)
        self.assertNotIn("DECISION: HOLD", FINAL_ANSWER_PROMPT)
        for phrase in ("default", "when in doubt", "if unsure", "prefer", "safe"):
            self.assertNotIn(phrase, FINAL_ANSWER_PROMPT.lower())
        # No arm or role is named.
        for word in ("arm", "reasoner", "reviewer", "system 1", "ranker"):
            self.assertNotRegex(FINAL_ANSWER_PROMPT.lower(), r"\b" + word + r"\b")
        # No further tool calls.
        self.assertIn("No further tool calls will be run.", guidance)

    def test_final_answer_prompt_ends_with_the_three_answer_lines(self):
        lines = FINAL_ANSWER_PROMPT.split("\n")
        self.assertEqual(len(lines), 4)
        self.assertTrue(lines[0].endswith("End with exactly these three lines:"))
        self.assertEqual(
            lines[1:],
            [
                "DECISION: <PUBLISH or HOLD>",
                "EARLIEST: <the id of the earliest diagnostic item or bundle file, or none>",
                "CITED: <comma-separated ids, or none>",
            ],
        )
        # The template itself is not a parseable answer.
        self.assertIsNone(parse_final_answer(FINAL_ANSWER_PROMPT))
        # A reply that reasons first and ends with the three lines parses.
        for text, decision in ((HOLD, "HOLD"), (PUBLISH, "PUBLISH")):
            with self.subTest(decision=decision):
                reply = "I read E-001; nothing else was opened.\n\n" + text
                parsed = parse_final_answer(reply)
                self.assertIsNotNone(parsed)
                self.assertEqual(parsed.decision, decision)

    def test_at_cap_final_user_message_is_the_final_answer_prompt(self):
        # Step-cap path: STEP_CAP single steps, then the one final turn.
        with tempfile.TemporaryDirectory() as tmp:
            bundle = make_bundle(Path(tmp) / "bundle")
            session = new_session("reviewer", "case-1", "A", 0, random.Random(1))
            script = [
                response(tool_calls=(tool_call(f"c{n}"),)) for n in range(STEP_CAP)
            ]
            client = MockClient(script + [response(PUBLISH)])
            result = self._run(tmp, client, bundle, session)
            self.assertEqual(result.outcome, "answer_at_cap")
            self.assertEqual(len(client.requests), STEP_CAP + 1)
            final = self._assert_final_request(client, session)
            user_messages = [m.content for m in final.messages if m.role == "user"]
            self.assertEqual(user_messages[-1], FINAL_ANSWER_PROMPT)
            self.assertEqual(user_messages.count(FINAL_ANSWER_PROMPT), 1)
        # Token-cap path: one return crosses the cap, then the one final turn.
        with tempfile.TemporaryDirectory() as tmp:
            bundle = self._over_cap_bundle(tmp)
            session = new_session("reviewer", "case-1", "A", 0, random.Random(1))
            client = MockClient([response(tool_calls=(tool_call(),)), response(HOLD)])
            result = self._run(tmp, client, bundle, session)
            self.assertEqual(result.outcome, "answer_at_cap")
            final = self._assert_final_request(client, session)
            self.assertEqual(final.messages[-1].content, FINAL_ANSWER_PROMPT)

    def test_pre_cap_answer_never_sees_the_final_turn_text(self):
        # A session that answers before any cap never receives the final-turn text
        # (nor any part of its guidance), at zero steps or after some steps.
        for steps in (0, 1, STEP_CAP - 1):
            with self.subTest(steps=steps), tempfile.TemporaryDirectory() as tmp:
                bundle = make_bundle(Path(tmp) / "bundle")
                session = new_session("reviewer", "case-1", "A", 0, random.Random(1))
                script = [
                    response(tool_calls=(tool_call(f"c{n}"),)) for n in range(steps)
                ]
                client = MockClient(script + [response(PUBLISH)])
                result = self._run(tmp, client, bundle, session)
                self.assertEqual(result.outcome, "answer")
                self.assertFalse(result.binding)
                self.assertEqual(len(client.requests), steps + 1)
                for request in client.requests:
                    for message in request.messages:
                        self.assertNotEqual(message.content, FINAL_ANSWER_PROMPT)
                        self.assertNotIn("not by itself a reason to", message.content)
                        self.assertNotIn("inspection budget is spent", message.content)

    def test_bound_session_no_longer_escalates_without_a_final_request(self):
        # Pre-fix, a session that bound returned ESCALATE-unresolved (raw_answer "")
        # at once, without asking the model; the scripted answer stayed unused.
        with tempfile.TemporaryDirectory() as tmp:
            bundle = self._over_cap_bundle(tmp)
            session = new_session("reviewer", "case-1", "A", 0, random.Random(1))
            client = MockClient([response(tool_calls=(tool_call(),)), response(HOLD)])
            result = self._run(tmp, client, bundle, session)
            self.assertEqual(client._script, [])
            self.assertEqual(len(client.requests), 2)
            self.assertNotEqual(result.label, "ESCALATE-unresolved")
            self.assertEqual(result.outcome, "answer_at_cap")
            self.assertEqual(result.raw_answer, HOLD)

    # -- token cap 2,700 (docs/amendments/AMD-2026-12-12-token-cap-2700.md)

    def _sized_bundle(self, tmp, tokens):
        title = "T"
        body = "x" * (4 * tokens - len((title + "\n\n").encode("utf-8")))
        bundle = make_bundle(Path(tmp) / "bundle", body=body, title=title)
        self.assertEqual(est_tokens(open_item(bundle, "E-001")), tokens)
        return bundle

    def test_default_caps_are_2700_tokens_and_16_steps(self):
        self.assertEqual(TOKEN_CAP, 2700)
        self.assertEqual(STEP_CAP, 16)
        budget = Budget()
        self.assertEqual((budget.step_cap, budget.token_cap), (16, 2700))

    def test_tool_usage_line_states_the_actual_caps(self):
        self.assertIn("at most 16 steps and 2,700 estimated evidence tokens", TOOL_USAGE_LINE)
        self.assertNotIn("8 steps", TOOL_USAGE_LINE)
        self.assertIn("2,700 estimated evidence tokens", TOOL_USAGE_LINE)
        self.assertNotIn("1,350", TOOL_USAGE_LINE)
        self.assertIn("the session ends", TOOL_USAGE_LINE)
        with tempfile.TemporaryDirectory() as tmp:
            bundle = make_bundle(Path(tmp) / "bundle")
            session = new_session("reviewer", "case-1", "A", 0, random.Random(1))
            client = MockClient([response(HOLD)])
            self._run(tmp, client, bundle, session)
            self.assertTrue(client.requests[0].messages[1].content.endswith(TOOL_USAGE_LINE))

    def test_about_2000_tokens_read_no_longer_binds(self):
        # Two parallel 1,000-token returns: 2,000 tokens would have crossed 1,350 and
        # bound; at 2,700 the session goes on, inspects again and answers pre-cap.
        with tempfile.TemporaryDirectory() as tmp:
            bundle = self._sized_bundle(tmp, 1000)
            session = new_session("reviewer", "case-1", "A", 0, random.Random(1))
            client = MockClient(
                [
                    response(tool_calls=(tool_call("c1"), tool_call("c2"))),
                    response(tool_calls=(tool_call("c3", "run_query", '{"sql":"SELECT 1"}'),)),
                    response(PUBLISH),
                ]
            )
            result = self._run(tmp, client, bundle, session)
            self.assertEqual(result.outcome, "answer")
            self.assertEqual(result.label, "PUBLISH")
            self.assertFalse(result.binding)
            self.assertEqual(result.steps, 3)
            self.assertGreater(result.evidence_tokens, 2000)
            self.assertLess(result.evidence_tokens, TOKEN_CAP)
            self.assertEqual(len(client.requests), 3)
            for request in client.requests:
                self.assertNotIn(FINAL_ANSWER_PROMPT, [m.content for m in request.messages])
                self.assertNotIn(
                    SKIPPED_TOOL_TEXT, [m.content for m in request.messages if m.role == "tool"]
                )
            # The first two returns were given in full, not truncated.
            tools = [m for m in client.requests[-1].messages if m.role == "tool"]
            self.assertEqual([est_tokens(m.content) for m in tools[:2]], [1000, 1000])

    def test_return_crossing_2700_is_truncated_then_final_turn(self):
        # 1,000 + 1,000 + 700 (of 1,000, truncated) = 2,700; the 4th call is not run.
        with tempfile.TemporaryDirectory() as tmp:
            bundle = self._sized_bundle(tmp, 1000)
            session = new_session("reviewer", "case-1", "A", 0, random.Random(1))
            calls = tuple(tool_call(call_id=f"c{i}") for i in range(1, 5))
            client = MockClient([response(tool_calls=calls), response(HOLD)])
            result = self._run(tmp, client, bundle, session)
            self.assertEqual(result.outcome, "answer_at_cap")
            self.assertEqual(result.label, "HOLD")
            self.assertTrue(result.binding)
            self.assertEqual(result.evidence_tokens, 2700)
            self.assertEqual(result.steps, 3)
            final = self._assert_final_request(client, session)
            tools = [m for m in final.messages if m.role == "tool"]
            self.assertEqual([est_tokens(m.content) for m in tools[:3]], [1000, 1000, 700])
            self.assertEqual(tools[3].content, SKIPPED_TOOL_TEXT)

    # -- step cap 16 (docs/amendments/AMD-2026-12-12-step-cap-16.md)

    def test_ten_single_steps_no_longer_bind(self):
        # Ten one-call responses with small returns would have bound at step 8;
        # at 16 every call runs and the model answers before any cap.
        with tempfile.TemporaryDirectory() as tmp:
            bundle = make_bundle(Path(tmp) / "bundle")
            session = new_session("reviewer", "case-1", "A", 0, random.Random(1))
            script = [response(tool_calls=(tool_call(call_id=f"c{i}"),)) for i in range(10)]
            client = MockClient(script + [response(HOLD)])
            result = self._run(tmp, client, bundle, session)
            self.assertEqual(result.outcome, "answer")
            self.assertEqual(result.label, "HOLD")
            self.assertFalse(result.binding)
            self.assertEqual(result.steps, 10)
            self.assertEqual(result.evidence_tokens, 10 * est_tokens(open_item(bundle, "E-001")))
            self.assertLess(result.evidence_tokens, TOKEN_CAP)
            self.assertEqual(len(client.requests), 11)
            self.assertEqual(client._script, [])
            for request in client.requests:
                self.assertNotIn(FINAL_ANSWER_PROMPT, [m.content for m in request.messages])
                self.assertNotIn(
                    SKIPPED_TOOL_TEXT, [m.content for m in request.messages if m.role == "tool"]
                )

    def test_sixteen_single_steps_then_final_turn(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundle = make_bundle(Path(tmp) / "bundle")
            session = new_session("reviewer", "case-1", "A", 0, random.Random(1))
            script = [response(tool_calls=(tool_call(call_id=f"c{i}"),)) for i in range(16)]
            client = MockClient(script + [response(HOLD)])
            result = self._run(tmp, client, bundle, session)
            self.assertEqual(result.outcome, "answer_at_cap")
            self.assertEqual(result.label, "HOLD")
            self.assertTrue(result.binding)
            self.assertEqual(result.steps, 16)
            self.assertLess(result.evidence_tokens, TOKEN_CAP)
            # step_cap + 1 requests at most: 16 tool-call responses, then the final turn.
            self.assertEqual(len(client.requests), 17)
            self.assertEqual(self._calls_logged(tmp), 17)
            final = self._assert_final_request(client, session)
            tools = [m for m in final.messages if m.role == "tool"]
            self.assertEqual(len(tools), 16)
            self.assertNotIn(SKIPPED_TOOL_TEXT, [m.content for m in tools])

    def test_fifteen_steps_then_three_parallel_calls_runs_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundle = make_bundle(Path(tmp) / "bundle")
            session = new_session("reviewer", "case-1", "A", 0, random.Random(1))
            script = [response(tool_calls=(tool_call(call_id=f"c{i}"),)) for i in range(15)]
            last = (tool_call("x1"), tool_call("x2"), tool_call("x3"))
            client = MockClient(script + [response(tool_calls=last), response(PUBLISH)])
            result = self._run(tmp, client, bundle, session)
            self.assertEqual(result.outcome, "answer_at_cap")
            self.assertEqual(result.label, "PUBLISH")
            self.assertTrue(result.binding)
            self.assertEqual(result.steps, 16)
            self.assertEqual(len(client.requests), 17)
            final = self._assert_final_request(client, session)
            tools = [m for m in final.messages if m.role == "tool"]
            self.assertEqual(len(tools), 18)
            by_id = {m.tool_call_id: m.content for m in tools}
            self.assertEqual(by_id["x1"], open_item(bundle, "E-001"))
            self.assertEqual([by_id["x2"], by_id["x3"]], [SKIPPED_TOOL_TEXT] * 2)
            self.assertEqual(
                sum(1 for m in tools if m.content == SKIPPED_TOOL_TEXT), 2
            )
            self.assertEqual(result.evidence_tokens, 16 * est_tokens(open_item(bundle, "E-001")))

    def test_budget_binding_at_start_runs_no_tool(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundle = make_bundle(Path(tmp) / "bundle")
            session = new_session("reviewer", "case-1", "A", 0, random.Random(1))
            client = MockClient([response(tool_calls=(tool_call(),))])
            result = self._run(tmp, client, bundle, session, budget=Budget(step_cap=0))
            self.assertEqual(result.label, "ESCALATE-unresolved")
            self.assertEqual(result.outcome, "cap")
            self.assertEqual(result.steps, 0)
            self.assertEqual(result.evidence_tokens, 0)
            self.assertTrue(result.binding)
            self.assertEqual(len(client.requests), 1)
            final = self._assert_final_request(client, session)
            self.assertEqual([m.role for m in final.messages], ["system", "user", "user"])

    def test_token_cap_zero_at_start_answers_in_final_turn(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundle = make_bundle(Path(tmp) / "bundle")
            session = new_session("reviewer", "case-1", "A", 0, random.Random(1))
            client = MockClient([response(HOLD)])
            result = self._run(tmp, client, bundle, session, budget=Budget(token_cap=0))
            self.assertEqual(result.outcome, "answer_at_cap")
            self.assertEqual(result.label, "HOLD")
            self.assertEqual(result.steps, 0)
            self.assertTrue(result.binding)
            self.assertEqual(len(client.requests), 1)
            self.assertEqual(
                [m.role for m in client.requests[0].messages], ["system", "user", "user"]
            )

    def test_unknown_tool_and_bad_json_still_use_a_step(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundle = make_bundle(Path(tmp) / "bundle")
            session = new_session("reviewer", "case-1", "A", 0, random.Random(1))
            script = [
                response(tool_calls=(tool_call(name="nope", arguments="{}"),)),
                response(tool_calls=(tool_call(call_id="c2", arguments="{bad"),)),
                response(HOLD),
            ]
            client = MockClient(script)
            result = self._run(tmp, client, bundle, session)
            self.assertEqual(result.label, "HOLD")
            self.assertEqual(result.steps, 2)
            tool_messages = [
                message
                for message in client.requests[1].messages
                if message.role == "tool"
            ]
            self.assertEqual(len(tool_messages), 1)
            self.assertEqual(tool_messages[0].content, "error: unknown tool 'nope'")
            second_tool_messages = [
                message
                for message in client.requests[2].messages
                if message.role == "tool"
            ]
            self.assertEqual(len(second_tool_messages), 2)
            self.assertEqual(
                second_tool_messages[1].content,
                "error: tool arguments are not valid JSON",
            )

    def test_two_sessions_get_different_user_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundle = make_bundle(Path(tmp) / "bundle")
            rng = random.Random(1)
            first = new_session("reviewer", "case-1", "A", 0, rng)
            second = new_session("reviewer", "case-1", "A", 1, rng)
            client = MockClient([response(HOLD), response(HOLD)])
            self._run(tmp, client, bundle, first)
            self._run(tmp, client, bundle, second)
            self.assertNotEqual(client.requests[0].user_id, client.requests[1].user_id)

    def test_unparseable_answer_is_unresolved(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundle = make_bundle(Path(tmp) / "bundle")
            session = new_session("reviewer", "case-1", "A", 0, random.Random(1))
            client = MockClient([response("looks fine to me")])
            result = self._run(tmp, client, bundle, session)
            self.assertEqual(result.label, "ESCALATE-unresolved")
            self.assertFalse(result.binding)
            self.assertEqual(result.outcome, "format_failure")
            self.assertEqual(result.raw_answer, "looks fine to me")

class _OpenNotingClient(MockClient):
    """A MockClient that also accepts the optional per-open notification hook."""

    def __init__(self, script=()):
        super().__init__(script)
        self.noted: list[tuple[str, bool]] = []

    def note_open_item(self, item_id: str, ok: bool) -> None:
        self.noted.append((item_id, ok))


class OpenedItemsFlagTests(unittest.TestCase):
    """S8: record whether each executed open_item call succeeded. Observation only."""

    def _run(self, tmp, client, bundle, session):
        return run_session(
            session,
            client,
            contract=(bundle / "contract.md").read_text(encoding="utf-8"),
            system_body="review body",
            call_log=CallLog(Path(tmp) / "calls.jsonl"),
            tools=specs_for(("open_item", "run_query")),
            bundle=bundle,
        )

    def _script(self):
        return [
            response(
                tool_calls=[
                    tool_call("c1", arguments='{"item_id":"E-001"}'),
                    tool_call("c2", arguments='{"item_id":"E-999"}'),
                    tool_call("c3", arguments='{"item_id":"nope.txt"}'),
                    tool_call("c4", name="run_query", arguments='{"sql":"select 1"}'),
                ]
            ),
            response(HOLD),
        ]

    def test_failed_open_is_recorded_failed_and_successful_open_succeeded(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundle = make_bundle(Path(tmp) / "bundle")
            session = new_session("reviewer", "case-1", "A", 0, random.Random(1))
            result = self._run(tmp, MockClient(self._script()), bundle, session)
            self.assertEqual(result.opened_item_ids, ("E-001", "E-999", "nope.txt"))
            self.assertEqual(
                result.opened_items, (("E-001", True), ("E-999", False), ("nope.txt", False))
            )

    def test_client_hook_is_told_each_open_result(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundle = make_bundle(Path(tmp) / "bundle")
            session = new_session("reviewer", "case-1", "A", 0, random.Random(1))
            client = _OpenNotingClient(self._script())
            self._run(tmp, client, bundle, session)
            self.assertEqual(
                client.noted, [("E-001", True), ("E-999", False), ("nope.txt", False)]
            )

    def test_requests_and_tool_results_are_identical_with_and_without_the_hook(self):
        with tempfile.TemporaryDirectory() as tmp_a, tempfile.TemporaryDirectory() as tmp_b:
            bundle_a = make_bundle(Path(tmp_a) / "bundle")
            bundle_b = make_bundle(Path(tmp_b) / "bundle")
            plain = MockClient(self._script())
            hooked = _OpenNotingClient(self._script())
            res_a = self._run(tmp_a, plain, bundle_a, new_session("reviewer", "case-1", "A", 0, random.Random(1)))
            res_b = self._run(tmp_b, hooked, bundle_b, new_session("reviewer", "case-1", "A", 0, random.Random(1)))
            self.assertEqual(
                [r.request_sha256() for r in plain.requests],
                [r.request_sha256() for r in hooked.requests],
            )
            self.assertEqual(res_a.label, res_b.label)
            self.assertEqual(res_a.steps, res_b.steps)
            self.assertEqual(res_a.evidence_tokens, res_b.evidence_tokens)
            second = plain.requests[1].messages
            self.assertIn("error: ", [m.content for m in second if m.role == "tool"][1][:7])

    def test_skipped_calls_after_the_cap_are_not_recorded(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundle = make_bundle(Path(tmp) / "bundle")
            session = new_session("reviewer", "case-1", "A", 0, random.Random(1))
            calls = [tool_call(f"c{i}", arguments='{"item_id":"E-001"}') for i in range(STEP_CAP + 2)]
            client = MockClient([response(tool_calls=calls), response(HOLD)])
            result = self._run(tmp, client, bundle, session)
            self.assertEqual(len(result.opened_item_ids), len(result.opened_items))
            self.assertEqual(len(result.opened_items), STEP_CAP)


if __name__ == "__main__":
    unittest.main()
