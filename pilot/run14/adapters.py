"""Injected transports own authentication. No keys, network clients or retries here."""
from dataclasses import dataclass
import hashlib
import json
import math
import os
import re
import time
from typing import Protocol
from . import REASONS
from .corpus import canonical
from .serialize import TOKEN_CEILING, check_tokens, estimate_tokens

B = "deepseek-flash"
S1 = "gemini-decision-1"
# Billed Gemini usage can exceed the prompt estimate used for G7 admission.
GEMINI_RESERVATION_TOKEN_CEILING = 200_000
LORA = "Qwen3.5-4B-LoRA"
LORA_14B_CONTEXT_LIMIT = 32_768
LORA_14B_MAX_OUTPUT_TOKENS = 512
# pilot/prices.json, USD per million tokens, assuming uncached input for forecasts.
PRICES = {B: (0.30, 1.20), S1: (0.10, 0.0)}
QUESTIONS = {k: dict(type="choice", instructions=f"Choose {k}", criteria={option: option for option in v})
             for k, v in (("decision", ("PUBLISH", "HOLD")), ("reason_code", REASONS))}
DIGITS = {"credit_percent": 3, "trips_per_day": 6}
PROBE = {f"{k}_{i}": dict(type="choice", instructions=f"{k} digit {i+1} from left, zero padded to {w}",
                          criteria={d: d for d in "0123456789"}) for k, w in DIGITS.items() for i in range(w)}


def price(model, inputs, outputs, hits=0):
    a, b = PRICES[model]
    if (any(type(n) is not int for n in (hits, inputs, outputs)) or not 0 <= hits <= inputs
            or outputs < 0 or model == S1 and (hits or outputs)):
        raise ValueError("Invalid usage")
    return ((inputs-hits)*a + hits*0.006 + outputs*b)/1_000_000


class ConsumerAdapter(Protocol):
    consumer_id: str
    model_version: str
    run_mode: str

    def decide(self, prompt: str) -> dict: ...
    def probe(self, prompt: str) -> dict: ...


def choice(value, criteria):
    if isinstance(value, dict):
        value = next((value[k] for k in ("choice", "id", "answer") if k in value), None)
    if (not isinstance(criteria, dict) or isinstance(value, str)) and value in criteria:
        return value
    if (type(value) is int or isinstance(value, str) and value.isdecimal()) and 0 <= int(value) < len(criteria):
        options = list(criteria) if isinstance(criteria, dict) else criteria
        return options[int(value)]
    raise ValueError("Invalid choice")


def parse(model, data, probe):
    if model == S1:
        answers = data["answers"]
        if probe:
            return {k: int("".join(choice(answers[f"{k}_{i}"], list("0123456789")) for i in range(w)))
                    for k, w in DIGITS.items()}
        return {k: choice(answers[k], q["criteria"]) for k, q in QUESTIONS.items()}
    text = data["text"] if model == LORA else data["choices"][0]["message"]["content"]
    return json.loads(text)


def _format_failure_detail(model, data, stage, exc):
    """Extract clean, non-secret diagnostic metadata for a format_failure record."""
    detail = {}
    if isinstance(data, dict):
        usage = data.get("usage")
        if isinstance(usage, dict):
            comp = usage.get("completion_tokens")
            if type(comp) is int:
                detail["completion_tokens"] = comp
            details = usage.get("completion_tokens_details")
            if isinstance(details, dict):
                rt = details.get("reasoning_tokens")
                if type(rt) is int:
                    detail["reasoning_tokens"] = rt
        if model == B:
            choices = data.get("choices")
            if isinstance(choices, list) and choices and isinstance(choices[0], dict):
                first = choices[0]
                fr = first.get("finish_reason")
                if isinstance(fr, str) and len(fr) <= 64:
                    detail["finish_reason"] = fr
                msg = first.get("message")
                if isinstance(msg, dict):
                    content = msg.get("content")
                    if content is None:
                        detail["content_chars"] = 0
                        detail["content_empty"] = True
                    elif isinstance(content, str):
                        detail["content_chars"] = len(content)
                        detail["content_empty"] = content.strip() == ""
                    detail["reasoning_content_present"] = bool(msg.get("reasoning_content"))
    if stage == "transport":
        detail["reason"] = "transport_error"
        detail["exception_type"] = type(exc).__name__
    elif stage == "decode_json":
        detail["reason"] = "unparseable_json"
    elif stage == "response_shape" or not isinstance(data, dict):
        detail["reason"] = "invalid_response_shape"
    elif detail.get("finish_reason") == "length":
        detail["reason"] = "truncated_length"
    elif detail.get("content_empty") is True:
        detail["reason"] = "empty_content"
    elif isinstance(exc, (json.JSONDecodeError, UnicodeDecodeError)):
        detail["reason"] = "unparseable_json"
    elif stage == "parse_choice" and isinstance(exc, ValueError):
        detail["reason"] = "invalid_choice"
    else:
        detail["reason"] = "invalid_response_shape"
    return detail


