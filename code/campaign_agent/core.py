"""Deterministic metrics and allocation. Every dollar in the plan is decided here.

Rule (reproduces all 37 worked samples blind): take the candidates that pass every hard check, rank them
by efficiency, and give each min(budget left, scope cap left, ad limit, shared cap left). Requests that sell
indivisible blocks or fixed options are solved by enumeration instead."""
from __future__ import annotations

import itertools
import math

from . import data

EPS = 1e-9


def latest(reports: list[dict], key: str, value: str):
    rows = [r for r in reports if r[key] == value]
    return rows[-1] if rows else None


def _pool(rows, field):
    vals = [r[field] if r else None for r in rows]
    return None if any(v is None for v in vals) or not vals else sum(vals)


def passes(rate: float, op: str, limit: float) -> bool:
    return rate <= limit + EPS if op == "<=" else rate >= limit - EPS


def rate_check(ds: list[dict], metric: str, op: str, limit: float, as_of: str) -> dict:
    """Pooled rate from the latest report per delivery. A newer pending report supersedes an older settled one."""
    rows = [latest(data.secondary_reports(d["delivery_id"], as_of), "metric", metric) for d in ds]
    num, den = _pool(rows, "numerator"), _pool(rows, "denominator")
    rate = 100 * num / den if num is not None and den else None
    pending = any(r and r["numerator"] is None for r in rows)
    return {"metric": metric, "operator": op, "limit": limit, "numerator": num, "denominator": den, "rate": rate,
            "status": "confirmed" if rate is not None else "pending" if pending else "unavailable",
            "meets_limit": None if rate is None else passes(rate, op, limit),
            "reports": [r["report_id"] for r in rows if r],
            "settles_on": max((r["settles_on"] for r in rows if r and r["settles_on"]), default=None)}


def build_candidate(req: dict, sc: dict, ad_id: str, ds: list[dict]) -> dict:
    as_of = req["as_of"]
    prim = [latest(data.outcome_reports(d["delivery_id"], as_of), "event", req["success_event"]) for d in ds]
    sec = rate_check(ds, req["secondary_metric"], req["secondary_operator"], req["secondary_limit_pct"], as_of)
    spend = round(sum(d["spend_usd"] for d in ds), 2)
    count = _pool(prim, "count")
    limits = data.ad_limits(sc["scope_id"], ad_id, as_of)
    current = [l for l in limits if l["in_effect"]]
    return {
        "ad_id": ad_id, "scope_id": sc["scope_id"], "region": sc["region"], "eligible": bool(sc["eligible"]),
        "scope_cap": sc["max_spend_usd"], "limit": current[-1] if current else None, "limits": limits,
        "deliveries": [d["delivery_id"] for d in ds], "spend": spend, "outcomes": count,
        "primary_status": "confirmed" if count is not None else "pending" if any(prim) else "unavailable",
        "primary_reports": [r["report_id"] for r in prim if r],
        "primary_settles": max((r["settles_on"] for r in prim if r and r["settles_on"]), default=None),
        "cpo": spend / count if count else None, "secondary": sec, "unit_value": req["outcome_value_usd"],
    }


def candidates(req: dict) -> list[dict]:
    out = []
    for sc in data.scopes_for_case(req["case_id"]):
        by_ad: dict[str, list] = {}
        for d in data.deliveries(sc["scope_id"], req["as_of"]):
            if data.ad(d["ad_id"])["ad_source"] == "campaign":
                by_ad.setdefault(d["ad_id"], []).append(d)
        out += [build_candidate(req, sc, a, ds) for a, ds in by_ad.items()]
    return out


EMPTY = {"clearances": [], "shared_caps": [], "unit_values": [], "min_outcomes": [], "extra_checks": [],
         "count_bounds": [], "booking_mode": "divisible", "fixed_options": [], "test_slots": [], "conditional_tests": []}


