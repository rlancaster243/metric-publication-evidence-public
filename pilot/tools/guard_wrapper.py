"""Guard replay parser and wrapper (brief 4.2, plan b step 5).

`parse_replay` reads exactly two non-empty lines: the `loaded` line and the
`replay result:` line. An unparseable output, or an exit code inconsistent with
the result line, raises GuardOutputError; nothing is ever silently accepted.

PROVISIONAL: findings name release_history.json because that file produced the
trace. `guard_findings` writes `guard_trace.txt` under the supplied workdir.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from pilot.tools import Finding
from pilot.tools.guard_trace import (
    GuardTrace,
    HistoryError,
    trace_from_bundle,
    write_trace,
)

_LOADED_RE = re.compile(r"^loaded (\d+) steps from (.+)$")
_ACCEPT_RE = re.compile(
    r"^replay result: accept "
    r"\(proposal=(?P<proposal>v1|v2|None) approval=(?P<approval>v1|v2|None) "
    r"approvalPending=(?P<approval_pending>v1|v2|None) "
    r"authorized=(?P<authorized>true|false) "
    r"executed=(?P<executed>v1|v2|None)\)$"
)
_REJECT_RE = re.compile(r"^replay result: reject \((.+)\)$")

WRAP_SOURCE = "guard_trace"
TRACE_NAME = "guard_trace.txt"


class GuardOutputError(ValueError):
    pass


@dataclass(frozen=True)
class ReplayResult:
    accepted: bool
    executed: str | None
    proposal: str | None
    approval: str | None
    reason: str | None


def _optional(value: str) -> str | None:
    return None if value == "None" else value


def parse_replay(stdout: str, exit_code: int) -> ReplayResult:
    if not isinstance(stdout, str):
        raise GuardOutputError("guard output must be text")
    lines = [line for line in stdout.splitlines() if line.strip()]
    if len(lines) != 2:
        raise GuardOutputError(f"guard output must hold exactly 2 non-empty lines, got {len(lines)}")
    if _LOADED_RE.match(lines[0]) is None:
        raise GuardOutputError(f"first guard line is not a loaded line: {lines[0]!r}")

    accept = _ACCEPT_RE.match(lines[1])
    if accept is not None:
        if exit_code != 0:
            raise GuardOutputError(f"accept line with exit code {exit_code}")
        return ReplayResult(
            accepted=True,
            executed=_optional(accept.group("executed")),
            proposal=_optional(accept.group("proposal")),
            approval=_optional(accept.group("approval")),
            reason=None,
        )

    reject = _REJECT_RE.match(lines[1])
    if reject is not None:
        if exit_code != 1:
            raise GuardOutputError(f"reject line with exit code {exit_code}")
        return ReplayResult(
            accepted=False,
            executed=None,
            proposal=None,
            approval=None,
            reason=reject.group(1),
        )

    raise GuardOutputError(f"second guard line is not a result line: {lines[1]!r}")


def wrap(result: ReplayResult, receipt_present: bool) -> tuple[Finding, ...]:
    """Turn one replay result into mandatory findings (brief 4.2 step 5)."""
    item_ids = ("release_history.json",)
    if not result.accepted:
        return (
            Finding(
                "mandatory",
                WRAP_SOURCE,
                f"guard replay rejected: {result.reason}",
                item_ids,
            ),
        )
    if result.executed is None:
        findings = [
            Finding(
                "mandatory",
                WRAP_SOURCE,
                "guard replay accepted with no execution",
                item_ids,
            )
        ]
        if not receipt_present:
            findings.append(
                Finding("mandatory", WRAP_SOURCE, "no execution recorded", item_ids)
            )
        return tuple(findings)
    return ()


def guard_findings(
    bundle_dir: str | Path,
    runner,
    workdir: str | Path,
) -> tuple[Finding, ...]:
    """Map, write, replay and wrap one bundle's release history."""
    base = Path(bundle_dir)
    try:
        trace: GuardTrace = trace_from_bundle(base)
    except HistoryError:
        return (
            Finding(
                "mandatory",
                WRAP_SOURCE,
                "release history unreadable",
                ("release_history.json",),
            ),
        )
    directory = Path(workdir)
    directory.mkdir(parents=True, exist_ok=True)
    trace_path = write_trace(trace, directory / TRACE_NAME)
    stdout, exit_code = runner.guard_replay(trace_path)
    try:
        result = parse_replay(stdout, exit_code)
    except GuardOutputError:
        return (
            Finding(
                "mandatory",
                WRAP_SOURCE,
                "guard output unreadable",
                ("release_history.json",),
            ),
        )
    return wrap(result, (base / "receipt.json").is_file())
