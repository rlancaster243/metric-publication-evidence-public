[register: ste-core]
# AMD-2026-12-23: Run 14 G8 adapter fix and fail-closed calibration guard

Status: implemented on `pilot/run14/adapters.py` and `pilot/run14/checks.py`.
Amends: Run 14 preregistration (`docs/RUN14-PREREGISTRATION.md`), Section 14 hash table.
New tests: `pilot/tests/test_run14_g8_fix.py`.
Unchanged: formal Lean files, TLA+ files, `pilot/run10` through `pilot/run13`, and all existing Run 14 test files.

## Why this amendment is needed

Live G8 attempt 1 ran on base commit `286ae7eb421c82ff61fabda3b1448d3f672c0238`.
The attempt spent `$0.145979`.
All `24/24` live `G0-B` calls to `deepseek-flash` returned status `format_failure`.
The attempt made zero Set A calls, zero Set B calls, and zero probe calls.
The attempt sealed nothing.

Each call used `completion_tokens=128` and `completion_tokens_details.reasoning_tokens=128`.
Thinking mode used the full 128-token output budget.
So the message content stayed empty or stopped before JSON output finished.

The root cause was an adapter defect in `pilot/run14/adapters.py`.
The function `chat_body()` did not disable thinking for `deepseek-flash`.
The repo convention in `pilot/models/deepseek.py` (`DEEPSEEK_API`) sets `"thinking": {"type": "disabled"}`.

A second defect occurred in `pilot/run14/checks.py`.
The function `evaluate_g8_calibration` returned `live_calibration_status="passed"` because `right_reason` was `0/24`, which is at most `16`.
It did not fail when `format_failure` calls occurred.

## Invalidation of attempt 1

This amendment invalidates G8 attempt 1 as an adapter instrumentation defect.
Russell approved this invalidation (`t2388s19310`, `2026-12-23 7:28 PM CT`).
The attempt measured the adapter configuration.
It did not measure `G0-B`.

Decision: the invalidated attempt 1 does not count against the cap of one initial attempt plus two redesigns.

## Changes implemented

1. `pilot/run14/adapters.py` (`chat_body`):
   When `model == B` (`deepseek-flash`), the request body now includes `"thinking": {"type": "disabled"}`.
   The LoRA request body does not include the `thinking` key.
   The `g7_14b` token estimates stay unchanged.
   The fields `max_tokens=128`, `temperature=0`, and `response_format={"type": "json_object"}` stay unchanged.

2. `pilot/run14/adapters.py` (`InjectedAdapter._call`):
   When `error == "format_failure"`, the returned record includes `format_failure_detail`.
   Successful calls and timeout calls do not include this key.
   The detail dict holds only non-secret data from parsed response JSON: `finish_reason`, `completion_tokens`, `reasoning_tokens`, `content_chars`, `content_empty`, `reasoning_content_present`, and `reason`.
   For transport errors, it records `reason="transport_error"` and `exception_type` from `type(exc).__name__`.
   It never records headers, keys, prompt text, exception messages, or raw response text.
   All existing record fields stay unchanged.

3. `pilot/run14/checks.py` (`evaluate_g8_calibration` and `log_g8_calibration`):
   The constant `G8_MAX_FORMAT_FAILURES` is `0`.
   A record counts as a format failure if `status == "format_failure"` or `error == "format_failure"`.
   If the format failure count exceeds `0`, G8 fails closed regardless of `right_reason`.
   The result adds `format_failures`, `format_failure_limit`, `format_failure_guard_passed`, `failure_reasons`, and `sealing_authorized`.
   `sealing_authorized` is `True` only when `run_mode == "live"` and `passed` is `True`.
   Dry-run previews keep `live_calibration_status="pending"` and `sealing_authorized=False`.
   `redesign_allowed` keeps the rule `not passed and attempt_number < max_attempts`.

4. `pilot/tests/test_run14_g8_fix.py`:
   Offline tests check the thinking-disabled payload, the LoRA body, `format_failure_detail` redaction, and all G8 fail-closed cases.

## Authorization for re-run

A clean G8 re-run is authorized after this pull request merges.
The re-run is a new attempt.
It still needs the live-spend approval that governs live calls.
The re-run must use a fresh attempt log directory.
Do not reuse the old directory because the old `g8-attempt-1.json` records `passed`.

## Section 14 hash updates

`docs/RUN14-PREREGISTRATION.md` Section 14 updates three SHA-256 rows:

- `pilot/run14/adapters.py`: `9c417790701f83435bb3db4cebdc087ec77143ef1a8cb245241c6241731a7c5e` to `71211da5305da8576441dacc8d6dbb3aa2d2e588d983d9673d5d3fa341eba97b`.
- `pilot/run14/checks.py`: `1122496b45ac795fb304ff7498c6a22c330da8e93489fcc76c283741a3a1efc4` to `6e9132f81b11395938ebd2eaa7ba633f1f664463f7efba1342d9986b81639bf1`.
- `pilot/tests/test_run14_wrapper_runner.py`: `2f227938b5b13cd7e99866efeee3f8c500392ab1f88e25ccfc7634c4ab7adeab` to `d72e66ea757739a43338a00b784ca3c0aeac9f22bc737707cab071799e6551b8`.

The mismatch for `pilot/tests/test_run14_wrapper_runner.py` existed before this amendment.
The merged CI fix commit `6de08c9` changed that test file without updating Section 14.
This amendment updates that row to match the file on disk.
Every other Section 14 row stays unchanged and matches disk.
