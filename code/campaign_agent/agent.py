"""One request end to end: retrieve -> read (model) -> validate -> allocate (code) -> write (model) -> verify."""
from __future__ import annotations

import json
from pathlib import Path

from . import constraints, core, data, dossier, feasibility, llm, media, schemas, verify

PROMPTS = Path(__file__).resolve().parents[1] / "prompts"


def _r(x, n=2):
    return None if x is None else round(x, n)


def _dump(x) -> str:
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"))


def records_view(req: dict, d: dict) -> dict:
    """The dossier as the model sees it, with each limit marked current, superseded, or future."""
    limits, by_pair = [], {}
    for l in d["ad_limits"]:
        by_pair.setdefault((l["scope_id"], l["ad_id"]), []).append(l)
    for ls in by_pair.values():
        live = [l for l in ls if l["in_effect"]]
        for l in ls:
            state = "future" if not l["in_effect"] else "current" if l is live[-1] else "superseded"
            limits.append({k: v for k, v in l.items() if k not in ("in_effect", "reported_on")} | {"state": state})
    dels = []
    for x in d["deliveries"]:
        x = {k: v for k, v in x.items() if k != "scope"} | {"scope_id": x["scope"]["scope_id"]}
        dels.append({k: v for k, v in x.items() if v != []})
    return {"request": d["request"], "brief": d["brief"], "scopes": d["scopes"], "ads": d["ads"],
            "ad_limits": limits, "deliveries": dels}


def shown_ads(d: dict) -> list[tuple[str, tuple | None]]:
    """Creatives worth looking at: every ad in an eligible scope with its playback window, plus referenced peers."""
    out = {}
    for c in d["computed"]:
        if c["eligible"]:
            out[c["ad_id"]] = media.playback_window(c["deliveries"], d["request"]["as_of"])
    for a in d["ads"]:
        if a["ad_source"] == "peer":
            out.setdefault(a["ad_id"], None)
    return list(out.items())


