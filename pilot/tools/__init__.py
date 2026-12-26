"""Tools shared by every arm (lane MPE-V32-L4). Kept free of heavy imports.

PROVISIONAL: `Finding` is the one shared record for a mandatory or optional
observation. `kind` is validated at construction; tool and check modules only
emit "mandatory" findings today.
"""

from __future__ import annotations

from dataclasses import dataclass

FINDING_KINDS = ("mandatory", "optional")


@dataclass(frozen=True)
class Finding:
    kind: str
    source: str
    text: str
    item_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.kind not in FINDING_KINDS:
            raise ValueError(f"unknown finding kind: {self.kind!r}")
        if not isinstance(self.source, str) or not self.source:
            raise ValueError("finding source must be a non-empty string")
        if not isinstance(self.text, str):
            raise TypeError("finding text must be a string")
        object.__setattr__(self, "item_ids", tuple(self.item_ids))

    def to_dict(self) -> dict:
        return {
            "kind": self.kind,
            "source": self.source,
            "text": self.text,
            "item_ids": list(self.item_ids),
        }
