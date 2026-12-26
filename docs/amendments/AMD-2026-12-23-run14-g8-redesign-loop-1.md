[register: ste-core]
# Run 14 G8 redesign loop 1

This amendment records Option A under Section 7.2 of `docs/RUN14-PREREGISTRATION.md`.
The Professor and the Principal Architect agreed on this option.

## Live G8 attempt 2

Attempt 2 used base commit `ec8a8a6477a2d7852916489092f51d91e85c8d9a`.
The baseline gave the right reason in 18/24 cases (75.0%).
The 95% Wilson CI was [55.1%, 88.0%].
The count exceeded the limit of 16.

The run had 0 format failures and 0 timeouts.
It cost `$0.143337828`.
The result was `sealing_authorized=false`.

The fresh directory `/workspace/mpe-run14-live-results-v2/g8-live/` starts its local log at `g8-attempt-1.json`.
The report `/workspace/mpe-run14-live-results-v2/g8_attempt2_stop_report.json` identifies this run as attempt 2.
The two input files in that directory have these SHA-256 values.

| File | SHA-256 |
|---|---|
| `g8_records.jsonl` | `e10132378418164f4a7c6cbe4a300c8e02b2b15b2ba08f45fb22afd5f29a78c1` |
| `g8_labels.json` | `8659b3dc64ec59a2397001f2f305d1a5b2324d4485991fbfb736e32ef363165c` |

## Loop 1 changes

1. `pilot/run14/de_faults.py` groups pickup hours into 10 to 12 partitions.
   Sparse slices use all 12 windows.
   Each trace uses Unix seconds and hexadecimal attempt IDs.
   The case hash selects 2 or 3 aborted attempts and 2 or 3 partitions for backfill only in the clean replay.
   It also selects 1 or 2 late writes and 0 to 2 loads for the next cycle.
   Those loads start after publication.
   A fault leaves all these events in place.
   Initial loads and all retries start 0 to 99 seconds into their respective windows.
   A case hash delays retries and late writes by one or two windows of 120 seconds.
   The last interior partition has only one window left.
   Benign retries abort 1 to 19 seconds after they start, before publication.
   Commits use ten-second intervals.
   Ordinary watermarks follow the first commit by 1 to 10 seconds and precede publication.
   Each benign pair uses one attempt for an ordinary write and a backfill.
   A case hash selects the order for each pair.
   Separate hashes set the clocks and the attempt IDs.
   An S1 retry makes an ordinary write after a backfill by another attempt.
   Two ordinary writes on the same partition would identify S1.
   Watermarks cover one more partition at each step.
   Each S1 to S4 fault occurs in an interior partition.
   Case hashes vary the backfill positions, retry times, duplicate write times and S3 watermark lead.
2. T2 drops 1 to 3 eligible rows from the smallest eligible pickup zone.
   T4 changes one hexadecimal digit in the dated snapshot ID.
   The case hash selects the digit.
   T3 keeps the same `rollup_*_rows` counts.
3. `pilot/run14/arms.py` puts all six pipeline files before `slice.txt` in the common catalog.
   All arms keep the same 14 files and cache rules.
4. `pilot/run14/checks.py` reports `non_ok_count`.
   Each live record must have `status="ok"` for sealing.
   If all records omit status, the legacy `passed` field reports the threshold check.
   A legacy pass leaves `live_calibration_status` pending and blocks sealing.
   A pending legacy result permits another attempt within the limit of three.
   A failed threshold check gives a failed status.
   A missing status in a mixed batch fails the live check.
   The format failure guard stays in effect.
   Dry previews stay pending and cannot authorize sealing.

## Offline checks and scope

Loop 1 used only the 24 G8 dev cases.
The Lean checker and the independent reference agreed with the expected family in 24/24 cases.
Each SQL replay reproduced `result.json`.
All 24 bundle hashes matched the checker certificates.
The G7 maximum estimate for 14a was 11,212 tokens, below 50,000.
For 14b, `checks.g7_14b` estimated a maximum of 16,110 total tokens, below 32,768.
Verification with the pinned tokenizer remains pending.

Loop 1 made zero live API calls and had no access to sealed Set A or Set B evaluations.
Pass 4 excluded `test_both_years_and_g7` because it builds splits A and B.
There were no changes to power, scoring, Lean, or TLA+.

## Remaining clues in the dev cases

K is the partition count.
We grouped the 24 dev cases by each feature or combination.
For each group, we counted the most frequent label.
The sum gives the best lookup score on these cases.
We used these cases to compare designs.
These scores do not predict results on new cases.
The dev set has no clean cases.