def image_blocks(d: dict) -> list:
    blocks = []
    for ad_id, window in shown_ads(d):
        path = data.ad(ad_id)["media_path"]
        if not path:
            blocks.append({"type": "text", "text": f"{ad_id}: text only, no image or video attached."})
            continue
        b64, note = media.render(path, window)
        blocks += [{"type": "text", "text": f"{ad_id}: {note}."},
                   {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": b64}}]
    return blocks


def _sec(s: dict) -> dict:
    return {"secondary_metric": s["metric"], "secondary_count": s["numerator"], "secondary_denominator": s["denominator"],
            "secondary_pct": _r(s["rate"]), "secondary_status": s["status"], "meets_limit": s["meets_limit"],
            "secondary_settles_on": s["settles_on"], **({"secondary_bounds": s["bounds"]} if "bounds" in s else {})}


def ab_facts(req: dict, d: dict) -> list[dict]:
    out = []
    for cid in sorted({t["comparison_id"] for x in d["deliveries"] for t in x["ab_tests"]}):
        arms, facts = {}, []
        for r in data.ab_test(cid, req["as_of"]):
            arms.setdefault(r["arm_id"], []).append(r)
        for arm, rows in sorted(arms.items()):
            ds = [data.delivery(r["delivery_id"]) for r in rows]
            per = []
            for r, x in zip(rows, ds):
                sc = data.scope(x["scope_id"])
                c = core.build_candidate(req, sc, x["ad_id"], [x])
                w = media.playback_window([x["delivery_id"]], req["as_of"])
                per.append({"delivery_id": x["delivery_id"], "ad_id": x["ad_id"], "scope_id": x["scope_id"],
                            "scope_eligible": c["eligible"], "audience": sc["audience"], "spend_usd": c["spend"],
                            "qualifying_outcomes": c["outcomes"], "primary_status": c["primary_status"],
                            "primary_settles_on": c["primary_settles"], "cost_per_outcome": _r(c["cpo"]), **_sec(c["secondary"]),
                            "playback_window": f"{media.stamp(w[0])}-{media.stamp(w[1])}" if w else "full ad",
                            "design_note": " ".join((r["assignment_method"], r["changed_element"], r["held_fixed"]))})
            a = {"arm_id": arm, "deliveries": per}
            if len(ds) > 1:
                c = core.build_candidate(req, data.scope(ds[0]["scope_id"]), ds[0]["ad_id"], ds)
                a["pooled_only_if_assignment_is_clean"] = {
                    "spend_usd": c["spend"], "qualifying_outcomes": c["outcomes"], "cost_per_outcome": _r(c["cpo"]),
                    **_sec(c["secondary"]), "same_scope": len({x["scope_id"] for x in ds}) == 1}
            facts.append(a)
        tot, lift = [a.get("pooled_only_if_assignment_is_clean") or a["deliveries"][0] for a in facts], {}
        if len(tot) == 2 and all(t["qualifying_outcomes"] for t in tot):
            a, b = tot
            lift = {"outcome_difference_second_vs_first_arm": b["qualifying_outcomes"] - a["qualifying_outcomes"],
                    "outcome_change_pct": _r(100 * (b["qualifying_outcomes"] / a["qualifying_outcomes"] - 1), 1),
                    "cost_per_outcome_change_pct": _r(100 * (b["cost_per_outcome"] / a["cost_per_outcome"] - 1), 1)}
        out.append({"comparison_id": cid, "arms": facts, **lift})
    return out


def decision_view(req: dict, cands: list[dict], plan: dict) -> dict:
    got = {(p["ad_id"], p["scope_id"]): p["usd"] for p in plan["allocations"]}
    rows = []
    for c in cands:
        s, one = c["secondary"], None
        if s["rate"] is not None and c["eligible"]:
            one = _r(100 * (s["numerator"] + (1 if s["operator"] == "<=" else -1)) / s["denominator"])
        cap = min([x for x in (c["scope_cap"], (c["limit"] or {}).get("max_spend_usd")) if x is not None], default=None)
        usd = got.get((c["ad_id"], c["scope_id"]), 0)
        rows.append({"ad_id": c["ad_id"], "scope_id": c["scope_id"], "region": c["region"], "funded_usd": usd,
                     "room_left_under_own_caps_usd": None if cap is None else _r(cap - usd),
                     "spend_usd": c["spend"], "qualifying_outcomes": c["outcomes"], "primary_status": c["primary_status"],
                     "primary_settles_on": c["primary_settles"], "cost_per_outcome": _r(c["cpo"]),
                     "outcomes_per_100_usd": _r(100 / c["cpo"]) if c["cpo"] else None,
                     "net_value_usd": c["net"], "net_value_per_dollar": _r(c["net_per_dollar"]), **_sec(s),
                     "points_from_limit": _r(abs(s["rate"] - s["limit"])) if s["rate"] is not None else None,
                     "rate_if_one_more_failure": one,
                     **({"projection": c["projection"]} if "projection" in c else {}),
                     "extra_checks": [_sec(x) for x in c["extra_checks"]], "not_fundable_because": c["blockers"]})
    funded, pooled = [c for c in cands if (c["ad_id"], c["scope_id"]) in got], None
    if len(funded) > 1:
        sp, n = sum(c["spend"] for c in funded), sum(c["outcomes"] for c in funded)
        pooled = {"spend_usd": _r(sp), "qualifying_outcomes": n, "cost_per_outcome": _r(sp / n)}
    return {"budget_usd": req["budget_usd"], "allocations_in_booking_order": plan["allocations"],
            "unallocated_usd": plan["unallocated_usd"], "how": plan["steps"], "candidates": rows, "funded_ads_combined": pooled}


def segment_facts(d: dict) -> list[dict]:
    out = []
    for x in d["deliveries"]:
        for s in x["video_segments"]:
            n, clicks = s["playbacks_at_start"], s.get("cta_clicks")
            out.append({"segment_report_id": s["segment_report_id"], "delivery_id": x["delivery_id"], "ad_id": x["ad_id"],
                        "window": f"{media.stamp(s['segment_start_ms'])}-{media.stamp(s['segment_end_ms'])}",
                        "cta_clicks": clicks, "playbacks_at_start": n,
                        "cta_clicks_per_100_starts": _r(100 * clicks / n) if clicks is not None and n else None,
                        "retained_pct": _r(100 * s["playbacks_at_end"] / n, 1) if n else None})
    return out


def run_case(req: dict, read_effort: str = "medium", write_effort: str = "low") -> dict:
    d = dossier.build(req)
    view = records_view(req, d)
    trace, usage = {"case_id": req["case_id"], "steps": []}, []
    trace["steps"].append({"step": "retrieve", "scopes": [s["scope_id"] for s in d["scopes"]],
                           "deliveries": [x["delivery_id"] for x in d["deliveries"]], "ad_limits": [l["limit_id"] for l in d["ad_limits"]],
                           "creatives_shown": [{"ad_id": a, "window_ms": w} for a, w in shown_ads(d)]})

    # 1. Read: request prose, clearance notes, and creatives become typed constraints.
    content = [*image_blocks(d), {"type": "text", "text": "Records available by the cutoff:\n" + _dump(view)}]
    read_sys = (PROMPTS / "read.md").read_text(encoding="utf-8")

    def read(blocks, label):
        wire, u = llm.call(read_sys, blocks, schemas.READ, read_effort)
        usage.append({"call": label, **u})
        raw = schemas.expand(wire)
        cons, errs = constraints.validate(req, d, raw)
        cands = core.candidates(req)
        plan = core.allocate(req, cands, cons)
        errs += verify.reading_gaps(plan, cands, cons)
        trace["steps"].append({"step": label, "output": raw, "rejected_or_missing": errs})
        return wire, raw, cons, cands, plan, errs

    wire, raw, cons, cands, plan, errs = read(content, "read")
    if errs:
        wire, raw, cons, cands, plan, errs = read(content + [{"type": "text", "text": (
            "A previous reading was checked by code and had these problems. Read the sources again and return the full corrected "
            "result. Drop a constraint if the text does not support it.\nPrevious reading:\n" + _dump(wire)
            + "\nProblems:\n- " + "\n- ".join(errs))}], "read_retry")

    # 2. Decide: code only.
    tests = feasibility.assess(cons["test_slots"], plan["unallocated_usd"])
    decision = decision_view(req, cands, plan)
    trace["steps"].append({"step": "allocate", "mode": plan["mode"], "constraints_used": cons, "decision": decision, "tests": tests})

    # 3. Write: narrative around the fixed plan.
    settled_zero = {c["ad_id"] for c in cands if c["eligible"] and c["outcomes"] == 0}
    conds = [{"ad_id": t["ad_id"], "condition": "settled qualifying count is zero", "met": t["ad_id"] in settled_zero}
             for t in cons["conditional_tests"]]
    facts = {"decision": decision, "comparisons_computed": ab_facts(req, d), "tests_computed": tests, "conditional_tests": conds,
             "clearances": cons["clearances"], "creative_notes": raw["creative_notes"], "video_segments": segment_facts(d)}
    body = "Records available by the cutoff:\n" + _dump(view) + "\n\nFacts computed and checked by code:\n" + _dump(facts)
    write_sys = (PROMPTS / "write.md").read_text(encoding="utf-8")

    def write(text_in, label):
        out, u = llm.call(write_sys, [{"type": "text", "text": text_in}], schemas.WRITE, write_effort)
        out.pop("status", None)  # closing constant from the schema, not content
        usage.append({"call": label, **u})
        issues = verify.check_text(req, d, facts, body, out)
        trace["steps"].append({"step": label, "output": out, "issues": issues})
        return out, issues

    text, issues = write(body, "write")
    if issues:
        redo, left = write(body + "\n\nA previous draft was checked by code and had these problems. Return the full corrected result."
                           "\nPrevious draft:\n" + _dump(text) + "\nProblems:\n- " + "\n- ".join(issues), "write_retry")
        if len(left) <= len(issues):
            text, issues = redo, left

    row = verify.assemble(req, d, cands, plan, tests, text)
    trace["open_issues"] = errs + issues + verify.check_plan(req, cands, plan)
    trace["usage"], trace["output"] = usage, row
    return trace
