"""Model-client interface shared by the pilot (plan v3.3 §a; brief MPE-V32-L3 §4.1).

L4 builds on the names and fields in this module. Keep them stable.

request_sha256 is the SHA-256 of the canonical JSON of the full request: provider
plus the nine keyed fields of plan §a :88 (messages, tools, model, temperature,
seed, max_tokens, thinking_mode, response_format, user_id). role and session_id
are bookkeeping only and are not part of the key.
"""

from __future__ import annotations

import json
import math
import uuid
from dataclasses import dataclass
from typing import Any, Callable, Mapping, Protocol

from pilot.canonical import sha256_hex

MESSAGE_ROLES = ("system", "user", "assistant", "tool")
PROVIDERS = ("deepseek", "gemini-decision", "mock")


class CassetteMiss(Exception):
    """Replay found no cassette for a request, or the stored request differs. Never falls back to live."""


class LiveCallRefused(Exception):
    """A live model call was attempted without every live switch, or in Phase 1 at all."""


class BudgetExceeded(Exception):
    """A spend reservation would cross a threshold. Sticky: the guard stays aborted."""


class ProviderError(Exception):
    """A provider returned an error or the transport failed. Messages are redacted.

    kind is a fixed-vocabulary failure class (transport_not_sent, transport,
    http_<status>, parse, key) or None; it never carries provider text.
    exc_class is, for the two transport kinds, the raw exception class name
    (type(exc).__name__, never its message); None otherwise.
    """

    def __init__(
        self,
        message: str,
        status: int | None = None,
        retry_after: float | None = None,
        *,
        kind: str | None = None,
        exc_class: str | None = None,
    ):
        super().__init__(message)
        self.status = status
        self.retry_after = retry_after
        self.kind = kind
        self.exc_class = exc_class


class RequestNotSent(Exception):
    """The transport could not deliver the request, so the provider cannot have billed it."""


class RateLimited(ProviderError):
    """HTTP 429 still returned after the client's own retries ran out."""


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments_json: str

    def to_dict(self) -> dict:
        return {"id": self.id, "name": self.name, "arguments_json": self.arguments_json}

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "ToolCall":
        return cls(id=d["id"], name=d["name"], arguments_json=d["arguments_json"])


@dataclass(frozen=True)
class Message:
    role: str
    content: str
    tool_call_id: str | None = None
    tool_calls: tuple[ToolCall, ...] = ()

    def __post_init__(self) -> None:
        if self.role not in MESSAGE_ROLES:
            raise ValueError(f"unknown message role: {self.role!r}")
        if not isinstance(self.content, str):
            raise TypeError("Message.content must be a str")
        object.__setattr__(self, "tool_calls", tuple(self.tool_calls))

    def to_dict(self) -> dict:
        return {
            "role": self.role,
            "content": self.content,
            "tool_call_id": self.tool_call_id,
            "tool_calls": [tc.to_dict() for tc in self.tool_calls],
        }


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters_json: str  # JSON Schema text; canonicalised in to_dict()

    def __post_init__(self) -> None:
        # Fail early on schema text that is not JSON.
        _strict_json_loads(self.parameters_json)

    def parameters(self) -> Any:
        return _strict_json_loads(self.parameters_json)

    def to_dict(self) -> dict:
        return {"name": self.name, "description": self.description, "parameters": self.parameters()}


