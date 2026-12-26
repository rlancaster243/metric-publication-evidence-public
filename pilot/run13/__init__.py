"""MPE Run 13 hypothesis-aligned full-ladder harness (Protocol v2 H1-H7 + Plan v3.3 H8).

Preserves frozen Run 10-12 modules and prompts untouched while implementing the four
structural alignment fixes documented in docs/amendments/AMD-2026-12-22-hypothesis-alignment.md:
1. Explicit PASS and FAIL pre-run check receipts in B, B+, C, C-shuf, D, and I.
2. Static canonical bundle file catalog in the first user message and tool spec for all arms.
3. Split budget: core bundle verification files/queries do not consume the optional
   evidence (E-nnn) token cap, and System 1's budget_tokens is synced to OPTIONAL_TOKEN_CAP.
4. Full-ladder execution (A, B, B+, C, C-shuf, D, I) with automated H1-H7 and H8 scoring.
"""

from __future__ import annotations

RUN13_VERSION = "run13-v1"
RUN13_DRAFT_LINE = "DRAFT (frozen and hashed at run13-v1)"

RUN13_ARMS: tuple[str, ...] = ("A", "B", "B+", "C", "C-shuf", "D", "I")
RUN13_EXPLORATORY_ARMS: frozenset[str] = frozenset({"C-shuf", "D"})

# Optional evidence rationing budget (E-nnn items) — synced with System 1 cutoff
# and the generator's 1,350-token distractor sizing (~3x full-read ratio for H4).
OPTIONAL_STEP_CAP = 16
OPTIONAL_TOKEN_CAP = 1350

# Core bundle verification budget (plain bundle files + run_query) — exempt from
# the optional distractor token cap, with a fail-closed upper bound against runaway queries.
CORE_STEP_CAP = 16
CORE_TOKEN_CAP = 8000

# Overall fail-closed session step cap across both pools combined.
TOTAL_STEP_CAP = 24

# Default hard caps for Run 13 (overridden by ceiling.json, never exceeded).
SPEND_CAP_USD = 50.00
WALL_CLOCK_CAP_S = 14400  # 4 hours
