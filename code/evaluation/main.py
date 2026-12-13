"""Evaluate a finished run:  python code/evaluation/main.py

Reads output.csv, the agent traces, and the databases. It does not import the agent's metric or allocation code:
rates, costs, caps, and the hard rules in the request are derived again here with SQL and text patterns, so a
misread constraint shows up as a disagreement. Writes evaluation.md and usage_report.md next to this file."""
from __future__ import annotations

import argparse
import csv
import json
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
HEADER = ["case_id", "allocations_json", "unallocated_budget_usd", "decision_metrics_json", "creative_recommendations_json",
          "comparisons_json", "evidence_refs_json", "rationale"]
PRICES = {"claude-sonnet-5-5": (2.00, 10.00, 0.10, 2.50)}


class Db:
    def __init__(self, folder: Path):
        self.con = sqlite3.connect(":memory:")
        self.con.row_factory = sqlite3.Row
        for f in sorted(folder.glob("*.sqlite")):
            self.con.execute("attach database ? as src", (str(f),))
            self.con.execute(f"create table {f.stem} as select * from src.{f.stem}")
            self.con.commit()
            self.con.execute("detach database src")
        for t, c in (("outcome_reports", "delivery_id"), ("secondary_reports", "delivery_id"), ("delivery_report", "scope_id"), ("case_scopes", "case_id")):
            self.con.execute(f"create index ix_{t} on {t}({c})")

    def q(self, sql, *a):
        return [dict(r) for r in self.con.execute(sql, a)]

    def latest(self, table, key, value, delivery, as_of):
        r = self.q(f"select * from {table} where delivery_id=? and {key}=? and reported_on<=? order by reported_on desc limit 1", delivery, value, as_of)
        return r[0] if r else None

    def pair(self, req, scope, ad):
        """Independent rebuild of one ad in one scope."""
        ds = self.q("select * from delivery_report where scope_id=? and ad_id=? and delivery_date<=?", scope, ad, req["as_of"])
        o = [self.latest("outcome_reports", "event", req["success_event"], d["delivery_id"], req["as_of"]) for d in ds]
        s = [self.latest("secondary_reports", "metric", req["secondary_metric"], d["delivery_id"], req["as_of"]) for d in ds]
        n = sum(x["count"] for x in o) if o and all(x and x["count"] is not None for x in o) else None
        ok = s and all(x and x["numerator"] is not None and x["denominator"] for x in s)
        rate = 100 * sum(x["numerator"] for x in s) / sum(x["denominator"] for x in s) if ok else None
        lim = self.q("select * from ad_limits where scope_id=? and ad_id=? and effective_on<=? and reported_on<=? order by effective_on desc, reported_on desc limit 1",
                     scope, ad, req["as_of"], req["as_of"])
        return {"ran": bool(ds), "spend": sum(d["spend_usd"] for d in ds), "n": n, "rate": rate, "limit": lim[0] if lim else None,
                "reports": {x["report_id"] for x in o + s if x}, "pending_secondary": any(x and x["numerator"] is None for x in s)}


def within(rate, req):
    lim = float(req["secondary_limit_pct"])
    return rate is not None and (rate <= lim + 1e-9 if req["secondary_operator"] == "<=" else rate >= lim - 1e-9)


def seconds(t):
    m, s = t.split(":")
    return 60 * int(m) + float(s)


