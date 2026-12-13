"""Deterministic checks on the model's reading and writing, and the final row assembly."""
from __future__ import annotations

import datetime as dt
import json
import re

from . import constraints, data


def reading_gaps(plan: dict, cands: list[dict], cons: dict) -> list[str]:
    out = []
    if plan["unresolved_tie"]:
        ads = sorted({c["ad_id"] for c in cands if not c["blockers"]})
        out.append(f"{', '.join(ads)} have identical results in the same placement, so the numbers cannot separate them. "
                   "Check whether the request or the current note restricts the creative, compare the ads against that rule, "
                   "and report clearances for each.")
    for sid in {x["scope_id"] for x in cons["clearances"]}:
        missing = ({c["ad_id"] for c in cands if c["scope_id"] == sid and c["eligible"]}
                   - {x["ad_id"] for x in cons["clearances"] if x["scope_id"] == sid})
        if missing:
            out.append(f"a clearance rule was read for {sid} but there is no accepted clearance entry for {sorted(missing)}")
    if any(x["verdict"] == "unclear" for x in cons["clearances"]):
        out.append("a clearance is unclear; look at the frames and copy again and decide if the rule is met")
    return out


_NEXT_TEST = re.compile(r"\bnext test\b|\btest next\b|\brevis\w* the comparison\b", re.I)
_IF_NOT_READY = re.compile(r"\brevis\w* the comparison\b[^.?!]*\bif the edit is not ready\b", re.I)
_ASSIGNMENT = re.compile(r"\bnext test need\w* a different assignment\b", re.I)


def _edit_ready(facts: dict) -> bool:
    """The tested edit is ready when every arm of the completed comparison has settled results at the cutoff."""
    rows = [x for c in facts["comparisons_computed"] for a in c["arms"] for x in a["deliveries"]]
    return bool(rows) and all(x["primary_status"] == "confirmed" and x["secondary_status"] == "confirmed" for x in rows)
# Wording that says the whole budget is gone. Checked only when the plan leaves money unallocated.
_BUDGET = r"\b(?:budget|money|funds)\b|\ball of it\b|\bevery dollar\b|\b(?:whole|full|entire|total) amount\b"
_IS_SPENT = re.compile(r"\s*(?:\w+\s+){0,2}?(?:is|are|was|were|has been|have been)\s+(?:(?:already|now|fully|all|entirely|completely)\s+)*"
                       r"(?:committed|spent|allocated|used up|exhausted|gone)\b", re.I)
_NONE_LEFT = re.compile(r"(?:\b(?:no (?:money|budget|funds|dollars?)|nothing|none(?: of (?:it|the (?:budget|money)))?)|\$0(?:\.00)?) "
                        r"(?:is |are |was |will be )?(?:left|remain\w*|unallocated|unspent)\b(?: over\b)?|\bleaves? nothing\b", re.I)
_OF_SOMETHING_ELSE = re.compile(r"\s*(?:under|within|in|on|for|of|at|to)\b", re.I)  # "nothing is left under the cap", "... for the test"
_NOT_THE_BUDGET = re.compile(r"\b(?:not|never|cap|limit|ceiling)\b|n't\b", re.I)


def _strings(o):
    if isinstance(o, str):
        yield o
    elif isinstance(o, dict):
        for v in o.values():
            yield from _strings(v)
    elif isinstance(o, list):
        for v in o:
            yield from _strings(v)


def says_budget_is_spent(t: dict, budget: float) -> list[str]:
    """Sentences in the written text that say the budget is already committed, fully spent, used up, or that none is left.
    A sentence saying that a test lacks its own approved budget is not one of these."""
    subject = re.compile(_BUDGET + rf"|\$\s?{re.escape(f'{budget:g}')}(?:\.00)?(?![\d.,]*\d)", re.I)
    out = []
    for text in _strings(t):
        for sentence in re.split(r"(?<=[.!?])\s+", text):
            hit = any(not _OF_SOMETHING_ELSE.match(sentence[m.end():]) for m in _NONE_LEFT.finditer(sentence))
            for m in subject.finditer(sentence):
                clause = re.split(r"[,;:(]", sentence[m.end():])[0]
                v = _IS_SPENT.match(clause)
                hit = hit or bool(v and not _NOT_THE_BUDGET.search(clause[:v.end()]))
            if hit and sentence.strip() not in out:
                out.append(sentence.strip())
    return out


_TIME = re.compile(r"\b\d{1,2}:\d{2}(?:\.\d+)?")
_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b|\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.? \d{1,2}(?:, \d{4})?\b")


def _nums(s: str) -> set[float]:
    return constraints.numbers(_DATE.sub(" ", _TIME.sub(" ", s)))


