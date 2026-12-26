"""Zero-spend default: the live triple switch, budget-file loader and client factory.

Plan v3.3 §e :328-335; brief MPE-V32-L3 §4.3.

A live call needs all three switches: the `--live` argument, `MPE_LIVE=1` in the
environment mapping the caller passes, and a Budget returned by load_budget().
assert_live() raises LiveCallRefused naming every missing switch.

"Signed" budget file (plan gap, PROPOSAL): the sha256 of the budget file is quoted
on Russell's G7 go/no-go card and passed to the live job as an input. This module
only implements the hash check; no secret is involved.

Budget amounts: deepseek_balance_usd is the DeepSeek balance at the snapshot the
file records. external_spend_usd is spend made outside the pilot (dsh review spend,
card t702s2798) and counts toward the combined abort. deepseek_external_spend_usd is
the DeepSeek share of it (REQUIRED, <= external_spend_usd): it is drawn from the
snapshot balance, so the DeepSeek balance check sees it too. price_overrides (optional)
may only fill a null price or raise a price; lowering is refused at load.

Phase 1 contains no live transport and reads no key value. make_client(mode="live")
passes assert_live() first and then still refuses unless the caller injects both a
transport and a key provider (the Phase 2 runner's job, out of scope here).
"""

from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass, field
from pathlib import Path
from collections.abc import Sequence
from typing import Any, Callable, Mapping

from pilot.canonical import sha256_file
from pilot.models.base import LiveCallRefused
from pilot.spend import PRICES_PATH, from_micro, load_prices, to_micro, validate_overrides

ABORT_USD_MAX = 100.0  # card t196s874
GEMINI_CAP_USD_MAX = 20.0
APPROVER = "rlancaster243"
BUDGET_REQUIRED_KEYS = frozenset(
    {
        "budget_version",
        "run_id",
        "abort_usd",
        "gemini_cap_usd",
        "deepseek_balance_usd",
        "external_spend_usd",
        "deepseek_external_spend_usd",
        "max_session_cost_usd",
        "price_table_sha256",
        "approved_by",
        "approved_card",
    }
)
BUDGET_OPTIONAL_KEYS = frozenset({"price_overrides"})
MODES = ("replay", "mock", "live")


class BudgetRefused(LiveCallRefused):
    """The budget file failed a check. A subclass of LiveCallRefused: no budget, no live."""


_LOADER_SEAL = object()


@dataclass(frozen=True)
class Budget:
    budget_version: int
    run_id: str
    abort_usd: float
    gemini_cap_usd: float
    deepseek_balance_usd: float
    external_spend_usd: float
    deepseek_external_spend_usd: float
    max_session_cost_usd: float
    price_table_sha256: str
    approved_by: str
    approved_card: str
    file_sha256: str
    price_overrides: Mapping[str, Any] | None = None
    _seal: Any = field(default=None, repr=False, compare=False)  # set only by load_budget()

    def loaded(self) -> bool:
        return self._seal is _LOADER_SEAL


@dataclass(frozen=True)
class LiveAuthorization:
    run_id: str
    budget_sha256: str


def _refuse_constant(const: str) -> Any:
    raise ValueError(f"non-finite JSON constant refused: {const}")


def _num(data: Mapping[str, Any], key: str) -> float:
    v = data[key]
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(float(v)):
        raise BudgetRefused(f"budget {key} must be a finite number")
    return float(v)


def _str(data: Mapping[str, Any], key: str) -> str:
    v = data[key]
    if not isinstance(v, str) or not v:
        raise BudgetRefused(f"budget {key} must be a non-empty string")
    return v


