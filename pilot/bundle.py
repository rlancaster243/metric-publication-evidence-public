"""Bundle hash file: write and verify `bundle.sha256` (brief 4.2).

Format: one line per file, `<sha256>  <relative path>`, sorted by relative path
(POSIX separators, bundle.sha256 itself excluded), then a final line
`bundle <sha256 of the preceding lines' bytes>`. Every line ends in LF.
The bundle hash is that final sha256; every arm must see the same value.
"""

from __future__ import annotations

import os
from pathlib import Path

from pilot.canonical import sha256_bytes, sha256_file

HASH_FILE = "bundle.sha256"


class BundleError(ValueError):
    pass


def _files(bundle_dir: Path) -> list[str]:
    out = []
    for root, dirs, files in os.walk(bundle_dir):
        dirs.sort()
        for name in files:
            rel = (Path(root) / name).relative_to(bundle_dir).as_posix()
            if rel != HASH_FILE:
                out.append(rel)
    return sorted(out)


def _manifest_lines(bundle_dir: Path) -> bytes:
    lines = [f"{sha256_file(bundle_dir / rel)}  {rel}\n" for rel in _files(bundle_dir)]
    return "".join(lines).encode("utf-8")


def write(bundle_dir: str | Path) -> str:
    """Write bundle.sha256 for the directory and return the bundle hash."""
    base = Path(bundle_dir)
    body = _manifest_lines(base)
    digest = sha256_bytes(body)
    (base / HASH_FILE).write_bytes(body + f"bundle {digest}\n".encode("utf-8"))
    return digest


def verify(bundle_dir: str | Path) -> str:
    """Recompute every hash; return the bundle hash or raise BundleError."""
    base = Path(bundle_dir)
    try:
        recorded = (base / HASH_FILE).read_bytes()
    except OSError as exc:
        raise BundleError(f"cannot read {HASH_FILE}") from exc
    expected_body = _manifest_lines(base)
    digest = sha256_bytes(expected_body)
    expected = expected_body + f"bundle {digest}\n".encode("utf-8")
    if recorded != expected:
        raise BundleError("bundle.sha256 does not match the bundle contents")
    return digest


def bundle_hash_of(bundle_dir: str | Path) -> str:
    """The bundle hash recorded in bundle.sha256 (no recomputation)."""
    text = (Path(bundle_dir) / HASH_FILE).read_bytes().decode("utf-8")
    last = text.rstrip("\n").split("\n")[-1]
    if not last.startswith("bundle ") or len(last) != len("bundle ") + 64:
        raise BundleError("malformed final line")
    return last[len("bundle "):]
