# STE changed-lines check

Report-only ASD-STE100 style check for Markdown lines added or changed
between two git SHAs. CI must not fail this check.

The linter is `ste_lint.py`. Its sha256 is
`da04168347e59c8097b236466bcdde0ee18ad7f4dd75fd2bbf8cf532e5ea7f00`.
Keep that file unchanged.

`ste_changed.py` lists Markdown files in `base...head`, lints each file at
head, and counts hard errors whose line number is an added or changed line.
Untouched legacy lines are not reported. Non-Markdown files are ignored.
A renamed Markdown file is compared with the file at its old path. Only
lines that were added or changed are reported.

## Local run

From the repository root:

```
python3 -I tools/ste/ste_changed.py <base_sha> <head_sha>
echo exit:$?
```

Example against merged PR 50 (base then head):

```
python3 -I tools/ste/ste_changed.py \
  e3bbb28b4a6ba4bb132c0f5b73ad672e8de66042 \
  fb9200ee467c5673a89076cbfd1879a9213dd2e5
echo exit:$?
```

That diff has hard errors in `docs/run10/cases-and-scoring.md`. The
checker still exits 0. Pass `--strict` only for a local fail-closed run.
Do not pass `--strict` in CI.

## Tests

```
python3 -I tools/ste/test_ste_changed.py
```