def load_budget(path: str | Path, expected_sha256: str, prices_path: str | Path = PRICES_PATH) -> Budget:
    """Load and check a budget file. Every failed check raises BudgetRefused."""
    path = Path(path)
    try:
        actual = sha256_file(path)
    except OSError as exc:
        raise BudgetRefused(f"budget file unreadable: {type(exc).__name__}") from None
    if not isinstance(expected_sha256, str) or actual != expected_sha256.lower():
        raise BudgetRefused("budget file sha256 does not match the expected hash")
    try:
        data = json.loads(path.read_bytes().decode("utf-8"), parse_constant=_refuse_constant)
    except (ValueError, UnicodeDecodeError) as exc:
        raise BudgetRefused(f"budget file is not valid JSON: {type(exc).__name__}") from None
    if not isinstance(data, dict):
        raise BudgetRefused("budget file must hold a JSON object")
    keys = set(data)
    missing = BUDGET_REQUIRED_KEYS - keys
    extra = keys - BUDGET_REQUIRED_KEYS - BUDGET_OPTIONAL_KEYS
    if missing:
        raise BudgetRefused(f"budget file missing keys: {sorted(missing)}")
    if extra:
        raise BudgetRefused(f"budget file has unknown keys: {sorted(extra)}")
    if data["budget_version"] != 1 or isinstance(data["budget_version"], bool):
        raise BudgetRefused("budget_version must be 1")
    abort_usd = _num(data, "abort_usd")
    gemini_cap = _num(data, "gemini_cap_usd")
    balance = _num(data, "deepseek_balance_usd")
    external = _num(data, "external_spend_usd")
    deepseek_external = _num(data, "deepseek_external_spend_usd")
    max_session = _num(data, "max_session_cost_usd")
    if abort_usd > ABORT_USD_MAX:
        raise BudgetRefused(f"abort_usd {abort_usd} exceeds the ${ABORT_USD_MAX:.0f} abort (t196s874)")
    if gemini_cap > GEMINI_CAP_USD_MAX:
        raise BudgetRefused(f"gemini_cap_usd {gemini_cap} exceeds the ${GEMINI_CAP_USD_MAX:.0f} cap")
    if abort_usd <= 0 or gemini_cap < 0 or balance < 0 or external < 0 or deepseek_external < 0 or max_session <= 0:
        raise BudgetRefused("budget amounts must be non-negative (abort and max session cost positive)")
    if deepseek_external > external:
        raise BudgetRefused("deepseek_external_spend_usd cannot exceed external_spend_usd")
    if _str(data, "approved_by") != APPROVER:
        raise BudgetRefused(f"approved_by must be {APPROVER}")
    approved_card = _str(data, "approved_card")
    run_id = _str(data, "run_id")
    price_sha = _str(data, "price_table_sha256")
    if price_sha != sha256_file(prices_path):
        raise BudgetRefused("price_table_sha256 does not match pilot/prices.json")
    overrides = data.get("price_overrides")
    if overrides is not None and not isinstance(overrides, dict):
        raise BudgetRefused("price_overrides must be an object")
    try:
        validate_overrides(load_prices(prices_path), overrides)
    except ValueError as exc:
        raise BudgetRefused(str(exc)) from None
    return Budget(
        budget_version=1,
        run_id=run_id,
        abort_usd=abort_usd,
        gemini_cap_usd=gemini_cap,
        deepseek_balance_usd=balance,
        external_spend_usd=external,
        deepseek_external_spend_usd=deepseek_external,
        max_session_cost_usd=max_session,
        price_table_sha256=price_sha,
        approved_by=APPROVER,
        approved_card=approved_card,
        file_sha256=actual,
        price_overrides=overrides,
        _seal=_LOADER_SEAL,
    )


def assert_live(argv_live: bool, env: Mapping[str, str] | None, budget: Budget | None) -> LiveAuthorization:
    """Pass only with --live, MPE_LIVE=1 and a Budget from load_budget(); else name every missing switch."""
    missing = []
    if argv_live is not True:
        missing.append("--live argument")
    if env is None or env.get("MPE_LIVE") != "1":
        missing.append("MPE_LIVE=1")
    if not isinstance(budget, Budget) or not budget.loaded():
        missing.append("budget file loaded by load_budget()")
    if missing:
        raise LiveCallRefused("live call refused; missing: " + ", ".join(missing))
    return LiveAuthorization(run_id=budget.run_id, budget_sha256=budget.file_sha256)