def check_text(req: dict, d: dict, facts: dict, body: str, t: dict) -> list[str]:
    out = []
    have = constraints.numbers(body)
    have |= {round(x, 1) for x in have} | {float(round(x)) for x in have} | {0.0, 1.0, 2.0}
    ids = set(constraints.ID.findall(body)) | {req["case_id"]}

    def grounded(label, s):
        bad = sorted(x for x in _nums(s) if not any(abs(x - h) < 0.006 for h in have))
        if bad:
            out.append(f"{label} uses {', '.join(f'{b:g}' for b in bad)}, which is not in the supplied facts")

    grounded("rationale", t["rationale"])
    if not t["rationale"].strip():
        out.append("rationale is empty")
    if len(t["rationale"]) > 600:
        out.append("rationale is over 600 characters; tighten it to under 450")
    rat = t["rationale"].strip()
    if rat and (re.search(r"[{}]|</?[a-zA-Z][^>]*>", rat) or rat.count("(") != rat.count(")")
                or not re.search(r"[.!?][\"'”’)]?$", rat)):
        out.append("rationale has stray characters or does not end as a complete sentence; return clean prose only")
    tests, seen = {c["comparison_id"]: c for c in facts["comparisons_computed"]}, set()
    proposed = [c for c in t["comparisons"] if c["status"] == "proposed"]
    for c in t["comparisons"]:
        if c["status"] == "proposed":
            if len(c["arms"]) < 2 or not c["varied"] or not c["held_fixed"] or not c["decision_rule"].strip():
                out.append("a proposed comparison needs two arms, what varies, what is held fixed, and a decision rule")
            if c["comparison_id"]:
                out.append("a proposed comparison must not carry a comparison_id")
            continue
        fact = tests.get(c["comparison_id"])
        if not fact:
            out.append(f"analyzed comparison {c['comparison_id'] or '(blank)'} is not a completed comparison in the records")
            continue
        seen.add(c["comparison_id"])
        if sorted(c["arms"]) != [a["arm_id"] for a in fact["arms"]]:
            out.append(f"{c['comparison_id']} arms must be {[a['arm_id'] for a in fact['arms']]}")
        grounded(f"finding for {c['comparison_id']}", c["finding"])
        if not c["finding"].strip():
            out.append(f"{c['comparison_id']} has no finding")
    out += [f"completed comparison {cid} was not analyzed" for cid in sorted(set(tests) - seen)]
    for x in facts["conditional_tests"]:
        if x["met"] and not proposed:
            out.append(f"the condition for a follow-up test on {x['ad_id']} is met, so propose one")
        if not x["met"] and any(x["ad_id"] in " ".join(c["arms"]) for c in proposed):
            out.append(f"the condition for a follow-up test on {x['ad_id']} is not met, so do not propose one")
    if facts["tests_computed"] and not proposed:
        out.append("the request prices a test, so describe the proposed comparison")
    said = t["rationale"].lower()
    if _ASSIGNMENT.search(req["question"]):
        # The client asked a direct question about the next test: the rationale answers it and the test is laid out.
        if not proposed or not ("assignment" in said and re.search(r"\btest", said)):
            out.append("the request asks whether the next test needs a different assignment. Say in the rationale, in plain words, "
                       "whether the next test needs a different assignment and why. Also add one comparison with status proposed "
                       "for that next test: one change, both arms named, what is held fixed including how subjects are assigned, "
                       "and a decision rule")
    elif _NEXT_TEST.search(req["question"]) and not proposed and not (_IF_NOT_READY.search(req["question"]) and _edit_ready(facts)):
        # "Revise the comparison ... if the edit is not ready" asks for a test only while a result is still unsettled.
        out.append("the request asks about the next test or how to revise the comparison, so add one comparison with status "
                   "proposed: one change, both arms named, what is held fixed, and a decision rule. If today's result already "
                   "answers the question, keep that answer and propose the test that would confirm it or settle what is still open")
    left = facts["decision"]["unallocated_usd"]
    if left > 0:
        # The plan is fixed by code; the text around it must not say the money is gone when some is unallocated.
        wrong = says_budget_is_spent(t, req["budget_usd"])
        if wrong:
            out.append(f"the plan leaves {_money(left)} of the {_money(req['budget_usd'])} budget unallocated, but the text says the "
                       "budget is already committed, spent or used up: " + " / ".join(f'"{w}"' for w in wrong) + ". Rewrite it to "
                       "agree with the plan: state the amount that is unallocated and what holds it back. Saying that a test has no "
                       "approved budget of its own is fine")
    known = {a["ad_id"] for a in d["ads"]}
    for r in t["creative_recommendations"]:
        if r["ad_variant_id"] and r["ad_variant_id"] not in known:
            out.append(f"creative recommendation names unknown ad {r['ad_variant_id']}")
        if r["source_id"] and r["source_id"] not in ids:
            out.append(f"creative recommendation cites unknown source {r['source_id']}")
    for e in t["evidence_notes"]:
        if e["source_id"] not in ids:
            out.append(f"evidence note cites unknown source {e['source_id']}")
        else:
            grounded(f"evidence note {e['source_id']}", e["detail"])
    return out


