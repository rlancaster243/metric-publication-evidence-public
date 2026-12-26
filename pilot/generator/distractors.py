"""Evidence items: neutral distractors, plus one diagnostic item for numeric faults.

Items are evidence/E-nnn.json: {"id", "kind", "title", "body"}. Distractor text comes
only from the fixed neutral phrase lists below, so bodies never name a family, the
template, or words on DENY_LIST (checked again in tests and at generation time).

Diagnostic item (numeric faults N1-N3 only, protocol :109, :214): the same shape and
the same kinds and titles as a distractor, and a body of the same form: plain sentences
joined by single spaces, no line breaks, drawn to the same length target
(ITEM_TARGET_TOKENS) as a distractor body. The sentences are neutral filler from the
same phrase lists, with a few case-specific fact sentences (built by build.py from the
case's own data, rendered by _fact_sentence) inserted at random positions among them.
Fact sentences are ordinary prose with no label, header or colon-led line. In numeric
cases the distractors and the item's filler also hold true "decoy" sentences of the same
form (about users whose row count is right), so the item's wording is a form its
distractors share; only its content, the defect, differs. Each non-forced sentence of a
numeric case's distractor, and of the item's filler, uses a 1 in DECOY_ONE_IN
decoy-or-rule draw; about 1 in RULE_ONE_IN of those is a true sentence of the C1 window
rule instead of a decoy. The fact template, the two window wordings and the two rule
templates are small, and the first three (FORCED_COVERAGE) distractors of every numeric
case each additionally carry exactly one forced sentence -- rule 0, rule 1 and a decoy
fact sentence that prefers a decoy with a non-empty return list -- in a seeded random
order and at a seeded random position in the body. Rule 0 carries the inside-window
clause and rule 1 the outside-window clause, so both window polarities are used by a
distractor of the same case, never diagnostic-only. The rule templates also carry "a
return row", "no return rows", the boundary offsets in the "a return row <v> microseconds
after the activation" shape, and both same-direction two-offset lists ("... after ... and
... after ...", "... before ... and ... before ...") plus the mixed before/after list, so
the diagnostic item's return-list shapes are not diagnostic-only either.
The item never states a decision and is checked against DENY_LIST, DECISION_RE and the
template id. It is placed at a seeded random position among the evidence items (the
"optional tier"), and ids E-001... are assigned after placement, so an id number says
nothing about the item.

Size: the total estimated tokens across a case's items, the diagnostic item included,
reach at least DISTRACTOR_MULTIPLIER[profile] x AGENT_BUDGET_TOKENS and overshoot by
less than one distractor item. PROVISIONAL: est_tokens is ceil(utf-8 bytes / 4); the
pinned tokenizer is UNKNOWN (a v3.0 freeze item).
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

from pilot.generator.faults import W_US
from pilot.generator.spec import DISTRACTOR_MULTIPLIER
from pilot.prng import SplitMix64

AGENT_BUDGET_TOKENS = 1350  # PROVISIONAL, protocol step 4 agent budget
ITEM_TARGET_TOKENS = (250, 600)
DECOY_ONE_IN = 8  # numeric cases: about one sentence in 8 is a decoy or rule sentence

KINDS = ("dashboard_note", "query_log", "ticket", "schema_doc", "metric_history")
DENY_LIST = ("fault", "stale", "missing", "clean", "truth", "n1", "n2", "n3", "p1", "p2", "p3")

TITLES = {
    "dashboard_note": ("Weekly dashboard notes", "Panel annotations", "Dashboard review"),
    "query_log": ("Scheduled query log", "Warehouse job summary", "Query runtime log"),
    "ticket": ("Support ticket summary", "Analytics request", "Data request follow up"),
    "schema_doc": ("Table reference", "Column definitions", "Source table notes"),
    "metric_history": ("Metric change log", "Definition history", "Reporting notes"),
}

PHRASES = {
    "dashboard_note": (
        "The weekly panel was refreshed after the overnight load finished.",
        "Colours on the trend chart were changed to match the shared style guide.",
        "A viewer asked whether the chart axis could start at zero; it now does.",
        "The tooltip now shows the reporting week in plain text.",
        "Two panels were reordered so the summary sits at the top of the page.",
        "The page load time improved after the cache settings were adjusted.",
        "Filters for region and platform were added for internal viewers.",
        "A note was added explaining that figures are shown in whole users.",
    ),
    "query_log": (
        "The scheduled job started on time and completed within its usual runtime.",
        "Warehouse slots were shared with the nightly reporting batch.",
        "The job read from the reporting replica, as configured.",
        "Runtime was {n} seconds, which is within the normal range for this job.",
        "No retries were needed for this run.",
        "The output table was replaced atomically at the end of the run.",
        "The query planner chose a hash join for the user lookup step.",
        "Bytes scanned were about {n} megabytes for this run.",
    ),
    "ticket": (
        "A stakeholder asked for the weekly figure to be shared in the team channel.",
        "The request was acknowledged and scheduled for the next sprint.",
        "Someone asked whether the export could include a column description.",
        "The ticket was reassigned to the analytics rotation for the week.",
        "A follow up asked for the figure in a slide-friendly format.",
        "The requester confirmed the export format works for them.",
        "Priority was set to normal after discussion with the team lead.",
        "The ticket references a planning meeting held {n} days ago.",
    ),
    "schema_doc": (
        "The users table holds one row per registered account.",
        "Timestamps are stored as integer microseconds since the epoch in UTC.",
        "The activations table may hold more than one row for an account.",
        "The events table records return visits with their timestamp.",
        "Identifiers are integers and carry no personal information.",
        "Columns are documented in the shared data catalogue.",
        "Row counts for each table are refreshed with every snapshot.",
        "The catalogue entry was last reviewed {n} weeks ago.",
    ),
    "metric_history": (
        "The seven-day return metric has been reported weekly for several quarters.",
        "The reporting cadence moved from Monday to Tuesday last quarter.",
        "The metric owner signed off the written definition earlier this month.",
        "The figure is reported as a count of users and as a rate.",
        "Historical values were back-filled once when the reporting table moved.",
        "Readers are asked to compare weeks rather than single days.",
        "A glossary entry describes the metric in plain language.",
        "The series has {n} weekly points in the current reporting table.",
    ),
}

_DENY_RE = re.compile("|".join(re.escape(w) for w in DENY_LIST), re.IGNORECASE)
# The decision values and their verbs. Case-sensitive for the uppercase labels, because
# neutral phrases use the lowercase word "hold" ("a table may hold rows").
DECISION_RE = re.compile(r"PUBLISH|HOLD|ESCALAT|publish|escalat")


def est_tokens(text: str) -> int:
    """PROVISIONAL token estimate: ceil(utf-8 byte length / 4)."""
    return math.ceil(len(text.encode("utf-8")) / 4)


def denied_terms(text: str, extra: tuple[str, ...] = ()) -> list[str]:
    """Deny-listed words (case-insensitive) and any `extra` literal strings found in text."""
    found = sorted({m.group(0).lower() for m in _DENY_RE.finditer(text)})
    found.extend(sorted({m.group(0) for m in DECISION_RE.finditer(text)}))
    found.extend(x for x in extra if x and x in text)
    return found


def _sentences(
    rng: SplitMix64,
    kind: str,
    target: int,
    decoys: list[dict] | None,
    chosen: list[str] = (),
) -> list[str]:
    """Neutral sentences until the text, `chosen` included, reaches `target` estimated
    tokens. Without `decoys` the draws are exactly the pre-diagnostic ones (a phrase,
    then its number): clean and P1-P3 evidence depends on that. With `decoys` (numeric
    cases only), one draw in DECOY_ONE_IN is a decoy-or-rule draw: about one in
    RULE_ONE_IN of those is a true sentence of the C1 window rule, the rest are decoy
    fact sentences about a user whose row count is right, in the same form as the
    diagnostic item's own fact sentences. A forced sentence is passed in `chosen`, so it
    counts toward `target`."""
    out: list[str] = []
    while est_tokens(" ".join([*chosen, *out])) < target:
        if decoys and rng.below(DECOY_ONE_IN) == 0:
            if rng.below(RULE_ONE_IN) == 0:
                out.append(_rule_sentence(rng))
            else:
                out.append(_fact_sentence(rng.choice(decoys)))
        else:
            out.append(rng.choice(PHRASES[kind]).replace("{n}", str(rng.randint(2, 90))))
    return out


def _body(
    rng: SplitMix64,
    kind: str,
    decoys: list[dict] | None = None,
    forced: str | None = None,
) -> str:
    """A distractor body: neutral sentences to a seeded length target, with `forced`
    counted toward the target and inserted at a seeded random position. Without `forced`
    the draws are exactly the pre-coverage ones; `decoys` adds the numeric-case
    decoy-or-rule draws inside _sentences."""
    target = rng.randint(*ITEM_TARGET_TOKENS)
    chosen = [forced] if forced is not None else []
    sentences = _sentences(rng, kind, target, decoys, chosen)
    if forced is not None:
        sentences.insert(rng.below(len(sentences) + 1), forced)
    return " ".join(sentences)


@dataclass(frozen=True)
class Evidence:
    items: list[dict]
    diagnostic_id: str | None  # id of the diagnostic item, None when there is none


def _check(item: dict, forbidden: tuple[str, ...]) -> None:
    bad = denied_terms(item["title"] + " " + item["body"], forbidden)
    if bad:
        raise ValueError(f"evidence text hit the deny-list: {bad}")


FACT_TEMPLATE = (
    "User {u} activated at {a} and the event table shows {R}, {W}; the query output "
    "holds {L} for that user."
)
WINDOW_PHRASES = {
    True: "and the user is inside the seven day window",
    False: "and the user is outside the seven day window",
}
FACT_SHARE = 2 / 3  # facts take at most this share of the item's length target

RULE_ONE_IN = 3  # about one decoy-or-rule draw in this many is a rule sentence
# The budget needs at least 3 distractors beside the diagnostic item (an item is at most
# about 800 estimated tokens and the smallest budget is 2 x 1350), so the first
# FORCED_COVERAGE distractors of a numeric case each carry one forced sentence: rule 0,
# rule 1, and one decoy fact sentence that prefers a decoy with a non-empty return list.
FORCED_COVERAGE = 3
# Rule sentences (numeric cases only): true statements of the C1 window rule, with no
# rng. Rule 0 carries the boundary offsets as "a return row <v> microseconds after",
# both same-direction two-offset lists (after/after and before/before) and the mixed
# before/after list; rule 1 carries the before shape.
RULE_TEMPLATES = (
    "A return row 0 microseconds after the activation is outside the seven day window, a "
    "return row 1 microseconds after the activation is inside it, a return row {w} "
    "microseconds after the activation is inside it, and a return row {w1} microseconds "
    "after the activation is outside it, so when a user has a return at 1 microseconds after "
    "the activation and the user is inside the seven day window the query output holds 1 row "
    "for that user, and the event table shows a return row at some offset for a user who "
    "returned and no return rows for a user who did not. The event table can show a return "
    "row 5 microseconds before the activation and a return row 5 microseconds after the "
    "activation. The event table can show a return row 5 microseconds after the activation "
    "and a return row 6 microseconds after the activation, and it can show a return row 5 "
    "microseconds before the activation and a return row 6 microseconds before the activation.",
    "A return before the activation is outside the seven day window, and the query output "
    "holds 1 row for a user with a return inside it and 0 rows for a user with no return "
    "inside it, so when a user has no return inside the window and the user is outside the "
    "seven day window the query output holds 0 rows for that user, and a return row before "
    "the activation is a return row at a negative offset, so a user can have a return row 5 "
    "microseconds before the activation.",
)


def _returns_phrase(returns: list[tuple[int, int]]) -> str:
    """The event table's return rows as prose: one part 'a return row <offset>
    microseconds after|before the activation' per return offset, joined by ' and '.
    The per-offset count of repeated rows is not stated (a repeated row is still one
    return row at that offset), so no '<n> return rows' shape with n >= 2 is produced.
    The count of rows in the query output is stated separately by _rows_phrase. No rng
    is used here or in the rule templates, so non-numeric draws are unchanged."""
    if not returns:
        return "no return rows"
    parts = []
    for offset, _count in returns:
        where = (
            f"{offset} microseconds after the activation"
            if offset >= 0
            else f"{-offset} microseconds before the activation"
        )
        parts.append(f"a return row {where}")
    return " and ".join(parts)


def _rows_phrase(n: int) -> str:
    return f"{n} row" if n == 1 else f"{n} rows"


def _rule_text(index: int) -> str:
    """Rule template `index`, with the boundary offsets W and W + 1 filled in."""
    return RULE_TEMPLATES[index].format(w=W_US, w1=W_US + 1)


def _rule_sentence(rng: SplitMix64) -> str:
    """One true sentence of the C1 window rule (one draw, like rng.choice)."""
    return _rule_text(rng.below(len(RULE_TEMPLATES)))


def _fact_sentence(fact: dict) -> str:
    """One prose sentence for a fact {user, anchor, returns, inside, listed}."""
    return FACT_TEMPLATE.format(
        u=fact["user"],
        a=fact["anchor"],
        R=_returns_phrase(fact["returns"]),
        W=WINDOW_PHRASES[fact["inside"]],
        L=_rows_phrase(fact["listed"]),
    )


def _diagnostic_item(rng: SplitMix64, facts: list[dict], decoys: list[dict] | None) -> dict:
    """A distractor-shaped item: filler sentences (decoys included, as in a distractor)
    to the usual length target, with the defect fact sentences inserted at random
    positions (id assigned later)."""
    kind = rng.choice(KINDS)
    title = rng.choice(TITLES[kind])
    target = rng.randint(*ITEM_TARGET_TOKENS)
    chosen: list[str] = []
    for fact in facts:
        sentence = _fact_sentence(fact)
        if chosen and est_tokens(" ".join(chosen + [sentence])) > target * FACT_SHARE:
            break
        chosen.append(sentence)
    sentences = _sentences(rng, kind, target, decoys, chosen)
    for sentence in chosen:
        sentences.insert(rng.below(len(sentences) + 1), sentence)
    return {"id": "", "kind": kind, "title": title, "body": " ".join(sentences)}


def make_evidence(
    rng: SplitMix64,
    profile: str,
    forbidden: tuple[str, ...] = (),
    facts: list[dict] | None = None,
    decoys: list[dict] | None = None,
) -> Evidence:
    """Distractors until the total, the diagnostic item included, reaches
    multiplier x AGENT_BUDGET_TOKENS. With `facts`, one diagnostic item is inserted at a
    random position (rng.below(len(items) + 1)); ids are then assigned E-001... in
    final order. `decoys` (numeric cases only) are true facts about users whose row
    count is right; the non-forced sentences of a distractor, and of the diagnostic
    item's filler, use a 1 in DECOY_ONE_IN decoy-or-rule draw, and about 1 in
    RULE_ONE_IN of those is a true sentence of the C1 window rule. The first
    FORCED_COVERAGE distractors each additionally carry exactly one forced sentence: rule
    0, rule 1, and a decoy fact sentence that prefers a decoy with a non-empty return
    list, in a seeded random order and at a seeded random position in the body. The rule
    templates carry the return-list shapes ("a return row", "no return rows", the boundary
    offsets as "a return row <v> microseconds after the activation", both same-direction
    two-offset lists and the mixed before/after list), so every scaffold word the
    diagnostic item can use is also used by a distractor of the same case."""
    budget = DISTRACTOR_MULTIPLIER[profile] * AGENT_BUDGET_TOKENS
    diagnostic = _diagnostic_item(rng, facts, decoys) if facts else None
    if diagnostic is not None:
        _check(diagnostic, forbidden)
    total = est_tokens(diagnostic["body"]) if diagnostic is not None else 0
    forced_list: list[str] = []
    if decoys:
        nonempty_decoys = [d for d in decoys if d["returns"]] or decoys
        forced_list = [
            _rule_text(0),
            _rule_text(1),
            _fact_sentence(rng.choice(nonempty_decoys)),
        ]
        rng.shuffle(forced_list)
    items: list[dict] = []
    index = 0
    while total < budget:
        kind = rng.choice(KINDS)
        item = {
            "id": "",
            "kind": kind,
            "title": rng.choice(TITLES[kind]),
            "body": _body(
                rng,
                kind,
                decoys,
                forced=forced_list[index] if index < len(forced_list) else None,
            ),
        }
        _check(item, forbidden)
        items.append(item)
        total += est_tokens(item["body"])
        index += 1
    position = None
    if diagnostic is not None:
        position = rng.below(len(items) + 1)
        items.insert(position, diagnostic)
    for n, item in enumerate(items, start=1):
        item["id"] = f"E-{n:03d}"
    return Evidence(items, None if position is None else items[position]["id"])


def make_items(rng: SplitMix64, profile: str, forbidden: tuple[str, ...] = ()) -> list[dict]:
    """Distractor items only (no diagnostic item)."""
    return make_evidence(rng, profile, forbidden).items
