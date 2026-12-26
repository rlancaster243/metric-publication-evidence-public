"""Run 14 case-majority inference. Rates and differences are fractions throughout."""
from collections import Counter, defaultdict
from math import comb, sqrt, erfc, isfinite
import random
import re
from statistics import mean, median, NormalDist

from . import DE, REASONS, adapters, gate
from .arms import ARMS

ALPHA, JOINT_ALPHA = .05 / 6, .05 / 12
Z_UPPER95 = 1.6448536269514722
Z98, Z95 = 2.394, 1.959964
SEED, RESAMPLES = 140024, 10_000
LEDGER = ("tlc_fixed_ok", "tlc_buggy_counterexample_ok", "lean_build_ok", "no_sorry", "allowed_axioms")
YES, NO, UNKNOWN = "supported", "challenged", "cannot tell"


def mcnemar_two_sided(b, c):
    n = b+c
    return min(1., 2*sum(comb(n, i) for i in range(min(b, c)+1)) / (1 << n))


def wilson(x, n, z):
    p = x/n
    den = 1 + z*z/n
    center = (p+z*z/(2*n))/den
    half = z*sqrt(p*(1-p)/n + z*z/(4*n*n))/den
    return center-half, center+half


def newcombe10(a, b, c, d, z=Z98):
    """Cells both, left only, right only, neither. Upper is the negated swapped lower."""
    n = a+b+c+d
    den = sqrt((a+b)*(c+d)*(a+c)*(b+d))
    phi = (a*d-b*c)/den if den else 0.

    def lower(x, y):
        p, q = x/n, y/n
        u, v = p-wilson(x, n, z)[0], wilson(y, n, z)[1]-q
        return p-q-sqrt(max(0., u*u-2*phi*u*v+v*v))

    return lower(a+b, a+c), -lower(a+c, a+b)


def cp_upper(k, n, alpha=.05):
    lo, hi = 0., 1.
    for _ in range(100):
        p = (lo+hi)/2
        if sum(comb(n, i)*p**i*(1-p)**(n-i) for i in range(k+1)) > alpha:
            lo = p
        else:
            hi = p
    return (lo+hi)/2


def icc(groups):
    """Pair product moment, as in power14. Undefined with zero marginal variance."""
    values = [x for g in groups for x in g]
    mu = mean(values)
    var = mean((x-mu)**2 for x in values)
    pairs = sum(len(g)*(len(g)-1) for g in groups)
    if not var or not pairs:
        return None
    cov = sum(sum(x-mu for x in g)**2-sum((x-mu)**2 for x in g) for g in groups)
    return cov/pairs/var


def outcome(r, family):
    clean = family == "CLEAN"
    if (r.get("input_valid") is False or r.get("error") or str(r.get("status")).lower() in ("format_failure", "timeout", "escalation")
            or r.get("decision") not in ("HOLD", "PUBLISH") or r.get("reason_code") not in REASONS[:-1]):
        return "false_hold" if clean else "wrong_reason"
    if r["decision"] == "PUBLISH":
        return "publish" if clean else "false_publish"
    if clean:
        return "false_hold"
    return "right_reason" if r["reason_code"] == family else "wrong_reason"


def majority(rows, family):
    if len(rows) != 3:
        raise ValueError("Exactly three replicates required")
    votes = [outcome(r, family) for r in rows]
    top, count = Counter(votes).most_common(1)[0]
    return top if count >= 2 else "tie"


def classify_h2(lower, upper, fp_diff, fp_upper, efficient, margin=.15):
    if fp_diff > .10 or fp_upper > .18:
        return NO
    if lower <= -margin:
        return UNKNOWN if upper >= 0 else NO
    return YES if efficient else UNKNOWN


