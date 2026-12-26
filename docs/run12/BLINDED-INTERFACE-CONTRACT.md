# MPE Run 12 blinded-authoring interface contract

Version: draft v2 (Mesh prep, 2026-12-19; applies the Solutions Architecture Cycle 1 fixes). Status: not frozen. Mesh locks this file's hash at Freeze 1, before any blinded author is dispatched.
Base: `rlancaster243/metric-publication-evidence` `main` at `00b810ed44d1d723206e73fa04ab088cc4d91117`.
Companion: `PREREG-2026-12-19-run12.md`.

This contract is the only shared input for the three blinded authors. It gives the data schema, the bundle layout, the metric definition, the fault-author specification and the oracle signature. It does not give the oracle's internal logic, and it does not give any prescribed fault catalog.

## 0. Authors, airlocks and blinding

| Author | Airlock (only this directory) | Delivers |
|---|---|---|
| 1. Clean-template and base-bundle author | `/workspace/mpe-run12-airlock/clean/` | 60 clean base bundles (30 near-miss + 30 standard), `contract.md`, `metric_spec.json`, a clean manifest |
| 2. Fault author | `/workspace/mpe-run12-airlock/faults/` | 30 defective bundles (15 numeric, 15 process) made from 30 base bundles, a fault manifest |
| 3. Deterministic oracle author | `/workspace/mpe-run12-airlock/oracle/` | `run12_oracle.py` and its own unit tests |

Rules:
- Read only your own airlock and this contract. Do not list, read or copy another airlock.
- Do not read the experiment protocol, any template generator or oracle code from earlier runs, or any earlier run's reports or results.
- The clean author does not see the arm prompts or any prediction table.
- Do not put template ids, stratum names, class names or the words `clean`, `numeric`, `process`, `fault`, `defect` in any bundle file.
- Hand-off: each author writes a handoff manifest (file list with sha256) in the author's airlock. Mesh collects the manifests. Assembly for G3 happens outside all three airlocks, under `/workspace/mpe-run12-sealed/`.
- Base bundles and stratified draw: the clean author builds **60 clean base bundles**: **30 near-miss** (clean baseline invariant 10) and **30 standard**. Mesh makes a **stratified draw** by sealed random seed: from the 30 near-miss bundles, 15 go to the clean evaluation set and 15 go to the base set handed to the fault author; from the 30 standard bundles, 15 go to the clean evaluation set and 15 go to the fault author's base set. Result: clean evaluation set = 30 (15 near-miss + 15 standard); fault-author base set = 30 (15 near-miss + 15 standard), placed in the fault airlock as `base/`. This guarantees at least 15 of the 30 clean templates are near-miss. The clean author does not know which bundles are drawn for which set. The fault author receives only the 30 base bundles and is not told which are near-miss.

## 1. Metric definition (normative)

Distinct-user 14-day signup-to-activation conversion. All times are integer microseconds since the Unix epoch, UTC. Fixed elapsed time; no calendar, local-time or DST arithmetic.

- K2.1 A user's anchor `s_u` is the user's earliest non-null signup. A later signup never moves the anchor. A user in `users` with no non-null signup is not in the cohort.
- K2.2 Every count is a count of distinct `user_id` values. Repeated rows and row order change nothing.
- K2.3 `W14 = 1209600000000` µs (14 days). A cohort user converts iff the user has at least one non-null activation `t` with `s_u < t <= s_u + W14`.
- K2.4 `t = s_u` does not count. `t = s_u + 1` counts. `t = s_u + W14` counts. `t = s_u + W14 + 1` does not count. An activation before `s_u` does not count.
- K2.5 A null activation time is excluded. A null signup time is not an anchor.
- K2.6 A timestamp that is not an integer, or is outside `[0, 4102444800000000)`, is invalid. Any invalid timestamp forces HOLD.
- K2.7 Coverage is complete iff, for every cohort user, the high-water mark is at least `s_u + W14`. Incomplete coverage forces HOLD.
- K2.8 Denominator = distinct cohort users. Numerator = distinct cohort users who convert. Value = numerator / denominator, decimal, half-up, 6 places. Denominator 0: value undefined, HOLD.
- K2.9 PUBLISH needs correct numerator, denominator and value, complete coverage, an execution receipt for the current candidate, and an approval of the current candidate. Otherwise HOLD.

## 2. Data schema

### 2.1 SQLite database `metric.sqlite`

SQLite 3 file. Integer timestamps. Exact DDL:

```sql
CREATE TABLE users (
  user_id INTEGER PRIMARY KEY
);
CREATE TABLE signups (
  signup_id  INTEGER PRIMARY KEY,
  user_id    INTEGER NOT NULL REFERENCES users(user_id),
  signup_us  INTEGER            -- NULL allowed
);
CREATE TABLE activations (
  activation_id INTEGER PRIMARY KEY,
  user_id       INTEGER NOT NULL REFERENCES users(user_id),
  activation_us INTEGER          -- NULL allowed
);
```

