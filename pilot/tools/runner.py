"""Lean/guard output runners (brief 4.1).

Offline CI has no Lean toolchain, so the tools read recorded outputs through the
`Runner` protocol. `RecordedRunner` looks a case up by content hash and never
falls back: an absent key raises. `SubprocessRunner` is for box-verify only.

PROVISIONAL/INFERRED: the retention key is `pilot.bundle.bundle_hash_of` (the
`bundle <sha256>` line of bundle.sha256); the guard key is the SHA-256 of the
trace file bytes.
"""

from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path
from typing import Protocol

from pilot import bundle as bundle_mod


class RecordedOutputMissing(KeyError):
    """No recorded output for this bundle or trace. There is no fallback."""


class Runner(Protocol):
    def retention(self, bundle_dir: str | Path) -> tuple[str, int]: ...

    def guard_replay(self, trace_path: str | Path) -> tuple[str, int]: ...


def trace_key(trace_path: str | Path) -> str:
    return hashlib.sha256(Path(trace_path).read_bytes()).hexdigest()


def bundle_key(bundle_dir: str | Path) -> str:
    return bundle_mod.bundle_hash_of(bundle_dir)


class RecordedRunner:
    """Recorded outputs keyed by content hash; values are (stdout, exit_code)."""

    def __init__(self, table: dict[str, tuple[str, int]]):
        self.table = dict(table)

    def retention(self, bundle_dir: str | Path) -> tuple[str, int]:
        key = bundle_key(bundle_dir)
        if key not in self.table:
            raise RecordedOutputMissing(f"no recorded retention output for bundle {key}")
        stdout, exit_code = self.table[key]
        return stdout, int(exit_code)

    def guard_replay(self, trace_path: str | Path) -> tuple[str, int]:
        key = trace_key(trace_path)
        if key not in self.table:
            raise RecordedOutputMissing(f"no recorded guard output for trace {key}")
        stdout, exit_code = self.table[key]
        return stdout, int(exit_code)


class SubprocessRunner:
    """Run the real executables. Used only when both paths are supplied."""

    def __init__(
        self,
        retention_bin: str | Path,
        guard_bin: str | Path,
        timeout: float = 60.0,
    ):
        self.retention_bin = str(retention_bin)
        self.guard_bin = str(guard_bin)
        self.timeout = float(timeout)

    def _run(self, argv: list[str]) -> tuple[str, int]:
        proc = subprocess.run(
            argv,
            shell=False,
            capture_output=True,
            text=True,
            timeout=self.timeout,
        )
        return proc.stdout, proc.returncode

    def retention(self, bundle_dir: str | Path) -> tuple[str, int]:
        return self._run([self.retention_bin, str(bundle_dir)])

    def guard_replay(self, trace_path: str | Path) -> tuple[str, int]:
        return self._run([self.guard_bin, "replay", "file", str(trace_path)])
