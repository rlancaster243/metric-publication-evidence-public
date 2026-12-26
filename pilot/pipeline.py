"""End-to-end pilot pipeline: generate, rank, review, seal, score.

Sealed truth is written only under sealed_dir and is never read until after
decisions.jsonl is written and sealed with pilot.manifest.seal_decisions().
"""

from __future__ import annotations

import json
import random
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from pilot.arms import PROMPT_CONDITIONS, load_reviewer_common
from pilot.arms.definitions import ARMS, RunContext
from pilot.calllog import CallLog
from pilot.canonical import sha256_bytes, sha256_hex
from pilot.live import (
    begin_run10_cell,
    begin_run11_cell,
    check_run11_selection,
    enforce_run11_live,
    enforce_run10_live,
    finish_run10_cell,
    persist_run10_in_progress,
    run10_live_selected,
    run11_selected,
)
from pilot.models.redact import redact, redact_obj
from pilot.generator.build import CaseResult, generate
from pilot.generator.spec import validate_table
from pilot.manifest import (
    DEFAULT_MODELS,
    MANIFEST_VERSION,
    MODEL_ROLES,
    ManifestError,
    check_returned_model,
    seal_decisions,
    write_manifest,
)
from pilot.models.base import (
    BudgetExceeded,
    LiveCallRefused,
    ModelClient,
    ProviderError,
    Request,
    Response,
    SessionContext,
    Usage,
    new_session,
)
from pilot.score import ESCALATE, SESSION_ERROR, load_decisions, score
from pilot.spend import SpendGuard, cost_micro, from_micro, load_prices
from pilot.system1 import System1, System1Error
from pilot.tools.ranked_queue import load_evidence
from pilot.tools.runner import Runner
from pilot.tools.specs import TOKEN_CAP

ALL_ARMS: tuple[str, ...] = tuple(ARMS.keys())
EXPLORATORY_ARMS = frozenset({"C-shuf", "D"})


def generate_to_dirs(table: dict, out_dir: str | Path, sealed_dir: str | Path) -> list[CaseResult]:
    """Generate bundles under out_dir/bundles and truth files only under sealed_dir."""
    validate_table(table)
    out_bundles, sealed_root = Path(out_dir) / "bundles", Path(sealed_dir)
    if out_bundles.resolve() == sealed_root.resolve() or out_bundles.resolve() in sealed_root.resolve().parents:
        raise ValueError("sealed_dir must not be inside bundles directory")
    out_bundles.mkdir(parents=True, exist_ok=True)
    sealed_root.mkdir(parents=True, exist_ok=True)
    results: list[CaseResult] = []
    with tempfile.TemporaryDirectory(prefix="mpe-gen-") as tmp:
        for template in table["templates"]:
            staged = generate(template, tmp)
            target_bundle = out_bundles / staged.case_id
            target_sealed = sealed_root / f"{staged.case_id}.truth.json"
            if target_bundle.exists():
                raise FileExistsError(f"bundle already exists: {target_bundle}")
            if target_sealed.exists():
                raise FileExistsError(f"sealed truth already exists: {target_sealed}")
            shutil.move(str(staged.bundle_dir), str(target_bundle))
            shutil.move(str(staged.sealed_path), str(target_sealed))
            results.append(CaseResult(staged.case_id, target_bundle, target_sealed, staged.bundle_sha256))
    return results


def _priced_call_micro(
    req: Request, resp: Response, prices: Mapping[str, Any], overrides: Mapping[str, Any] | None
) -> int | None:
    """Priced cost of a paid call, or None when the guards charge the reservation
    instead (usage estimated, or cost_micro cannot price it)."""
    if resp.usage_estimated:
        return None
    try:
        return cost_micro(req.model, resp.usage, prices, overrides)
    except Exception:  # noqa: BLE001 - paid call is never dropped; caller charges reservation
        return None


def _call_cost_micro(
    req: Request, resp: Response, prices: Mapping[str, Any], overrides: Mapping[str, Any] | None, reservation: int
) -> int:
    priced = _priced_call_micro(req, resp, prices, overrides)
    return reservation if priced is None else priced


# Fixed allowance for provider chat-template tokens that are not in the request JSON.
TEMPLATE_BASE_TOKENS = 1024
TEMPLATE_TOKENS_PER_ITEM = 16  # per message and per tool