@dataclass(frozen=True)
class Request:
    provider: str
    model: str
    messages: tuple[Message, ...]
    tools: tuple[ToolSpec, ...]
    temperature: float
    seed: int | None
    max_tokens: int
    thinking_mode: bool
    response_format: str | None
    user_id: str
    role: str
    session_id: str

    def __post_init__(self) -> None:
        if self.provider not in PROVIDERS:
            raise ValueError(f"unknown provider: {self.provider!r}")
        object.__setattr__(self, "messages", tuple(self.messages))
        object.__setattr__(self, "tools", tuple(self.tools))
        if isinstance(self.temperature, bool) or not isinstance(self.temperature, (int, float)):
            raise TypeError("temperature must be a number")
        temp = float(self.temperature)
        if not math.isfinite(temp):
            raise ValueError("temperature must be finite")
        # 0 and 0.0 must key the same cassette.
        object.__setattr__(self, "temperature", temp)
        if self.seed is not None and (isinstance(self.seed, bool) or not isinstance(self.seed, int)):
            raise TypeError("seed must be an int or None")
        if isinstance(self.max_tokens, bool) or not isinstance(self.max_tokens, int) or self.max_tokens < 0:
            raise ValueError("max_tokens must be a non-negative int")
        if not isinstance(self.thinking_mode, bool):
            raise TypeError("thinking_mode must be a bool")
        if self.response_format is not None and not isinstance(self.response_format, str):
            raise TypeError("response_format must be a str or None")
        if not isinstance(self.user_id, str):
            raise TypeError("user_id must be a str")

    def canonical(self) -> dict:
        return {
            "provider": self.provider,
            "model": self.model,
            "messages": [m.to_dict() for m in self.messages],
            "tools": [t.to_dict() for t in self.tools],
            "temperature": self.temperature,
            "seed": self.seed,
            "max_tokens": self.max_tokens,
            "thinking_mode": self.thinking_mode,
            "response_format": self.response_format,
            "user_id": self.user_id,
        }

    def request_sha256(self) -> str:
        return sha256_hex(self.canonical())


@dataclass(frozen=True)
class Usage:
    cache_hit_input: int
    cache_miss_input: int
    output: int

    def to_dict(self) -> dict:
        return {
            "cache_hit_input": self.cache_hit_input,
            "cache_miss_input": self.cache_miss_input,
            "output": self.output,
        }

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "Usage":
        return cls(
            cache_hit_input=int(d["cache_hit_input"]),
            cache_miss_input=int(d["cache_miss_input"]),
            output=int(d["output"]),
        )


@dataclass(frozen=True)
class Response:
    text: str | None
    tool_calls: tuple[ToolCall, ...]
    returned_model: str | None
    usage: Usage
    latency_ms: int
    status: int | None
    attempts: int
    raw_sha256: str
    # True when the provider's usage block was absent or incomplete: the usage
    # numbers are then not trustworthy and the spend guard charges the full
    # session reservation instead.
    usage_estimated: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "tool_calls", tuple(self.tool_calls))

    def to_dict(self) -> dict:
        return {
            "text": self.text,
            "tool_calls": [tc.to_dict() for tc in self.tool_calls],
            "returned_model": self.returned_model,
            "usage": self.usage.to_dict(),
            "latency_ms": self.latency_ms,
            "status": self.status,
            "attempts": self.attempts,
            "raw_sha256": self.raw_sha256,
            "usage_estimated": self.usage_estimated,
        }

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "Response":
        return cls(
            text=d["text"],
            tool_calls=tuple(ToolCall.from_dict(tc) for tc in d["tool_calls"]),
            returned_model=d["returned_model"],
            usage=Usage.from_dict(d["usage"]),
            latency_ms=int(d["latency_ms"]),
            status=d["status"],
            attempts=int(d["attempts"]),
            raw_sha256=d["raw_sha256"],
            usage_estimated=bool(d.get("usage_estimated", False)),
        )


class ModelClient(Protocol):
    def complete(self, req: Request) -> Response: ...


@dataclass(frozen=True)
class SessionContext:
    session_id: str
    session_nonce: str
    user_id: str
    # Bookkeeping copied from new_session() for calls.jsonl; optional so L4 may
    # build a context from the first three fields alone.
    role: str | None = None
    case_id: str | None = None
    arm: str | None = None
    replicate: int | None = None


def _uuid4_from(rng: Any) -> str:
    return str(uuid.UUID(int=rng.getrandbits(128), version=4))


def new_session(role: str, case_id: str, arm: str, replicate: int, rng: Any) -> SessionContext:
    """Start a session. nonce, session_id and user_id are UUIDv4 strings drawn from the injected RNG."""
    nonce = _uuid4_from(rng)
    session_id = "s-" + _uuid4_from(rng)
    user_id = "u-" + _uuid4_from(rng)
    return SessionContext(
        session_id=session_id,
        session_nonce=nonce,
        user_id=user_id,
        role=role,
        case_id=case_id,
        arm=arm,
        replicate=replicate,
    )


