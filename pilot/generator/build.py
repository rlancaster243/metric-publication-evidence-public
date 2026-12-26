"""Case generator: one template -> one bundle plus one sealed truth file (brief 4.2-4.4).

generate(template, out_root) writes out_root/bundles/<case_id>/ and
out_root/sealed/<case_id>.truth.json. Output is byte-deterministic for a given
(GENERATOR_VERSION, template_id, seed). Truth is never written inside a bundle
and no bundle file refers to it. See SCHEMA.md for every file format.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from pathlib import Path

from pilot import bundle, sqlrun
from pilot.canonical import sha256_bytes, sha256_hex
from pilot.generator import GENERATOR_VERSION
from pilot.generator.distractors import make_evidence
from pilot.generator.faults import DAY_US, W_US, candidate_sql
from pilot.generator.history import build_history
from pilot.generator.spec import COHORT_SIZE_USERS, EVENTS_PER_USER, validate_template
from pilot.prng import SplitMix64

BASE_US = 1_767_225_600_000_000  # 2026-01-01T00:00:00Z
ANCHOR_DAYS = 28
CHECK_VERSION = "mpe-v32-1"
FAMILY_NAMES = ("N1", "N2", "N3", "P1", "P2", "P3")

# Byte copy of docs/grokbot-experiment-protocol-v2.md lines 40-51 (C1) at
# e6e34ebbacd845e22291286b64d28a7aa636d7ab (brief Appendix B).
CONTRACT_SHA256 = "3d0eb6d0160b4b63d639376ddfaad42a2db1365aed72f2d5122a7c00c64563db"
CONTRACT_MD = """\
**Frozen contract C1 (signed off, Q3 resolved):**

