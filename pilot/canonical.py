"""Canonical JSON and SHA-256 helpers shared by every pilot lane.

canonical_bytes(obj): UTF-8 JSON with sorted keys, no insignificant whitespace,
non-ASCII kept as is, NaN and infinities refused. sha256_hex(obj) hashes those bytes.
sha256_file(path) hashes raw file bytes. Changing this file changes every hash.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


def canonical_bytes(obj: Any) -> bytes:
    return json.dumps(
        obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")


def sha256_hex(obj: Any) -> str:
    return hashlib.sha256(canonical_bytes(obj)).hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()
