"""Spend guard and price table (plan v3.3 §e :328-335; brief MPE-V32-L3 §4.4).

Money is integer micro-dollars internally, so no float drift. Rules:
- combined threshold = min(abort_usd, deepseek_balance_usd + gemini_cap_usd);
- DeepSeek-only spend stays <= deepseek_balance_usd (the balance binds first);
- Gemini spend stays <= gemini_cap_usd;
- `spent` starts at external_spend_usd (dsh review spend, card t702s2798), and the
  DeepSeek share of it, deepseek_external_spend_usd, seeds the DeepSeek-only
  counter, so the balance check and the settle abort both see external spend;
- deepseek_balance_usd is the DeepSeek balance at the snapshot the budget file
  records; spend counted in deepseek_external_spend_usd is drawn from it;
- a session starts only if spent + reserved + max_session_cost <= threshold;
- once a reservation is refused the guard stays aborted (unfinished cells are
  marked incomplete; no trimmed Q, plan §e :330).
"""

from __future__ import annotations

import copy
import json
import threading
from decimal import ROUND_CEILING, ROUND_HALF_EVEN, Decimal
from pathlib import Path
from typing import Any, Mapping

from pilot.canonical import sha256_hex
from pilot.models.base import BudgetExceeded, Usage

PRICES_PATH = Path(__file__).resolve().parent / "prices.json"
MICRO = 1_000_000
_PER_M = Decimal(1_000_000)
LEDGER_FIELDS = ("event", "token", "usd", "spent", "reserved")

# Which provider each priced model belongs to.
DEEPSEEK_PROVIDERS = ("deepseek",)
GEMINI_PROVIDERS = ("gemini-decision",)


def _refuse_constant(const: str) -> Any:
    raise ValueError(f"non-finite JSON constant refused: {const}")


def to_micro(usd: float | int | str | Decimal) -> int:
    """USD to integer micro-dollars via the decimal string, half-even to the micro."""
    if isinstance(usd, bool):
        raise TypeError("money must be a number")
    d = Decimal(str(usd))
    if not d.is_finite():
        raise ValueError("money must be finite")
    return int((d * MICRO).quantize(Decimal(1), rounding=ROUND_HALF_EVEN))


def from_micro(micro: int) -> float:
    return micro / MICRO


def load_prices(path: str | Path = PRICES_PATH) -> dict:
    with open(path, "rb") as fh:
        return json.loads(fh.read().decode("utf-8"), parse_constant=_refuse_constant)


def overrides_sha256(overrides: Mapping[str, Any] | None) -> str:
    """Hash of the budget's price overrides; no overrides hashes the empty object."""
    return sha256_hex(dict(overrides) if overrides else {})


def validate_overrides(table: Mapping[str, Any], overrides: Mapping[str, Any] | None) -> None:
    """An override may only fill a null price or raise a price. Lowering is refused."""
    if not overrides:
        return
    if not isinstance(overrides, Mapping):
        raise ValueError("price_overrides must be an object")
    for model, fields in overrides.items():
        entry = table.get(model)
        if not isinstance(entry, Mapping):
            raise ValueError(f"price override for unknown model {model!r}")
        if not isinstance(fields, Mapping):
            raise ValueError(f"price override for {model!r} must be an object")
        for field, value in fields.items():
            if field not in entry:
                raise ValueError(f"price override for unknown field {model}.{field}")
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"price override {model}.{field} must be a number")
            new = Decimal(str(value))
            if not new.is_finite() or new < 0:
                raise ValueError(f"price override {model}.{field} must be finite and >= 0")
            base = entry[field]
            if base is None and new == 0:
                raise ValueError(f"price override {model}.{field}=0 would fill an UNKNOWN price with a free price")
            if base is not None and new < Decimal(str(base)):
                raise ValueError(
                    f"price override {model}.{field}={value} would lower the pinned price {base}; "
                    "an override may only fill a null price or raise one"
                )


def _price(table: Mapping[str, Any], overrides: Mapping[str, Any] | None, model: str, field: str) -> Decimal:
    if model not in table or not isinstance(table[model], Mapping):
        raise KeyError(f"no price entry for model {model!r}")
    value = table[model].get(field)
    if overrides and isinstance(overrides.get(model), Mapping):
        override = overrides[model].get(field)
        if override is not None:
            value = override  # already validated: fills a null or raises the price
    if value is None:
        raise ValueError(f"price {model}.{field} is UNKNOWN (null) and the budget gives no value")
    return Decimal(str(value))