def make_client(
    provider: str,
    mode: str = "replay",
    *,
    cassette_dir: str | Path | None = None,
    script: Any = (),
    argv_live: bool = False,
    env: Mapping[str, str] | None = None,
    budget: Budget | None = None,
    transport: Callable[..., Any] | None = None,
    api_key_provider: Callable[[], str] | None = None,
    **client_kwargs: Any,
):
    """Client factory. Default mode is replay. Live checks assert_live() first."""
    from pilot.models.deepseek import DeepSeekClient
    from pilot.models.gemini_decision import GeminiDecisionClient
    from pilot.models.mock import CassetteClient, MockClient

    if provider not in ("deepseek", "gemini-decision", "mock"):
        raise ValueError(f"unknown provider {provider!r}")
    if mode not in MODES:
        raise ValueError(f"unknown mode {mode!r}")
    if mode == "replay":
        if cassette_dir is None:
            raise ValueError("replay needs cassette_dir")
        return CassetteClient(cassette_dir)
    if mode == "mock":
        return MockClient(script)
    # mode == "live"
    assert_live(argv_live, env, budget)
    if provider == "mock":
        raise ValueError("provider 'mock' has no live mode")
    if transport is None or api_key_provider is None:
        raise LiveCallRefused(
            "live call refused: Phase 1 has no live transport or key provider; the Phase 2 runner must inject both"
        )
    if provider == "deepseek":
        return DeepSeekClient(transport, api_key_provider, **client_kwargs)
    return GeminiDecisionClient(transport, api_key_provider, **client_kwargs)


# ---------------------------------------------------------------------------
# Run 10 $10 ceiling (separate from the signed budget abort_usd 100).
#
# All four cells (A-baseline, B-baseline, A-fix, B-fix) share one cumulative
# spend record across separate invocations. A live run 10 run refuses to
# start without --run10-spend-record. The first cell also passes
# --run10-init-spend-record (or MPE_RUN10_INIT_SPEND_RECORD=1) to create the
# file; that flag refuses if the file already exists. Later cells refuse if
# that file is missing. S8 hardening: init also writes an atomic marker
# <record>.init; init refuses if the marker exists (even when the record is
# gone) or if the record exists without it, and later cells refuse if the
# marker is missing. While a cell runs, the record carries an in_progress
# entry and spent_micro includes that entry's worst case (settled spend plus
# the reservation of the call in flight), so a SIGKILL cannot lose it; the next
# cell counts an unfinished cell at that persisted value and a retry of the same
# unfinished cell is refused. Live run 10 always reads the ceiling from
# pilot/run10/ceiling.json; no environment variable or other --run10-ceiling
# path may override it. An operator watch of the same spent_usd field is
# part of the S4 procedure. The signed budget file is not read or rewritten.
# ---------------------------------------------------------------------------

RUN10_CEILING_PATH = Path(__file__).resolve().parent / "run10" / "ceiling.json"
RUN10_CELLS = ("A-baseline", "B-baseline", "A-fix", "B-fix")
RUN10_RECORD_VERSION = 1

# ---------------------------------------------------------------------------
# Run 11 $8 hard cap (PREREG-2026-12-18-run11). Separate from the run 10 $10 stop
# and from the signed budget abort_usd 100.
#
# A run is run 11 when --prompt-condition is rule-only or budget-only, or when
# --run10-cell names a run 11 cell. The four new cells (A-rule-only, B-rule-only,
# A-budget-only, B-budget-only) share one cumulative spend record through the same
# protocol as run 10 (init marker, in_progress worst case, no retry of an
# unfinished cell). Live run 11 always reads the ceiling from
# pilot/run11/ceiling.json. A run 11 record carries "run": "run11" and
# "ceiling_micro" equal to the run 11 ceiling; a run 11 cell refuses a record
# without that tag or with another ceiling, and a run 10 cell refuses a record
# tagged run11. So a run 11 record can never be continued under the $10 ceiling,
# and a run 10 record can never be continued under the $8 ceiling. Run 10 records
# carry no tag and run 10 behaviour is unchanged.
# ---------------------------------------------------------------------------

RUN11_CEILING_PATH = Path(__file__).resolve().parent / "run11" / "ceiling.json"
RUN11_PROMPT_CONDITIONS = ("rule-only", "budget-only")
RUN11_CELLS = ("A-rule-only", "B-rule-only", "A-budget-only", "B-budget-only")
RUN11_CELL_FOR = {
    ("A", "rule-only"): "A-rule-only",
    ("B", "rule-only"): "B-rule-only",
    ("A", "budget-only"): "A-budget-only",
    ("B", "budget-only"): "B-budget-only",
}
RUN11_RECORD_TAG = "run11"
RUN11_CEILING_USD_MAX = 8.0


class Run10CeilingError(ValueError):
    """Run 10 $10 stop or spend-record protocol failure."""