@dataclass
class Spend:
    """One shared reservation ledger per run. Never refund ambiguous calls."""
    reserved: float = 0.0

    def reserve(self, amount):
        if not math.isfinite(amount) or amount <= 0 or self.reserved + amount > 45:
            raise ValueError("Run 14 ceiling")
        self.reserved += amount


class Adapter:
    def decide(self, prompt):
        return self._call(prompt, False)

    def probe(self, prompt):
        return self._call(prompt, True)

    def questions(self, probe):
        return (PROBE if probe else QUESTIONS) if self.consumer_id == S1 else None


class DryRunAdapter(Adapter):
    """Fixed, truth-blind response. Timing is a deterministic fixture, never live evidence."""
    def __init__(self, model=B):
        if model not in PRICES:
            raise ValueError(model)
        self.consumer_id = model
        self.run_mode, self.model_version = "dry_run", model + "-fixture-v1"
        self.calls = 0

    def _call(self, prompt, probe):
        if os.getenv("MPE_LIVE", "0") != "0":
            raise PermissionError("Offline only")
        inputs = check_tokens(prompt, self.questions(probe))
        answer = dict(credit_percent=0, trips_per_day=0) if probe else dict(decision="PUBLISH", reason_code="CLEAN")
        raw = canonical(answer)
        outputs = 0 if self.consumer_id == S1 else estimate_tokens(raw)
        self.calls += 1
        return dict(answer, latency_ms=1.0, cost_usd=price(self.consumer_id, inputs, outputs),
                    raw_response_sha256=hashlib.sha256(raw.encode()).hexdigest(),
                    input_tokens=inputs, output_tokens=outputs, status="dry_run")


def chat_body(model, prompt):
    body = dict(model=model, messages=[dict(role="user", content=prompt)],
                max_tokens=LORA_14B_MAX_OUTPUT_TOKENS if model == LORA else 128,
                temperature=0, response_format={"type": "json_object"})
    if model == B:
        body["thinking"] = {"type": "disabled"}
    return body