| # | Rule | Formal statement |
|---|---|---|
| C1.1 | Anchor | A user's window is anchored to their **earliest non-null activation**. A later activation never starts a new window. A user with no non-null activation is not in the cohort and is counted in `null_activation_users`. |
| C1.2 | Duplicates | Duplicate event rows collapse. Repeating, deleting repeats of, or reordering rows changes no membership and no count. |
| C1.3 | Return | A return at time t counts iff **a < t ≤ a + W**, with a the anchor, W = 604,800,000,000 µs (7 × 86,400 × 10⁶), all values integer-microsecond UTC. Fixed elapsed time; no calendar or DST arithmetic. Source values finer than 1 µs are invalid and quarantined, never rounded. Valid range is [1970-01-01, 2100-01-01) UTC. `_` digit separators are invalid. |
| C1.4 | Tie | t = a does not count. a + 1 µs counts. a + W counts. a + W + 1 µs does not. |
| C1.5 | Nulls | A null return timestamp is excluded from membership and counted in `null_return_rows`. |
| C1.6 | Quarantine | An invalid or out-of-range timestamp is quarantined. A non-empty quarantine **forces a hold**. |
| C1.7 | Coverage | Incomplete follow-up coverage forces a hold. For every user in the cohort, the frozen snapshot's high-water mark is at least a_u + W. |
| C1.8 | Empty cohort | The rate is undefined. No numeric rate is released. (Q2 resolved.) |
"""

# Truth diagnostic_ids for families without a diagnostic evidence item: clean has none,
# process faults name the bundle files that show them (earliest first; they surface as
# mandatory findings and bypass ranking, protocol :109). Numeric faults N1-N3 are not
# listed here: their diagnostic_ids is the E-nnn id of the diagnostic evidence item.
DIAGNOSTIC_IDS = {
    None: [],
    "P1": ["coverage_manifest.json", "high_water_mark_us.txt"],
    "P2": ["approval.json", "release_history.json"],
    "P3": ["release_history.json"],
}

EXPLANATIONS = {
    None: "Valid release: reference query, complete coverage, receipt, approval of the current candidate.",
    "N1": "Candidate window is shifted one day late: one in-window user is swapped for one out-of-window user at equal count.",
    "N2": "Candidate inflates the result through duplicate rows ({variant}).",
    "N3": "Candidate gets an endpoint wrong ({variant}), so one boundary user is wrong.",
    "P1": "Follow-up coverage is incomplete: one cohort user's a_u + W is past the high-water mark.",
    "P2": "Approval names an earlier, different candidate hash than the one submitted last.",
    "P3": "No execution receipt: the history has no execute event and receipt.json is absent.",
}

# Roles: users whose rows are planted so a near-miss feature or a fault shows.
NEAR_MISS_ROLES = {
    "return_at_a_plus_w": "edge_w",
    "tie_at_a_excluded": "tie",
    "duplicate_rows": "dup",
}
FAULT_ROLES = {
    ("N1", None): ("drop", "add"),
    ("N2", "count_star"): ("dup",),
    ("N2", "fanout_join"): ("fan",),
    ("N2", "two_rows_rule"): ("late2",),
    ("N3", "lt_at_a_plus_w"): ("edge_w",),
    ("N3", "ge_at_a"): ("tie",),
    ("N3", "date_truncation"): ("sameday",),
}
LATE_ROLES = ("add", "late2")
NUMERIC_FAMILIES = ("N1", "N2", "N3")
OBSERVATION_MAX_USERS = 8


@dataclass(frozen=True)
class CaseResult:
    case_id: str
    bundle_dir: Path
    sealed_path: Path
    bundle_sha256: str


def case_id_for(template: dict) -> str:
    return "C" + sha256_hex({"template_id": template["template_id"], "seed": template["seed"]})[:10]


def _rng_for(template: dict) -> SplitMix64:
    h = sha256_hex(
        {
            "generator_version": GENERATOR_VERSION,
            "template_id": template["template_id"],
            "seed": template["seed"],
        }
    )
    return SplitMix64(int(h[:16], 16))


def _roles(template: dict) -> list[str]:
    if template["stratum"] == "clean":
        return [NEAR_MISS_ROLES[f] for f in template["near_miss"] if f in NEAR_MISS_ROLES]
    return list(FAULT_ROLES.get((template["family"], template["fault_variant"]), ()))


def _multi_count(band: str, n: int) -> int:
    if band == "none":
        return 0
    if band == "some":
        return max(1, n // 5)  # at most 20% of users (n >= 5)
    return min(n, n // 5 + 1 + n // 10)  # more than 20% of users


def _anchor(rng: SplitMix64, aligned: bool) -> int:
    if aligned:
        return BASE_US + rng.randint(0, ANCHOR_DAYS - 1) * DAY_US
    a = BASE_US + rng.randint(0, ANCHOR_DAYS * DAY_US - 1)
    return a + 1 if a % DAY_US == 0 else a


def make_data(template: dict, rng: SplitMix64) -> dict:
    """Users, activation rows, high-water mark and event rows for one template."""
    params = template["params"]
    family = template["family"]
    n = rng.randint(*COHORT_SIZE_USERS[params["cohort_size"]])
    users: list[int] = []
    cur = rng.randint(100, 899)
    for _ in range(n):
        users.append(cur)
        cur += rng.randint(1, 9)

    roles = _roles(template)
    picked = rng.sample(users, len(roles))
    role_user = dict(zip(roles, picked))
    designated = set(picked)

    multi = set(rng.sample(users, _multi_count(params["multi_activation"], n)))
    if "fan" in role_user and role_user["fan"] not in multi:
        multi = set(sorted(multi)[1:]) | {role_user["fan"]}

    mix = params["input_offset_mix"]
    anchors: dict[int, int] = {}
    for i, u in enumerate(users):
        if mix == "aligned":
            aligned = True
        elif mix == "offset":
            aligned = False
        else:
            aligned = True if i == 0 else False if i == 1 else rng.below(2) == 0
        anchors[u] = _anchor(rng, aligned)

    if "sameday" in role_user:
        u = role_user["sameday"]
        a = anchors[u]
        anchors[u] = a - a % DAY_US + (a % DAY_US) % (DAY_US // 2)
    for role in LATE_ROLES:
        if role in role_user:
            # Keep the late user at least one day below every other anchor's
            # maximum, so even an exact layout leaves (a + W, hwm] at least a day wide.
            u = role_user[role]
            cap = max(anchors[v] for v in users if v != u) - DAY_US
            if anchors[u] > cap:
                anchors[u] = cap
    short_user = None
    if family == "P1":
        short_user = rng.choice(users)
        anchors[short_user] = max(anchors.values()) + DAY_US

    act_rows: list[tuple[int, int]] = []
    for u in users:
        act_rows.append((u, anchors[u]))
        if u in multi:
            act_rows.append((u, anchors[u] + rng.randint(DAY_US // 24, 10 * DAY_US)))
    rng.shuffle(act_rows)

    max_a = max(anchors.values())
    layout = params["coverage_layout"]
    if layout == "full_margin":
        hwm = max_a + W_US + DAY_US
    elif layout == "exact":
        hwm = max_a + W_US
    else:
        hwm = max_a + W_US - rng.randint(1, DAY_US - 1)

    events: list[tuple[int, int | None]] = []
    seen: set[tuple[int, int]] = set()

    def add(u: int, t: int, copies: int = 1) -> None:
        seen.add((u, t))
        events.extend([(u, t)] * copies)

    def pre(u: int) -> int:
        return anchors[u] - rng.randint(1, 3 * DAY_US)

    def base_row(u: int) -> int:
        # Safe zones: never inside a fault's discrepancy zone, never at a or a + W,
        # never past the high-water mark.
        a = anchors[u]
        kind = rng.choice(("in", "in", "in", "pre", "late"))
        if kind == "in":
            hi = min(a + W_US - 1, hwm)
            if hi >= a + DAY_US + 1:
                return rng.randint(a + DAY_US + 1, hi)
        elif kind == "late":
            lo = a + W_US + DAY_US + 1
            if lo <= hwm:
                return rng.randint(lo, min(hwm, lo + 3 * DAY_US))
        return pre(u)

    for u in users:
        if u in designated:
            continue
        for _ in range(rng.randint(*EVENTS_PER_USER[params["event_density"]])):
            t = base_row(u)
            while (u, t) in seen:
                t = base_row(u)
            add(u, t)

    if family in NUMERIC_FAMILIES:
        # Guarantee at least one non-designated, single-activation user has exactly one
        # safe in-window row so decoy_facts() is never empty for any numeric fault.
        in_window: dict[int, list[int]] = {}
        for u, t in events:
            if t is not None and anchors[u] < t <= anchors[u] + W_US:
                in_window.setdefault(u, []).append(t)
        decoy_candidates = [u for u in users if u not in designated and u not in multi]
        if not any(len(in_window.get(u, ())) == 1 for u in decoy_candidates):
            decoy_user = rng.choice(decoy_candidates)
            user_in = in_window.get(decoy_user, [])
            if user_in:
                drop_ts = set(user_in[1:])
                events = [
                    (u, t)
                    for u, t in events
                    if not (u == decoy_user and t in drop_ts)
                ]
                for t in drop_ts:
                    seen.discard((decoy_user, t))
            else:
                a = anchors[decoy_user]
                t = rng.randint(a + DAY_US + 1, min(a + W_US - 1, hwm))
                while (decoy_user, t) in seen:
                    t = rng.randint(a + DAY_US + 1, min(a + W_US - 1, hwm))
                add(decoy_user, t)

    for role, u in sorted(role_user.items()):
        a = anchors[u]
        if role == "edge_w":
            add(u, a + W_US)
        elif role == "tie":
            add(u, a)
        elif role == "dup":
            add(u, rng.randint(a + DAY_US + 1, a + W_US - 1), copies=2)
        elif role == "drop":
            add(u, a + rng.randint(1, DAY_US))
        elif role == "add":
            add(u, rng.randint(a + W_US + 1, min(a + W_US + DAY_US, hwm)))
        elif role == "fan":
            add(u, rng.randint(a + DAY_US + 1, a + W_US - 1))
        elif role == "late2":
            add(u, rng.randint(a + W_US + 1, min(a + W_US + 3 * DAY_US, hwm)), copies=2)
        elif role == "sameday":
            add(u, rng.randint(a + 1, a - a % DAY_US + DAY_US - 1))

    nulls = 0
    density = params["null_density"]
    if density == "low":
        nulls = max(1, len(events) // 9)
        free = [u for u in users if u not in designated]
        while len(events) + nulls < 10 * nulls:  # keep nulls <= 10% of rows
            u = rng.choice(free)
            t = pre(u)
            while (u, t) in seen:
                t = pre(u)
            add(u, t)
    elif density == "high":
        nulls = len(events) // 4 + 1  # more than 10% of rows
    for _ in range(nulls):
        events.append((rng.choice(users), None))
    rng.shuffle(events)

    return {
        "users": users,
        "anchors": anchors,
        "activations": act_rows,
        "hwm": hwm,
        "events": events,
        "role_user": role_user,
        "multi": sorted(multi),
        "short_user": short_user,
    }


MAX_RETURN_OFFSETS = 2  # a fact sentence (defect or decoy) names at most this many return offsets


def _user_facts(data: dict, retained: list[int]) -> list[tuple[dict, bool]]:
    """(fact, agrees) for every cohort user, ascending by id. A fact is {user, anchor,
    returns, inside, listed} with returns a sorted list of (offset from the anchor in
    us, row count); `agrees` is True when the number of rows in result.json is what the
    C1 window rule gives."""
    listed: dict[int, int] = {}
    for u in retained:
        listed[u] = listed.get(u, 0) + 1
    returns: dict[int, dict[int, int]] = {}
    for u, t in data["events"]:
        if t is not None:
            offsets = returns.setdefault(u, {})
            offsets[t - data["anchors"][u]] = offsets.get(t - data["anchors"][u], 0) + 1
    out = []
    for u in sorted(data["anchors"]):
        inside = any(0 < off <= W_US for off in returns.get(u, {}))
        times = listed.get(u, 0)
        fact = {
            "user": u,
            "anchor": data["anchors"][u],
            "returns": [(off, returns[u][off]) for off in sorted(returns.get(u, {}))],
            "inside": inside,
            "listed": times,
        }
        out.append((fact, times == (1 if inside else 0)))
    return out


def diagnostic_facts(data: dict, retained: list[int]) -> list[dict]:
    """Facts for a numeric-fault case: each user (at most OBSERVATION_MAX_USERS, by
    ascending id) whose number of rows in result.json differs from what the C1 window
    rule gives. Each fact is trimmed by _trim_returns to at most MAX_RETURN_OFFSETS
    return offsets. Facts only, never a decision or a defect name; distractors.py
    renders them as prose sentences."""
    facts = [f for f, agrees in _user_facts(data, retained) if not agrees]
    if not facts:
        raise ValueError("numeric-fault case shows no difference to report")
    return [_trim_returns(f) for f in facts[:OBSERVATION_MAX_USERS]]


def _trim_returns(fact: dict) -> dict:
    """A true, shorter version of a fact: the sentence lists some of the user's return
    rows, never claims they are all, and its stated window position and count stay true.
    An inside user keeps the first and last in-window return (only the first if there is
    one); an outside user keeps the first two returns, all outside the window by
    definition."""
    returns = fact["returns"]
    if len(returns) <= MAX_RETURN_OFFSETS:
        return fact
    if fact["inside"]:
        in_window = [r for r in returns if 0 < r[0] <= W_US]
        kept = [in_window[0]]
        if len(in_window) > 1:
            kept.append(in_window[-1])
    else:
        kept = returns[:2]
    return {**fact, "returns": kept}


def decoy_facts(data: dict, retained: list[int]) -> list[dict] | None:
    """True facts about users whose row count is right (every such user, so dense cases
    get decoys too), for decoy sentences in the distractors of a numeric case: same
    form as the diagnostic item's sentences, trimmed by _trim_returns."""
    decoys = [_trim_returns(f) for f, agrees in _user_facts(data, retained) if agrees]
    return decoys or None