def evaluate(db: Db, req: dict, row: dict, trace: dict) -> dict:
    ev, rs, dc = [], [], []  # problems found under Evidence, Reasoning, Decision
    cid, as_of, q = req["case_id"], req["as_of"], req["question"]
    cells = {k: json.loads(row[k]) for k in HEADER if k.endswith("_json")}
    if any(not isinstance(v, list) or any(not isinstance(x, dict) for x in v) for v in cells.values()):
        return {"verdict": "FAIL", "Evidence": [], "Reasoning": [], "Decision": ["a JSON cell is not an array of objects"], "funded": ""}
    alloc, metrics, recs, comps, refs = (cells[k] for k in HEADER if k.endswith("_json"))
    scopes = {s["scope_id"]: s for s in db.q("select * from case_scopes where case_id=?", cid)}
    allocate = next((s for s in trace["steps"] if s["step"] == "allocate"), {})
    cons, mode = allocate.get("constraints_used", {}), allocate.get("mode", "divisible")

    # Evidence: citations resolve to real records, were published by the cutoff, and cover what was funded.
    cited = {r["source_id"] for r in refs}
    for sid in cited:
        kind = sid.rsplit("_", 1)[0]
        tbl = {"outcome-report": ("outcome_reports", "report_id"), "secondary-report": ("secondary_reports", "report_id"), "ad-limit": ("ad_limits", "limit_id"),
               "ab-test": ("ab_tests", "comparison_id"), "video-segment": ("video_segment_metrics", "segment_report_id"), "scope": ("case_scopes", "scope_id"),
               "delivery": ("delivery_report", "delivery_id"), "ad": ("ads", "ad_id")}.get(kind)
        if not tbl:
            if sid != cid:
                ev.append(f"cites unknown source {sid}")
            continue
        rec = db.q(f"select * from {tbl[0]} where {tbl[1]}=?", sid)
        if not rec:
            ev.append(f"cites missing record {sid}")
            continue
        seen = rec[0].get("reported_on") or rec[0].get("delivery_date")
        if seen and seen > as_of:
            ev.append(f"{sid} was not available by {as_of}")
        owner = rec[0].get("scope_id")
        if not owner and "delivery_id" in rec[0]:
            owner = db.q("select scope_id from delivery_report where delivery_id=?", rec[0]["delivery_id"])[0]["scope_id"]
        if owner and owner not in scopes:
            own = db.q("select case_id from case_scopes where scope_id=?", owner)
            if own and own[0]["case_id"] and not any(d in q for d in [r["delivery_id"] for r in db.q("select delivery_id from delivery_report where scope_id=?", owner)]):
                ev.append(f"{sid} belongs to another case")

    # Decision: hard limits, derived again.
    total, by_scope, pairs = 0.0, defaultdict(float), {}
    for a in alloc:
        ad, sid, usd = a["ad_variant_id"], a["scope"]["scope_id"], float(a["allocation_usd"])
        total += usd
        by_scope[sid] += usd
        s, name = scopes.get(sid), f"{ad} in {sid}"
        if not s or s["eligible"] != 1:
            dc.append(f"{name} is not an eligible scope for this case")
            continue
        p = pairs[ad, sid] = db.pair(req, sid, ad)
        lim = p["limit"]["max_spend_usd"] if p["limit"] else None
        if not p["ran"]:
            dc.append(f"{name} has no delivery by the cutoff")
        if lim is not None and usd > lim + 0.005:
            dc.append(f"{name} gets ${usd:g}, above its ${lim:g} ad limit")
        if db.q("select ad_source from ads where ad_id=?", ad)[0]["ad_source"] != "campaign":
            dc.append(f"{ad} is a peer ad")
        if mode != "fixed_options":
            if not p["n"]:
                dc.append(f"{name} has no settled qualifying outcomes")
            bounded = next((b for b in cons.get("count_bounds", []) if b["ad_id"] == ad), None)
            if bounded and p["pending_secondary"]:
                if not within(100 * (bounded["confirmed"] + bounded["max_additional"]) / bounded["denominator"], req):
                    dc.append(f"{name} misses the limit in the worst case")
            elif not within(p["rate"], req):
                dc.append(f"{name} does not pass {req['secondary_metric']} on settled data")
            if not p["reports"] <= cited:
                ev.append(f"{name}: deciding reports {sorted(p['reports'] - cited)} are not cited")
        verdicts = [c["verdict"] for c in cons.get("clearances", []) if c["ad_id"] == ad and c["scope_id"] == sid]
        if any(v not in ("cleared", "cleared_with_approved_change") for v in verdicts):
            dc.append(f"{name} was funded without placement clearance")
        if mode != "fixed_options" and lim is not None and re.search(r"no partial|full-budget alternatives|indivisible", q + (p["limit"]["reason"] if p["limit"] else ""), re.I) and abs(usd - lim) > 0.005:
            dc.append(f"{name} splits a block sold whole at ${lim:g}")
    budget = float(req["budget_usd"])
    if abs(total + float(row["unallocated_budget_usd"]) - budget) > 0.005:
        dc.append("allocations and unallocated budget do not add up to the request budget")
    for sid, usd in by_scope.items():
        cap = scopes.get(sid, {}).get("max_spend_usd")
        if cap is not None and usd > cap + 0.005:
            dc.append(f"{sid} gets ${usd:g}, above its ${cap:g} cap")
    if re.search(r"at most one", q, re.I) and len(alloc) > 1:
        dc.append("more than one block was booked")
    m = re.search(r"shared cap covers (ad_\d+) and (ad_\d+)", q)
    if m:
        caps = [(d, float(v.replace(",", ""))) for d, v in re.findall(r"shared cap published and effective on (\d{4}-\d\d-\d\d) (?:is|was) \$([\d,]+(?:\.\d+)?)", q) if d <= as_of]
        got = sum(float(a["allocation_usd"]) for a in alloc if a["ad_variant_id"] in m.groups())
        if caps and got > max(caps)[1] + 0.005:
            dc.append(f"the pair gets ${got:g}, above the ${max(caps)[1]:g} shared cap")
    m = re.search(r"at least (\d+) confirmed outcomes", q)
    if m:
        dc += [f"{ad} has {p['n']} confirmed outcomes, below {m[1]}" for (ad, _), p in pairs.items() if (p["n"] or 0) < int(m[1])]
    if re.search(r"zero live-mode misroutes", q):
        for (ad, sid), _ in pairs.items():
            for d in db.q("select delivery_id from delivery_report where scope_id=? and ad_id=?", sid, ad):
                r = db.latest("secondary_reports", "metric", "live_mode_misrouting_rate", d["delivery_id"], as_of)
                if not r or r["numerator"] != 0:
                    dc.append(f"{ad} does not have a clean live-mode audit")

    # Decision: money left over while an unblocked candidate still had room, or a better one skipped.
    view = allocate.get("decision", {}).get("candidates", [])
    if mode == "divisible":
        left = float(row["unallocated_budget_usd"])
        ratios = {}
        for c in view:
            if c["not_fundable_because"] or not c["qualifying_outcomes"]:
                continue
            ratios[c["ad_id"], c["scope_id"]] = c["net_value_per_dollar"] if c["net_value_per_dollar"] is not None else c["qualifying_outcomes"] / c["spend_usd"]
            s, p = scopes[c["scope_id"]], db.pair(req, c["scope_id"], c["ad_id"])
            room = [left] + ([s["max_spend_usd"] - by_scope[c["scope_id"]]] if s["max_spend_usd"] is not None else [])
            if p["limit"] and p["limit"]["max_spend_usd"] is not None:
                room.append(p["limit"]["max_spend_usd"] - c["funded_usd"])
            if min(room) > 0.5 and not cons.get("shared_caps"):
                dc.append(f"{c['ad_id']} in {c['scope_id']} could still take ${min(room):g}")
        order = [ratios.get((a["ad_variant_id"], a["scope"]["scope_id"]), 0) for a in alloc]
        if order != sorted(order, reverse=True):
            dc.append("funded ads are not in efficiency order")
        names = [(k, v) for k, v in ratios.items()]
        if any(abs(v - w) < 1e-9 and k[1] == l[1] for i, (k, v) in enumerate(names) for l, w in names[i + 1:]):
            dc.append("two ads in one placement tie on results and nothing in the plan separates them")

    # Reasoning: metric values, comparisons, tests, creative references.
    want = {(d["ad_id"], s) for s, v in scopes.items() if v["eligible"] == 1
            for d in db.q("select distinct d.ad_id from delivery_report d join ads a using(ad_id) where scope_id=? and delivery_date<=? and ad_source='campaign'", s, as_of)}
    have = {(x["ad_variant_id"], x["scope"]["scope_id"]) for x in metrics}
    if want - have:
        rs.append(f"no metrics for {sorted(want - have)}")
    for x in metrics:
        p = db.pair(req, x["scope"]["scope_id"], x["ad_variant_id"])
        sec, pri = x["secondary"], x["primary"]
        if (sec["value"] is None) != (p["rate"] is None) or (p["rate"] is not None and abs(sec["value"] - p["rate"]) > 0.006):
            rs.append(f"{x['ad_variant_id']} secondary value {sec['value']} does not match the records")
        if p["rate"] is not None and sec["meets_limit"] != within(p["rate"], req):
            rs.append(f"{x['ad_variant_id']} limit check is wrong")
        if x["qualifying_outcomes"] != p["n"]:
            rs.append(f"{x['ad_variant_id']} outcome count does not match the records")
        if pri["name"] == "cost_per_outcome" and pri["status"] != "projected" and p["n"] and abs(pri["value"] - p["spend"] / p["n"]) > 0.006:
            rs.append(f"{x['ad_variant_id']} cost per outcome does not match the records")
        if pri["status"] == "projected":  # a forecast: it must name its forecast, and keep the settled figure beside it
            forecast = x.get("projected_net_value_usd") if pri["name"] == "net_value" else x.get("projected_outcomes")
            if "historical_value" not in pri:
                rs.append(f"{x['ad_variant_id']} reports a forecast without the historical value")
            elif pri["name"] == "max_confirmed_outcomes" and pri["historical_value"] != p["n"]:
                rs.append(f"{x['ad_variant_id']} historical outcome count does not match the records")
            if pri["name"] in ("net_value", "max_confirmed_outcomes") and pri["value"] != forecast:
                rs.append(f"{x['ad_variant_id']} projected primary value does not match its forecast field")
        elif any(k.startswith("projected_") for k in x):
            rs.append(f"{x['ad_variant_id']} carries a forecast but its primary status is {pri['status']}, not projected")
    done = {r["comparison_id"] for s in scopes for r in db.q(
        "select distinct comparison_id from ab_tests join delivery_report using(delivery_id) where scope_id=? and reported_on<=?", s, as_of)}
    told = {c["comparison_id"] for c in comps if c["status"] == "analyzed"}
    if done - told:
        rs.append(f"completed comparison {sorted(done - told)} is not analyzed")
    if told - done:
        rs.append(f"analyzed comparison {sorted(told - done)} does not belong to this case")
    proposed = [c for c in comps if c["status"] == "proposed"]
    if re.search(r"A/B test of|recommend a test|propose (a|one) (test|follow-up)|design a (test|comparison)|A/B design|follow-up test", q, re.I) \
            and not re.search(r"only if", q) and not proposed:
        rs.append("the request asks for a test and none is proposed")
    unsettled = False  # is any arm of a completed comparison still waiting on its primary or secondary result?
    for cid in sorted(done):
        for r in db.q("select distinct delivery_id from ab_tests where comparison_id=? and reported_on<=?", cid, as_of):
            o = db.latest("outcome_reports", "event", req["success_event"], r["delivery_id"], as_of)
            s = db.latest("secondary_reports", "metric", req["secondary_metric"], r["delivery_id"], as_of)
            unsettled |= not o or o["count"] is None or not s or s["numerator"] is None
    only_if_not_ready = re.search(r"\brevis\w* the comparison\b[^.?!]*\bif the edit is not ready\b", q, re.I)
    if re.search(r"\bnext test need\w* a different assignment\b", q, re.I):
        if not proposed:
            rs.append("the request asks about the next test and no test is proposed")
        if not ("assignment" in row["rationale"].lower() and re.search(r"\btest", row["rationale"], re.I)):
            rs.append("the request asks whether the next test needs a different assignment and the rationale does not say")
    elif re.search(r"\bnext test\b|\btest next\b|\brevis\w* the comparison\b", q, re.I) and not proposed \
            and (not only_if_not_ready or unsettled or not done):
        rs.append("the request asks about the next test or how to revise the comparison and no test is proposed")
    for c in proposed:
        if len(c["arms"]) < 2 or not c["varied"] or not c["held_fixed"] or not c.get("decision_rule"):
            rs.append("a proposed test is missing arms, variables, or a decision rule")
        if "fits_budget" in c:
            if abs(c["available_for_test_usd"] - float(row["unallocated_budget_usd"])) > 0.005 or c["fits_budget"] != (c["estimated_cost_usd"] <= c["available_for_test_usd"] + 1e-9):
                rs.append("test budget arithmetic is wrong")
        if "fits_deadline" in c and c["fits_deadline"] != (c["result_date"] <= c["result_deadline"]):
            rs.append("test timing arithmetic is wrong")
    m = re.search(r"at least \$(\d+) of media per arm(?: plus a one-time \$(\d+) setup fee)?", q)
    if m:
        cost = 2 * int(m[1]) + int(m[2] or 0)
        if not any(abs(c.get("estimated_cost_usd", -1) - cost) < 0.005 for c in proposed):
            rs.append(f"the stated test prices come to ${cost}, which the plan does not report")
    for r in recs:
        if r.get("ad_variant_id") and not db.q("select 1 from ads where ad_id=?", r["ad_variant_id"]):
            rs.append(f"recommendation names unknown ad {r['ad_variant_id']}")
        # Frames are stamped MM:SS.s, so only that form is a video timestamp. A looser pattern also catches
        # clock times shown on screen ("11:10-11:15" pickup slots, "10:01 AM" in a chat bubble).
        times = [seconds(t) for t in re.findall(r"\b\d{2}:\d{2}\.\d\b", r.get("reference", ""))]
        shown = next((s["creatives_shown"] for s in trace["steps"] if s["step"] == "retrieve"), [])
        win = next((x["window_ms"] for x in shown if x["ad_id"] == r.get("ad_variant_id") and x["window_ms"]), None)
        if win and any(not win[0] / 1000 - 0.6 <= t <= win[1] / 1000 + 0.6 for t in times):
            rs.append(f"{r['ad_variant_id']} timestamp {r['reference']} is outside the footage that played")
    rat = row["rationale"].strip()
    if re.search(r"[{}]|</?[a-zA-Z][^>]*>", rat) or rat.count("(") != rat.count(")") or not re.search(r"[.!?][\"'”’)]?$", rat):
        rs.append("rationale has stray characters or an incomplete ending")
    open_issues = trace.get("open_issues", [])
    verdict = "FAIL" if ev or dc or rs else "REVIEW" if open_issues else "PASS"
    funded = ", ".join(f"{a['ad_variant_id']}/{a['scope']['scope_id']} ${a['allocation_usd']:g}" for a in alloc) or "nothing"
    return {"verdict": verdict, "Evidence": ev, "Reasoning": rs, "Decision": dc, "Open": open_issues, "funded": funded,
            "steps": " > ".join(s["step"] for s in trace["steps"]), "mode": mode,
            "clear": "; ".join(f"{c['ad_id']} {c['verdict'].replace('_', ' ')}" for c in cons.get("clearances", []))}