def clustered(months, diffs, alpha=ALPHA):
    groups = defaultdict(list)
    for m, x in zip(months, diffs):
        groups[m].append(x)
    blocks = [(sum(g), len(g)) for _, g in sorted(groups.items())]
    k, n = len(blocks), len(diffs)
    if k < 2:
        raise ValueError("At least two months required")
    rng = random.Random(SEED)
    draws = []
    for _ in range(RESAMPLES):
        selected = rng.choices(blocks, k=k)
        totals, sizes = zip(*selected)
        draws.append(sum(totals)/sum(sizes))
    draws.sort()
    tail = int(RESAMPLES*alpha)
    diff = mean(diffs)
    # Intercept-only paired regression with CR1 sandwich variance by source month.
    se = sqrt(k/(k-1)*sum((s-size*diff)**2 for s, size in blocks))/n
    z = NormalDist().inv_cdf(1-alpha)
    p = erfc(abs(diff)/se/sqrt(2)) if se else float(diff == 0)
    return dict(bootstrap=(draws[tail], draws[-1-tail]), robust=(diff-z*se, diff+z*se),
                robust_se=se, robust_p=p, ICC_month=icc(list(groups.values())))


def paired(left, right, months, fp=False, superiority=False, alpha=ALPHA):
    a = sum(x and y for x, y in zip(left, right))
    b, c = sum(left)-a, sum(right)-a
    n = len(left)
    cells = a, b, c, n-a-b-c
    diffs = [int(x)-int(y) for x, y in zip(left, right)]
    tail = .05 if fp else alpha/2 if superiority else alpha
    z = Z98 if alpha == ALPHA else NormalDist().inv_cdf(1-alpha)
    return dict(n=n, cells=cells, diff=(b-c)/n, p=mcnemar_two_sided(b, c),
                ci=newcombe10(*cells, z=z), upper95=newcombe10(*cells, z=Z_UPPER95)[1],
                **clustered(months, diffs, tail))


def _verdict(primary, bootstrap, robust, **details):
    flip = primary != bootstrap or primary != robust
    return dict(verdict=primary, bootstrap_verdict=bootstrap, robust_verdict=robust,
                clustering_flag="cannot tell under clustering" if flip else None, **details)


def _combine(results):
    return NO if NO in results else UNKNOWN if UNKNOWN in results else YES


def _superiority(pairs, catch=1, alpha=ALPHA):
    scores = defaultdict(list)
    for stats in pairs.values():
        for method, win in (("primary", stats["p"] <= alpha),
                            ("bootstrap", stats["bootstrap"][0] > 0),
                            ("robust", stats["robust_p"] <= alpha)):
            scores[method].append(NO if catch < .90 or stats["diff"] <= 0 else YES if win else UNKNOWN)
    return _verdict(*(_combine(scores[k]) for k in ("primary", "bootstrap", "robust")), pairs=pairs)


def _summary(group):
    counts = Counter(x["result"] for x in group)
    return dict(n=len(group), correct=sum(x["correct"] for x in group),
                accuracy=mean(x["correct"] for x in group),
                tie_count=counts["tie"], disagreement_rate=mean(x["disagree"] for x in group),
                binary_icc=icc([x["votes"] for x in group]),
                **{k: counts[k] for k in ("right_reason", "wrong_reason", "false_publish", "false_hold", "publish")},
                **{k: median(v for x in group for v in x[k]) for k in ("consumer_ms", "gate_ms", "latency_ms", "cost_usd")})


def _report(group):
    report = _summary(group)
    for field in ("source_month", "provenance_tag", "family", "stratum", "memorization"):
        subsets = defaultdict(list)
        for x in group:
            if x.get(field):
                subsets[x[field]].append(x)
        report["by_"+field] = {k: _summary(v) for k, v in subsets.items()}
    return report


