"""Pre-registered decision rules and bounds (plan v3.3 section c). PROVISIONAL
until the v3.0 freeze. Standard library only; no network."""
from __future__ import annotations

import importlib.util
from pathlib import Path

_POWER_CHECK = Path(__file__).resolve().parent.parent / "docs" / "power_check.py"
_power_check_module = None


def _check_counts(*counts: int) -> None:
    for count in counts:
        if isinstance(count, bool) or not isinstance(count, int) or count < 0:
            raise ValueError(f"count must be a non-negative int, got {count!r}")


def sign_one_sided(n_for: int, n_against: int, k: int = 6) -> float | None:
    """The k-vs-0 sign rule: fires iff n_for >= k and n_against == 0.

    Returns the one-sided p-value 0.5**k when it fires, otherwise None.
    """
    _check_counts(n_for, n_against)
    if k < 1:
        raise ValueError("k must be at least 1")
    if n_for >= k and n_against == 0:
        return 0.5**k
    return None


def fwer(k: int = 6) -> float:
    """Family-wise error rate of the two one-sided sign tests: 2 * 0.5**k."""
    if k < 1:
        raise ValueError("k must be at least 1")
    return 2 * 0.5**k


def h8(i_discordant_for_i: int, i_discordant_for_a: int, k: int = 6) -> str:
    """H8 outcome on the pooled defective templates: I versus A.

    "supported" if the I-favouring k-vs-0 rule fires, "challenged" if the
    A-favouring one fires, else "cannot tell".
    """
    if sign_one_sided(i_discordant_for_i, i_discordant_for_a, k) is not None:
        return "supported"
    if sign_one_sided(i_discordant_for_a, i_discordant_for_i, k) is not None:
        return "challenged"
    return "cannot tell"


def g_sup(i_false_holds: int, a_false_holds: int) -> bool:
    """True iff the G-sup guard triggers: I has at least 3 clean false holds
    of 29, or more than A's clean false holds plus 1."""
    _check_counts(i_false_holds, a_false_holds)
    return i_false_holds >= 3 or i_false_holds > a_false_holds + 1


def g_chal(i_false_holds: int, a_false_holds: int) -> bool:
    """True iff the G-chal guard triggers: I has at least 3 clean false holds
    while A has at most 2."""
    _check_counts(i_false_holds, a_false_holds)
    return i_false_holds >= 3 and a_false_holds <= 2


def qualifiers(label: str, i_false_holds: int, a_false_holds: int) -> tuple[str, ...]:
    """Qualifiers the clean-hold guards add to an H8 label.

    The guards only qualify. They never change the label and never turn
    "cannot tell" into "supported".
    """
    found: list[str] = []
    if label == "supported" and g_sup(i_false_holds, a_false_holds):
        found.append("supported, clean-hold guard failed")
    if g_chal(i_false_holds, a_false_holds):
        found.append("challenged (clean dimension)")
    return tuple(found)


def _power_check():
    global _power_check_module
    if _power_check_module is None:
        spec = importlib.util.spec_from_file_location("power_check", _POWER_CHECK)
        if spec is None or spec.loader is None:
            raise ImportError(f"cannot load {_POWER_CHECK}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _power_check_module = module
    return _power_check_module


def cp_upper(k: int, n: int, alpha: float = 0.05) -> float:
    """Clopper-Pearson one-sided upper bound, taken from docs/power_check.py."""
    _check_counts(k, n)
    if n < 1 or k > n:
        raise ValueError("need 0 <= k <= n and n >= 1")
    return _power_check().cp_upper(k, n, alpha)