def cost_micro(model: str, usage: Usage, prices: Mapping[str, Any], overrides: Mapping[str, Any] | None = None) -> int:
    """Cost of one call in micro-dollars, rounded up to the next micro-dollar.

    A term with zero tokens is skipped, so a null (UNKNOWN) price on a field the
    call did not use, such as Gemini output with 0 output tokens, does not raise.
    """
    validate_overrides(prices, overrides)

    def term(tokens: int, field: str) -> Decimal:
        if tokens == 0:
            return Decimal(0)
        return Decimal(tokens) * _price(prices, overrides, model, field)

    if model == "deepseek-flash":
        total = (
            term(usage.cache_miss_input, "cache_miss_input_per_m")
            + term(usage.cache_hit_input, "cache_hit_input_per_m")
            + term(usage.output, "output_per_m")
        )
    elif model == "gemini-decision-1":
        total = term(usage.cache_hit_input + usage.cache_miss_input, "input_per_m") + term(
            usage.output, "output_per_m"
        )
    else:
        raise KeyError(f"no price rule for model {model!r}")
    usd = total / _PER_M
    return int((usd * MICRO).to_integral_value(rounding=ROUND_CEILING))


def cost_usd(model: str, usage: Usage, prices: Mapping[str, Any], overrides: Mapping[str, Any] | None = None) -> float:
    return from_micro(cost_micro(model, usage, prices, overrides))


