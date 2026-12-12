"""Builds the evidence dossier for one request: every record the plan may rely on, by the cutoff."""
from __future__ import annotations

import re

from . import core, data


def _clean(d: dict, drop=()) -> dict:
    return {k: v for k, v in d.items() if v not in (None, "") and k not in drop}


def delivery_view(d: dict, req: dict) -> dict:
    as_of = req["as_of"]
    sc = data.scope(d["scope_id"])
    return {
        **_clean(d, ("scope_id",)),
        "scope": _clean(sc),
        "outcome_reports": [_clean(r, ("delivery_id",)) | ({"count": None} if r["count"] is None else {})
                            for r in data.outcome_reports(d["delivery_id"], as_of)],
        "secondary_reports": [_clean(r, ("delivery_id",)) | ({"numerator": None} if r["numerator"] is None else {})
                              for r in data.secondary_reports(d["delivery_id"], as_of)],
        "video_segments": [_clean(r, ("delivery_id",)) for r in data.segments(d["delivery_id"], as_of)],
        "ab_tests": [_clean(r, ("delivery_id",)) for r in data.ab_rows(d["delivery_id"], as_of)],
    }


def build(req: dict) -> dict:
    as_of = req["as_of"]
    scopes = data.scopes_for_case(req["case_id"])
    ds = [d for s in scopes for d in data.deliveries(s["scope_id"], as_of)]
    ids = {d["delivery_id"] for d in ds}
    for ref in re.findall(r"delivery_\d+", req["question"]):
        d = data.index("delivery_report", "delivery_id").get(ref)
        if d and ref not in ids and d[0]["delivery_date"] <= as_of:
            ds.append(d[0]); ids.add(ref)
    ads = {d["ad_id"] for d in ds} | {a for a in re.findall(r"ad_\d+", req["question"]) if a in data.index("ads", "ad_id")}
    limits = []
    for s in scopes:
        for (sid, aid) in data.index("ad_limits", "scope_id", "ad_id"):
            if sid == s["scope_id"]:
                limits += [_clean(l) for l in data.ad_limits(sid, aid, as_of)]
                ads.add(aid)
    return {
        "request": _clean(req), "brief": data.briefs()[req["campaign_id"]],
        "scopes": [_clean(s, ("case_id",)) for s in scopes],
        "ads": [_clean(data.ad(a)) for a in sorted(ads, key=lambda x: int(x[3:]))],
        "ad_limits": limits, "deliveries": [delivery_view(d, req) for d in ds],
        "computed": core.candidates(req),
    }