def _r(x):
    return None if x is None else round(x, 2)


def _num(x):
    return int(x) if float(x).is_integer() else x


def _money(x):
    return f"${x:,.2f}".replace(".00", "")


def _day(s):
    x = dt.date.fromisoformat(s)
    return f"{x:%b} {x.day}"


def metric_row(req: dict, c: dict) -> dict:
    name = req["objective"]
    value, unit = {"net_value": (c["net"], "USD"), "max_confirmed_outcomes": (c["outcomes"], "count")}.get(name, (_r(c["cpo"]), "USD"))
    s, status = c["secondary"], c["primary_status"]
    if status == "confirmed" and value is None:
        status = "unavailable"  # a settled zero has no cost per outcome
    row = {"ad_variant_id": c["ad_id"], "scope": {"scope_id": c["scope_id"]}, "spend_usd": c["spend"],
           "qualifying_outcomes": c["outcomes"], "primary": {"name": name, "value": value, "unit": unit, "status": status},
           "secondary": {"name": s["metric"], "value": _r(s["rate"]), "unit": "percent", "status": s["status"],
                         "operator": s["operator"], "limit": s["limit"], "meets_limit": s["meets_limit"],
                         "numerator": s["numerator"], "denominator": s["denominator"]}}
    if "bounds" in s:
        row["secondary"] |= s["bounds"] | {"worst_case_meets_limit": s["worst_case_passes"]}
    if "projection" in c:
        p = c["projection"]
        row["projected_outcomes"] = p["projected_outcomes"]
        if p["projected_net_usd"] is not None:
            row["projected_net_value_usd"] = p["projected_net_usd"]
        # The decision rests on the forecast for the block, so that is the primary value. The guide's status for
        # a value that comes from a forecast is `projected`; the settled historical figure is kept next to it.
        forecast = {"net_value": p["projected_net_usd"], "max_confirmed_outcomes": p["projected_outcomes"]}.get(
            name, _r(p["usd"] / p["projected_outcomes"]) if p["projected_outcomes"] else None)
        if forecast is not None:
            row["primary"] = {"name": name, "value": forecast, "unit": unit, "status": "projected",
                              "historical_value": value, "historical_status": status}
    if c["extra_checks"]:
        row["additional_checks"] = [{"name": x["metric"], "value": _r(x["rate"]), "unit": "percent", "status": x["status"],
                                     "operator": x["operator"], "limit": x["limit"], "meets_limit": x["meets_limit"]}
                                    for x in c["extra_checks"]]
    return row


def _due(r):
    return f"pending until {_day(r['settles_on'])}" if r["settles_on"] else "pending"


def evidence(req: dict, cands: list[dict], notes: list[dict]) -> list[dict]:
    """Code cites every record the decision used; the model adds creatives, comparisons, segments, and peers."""
    refs = [{"source_id": req["case_id"], "detail": f"{_money(req['budget_usd'])} budget, {_day(req['as_of'])} cutoff, "
             f"{req['secondary_metric']} {req['secondary_operator']} {req['secondary_limit_pct']:g}%."}]
    scopes = set()
    for c in (c for c in cands if c["eligible"]):
        who = f"{c['ad_id']} in {c['region']}"
        if c["scope_id"] not in scopes:
            scopes.add(c["scope_id"])
            cap = "no scope cap" if c["scope_cap"] is None else f"{_money(c['scope_cap'])} spend cap"
            refs.append({"source_id": c["scope_id"], "detail": f"Eligible placement in {c['region']}, {cap}."})
        prim = {r["report_id"]: r for x in c["deliveries"] for r in data.outcome_reports(x, req["as_of"])}
        for rid in c["primary_reports"]:
            r = prim[rid]
            what = f"{r['count']} qualifying outcomes" if r["count"] is not None else f"qualifying outcomes {_due(r)}"
            spend = _money(data.delivery(r["delivery_id"])["spend_usd"])
            refs.append({"source_id": rid, "detail": f"{who}: {what} on {spend} of spend ({r['delivery_id']})."})
        sec = {r["report_id"]: r for x in c["deliveries"] for r in data.secondary_reports(x, req["as_of"])}
        for rid in [i for s in (c["secondary"], *c["extra_checks"]) for i in s["reports"]]:
            r = sec[rid]
            what = f"{r['numerator']} of {r['denominator']}" if r["numerator"] is not None else _due(r)
            refs.append({"source_id": rid, "detail": f"{who}: {r['metric']} {what}."})
        if c["limit"]:
            l = c["limit"]
            cap = f"{_money(l['max_spend_usd'])} limit" if l["max_spend_usd"] is not None else f"{l['remaining_capacity']} units of capacity"
            refs.append({"source_id": l["limit_id"], "detail": f"{who}: {cap}, effective {_day(l['effective_on'])}."})
    have = {r["source_id"] for r in refs}
    return refs + [n for n in notes if n["source_id"] not in have]