def is_canonical_run10_ceiling(path: str | Path) -> bool:
    """True iff path resolves to the in-repo pilot/run10/ceiling.json file."""
    try:
        return Path(path).expanduser().resolve() == RUN10_CEILING_PATH.resolve()
    except OSError:
        return False


def run10_live_selected(
    *,
    prompt_condition: str | None = None,
    run10_cell: str | None = None,
    run10_init_spend_record: bool = False,
    run10_ceiling_path: str | Path | None = None,
    run10_spend_record: str | Path | None = None,
    arms: Sequence[str] | None = None,
    replicates: int | None = None,
) -> bool:
    """True iff this live invocation selects a run 10 condition or cell.

    Signals: --prompt-condition, --run10-cell, --run10-init-spend-record,
    --run10-ceiling, --run10-spend-record, or an arm selection that is a
    non-empty subset of {A, B} whatever the replicate count (S8 N1). The
    replicates argument is kept for callers but no longer narrows the arm signal.
    """
    if prompt_condition is not None:
        return True
    if run10_cell is not None:
        return True
    if run10_init_spend_record:
        return True
    if run10_ceiling_path is not None:
        return True
    if run10_spend_record is not None:
        return True
    if arms is not None:
        try:
            arm_set = set(arms)
            if arm_set and arm_set <= {"A", "B"}:
                return True
        except TypeError:
            # Fail closed: an arm selection that cannot be read is treated as run 10.
            return True
    return False


def enforce_run10_live(
    *,
    spend_record: str | Path | None,
    ceiling_path: str | Path | None,
) -> None:
    """Refuse a live run 10 start with no spend record or a non-canonical ceiling."""
    if spend_record is None:
        raise Run10CeilingError(
            "live run 10 refused: --run10-spend-record is required so the $10 stop can run"
        )
    if ceiling_path is not None and not is_canonical_run10_ceiling(ceiling_path):
        raise Run10CeilingError(
            "live run 10 refused: --run10-ceiling must name pilot/run10/ceiling.json; "
            "the ceiling is always read from that file"
        )


def load_run10_ceiling(path: str | Path | None = None) -> int:
    """Return the run 10 ceiling in micro-dollars. Not the signed budget abort."""
    ceiling_path = Path(path) if path is not None else RUN10_CEILING_PATH
    try:
        data = json.loads(ceiling_path.read_bytes().decode("utf-8"), parse_constant=_refuse_constant)
    except OSError as exc:
        raise Run10CeilingError(f"run 10 ceiling file unreadable: {type(exc).__name__}") from None
    except (ValueError, UnicodeDecodeError) as exc:
        raise Run10CeilingError(f"run 10 ceiling file is not valid JSON: {type(exc).__name__}") from None
    if not isinstance(data, dict) or "ceiling_usd" not in data:
        raise Run10CeilingError("run 10 ceiling file must hold a JSON object with ceiling_usd")
    value = data["ceiling_usd"]
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
        raise Run10CeilingError("run 10 ceiling_usd must be a finite number")
    if float(value) <= 0:
        raise Run10CeilingError("run 10 ceiling_usd must be positive")
    return to_micro(value)


def _empty_run10_record(ceiling_micro: int) -> dict[str, Any]:
    return {
        "version": RUN10_RECORD_VERSION,
        "ceiling_micro": ceiling_micro,
        "ceiling_usd": from_micro(ceiling_micro),
        "spent_micro": 0,
        "spent_usd": 0.0,
        "cells": [],
    }


def load_run10_spend_record(path: str | Path) -> dict[str, Any]:
    record_path = Path(path)
    try:
        data = json.loads(record_path.read_bytes().decode("utf-8"), parse_constant=_refuse_constant)
    except OSError as exc:
        raise Run10CeilingError(f"run 10 spend record unreadable: {type(exc).__name__}") from None
    except (ValueError, UnicodeDecodeError) as exc:
        raise Run10CeilingError(f"run 10 spend record is not valid JSON: {type(exc).__name__}") from None
    if not isinstance(data, dict):
        raise Run10CeilingError("run 10 spend record must hold a JSON object")
    spent = data.get("spent_micro")
    if isinstance(spent, bool) or not isinstance(spent, int) or spent < 0:
        raise Run10CeilingError("run 10 spend record spent_micro must be a non-negative int")
    cells = data.get("cells")
    if not isinstance(cells, list):
        raise Run10CeilingError("run 10 spend record cells must be a list")
    return data


