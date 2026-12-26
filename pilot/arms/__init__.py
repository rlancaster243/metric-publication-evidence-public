"""Arm prompt loading (brief 4.7). Every prompt file is a draft frozen at v3.0."""

from __future__ import annotations

from pathlib import Path

PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"
DRAFT_LINE = "DRAFT (frozen and hashed at v3.0)"

ARM_PROMPT_FILES = {
    "A": "arm_A.txt",
    "B": "arm_B.txt",
    "B+": "arm_Bplus.txt",
    "C": "arm_C.txt",
    "C-shuf": "arm_Cshuf.txt",
    "D": "arm_D.txt",
    "I": "arm_I.txt",
}

REVIEWER_COMMON_FILE = "reviewer_common.txt"
REVIEWER_COMMON_FIX_FILE = "reviewer_common_fix.txt"
# Run 11 factorial (PREREG-2026-12-18-run11): rule-only changes only the decision
# rule line of baseline; budget-only changes only the budget line of baseline.
REVIEWER_COMMON_RULE_FILE = "reviewer_common_rule.txt"
REVIEWER_COMMON_BUDGET_FILE = "reviewer_common_budget.txt"
PROMPT_CONDITIONS = ("baseline", "fix", "rule-only", "budget-only")
RUN11_PROMPT_CONDITIONS = ("rule-only", "budget-only")
REVIEWER_COMMON_FILES = {
    "baseline": REVIEWER_COMMON_FILE,
    "fix": REVIEWER_COMMON_FIX_FILE,
    "rule-only": REVIEWER_COMMON_RULE_FILE,
    "budget-only": REVIEWER_COMMON_BUDGET_FILE,
}


def load_prompt(filename: str) -> str:
    path = PROMPTS_DIR / filename
    text = path.read_text(encoding="utf-8")
    first = text.split("\n", 1)[0]
    if first != DRAFT_LINE:
        raise ValueError(f"prompt {filename} does not start with the draft line")
    return text


def load_reviewer_common(condition: str = "baseline") -> str:
    if condition not in PROMPT_CONDITIONS:
        raise ValueError(
            "prompt condition must be 'baseline', 'fix', 'rule-only' or 'budget-only', "
            f"not {condition!r}"
        )
    filename = REVIEWER_COMMON_FILES[condition]
    try:
        return load_prompt(filename)
    except FileNotFoundError:
        raise FileNotFoundError(
            f"prompt condition {condition!r} needs {filename} "
            "(created by run S1; not present on this branch)"
        ) from None


def prompt_text(arm_name: str) -> str:
    try:
        filename = ARM_PROMPT_FILES[arm_name]
    except KeyError:
        raise ValueError(f"unknown arm name: {arm_name!r}") from None
    return load_prompt(filename)