def _lower_ids(text: str, d: dict) -> str:
    """Record IDs are lowercase. The model sometimes capitalizes one that opens a sentence ("Ad_64 also meets...");
    put any token that is one of this case's IDs back in its exact form."""
    known = set(constraints.ID.findall(json.dumps(d, default=str)))
    return constraints.ID.sub(lambda m: m.group(0).lower() if m.group(0).lower() in known else m.group(0), text)


def _lower_all(lines: list[str], d: dict) -> list[str]:
    return [_lower_ids(x, d) for x in lines]


def assemble(req: dict, d: dict, cands: list[dict], plan: dict, tests: list[dict], t: dict) -> dict:
    comps = []
    slot = next((x for x in tests if x["recommended"]), tests[0] if tests else None)
    for c in t["comparisons"]:
        row = {"status": c["status"], "comparison_id": c["comparison_id"] or None, "arms": c["arms"],
               "varied": _lower_all(c["varied"], d), "held_fixed": _lower_all(c["held_fixed"], d)}
        if c["status"] == "analyzed":
            row["finding"] = _lower_ids(c["finding"], d)
        else:
            row["decision_rule"] = _lower_ids(c["decision_rule"], d)
            if slot:  # cost and timing always come from code
                row |= {k: v for k, v in slot.items() if k not in ("name", "recommended", "feasible", "shortfall_usd")}
                slot = None
        comps.append(row)
    recs = [{"ad_variant_id": r["ad_variant_id"] or None} | {k: v for k, v in r.items() if v} for r in t["creative_recommendations"]]
    refs = evidence(req, cands, [n | {"detail": _lower_ids(n["detail"], d)} for n in t["evidence_notes"]])
    cited, known = {r["source_id"] for r in refs}, set(constraints.ID.findall(json.dumps(d, default=str)))
    for r in recs:  # the field guide: put the detail in `reference` and cite the source in the evidence list
        src = r.get("source_id")
        if src and src in known and src not in cited:
            cited.add(src)
            refs.append({"source_id": src, "detail": _lower_ids(r.get("reference") or r.get("element") or "Source of the creative recommendation.", d)})
    cells = {
        "allocations_json": [{"ad_variant_id": p["ad_id"], "scope": {"scope_id": p["scope_id"]}, "allocation_usd": _num(p["usd"])}
                             for p in plan["allocations"]],
        "decision_metrics_json": [metric_row(req, c) for c in cands if c["eligible"]],
        "creative_recommendations_json": recs,
        "comparisons_json": comps,
        "evidence_refs_json": refs,
    }
    out = {"case_id": req["case_id"], "unallocated_budget_usd": _num(plan["unallocated_usd"]),
           "rationale": _lower_ids(re.sub(r"\s+", " ", t["rationale"]).strip(), d)}
    return out | {k: json.dumps(v, ensure_ascii=False, separators=(",", ":")) for k, v in cells.items()}


def check_plan(req: dict, cands: list[dict], plan: dict) -> list[str]:
    """Final gate on the money."""
    out, pairs, by_scope = [], {(c["ad_id"], c["scope_id"]): c for c in cands}, {}
    total = sum(p["usd"] for p in plan["allocations"])
    if abs(total + plan["unallocated_usd"] - req["budget_usd"]) > 0.005 or plan["unallocated_usd"] < -0.005:
        out.append("allocations do not reconcile to the budget")
    for p in plan["allocations"]:
        c = pairs[p["ad_id"], p["scope_id"]]
        by_scope[p["scope_id"]] = by_scope.get(p["scope_id"], 0) + p["usd"]
        if c["blockers"] and plan["mode"] != "fixed_options":
            out.append(f"{p['ad_id']} was funded despite: {'; '.join(c['blockers'])}")
        if c["limit"] and c["limit"]["max_spend_usd"] is not None and p["usd"] > c["limit"]["max_spend_usd"] + 0.005:
            out.append(f"{p['ad_id']} exceeds its ad limit")
    for sid, usd in by_scope.items():
        cap = data.scope(sid)["max_spend_usd"]
        if cap is not None and usd > cap + 0.005:
            out.append(f"{sid} exceeds its scope cap")
    return out
