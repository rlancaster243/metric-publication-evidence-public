"""System 1: paraphrase consensus, critical detection, small tournament (brief 4.6).

Five Gemini decision calls score every item; each paraphrase gives an order by
score then id; consensus is a Borda count with ties broken by id ascending. A
case is critical iff the paraphrase orders disagree about which items fall
inside the cumulative token cutoff. Only critical cases get pairwise choice
calls, capped at TOURNAMENT_CAP.

PROVISIONAL: Borda aggregation, the cutoff rule (an item is inside while the
running estimate of its title plus body stays at or below budget_tokens), the
adjacent-pair order around the cutoff, and the cap of 20.
"""

from __future__ import annotations

import hashlib
import json
import math
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from pilot.arms import load_prompt
from pilot.canonical import canonical_bytes
from pilot.generator.distractors import est_tokens
from pilot.models import gemini_decision
from pilot.models.base import SessionContext

TOURNAMENT_CAP = 20
BUDGET_TOKENS = 1350
RANKER_ROLE = "ranker"
SYSTEM1_PARAPHRASE_FILES = tuple(
    f"system1_paraphrase_{number}.txt" for number in range(1, 6)
)
SYSTEM1_TOURNAMENT_FILE = "system1_tournament.txt"


def default_paraphrases() -> tuple[str, ...]:
    """The five System 1 paraphrase prompts, loaded from the prompt files."""
    return tuple(load_prompt(name) for name in SYSTEM1_PARAPHRASE_FILES)


def load_tournament_prompt() -> str:
    """The tournament prompt, loaded from the prompt file."""
    return load_prompt(SYSTEM1_TOURNAMENT_FILE)


def read_contract(bundle: str | Path) -> str:
    """Read the frozen contract text from a bundle directory (same file as reviewer)."""
    return (Path(bundle) / "contract.md").read_text(encoding="utf-8")


def _resolve_contract(contract: str | None, bundle: str | Path | None) -> str:
    if contract is not None and bundle is not None:
        raise ValueError("pass either contract or bundle, not both")
    if bundle is not None:
        text = read_contract(bundle)
    elif contract is not None:
        if not isinstance(contract, str):
            raise TypeError("contract must be a str")
        text = contract
    else:
        raise ValueError(
            "System1.rank requires contract text or a bundle containing contract.md"
        )
    if not text.strip():
        raise ValueError("contract text must not be empty")
    return text


class System1Error(ValueError):
    """A ranker failure. Callers must record it; there is no default order."""


@dataclass(frozen=True)
class RankResult:
    order: tuple[str, ...]
    per_item_scores: dict[str, int]
    critical: bool
    calls: tuple[dict, ...]


def _field(item, name: str):
    if isinstance(item, Mapping):
        return item.get(name)
    return getattr(item, name, None)


def _item_text(item) -> str:
    title = _field(item, "title") or ""
    body = _field(item, "body") or ""
    return f"{title}\n\n{body}"


def _score(value) -> float:
    """A numeric score; anything else is a ranker failure, never a silent 0.0."""
    if isinstance(value, bool):
        raise System1Error(f"unparseable score: {value!r}")
    if isinstance(value, (int, float)):
        number = float(value)
        if not math.isfinite(number):
            raise System1Error(f"unparseable score: {value!r}")
        return number
    if isinstance(value, str):
        try:
            number = float(value.strip())
        except ValueError:
            raise System1Error(f"unparseable score: {value!r}") from None
        if not math.isfinite(number):
            raise System1Error(f"unparseable score: {value!r}")
        return number
    if isinstance(value, Mapping):
        for key in ("score", "value"):
            if key in value:
                return _score(value[key])
    raise System1Error(f"unparseable score: {value!r}")


def _answers(text: str | None) -> Mapping:
    if not isinstance(text, str):
        raise System1Error("decision response has no text")
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise System1Error("decision response is not JSON") from exc
    if not isinstance(data, dict) or not isinstance(data.get("answers"), dict):
        raise System1Error("decision response has no answers object")
    return data["answers"]


def _choice(value, first: str, second: str) -> str:
    if value in (first, second):
        return value
    if isinstance(value, Mapping):
        for key in ("choice", "id", "answer"):
            if key in value:
                return _choice(value[key], first, second)
    if isinstance(value, bool):
        raise System1Error(f"unparseable choice: {value!r}")
    if isinstance(value, int) and value in (0, 1):
        return second if value == 1 else first
    if isinstance(value, str):
        if value in ("0", "first"):
            return first
        if value in ("1", "second"):
            return second
    raise System1Error(f"unparseable choice: {value!r}")


