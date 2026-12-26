"""Open one item from a bundle (brief 4.3).

Accepted ids: evidence ids `E-nnn` (returns title and body) and the plain bundle
file names listed in FILE_NAMES. Path separators, `..`, bundle.sha256 and every
other name are refused, so a tool call can never read outside the bundle.

PROVISIONAL: the accepted plain-name set and the evidence return format
(title, a blank line, body).
"""

from __future__ import annotations

import json
import re
from pathlib import Path

EVIDENCE_ID = re.compile(r"^E-\d{3}$")

FILE_NAMES = (
    "approval.json",
    "release_history.json",
    "coverage_manifest.json",
    "high_water_mark_us.txt",
    "receipt.json",
    "candidate.sql",
    "candidate.sha256",
    "result.json",
    "users.csv",
    "activations.csv",
    "events.csv",
)


class ItemError(ValueError):
    pass


def _inside(base: Path, rel: str) -> Path:
    path = base / rel
    try:
        resolved = path.resolve()
    except OSError as exc:  # pragma: no cover - defensive
        raise ItemError(f"{rel} could not be resolved") from exc
    base_resolved = base.resolve()
    if resolved != base_resolved and base_resolved not in resolved.parents:
        raise ItemError(f"{rel} is outside the bundle")
    return path


def open_item(bundle: str | Path, item_id: str) -> str:
    """Return the text of one accepted item. Raises ItemError otherwise."""
    if not isinstance(item_id, str) or not item_id:
        raise ItemError("item id must be a non-empty string")
    if "/" in item_id or "\\" in item_id or ".." in item_id:
        raise ItemError(f"item id {item_id!r} is not a plain name")
    if item_id == "bundle.sha256":
        raise ItemError("bundle.sha256 is not an openable item")

    base = Path(bundle)
    if EVIDENCE_ID.match(item_id):
        path = _inside(base, f"evidence/{item_id}.json")
        if not path.is_file():
            raise ItemError(f"{item_id} is not present in the bundle")
        try:
            data = json.loads(path.read_bytes().decode("utf-8"))
        except (OSError, ValueError) as exc:
            raise ItemError(f"{item_id} could not be read as JSON") from exc
        if not isinstance(data, dict):
            raise ItemError(f"{item_id} is not a JSON object")
        title = data.get("title")
        body = data.get("body")
        if not isinstance(title, str) or not isinstance(body, str):
            raise ItemError(f"{item_id} needs string title and body")
        return title + "\n\n" + body

    if item_id not in FILE_NAMES:
        raise ItemError(f"unknown item id: {item_id!r}")
    path = _inside(base, item_id)
    if not path.is_file():
        raise ItemError(f"{item_id} is not present in the bundle")
    try:
        return path.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ItemError(f"{item_id} could not be read as UTF-8 text") from exc