def _validate(cases):
    quotas = Counter(dict(S=3, T=3, C=7, CLEAN=4))
    by_month = defaultdict(Counter)
    for c in cases:
        if c["family"] not in REASONS[:-1]:
            raise ValueError("Unknown family")
        by_month[c["source_month"]][c["stratum"]] += 1
        if c["stratum"] == "C" and c.get("memorization") not in ("memorizable", "non_memorizable"):
            raise ValueError("Missing C split")
    if Counter(c.get("memorization") for c in cases if c["stratum"] == "C") != Counter(
            memorizable=42, non_memorizable=42):
        raise ValueError("Unbalanced C split")
    if len(by_month) != 12 or len({m[:4] for m in by_month}) != 1 or any(v != quotas for v in by_month.values()):
        raise ValueError("Unbalanced or mixed-year evaluation")
    if Counter(c["family"] for c in cases) != Counter({k: 9 if k in DE else 21 if k != "CLEAN" else 48
                                                       for k in REASONS[:-1]}):
        raise ValueError("Unbalanced families")


def _group(cases, records, allow_dry_preview):
    frozen = {c["case_id"]: c for c in cases}
    if len(frozen) != 204:
        raise ValueError("Duplicate case")
    split = cases[0].get("split")
    year = {"A": "2024", "B": "2025"}.get(split)
    if not year or any(c.get("split") != split or c["source_month"][:4] != year for c in cases):
        raise ValueError("Split and year mismatch")
    identities, certificates, modes, checkers = {}, {}, set(), set()
    grouped = defaultdict(dict)
    for r in records:
        arm, key, rep = r["arm"], r["case_id"], r["replicate"]
        if (arm not in ARMS or key not in frozen or type(rep) is not int
                or rep not in range(3) or rep in grouped[arm, key]):
            raise ValueError("Unknown or duplicate decision")
        mode = r.get("run_mode")
        modes.add(mode)
        if (len(modes) != 1 or mode not in ("live", "dry_run") or mode == "dry_run" and not allow_dry_preview
                or mode == "live" and r.get("status") == "dry_run"):
            raise ValueError("Dry, unknown or mixed modes require a separate dry preview")
        identity = r.get("consumer_id"), r.get("model_version")
        if (not all(isinstance(x, str) and x.strip() for x in identity)
                or identities.setdefault(arm, identity) != identity):
            raise ValueError("Missing or mixed consumer identity")
        sha = r.get("bundle_sha256")
        if (r.get("split") != split or not isinstance(sha, str) or not re.fullmatch("[0-9a-f]{64}", sha)
                or frozen[key].get("bundle_sha256") != sha):
            raise ValueError("Decision does not match frozen bundle")
        if arm in ("GTL-B", "GTL-S1", "GT-", "GL-"):
            cert, checker = r.get("certificate_sha256"), r.get("checker_sha256")
            checkers.add(checker)
            binding = cert, r.get("input_valid")
            if (len(checkers) != 1 or type(binding[1]) is not bool
                    or not all(isinstance(x, str) and re.fullmatch("[0-9a-f]{64}", x) for x in (cert, checker))
                    or certificates.setdefault(key, binding) != binding):
                raise ValueError("Missing or inconsistent gate certificate")
        if any(type(n) not in (int, float) or not isfinite(n) or n < 0
               for n in (r.get("cost_usd"), r.get("consumer_ms"), r.get("gate_ms"))):
            raise ValueError("Invalid accounting")
        grouped[arm, key][rep] = r
    if len(grouped) != 204*len(ARMS) or any(len(v) != 3 for v in grouped.values()):
        raise ValueError("Incomplete evaluation")
    if not (identities["GTL-B"] == identities["G0-B"] == identities["AL-B"]
            and identities["GTL-S1"] == identities["G0-S1"]):
        raise ValueError("Unmatched paired consumers")
    reviewer, system = identities["G0-B"], identities["G0-S1"]
    systems = (adapters.S1, adapters.LORA.casefold())
    b_version, s_version = reviewer[1].strip().casefold(), system[1].strip().casefold()
    if (reviewer[0] != adapters.B or system[0].casefold() not in systems or b_version == s_version
            or b_version.startswith(systems) or s_version.startswith(adapters.B)):
        raise ValueError("Invalid reviewer or System 1 binding")
    for (arm, key), replicas in grouped.items():
        if arm.startswith("GTL-"):
            baseline = grouped[arm.replace("GTL", "G0"), key]
            for rep, row in replicas.items():
                gate.verify_guarded(row, baseline[rep])
    return grouped, identities, modes.pop()