| Features | Correct labels |
|---|---|
| One fixed label | 3/24 |
| K | 4/24 |
| Loads | 10/24 |
| Commits | 9/24 |
| Loads minus K | 9/24 |
| Commits minus K | 8/24 |
| Aborted loads | 5/24 |
| Non-aborted loads | 9/24 |
| Non-aborted loads minus K | 8/24 |
| Ordinary commits | 8/24 |
| Backfill commits | 8/24 |
| Distinct backfill ranges | 7/24 |
| Partitions with a backfill then an ordinary write | 7/24 |
| Partitions with an ordinary write then a backfill | 6/24 |
| Both order counts together | 9/24 |
| Repeated backfill ranges | 6/24 |
| Sorted counts of distinct load attempts per partition | 11/24 |
| Non-aborted loads without a commit | 8/24 |
| Starts with a remainder above 16 after division by 120 | 10/24 |
| Same count for non-aborted loads | 10/24 |
| Gaps below 30 seconds between consecutive commits | 7/24 |
| Starts one window late before publication | 9/24 |
| Starts two windows late before publication | 8/24 |
| Both delay counts together | 12/24 |
| Watermarks on ten-second boundaries | 7/24 |
| Minimum commit gap | 9/24 |
| Loads minus K and commits minus K | 11/24 |
| Loads and commits | 12/24 |
| K, loads and commits | 13/24 |
| K, loads, commits, aborted loads and distinct ranges | 18/24 |
| Aborted loads, ordinary commits, distinct ranges and uncommitted non-aborted loads | 19/24 |
| Loads, commits, starts above remainder 16 and gaps below 30 seconds | 21/24 |
| Month, K, loads, commits and zero quarantine | 23/24 |
| Same features plus aborted loads | 23/24 |
| Same features plus aborted loads and distinct ranges | 23/24 |

The six S1 and S4 retry remainders were 54, 33, 53, 48, 86 and 54.
Initial loads also had each of these values.
All retries use the first 16 hexadecimal digits of `digest(pid + "/retry")`.
The retry ID alone does not distinguish an abort from a fault.
Counts still give a clue.
Four retries occurred in all three S1 cases, one S4 case and no other cases.

We numbered partitions from zero and used the first load window as the origin.
We counted a start one window late if its window number exceeded its partition index by one.
This occurred in all six S1 and S4 cases, 13 of 18 other cases and 19 of 24 clean replays.
The fault retry itself started one window late in two cases per family and two windows late in the third.

We took the first start one window late in log order.
We predicted S1 for two commits on that partition and S4 otherwise.
This rule identified 2 of 3 S1 cases and 3 of 3 S4 cases.
It predicted S1 once and S4 twelve times in the other 18 cases.
It predicted S1 twice and S4 seventeen times in the 24 clean replays.

The old attempt ID rule matched 30 of 283 positive watermark lags.
A watermark fell on a ten-second boundary in all three S3 cases and 17 of 21 other cases.
All three S3 cases still have one watermark before the first commit for its partition.
Some individual counts still give clues.
For example, only S4 had 18 loads and only S1 had 11 ordinary commits.
The full date and the known schedule still identify all labels.
Only T3 has zero quarantined rows in these cases.

A backfill preceded an ordinary write on the same partition in all three S1 cases.
This order also occurred in 13 of 21 other cases, including all three S4 cases.
It occurred in 15 of 24 clean replays of the same slices.
Each count for either order occurred in more than one family.
The two counts together still give clues.
Only two S1 cases had two backfills followed by ordinary writes and one pair in the other order.
A change of attempt between writes on one partition identifies S1.

The S2 rule tests for a repeated backfill range.
All three S2 cases have one repeat.
Any repeat in another family would also fail S2.
The load counts include starts in the first 99 seconds after publication.
Without these starts, only S4 would have an uncommitted non-aborted load in the log.
If we exclude those starts, only S1 and S4 have K plus one non-aborted loads.
Only S4 has a non-aborted load without a commit at publication.
Loop 2 retains the T3 rollup review.

## Y-N4 loop dependence

Attempt 2 informed this redesign.
The attempts are dependent, so the independence estimate of 0.058 can understate the risk of a false pass.
One redesign loop remains after Loop 1.

## Section 14 hash updates

Section 14 updates these SHA-256 values.

- `pilot/run14/arms.py` changed from `c3f2b7c7cbbca2f7710d90f3730d233c937bf34097eeb4c807a597a1a7603b2b` to `41b2353bd4d3117774eb8c9ece2a42e06a940c4a861f33d6808bae82c5b3e33e`.
- `pilot/run14/checks.py` changed from `6e9132f81b11395938ebd2eaa7ba633f1f664463f7efba1342d9986b81639bf1` to `7f92406b141ae2a32904905834d5617bc26e0b5e478e815855d3e4189e9847d2`.
- `pilot/run14/de_faults.py` changed from `bea886be020347c40aba2e751ae81a00c2f3a22570be11f59f43d666c4de7ac4` to `47f1e71a312b1527d55417d386048f09c3482265095a30128c1fe1f2933edde7`.
