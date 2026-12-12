"""Read-only access to the supplied dataset. Every query that returns evidence is filtered to the
request's `as_of` date, so nothing published later can leak into a plan."""
from __future__ import annotations

import csv
import functools
import os
import re
import sqlite3
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATASET = Path(os.environ.get("CAMPAIGN_DATASET", ROOT / "dataset"))


def _rows(db: str, sql: str, args=()) -> list[dict]:
    con = sqlite3.connect(f"file:{(DATASET / (db + '.sqlite')).as_posix()}?mode=ro", uri=True)
    try:
        con.row_factory = sqlite3.Row
        return [dict(r) for r in con.execute(sql, args)]
    finally:
        con.close()


@functools.lru_cache(maxsize=None)
def table(db: str) -> tuple[dict, ...]:
    return tuple(_rows(db, f"select * from {db}"))


@functools.lru_cache(maxsize=None)
def index(db: str, *keys: str) -> dict:
    out = defaultdict(list)
    for r in table(db):
        out[tuple(r[k] for k in keys) if len(keys) > 1 else r[keys[0]]].append(r)
    return out


def _num(v):
    return float(v) if v not in (None, "") else None


def load_requests(path: Path) -> list[dict]:
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        for k in ("budget_usd", "outcome_value_usd", "incentive_cost_usd", "secondary_limit_pct"):
            r[k] = _num(r.get(k))
    return rows


@functools.lru_cache(maxsize=None)
def briefs() -> dict[str, str]:
    out = {}
    for p in sorted((DATASET / "campaign_briefs").glob("*.md")):
        text = p.read_text(encoding="utf-8")
        m = re.search(r"campaign_\d+", text)
        if m:
            out[m.group(0)] = text
    return out


def ad(ad_id: str) -> dict:
    return index("ads", "ad_id")[ad_id][0]


def scope(scope_id: str) -> dict:
    return index("case_scopes", "scope_id")[scope_id][0]


def scopes_for_case(case_id: str) -> list[dict]:
    return index("case_scopes", "case_id").get(case_id, [])


def deliveries(scope_id: str, as_of: str) -> list[dict]:
    return [d for d in index("delivery_report", "scope_id").get(scope_id, []) if d["delivery_date"] <= as_of]


def delivery(delivery_id: str) -> dict:
    return index("delivery_report", "delivery_id")[delivery_id][0]


def outcome_reports(delivery_id: str, as_of: str) -> list[dict]:
    return sorted((r for r in index("outcome_reports", "delivery_id").get(delivery_id, [])
                   if r["reported_on"] <= as_of), key=lambda r: r["reported_on"])


def secondary_reports(delivery_id: str, as_of: str) -> list[dict]:
    return sorted((r for r in index("secondary_reports", "delivery_id").get(delivery_id, [])
                   if r["reported_on"] <= as_of), key=lambda r: r["reported_on"])


def ad_limits(scope_id: str, ad_id: str, as_of: str) -> list[dict]:
    """All limit records published by the cutoff, oldest first. Future-dated ones are kept (marked)
    because they explain why a higher number cannot be used yet."""
    rows = [dict(r, in_effect=r["effective_on"] <= as_of)
            for r in index("ad_limits", "scope_id", "ad_id").get((scope_id, ad_id), [])
            if r["reported_on"] <= as_of]
    return sorted(rows, key=lambda r: (r["effective_on"], r["reported_on"]))


def segments(delivery_id: str, as_of: str) -> list[dict]:
    return sorted((r for r in index("video_segment_metrics", "delivery_id").get(delivery_id, [])
                   if r["reported_on"] <= as_of), key=lambda r: r["segment_start_ms"])


def ab_rows(delivery_id: str, as_of: str) -> list[dict]:
    return [r for r in index("ab_tests", "delivery_id").get(delivery_id, []) if r["reported_on"] <= as_of]


def ab_test(comparison_id: str, as_of: str) -> list[dict]:
    return [r for r in index("ab_tests", "comparison_id").get(comparison_id, []) if r["reported_on"] <= as_of]
