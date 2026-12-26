"""Evidence ordering helpers (brief 4.3/4.5).

PROVISIONAL:
- Arm B's fixed severity order is metric_history, query_log, schema_doc,
  ticket, dashboard_note, then id ascending.
- Arm A's order is a seeded permutation of the evidence ids.
- `ranked_queue` returns the System 1 order. With `shuffle_seed`, groups of
  items sharing a consensus score are permuted as groups; order inside a group
  is preserved.
"""

from __future__ import annotations

import json
import random
from pathlib import Path

SEVERITY = ("metric_history", "query_log", "schema_doc", "ticket", "dashboard_note")


class QueueError(ValueError):
    pass


def load_evidence(bundle: str | Path) -> list[dict]:
    """Every evidence item in id order."""
    directory = Path(bundle) / "evidence"
    if not directory.is_dir():
        raise QueueError("bundle has no evidence directory")
    items = []
    for path in sorted(directory.glob("E-*.json")):
        try:
            item = json.loads(path.read_bytes().decode("utf-8"))
        except (OSError, ValueError) as exc:
            raise QueueError(f"{path.name} could not be read as JSON") from exc
        if not isinstance(item, dict):
            raise QueueError(f"{path.name} does not hold a JSON object")
        items.append(item)
    return items


def severity_queue(bundle: str | Path) -> tuple[str, ...]:
    items = load_evidence(bundle)

    def key(item: dict):
        kind = item.get("kind")
        rank = SEVERITY.index(kind) if kind in SEVERITY else len(SEVERITY)
        return (rank, str(item.get("id", "")))

    return tuple(str(item["id"]) for item in sorted(items, key=key))


def random_queue(bundle: str | Path, seed: int) -> tuple[str, ...]:
    ids = [str(item["id"]) for item in load_evidence(bundle)]
    random.Random(seed).shuffle(ids)
    return tuple(ids)


def ranked_queue(bundle, rank_result, shuffle_seed: int | None = None) -> tuple[str, ...]:
    """System 1 order, optionally with seeded group permutation."""
    _ = bundle  # the order already names the bundle's items
    order = [str(item) for item in getattr(rank_result, "order", rank_result)]
    if shuffle_seed is None:
        return tuple(order)
    scores = getattr(rank_result, "per_item_scores", {})
    groups_by_score: dict[object, list[str]] = {}
    for item_id in order:
        score = scores.get(item_id) if hasattr(scores, "get") else None
        groups_by_score.setdefault(score, []).append(item_id)
    groups = list(groups_by_score.values())
    random.Random(shuffle_seed).shuffle(groups)
    return tuple(item_id for group in groups for item_id in group)
