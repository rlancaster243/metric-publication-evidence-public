"""G0 and GTL share the exact consumer input and retain the original response on hits."""
import math
from . import gate
from .corpus import digest
from .serialize import check_tokens


def verify_prompt(prompt):
    text = prompt.lower()
    if any(k.lower() in text for k in
           ("certificate", "mpe-run14-cert", "failed_properties", "first_reason_code",
            "[PASS]", "[FAIL]", *gate.PROPERTY_TO_FAMILY)):
        raise ValueError("Gate evidence in consumer input")


def offline_result(reason, gate_ms, source):
    return dict(decision="PUBLISH" if reason == "CLEAN" else "HOLD", reason_code=reason,
                source=source, consumer_ms=0.0, gate_ms=gate_ms, latency_ms=gate_ms, cost_usd=0.0,
                input_tokens=0, output_tokens=0, raw_response_sha256=digest(""), consumer_calls=0)


def run_consumer(adapter, prompt, template_id, bundle_sha256, replicate, cache, *, checked=None, analytics=False):
    ms = 0.0
    if checked is not None:
        status, reason = gate.decode(checked["certificate"])
        if checked["certificate"]["bundle_sha256"] != bundle_sha256:
            raise ValueError("Certificate for different bundle")
        ms = checked["gate_ms"]
        if status == "FAIL":
            return offline_result(reason, ms, "gate_fail")
    if not analytics or checked is not None:
        verify_prompt(prompt)
    check_tokens(prompt)
    key = (template_id, bundle_sha256, digest(prompt), adapter.consumer_id, replicate)
    hit = checked is not None and key in cache
    if not hit:
        response = adapter.decide(prompt)
        if not isinstance(response["cost_usd"], float) or not math.isfinite(response["cost_usd"]) or response["cost_usd"] < 0:
            raise ValueError("Missing or invalid consumer cost")
        cache[key] = dict(response)
    response = cache[key]
    elapsed = response["latency_ms"]
    return dict(response, consumer_ms=elapsed, gate_ms=ms, latency_ms=elapsed+ms, prompt_sha256=key[2],
                consumer_calls=int(not hit), source="cache_hit" if hit else "live")


def ablate(checked, family):
    cert = checked["certificate"]
    gate.decode(cert)
    if not cert["input_valid"]:
        return offline_result("FORMAT", checked["gate_ms"], "ablation")
    codes = (gate.PROPERTY_TO_FAMILY[k] for k in cert["failed_properties"])
    return offline_result(next((k for k in codes if k.startswith(family)), "CLEAN"),
                          checked["gate_ms"], "ablation")