def write_run10_spend_record(path: str | Path, record: Mapping[str, Any]) -> None:
    record_path = Path(path)
    record_path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(dict(record), sort_keys=True, indent=2, ensure_ascii=False) + "\n"
    tmp_path = record_path.with_name(record_path.name + ".tmp")
    tmp_path.write_text(payload, encoding="utf-8")
    tmp_path.replace(record_path)


def run10_init_marker_path(record_path: str | Path) -> Path:
    """The init marker lives next to the record: <record>.init (same directory)."""
    record_path = Path(record_path)
    return record_path.with_name(record_path.name + ".init")


def _write_run10_init_marker(record_path: Path, ceiling_micro: int) -> None:
    """Create the init marker atomically and exclusively; refuse if it already exists.

    The payload is written to a temp file and hard-linked to the marker name, so the
    marker either appears complete or not at all, and link() fails if it exists.
    """
    marker = run10_init_marker_path(record_path)
    marker.parent.mkdir(parents=True, exist_ok=True)
    payload = (
        json.dumps(
            {"version": RUN10_RECORD_VERSION, "record_path": str(record_path), "ceiling_micro": ceiling_micro},
            sort_keys=True, indent=2, ensure_ascii=False,
        )
        + "\n"
    )
    tmp = marker.with_name(marker.name + ".tmp")
    try:
        tmp.write_text(payload, encoding="utf-8")
        os.link(tmp, marker)
    except FileExistsError:
        raise Run10CeilingError(
            f"run 10 init marker already exists ({marker.name}); --run10-init-spend-record refuses to re-initialise"
        ) from None
    finally:
        try:
            tmp.unlink()
        except OSError:
            pass


def _in_progress_entry(record: Mapping[str, Any]) -> dict[str, Any] | None:
    entry = record.get("in_progress")
    if entry is None:
        return None
    if not isinstance(entry, dict):
        raise Run10CeilingError("run 10 spend record in_progress must be an object")
    for key in ("base_micro", "settled_micro", "reserved_micro"):
        value = entry.get(key)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise Run10CeilingError(f"run 10 spend record in_progress.{key} must be a non-negative int")
    if not isinstance(entry.get("cell"), str):
        raise Run10CeilingError("run 10 spend record in_progress.cell must be a string")
    return entry


def persist_run10_in_progress(
    record_path: str | Path,
    record: Mapping[str, Any],
    *,
    cell: str,
    out_dir: str | Path | None,
    settled_micro: int,
    reserved_micro: int,
) -> dict[str, Any]:
    """Atomically persist base + settled spend + the in-flight worst case.

    record is the cell's base record (finished cells only, no in_progress). The
    returned record has spent_micro = base + settled + reserved and an in_progress
    entry naming this cell. Called before each paid-capable call with the call's
    worst-case reservation, and after it settles with reserved_micro=0.
    """
    if settled_micro < 0 or reserved_micro < 0:
        raise Run10CeilingError("run 10 in-progress spend must be >= 0")
    base = int(record["spent_micro"])
    total = base + settled_micro + reserved_micro
    updated = dict(record)
    updated["in_progress"] = {
        "cell": cell,
        "out_dir": None if out_dir is None else str(out_dir),
        "base_micro": base,
        "settled_micro": settled_micro,
        "reserved_micro": reserved_micro,
    }
    updated["spent_micro"] = total
    updated["spent_usd"] = from_micro(total)
    write_run10_spend_record(record_path, updated)
    return updated


