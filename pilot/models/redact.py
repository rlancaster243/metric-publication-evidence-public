"""Key redaction for anything logged or raised (brief MPE-V32-L3 §4.2).

Two layers: literal secret values the caller hands in (the keys a live client
was given) and the two key shapes, Google `AIza...` and `sk-...`.

This module never reads the environment. Phase 1 handles no real key values; the
caller passes whatever key strings it holds (tests use fakes).
"""

from __future__ import annotations

import re
from typing import Any, Iterable

KEY_ENV_NAMES = ("DEEPSEEK_API_KEY", "GEMINI_API_KEY")  # names only; values are never read here
KEY_PATTERNS = (
    re.compile(r"AIza[0-9A-Za-z_\-]{20,}"),
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
)
REDACTED = "[REDACTED]"
_MIN_LITERAL = 4  # shorter literals would shred ordinary text


def redact(text: str, secrets: Iterable[str] = ()) -> str:
    """Return text with every literal secret and every key-shaped token replaced."""
    if not isinstance(text, str):
        text = str(text)
    # Longest first so a secret that contains another is removed whole.
    for secret in sorted({s for s in secrets if isinstance(s, str) and len(s) >= _MIN_LITERAL}, key=len, reverse=True):
        text = text.replace(secret, REDACTED)
    for pattern in KEY_PATTERNS:
        text = pattern.sub(REDACTED, text)
    return text


def redact_obj(obj: Any, secrets: Iterable[str] = ()) -> Any:
    """Redact every string inside a JSON-like structure (dict keys included)."""
    secrets = tuple(secrets)
    if isinstance(obj, str):
        return redact(obj, secrets)
    if isinstance(obj, dict):
        return {redact(str(k), secrets): redact_obj(v, secrets) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [redact_obj(v, secrets) for v in obj]
    return obj


class Redactor:
    """Callable redactor that remembers the literal secrets it was given."""

    def __init__(self, secrets: Iterable[str] = ()):
        self._secrets: set[str] = set()
        for s in secrets:
            self.add(s)

    def add(self, secret: str | None) -> None:
        if isinstance(secret, str) and len(secret) >= _MIN_LITERAL:
            self._secrets.add(secret)

    def __call__(self, text: str) -> str:
        return redact(text, self._secrets)

    def obj(self, obj: Any) -> Any:
        return redact_obj(obj, self._secrets)
