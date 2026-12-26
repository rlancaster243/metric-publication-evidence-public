#!/usr/bin/env python3
"""STE Phase 3: lint only Markdown lines added or changed between two git SHAs.

Usage:
  python3 ste_changed.py <base_sha> <head_sha>
  python3 ste_changed.py <base_sha> <head_sha> --strict
  python3 ste_changed.py <base_sha> <head_sha> --json

Report-only by default (exit 0), including when hard errors exist and when the
checker itself hits an error. --strict exits 1 if any changed Markdown line has
a hard error, or if the checker cannot run.

The three-dot git range (base...head) is used so only lines this change
introduces are checked, not later commits on the base branch. Untouched
legacy lines are never reported. Non-Markdown files are ignored. A renamed
Markdown file is compared with the file at its old path.

The linter is tools/ste/ste_lint.py. This wrapper does not change it.
"""
import argparse
import importlib.util
import json
import os
import re
import subprocess
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
LINT_PATH = os.path.join(HERE, "ste_lint.py")
HUNK_RE = re.compile(r"^@@ -\S+ \+(\d+)(?:,(\d+))? @@")


class GitError(Exception):
    pass


def git(args, cwd=None):
    env = os.environ.copy()
    env["LC_ALL"] = "C"
    proc = subprocess.run(
        ["git", "-c", "core.quotepath=false", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip() or (
            "git %s failed with exit %d" % (" ".join(args), proc.returncode)
        )
        raise GitError(err)
    return proc.stdout


def load_linter():
    if not os.path.isfile(LINT_PATH):
        raise FileNotFoundError("ste_lint.py not found at %s" % LINT_PATH)
    spec = importlib.util.spec_from_file_location("ste_lint_phase3", LINT_PATH)
    if spec is None or spec.loader is None:
        raise ImportError("cannot load ste_lint.py from %s" % LINT_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def parse_added_lines(diff_text):
    """Return (new_lineno, text) for each added line in a unified diff."""
    out = []
    new_ln = None
    for line in diff_text.splitlines():
        match = HUNK_RE.match(line)
        if match:
            new_ln = int(match.group(1))
            continue
        if new_ln is None:
            continue
        if line.startswith("+++") or line.startswith("---"):
            continue
        if line.startswith("\\"):
            continue
        if line.startswith("+"):
            out.append((new_ln, line[1:]))
            new_ln += 1
        elif line.startswith("-"):
            continue
        elif line.startswith(" "):
            new_ln += 1
    return out


def parse_name_status(payload):
    """Parse git diff -z --name-status output into (new_path, old_path).

    For a rename, old_path is the path at the merge-base. For add and
    modify, old_path equals new_path.
    """
    parts = payload.split("\0")
    out = []
    i = 0
    n = len(parts)
    while i < n:
        status = parts[i]
        if not status:
            i += 1
            continue
        kind = status[0]
        if kind in ("R", "C"):
            if i + 2 >= n:
                break
            old_path = parts[i + 1]
            new_path = parts[i + 2]
            i += 3
        else:
            if i + 1 >= n:
                break
            new_path = parts[i + 1]
            old_path = new_path
            i += 2
        if new_path:
            out.append((new_path, old_path))
    return out


def added_lines(base, head, path, cwd=None, old_path=None):
    # A pathspec of only the new path cannot detect a rename. Git then
    # treats the new path as an added file and every line counts as new.
    # Pass the old path as well so --find-renames can pair the two.
    paths = [path]
    if old_path and old_path != path:
        paths = [old_path, path]
    diff = git(
        ["diff", "--find-renames", "--unified=0",
         "%s...%s" % (base, head), "--", *paths],
        cwd=cwd,
    )
    return parse_added_lines(diff)


def changed_markdown_files(base, head, cwd=None):
    """Return [(new_path, old_path), ...] for Markdown files in the range."""
    out = git(
        ["diff", "-z", "--name-status", "--find-renames", "--diff-filter=AMR",
         "%s...%s" % (base, head), "--"],
        cwd=cwd,
    )
    return [
        (new_path, old_path)
        for new_path, old_path in parse_name_status(out)
        if new_path.endswith(".md")
    ]


def show_file(head, path, cwd=None):
    return git(["show", "%s:%s" % (head, path)], cwd=cwd)


def lint_changed_file(linter, base, head, path, cwd=None, old_path=None):
    adds = added_lines(base, head, path, cwd=cwd, old_path=old_path)
    if not adds:
        return None
    text = show_file(head, path, cwd=cwd)
    result = linter.analyze_message(text, os.path.basename(path), source=path)
    added_set = {n for n, _ in adds}
    findings = [f for f in result.get("findings", []) if f.get("line") in added_set]
    hard = sum(1 for f in findings if f.get("severity") == "error")
    return {
        "path": path,
        "added_lines": len(adds),
        "hard_errors": hard,
        "findings": findings,
    }


def build_report(base, head, cwd=None):
    linter = load_linter()
    rows = []
    for path, old_path in changed_markdown_files(base, head, cwd=cwd):
        row = lint_changed_file(
            linter, base, head, path, cwd=cwd, old_path=old_path)
        if row is not None:
            rows.append(row)
    hard_files = sum(1 for r in rows if r["hard_errors"])
    return {
        "mode": "report-only",
        "base": base,
        "head": head,
        "files": rows,
        "files_checked": len(rows),
        "files_with_hard_errors": hard_files,
    }


def format_text(report):
    lines = ["STE changed-lines check: %s" % report["mode"]]
    lines.append("base: %s" % report["base"])
    lines.append("head: %s" % report["head"])
    if not report["files"]:
        lines.append("  no changed Markdown prose")
    for row in report["files"]:
        lines.append(
            "  %s: %d added lines, hard_errors=%d" % (
                row["path"], row["added_lines"], row["hard_errors"])
        )
        for finding in row["findings"]:
            if finding.get("severity") != "error":
                continue
            snippet = (finding.get("text") or "").replace("\n", " ")[:90]
            lines.append(
                "    L%d error %s: %s | %s" % (
                    finding.get("line", 0),
                    finding.get("rule", "?"),
                    finding.get("message", ""),
                    snippet,
                )
            )
    lines.append(
        "files with hard errors: %d of %d" % (
            report["files_with_hard_errors"], report["files_checked"])
    )
    return "\n".join(lines)


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("base", help="base git SHA (PR base)")
    ap.add_argument("head", help="head git SHA (PR head)")
    ap.add_argument(
        "--strict", action="store_true",
        help="exit 1 if any changed Markdown line has a hard error",
    )
    ap.add_argument("--json", action="store_true", help="print JSON")
    ap.add_argument(
        "--repo", default=None,
        help="git working directory (default: current directory)",
    )
    return ap.parse_args(argv)


def main(argv=None):
    try:
        args = parse_args(argv)
    except SystemExit as exc:
        # argparse exits 2 on usage errors. Report-only unless --strict.
        code = exc.code if isinstance(exc.code, int) else 1
        if code == 0:
            return 0
        if argv is None:
            argv = sys.argv[1:]
        if "--strict" in argv:
            return code
        return 0
    strict = args.strict
    try:
        report = build_report(args.base, args.head, cwd=args.repo)
        report["mode"] = "strict" if strict else "report-only"
        if args.json:
            print(json.dumps(report, indent=2, ensure_ascii=False))
        else:
            print(format_text(report))
        if strict and report["files_with_hard_errors"]:
            return 1
        return 0
    except GitError as exc:
        print("STE changed-lines check error: %s" % exc, file=sys.stderr)
        if strict:
            return 1
        print("report-only: checker error treated as exit 0", file=sys.stderr)
        return 0
    except Exception as exc:
        print("STE changed-lines check error: %s" % exc, file=sys.stderr)
        traceback.print_exc()
        if strict:
            return 1
        print("report-only: checker error treated as exit 0", file=sys.stderr)
        return 0


if __name__ == "__main__":
    sys.exit(main())