def begin_run10_cell(
    record_path: str | Path,
    *,
    cell: str | None,
    init: bool,
    ceiling_path: str | Path | None = None,
    out_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Load or create the cumulative run 10 spend record for one cell invocation.

    Missing file without --run10-init-spend-record is refused (the record is
    required when earlier cells exist). --run10-init-spend-record refuses if
    the record or its init marker already exists (it never overwrites, continues
    or re-creates a zero record). A record without its marker is refused too.
    A record already at the ceiling refuses to start. An in_progress entry left by
    a cell that never finished (SIGKILL) is counted at its persisted value and moved
    into cells as an incomplete "unfinished_cell"; the same cell cannot be retried.

    The returned record is the base record: finished cells only, no in_progress.
    The cell's own in_progress entry (0 spent, 0 reserved) is already persisted.
    """
    if cell is None:
        raise Run10CeilingError("--run10-cell is required with --run10-spend-record")
    if cell not in RUN10_CELLS:
        raise Run10CeilingError(f"run 10 cell must be one of {list(RUN10_CELLS)}, not {cell!r}")
    ceiling_micro = load_run10_ceiling(ceiling_path)
    path = Path(record_path)
    marker = run10_init_marker_path(path)
    if init:
        if marker.exists():
            raise Run10CeilingError(
                "run 10 init marker already exists; --run10-init-spend-record refuses to "
                "re-initialise (no new record is written, even if the record file is gone)"
            )
        if path.is_file():
            raise Run10CeilingError(
                "run 10 spend record already exists without its init marker; "
                "--run10-init-spend-record refuses to overwrite or continue it"
            )
        _write_run10_init_marker(path, ceiling_micro)
        record = _empty_run10_record(ceiling_micro)
        persist_run10_in_progress(
            path, record, cell=cell, out_dir=out_dir, settled_micro=0, reserved_micro=0
        )
        return record
    if not path.is_file():
        raise Run10CeilingError(
            "run 10 spend record is missing (required when earlier cells exist; "
            "pass --run10-init-spend-record for the first cell)"
        )
    if not marker.is_file():
        raise Run10CeilingError(
            "run 10 init marker is missing next to the spend record; refusing to continue "
            "(the marker is written at init and must be kept with the record)"
        )
    record = load_run10_spend_record(path)
    if record.get("run") == RUN11_RECORD_TAG:
        raise Run10CeilingError(
            "run 10 refused: the spend record is a run 11 record; run 10 cells cannot continue it"
        )
    record["ceiling_micro"] = ceiling_micro
    record["ceiling_usd"] = from_micro(ceiling_micro)
    cells = [c for c in record.get("cells", [])]
    unfinished = _in_progress_entry(record)
    if unfinished is not None:
        if unfinished["cell"] == cell:
            raise Run10CeilingError(
                f"run 10 cell {cell} is unfinished in the spend record (a previous run did not "
                "finish, e.g. it was killed); its persisted worst-case spend stays counted and "
                "the same cell is not retried (fail closed)"
            )
        carried = unfinished["settled_micro"] + unfinished["reserved_micro"]
        cells.append(
            {
                "cell": unfinished["cell"],
                "incomplete": True,
                "out_dir": unfinished.get("out_dir"),
                "spent_micro": carried,
                "spent_usd": from_micro(carried),
                "stop_reason": "unfinished_cell",
            }
        )
        total = max(int(record["spent_micro"]), unfinished["base_micro"] + carried)
        record = {k: v for k, v in record.items() if k != "in_progress"}
        record["cells"] = cells
        record["spent_micro"] = total
        record["spent_usd"] = from_micro(total)
    seen = [c.get("cell") for c in record.get("cells", []) if isinstance(c, dict)]
    if cell in seen:
        raise Run10CeilingError(f"run 10 cell {cell} is already in the spend record")
    if int(record["spent_micro"]) >= ceiling_micro:
        raise Run10CeilingError(
            f"run 10 ceiling already reached ({from_micro(int(record['spent_micro']))} USD); "
            f"refusing to start cell {cell}"
        )
    persist_run10_in_progress(
        path, record, cell=cell, out_dir=out_dir, settled_micro=0, reserved_micro=0
    )
    return record


def finish_run10_cell(
    record_path: str | Path,
    record: Mapping[str, Any],
    *,
    cell: str,
    spent_micro: int,
    out_dir: str | Path | None = None,
    incomplete: bool = False,
    stop_reason: str | None = None,
) -> dict[str, Any]:
    """Add this invocation's spend to the cumulative record and write it."""
    if spent_micro < 0:
        raise Run10CeilingError("run 10 cell spend must be >= 0")
    prior = int(record["spent_micro"])
    total = prior + spent_micro
    cells = list(record.get("cells", []))
    cells.append(
        {
            "cell": cell,
            "incomplete": incomplete,
            "out_dir": None if out_dir is None else str(out_dir),
            "spent_micro": spent_micro,
            "spent_usd": from_micro(spent_micro),
            "stop_reason": stop_reason,
        }
    )
    updated = {k: v for k, v in record.items() if k != "in_progress"}
    updated["cells"] = cells
    updated["spent_micro"] = total
    updated["spent_usd"] = from_micro(total)
    write_run10_spend_record(record_path, updated)
    return updated



def is_canonical_run11_ceiling(path: str | Path) -> bool:
    """True iff path resolves to the in-repo pilot/run11/ceiling.json file."""
    try:
        return Path(path).expanduser().resolve() == RUN11_CEILING_PATH.resolve()
    except OSError:
        return False


def run11_selected(*, prompt_condition: str | None = None, run10_cell: str | None = None) -> bool:
    """True iff this invocation selects a run 11 prompt condition or run 11 cell."""
    return prompt_condition in RUN11_PROMPT_CONDITIONS or run10_cell in RUN11_CELLS


def check_run11_selection(
    *,
    prompt_condition: str | None,
    run10_cell: str | None,
    arms: Sequence[str] | None,
) -> None:
    """Refuse a run 11 selection that mixes run 10 and run 11, or mismatched arm/condition."""
    if not run11_selected(prompt_condition=prompt_condition, run10_cell=run10_cell):
        return
    if prompt_condition not in RUN11_PROMPT_CONDITIONS:
        raise Run10CeilingError(
            f"run 11 refused: cell {run10_cell} needs --prompt-condition rule-only or budget-only"
        )
    if run10_cell is not None and run10_cell not in RUN11_CELLS:
        raise Run10CeilingError(
            f"run 11 refused: --run10-cell must be one of {list(RUN11_CELLS)}, not {run10_cell!r}"
        )
    arm_list = ["A", "B", "B+", "C", "C-shuf", "D", "I"] if arms is None else list(arms)
    if not arm_list or not set(arm_list) <= {"A", "B"}:
        raise Run10CeilingError("run 11 refused: run 11 runs only arms A and B")
    if run10_cell is not None:
        if len(arm_list) != 1:
            raise Run10CeilingError("run 11 refused: a named run 11 cell runs exactly one arm, A or B")
        if RUN11_CELL_FOR[(arm_list[0], prompt_condition)] != run10_cell:
            raise Run10CeilingError(
                f"run 11 refused: cell {run10_cell} does not match arm {arm_list[0]} "
                f"and condition {prompt_condition}"
            )


def enforce_run11_live(
    *,
    spend_record: str | Path | None,
    ceiling_path: str | Path | None,
) -> None:
    """Refuse a live run 11 start with no spend record or a non-canonical ceiling."""
    if spend_record is None:
        raise Run10CeilingError(
            "live run 11 refused: --run10-spend-record is required so the $8 stop can run"
        )
    if ceiling_path is not None and not is_canonical_run11_ceiling(ceiling_path):
        raise Run10CeilingError(
            "live run 11 refused: --run10-ceiling must name pilot/run11/ceiling.json; "
            "the ceiling is always read from that file"
        )


def load_run11_ceiling(path: str | Path | None = None) -> int:
    """Return the run 11 ceiling in micro-dollars. Never above $8.00."""
    ceiling_path = Path(path) if path is not None else RUN11_CEILING_PATH
    try:
        data = json.loads(ceiling_path.read_bytes().decode("utf-8"), parse_constant=_refuse_constant)
    except OSError as exc:
        raise Run10CeilingError(f"run 11 ceiling file unreadable: {type(exc).__name__}") from None
    except (ValueError, UnicodeDecodeError) as exc:
        raise Run10CeilingError(f"run 11 ceiling file is not valid JSON: {type(exc).__name__}") from None
    if not isinstance(data, dict) or "ceiling_usd" not in data:
        raise Run10CeilingError("run 11 ceiling file must hold a JSON object with ceiling_usd")
    value = data["ceiling_usd"]
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
        raise Run10CeilingError("run 11 ceiling_usd must be a finite number")
    if float(value) <= 0:
        raise Run10CeilingError("run 11 ceiling_usd must be positive")
    if float(value) > RUN11_CEILING_USD_MAX:
        raise Run10CeilingError(
            f"run 11 ceiling_usd {value} exceeds the ${RUN11_CEILING_USD_MAX:.2f} hard cap"
        )
    applies = data.get("applies_to")
    if applies is not None and (not isinstance(applies, list) or sorted(applies) != sorted(RUN11_CELLS)):
        raise Run10CeilingError(f"run 11 ceiling applies_to must list {list(RUN11_CELLS)}")
    return to_micro(value)


def _check_run11_record(record: Mapping[str, Any], ceiling_micro: int) -> None:
    if record.get("run") != RUN11_RECORD_TAG:
        raise Run10CeilingError(
            "run 11 refused: the spend record is not a run 11 record (use a new run 11 record)"
        )
    if record.get("ceiling_micro") != ceiling_micro:
        raise Run10CeilingError(
            "run 11 refused: the spend record ceiling does not match the run 11 $8 ceiling"
        )


def begin_run11_cell(
    record_path: str | Path,
    *,
    cell: str | None,
    init: bool,
    ceiling_path: str | Path | None = None,
    out_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Load or create the cumulative run 11 spend record for one cell invocation.

    Same protocol as begin_run10_cell, with the run 11 cell names, the run 11
    ceiling and the run11 record tag.
    """
    if cell is None:
        raise Run10CeilingError("--run10-cell is required with --run10-spend-record")
    if cell not in RUN11_CELLS:
        raise Run10CeilingError(f"run 11 cell must be one of {list(RUN11_CELLS)}, not {cell!r}")
    ceiling_micro = load_run11_ceiling(ceiling_path)
    path = Path(record_path)
    marker = run10_init_marker_path(path)
    if init:
        if marker.exists():
            raise Run10CeilingError(
                "run 11 init marker already exists; --run10-init-spend-record refuses to "
                "re-initialise (no new record is written, even if the record file is gone)"
            )
        if path.is_file():
            raise Run10CeilingError(
                "run 11 spend record already exists without its init marker; "
                "--run10-init-spend-record refuses to overwrite or continue it"
            )
        _write_run10_init_marker(path, ceiling_micro)
        record = _empty_run10_record(ceiling_micro)
        record["run"] = RUN11_RECORD_TAG
        persist_run10_in_progress(
            path, record, cell=cell, out_dir=out_dir, settled_micro=0, reserved_micro=0
        )
        return record
    if not path.is_file():
        raise Run10CeilingError(
            "run 11 spend record is missing (required when earlier cells exist; "
            "pass --run10-init-spend-record for the first cell)"
        )
    if not marker.is_file():
        raise Run10CeilingError(
            "run 11 init marker is missing next to the spend record; refusing to continue "
            "(the marker is written at init and must be kept with the record)"
        )
    record = load_run10_spend_record(path)
    _check_run11_record(record, ceiling_micro)
    cells = [c for c in record.get("cells", [])]
    unfinished = _in_progress_entry(record)
    if unfinished is not None:
        if unfinished["cell"] == cell:
            raise Run10CeilingError(
                f"run 11 cell {cell} is unfinished in the spend record (a previous run did not "
                "finish, e.g. it was killed); its persisted worst-case spend stays counted and "
                "the same cell is not retried (fail closed)"
            )
        carried = unfinished["settled_micro"] + unfinished["reserved_micro"]
        cells.append(
            {
                "cell": unfinished["cell"],
                "incomplete": True,
                "out_dir": unfinished.get("out_dir"),
                "spent_micro": carried,
                "spent_usd": from_micro(carried),
                "stop_reason": "unfinished_cell",
            }
        )
        total = max(int(record["spent_micro"]), unfinished["base_micro"] + carried)
        record = {k: v for k, v in record.items() if k != "in_progress"}
        record["cells"] = cells
        record["spent_micro"] = total
        record["spent_usd"] = from_micro(total)
    seen = [c.get("cell") for c in record.get("cells", []) if isinstance(c, dict)]
    if cell in seen:
        raise Run10CeilingError(f"run 11 cell {cell} is already in the spend record")
    if int(record["spent_micro"]) >= ceiling_micro:
        raise Run10CeilingError(
            f"run 11 ceiling already reached ({from_micro(int(record['spent_micro']))} USD); "
            f"refusing to start cell {cell}"
        )
    persist_run10_in_progress(
        path, record, cell=cell, out_dir=out_dir, settled_micro=0, reserved_micro=0
    )
    return record
