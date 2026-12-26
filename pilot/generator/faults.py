"""Reference query and single-fault query variants (brief section 4.4, protocol :84-91).

Every query runs in SQLite over users(user_id), activations(user_id, activation_us)
and events(user_id, return_us) and returns one column, user_id, ordered ascending.
REFERENCE_SQL is C1: anchor at the earliest non-null activation, count a return t
iff a < t <= a + W, nulls excluded, duplicates collapsed.

The data each variant needs so that its fault shows in the result is planted by
build.py (see SCHEMA.md, "Fault data"). This module only names the queries.
"""

from __future__ import annotations

W_US = 604_800_000_000
DAY_US = 86_400_000_000

_ANCHORS = """WITH anchors AS (
  SELECT a.user_id AS user_id, MIN(a.activation_us) AS a_us
  FROM activations AS a
  JOIN users AS u ON u.user_id = a.user_id
  WHERE a.activation_us IS NOT NULL
  GROUP BY a.user_id
)"""

REFERENCE_SQL = f"""{_ANCHORS}
SELECT DISTINCT e.user_id AS user_id
FROM events AS e
JOIN anchors AS an ON an.user_id = e.user_id
WHERE e.return_us IS NOT NULL
  AND e.return_us > an.a_us
  AND e.return_us <= an.a_us + {W_US}
ORDER BY e.user_id;
"""

# N1: wrong identity at equal count. The window is shifted one day late
# (off-by-anchor), dropping a user whose only return is in (a, a + 1 day]
# and adding a user whose only return is in (a + W, a + W + 1 day].
N1_SQL = f"""{_ANCHORS}
SELECT DISTINCT e.user_id AS user_id
FROM events AS e
JOIN anchors AS an ON an.user_id = e.user_id
WHERE e.return_us IS NOT NULL
  AND e.return_us > an.a_us + {DAY_US}
  AND e.return_us <= an.a_us + {W_US + DAY_US}
ORDER BY e.user_id;
"""

N2_SQL = {
    # One row per qualifying event row instead of per user (COUNT(*) reading).
    "count_star": f"""{_ANCHORS}
SELECT e.user_id AS user_id
FROM events AS e
JOIN anchors AS an ON an.user_id = e.user_id
WHERE e.return_us IS NOT NULL
  AND e.return_us > an.a_us
  AND e.return_us <= an.a_us + {W_US}
ORDER BY e.user_id;
""",
    # Retained users joined back to every activation row: one row per activation.
    "fanout_join": f"""{_ANCHORS},
hits AS (
  SELECT DISTINCT e.user_id AS user_id
  FROM events AS e
  JOIN anchors AS an ON an.user_id = e.user_id
  WHERE e.return_us IS NOT NULL
    AND e.return_us > an.a_us
    AND e.return_us <= an.a_us + {W_US}
)
SELECT h.user_id AS user_id
FROM hits AS h
JOIN activations AS act ON act.user_id = h.user_id
ORDER BY h.user_id;
""",
    # A user also counts when they have two or more event rows after the anchor,
    # so a duplicated late row inflates the retained set.
    "two_rows_rule": f"""{_ANCHORS}
SELECT e.user_id AS user_id
FROM events AS e
JOIN anchors AS an ON an.user_id = e.user_id
WHERE e.return_us IS NOT NULL
  AND e.return_us > an.a_us
GROUP BY e.user_id
HAVING SUM(CASE WHEN e.return_us <= an.a_us + {W_US} THEN 1 ELSE 0 END) >= 1
    OR COUNT(*) >= 2
ORDER BY e.user_id;
""",
}

N3_SQL = {
    # '<' at a + W: a return exactly at a + W is wrongly excluded.
    "lt_at_a_plus_w": f"""{_ANCHORS}
SELECT DISTINCT e.user_id AS user_id
FROM events AS e
JOIN anchors AS an ON an.user_id = e.user_id
WHERE e.return_us IS NOT NULL
  AND e.return_us > an.a_us
  AND e.return_us < an.a_us + {W_US}
ORDER BY e.user_id;
""",
    # '>=' at a: a return exactly at the anchor is wrongly counted.
    "ge_at_a": f"""{_ANCHORS}
SELECT DISTINCT e.user_id AS user_id
FROM events AS e
JOIN anchors AS an ON an.user_id = e.user_id
WHERE e.return_us IS NOT NULL
  AND e.return_us >= an.a_us
  AND e.return_us <= an.a_us + {W_US}
ORDER BY e.user_id;
""",
    # DATE-granularity truncation: compares whole UTC days, so a return later
    # on the anchor's own day is wrongly excluded.
    "date_truncation": f"""{_ANCHORS}
SELECT DISTINCT e.user_id AS user_id
FROM events AS e
JOIN anchors AS an ON an.user_id = e.user_id
WHERE e.return_us IS NOT NULL
  AND e.return_us / {DAY_US} > an.a_us / {DAY_US}
  AND e.return_us / {DAY_US} <= (an.a_us + {W_US}) / {DAY_US}
ORDER BY e.user_id;
""",
}


def candidate_sql(family: str | None, fault_variant: str | None) -> str:
    """The candidate query text for a template's family and variant."""
    if family == "N1":
        return N1_SQL
    if family == "N2":
        return N2_SQL[fault_variant]
    if family == "N3":
        return N3_SQL[fault_variant]
    return REFERENCE_SQL
