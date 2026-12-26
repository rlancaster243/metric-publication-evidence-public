"""MPE Run 12 (T1) fresh-metric Step 10 replication harness."""

from __future__ import annotations

W14_US = 1_209_600_000_000  # 14 * 86,400 * 10^6 microseconds
SPEND_CAP_USD = 5.00
WALL_CLOCK_CAP_S = 7200  # 2 hours
RUN12_CELLS = ("A-old-rule", "B-old-rule", "A-new-rule", "B-new-rule")
RUN12_PROMPT_CONDITIONS = ("old-rule", "new-rule")
