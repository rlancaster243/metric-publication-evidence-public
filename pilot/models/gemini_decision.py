"""Gemini decision-API adapter: a port of decide.py's call() only (brief MPE-V32-L3 §4.2).

Constants are non-secret configuration values mirrored from the reference decision-engine adapter.
(brief §3). The high-level decide() is not ported.

Mapping onto Request (documented and tested):
  provider        = "gemini-decision"
  model           = MODEL
  messages        = (Message("user", <input text>),)
  tools           = ()
  temperature     = 0.0, seed = None, thinking_mode = False
  max_tokens      = 0 (the decision API takes no max_tokens; 0 is recorded for keying)
  response_format = "decisions:" + sha256_hex(questions)
The questions object itself is registered with the client (register_questions)
and stored inside the cassette under "questions" (cassette_extra).

Response parsing follows the official docs (https://ai.google.dev/api/decisions)
and observed real responses: {"answers": {...}, "usage": {"total_tokens",
"total_input_tokens", "input_tokens_by_modality", "total_output_tokens"},
"prompt_feedback": null-or-object}. Usage is read from total_input_tokens and
total_output_tokens. The response does not echo the model, so returned_model is
the response's "model" key if present, otherwise req.model (the pinned id sent
in the request body, which the API serves or rejects with an error). calls.jsonl
therefore records the requested pin as returned_model for Gemini, and it is not
independent evidence of the served model.

Default transport and key provider refuse. No module here reads a key value.
"""

from __future__ import annotations

import json
import re
import time
from typing import Any, Callable, Mapping

from pilot.canonical import canonical_bytes, sha256_bytes, sha256_hex
from pilot.models.base import (
    LiveCallRefused,
    Message,
    ProviderError,
    Request,
    Response,
    Transport,
    Usage,
    post_with_retries,
    usage_int,
)
from pilot.models.redact import Redactor

PROVIDER = "gemini-decision"
MODEL = "gemini-decision-1"
ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/decisions"
KEY_ENV_NAME = "GEMINI_API_KEY"  # the name only; never read here
KEY_HEADER = "x-goog-api-key"
KEY_PATTERN = re.compile(r"AIza[0-9A-Za-z_\-]{20,}")
QUESTION_KEY = re.compile(r"\A[A-Za-z0-9_-]{1,64}\Z")
MIN_QUESTIONS = 1
MAX_QUESTIONS = 1000
QUESTION_TYPES = ("score", "choice")
PRICE_PER_M_INPUT = 0.10
TOKEN_CEILING = 50_000
TIMEOUT_S = 30.0
MAX_RETRIES = 4
RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})
BACKOFF_BASE_S = 1.0
BACKOFF_CAP_S = 30.0
MAX_RETRY_AFTER_S = 60.0
RESPONSE_FORMAT_PREFIX = "decisions:"


def refusing_transport(method: str, url: str, headers: Mapping[str, str], body: bytes, timeout: float):
    """Default transport: always refuses. Phase 1 has no live transport."""
    raise LiveCallRefused(
        "Gemini decision transport refused: Phase 1 has no live transport. A live call needs --live, "
        "MPE_LIVE=1 and a hash-verified budget file (pilot.live.assert_live) plus a transport "
        "injected by the Phase 2 runner."
    )


def refusing_key_provider() -> str:
    raise LiveCallRefused(f"Gemini key refused: {KEY_ENV_NAME} is not read in Phase 1.")


def validate_questions(questions: Any) -> None:
    if not isinstance(questions, dict):
        raise ValueError("questions must be an object")
    if not (MIN_QUESTIONS <= len(questions) <= MAX_QUESTIONS):
        raise ValueError(f"questions must hold {MIN_QUESTIONS}-{MAX_QUESTIONS} entries")
    for key, q in questions.items():
        if not isinstance(key, str) or not QUESTION_KEY.fullmatch(key):
            raise ValueError(f"bad question key: {key!r}")
        if not isinstance(q, dict):
            raise ValueError(f"question {key} must be an object")
        if q.get("type") not in QUESTION_TYPES:
            raise ValueError(f"question {key} type must be one of {QUESTION_TYPES}")
        if not isinstance(q.get("instructions"), str):
            raise ValueError(f"question {key} needs string instructions")
        if not isinstance(q.get("criteria"), (list, dict)):
            raise ValueError(f"question {key} criteria must be a list or an object")


def estimate_tokens(input_text: Any, questions: Mapping[str, Any]) -> int:
    """decide.py's estimate, both dumps with ensure_ascii=False and default separators."""
    return int(
        (len(json.dumps(input_text, ensure_ascii=False)) + len(json.dumps(questions, ensure_ascii=False))) / 3.5
    ) + 16 * len(questions)


def response_format_for(questions: Mapping[str, Any]) -> str:
    return RESPONSE_FORMAT_PREFIX + sha256_hex(questions)