def apply_constraints(req: dict, cands: list[dict], cons: dict) -> None:
    """Attach request-level constraints to candidates and record every reason a candidate cannot be funded."""
    as_of = req["as_of"]
    values = {}
    for v in sorted(cons["unit_values"], key=lambda v: v["effective_on"]):
        if v["effective_on"] <= as_of:
            values[v["ad_id"]] = v["contribution_usd"]
    for c in cands:
        ds = [data.delivery(d) for d in c["deliveries"]]
        why = c["blockers"] = []
        if c["ad_id"] in values:
            c["unit_value"] = values[c["ad_id"]]
        c["net"] = c["net_per_dollar"] = None
        if c["unit_value"] is not None and c["outcomes"] is not None:
            c["unit_net"] = c["unit_value"] - (req["incentive_cost_usd"] or 0)
            c["net"] = round(c["outcomes"] * c["unit_net"] - c["spend"], 2)
            c["net_per_dollar"] = c["net"] / c["spend"] if c["spend"] else None
        for b in cons["count_bounds"]:
            s = c["secondary"]
            if b["ad_id"] == c["ad_id"] and s["status"] == "pending" and b["denominator"] == s["denominator"]:
                best, worst = b["confirmed"], b["confirmed"] + b["max_additional"]
                if s["operator"] == ">=":
                    best, worst = worst, best
                s["bounds"] = {"best_pct": round(100 * best / b["denominator"], 4),
                               "worst_pct": round(100 * worst / b["denominator"], 4)}
                s["worst_case_passes"] = passes(100 * worst / b["denominator"], s["operator"], s["limit"])
        c["extra_checks"] = [rate_check(ds, x["metric"], x["operator"], x["limit_pct"], as_of) for x in cons["extra_checks"]]
        c["clearance"] = next((x for x in cons["clearances"]
                               if x["ad_id"] == c["ad_id"] and x["scope_id"] == c["scope_id"]), None)
        if not c["eligible"]:
            why.append("scope is not eligible for this request")
        if c["scope_cap"] == 0:
            why.append("scope spend cap is $0")
        if c["limit"] and c["limit"]["max_spend_usd"] == 0:
            why.append(f"current ad limit is $0 ({c['limit']['limit_id']})")
        if c["outcomes"] is None:
            why.append(f"qualifying outcome is {c['primary_status']}")
        elif c["outcomes"] == 0:
            why.append("settled qualifying outcome count is zero")
        for m in cons["min_outcomes"]:
            if c["outcomes"] and c["outcomes"] < m["count"]:
                why.append(f"{c['outcomes']} confirmed outcomes is below the required {m['count']}")
        for s in [c["secondary"], *c["extra_checks"]]:
            if s["meets_limit"] is False:
                why.append(f"{s['metric']} {s['rate']:.2f}% misses {s['operator']} {s['limit']:g}%")
            elif s["meets_limit"] is None and not s.get("worst_case_passes"):
                why.append(f"{s['metric']} is {s['status']}" + (" and its worst case misses the limit" if "bounds" in s else ""))
        if c["clearance"] and c["clearance"]["verdict"] not in ("cleared", "cleared_with_approved_change"):
            why.append("creative does not meet the current placement clearance")
        if c["net"] is not None and c["net"] <= 0 and cons["booking_mode"] == "divisible":
            why.append("net contribution is not positive")


def efficiency(c: dict) -> float:
    """Net contribution per dollar when outcomes are priced, else qualifying outcomes per dollar. Higher is better."""
    return c["net_per_dollar"] if c["net_per_dollar"] is not None else 1 / c["cpo"]


def _greedy(req, ok, cons):
    left, scope_used, plan, steps = req["budget_usd"], {}, [], []
    groups = {}
    for g in sorted(cons["shared_caps"], key=lambda g: g["effective_on"]):
        if g["effective_on"] <= req["as_of"]:
            groups[frozenset(g["ad_ids"])] = g["cap_usd"]
    used = dict.fromkeys(groups, 0.0)
    def safer_first(c):
        """Tie-break on the secondary rate: the lower rate under a "<=" limit, the higher rate under a ">=" limit."""
        rate = c["secondary"]["rate"] or 0
        return -rate if req["secondary_operator"] == ">=" else rate

    for c in sorted(ok, key=lambda c: (-efficiency(c), safer_first(c), c["ad_id"])):
        room = {"budget left": left}
        if c["scope_cap"] is not None:
            room["scope cap left"] = c["scope_cap"] - scope_used.get(c["scope_id"], 0)
        if c["limit"] and c["limit"]["max_spend_usd"] is not None:
            room["ad limit"] = c["limit"]["max_spend_usd"]
        for g, cap in groups.items():
            if c["ad_id"] in g:
                room["shared cap left"] = cap - used[g]
        binding = min(room, key=room.get)
        amt = round(max(room[binding], 0), 2)
        steps.append({"ad_id": c["ad_id"], "scope_id": c["scope_id"], "usd": amt, "binding": binding,
                      "room": {k: round(v, 2) for k, v in room.items()}})
        if amt > 0:
            plan.append({"ad_id": c["ad_id"], "scope_id": c["scope_id"], "usd": amt})
            left = round(left - amt, 2)
            scope_used[c["scope_id"]] = scope_used.get(c["scope_id"], 0) + amt
            for g in groups:
                if c["ad_id"] in g:
                    used[g] += amt
    return plan, steps


