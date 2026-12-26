"""Split core-vs-optional evidence budget for Run 13 (AMD-2026-12-22).

Core bundle verification calls (`open_item` on plain bundle files and `run_query`)
are charged to the core verification pool and never consume the optional evidence
(`E-nnn`) token cap. Optional `E-nnn` item calls are charged to the optional pool
(`OPTIONAL_TOKEN_CAP = 1350`, synced with `System1(..., budget_tokens=1350)`).

When only one pool exhausts, further calls to that pool return a clear skipped
message without consuming steps or tokens, while calls to the other pool remain
allowed until either both pools exhaust, `TOTAL_STEP_CAP` is reached, or the
reviewer emits a final answer.
"""

from __future__ import annotations

from dataclasses import dataclass

from pilot.generator.distractors import est_tokens
from pilot.run13 import (
    CORE_STEP_CAP,
    CORE_TOKEN_CAP,
    OPTIONAL_STEP_CAP,
    OPTIONAL_TOKEN_CAP,
    TOTAL_STEP_CAP,
)
from pilot.tools.open_item import EVIDENCE_ID


class SplitBudgetExceeded(RuntimeError):
    """Raised if a caller attempts to record a step against an already-exhausted pool."""


def classify_tool_pool(tool_name: str, item_id: str | None = None) -> str:
    """Return 'optional' for E-nnn evidence items, 'core' for bundle files and SQL queries."""
    if tool_name == "open_item" and isinstance(item_id, str) and EVIDENCE_ID.match(item_id):
        return "optional"
    return "core"


def _truncate_to_tokens(text: str, remaining_tokens: int) -> str:
    """Truncate text on a UTF-8 character boundary to exactly `remaining_tokens` (ceil(bytes/4))."""
    if remaining_tokens <= 0:
        return ""
    max_bytes = 4 * remaining_tokens
    raw = text.encode("utf-8")
    cut = raw[:max_bytes].decode("utf-8", errors="ignore")
    have = len(cut.encode("utf-8"))
    if have < max_bytes:
        cut = cut + " " * (max_bytes - have)
    return cut


@dataclass
class SplitBudget:
    """Dual-pool inspection budget separating core verification from optional evidence."""

    optional_step_cap: int = OPTIONAL_STEP_CAP
    optional_token_cap: int = OPTIONAL_TOKEN_CAP
    core_step_cap: int = CORE_STEP_CAP
    core_token_cap: int = CORE_TOKEN_CAP
    total_step_cap: int = TOTAL_STEP_CAP

    optional_steps: int = 0
    optional_tokens: int = 0
    core_steps: int = 0
    core_tokens: int = 0

    def __post_init__(self) -> None:
        for name in (
            "optional_step_cap",
            "optional_token_cap",
            "core_step_cap",
            "core_token_cap",
            "total_step_cap",
        ):
            val = getattr(self, name)
            if isinstance(val, bool) or not isinstance(val, int) or val < 0:
                raise ValueError(f"{name} must be a non-negative integer, got {val!r}")

    @property
    def total_steps(self) -> int:
        return self.core_steps + self.optional_steps

    @property
    def total_tokens(self) -> int:
        return self.core_tokens + self.optional_tokens

    @property
    def total_binding(self) -> bool:
        return self.total_steps >= self.total_step_cap

    @property
    def optional_binding(self) -> bool:
        return (
            self.total_binding
            or self.optional_steps >= self.optional_step_cap
            or self.optional_tokens >= self.optional_token_cap
        )

    @property
    def core_binding(self) -> bool:
        return (
            self.total_binding
            or self.core_steps >= self.core_step_cap
            or self.core_tokens >= self.core_token_cap
        )

    @property
    def fully_exhausted(self) -> bool:
        return self.total_binding or (self.optional_binding and self.core_binding)

    @property
    def binding(self) -> bool:
        """True when either pool or the overall step cap bound during the session."""
        return self.optional_binding or self.core_binding

    def pool_binding(self, pool: str) -> bool:
        if pool == "optional":
            return self.optional_binding
        if pool == "core":
            return self.core_binding
        raise ValueError(f"unknown budget pool: {pool!r}")

    def remaining_tokens(self, pool: str) -> int:
        if pool == "optional":
            return max(0, self.optional_token_cap - self.optional_tokens)
        if pool == "core":
            return max(0, self.core_token_cap - self.core_tokens)
        raise ValueError(f"unknown budget pool: {pool!r}")

    def record_step(self, pool: str) -> None:
        if self.pool_binding(pool):
            raise SplitBudgetExceeded(f"{pool} budget pool already exhausted")
        if pool == "optional":
            self.optional_steps += 1
        elif pool == "core":
            self.core_steps += 1
        else:
            raise ValueError(f"unknown budget pool: {pool!r}")

    def record_text(self, pool: str, text: str) -> tuple[str, bool]:
        """Charge a tool return to `pool`; returns (possibly_truncated_text, pool_exhausted)."""
        used = est_tokens(text)
        remaining = self.remaining_tokens(pool)
        if used <= remaining:
            if pool == "optional":
                self.optional_tokens += used
                return text, self.optional_binding
            if pool == "core":
                self.core_tokens += used
                return text, self.core_binding
            raise ValueError(f"unknown budget pool: {pool!r}")

        clipped = _truncate_to_tokens(text, remaining)
        if pool == "optional":
            self.optional_tokens = self.optional_token_cap
            return clipped, True
        if pool == "core":
            self.core_tokens = self.core_token_cap
            return clipped, True
        raise ValueError(f"unknown budget pool: {pool!r}")