def build_request(input_text: str, questions: Mapping[str, Any], *, user_id: str, role: str, session_id: str) -> Request:
    validate_questions(questions)
    return Request(
        provider=PROVIDER,
        model=MODEL,
        messages=(Message("user", input_text),),
        tools=(),
        temperature=0.0,
        seed=None,
        max_tokens=0,
        thinking_mode=False,
        response_format=response_format_for(questions),
        user_id=user_id,
        role=role,
        session_id=session_id,
    )


def build_body(model: str, input_text: str, questions: Mapping[str, Any]) -> dict:
    return {"model": model, "input": input_text, "questions": questions}


class GeminiDecisionClient:
    def __init__(
        self,
        transport: Transport | None = None,
        api_key_provider: Callable[[], str] | None = None,
        *,
        endpoint: str = ENDPOINT,
        sleep: Callable[[float], Any] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        max_retries: int = MAX_RETRIES,
        timeout: float = TIMEOUT_S,
    ):
        self.transport = transport if transport is not None else refusing_transport
        self.api_key_provider = api_key_provider if api_key_provider is not None else refusing_key_provider
        self.endpoint = endpoint
        self.sleep = sleep
        self.clock = clock
        self.max_retries = max_retries
        self.timeout = timeout
        self._questions: dict[str, dict] = {}

    def register_questions(self, questions: Mapping[str, Any]) -> str:
        """Remember a questions object; returns the response_format string that keys it."""
        validate_questions(questions)
        fmt = response_format_for(questions)
        # Store a canonical copy so later mutation by the caller cannot change it.
        self._questions[fmt] = json.loads(canonical_bytes(questions).decode("utf-8"))
        return fmt

    def questions_for(self, req: Request) -> dict:
        fmt = req.response_format
        if not isinstance(fmt, str) or not fmt.startswith(RESPONSE_FORMAT_PREFIX):
            raise ValueError("gemini-decision request needs response_format 'decisions:<sha256>'")
        if fmt not in self._questions:
            raise ValueError("questions for this response_format were not registered")
        return self._questions[fmt]

    def cassette_extra(self, req: Request) -> dict:
        """For RecordingClient(extra=...): stores the questions object in the cassette."""
        return {"questions": self.questions_for(req)}

    def complete(self, req: Request) -> Response:
        if req.provider != PROVIDER:
            raise ValueError(f"GeminiDecisionClient cannot serve provider {req.provider!r}")
        if len(req.messages) != 1 or req.messages[0].role != "user":
            raise ValueError("gemini-decision request must hold exactly one user message")
        questions = self.questions_for(req)
        input_text = req.messages[0].content
        estimate = estimate_tokens(input_text, questions)
        if estimate > TOKEN_CEILING:
            raise ValueError(f"estimated {estimate} tokens exceeds the ceiling {TOKEN_CEILING}")
        redactor = Redactor()
        try:
            key = self.api_key_provider()
        except LiveCallRefused:
            raise
        except Exception as exc:  # noqa: BLE001
            raise ProviderError(f"key provider failed: {type(exc).__name__}", kind="key") from None
        redactor.add(key)
        headers = {"Content-Type": "application/json", KEY_HEADER: key}
        body = canonical_bytes(build_body(req.model, input_text, questions))
        status, _rheaders, raw, attempts, latency_ms = post_with_retries(
            self.transport,
            self.endpoint,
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
        try:
            data = json.loads(raw.decode("utf-8"))
            answers = data["answers"]
        except (ValueError, KeyError, TypeError, UnicodeDecodeError) as exc:
            raise ProviderError(redactor(f"unparseable decision response: {type(exc).__name__}"), status=status, kind="parse") from None
        usage = data.get("usage")
        usage = usage if isinstance(usage, dict) else {}
        feedback = data.get("prompt_feedback") or {}
        text = canonical_bytes({"answers": answers, "block_reason": feedback.get("block_reason")}).decode("utf-8")
        # Usage field names are from the official docs and observed real
        # responses (total_input_tokens / total_output_tokens). A missing, null
        # or malformed field is never read as 0: the response is flagged
        # usage_estimated, the input falls back to decide.py's estimate for
        # information only, and the spend guard charges the session reservation.
        # The real responses logged by decide.py always carry total_output_tokens
        # (0), so a missing field stays flagged and charged the reservation
        # (fail closed).
        in_tok = usage_int(usage.get("total_input_tokens"))
        out_tok = usage_int(usage.get("total_output_tokens"))
        # The API does not echo the model. A present "model" key (even null) is
        # still used so a real echo can mismatch; otherwise the served model is
        # the pinned req.model we sent (the API serves it or returns an error),
        # so check_returned_model still rejects a request off the manifest pin.
        returned_model = data["model"] if "model" in data else req.model
        return Response(
            text=text,
            tool_calls=(),
            returned_model=returned_model,
            usage=Usage(
                cache_hit_input=0,
                cache_miss_input=in_tok if in_tok is not None else estimate,
                output=out_tok or 0,
            ),
            latency_ms=latency_ms,
            status=status,
            attempts=attempts,
            raw_sha256=sha256_bytes(raw),
            usage_estimated=in_tok is None or out_tok is None,
        )