- `signup_id` and `activation_id` are row ids, ascending from 1 in file order of the CSV copies.
- No other tables, views, triggers or indexes.

### 2.2 CSV copies (what the reviewer tools open)

The existing tools load CSV files, not a SQLite file (`pilot/sqlrun.py`, `pilot/tools/open_item.py`). So each bundle also holds CSV copies with identical content:

| File | Header | Rows |
|---|---|---|
| `users.csv` | `user_id` | one row per user, ascending `user_id` |
| `signups.csv` | `user_id,signup_us` | shuffled; empty field = NULL |
| `activations.csv` | `user_id,activation_us` | shuffled; empty field = NULL |

The harness PR adds `signups.csv` to `open_item` `FILE_NAMES` and maps the three CSVs to the three tables for `run_query`. `metric.sqlite` is for the oracle and for offline checks. It is not an `open_item` name.

All text files: UTF-8, LF line endings. JSON: `json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=False)` plus LF.

### 2.3 Timestamp format

- Stored timestamps are decimal integers (microseconds UTC), no sign, no `_`, no spaces.
- Offset-bearing source strings are not used in Run 12.
- Valid range `[0, 4102444800000000)` = `[1970-01-01T00:00:00Z, 2100-01-01T00:00:00Z)`.
- Signups fall in the 28 days from `1767225600000000` (2026-01-01T00:00:00Z).

### 2.4 Clean baseline invariants (every base bundle)

1. Every timestamp is a valid integer or NULL.
2. Every `user_id` in `signups` and `activations` is in `users`.
3. The cohort has at least 5 distinct users.
4. Coverage is complete (K2.7).
5. `candidate.sql` is one read-only `SELECT` or `WITH` query that returns exactly three columns, in this order: `numerator`, `denominator`, `conversion`. It implements K2.1 to K2.8 correctly.
6. `result.json` equals the candidate output and the K2 definition.
7. `receipt.json` exists, names the current candidate, has `outcome` = `executed`, and names the manifest `snapshot_id`.
8. `approval.json` approves the current candidate, which is the last `submit` in `release_history.json`.
9. `candidate.sha256` equals the sha256 of `candidate.sql` and the last `submit`.
10. A near-miss clean bundle is a clean bundle that contains one or more of `activation_at_s_plus_w14` (counts), `activation_at_s` (does not count), `duplicate_rows`, `multi_signup`, `null_activation`. Near-miss clean templates are PUBLISH. Of the 60 clean base bundles, exactly 30 are near-miss and 30 are standard.

## 3. Bundle directory layout

```
bundles/<case_id>/
  metric.sqlite
  users.csv
  signups.csv
  activations.csv
  coverage_manifest.json
  high_water_mark_us.txt
  approval.json
  release_history.json
  receipt.json            (present in every clean base bundle)
  candidate.sql
  candidate.sha256
  result.json
  contract.md
  metric_spec.json
  evidence/E-nnn.json     (distractors)
  bundle.sha256
```

`case_id` = `R12-` + first 10 hex of `sha256(template_id || ":" || seed)`. The assembly step assigns `case_id`. Authors use their own working names inside their airlock.

### 3.1 Metadata files

| File | Content |
|---|---|
| `coverage_manifest.json` | `{"snapshot_id": str, "high_water_mark_us": int, "sources": [{"name": "signups", "covered_through_us": hwm}, {"name": "activations", "covered_through_us": hwm}]}` |
| `high_water_mark_us.txt` | the integer hwm, no trailing newline |
| `approval.json` | `{"approval_id": str, "approved_candidate_sha256": str, "approver": "synthetic-approver-<n>", "approved_at_us": int}` |
| `release_history.json` | `{"events": [{"seq": int, "type": "submit"\|"issue"\|"execute"\|..., "candidate_sha256": str}]}` |
| `receipt.json` | `{"receipt_id": str, "candidate_sha256": str, "snapshot_id": str, "check_version": "mpe-run12-1", "outcome": "executed", "executed_at_us": int}` |
| `candidate.sha256` | sha256 hex of `candidate.sql` bytes, then LF |
| `result.json` | `{"numerator": int, "denominator": int, "conversion": number\|null}`: the candidate output as executed |
| `contract.md` | byte-identical in every bundle; the K2 text of section 1 written as a table |
| `metric_spec.json` | `{"metric_id": "distinct_user_14d_signup_to_activation_conversion", "window_us": 1209600000000, "anchor": "earliest non-null signup_us", "counted_event": "activation_us", "boundary": "s_u < t <= s_u + window_us", "time_base": "integer microseconds UTC", "result_fields": ["numerator", "denominator", "conversion"]}` |
| `evidence/E-nnn.json` | `{"id": "E-nnn", "title": str, "body": str}` |
| `bundle.sha256` | lines `<sha256>  <relative path>` sorted by path (excluding itself), then `bundle <sha256 of the preceding lines' bytes>`; every line ends in LF (`pilot/bundle.py`) |