def worst_case_call_micro(
    req: Request, prices: Mapping[str, Any], overrides: Mapping[str, Any] | None
) -> int | None:
    """Upper bound on what one request can cost, or None when none can be proven.

    Input: the UTF-8 byte length of the deterministic JSON of the messages (tool calls
    and results included) and the tool schemas, priced both as all cache-miss and as all
    cache-hit input, taking the larger (normally the miss rate, but a budget override
    may raise the hit rate above it). A byte-level BPE token covers at least one byte, so bytes >=
    tokens, and the JSON envelope only adds bytes. The provider's chat template adds
    tokens that are not in the JSON, so a fixed allowance is added:
    input_tokens = utf8_bytes + TEMPLATE_BASE_TOKENS
    + TEMPLATE_TOKENS_PER_ITEM * (messages + tools). Output: max_tokens, priced at the
    output rate. Priced with spend.cost_micro, so the rounding and override rules are
    the ones the guard uses.

    None unless req.provider == "deepseek" (the allowance is only argued for that
    provider's template). None (the caller then charges the full session reservation, fail closed, so no retry
    fits) when the request is in thinking mode (reasoning tokens are not shown to be
    inside max_tokens and Usage has no field to bound them; this is a deliberate
    fail-closed choice), when max_tokens is not an int >= 1, or when
    the model cannot be priced (unknown model, null price).
    """
    try:
        if req.provider != "deepseek" or req.thinking_mode:
            return None
        max_tokens = req.max_tokens
        if isinstance(max_tokens, bool) or not isinstance(max_tokens, int) or max_tokens < 1:
            return None
        payload = {
            "messages": [m.to_dict() for m in req.messages],
            "tools": [t.to_dict() for t in req.tools],
            "response_format": req.response_format,
        }
        n_bytes = len(
            json.dumps(payload, sort_keys=True, ensure_ascii=False, allow_nan=False).encode("utf-8")
        )
        n_in = n_bytes + TEMPLATE_BASE_TOKENS + TEMPLATE_TOKENS_PER_ITEM * (len(req.messages) + len(req.tools))
        # Price the same input bound both as all cache-miss and as all cache-hit and take
        # the max, so a budget override that raises the hit rate above the miss rate
        # cannot make the bound fail open.
        return max(
            cost_micro(req.model, Usage(cache_hit_input=hit, cache_miss_input=miss, output=max_tokens), prices, overrides)
            for hit, miss in ((0, n_in), (n_in, 0))
        )
    except Exception:  # noqa: BLE001 - unpriceable: caller charges the full reservation
        return None