def usage_report(traces: list[dict]) -> str:
    per, kinds = defaultdict(Counter), Counter()
    for t in traces:
        for u in t["usage"]:
            kinds[u["call"]] += 1
            per[u["model"]].update({"calls": 1, **{k: u[k] for k in ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")}})
    n, lines, tot_tok, tot_cost = len(traces), [], 0, 0.0
    for model, c in per.items():
        if model not in PRICES:
            raise SystemExit(f"The traces contain calls to {model!r}, which has no price here. Priced: {', '.join(sorted(PRICES))}. "
                             "Add the model to PRICES in code/evaluation/main.py to report its cost.")
        i, o, r, w = PRICES[model]
        usd = (c["input_tokens"] * i + c["output_tokens"] * o + c["cache_read_input_tokens"] * r + c["cache_creation_input_tokens"] * w) / 1e6
        inp = c["input_tokens"] + c["cache_read_input_tokens"] + c["cache_creation_input_tokens"]
        tot_tok, tot_cost = tot_tok + inp + c["output_tokens"], tot_cost + usd
        lines.append(f"| Anthropic | {model} | {c['calls']:,} | {inp:,} | {c['cache_read_input_tokens']:,} | {c['cache_creation_input_tokens']:,} | {c['output_tokens']:,} | ${usd:.2f} |")
    return "\n".join([
        "# Token usage and cost", "", f"Run that produced `output.csv`: {n} requests.", "",
        "| Provider | Model | Calls | Input tokens (all) | of which cache reads | of which cache writes | Output tokens | Estimated cost |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |", *lines, "",
        f"- Total tokens: {tot_tok:,}. Average per request: {tot_tok / n:,.0f}.",
        f"- Estimated total cost: ${tot_cost:.2f}. Average per request: ${tot_cost / n:.4f}.",
        "- Calls by step: " + ", ".join(f"{k} {v}" for k, v in sorted(kinds.items())) + ".",
        "- Output tokens include the model's thinking tokens.",
        "- Prices in USD per million tokens: " + "; ".join(f"{m} input {p[0]}, output {p[1]}, cache read {p[2]}, cache write {p[3]}" for m, p in PRICES.items()) + ".", ""])


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", type=Path, default=ROOT / "output.csv")
    ap.add_argument("--requests", type=Path, default=ROOT / "dataset" / "marketing_requests.csv")
    ap.add_argument("--traces", type=Path, default=HERE / "traces")
    ap.add_argument("--report-dir", type=Path, default=HERE)
    ap.add_argument("--partial", action="store_true", help="allow an output file that covers only some requests (pilot runs)")
    a = ap.parse_args()
    db = Db(ROOT / "dataset")
    reqs = {r["case_id"]: r for r in csv.DictReader(open(a.requests, encoding="utf-8", newline=""))}
    raw = a.output.read_bytes()
    with open(a.output, encoding="utf-8", newline="") as f:
        rd = csv.DictReader(f)
        rows = list(rd)
    file_issues = []
    if rd.fieldnames != HEADER:
        file_issues.append("header does not match the contract")
    if b"\r" in raw:
        file_issues.append("file has CR characters")
    ids = [r["case_id"] for r in rows]
    if len(ids) != len(set(ids)) or not set(ids) <= set(reqs) or (not a.partial and set(ids) != set(reqs)):
        file_issues.append(f"case coverage is wrong: {len(set(ids))} unique of {len(reqs)}")
    results, traces = {}, []
    for row in rows:
        t = json.loads((a.traces / f"{row['case_id']}.json").read_text(encoding="utf-8"))
        traces.append(t)
        results[row["case_id"]] = evaluate(db, reqs[row["case_id"]], row, t)
        if {k: str(v) for k, v in t["output"].items()} != row:
            results[row["case_id"]]["verdict"] = "FAIL"
            results[row["case_id"]]["Evidence"].append("the CSV row differs from the traced output")
    tally = Counter(r["verdict"] for r in results.values())
    out = ["# Evaluation", "", f"{len(rows)} cases: " + ", ".join(f"{v} {k}" for k, v in sorted(tally.items())) + ".",
           "File checks: " + ("; ".join(file_issues) or "header, encoding, and case coverage pass") + ".", "",
           "PASS means every check below passed. REVIEW means the plan is inside its limits but the agent's own verifier left a note open. "
           "FAIL means a check found a problem. Checks are rebuilt from the databases and do not reuse the agent's metric or allocation code.", "",
           "- **Evidence:** citations exist, were published by the cutoff, belong to the case, and cover the deciding reports.",
           "- **Reasoning:** metric values match the records, completed comparisons are analyzed, proposed tests are complete and priced correctly, timestamps fall in the footage that ran.",
           "- **Decision:** eligibility, scope, ad and shared caps, whole blocks, minimum outcomes, secondary limit, placement clearance, budget total, and no better option left unfunded.", "",
           "Limits of these checks: creative clearances are judged by the model from frames, and the evaluator confirms that a judgment was made and followed, not that the picture was read correctly.", "",
           "| Case | Verdict | Funded | Reason | Agent steps |", "| --- | --- | --- | --- | --- |"]
    for cid, r in results.items():
        why = [f"{k}: {x}" for k in ("Evidence", "Reasoning", "Decision", "Open") for x in r.get(k, [])]
        if not why:
            why = ["Evidence, reasoning, and decision checks pass" + (f"; clearance: {r['clear']}" if r["clear"] else "")]
        out.append("| " + " | ".join(str(x).replace("|", "/").replace("\n", " ") for x in (cid, r["verdict"], r["funded"], "; ".join(why), r.get("steps", ""))) + " |")
    a.report_dir.mkdir(parents=True, exist_ok=True)
    (a.report_dir / "evaluation.md").write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")
    (a.report_dir / "usage_report.md").write_text(usage_report(traces), encoding="utf-8", newline="\n")
    print(dict(tally), file_issues or "file ok")
    for cid, r in results.items():
        if r["verdict"] != "PASS":
            print(cid, r["verdict"], [x for k in ("Evidence", "Reasoning", "Decision", "Open") for x in r.get(k, [])][:4])
    return 1 if file_issues else 0


if __name__ == "__main__":
    sys.exit(main())