def _one_block(req, ok):
    """At most one complete block at its signed price; projected outcomes are rounded down."""
    steps, best = [], None
    for c in ok:
        price = c["limit"]["max_spend_usd"] if c["limit"] else None
        if price is None or price > req["budget_usd"] + EPS or (c["scope_cap"] is not None and price > c["scope_cap"] + EPS):
            continue
        n = math.floor(price * c["outcomes"] / c["spend"] + EPS)
        net = round(n * c["unit_net"] - price, 2) if c.get("unit_net") is not None else None
        steps.append({"ad_id": c["ad_id"], "scope_id": c["scope_id"], "usd": price, "projected_outcomes": n,
                      "projected_net_usd": net})
        c["projection"] = steps[-1]
        score = net if req["objective"] == "net_value" else n
        if score is None or score <= 0:
            continue
        if best is None or (score, -price) > best[0]:
            best = ((score, -price), {"ad_id": c["ad_id"], "scope_id": c["scope_id"], "usd": price})
    return [best[1]] if best else [], steps


def _fixed_options(req, cands, cons):
    """Enumerate sets of non-overlapping options; check budget, caps, and the combined projected secondary rate."""
    pairs = {(c["ad_id"], c["scope_id"]): c for c in cands}
    steps, best = [], None
    opts = cons["fixed_options"]
    for k in range(1, len(opts) + 1):
        for combo in itertools.combinations(opts, k):
            legs = [l for o in combo for l in o["legs"]]
            keys = [(l["ad_id"], l["scope_id"]) for l in legs]
            usd, n = sum(l["usd"] for l in legs), sum(l["outcomes"] for l in legs)
            num, den = sum(l["secondary_count"] for l in legs), sum(l["secondary_denominator"] for l in legs)
            rate, why = 100 * num / den if den else None, []
            if len(set(keys)) < len(keys):
                why.append("options overlap")
            if usd > req["budget_usd"] + EPS:
                why.append("over budget")
            if rate is None or not passes(rate, req["secondary_operator"], req["secondary_limit_pct"]):
                why.append("combined secondary rate misses the limit")
            for l in legs:
                c = pairs.get((l["ad_id"], l["scope_id"]))
                cap = [x for x in ((c["scope_cap"], (c["limit"] or {}).get("max_spend_usd")) if c else (0,)) if x is not None]
                if not c or not c["eligible"] or any(l["usd"] > x + EPS for x in cap):
                    why.append(f"{l['ad_id']} in {l['scope_id']} exceeds its cap or is not eligible")
            steps.append({"options": [o["name"] for o in combo], "usd": usd, "projected_outcomes": n,
                          "projected_secondary_pct": None if rate is None else round(rate, 2), "rejected_because": why})
            if not why and (best is None or (n, -usd) > best[0]):
                best = ((n, -usd), [{"ad_id": l["ad_id"], "scope_id": l["scope_id"], "usd": l["usd"]} for l in legs])
    return best[1] if best else [], steps


def allocate(req: dict, cands: list[dict], cons: dict) -> dict:
    apply_constraints(req, cands, cons)
    ok = [c for c in cands if not c["blockers"]]
    mode = cons["booking_mode"]
    if mode == "fixed_options" and cons["fixed_options"]:
        plan, steps = _fixed_options(req, cands, cons)
    elif mode == "one_full_block":
        plan, steps = _one_block(req, ok)
    else:
        plan, steps = _greedy(req, ok, cons)
    top = sorted((efficiency(c) for c in ok), reverse=True)
    same_scope = len({c["scope_id"] for c in ok}) < len(ok)
    tie = mode == "divisible" and same_scope and any(abs(a - b) < 1e-9 for a, b in zip(top, top[1:]))
    return {"allocations": plan, "unallocated_usd": round(req["budget_usd"] - sum(p["usd"] for p in plan), 2),
            "mode": mode, "steps": steps, "unresolved_tie": tie}