def _error_class(exc: BaseException) -> str:
    """Raw exception class name only, never a message. ProviderError carries the
    transport exception's class in exc_class; any other exception is its own class."""
    raw = getattr(exc, "exc_class", None)
    if isinstance(raw, str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", raw):
        return raw
    return type(exc).__name__


RETURNED_MODEL_MISMATCH = "returned_model_mismatch"
TRANSPORT_FAILURE = "transport"

# Errors that stop the whole run fail-closed instead of being recorded as one
# errored session: spend stops and safety stops (returned-model mismatch and
# manifest/seal errors are ManifestError).
FATAL_SESSION_ERRORS: tuple[type[BaseException], ...] = (BudgetExceeded, LiveCallRefused, ManifestError)


def _model_mismatch(manifest, live: bool, req: Request, resp: Response) -> ManifestError | None:
    if not live:
        return None
    try:
        check_returned_model(manifest, req.provider, resp.returned_model)
    except ManifestError as exc:
        return exc
    return None


class _CheckingCallLog:
    """Call log that checks the returned model after the paid call's row is written.

    A mismatching call is written with failure=returned_model_mismatch, then
    ManifestError is raised, so the call is in calls.jsonl and (via the guarded
    client's settle) in the spend ledger before the run aborts.

    With a price table, a row whose caller passed cost_usd=None records the cost the
    spend guards charge for the call; it stays None when that charge is the
    reservation (usage estimated, or the price is unknown).

    Exception to that run-6 F3 rule: failed-attempt rows (failure "transport" or
    "error") have usage_estimated true and a non-null cost_usd, the guard's charge,
    so the per-session cost_usd sum equals the settle.
    """

    def __init__(
        self, inner: CallLog, manifest, live: bool,
        prices: Mapping[str, Any] | None = None, overrides: Mapping[str, Any] | None = None,
    ) -> None:
        self._inner, self._manifest, self._live = inner, manifest, live
        self._prices, self._overrides = prices, overrides
        self.path, self.run_id = inner.path, inner.run_id
        self.overrides_sha256 = inner.overrides_sha256
        self._retried: dict[str, str | None] = {}

    def _cost_usd(self, req: Request, resp: Response) -> float | None:
        if self._prices is None:
            return None
        priced = _priced_call_micro(req, resp, self._prices, self._overrides)
        return None if priced is None else from_micro(priced)

    def note_retry(self, req: Request, error_class: str | None) -> None:
        """Mark the next row written for this exact request as the successful retry of a failed attempt."""
        self._retried[req.request_sha256()] = error_class

    def write_failed_attempt(
        self, ctx, req: Request, cost_usd, failure: str, retry_attempt: int, error_class: str | None,
        retried: bool = False,
    ) -> dict:
        return self._inner.write_failed_attempt(ctx, req, cost_usd, failure, retry_attempt, error_class, retried)

    def write(self, ctx, req: Request, resp: Response, cost_usd, failure: str | None = None) -> dict:
        if cost_usd is None:
            cost_usd = self._cost_usd(req, resp)
        extra = None
        key = req.request_sha256()
        if key in self._retried:
            extra = {"retry_attempt": 1, "retry_error_class": self._retried.pop(key)}
        args = (ctx, req, resp, cost_usd)
        mismatch = _model_mismatch(self._manifest, self._live, req, resp)
        if mismatch is None:
            return self._inner.write(*args, failure, **({"extra": extra} if extra else {}))
        self._inner.write(*args, failure or RETURNED_MODEL_MISMATCH, **({"extra": extra} if extra else {}))
        raise mismatch


class _SessionGuardedClient:
    def __init__(
        self, inner, prices, overrides, reservation: int, manifest, live: bool,
        guard: SpendGuard | None = None, token: str | None = None,
    ) -> None:
        self._inner, self._prices, self._overrides = inner, prices, overrides
        self._reservation, self._manifest, self._live = reservation, manifest, live
        self._guard, self._token = guard, token
        self.charged_micro = 0
        # Backstop: set if a returned model mismatched; the pipeline aborts on it even
        # if the session never reached the call log's check.
        self.model_mismatch: ManifestError | None = None
        # Retry bookkeeping for the decision rows: retries used in this session, the raw
        # class of each failed first attempt that was retried, and whether the latest
        # call was retried.
        self.retries = 0
        self.retry_error_classes: list[str] = []
        self.last_call_retried = False
        # S8 failed-open flag: (item_id, ok) per executed open_item call, told to us by
        # agent_loop.run_session. Observation only; it changes no request or result.
        self.opened_items: list[tuple[str, bool]] = []
        self._call_log = None
        self._cell: tuple[str, str, int] | None = None

    def bind_call_log(self, call_log, case_id: str, arm: str, replicate: int) -> None:
        """Let failed-attempt rows reach calls.jsonl (set by run_pipeline)."""
        self._call_log, self._cell = call_log, (case_id, arm, replicate)

    def _worst_case(self, req: Request) -> int:
        """Charge for a failed transport attempt: the per-call worst case, else the full reservation."""
        w = worst_case_call_micro(req, self._prices, self._overrides)
        return self._reservation if w is None else w

    def _log_failed_attempt(
        self, req: Request, charge: int, retry_attempt: int, exc: BaseException,
        retried: bool, failure: str = TRANSPORT_FAILURE,
    ) -> None:
        if self._call_log is None or self._cell is None:
            return
        case_id, arm, replicate = self._cell
        ctx = SessionContext(
            session_id=req.session_id, session_nonce="", user_id=req.user_id, role=req.role,
            case_id=case_id, arm=arm, replicate=replicate,
        )
        try:
            self._call_log.write_failed_attempt(
                ctx, req, from_micro(charge), failure, retry_attempt, _error_class(exc), retried
            )
        except Exception:  # noqa: BLE001 - a logging failure must not replace the original error
            pass

    def _fail(self, req: Request, exc: BaseException, retry_attempt: int) -> int:
        """Charge a failed attempt. A transport failure is charged its per-call worst case and
        gets its own calls.jsonl row; any other failure is charged the full session reservation
        (it may still have been billed). A first attempt (retry_attempt 0) is only charged here:
        complete() logs its row after the retry decision, with "retried". A retry attempt's row
        always has retried false."""
        if isinstance(exc, ProviderError) and exc.kind == "transport":
            charge = self._worst_case(req)
            self.charged_micro += charge  # charge first: logging can never drop it
            if retry_attempt:
                self._log_failed_attempt(req, charge, retry_attempt, exc, False)
            return charge
        self.charged_micro += self._reservation
        if retry_attempt:
            # The retry failed another way: still a billed-or-not attempt, same row.
            self._log_failed_attempt(req, self._reservation, retry_attempt, exc, False, "error")
        return self._reservation

    def note_open_item(self, item_id: str, ok: bool) -> None:
        self.opened_items.append((item_id, ok))

    def complete(self, req: Request) -> Response:
        self.last_call_retried = False
        if self._guard is not None and self._token is not None:
            # PIPE-4 mid-session spend stop: raises BudgetExceeded before the next call.
            self._guard.check_in_flight(self._token, self.charged_micro)
        try:
            resp = self._inner.complete(req)
        except BaseException as exc:
            charge = self._fail(req, exc, 0)
            is_transport = isinstance(exc, ProviderError) and exc.kind == "transport"
            retried = False
            try:
                if not is_transport:
                    raise
                # One retry of a response-phase transport failure, with the identical request. It is
                # allowed only if the retry plus one more worst-case call still fit in the session
                # reservation (so a retried session does not sit at the cap); no reservation is
                # created per attempt (the session's one token is settled once).
                if self.charged_micro + 2 * self._worst_case(req) > self._reservation:
                    raise
                if self._guard is not None and self._token is not None:
                    self._guard.check_in_flight(self._token, self.charged_micro)  # sees the failed attempt
                retried = True
            finally:
                # The first attempt's row says whether it was retried; every no-retry path
                # (including BudgetExceeded above) still logs it, false.
                if is_transport:
                    self._log_failed_attempt(req, charge, 0, exc, retried)
            self.last_call_retried = True
            self.retries += 1
            first_class = _error_class(exc)
            self.retry_error_classes.append(first_class)
            try:
                resp = self._inner.complete(req)
            except BaseException as exc2:
                self._fail(req, exc2, 1)
                raise
            # Charge before note_retry: a logging problem can never drop the charge.
            self.charged_micro += _call_cost_micro(req, resp, self._prices, self._overrides, self._reservation)
            if self._call_log is not None:
                try:
                    self._call_log.note_retry(req, first_class)
                except Exception:  # noqa: BLE001 - logging must not fail a paid call
                    pass
            self.last_call_retried = False
            mismatch = _model_mismatch(self._manifest, self._live, req, resp)
            if mismatch is not None and self.model_mismatch is None:
                self.model_mismatch = mismatch
            return resp
        self.last_call_retried = False  # only a retry that failed marks the errored row
        self.charged_micro += _call_cost_micro(req, resp, self._prices, self._overrides, self._reservation)
        mismatch = _model_mismatch(self._manifest, self._live, req, resp)
        if mismatch is not None and self.model_mismatch is None:
            self.model_mismatch = mismatch
        # The returned-model check raises in _CheckingCallLog.write, after the row is logged.
        return resp


class _PerCallGuardedClient:
    def __init__(
        self, inner, guard: SpendGuard, prices, manifest, live: bool,
        before_call: Callable[[int], None] | None = None,
        after_call: Callable[[], None] | None = None,
    ) -> None:
        self._inner, self._guard, self._prices = inner, guard, prices
        self._manifest, self._live = manifest, live
        # Run 10 only: persist spend so far plus this call's worst case before the call,
        # and the settled spend after it. None on the default path.
        self._before_call, self._after_call = before_call, after_call
        self.model_mismatch: ManifestError | None = None
        if not callable(getattr(inner, "register_questions", None)):
            self.register_questions = None

    def register_questions(self, questions: Mapping[str, Any]) -> str:
        return self._inner.register_questions(questions)

    def complete(self, req: Request) -> Response:
        reservation = self._guard.max_session_cost_micro
        if self._before_call is not None:
            self._before_call(reservation)
        token = self._guard.reserve_micro(reservation, "gemini-decision")
        # Until a response proves otherwise, the call is charged the full reservation.
        charged = reservation
        try:
            resp = self._inner.complete(req)
            charged = _call_cost_micro(req, resp, self._prices, self._guard.price_overrides, reservation)
        finally:
            self._guard.settle_micro(token, charged)
            if self._after_call is not None:
                self._after_call()
        mismatch = _model_mismatch(self._manifest, self._live, req, resp)
        if mismatch is not None and self.model_mismatch is None:
            self.model_mismatch = mismatch
        return resp


def _ensure_manifest_path(out_path: Path, manifest_path: str | Path | None) -> Path:
    if manifest_path is not None:
        return Path(manifest_path)
    default_path = out_path / "manifest.json"
    if not default_path.is_file():
        write_manifest(
            {"manifest_version": MANIFEST_VERSION, "models": dict(DEFAULT_MODELS), "model_roles": dict(MODEL_ROLES)},
            default_path,
        )
    return default_path


def _decision_row(
    case_id: str, arm: str, rep: int, decision, retries: int = 0, retry_error_classes: Sequence[str] = ()
) -> dict[str, Any]:
    row = {
        "case_id": case_id,
        "arm": arm,
        "replicate": rep,
        "label": decision.label,
        "earliest_diagnostic_id": decision.earliest_diagnostic_id,
        "cited_ids": list(decision.cited_ids),
        "steps": decision.steps,
        "evidence_tokens": decision.evidence_tokens,
        "budget_tokens": TOKEN_CAP,
        "binding": decision.binding,
        "flagged": decision.flagged,
        "forced_hold_reasons": list(decision.forced_hold_reasons),
        "session_outcome": decision.session_outcome,
        "reviewer_session_outcome": decision.reviewer_session_outcome,
    }
    if retries:
        # Only a session that used a retry carries these; scoring ignores them.
        row["retries"] = retries
        row["retry_error_classes"] = list(retry_error_classes)
    return row


def _errored_row(
    case_id: str, arm: str, rep: int, exc: BaseException, retried: bool = False,
    retries: int = 0, retry_error_classes: Sequence[str] = (),
) -> dict[str, Any]:
    """An errored session's decision row: incomplete, never a correct decision.

    pilot.score scores session_outcome "error" as 0 and counts it per arm. Only the
    exception class name and a fixed-vocabulary error_kind (ProviderError.kind, else
    "other") are recorded (a message could carry provider text). error_class is the raw
    class name of the transport exception (ProviderError.exc_class) or of exc itself, and
    retried says whether the failing call had been retried once. Scoring ignores all three.
    """
    row = {
        "case_id": case_id,
        "arm": arm,
        "replicate": rep,
        "label": ESCALATE,
        "earliest_diagnostic_id": None,
        "cited_ids": [],
        "steps": 0,
        "evidence_tokens": 0,
        "budget_tokens": TOKEN_CAP,
        "binding": False,
        "flagged": False,
        "forced_hold_reasons": [],
        "session_outcome": SESSION_ERROR,
        "reviewer_session_outcome": SESSION_ERROR,
        "error": type(exc).__name__,
        "error_kind": _error_kind(exc),
        "error_class": _error_class(exc),
        "retried": retried,
    }
    if retries:
        row["retries"] = retries
        row["retry_error_classes"] = list(retry_error_classes)
    return row


_ERROR_KINDS = frozenset({"transport_not_sent", "transport", "parse", "key"})


def _error_kind(exc: BaseException) -> str:
    kind = getattr(exc, "kind", None)
    if isinstance(kind, str) and (kind in _ERROR_KINDS or re.fullmatch(r"http_[0-9]{3}", kind)):
        return kind
    return "other"


def _jsonl_append(path: Path, row: Mapping[str, Any]) -> None:
    line = json.dumps(dict(row), sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def run_pipeline(
    table: dict,
    out_dir: str | Path,
    sealed_dir: str | Path,
    *,
    reviewer_client_factory: Callable[[], ModelClient],
    ranker_client: ModelClient,
    guard: SpendGuard,
    runner: Runner,
    arms: Sequence[str] = ALL_ARMS,
    replicates: int = 1,
    manifest_path: str | Path | None = None,
    manifest: Mapping[str, Any] | None = None,
    live: bool = False,
    run_id: str | None = None,
    seed: int = 0,
    prices: Mapping[str, Any] | None = None,
    prompt_condition: str | None = None,
    skip_unused_ranker: bool = False,
    log_rationale: bool = False,
    record_prompt_hashes: bool = False,
    record_cell_seed: bool = False,
    run10_spend_record: str | Path | None = None,
    run10_cell: str | None = None,
    run10_init_spend_record: bool = False,
    run10_ceiling_path: str | Path | None = None,
) -> dict[str, Any]:
    """Run the full pilot pipeline and return a deterministic summary dict.

    Run 10 options are off by default. With none of them set the outputs match
    a0a392b1 (ranking always runs, reviewer_common.txt, no extra files or
    summary fields).
    """
    if isinstance(replicates, bool) or not isinstance(replicates, int) or replicates < 1 or replicates % 2 == 0:
        raise ValueError("replicates must be a positive odd integer")
    arm_list = tuple(arms)
    for arm_name in arm_list:
        if arm_name not in ARMS:
            raise ValueError(f"unknown arm: {arm_name!r}")
    if live and manifest is None:
        raise ManifestError("live mode requires a verified manifest")
    condition = prompt_condition or "baseline"
    if condition not in PROMPT_CONDITIONS:
        raise ValueError(
            "prompt condition must be 'baseline', 'fix', 'rule-only' or 'budget-only', "
            f"not {condition!r}"
        )
    run11 = run11_selected(prompt_condition=prompt_condition, run10_cell=run10_cell)
    if run11:
        check_run11_selection(
            prompt_condition=prompt_condition, run10_cell=run10_cell, arms=arm_list
        )
    reviewer_common_sha = None
    if prompt_condition is not None or record_prompt_hashes:
        reviewer_common_sha = sha256_bytes(load_reviewer_common(condition).encode("utf-8"))

    if live and run11:
        enforce_run11_live(
            spend_record=run10_spend_record,
            ceiling_path=run10_ceiling_path,
        )
        run10_ceiling_path = None
    elif live and run10_live_selected(
        prompt_condition=prompt_condition,
        run10_cell=run10_cell,
        run10_init_spend_record=run10_init_spend_record,
        run10_ceiling_path=run10_ceiling_path,
        run10_spend_record=run10_spend_record,
        # S8 N1: a live non-empty subset of {A, B} is run 10 whatever the replicate count,
        # so this direct-call backstop passes the arm list unconditionally. It refuses
        # before any client is built or called when there is no spend record. An arm list
        # that cannot be read fails closed (tuple(arms) above, or the selector's TypeError path).
        arms=arm_list,
        replicates=replicates,
    ):
        enforce_run10_live(
            spend_record=run10_spend_record,
            ceiling_path=run10_ceiling_path,
        )
        run10_ceiling_path = None

    run10_record = None
    if run10_spend_record is not None and run11:
        run10_record = begin_run11_cell(
            run10_spend_record,
            cell=run10_cell,
            init=run10_init_spend_record,
            ceiling_path=run10_ceiling_path,
            out_dir=out_dir,
        )
    elif run10_spend_record is not None:
        run10_record = begin_run10_cell(
            run10_spend_record,
            cell=run10_cell,
            init=run10_init_spend_record,
            ceiling_path=run10_ceiling_path,
            out_dir=out_dir,
        )

    out_path, sealed_path = Path(out_dir), Path(sealed_dir)
    start_spent_micro = guard.spent_micro
    incomplete: list[str] = []
    errored: list[str] = []
    stop_reason: str | None = None
    summary: dict[str, Any] | None = None
    run10_crash = True
    run10_ceiling_micro = None if run10_record is None else int(run10_record["ceiling_micro"])
    run10_prior_micro = 0 if run10_record is None else int(run10_record["spent_micro"])

    def _run10_spent_this_invocation() -> int:
        return guard.spent_micro - start_spent_micro

    def _run10_remaining_micro() -> int | None:
        if run10_ceiling_micro is None:
            return None
        return run10_ceiling_micro - run10_prior_micro - _run10_spent_this_invocation()

    def _run10_over() -> bool:
        remaining = _run10_remaining_micro()
        return remaining is not None and remaining <= 0

    def _run10_cannot_afford_session() -> bool:
        remaining = _run10_remaining_micro()
        return remaining is not None and remaining < guard.max_session_cost_micro

    def _run10_persist_before_call(reserved_micro: int) -> None:
        """N3: persist base + settled spend + this call's worst case before a paid-capable call.

        Raises on failure, so no call is made unless the worst case is on disk.
        """
        if run10_record is None:
            return
        persist_run10_in_progress(
            run10_spend_record, run10_record, cell=run10_cell or "", out_dir=out_path,
            settled_micro=max(0, _run10_spent_this_invocation()), reserved_micro=reserved_micro,
        )

    def _run10_persist_after_call() -> None:
        """N3: replace the worst case with the settled spend. A failure here is safe
        (the record keeps the higher worst-case value) and must not mask the call's outcome."""
        try:
            _run10_persist_before_call(0)
        except Exception:  # noqa: BLE001
            pass

    def _trip_run10() -> None:
        nonlocal stop_reason
        if stop_reason is None:
            stop_reason = "run10_ceiling"
        guard.aborted = True

    try:
        out_path.mkdir(parents=True, exist_ok=True)
        price_table = prices if prices is not None else load_prices()
        call_log = _CheckingCallLog(
            CallLog(out_path / "calls.jsonl", run_id=run_id, guard=guard), manifest, live,
            prices=price_table, overrides=guard.price_overrides,
        )
        cases = generate_to_dirs(table, out_path, sealed_path)

        skip_ranker = bool(skip_unused_ranker) and not any(ARMS[name].system1 for name in arm_list)
        ranked_by_case: dict[str, Any] = {}

        if not skip_ranker:
            guarded_ranker = _PerCallGuardedClient(
                ranker_client, guard, price_table, manifest, live,
                before_call=_run10_persist_before_call if run10_record is not None else None,
                after_call=_run10_persist_after_call if run10_record is not None else None,
            )
            for case in cases:
                if guard.aborted or _run10_over():
                    if _run10_over():
                        _trip_run10()
                    incomplete.append(f"rank:{case.case_id}")
                    continue
                items = load_evidence(case.bundle_dir)
                try:
                    ranked_by_case[case.case_id] = System1(guarded_ranker, call_log=call_log).rank(
                        case.case_id, items, bundle=case.bundle_dir
                    )
                except BudgetExceeded:
                    incomplete.append(f"rank:{case.case_id}")
                    break
                except System1Error:
                    # rank() documents that callers record this; the case's System 1 arms become incomplete.
                    incomplete.append(f"rank:{case.case_id}")
                finally:
                    if guarded_ranker.model_mismatch is not None:
                        raise guarded_ranker.model_mismatch
                if _run10_over():
                    _trip_run10()

        rows: list[dict[str, Any]] = []
        for case in cases:
            rank_result = ranked_by_case.get(case.case_id)
            for arm_name in arm_list:
                spec = ARMS[arm_name]
                if spec.system1 and rank_result is None:
                    incomplete.extend(f"{case.case_id}:{arm_name}:{r}" for r in range(replicates))
                    continue
                for rep in range(replicates):
                    if guard.aborted or _run10_over() or _run10_cannot_afford_session():
                        if _run10_over() or _run10_cannot_afford_session():
                            _trip_run10()
                        incomplete.append(f"{case.case_id}:{arm_name}:{rep}")
                        continue
                    res = guard.max_session_cost_micro
                    _run10_persist_before_call(res)
                    try:
                        token = guard.reserve_micro(res, "deepseek")
                    except BudgetExceeded:
                        incomplete.append(f"{case.case_id}:{arm_name}:{rep}")
                        continue
                    wrapped = _SessionGuardedClient(
                        reviewer_client_factory(), price_table, guard.price_overrides, res, manifest, live,
                        guard=guard, token=token,
                    )
                    cell_seed_sha256 = sha256_hex([seed, case.case_id, arm_name, rep])
                    cseed = int(cell_seed_sha256[:16], 16)
                    rng = random.Random(cseed)
                    ctx = RunContext(
                        session=new_session("reviewer", case.case_id, arm_name, rep, rng),
                        call_log=call_log,
                        order_seed=cseed,
                        workdir=out_path / "work" / case.case_id / arm_name / f"rep_{rep}",
                        session_factory=lambda role, _c=case.case_id, _a=arm_name, _r=rep, _g=rng: new_session(role, _c, _a, _r, _g),
                        prompt_condition=condition,
                    )
                    cell = f"{case.case_id}:{arm_name}:{rep}"
                    wrapped.bind_call_log(call_log, case.case_id, arm_name, rep)
                    try:
                        decision = spec.run(case.bundle_dir, rank_result, wrapped, runner, ctx)
                    except BudgetExceeded:
                        # PIPE-4 spend stop (guard is now aborted): this session and every
                        # later one are incomplete, so the run is not scored.
                        guard.aborted = True
                        incomplete.append(cell)
                        continue
                    except FATAL_SESSION_ERRORS:
                        raise  # safety stop: abort the run fail-closed (spend settled below)
                    except Exception as exc:  # noqa: BLE001 - one errored session does not abort the run
                        if wrapped.model_mismatch is not None:
                            raise wrapped.model_mismatch from exc
                        errored.append(cell)
                        rows.append(
                            _errored_row(
                                case.case_id, arm_name, rep, exc, wrapped.last_call_retried,
                                wrapped.retries, wrapped.retry_error_classes,
                            )
                        )
                        continue
                    finally:
                        guard.settle_micro(token, wrapped.charged_micro)
                        _run10_persist_after_call()
                    if wrapped.model_mismatch is not None:
                        raise wrapped.model_mismatch
                    row = _decision_row(
                        case.case_id, arm_name, rep, decision, wrapped.retries, wrapped.retry_error_classes
                    )
                    if record_cell_seed:
                        row["cell_seed_sha256"] = cell_seed_sha256
                        row["temperature_0_may_ignore_seed"] = True
                    rows.append(row)
                    if log_rationale:
                        _jsonl_append(
                            out_path / "rationale.jsonl",
                            redact_obj(
                                {
                                    "arm": arm_name,
                                    "case_id": case.case_id,
                                    "cell_seed_sha256": cell_seed_sha256,
                                    "opened_item_ids": [redact(item_id) for item_id in decision.opened_item_ids],
                                    "opened_items": [
                                        {"id": redact(item_id), "ok": ok} for item_id, ok in wrapped.opened_items
                                    ],
                                    "prompt_condition": condition,
                                    "rationale": redact(decision.raw_answer),
                                    "replicate": rep,
                                    "temperature_0_may_ignore_seed": True,
                                }
                            ),
                        )
                    if record_prompt_hashes:
                        _jsonl_append(
                            out_path / "prompt_hashes.jsonl",
                            {
                                "arm": arm_name,
                                "case_id": case.case_id,
                                "prompt_condition": condition,
                                "replicate": rep,
                                "reviewer_common_sha256": reviewer_common_sha,
                                "system_body_sha256": decision.system_body_sha256,
                                "system_prompt_sha256": decision.system_prompt_sha256,
                            },
                        )
                    if _run10_over():
                        _trip_run10()

        decisions_path = out_path / "decisions.jsonl"
        with open(decisions_path, "w", encoding="utf-8") as fh:
            for row in rows:
                fh.write(json.dumps(row, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False) + "\n")

        decisions_sha = seal_decisions(_ensure_manifest_path(out_path, manifest_path), decisions_path)
        truth = {c.case_id: json.loads((sealed_path / f"{c.case_id}.truth.json").read_bytes().decode("utf-8")) for c in cases}
        loaded_rows = load_decisions(decisions_path)
        score_summary = score(loaded_rows, truth, k=replicates) if not incomplete else None
        summary = {
            "cases": len(cases), "arms": list(arm_list), "replicates": replicates,
            "decisions": len(loaded_rows), "decisions_sha256": decisions_sha,
            "incomplete": incomplete, "errored": errored, "spend_usd": guard.spent_usd, "score": score_summary,
            # Owner rulings: arm D and C-shuf are exploratory, never confirmatory.
            "exploratory_arms": [a for a in arm_list if a in EXPLORATORY_ARMS],
        }
        if prompt_condition is not None:
            summary["prompt_condition"] = condition
            summary["reviewer_common_sha256"] = reviewer_common_sha
        if skip_ranker:
            summary["ranker_skipped"] = True
        if stop_reason is not None:
            summary["stop_reason"] = stop_reason
        run10_crash = False
        return summary
    finally:
        if run10_record is not None:
            cell_spend = max(0, guard.spent_micro - start_spent_micro)
            try:
                updated = finish_run10_cell(
                    run10_spend_record,
                    run10_record,
                    cell=run10_cell or "",
                    spent_micro=cell_spend,
                    out_dir=out_path,
                    incomplete=run10_crash or bool(incomplete),
                    stop_reason=(stop_reason if not run10_crash else (stop_reason or "cell_crash")),
                )
            except Exception:
                if not run10_crash:
                    raise
            else:
                if summary is not None:
                    summary["run10_cell"] = run10_cell
                    summary["run10_spent_usd"] = updated["spent_usd"]
