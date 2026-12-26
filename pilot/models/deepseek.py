"""DeepSeek chat-completions adapter (brief MPE-V32-L3 §4.2). Offline in Phase 1.

DeepSeekClient(transport, api_key_provider) turns a Request into an
OpenAI-format chat-completions body, sends it through the injected transport
with capped exponential backoff on 429/5xx (honouring Retry-After), and parses
text, tool calls, the returned model string and the usage split.

The default transport and default key provider both raise LiveCallRefused. This
package contains no network transport at all: in Phase 1 there is no path from a
DeepSeekClient to the network. A live run needs pilot.live.assert_live() to pass
and a transport and key provider injected by the Phase 2 runner (out of scope).
"""

from __future__ import annotations

import json
import time
from typing import Any, Callable, Mapping

from pilot.canonical import canonical_bytes, sha256_bytes
from pilot.models.base import (
    LiveCallRefused,
    ProviderError,
    Request,
    Response,
    ToolCall,
    Transport,
    Usage,
    post_with_retries,
    usage_int,
)
from pilot.models.redact import Redactor

PROVIDER = "deepseek"
KEY_ENV_NAME = "DEEPSEEK_API_KEY"  # the name only; this module never reads its value

# Every value below is UNVERIFIED until G7 (brief §3 UNKNOWN): model id, base URL,
# the thinking-mode request mapping and the usage field names.
DEEPSEEK_API = {
    "status": "UNVERIFIED until G7",
    "base_url": "https://api.deepseek.com",
    "chat_path": "/chat/completions",
    "model_id": "deepseek-flash",
    # Request field and values used to select thinking / non-thinking mode.
    "thinking_field": "thinking",
    "thinking_on": {"type": "enabled"},
    "thinking_off": {"type": "disabled"},
    # Usage fields (DeepSeek public docs, unverified).
    "usage_cache_hit": "prompt_cache_hit_tokens",
    "usage_cache_miss": "prompt_cache_miss_tokens",
    "usage_output": "completion_tokens",
}

RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})
MAX_RETRIES = 4
BACKOFF_BASE_S = 1.0
BACKOFF_CAP_S = 30.0
MAX_RETRY_AFTER_S = 60.0
TIMEOUT_S = 60.0


def refusing_transport(method: str, url: str, headers: Mapping[str, str], body: bytes, timeout: float):
    """Default transport: always refuses. Phase 1 has no live transport."""
    raise LiveCallRefused(
        "DeepSeek transport refused: Phase 1 has no live transport. A live call needs --live, "
        "MPE_LIVE=1 and a hash-verified budget file (pilot.live.assert_live) plus a transport "
        "injected by the Phase 2 runner."
    )


def refusing_key_provider() -> str:
    """Default key provider: always refuses and never reads the environment."""
    raise LiveCallRefused(f"DeepSeek key refused: {KEY_ENV_NAME} is not read in Phase 1.")


def _message_to_openai(m) -> dict:
    out: dict[str, Any] = {"role": m.role, "content": m.content}
    if m.role == "assistant" and m.tool_calls:
        out["tool_calls"] = [
            {"id": tc.id, "type": "function", "function": {"name": tc.name, "arguments": tc.arguments_json}}
            for tc in m.tool_calls
        ]
    if m.role == "tool":
        out["tool_call_id"] = m.tool_call_id
    return out


def build_body(req: Request) -> dict:
    """The OpenAI-format request body for one Request."""
    body: dict[str, Any] = {
        "model": req.model,
        "messages": [_message_to_openai(m) for m in req.messages],
        "temperature": req.temperature,
        "max_tokens": req.max_tokens,
        "user": req.user_id,
        "stream": False,
        DEEPSEEK_API["thinking_field"]: dict(
            DEEPSEEK_API["thinking_on"] if req.thinking_mode else DEEPSEEK_API["thinking_off"]
        ),
    }
    if req.tools:
        body["tools"] = [
            {
                "type": "function",
                "function": {"name": t.name, "description": t.description, "parameters": t.parameters()},
            }
            for t in req.tools
        ]
    if req.seed is not None:
        body["seed"] = req.seed
    if req.response_format is not None:
        body["response_format"] = {"type": req.response_format}
    return body