class SpendGuard:
    """Reservation-based spend guard over a loaded Budget (pilot.live.Budget or any object with its fields)."""

    def __init__(self, budget: Any, ledger_path: str | Path | None = None):
        self.abort_micro = to_micro(budget.abort_usd)
        self.gemini_cap_micro = to_micro(budget.gemini_cap_usd)
        self.balance_micro = to_micro(budget.deepseek_balance_usd)
        self.threshold_micro = min(self.abort_micro, self.balance_micro + self.gemini_cap_micro)
        self.max_session_cost_micro = to_micro(budget.max_session_cost_usd)
        # The budget's price overrides (optional) travel with the guard so pricing and
        # call logging use the same ones. They may only fill a null price or raise one.
        overrides = getattr(budget, "price_overrides", None)
        validate_overrides(load_prices(), overrides)
        self.price_overrides = copy.deepcopy(dict(overrides)) if overrides else None
        self.spent_micro = to_micro(budget.external_spend_usd)
        if self.spent_micro < 0:
            raise ValueError("external_spend_usd must be >= 0")
        deepseek_external_micro = to_micro(budget.deepseek_external_spend_usd)
        if deepseek_external_micro < 0:
            raise ValueError("deepseek_external_spend_usd must be >= 0")
        if deepseek_external_micro > self.spent_micro:
            raise ValueError("deepseek_external_spend_usd cannot exceed external_spend_usd")
        self.reserved_micro = 0
        # The DeepSeek share of external spend seeds the DeepSeek-only counter, so the
        # balance check in reserve_micro() and the overrun check in settle_micro() see it.
        self.deepseek_spent_micro = deepseek_external_micro
        self.deepseek_reserved_micro = 0
        self.gemini_spent_micro = 0
        self.gemini_reserved_micro = 0
        self.aborted = False
        self.ledger_path = Path(ledger_path) if ledger_path is not None else None
        self._reservations: dict[str, tuple[str, int]] = {}
        self._counter = 0
        self._lock = threading.Lock()

    @property
    def overrides_sha256(self) -> str:
        return overrides_sha256(self.price_overrides)

    # -- public USD views -------------------------------------------------
    @property
    def threshold_usd(self) -> float:
        return from_micro(self.threshold_micro)

    @property
    def spent_usd(self) -> float:
        return from_micro(self.spent_micro)

    @property
    def reserved_usd(self) -> float:
        return from_micro(self.reserved_micro)

    # -- ledger -------------------------------------------------------------
    def _log(self, event: str, token: str | None, micro: int) -> None:
        if self.ledger_path is None:
            return
        line = {
            "event": event,
            "token": token,
            "usd": from_micro(micro),
            "spent": from_micro(self.spent_micro),
            "reserved": from_micro(self.reserved_micro),
        }
        with open(self.ledger_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(line, sort_keys=True, separators=(",", ":")) + "\n")

    # -- reservations -------------------------------------------------------
    def _refuse(self, micro: int, reason: str) -> None:
        self.aborted = True
        self._log("refuse", None, micro)
        raise BudgetExceeded(reason)

    def reserve_micro(self, micro: int, provider: str = "deepseek") -> str:
        if micro < 0:
            raise ValueError("reservation must be >= 0")
        with self._lock:
            if self.aborted:
                self._refuse(micro, "spend guard already aborted")
            if self.spent_micro + self.reserved_micro + micro > self.threshold_micro:
                self._refuse(micro, "combined spend would cross the threshold")
            if provider in DEEPSEEK_PROVIDERS:
                if self.deepseek_spent_micro + self.deepseek_reserved_micro + micro > self.balance_micro:
                    self._refuse(micro, "DeepSeek spend would cross the DeepSeek balance")
            elif provider in GEMINI_PROVIDERS:
                if self.gemini_spent_micro + self.gemini_reserved_micro + micro > self.gemini_cap_micro:
                    self._refuse(micro, "Gemini spend would cross the Gemini cap")
            elif provider != "mock":
                raise ValueError(f"unknown provider {provider!r}")
            self._counter += 1
            token = f"r-{self._counter:06d}"
            self._reservations[token] = (provider, micro)
            self.reserved_micro += micro
            if provider in DEEPSEEK_PROVIDERS:
                self.deepseek_reserved_micro += micro
            elif provider in GEMINI_PROVIDERS:
                self.gemini_reserved_micro += micro
            self._log("reserve", token, micro)
            return token

    def reserve(self, max_session_cost: float, provider: str = "deepseek") -> str:
        return self.reserve_micro(to_micro(max_session_cost), provider)

    def check_in_flight(self, token: str, charged_micro: int) -> None:
        """Mid-session spend stop (PIPE-4), called before each further model call of a session.

        Any further call costs more than zero, so the session stops (BudgetExceeded,
        guard aborted) when its accumulated charges have reached its reservation, when
        the guard is already aborted, or when spent + other reservations + these charges
        have reached a limit (combined threshold, DeepSeek balance, Gemini cap). The
        caller still settles the reservation with the charges it already made.
        """
        if charged_micro < 0:
            raise ValueError("charged cost must be >= 0")
        with self._lock:
            if token not in self._reservations:
                raise KeyError(f"unknown or already settled reservation {token!r}")
            provider, micro = self._reservations[token]
            if self.aborted:
                self._refuse(0, "spend guard already aborted")
            if charged_micro >= micro:
                self._refuse(0, "session charges reached the session reservation")
            if self.spent_micro + self.reserved_micro - micro + charged_micro >= self.threshold_micro:
                self._refuse(0, "combined spend would cross the threshold")
            if provider in DEEPSEEK_PROVIDERS:
                if self.deepseek_spent_micro + self.deepseek_reserved_micro - micro + charged_micro >= self.balance_micro:
                    self._refuse(0, "DeepSeek spend would cross the DeepSeek balance")
            elif provider in GEMINI_PROVIDERS:
                if self.gemini_spent_micro + self.gemini_reserved_micro - micro + charged_micro >= self.gemini_cap_micro:
                    self._refuse(0, "Gemini spend would cross the Gemini cap")

    def settle_micro(self, token: str, actual_micro: int) -> None:
        if actual_micro < 0:
            raise ValueError("actual cost must be >= 0")
        with self._lock:
            if token not in self._reservations:
                raise KeyError(f"unknown or already settled reservation {token!r}")
            provider, micro = self._reservations.pop(token)
            self.reserved_micro -= micro
            self.spent_micro += actual_micro
            if provider in DEEPSEEK_PROVIDERS:
                self.deepseek_reserved_micro -= micro
                self.deepseek_spent_micro += actual_micro
            elif provider in GEMINI_PROVIDERS:
                self.gemini_reserved_micro -= micro
                self.gemini_spent_micro += actual_micro
            # An overrun past any limit aborts further sessions.
            if (
                self.spent_micro > self.threshold_micro
                or self.deepseek_spent_micro > self.balance_micro
                or self.gemini_spent_micro > self.gemini_cap_micro
            ):
                self.aborted = True
            self._log("settle", token, actual_micro)

    def settle(self, token: str, actual_cost: float) -> None:
        self.settle_micro(token, to_micro(actual_cost))