def _adjacent_pairs(cutoff: int, count: int) -> list[tuple[int, int]]:
    """Adjacent index pairs, starting at the cutoff and moving outward."""
    if count < 2:
        return []
    start = min(max(cutoff - 1, 0), count - 2)
    pairs: list[tuple[int, int]] = []
    seen: set[int] = set()
    for delta in range(count):
        for index in (start - delta, start + delta):
            if 0 <= index <= count - 2 and index not in seen:
                seen.add(index)
                pairs.append((index, index + 1))
    return pairs


class System1:
    def __init__(
        self,
        client,
        paraphrases: Sequence[str] | None = None,
        cap: int = TOURNAMENT_CAP,
        budget_tokens: int = BUDGET_TOKENS,
        *,
        call_log,
        session_factory: Callable[[], SessionContext] | None = None,
    ):
        self.client = client
        if paraphrases is None:
            paraphrases = default_paraphrases()
        self.paraphrases = tuple(paraphrases)
        if len(self.paraphrases) != 5:
            raise ValueError("System1 needs exactly 5 paraphrases")
        if call_log is None:
            raise ValueError("System1 needs a CallLog")
        if cap < 0 or budget_tokens < 0:
            raise ValueError("cap and budget_tokens must be non-negative")
        self.cap = cap
        self.budget_tokens = budget_tokens
        self.call_log = call_log
        self.tournament_prompt = load_tournament_prompt()
        self.session_factory = session_factory
        self._call_number = 0
        self._calls: list[dict] = []

    def _uuid4(self, bundle_id: str, label: str) -> str:
        # One sha256 per identifier label: a sha256 digest is only 64 hex
        # characters, so it cannot supply three disjoint 32-hex slices.
        digest = hashlib.sha256(
            canonical_bytes([bundle_id, self._call_number, RANKER_ROLE, label])
        ).hexdigest()
        return str(uuid.UUID(int=int(digest[:32], 16), version=4))

    def _session(self, bundle_id: str) -> SessionContext:
        if self.session_factory is not None:
            return self.session_factory()
        self._call_number += 1
        nonce = self._uuid4(bundle_id, "nonce")
        session_id = "s-" + self._uuid4(bundle_id, "session")
        user_id = "u-" + self._uuid4(bundle_id, "user")
        return SessionContext(
            session_id=session_id,
            session_nonce=nonce,
            user_id=user_id,
            role=RANKER_ROLE,
            case_id=bundle_id,
        )

    def _complete(self, session: SessionContext, request):
        response = self.client.complete(request)
        self.call_log.write(session, request, response, None)
        return response

    def _register_questions(self, questions: Mapping, request) -> None:
        register = getattr(self.client, "register_questions", None)
        if not callable(register):
            return
        registered = register(questions)
        if registered != request.response_format:
            raise System1Error(
                "client registered questions under a different response_format"
            )

    def _score_questions(self, items: Sequence, paraphrase: str) -> dict:
        return {
            str(_field(item, "id")): {
                "type": "score",
                "instructions": paraphrase,
                "criteria": [
                    "0 means the item does not bear on the release",
                    "100 means the item is decisive",
                    "use only the item text",
                ],
            }
            for item in items
        }

    def _choice_questions(self, first: str, second: str) -> dict:
        return {
            "choice": {
                "type": "choice",
                "instructions": self.tournament_prompt,
                "criteria": [first, second],
            }
        }

    def _score_input(self, bundle_id: str, items: Sequence, contract: str) -> str:
        lines = [f"Bundle {bundle_id}", "", contract.rstrip("\n"), ""]
        for item in items:
            lines.append(
                f"{_field(item, 'id')} [{_field(item, 'kind')}] {_field(item, 'title')}"
            )
            lines.append(str(_field(item, 'body')))
            lines.append("")
        return "\n".join(lines)

    def _pairwise_input(
        self, bundle_id: str, first_item, second_item, contract: str
    ) -> str:
        first = str(_field(first_item, "id"))
        second = str(_field(second_item, "id"))
        contract_body = contract.rstrip("\n")
        return (
            f"Bundle {bundle_id}\n\n"
            f"{contract_body}\n\n"
            f"A: {first} [{_field(first_item, 'kind')}] {_item_text(first_item)}\n\n"
            f"B: {second} [{_field(second_item, 'kind')}] {_item_text(second_item)}\n"
        )

    def _parse_scores(self, text: str | None, ids: Sequence[str]) -> dict[str, float]:
        answers = _answers(text)
        missing = [item_id for item_id in ids if item_id not in answers]
        if missing:
            raise System1Error(f"decision response has no score for: {', '.join(missing)}")
        return {item_id: _score(answers[item_id]) for item_id in ids}

    def _cutoff_set(self, order: Sequence[str], token_by_id: Mapping[str, int]) -> frozenset[str]:
        chosen: list[str] = []
        total = 0
        for item_id in order:
            cost = token_by_id[item_id]
            if total + cost <= self.budget_tokens:
                total += cost
                chosen.append(item_id)
            else:
                break
        return frozenset(chosen)

    def _cutoff_index(self, order: Sequence[str], token_by_id: Mapping[str, int]) -> int:
        total = 0
        index = 0
        for item_id in order:
            cost = token_by_id[item_id]
            if total + cost <= self.budget_tokens:
                total += cost
                index += 1
            else:
                break
        return index

    def rank(
        self,
        bundle_id: str,
        items: Sequence,
        contract: str | None = None,
        *,
        bundle: str | Path | None = None,
    ) -> RankResult:
        """Rank items against the frozen contract. Raises System1Error on any ranker
        failure; callers must record that failure, as there is no default order to
        fall back on."""
        self._calls = []
        contract_text = _resolve_contract(contract, bundle)
        items = list(items)
        ids = [str(_field(item, "id")) for item in items]
        if len(set(ids)) != len(ids):
            raise System1Error("item ids must be unique")
        if not items:
            return RankResult((), {}, False, ())
        token_by_id = {
            str(_field(item, "id")): est_tokens(_item_text(item)) for item in items
        }

        orders: list[tuple[str, ...]] = []
        for index, paraphrase in enumerate(self.paraphrases):
            questions = self._score_questions(items, paraphrase)
            session = self._session(bundle_id)
            request = gemini_decision.build_request(
                self._score_input(bundle_id, items, contract_text),
                questions,
                user_id=session.user_id,
                role=RANKER_ROLE,
                session_id=session.session_id,
            )
            self._register_questions(questions, request)
            response = self._complete(session, request)
            scores = self._parse_scores(response.text, ids)
            orders.append(tuple(sorted(ids, key=lambda item_id: (-scores[item_id], item_id))))
            self._calls.append(
                {
                    "kind": "score",
                    "paraphrase": index + 1,
                    "request_sha256": request.request_sha256(),
                    "response_sha256": response.raw_sha256,
                }
            )

        totals = {item_id: 0 for item_id in ids}
        for order in orders:
            for rank, item_id in enumerate(order):
                totals[item_id] += len(ids) - 1 - rank
        consensus = tuple(sorted(ids, key=lambda item_id: (-totals[item_id], item_id)))

        cutoff_sets = {self._cutoff_set(order, token_by_id) for order in orders}
        critical = len(cutoff_sets) > 1

        order = list(consensus)
        if critical and len(order) >= 2:
            cutoff = self._cutoff_index(consensus, token_by_id)
            for index, following in _adjacent_pairs(cutoff, len(order)):
                if len([c for c in self._calls if c.get("kind") == "choice"]) >= self.cap:
                    break
                first = order[index]
                second = order[following]
                questions = self._choice_questions(first, second)
                input_text = self._pairwise_input(
                    bundle_id,
                    items[ids.index(first)],
                    items[ids.index(second)],
                    contract_text,
                )
                session = self._session(bundle_id)
                request = gemini_decision.build_request(
                    input_text,
                    questions,
                    user_id=session.user_id,
                    role=RANKER_ROLE,
                    session_id=session.session_id,
                )
                self._register_questions(questions, request)
                response = self._complete(session, request)
                chosen = _choice(_answers(response.text).get("choice"), first, second)
                self._calls.append(
                    {
                        "kind": "choice",
                        "first": first,
                        "second": second,
                        "chosen": chosen,
                        "request_sha256": request.request_sha256(),
                    }
                )
                if chosen == second:
                    order[index], order[following] = order[following], order[index]

        return RankResult(
            order=tuple(order),
            per_item_scores=dict(totals),
            critical=critical,
            calls=tuple(self._calls),
        )