def parse_response(raw: bytes, status: int, attempts: int, latency_ms: int, redactor: Callable[[str], str]) -> Response:
    try:
        data = json.loads(raw.decode("utf-8"))
        message = data["choices"][0]["message"]
    except (ValueError, KeyError, IndexError, TypeError, UnicodeDecodeError) as exc:
        raise ProviderError(redactor(f"unparseable DeepSeek response: {type(exc).__name__}"), status=status, kind="parse") from None
    tool_calls = []
    for tc in message.get("tool_calls") or ():
        fn = tc.get("function") or {}
        args = fn.get("arguments")
        if not isinstance(args, str):
            args = json.dumps(args, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        tool_calls.append(ToolCall(id=str(tc.get("id")), name=str(fn.get("name")), arguments_json=args))
    usage = data.get("usage")
    usage = usage if isinstance(usage, dict) else {}
    # Missing, null or malformed usage fields are never silently read as 0: the
    # response is flagged and the spend guard charges the session reservation.
    hit = usage_int(usage.get(DEEPSEEK_API["usage_cache_hit"]))
    miss = usage_int(usage.get(DEEPSEEK_API["usage_cache_miss"]))
    out = usage_int(usage.get(DEEPSEEK_API["usage_output"]))
    usage_estimated = hit is None or miss is None or out is None
    return Response(
        text=message.get("content"),
        tool_calls=tuple(tool_calls),
        returned_model=data.get("model"),
        usage=Usage(
            cache_hit_input=hit or 0,
            cache_miss_input=miss or 0,
            output=out or 0,
        ),
        latency_ms=latency_ms,
        status=status,
        attempts=attempts,
        raw_sha256=sha256_bytes(raw),
        usage_estimated=usage_estimated,
    )


class DeepSeekClient:
    def __init__(
        self,
        transport: Transport | None = None,
        api_key_provider: Callable[[], str] | None = None,
        *,
        base_url: str = DEEPSEEK_API["base_url"],
        sleep: Callable[[float], Any] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        max_retries: int = MAX_RETRIES,
        timeout: float = TIMEOUT_S,
    ):
        self.transport = transport if transport is not None else refusing_transport
        self.api_key_provider = api_key_provider if api_key_provider is not None else refusing_key_provider
        self.url = base_url.rstrip("/") + DEEPSEEK_API["chat_path"]
        self.sleep = sleep
        self.clock = clock
        self.max_retries = max_retries
        self.timeout = timeout

    def complete(self, req: Request) -> Response:
        if req.provider != PROVIDER:
            raise ValueError(f"DeepSeekClient cannot serve provider {req.provider!r}")
        redactor = Redactor()
        try:
            key = self.api_key_provider()
        except LiveCallRefused:
            raise
        except Exception as exc:  # noqa: BLE001
            raise ProviderError(f"key provider failed: {type(exc).__name__}", kind="key") from None
        redactor.add(key)
        headers = {"Authorization": "Bearer " + key, "Content-Type": "application/json"}
        body = canonical_bytes(build_body(req))
        status, _rheaders, raw, attempts, latency_ms = post_with_retries(
            self.transport,
            self.url,
            headers,
            body,
            timeout=self.timeout,
            retry_statuses=RETRY_STATUSES,
            max_retries=self.max_retries,
            backoff_base=BACKOFF_BASE_S,
            backoff_cap=BACKOFF_CAP_S,
            max_retry_after=MAX_RETRY_AFTER_S,
            sleep=self.sleep,
            clock=self.clock,
            redactor=redactor,
        )
        return parse_response(raw, status, attempts, latency_ms, redactor)