def system_prompt(nonce: str, body: str) -> str:
    """The per-session nonce is the first bytes of the system prompt (plan §b)."""
    return nonce + "\n" + body


# ---------------------------------------------------------------------------
# Transport plumbing shared by the provider adapters (no network here).
#
# A transport is a callable (method, url, headers, body_bytes, timeout_s) ->
# (status, response_headers, response_body_bytes). Every default transport in
# this package refuses; tests inject fakes.
# ---------------------------------------------------------------------------

Transport = Callable[[str, str, Mapping[str, str], bytes, float], tuple[int, Mapping[str, str], bytes]]


def _strict_json_loads(text: str) -> Any:
    def _refuse(const: str) -> Any:
        raise ValueError(f"non-finite JSON constant refused: {const}")

    return json.loads(text, parse_constant=_refuse)


def usage_int(value: Any) -> int | None:
    """A usage token count as a non-negative int, or None if absent, null or malformed."""
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def parse_retry_after(headers: Mapping[str, str] | None) -> float | None:
    """Seconds from a Retry-After header (numeric form only); None if absent or invalid."""
    if not headers:
        return None
    for k, v in headers.items():
        if str(k).lower() == "retry-after":
            try:
                secs = float(str(v).strip())
            except ValueError:
                return None
            if math.isfinite(secs) and secs >= 0:
                return secs
            return None
    return None


def post_with_retries(
    transport: Transport,
    url: str,
    headers: Mapping[str, str],
    body: bytes,
    *,
    timeout: float,
    retry_statuses: frozenset[int],
    max_retries: int,
    backoff_base: float,
    backoff_cap: float,
    max_retry_after: float,
    sleep: Callable[[float], Any],
    clock: Callable[[], float],
    redactor: Callable[[str], str],
) -> tuple[int, Mapping[str, str], bytes, int, int]:
    """POST with capped exponential backoff honouring Retry-After.

    Returns (status, headers, body, attempts, latency_ms of the final attempt).
    Raises RateLimited / ProviderError for non-200 after retries, re-raises
    LiveCallRefused, and redacts every message it raises. A RequestNotSent from the
    transport is retried with the same backoff and max_retries budget as a
    retryable status; any other transport exception fails on the first attempt.
    """
    attempts = 0
    while True:
        attempts += 1
        started = clock()
        try:
            status, rheaders, rbody = transport("POST", url, headers, body, timeout)
        except LiveCallRefused as exc:
            raise LiveCallRefused(redactor(str(exc))) from None
        except RequestNotSent as exc:
            # Never reached the provider, so never billed: retried like a retryable status.
            # Unsent failures that cannot succeed (bad TLS cert, unknown DNS name) are retried too; never billed, only wall time.
            if attempts <= max_retries:
                sleep(min(backoff_cap, backoff_base * (2 ** (attempts - 1))))
                continue
            raise ProviderError(
                redactor(f"transport error: {type(exc).__name__}: {exc}"),
                kind="transport_not_sent", exc_class=type(exc).__name__,
            ) from None
        except Exception as exc:  # noqa: BLE001 - wrapped and redacted
            # Response-phase failure: the request may have been billed, so it is not retried here;
            # pipeline._SessionGuardedClient may retry it once and charge its worst case.
            raise ProviderError(
                redactor(f"transport error: {type(exc).__name__}: {exc}"), kind="transport",
                exc_class=type(exc).__name__,
            ) from None
        latency_ms = int(round((clock() - started) * 1000))
        if status in retry_statuses and attempts <= max_retries:
            ra = parse_retry_after(rheaders)
            if ra is not None:
                delay = min(ra, max_retry_after)
            else:
                delay = min(backoff_cap, backoff_base * (2 ** (attempts - 1)))
            sleep(delay)
            continue
        if status == 200:
            return status, rheaders, rbody, attempts, latency_ms
        excerpt = redactor(bytes(rbody or b"").decode("utf-8", errors="replace"))[:300]
        message = f"HTTP {status} after {attempts} attempt(s): {excerpt}"
        if status == 429:
            raise RateLimited(message, status=status, retry_after=parse_retry_after(rheaders), kind=f"http_{status}")
        raise ProviderError(message, status=status, kind=f"http_{status}")