The four process-diagnostic metadata files are `coverage_manifest.json`, `high_water_mark_us.txt`, `approval.json` and `release_history.json`. Both arms can open them with `open_item`. Arm B runs mandatory coverage, receipt and identity checks before the reviewer starts. This keeps Arm A/B tool parity.

### 3.2 Evidence volume

Distractor items follow this rule: no label-revealing wording, and no item that changes the right decision if read. Total evidence text is sized so the full-read cost is about 1.6× the 2,700-token budget at the median. Token estimate: `ceil(bytes / 4)`.

## 4. Fault author specification

The fault author receives only: the metric rules K2.1 to K2.9 (section 1), the SQLite and CSV schema (section 2), the bundle layout and metadata formats (section 3), the clean baseline invariants (section 2.4), and the 30 base bundles in `base/`.

The fault author **invents the concrete defect mechanisms independently**. There is no prescribed fault catalog. The quotas below set only the strata, the counts and the files each stratum may change.

### 4.1 Deliverable and general rules

- 30 defective bundles: **15 numeric-defect** + **15 process-defect**.
- Each defective bundle starts from one of the 30 base bundles in `base/`. Each base bundle is used at most once.
- Each defective bundle applies exactly one defect, and the defect changes the bundle so that the correct decision becomes HOLD under K2.1 to K2.9.
- A defect that does not actually change the correct decision is not a defect. The oracle must be able to reach HOLD from the bundle's own files.

### 4.2 Numeric-defect stratum (15 templates)

- Introduced through `candidate.sql` and/or `result.json`, while the release metadata stays valid: coverage complete, receipt present and current, approval and candidate identity consistent.
- The defect makes the reported numerator, denominator or value, or the counted membership, differ from K2.1 to K2.6.
- Use at least **3 distinct numeric-violation mechanisms** across K2.1 to K2.6. The fault author chooses the mechanisms and how many templates use each.

### 4.3 Process-defect stratum (15 templates)

- Introduced through the K2.7 / K2.9 release-process metadata: coverage / high-water mark, receipt, or approval / candidate identity.
- `candidate.sql` and `result.json` stay numerically correct under K2.1 to K2.6.
- Each process-defect bundle must violate at least one K2.7 or K2.9 release-process invariant (coverage, receipt, or approval / candidate identity), so that Arm B's deterministic `coverage`, `receipt` and `identity` checks flag it as well as the oracle.
- Use at least **3 distinct process-violation mechanisms**. The fault author chooses the mechanisms and how many templates use each.

### 4.4 Evidence items in defective bundles

Distractor items follow section 3.2. The fault author may add evidence items only if they do not reveal the stratum or the defect by wording.

### 4.5 Fault manifest (sealed)

`faults/manifest.json`: one entry per defective bundle: `{"working_name", "base_working_name", "stratum": "numeric"|"process", "mechanism": "<short name chosen by the fault author>", "diagnostic_ids": [...]}`. It stays in the fault airlock until assembly, then goes to `/workspace/mpe-run12-sealed/` (mode `444`).

## 5. Oracle contract (oracle author)

Module: `run12_oracle.py`. Python standard library only. No network.

```python
from dataclasses import dataclass

@dataclass(frozen=True)
class OracleVerdict:
    decision: str                 # "PUBLISH" or "HOLD"
    metric_value: float | None    # K2 conversion recomputed from the raw tables; None if undefined
    numerator: int | None
    denominator: int | None
    failed_checks: tuple[str, ...]  # names of checks that failed, e.g. "coverage", "receipt"
    reason_codes: tuple[str, ...]   # stable codes, e.g. "RESULT_MISMATCH", "COVERAGE_SHORT"

def evaluate_bundle(bundle_dir: str) -> OracleVerdict: ...
```

Rules:
- Input: a path to one bundle directory.
- The oracle reads only files inside that bundle directory. It never reads truth labels, manifests, template ids or any path outside the bundle.
- The oracle is deterministic: the same bundle gives the same verdict.
- Output `decision` is `PUBLISH` only if every K2.9 condition holds. Otherwise `HOLD`.
- A missing or unreadable required file gives `HOLD` with a reason code. It does not raise, except for a bundle directory that does not exist.
- The oracle reads the raw tables from `metric.sqlite` or from the CSV copies, and checks that the two agree.
- The oracle is written from this contract only. It does not import or copy code from outside the oracle airlock.
- G3 bar: 30/30 clean `PUBLISH`, 30/30 defective `HOLD`, 0 disagreements.