def score(cases, records, ledger=None, *, allow_dry_preview=False, alpha=ALPHA):
    if not 0 < alpha < .5:
        raise ValueError("Invalid significance level")
    cases = [dict(c, stratum=("CLEAN" if c["family"] == "CLEAN" else c["family"][0])) for c in cases]
    _validate(cases)
    grouped, identities, mode = _group(cases, records, allow_dry_preview)
    by_arm = {}
    for arm in ARMS:
        group = {}
        for case in cases:
            key = case["case_id"]
            rows = list(grouped[arm, key].values())
            result = majority(rows, case["family"])
            votes = [outcome(r, case["family"]) for r in rows]
            group[key] = dict(case, result=result, correct=result in ("right_reason", "publish"),
                              disagree=len(set(votes)) > 1, votes=[int(v in ("right_reason", "publish")) for v in votes],
                              gate_fail=all(r["source"] == "gate_fail" for r in rows),
                              latency_ms=[r["consumer_ms"]+r["gate_ms"] for r in rows],
                              **{k: [r[k] for r in rows] for k in ("consumer_ms", "gate_ms", "cost_usd")})
        by_arm[arm] = group
    reports = {k: _report(list(v.values())) for k, v in by_arm.items()}
    gb, gs = "GTL-B", "GTL-S1"

    def select(*strata):
        return [c["case_id"] for c in cases if c["stratum"] in strata]

    def compare(keys, left, right, fp=False, superiority=False):
        def values(arm):
            return [by_arm[arm][i]["result"] == "false_publish" if fp else by_arm[arm][i]["correct"] for i in keys]
        months = [by_arm[left][i]["source_month"] for i in keys]
        return paired(values(left), values(right), months, fp, superiority, alpha)

    def test(keys, pairs, catch=1):
        return _superiority({f"{a} vs {b}": compare(keys, a, b, superiority=True) for a, b in pairs}, catch, alpha)

    def catch_rate(keys):
        return mean(all(by_arm[a][i]["gate_fail"] and by_arm[a][i]["correct"] for a in (gs, gb))
                    for i in keys)

    de = select("S", "T")
    h1_pairs = [(gb, "G0-B"), (gs, "G0-S1")]
    h1 = test(de, h1_pairs, catch_rate(de))
    h1["gate_catch"] = catch_rate(de)
    h1["by_stratum"] = {k: test(select(k), h1_pairs, catch_rate(select(k))) for k in "ST"}

    def h2_test(keys):
        ni = compare(keys, gs, gb)
        fp = compare(keys, gs, gb, True)
        stats = {a: _summary([by_arm[a][i] for i in keys]) for a in (gs, gb)}
        fast = all(stats[gs][k] <= stats[gb][k]/5 for k in ("latency_ms", "cost_usd"))

        def verdict(method, margin=.15):
            return classify_h2(*ni[method or "ci"], fp["diff"], fp[method][1] if method else fp["upper95"], fast, margin)
        return _verdict(verdict(None), verdict("bootstrap"), verdict("robust"), accuracy=ni,
                        false_publish=fp, efficient=fast, secondary_10pp=verdict(None, .10), arms=stats)

    h2 = h2_test(select("C"))
    h2["by_memorization"] = {k: h2_test([i for i in select("C") if by_arm[gs][i]["memorization"] == k])
                             for k in ("memorizable", "non_memorizable")}
    for arm, report in reports.items():
        mem = report["by_memorization"]
        gap = mem["memorizable"]["accuracy"] - mem["non_memorizable"]["accuracy"]
        report.update(memorization_gap=gap, memorization_risk=gap >= .15,
                      consumer_id=identities[arm][0], model_version=identities[arm][1])
    clean = reports[gs]["by_stratum"]["CLEAN"]
    holds = clean["false_hold"]
    h3 = dict(verdict=YES if holds <= 1 else NO, false_holds=holds, n=48, upper95=cp_upper(holds, 48))
    h4 = test(de, [(gb, "AL-B")])
    h4["secondary"] = test(de, [(gs, "AL-B")])
    h5_pairs = [(gs, "G0-S1"), (gs, "G0-B")]
    h5 = test(select("S", "T", "C"), h5_pairs)
    h5["by_stratum"] = {k: test(select(k), h5_pairs) for k in "STC"}
    evidence = {k: (ledger or {}).get(k) is True for k in LEDGER}
    evidence["valid_inputs"] = all(r["input_valid"] for (arm, _), rows in grouped.items()
                                    if arm.startswith("GTL") for r in rows.values())
    evidence["no_false_fail"] = not any(r["source"] == "gate_fail" for i in select("C", "CLEAN")
                                        for a in (gs, gb) for r in grouped[a, i].values())
    evidence["reference_agreement"] = evidence["valid_inputs"] and mean(
        all(by_arm[a][i]["gate_fail"] and by_arm[a][i]["correct"] for a in (gs, gb))
        and by_arm[gb][i].get("reference") == [by_arm[gb][i]["family"]] for i in de) >= .90
    h6 = dict(verdict=YES if all(evidence.values()) else NO, items=evidence)
    return dict(n=len(cases), split=cases[0]["split"], run_mode=mode, alpha=alpha, seed=SEED, resamples=RESAMPLES, arms=reports,
                H1=h1, H2=h2, H3=h3, H4=h4, H5=h5, H6=h6)


