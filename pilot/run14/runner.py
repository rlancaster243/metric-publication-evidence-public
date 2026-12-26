"""Offline CLI: python -m pilot.run14.runner OUTPUT_DIR [--split A|B|G8]."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path

from . import adapters, arms, checks, gate, wrapper
from .corpus import canonical, monthly_reports
from .serialize import TOKEN_CEILING


def run_cases(cases, b, s1):
    if b.run_mode != s1.run_mode or not b.model_version or not s1.model_version:
        raise ValueError("Mixed modes or unpinned model")
    if s1.consumer_id == adapters.LORA:
        cases = list(cases)
        check = checks.g7_14b(cases, tokenizer_fn=s1.tokenizer_fn, tokenizer_sha256=s1.tokenizer_sha256)
        if not check["g7_14b_passed"]:
            raise ValueError("14b requires a pinned LoRA tokenizer")
    for c in cases:
        base = Path(c["bundle_dir"])
        sha = arms.bundle_hash(base)
        if sha != c["bundle_sha256"]:
            raise ValueError("Bundle changed since extraction")
        content, cache = arms.prompts(base), {}
        for rep in range(3):
            checked = gate.check_bundle(base, certificate_dir=base.parent / "certificates")
            cert = checked["certificate"]
            if cert["bundle_sha256"] != sha:
                raise ValueError("Bundle changed during run")
            for arm in arms.ARMS:
                adapter = s1 if arm.endswith("-S1") else b
                ablation = arm in ("GT-", "GL-")
                if ablation:
                    result = wrapper.ablate(checked, "S" if arm == "GT-" else "T")
                else:
                    name = "AL-B" if arm == "AL-B" else arm.split("-")[1]
                    result = wrapper.run_consumer(
                        adapter, content[name], c["case_id"], sha, rep, cache,
                        checked=checked if arm.startswith("GTL") else None, analytics=arm == "AL-B")
                if ablation or arm.startswith("GTL"):
                    result.update(certificate_sha256=checked["certificate_sha256"],
                                  checker_sha256=cert["checker_sha256"], input_valid=cert["input_valid"])
                yield dict(result, case_id=c["case_id"], bundle_sha256=sha, arm=arm, replicate=rep,
                           split=c["split"], run_mode=b.run_mode,
                           consumer_id="offline" if ablation else adapter.consumer_id,
                           model_version=cert["checker_sha256"] if ablation else adapter.model_version)


def g7(cases, *, tokenizer_fn=None, tokenizer_sha256=None):
    checks.offline()
    if not cases:
        raise ValueError("Empty preflight")
    b, s = adapters.DryRunAdapter(), adapters.DryRunAdapter(adapters.S1)
    context = checks.g7_14b(cases, tokenizer_fn=tokenizer_fn, tokenizer_sha256=tokenizer_sha256)
    records = list(run_cases(cases, b, s))
    by_key = {(r["case_id"], r["replicate"], r["arm"]): r for r in records}
    if len(by_key) != 21*len(cases) or b.calls+s.calls != 9*len(cases):
        raise ValueError("Incomplete preflight or unexpected consumer call")
    for r in records:
        if r.get("input_valid") is False:
            raise ValueError("Invalid gate input")
        if not math.isfinite(r["cost_usd"]) or r["input_tokens"] >= TOKEN_CEILING:
            raise ValueError("Usage check failed")
        if r["arm"].startswith("GTL"):
            baseline = by_key[r["case_id"], r["replicate"], r["arm"].replace("GTL", "G0")]
            gate.verify_guarded(r, baseline)
    return dict(g7_14a_passed=True, **context,
                live_calls=0, dry_calls=b.calls+s.calls, max_tokens=max(r["input_tokens"] for r in records),
                sources=dict(Counter(r["source"] for r in records)), records=records)


def memorization_probe(cases, consumers):
    reports = monthly_reports()
    for month, fleet in sorted({(c["source_month"], c["slice_key"]["fleet"]) for c in cases}):
        prompt = arms.template("probe").format(fleet=fleet, month=month)
        truth = reports[month, fleet]
        for adapter in consumers:
            answer = adapter.probe(prompt)
            yield dict(answer, source_month=month, fleet=fleet, consumer_id=adapter.consumer_id,
                       matches={k: answer.get(k) == v for k, v in truth.items()})


def estimate_14a(cases, dev, records=None, probes=None):
    """Price offline serialized inputs and fixed dry outputs. Cache hits are never billed twice."""
    checks.offline()
    if (len(cases) != 204 or len(dev) != 24 or any(c["split"] != "A" for c in cases)
            or any(c["split"] != "G8" for c in dev)):
        raise ValueError("Expected 204 A and 24 dev cases")
    records = records if records is not None else g7(cases)["records"]
    b, s = adapters.DryRunAdapter(), adapters.DryRunAdapter(adapters.S1)
    groups = {k: [r for r in records if r["arm"] == k and r["consumer_calls"]] for k in arms.ARMS}
    groups["G8"] = [b.decide(arms.template("B")+arms.bundle_text(Path(c["bundle_dir"]))) for c in dev]
    groups["probe"] = (list(memorization_probe(cases, [b, s]))
                       if probes is None else probes)
    expected = {"G0-B": 612, "G0-S1": 612, "AL-B": 612, "probe": 48, "G8": 24}
    for name, calls in groups.items():
        if len(calls) != expected.get(name, 0):
            raise ValueError(f"Incorrect call count for {name}")
        model = adapters.S1 if name == "G0-S1" else adapters.B
        for r in calls:
            if r["cost_usd"] != adapters.price(r.get("consumer_id", model), r["input_tokens"], r["output_tokens"]):
                raise ValueError("Unpinned pricing")
    costs = {k: dict(calls=len(v), input_tokens=sum(r["input_tokens"] for r in v),
                     output_tokens=sum(r["output_tokens"] for r in v),
                     cost_usd=math.fsum(r["cost_usd"] for r in v)) for k, v in groups.items()}
    total = math.fsum(v["cost_usd"] for v in costs.values())
    return dict(groups=costs, estimated_usd=total, within_ceiling=total <= 45)


def main():
    from .slices import build_cases
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--split", choices=("A", "B", "G8"), default="G8")
    args = parser.parse_args()
    checks.offline()
    cases = build_cases(args.directory, args.split)
    if args.split == "G8":
        report = checks.g8(cases)
    else:
        clients = [adapters.DryRunAdapter(), adapters.DryRunAdapter(adapters.S1)]
        probes = list(memorization_probe(cases, clients))
        (args.directory / "probe.jsonl").write_text("".join(canonical(r)+"\n" for r in probes))
        report = g7(cases)
        rows = report.pop("records")
        (args.directory / "decisions.jsonl").write_text("".join(canonical(r)+"\n" for r in rows))
        if args.split == "A":
            dev = build_cases(args.directory / "dev", "G8")
            report["forecast"] = estimate_14a(cases, dev, rows, probes)
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    main()
