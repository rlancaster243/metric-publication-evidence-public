"""calls.jsonl writer (v1 plan :58; brief MPE-V32-L3 §4.6).

One JSON line per call with exactly the v1 fields plus request_sha256,
usage_estimated and overrides_sha256. Never
writes message bodies, keys or headers; every string field passes through redact.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable, Mapping

from pilot.canonical import sha256_bytes, sha256_hex
from pilot.models.base import Request, Response, SessionContext, Usage
from pilot.models.redact import redact_obj
from pilot.spend import overrides_sha256 as _overrides_sha256

CALL_FIELDS = (
    "run_id",
    "session_id",
    "case_id",
    "arm",
    "replicate",
    "role",
    "provider",
    "requested_model",
    "returned_model",
    "temperature",
    "seed",
    "max_tokens",
    "thinking_mode",
    "system_prompt_sha256",
    "messages_sha256",
    "tools_sha256",
    "tool_names",
    "usage",
    "cost_usd",
    "latency_ms",
    "attempts",
    "http_status",
    "request_sha256",
    "usage_estimated",
    "overrides_sha256",
)


def call_record(
    run_id: str | None,
    ctx: SessionContext,
    req: Request,
    resp: Response,
    cost_usd: float | None,
    overrides_sha256: str | None = None,
) -> dict:
    system = next((m.content for m in req.messages if m.role == "system"), None)
    return {
        "run_id": run_id,
        "session_id": ctx.session_id,
        "case_id": ctx.case_id,
        "arm": ctx.arm,
        "replicate": ctx.replicate,
        "role": req.role,
        "provider": req.provider,
        "requested_model": req.model,
        "returned_model": resp.returned_model,
        "temperature": req.temperature,
        "seed": req.seed,
        "max_tokens": req.max_tokens,
        "thinking_mode": req.thinking_mode,
        "system_prompt_sha256": sha256_bytes(system.encode("utf-8")) if system is not None else None,
        "messages_sha256": sha256_hex([m.to_dict() for m in req.messages]),
        "tools_sha256": sha256_hex([t.to_dict() for t in req.tools]),
        "tool_names": [t.name for t in req.tools],
        "usage": resp.usage.to_dict(),
        "cost_usd": cost_usd,
        "latency_ms": resp.latency_ms,
        "attempts": resp.attempts,
        "http_status": resp.status,
        "request_sha256": req.request_sha256(),
        "usage_estimated": resp.usage_estimated,
        "overrides_sha256": overrides_sha256 if overrides_sha256 is not None else _overrides_sha256(None),
    }


class CallLog:
    def __init__(
        self,
        path: str | Path,
        run_id: str | None = None,
        secrets: Iterable[str] = (),
        price_overrides: Mapping[str, Any] | None = None,
        guard: Any = None,
    ):
        self.path = Path(path)
        self.run_id = run_id
        self._secrets = tuple(secrets)
        # Logged on every call so a run's price overrides are auditable (the
        # price_table_sha256 in the budget does not cover them).
        # With a SpendGuard, the hash comes from the guard's overrides, the ones pricing used.
        if guard is not None:
            if price_overrides is not None:
                raise ValueError("pass price_overrides or guard, not both")
            self.overrides_sha256 = guard.overrides_sha256
        else:
            self.overrides_sha256 = _overrides_sha256(price_overrides)

    def write(
        self,
        ctx: SessionContext,
        req: Request,
        resp: Response,
        cost_usd: float | None,
        failure: str | None = None,
        extra: Mapping[str, Any] | None = None,
    ) -> dict:
        record = call_record(self.run_id, ctx, req, resp, cost_usd, self.overrides_sha256)
        if failure is not None:
            # Only a failed (but paid) call carries this field, e.g. a returned-model
            # mismatch; ordinary rows keep exactly CALL_FIELDS.
            record["failure"] = failure
        if extra:
            # Only a retried call carries these (retry_attempt, retry_error_class).
            record.update(extra)
        return self._emit(record)

    def write_failed_attempt(
        self,
        ctx: SessionContext,
        req: Request,
        cost_usd: float | None,
        failure: str,
        retry_attempt: int,
        error_class: str | None,
        retried: bool = False,
    ) -> dict:
        """Row for an attempt that failed after the request was sent (it may have been billed).

        There is no response: usage is zeros with usage_estimated true, and cost_usd is
        the charge the spend guard took for the attempt.

        On these rows attempts (1), latency_ms (0) and http_status (None) are placeholders,
        not measurements: the row stands for one guarded-client attempt, which may contain
        several unbilled RequestNotSent resends or 429/5xx resends inside post_with_retries.
        """
        resp = Response(
            text=None, tool_calls=(), returned_model=None, usage=Usage(0, 0, 0), latency_ms=0,
            status=None, attempts=1, raw_sha256="", usage_estimated=True,
        )
        record = call_record(self.run_id, ctx, req, resp, cost_usd, self.overrides_sha256)
        record.update({"failure": failure, "retry_attempt": retry_attempt, "error_class": error_class,
                       "retried": retried})
        return self._emit(record)

    def _emit(self, record: dict) -> dict:
        record = redact_obj(record, self._secrets)
        line = json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
        return record
