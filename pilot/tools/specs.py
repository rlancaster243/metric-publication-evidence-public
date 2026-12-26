"""ToolSpec definitions and the evidence budget (brief 4.5).

PROVISIONAL: STEP_CAP 16 and TOKEN_CAP 2700, the same for every arm and role.
STEP_CAP was 8 (protocol step 5) until
docs/amendments/AMD-2026-12-12-step-cap-16.md. TOKEN_CAP was 1350 (= the generator's AGENT_BUDGET_TOKENS)
until docs/amendments/AMD-2026-12-12-token-cap-2700.md; it is now its own
constant, and AGENT_BUDGET_TOKENS stays 1350 so distractor volume and bundles do
not change. A tool return that would cross the token cap is cut at
4 * remaining UTF-8 bytes on a character boundary and padded with ASCII spaces
so its estimate is exactly the remaining tokens; the budget then binds with the
total at exactly TOKEN_CAP.
"""

from __future__ import annotations

import json

from pilot.generator.distractors import est_tokens
from pilot.models.base import ToolSpec

# Reviewer inspection-step cap (one tool call = one step). Raised 8 -> 16 for every
# arm and role: docs/amendments/AMD-2026-12-12-step-cap-16.md.
STEP_CAP = 16
# Reviewer evidence-token cap, decoupled from the generator's AGENT_BUDGET_TOKENS
# (1350, which sizes distractor volume). Raised 1350 -> 2700 for every arm and role:
# docs/amendments/AMD-2026-12-12-token-cap-2700.md.
TOKEN_CAP = 2700
MAX_TOKENS = 2048

OPEN_ITEM = ToolSpec(
    "open_item",
    "Open one item from a case bundle and return its text. item_id is an evidence id such as "
    "E-001, or a bundle file name such as result.json. Each call counts as one inspection step.",
    json.dumps(
        {
            "type": "object",
            "properties": {"item_id": {"type": "string"}},
            "required": ["item_id"],
            "additionalProperties": False,
        },
        sort_keys=True,
    ),
)

RUN_QUERY = ToolSpec(
    "run_query",
    "Run one read-only SQL query over the bundle tables users, activations and events, and "
    "return every row and column. The query must be a single SELECT or WITH statement. Each "
    "call counts as one inspection step.",
    json.dumps(
        {
            "type": "object",
            "properties": {"sql": {"type": "string"}},
            "required": ["sql"],
            "additionalProperties": False,
        },
        sort_keys=True,
    ),
)

TOOL_SPECS = (OPEN_ITEM, RUN_QUERY)
TOOLS_BY_NAME = {spec.name: spec for spec in TOOL_SPECS}


class BudgetExceeded(RuntimeError):
    pass


class Budget:
    """One session's step and evidence-token budget."""

    def __init__(self, step_cap: int = STEP_CAP, token_cap: int = TOKEN_CAP):
        if step_cap < 0 or token_cap < 0:
            raise ValueError("budget caps must be non-negative")
        self.step_cap = step_cap
        self.token_cap = token_cap
        self.steps = 0
        self.tokens = 0

    @property
    def binding(self) -> bool:
        return self.steps >= self.step_cap or self.tokens >= self.token_cap

    def remaining_tokens(self) -> int:
        return max(0, self.token_cap - self.tokens)

    def record_step(self) -> None:
        # The budget binds on either cap: once the token cap is reached the
        # session is over, so no further step may be charged (brief 4.5).
        if self.binding:
            raise BudgetExceeded("budget already exhausted")
        self.steps += 1

    def record_text(self, text: str) -> tuple[str, bool]:
        """Charge a tool return; returns (text, exhausted)."""
        used = est_tokens(text)
        remaining = self.remaining_tokens()
        if used <= remaining:
            self.tokens += used
            return text, self.tokens >= self.token_cap
        max_bytes = 4 * remaining
        raw = text.encode("utf-8")
        cut = raw[:max_bytes].decode("utf-8", errors="ignore")
        have = len(cut.encode("utf-8"))
        if have < max_bytes:
            cut = cut + " " * (max_bytes - have)
        self.tokens = self.token_cap
        return cut, True


def specs_for(names) -> tuple[ToolSpec, ...]:
    out = []
    for name in names:
        if name not in TOOLS_BY_NAME:
            raise ValueError(f"unknown tool name: {name!r}")
        out.append(TOOLS_BY_NAME[name])
    return tuple(out)
