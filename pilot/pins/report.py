"""Advisory formal-pin report (plan v3.3 section d). Never a gate: always exits 0.

Compares the formal files at HEAD with pilot/pins/formal-pins.json as it exists at the
merge-base of BASE and HEAD (the base branch's pins, not the PR's own). Prints Markdown.
Usage: python3 pilot/pins/report.py --base <sha> [--head <rev>]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys

PINS_PATH = "pilot/pins/formal-pins.json"


def git(*args: str) -> bytes | None:
    try:
        return subprocess.run(["git", *args], check=True, capture_output=True).stdout
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None


def blob_sha256(rev: str, path: str) -> str | None:
    data = git("show", f"{rev}:{path}")
    return None if data is None else hashlib.sha256(data).hexdigest()


def report(base: str, head: str) -> list[str]:
    out = ["## Formal pin report (advisory; not a required check)", ""]
    zero = set("0")
    if not base or set(base) <= zero:
        return out + ["No base commit for this event; report skipped."]
    mb = git("merge-base", base, head)
    if mb is None:
        return out + [f"Could not compute merge-base of {base} and {head}; report skipped."]
    merge_base = mb.decode().strip()
    raw = git("show", f"{merge_base}:{PINS_PATH}")
    if raw is None:
        return out + [f"No {PINS_PATH} at merge-base {merge_base[:12]}; report skipped."]
    try:
        pins = json.loads(raw)
        files = pins["files"]
    except (ValueError, KeyError, TypeError):
        return out + [f"{PINS_PATH} at merge-base {merge_base[:12]} is unreadable; report skipped."]
    changed = []
    for path in sorted(files):
        now = blob_sha256(head, path)
        if now != files[path]:
            changed.append((path, "missing at head" if now is None else "hash differs"))
    added = new_formal_files(head, files)
    pins_changed = blob_sha256(head, PINS_PATH) != hashlib.sha256(raw).hexdigest()
    head_problems = head_pin_problems(head, [p for p, _ in changed] + added) if pins_changed else []
    out.append(f"Base pins: `{PINS_PATH}` at merge-base `{merge_base[:12]}` ({len(files)} files).")
    if changed:
        out.append("")
        out.append("Formal files changed against the base pins:")
        out += [f"- `{p}`: {why}" for p, why in changed]
    if added:
        out.append("")
        out.append("Formal files at head that the base pins do not cover:")
        out += [f"- `{p}`: new, unpinned" for p in added]
    if not changed and not added:
        out.append("")
        out.append("No formal file differs from the base pins.")
    if pins_changed:
        out.append("")
        out.append(f"`{PINS_PATH}` itself changed in this diff; review the pin update.")
        if head_problems:
            out.append("")
            out.append("Head pins do not match head files:")
            out += [f"- `{p}`: {why}" for p, why in head_problems]
    if (changed or added) and (not pins_changed or head_problems):
        out.append("")
        out.append("formal change: pins need update")
    return out


def new_formal_files(head: str, files: dict) -> list[str]:
    """Files at head under the pinned formal directories that the base pins do not list."""
    dirs = sorted({p.split("/", 1)[0] for p in files if "/" in p and not p.startswith(".")})
    if not dirs:
        return []
    listing = git("ls-tree", "--full-tree", "-r", "-z", "--name-only", head, "--", *dirs)
    if listing is None:
        return []
    paths = listing.decode("utf-8", "surrogateescape").split("\0")
    return sorted(p for p in paths if p and p not in files)


def head_pin_problems(head: str, must_cover: list[str]) -> list[tuple[str, str]]:
    """Check the head pins against head blobs; every changed or added formal file must be pinned."""
    raw = git("show", f"{head}:{PINS_PATH}")
    if raw is None:
        return [(PINS_PATH, "missing at head")]
    try:
        head_files = json.loads(raw)["files"]
        items = sorted(head_files.items())
    except (ValueError, KeyError, TypeError, AttributeError):
        return [(PINS_PATH, "unreadable at head")]
    problems = []
    for path, want in items:
        now = blob_sha256(head, path)
        if now is None:
            if path in must_cover:
                problems.append((path, "pinned but missing at head"))
        elif now != want:
            problems.append((path, "head pin hash differs from head file"))
    for path in must_cover:
        if path not in head_files and blob_sha256(head, path) is not None:
            problems.append((path, "changed or new but not pinned at head"))
    return problems


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="")
    ap.add_argument("--head", default="HEAD")
    args = ap.parse_args(argv)
    try:
        lines = report(args.base, args.head)
    except Exception as exc:  # advisory: report the error, never fail the job
        lines = ["## Formal pin report (advisory)", "", f"Report error: {exc!r}"]
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