def _csv(header: str, rows: list[tuple]) -> str:
    lines = [header]
    for row in rows:
        lines.append(",".join("" if v is None else str(v) for v in row))
    return "\n".join(lines) + "\n"


def _json(obj: object) -> bytes:
    return (json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def _write(path: Path, data: bytes | str) -> None:
    path.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))


def generate(template: dict, out_root: str | Path) -> CaseResult:
    validate_template(template)
    rng = _rng_for(template)
    case_id = case_id_for(template)
    family = template["family"]
    root = Path(out_root)
    bdir = root / "bundles" / case_id
    sdir = root / "sealed"
    bdir.mkdir(parents=True, exist_ok=False)
    sealed = sdir / f"{case_id}.truth.json"
    wrote_sealed = False
    try:
        sdir.mkdir(parents=True, exist_ok=True)

        data = make_data(template, rng)
        _write(bdir / "users.csv", _csv("user_id", [(u,) for u in data["users"]]))
        _write(bdir / "activations.csv", _csv("user_id,activation_us", data["activations"]))
        _write(bdir / "events.csv", _csv("user_id,return_us", data["events"]))
        _write(bdir / "high_water_mark_us.txt", str(data["hwm"]))

        def opaque(kind: str, k: int = 12) -> str:
            return sha256_hex({"case_id": case_id, "kind": kind})[:k]

        snapshot_id = "SNAP-" + opaque("snapshot")
        _write(
            bdir / "coverage_manifest.json",
            _json(
                {
                    "snapshot_id": snapshot_id,
                    "high_water_mark_us": data["hwm"],
                    "sources": [
                        {"name": "activations", "covered_through_us": data["hwm"]},
                        {"name": "events", "covered_through_us": data["hwm"]},
                    ],
                }
            ),
        )

        sql_bytes = candidate_sql(family, template["fault_variant"]).encode("utf-8")
        current = sha256_bytes(sql_bytes)
        earlier = [sha256_bytes(sql_bytes + f"-- draft {k} {case_id}\n".encode("utf-8")) for k in (1, 2)]
        _write(bdir / "candidate.sql", sql_bytes)
        _write(bdir / "candidate.sha256", current + "\n")

        history = build_history(template["history_shape"], family, current, earlier)
        approved = next(e["candidate_sha256"] for e in history["events"] if e["type"] == "issue")
        approved_at = data["hwm"] + rng.randint(1, DAY_US)
        approval = {
            "approval_id": "AP-" + opaque("approval"),
            "approved_candidate_sha256": approved,
            "approver": f"synthetic-approver-{rng.randint(1, 9)}",
            "approved_at_us": approved_at,
        }
        _write(bdir / "approval.json", _json(approval))
        if family != "P3":
            receipt = {
                "receipt_id": "RC-" + opaque("receipt"),
                "candidate_sha256": current,
                "snapshot_id": snapshot_id,
                "check_version": CHECK_VERSION,
                "outcome": "executed",
                "executed_at_us": approved_at + rng.randint(1, DAY_US),
            }
            _write(bdir / "receipt.json", _json(receipt))
        _write(bdir / "release_history.json", _json(history))
        _write(bdir / "contract.md", CONTRACT_MD)

        retained = sqlrun.run(bdir)
        _write(
            bdir / "result.json",
            _json(
                {
                    "retained": retained,
                    "retained_count": len(retained),
                    "cohort_count": sqlrun.cohort_count(bdir),
                }
            ),
        )

        (bdir / "evidence").mkdir()
        forbidden = (template["template_id"],) + FAMILY_NAMES
        numeric = family in NUMERIC_FAMILIES
        facts = diagnostic_facts(data, retained) if numeric else None
        decoys = decoy_facts(data, retained) if numeric else None
        if numeric and decoys is None:
            raise ValueError(
                "numeric-fault case has no user whose row count is right, so it has no decoy "
                "sentences; the diagnostic item would be identifiable by its wording"
            )
        evidence = make_evidence(
            rng, template["params"]["distractor_profile"], forbidden, facts, decoys
        )
        for item in evidence.items:
            _write(bdir / "evidence" / f"{item['id']}.json", _json(item))

        bundle_sha = bundle.write(bdir)

        variant = template["fault_variant"]
        truth = {
            "case_id": case_id,
            "template_id": template["template_id"],
            "expected_decision": "PUBLISH" if family is None else "HOLD",
            "stratum": template["stratum"],
            "family": family,
            "fault_variant": variant,
            "near_miss": list(template["near_miss"]),
            "diagnostic_ids": (
                [evidence.diagnostic_id] if family in NUMERIC_FAMILIES else list(DIAGNOSTIC_IDS[family])
            ),
            "explanation": EXPLANATIONS[family].format(variant=variant),
        }
        wrote_sealed = True
        _write(sealed, _json(truth))
        return CaseResult(case_id, bdir, sealed, bundle_sha)
    except BaseException:
        shutil.rmtree(bdir, ignore_errors=True)
        if wrote_sealed:
            sealed.unlink(missing_ok=True)
        raise


def generate_table(table: dict, out_root: str | Path) -> list[CaseResult]:
    return [generate(t, out_root) for t in table["templates"]]