class InjectedAdapter(Adapter):
    """transport(endpoint, body) -> raw JSON bytes. Caller supplies one shared Spend."""
    run_mode = "live"

    def __init__(self, transport=None, spend=None, *, model_version=None):
        self.model_version = model_version
        self.transport, self.spend = transport, spend

    def body(self, prompt, probe=False):
        if self.consumer_id == S1:
            return dict(model=S1, input=prompt, questions=self.questions(probe))
        return chat_body(self.consumer_id, prompt)

    def _call(self, prompt, probe):
        model = self.consumer_id
        if model != LORA:
            inputs = check_tokens(prompt, self.questions(probe))
        if os.getenv("MPE_LIVE") != "1" or not self.transport or not self.spend:
            raise PermissionError("Live transport and spend ledger required")
        if not self.model_version:
            raise ValueError("Pinned model version required")
        if model == LORA:
            inputs = self.prompt_tokens(prompt)
            reserve = self.max_seconds*self.l4_usd_per_second
        elif model == S1:
            reserve = price(model, GEMINI_RESERVATION_TOKEN_CEILING, 0)
        else:
            reserve = price(model, TOKEN_CEILING, 128)
        self.spend.reserve(reserve)
        raw, cost, outputs, error = b"", reserve, 0, None
        data, stage, exc_info = None, "transport", None
        start = time.perf_counter()
        try:
            response = self.transport(self.endpoint, self.body(prompt, probe))
            stage = "response_shape"
            if not isinstance(response, bytes):
                raise ValueError("Expected raw response bytes")
            raw = response
            stage = "decode_json"
            data = json.loads(raw)
            stage = "usage"
            if not isinstance(data, dict):
                raise ValueError("Expected JSON object")
            usage = data["usage"]
            if model == LORA:
                cost = float(usage["gpu_seconds"]) * self.l4_usd_per_second
                outputs = usage["output_tokens"]
                if (type(usage["input_tokens"]) is not int or usage["input_tokens"] != inputs
                        or type(outputs) is not int or not 0 <= outputs <= LORA_14B_MAX_OUTPUT_TOKENS):
                    raise ValueError("LoRA usage disagrees with pinned context")
            elif model == S1:
                inputs, outputs = usage["total_input_tokens"], usage["total_output_tokens"]
                cost = price(model, inputs, outputs)
            else:
                inputs, outputs = usage["prompt_tokens"], usage["completion_tokens"]
                cost = price(model, inputs, outputs, usage.get("prompt_cache_hit_tokens", 0))
            if any(type(n) is not int or n < 0 for n in (inputs, outputs)):
                raise ValueError("Invalid token counts")
            if not math.isfinite(cost) or not 0 <= cost <= reserve:
                self.spend.reserved = 45
                raise ValueError("Usage outside reservation")
            self.spend.reserved -= reserve-cost
            stage = "parse"
            answer = parse(model, data, probe)
            stage = "parse_choice"
            if probe:
                answer = {k: int(answer[k]) for k in DIGITS}
            else:
                answer = dict(decision=choice(answer["decision"], QUESTIONS["decision"]["criteria"]),
                              reason_code=choice(answer["reason_code"], REASONS))
        except TimeoutError:
            error = "timeout"
        except Exception as exc:
            error = "format_failure"
            exc_info = exc
        if error:
            answer = {} if probe else dict(decision="HOLD", reason_code="FORMAT")
            if any(type(n) is not int or n < 0 for n in (inputs, outputs)):
                outputs = 0
                if model != LORA:
                    inputs = check_tokens(prompt, self.questions(probe))
            if not isinstance(cost, (float, int)) or not math.isfinite(cost) or cost < 0:
                cost = reserve
        record = dict(answer, error=error, status=error or "ok", input_tokens=inputs, output_tokens=outputs,
                      latency_ms=(time.perf_counter()-start)*1000, cost_usd=float(cost),
                      raw_response_sha256=hashlib.sha256(raw).hexdigest())
        if error == "format_failure":
            record["format_failure_detail"] = _format_failure_detail(model, data, stage, exc_info)
        return record


class GeminiAdapter(InjectedAdapter):
    consumer_id, endpoint = S1, "/v1beta/decisions"


class DeepSeekAdapter(InjectedAdapter):
    consumer_id, endpoint = B, "/chat/completions"


def estimate_lora_tokens(body):
    """Planning estimate only. Never use this count for 14b admission."""
    return math.ceil(len(canonical(body).encode()) * 1.2 / 3) + LORA_14B_MAX_OUTPUT_TOKENS


def lora_total_tokens(body, *, tokenizer_fn, tokenizer_sha256):
    """The pinned callback counts the rendered chat including the generation prefix."""
    if (not callable(tokenizer_fn) or not isinstance(tokenizer_sha256, str)
            or not re.fullmatch("[0-9a-f]{64}", tokenizer_sha256)):
        raise ValueError("Pinned LoRA tokenizer required")
    inputs = tokenizer_fn(body)
    if type(inputs) is not int or inputs <= 0:
        raise ValueError("Invalid LoRA prompt token count")
    total = inputs + LORA_14B_MAX_OUTPUT_TOKENS
    if total >= LORA_14B_CONTEXT_LIMIT:
        raise ValueError("Rebuild before freeze: LoRA context limit")
    return total


class LoRAAdapter(InjectedAdapter):
    consumer_id, endpoint = LORA, "local"

    def __init__(self, *, l4_usd_per_second, max_seconds, transport=None, spend=None, model_version=None,
                 tokenizer_fn=None, tokenizer_sha256=None):
        super().__init__(transport, spend, model_version=model_version)
        if not all(math.isfinite(x) and x > 0 for x in (l4_usd_per_second, max_seconds)):
            raise ValueError("Explicit L4 pricing and reservation required")
        self.l4_usd_per_second, self.max_seconds = l4_usd_per_second, max_seconds
        self.tokenizer_fn, self.tokenizer_sha256 = tokenizer_fn, tokenizer_sha256

    def prompt_tokens(self, prompt):
        total = lora_total_tokens(self.body(prompt), tokenizer_fn=self.tokenizer_fn,
                                  tokenizer_sha256=self.tokenizer_sha256)
        return total - LORA_14B_MAX_OUTPUT_TOKENS