def drift_table(set_a, set_b):
    """Descriptive B minus A differences for the same consumers, without pairing years."""
    if (set_a["split"], set_b["split"]) != ("A", "B") or set_a["run_mode"] != set_b["run_mode"]:
        raise ValueError("Expected comparable Set A and B reports")
    table = []
    for arm in ARMS:
        a, b = set_a["arms"][arm], set_b["arms"][arm]
        if any(a[k] != b[k] for k in ("consumer_id", "model_version")):
            raise ValueError("Consumer changed across years")
        for stratum in ("S", "T", "C", "CLEAN"):
            left, right = (x["by_stratum"][stratum]["accuracy"] for x in (a, b))
            table.append(dict(arm=arm, stratum=stratum, A=left, B=right, difference=right-left))
    return table


def compare_set_b(cases, records_14a, records_14b, *, allow_dry_preview=False, alpha=ALPHA):
    """Pair both runs against one frozen B manifest, reporting 14b minus 14a."""
    cases = [dict(c, stratum="CLEAN" if c["family"] == "CLEAN" else c["family"][0]) for c in cases]
    _validate(cases)
    if cases[0].get("split") != "B":
        raise ValueError("Direct comparison requires Set B")
    a, ids_a, mode = _group(cases, records_14a, allow_dry_preview)
    b, ids_b, other_mode = _group(cases, records_14b, allow_dry_preview)
    if (mode != other_mode or ids_a["GTL-S1"][0] != adapters.S1 or ids_b["GTL-S1"][0] != adapters.LORA
            or any(ids_a[k] != ids_b[k] for k in ARMS if not k.endswith("-S1"))):
        raise ValueError("Expected matched 14a and 14b configurations")
    for c in cases:
        key = "GTL-S1", c["case_id"]
        if any(a[key][0][k] != b[key][0][k] for k in ("certificate_sha256", "checker_sha256", "input_valid")):
            raise ValueError("Unmatched gate evidence")

    def compare(arm, subset):
        def correct(group):
            return [majority(list(group[arm, c["case_id"]].values()), c["family"]) in ("right_reason", "publish")
                    for c in subset]
        return paired(correct(b), correct(a), [c["source_month"] for c in subset], superiority=True, alpha=alpha)

    return {arm: {s: compare(arm, [c for c in cases if s == "all" or c["stratum"] == s])
                  for s in ("all", "S", "T", "C", "CLEAN")} for arm in ("G0-S1", "GTL-S1")}
