"""Timestamp parsing for the C1 oracle.

The accepted-form rule below is INFERRED from C1.3 plus the repo fixtures; the
contract text does not enumerate the accepted string forms (UNKNOWN in C1).

Rule (all arithmetic is fixed elapsed time, no DST):

* empty text -> None (a null value);
* a decimal integer of ASCII digits only (no sign, no ``_``, no spaces) is a
  count of microseconds since the epoch;
* ``YYYY-MM-DDTHH:MM:SS`` with an optional fraction of 1 to 6 digits and a
  zone of ``Z`` or ``+HH:MM`` / ``-HH:MM`` (offset at most 23:59), with valid
  calendar fields, is converted to UTC microseconds;
* anything else, more than 6 fraction digits, a seconds field of 60 or more,
  or a value outside [1970-01-01T00:00:00Z, 2100-01-01T00:00:00Z), is
  quarantined.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

US_PER_SECOND = 1_000_000
_EPOCH = date(1970, 1, 1)
MIN_US = 0
MAX_US_EXCLUSIVE = (date(2100, 1, 1) - _EPOCH).days * 86_400 * US_PER_SECOND

_INT_RE = re.compile(r"[0-9]+")
_ISO_RE = re.compile(
    r"([0-9]{4})-([0-9]{2})-([0-9]{2})"
    r"T([0-9]{2}):([0-9]{2}):([0-9]{2})"
    r"(?:\.([0-9]{1,6}))?"
    r"(Z|[+-][0-9]{2}:[0-9]{2})"
)


@dataclass(frozen=True)
class Quarantined:
    """Marker for a value that is invalid or out of range (C1.6)."""

    text: str


def _in_range(us: int) -> bool:
    return MIN_US <= us < MAX_US_EXCLUSIVE


def parse_us(text: str) -> int | None | Quarantined:
    """Return integer UTC microseconds, None for a null, or Quarantined."""
    if text == "":
        return None
    if _INT_RE.fullmatch(text):
        value = int(text)
        return value if _in_range(value) else Quarantined(text)
    match = _ISO_RE.fullmatch(text)
    if match is None:
        return Quarantined(text)
    year, month, day, hour, minute, second = (int(g) for g in match.groups()[:6])
    fraction, zone = match.group(7), match.group(8)
    if hour > 23 or minute > 59 or second > 59:
        return Quarantined(text)
    try:
        days = (date(year, month, day) - _EPOCH).days
    except ValueError:
        return Quarantined(text)
    if zone == "Z":
        offset_seconds = 0
    else:
        offset_hours, offset_minutes = int(zone[1:3]), int(zone[4:6])
        if offset_hours > 23 or offset_minutes > 59:
            return Quarantined(text)
        offset_seconds = (offset_hours * 3600 + offset_minutes * 60) * (
            -1 if zone[0] == "-" else 1
        )
    seconds = days * 86_400 + hour * 3600 + minute * 60 + second - offset_seconds
    micros = int(fraction.ljust(6, "0")) if fraction else 0
    us = seconds * US_PER_SECOND + micros
    return us if _in_range(us) else Quarantined(text)
