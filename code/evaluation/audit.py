"""Deterministic audit of a finished run (no model calls):  python code/evaluation/audit.py

Reads output.csv, the agent traces, and the databases, and writes audit.md next to this file. It asks five things
of every row:

1. Citations: does each cited record exist, belong to the case, sit in an eligible scope, and predate `as_of`?
2. Numbers: does each dollar figure, rate, and count in the rationale, the comparison findings, and the test
   proposals equal a value in the case's records or a value the code computed (tolerance 0.01)?
3. Test proposals: where the request asks for one, is there one, with a cost and a timing, and does the cost fit
   the balance left after the rollout?
4. Creative recommendations: does each one name the creative or record it rests on?
5. Statuses: are they from the published list, and which do the forecast cases carry?

Nothing here imports the agent. Metric values are rebuilt from the databases; the agent's own figures (its output
cells and the allocate step of its trace) are a separate tier, so the report shows which numbers were confirmed
independently and which only against the agent's arithmetic."""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
TOL = 0.01 + 1e-9
ID = re.compile(r"\b(?:ad-limit|ab-test|video-segment|outcome-report|secondary-report|[a-z]+)_\d+\b", re.I)
MONTHS = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}
MONTH = r"(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
DATE_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
DATE_MD = re.compile(MONTH + r"\.? (\d{1,2})(?:st|nd|rd|th)?\b(?:\s?[–-]\s?(\d{1,2})\b)?(?:,? (?:19|20)\d{2}\b)?", re.I)
DATE_MY = re.compile(MONTH + r"\.? ((?:19|20)\d{2})\b", re.I)
DATE_DM = re.compile(r"\b(\d{1,2}) " + MONTH + r"\b", re.I)
TIME = re.compile(r"(?<![\w.])(\d{1,2}):(\d{2})(\.\d+)?(?![\w:])")
UNIT_PHRASE = re.compile(r"per \$?(?:100|1,000|1000)\b|\bA/B\b|\b24/7\b", re.I)
NUM = re.compile(r"(?<![\w.])(\$?)(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?(%?)(?![\d])")
QUOTE = re.compile(r"“[^”]{1,400}”|\"[^\"]{1,400}\"|‘[^’]{2,400}’|(?<![A-Za-z])'[^']{3,400}'(?![A-Za-z])")
EXCLUDED = re.compile(r"not (?:an? )?eligible|ineligible|out of scope|outside|excluded|not (?:approved|fundable|usable|used|counted)|"
                      r"cannot|can't|closed|benchmark|peer|other market|not in scope|no eligible|rejected|ignored|does not count|"
                      r"reference extract|not among|not in this request|not part of|different (?:audience|scope|brand|market)|not an? [\w ]{0,20}scope", re.I)
ASKS = re.compile(
    r"recommend a comparison|recommend an? (?:[\w-]+ )?(?:A/B )?test|propose (?:an?|one) (?:[\w/-]+ ){0,3}(?:test|follow-up|comparison|edit)|"
    r"propose one way|follow-up (?:A/B |creative )?test|how would you test|what to test next|\bnext test\b|design a (?:test|comparison)|"
    r"A/B design|what A/B test|assess a separate test slot|give a (?:controlled |clean )?follow-up|specify any rerun|give a clean comparison|"
    r"what should a follow-up isolate|how to revise the comparison|test this placement later|opening of a later test|controlled next test|"
    r"next edit that can be tested|price the [^.]{0,40}experiment|run a meaningful [^.]{0,30}test|balance can buy the [^.]{0,60}test|"
    r"wants a [^.]{0,40}test that|have a result by that review|does the next test need", re.I)
CONDITIONAL = re.compile(r"only if|if it addresses|if needed|if the edit is not ready", re.I)
PER_ARM = re.compile(r"\$(\d+(?:\.\d+)?)[^.$]{0,40}?(?:per|for each|each) arm", re.I)
FEE = re.compile(r"(?:one-time \$(\d+(?:\.\d+)?) setup|setup is \$(\d+(?:\.\d+)?) once|setup (?:fee|charge) (?:of|is) \$(\d+(?:\.\d+)?))", re.I)
TOTAL = re.compile(r"costs \$(\d+(?:\.\d+)?) total", re.I)
RESULT_DATE = re.compile(r"(?:report|settle|settled|result|readout|review)[^.]{0,80}?" + MONTH + r" \d{1,2}|" + MONTH + r" \d{1,2}[^.]{0,40}(?:result|readout|review)", re.I)


# ---------------------------------------------------------------------------------------------------- data
class Data:
    def __init__(self, folder: Path):
        self.t = {}
        for f in sorted(folder.glob("*.sqlite")):
            con = sqlite3.connect(f"file:{f.as_posix()}?mode=ro", uri=True)
            con.row_factory = sqlite3.Row
            self.t[f.stem] = [dict(r) for r in con.execute(f"select * from {f.stem}")]
            con.close()
        self.by = {}
        for table, key in (("case_scopes", "scope_id"), ("delivery_report", "delivery_id"), ("outcome_reports", "report_id"),
                           ("secondary_reports", "report_id"), ("ad_limits", "limit_id"), ("ads", "ad_id"),
                           ("video_segment_metrics", "segment_report_id")):
            self.by[table] = {r[key]: r for r in self.t[table]}
        self.group = {}
        for table, key in (("case_scopes", "case_id"), ("delivery_report", "scope_id"), ("outcome_reports", "delivery_id"),
                           ("secondary_reports", "delivery_id"), ("ad_limits", "scope_id"), ("ab_tests", "delivery_id"),
                           ("ab_tests", "comparison_id"), ("video_segment_metrics", "delivery_id")):
            g = defaultdict(list)
            for r in self.t[table]:
                g[r[key]].append(r)
            self.group[table, key] = g
        self.briefs = {}
        for p in sorted((folder / "campaign_briefs").glob("*.md")):
            text = p.read_text(encoding="utf-8")
            m = re.search(r"campaign_\d+", text)
            if m:
                self.briefs[m.group(0)] = text

    def rows(self, table, key, value):
        return self.group[table, key].get(value, [])


class Case:
    """Everything the audit knows about one request, rebuilt from the databases."""

    def __init__(self, db: Data, req: dict, trace: dict):
        self.db, self.req, self.trace = db, req, trace
        self.cid, self.as_of, self.q = req["case_id"], req["as_of"], req["question"]
        self.scopes = {s["scope_id"]: s for s in db.rows("case_scopes", "case_id", self.cid)}
        self.named = set(ID.findall(self.q))
        self.named_scopes = {db.by["delivery_report"][n]["scope_id"] for n in self.named if n in db.by["delivery_report"]}
        ds = [d for s in self.scopes for d in db.rows("delivery_report", "scope_id", s)]
        ds += [db.by["delivery_report"][n] for n in sorted(self.named) if n in db.by["delivery_report"] and db.by["delivery_report"][n]["scope_id"] not in self.scopes]
        self.deliveries = [d for d in ds if d["delivery_date"] <= self.as_of]
        self.limits = [l for s in self.scopes for l in db.rows("ad_limits", "scope_id", s) if l["reported_on"] <= self.as_of]
        self.case_ads = {d["ad_id"] for d in ds} | {l["ad_id"] for s in self.scopes for l in db.rows("ad_limits", "scope_id", s)}
        self.arms = defaultdict(list)
        for d in self.deliveries:
            for a in db.rows("ab_tests", "delivery_id", d["delivery_id"]):
                if a["reported_on"] <= self.as_of:
                    self.arms[a["comparison_id"], a["arm_id"]].append(d)
        self.allocate = next((s for s in trace["steps"] if s["step"] == "allocate"), {})

    # ---- citations
    def _scope_class(self, scope_id, named=False):
        s = self.db.by["case_scopes"].get(scope_id)
        if s is None:
            return "missing"
        if s["case_id"] == self.cid:
            return "eligible" if s["eligible"] == 1 else "ineligible"
        if named or scope_id in self.named or scope_id in self.named_scopes:
            return "named_in_request"
        return "peer_unnamed" if s["case_id"] is None else "other_case"

    def cite(self, sid: str) -> dict:
        """exists / belongs (eligible, ineligible, named_in_request, campaign, self, other_case, peer_unnamed) / on time."""
        kind, db = sid.rsplit("_", 1)[0].lower(), self.db
        out = {"id": sid, "exists": True, "belongs": None, "on_time": None, "date": None, "future_effective": False}
        if kind == "case":
            out["belongs"] = "self" if sid == self.cid else "other_case"
        elif kind == "campaign":
            out["belongs"] = "self" if sid == self.req["campaign_id"] else "other_case"
        elif kind == "scope":
            out["belongs"] = self._scope_class(sid)
        elif kind == "ad":
            a = db.by["ads"].get(sid)
            out["belongs"] = "missing" if a is None else "campaign" if (a["campaign_id"] == self.req["campaign_id"] or sid in self.case_ads) \
                else "named_in_request" if sid in self.named else "other_case"
        elif kind == "delivery":
            d = db.by["delivery_report"].get(sid)
            if d is None:
                out["belongs"] = "missing"
            else:
                out["belongs"], out["date"] = self._scope_class(d["scope_id"], sid in self.named), d["delivery_date"]
        elif kind in ("outcome-report", "secondary-report", "video-segment"):
            r = db.by[{"outcome-report": "outcome_reports", "secondary-report": "secondary_reports", "video-segment": "video_segment_metrics"}[kind]].get(sid)
            if r is None:
                out["belongs"] = "missing"
            else:
                d = db.by["delivery_report"][r["delivery_id"]]
                out["belongs"], out["date"] = self._scope_class(d["scope_id"], r["delivery_id"] in self.named), r["reported_on"]
        elif kind == "ad-limit":
            l = db.by["ad_limits"].get(sid)
            if l is None:
                out["belongs"] = "missing"
            else:
                out["belongs"], out["date"] = self._scope_class(l["scope_id"]), l["reported_on"]
                out["future_effective"] = l["effective_on"] > self.as_of
        elif kind == "ab-test":
            rows = db.rows("ab_tests", "comparison_id", sid)
            if not rows:
                out["belongs"] = "missing"
            else:
                order = ["other_case", "peer_unnamed", "named_in_request", "ineligible", "eligible"]
                cls = [self._scope_class(db.by["delivery_report"][r["delivery_id"]]["scope_id"], r["delivery_id"] in self.named) for r in rows]
                out["belongs"], out["date"] = min(cls, key=order.index), max(r["reported_on"] for r in rows)
        elif kind == "arm":
            out["belongs"] = "eligible" if any(a == sid for _, a in self.arms) else "missing"
        else:
            out["belongs"] = "unknown_kind"
        out["exists"] = out["belongs"] not in ("missing", "unknown_kind")
        if out["date"]:
            out["on_time"] = out["date"] <= self.as_of
        return out

    # ---- numbers
    def latest(self, table, delivery_id, key, value):
        rs = [r for r in self.db.rows(table, "delivery_id", delivery_id) if r[key] == value and r["reported_on"] <= self.as_of]
        return max(rs, key=lambda r: r["reported_on"]) if rs else None

    def texts(self):
        """Every piece of record text the plan could quote a number or a date from."""
        db = self.db
        out = [self.q, db.briefs.get(self.req["campaign_id"], "")]
        out += [l["reason"] or "" for l in self.limits]
        out += [" ".join(str(s[k]) for k in ("region", "audience", "age_band", "platform", "channel", "device", "os", "language") if s[k]) for s in self.scopes.values()]
        for d in self.deliveries:
            out += [r["measurement_definition"] or "" for r in db.rows("outcome_reports", "delivery_id", d["delivery_id"]) if r["reported_on"] <= self.as_of]
            out += [" ".join(str(a[k] or "") for k in ("assignment_method", "changed_element", "held_fixed"))
                    for a in db.rows("ab_tests", "delivery_id", d["delivery_id"]) if a["reported_on"] <= self.as_of]
        for a in sorted(self.case_ads | {n for n in self.named if n in db.by["ads"]}):
            ad = db.by["ads"].get(a)
            if ad:
                out.append(" ".join(str(ad[k] or "") for k in ("ad_copy", "cta", "brand", "media_path")))
        return out

    def dates(self):
        out = {self.as_of, self.req["decision_deadline"]}
        for l in self.limits:
            out |= {l["effective_on"], l["reported_on"]}
        for d in self.deliveries:
            out.add(d["delivery_date"])
            for table in ("outcome_reports", "secondary_reports"):
                for r in self.db.rows(table, "delivery_id", d["delivery_id"]):
                    if r["reported_on"] <= self.as_of:
                        out |= {r["reported_on"], r["settles_on"]}
        md = {(int(x[5:7]), int(x[8:10])) for x in out if x}
        for t in self.texts():
            md |= {m for m, _ in find_dates(t)}
        return md

    def value_candidates(self, ad, scope):
        """Signed contribution per outcome: the request column, or a figure stated beside the word contribution."""
        vs = [float(self.req["outcome_value_usd"])] if self.req["outcome_value_usd"] else []
        notes = [l["reason"] or "" for l in self.limits if l["ad_id"] == ad and (scope is None or l["scope_id"] == scope)] + [self.q]
        for t in notes:
            vs += [float(x) for x in re.findall(r"contribution[^.$]{0,60}\$(\d+(?:\.\d+)?)", t, re.I)]
            vs += [float(x) for x in re.findall(r"\$(\d+(?:\.\d+)?)[^.$]{0,30}contribution", t, re.I)]
        return sorted(set(vs))

    def pool(self, row: dict) -> "Pool":
        db, req, P = self.db, self.req, Pool()
        inc = float(req["incentive_cost_usd"] or 0)
        for k, u in (("budget_usd", "usd"), ("outcome_value_usd", "usd"), ("incentive_cost_usd", "usd"), ("secondary_limit_pct", "pct")):
            P.add("record", u, req[k])
        for s in self.scopes.values():
            P.add("record", "usd", s["max_spend_usd"])
        for l in self.limits:
            P.add("record", "usd", l["max_spend_usd"])
            P.add("record", "n", l["remaining_capacity"])
        for t in self.texts():
            for n in find_numbers(t):
                P.add("text", {"money": "usd", "pct": "pct"}.get(n["kind"], "x"), n["value"])
        groups = [(d["delivery_id"], [d]) for d in self.deliveries]
        pairs = defaultdict(list)
        for d in self.deliveries:
            pairs[d["ad_id"], d["scope_id"]].append(d)
        groups += [(f"{a}/{s}", v) for (a, s), v in pairs.items()]
        by_ad = defaultdict(list)
        for d in self.deliveries:
            if self.scopes.get(d["scope_id"], {}).get("eligible") == 1:
                by_ad[d["ad_id"]].append(d)
        groups += [(a, v) for a, v in by_ad.items() if len({d["scope_id"] for d in v}) > 1]
        for (cmp_id, arm), v in self.arms.items():
            groups.append((f"{cmp_id}/{arm}", v))
            for s in {d["scope_id"] for d in v}:
                groups.append((f"{cmp_id}/{arm}/{s}", [d for d in v if d["scope_id"] == s]))
        by_cmp = defaultdict(lambda: defaultdict(list))
        for (cmp_id, arm), v in self.arms.items():
            sets = [v] + [[d] for d in v] + [[d for d in v if d["scope_id"] == s] for s in {d["scope_id"] for d in v}]
            for ds in sets:
                n, s = self._count(ds, req["success_event"]), sum(d["spend_usd"] for d in ds)
                if n:
                    by_cmp[cmp_id][arm].append((n, s))
        for arms in by_cmp.values():
            for a in arms:
                for b in arms:
                    if a == b:
                        continue
                    for na, sa in arms[a]:
                        for nb, sb in arms[b]:
                            ca, cb = round(sa / na, 2), round(sb / nb, 2)
                            P.add("formula", "n", nb - na)
                            P.add("formula", "usd", cb - ca)
                            for v in (100 * (nb / na - 1), 100 * (cb / ca - 1) if ca else None, 100 * (sb / nb / (sa / na) - 1) if sa else None):
                                if v is not None:
                                    P.add("formula", "x", v)
                                    P.add("formula", "x", round(v, 1))
                                    P.add("formula", "x", round(v))
        funded = [(a["ad_variant_id"], a["scope"]["scope_id"]) for a in json.loads(row["allocations_json"])]
        if len(funded) > 1:
            groups.append(("funded", [d for k in funded for d in pairs.get(k, [])]))
        for label, ds in groups:
            self._group(P, label, ds, inc, single=len(ds) == 1)
        for (ad, scope), ds in pairs.items():  # projections for whole blocks and full-budget bookings
            s, n = sum(d["spend_usd"] for d in ds), self._count(ds, req["success_event"])
            if not n or not s:
                continue
            prices = {l["max_spend_usd"] for l in self.limits if l["ad_id"] == ad and l["scope_id"] == scope and l["max_spend_usd"]} | {float(req["budget_usd"])}
            for p in prices:
                proj = math.floor(p * n / s + 1e-9)
                P.add("formula", "n", proj)
                P.add("formula", "x", p * n / s)
                if proj:
                    P.add("formula", "usd", p / proj)
                for v in self.value_candidates(ad, scope):
                    P.add("formula", "usd", proj * (v - inc) - p)
                    P.add("formula", "usd", proj * (v - inc))
                    if p:
                        P.add("formula", "usd", (proj * (v - inc) - p) / p)
        per_arm = [float(x) for t in [self.q] + [l["reason"] or "" for l in self.limits] for x in PER_ARM.findall(t)]
        fees = [float(next(y for y in x if y)) for t in [self.q] + [l["reason"] or "" for l in self.limits] for x in FEE.findall(t)] or [0.0]
        left = float(row["unallocated_budget_usd"])
        for a in per_arm:
            for f in fees + [0.0]:
                P.add("formula", "usd", 2 * a + f)
                P.add("formula", "usd", abs(2 * a + f - left))
        for t in [self.q] + [l["reason"] or "" for l in self.limits]:
            for x in TOTAL.findall(t):
                P.add("formula", "usd", abs(float(x) - left))
        for d in self.deliveries:
            segs = [s for s in db.rows("video_segment_metrics", "delivery_id", d["delivery_id"]) if s["reported_on"] <= self.as_of]
            first = min((s["playbacks_at_start"] for s in segs if s["playbacks_at_start"]), default=None)
            for s in segs:
                a, b, c = s["playbacks_at_start"], s["playbacks_at_end"], s["cta_clicks"]
                for v in (s["segment_start_ms"] / 1000, s["segment_end_ms"] / 1000, (s["segment_end_ms"] - s["segment_start_ms"]) / 1000):
                    P.add("record", "x", v)
                for v in (a, b, c):
                    P.add("record", "raw", v)
                if a and b is not None:
                    for v in (100 * b / a, 100 * (a - b) / a, a - b):
                        P.add("formula", "x", v)
                for base in (a, b, first):
                    if base and c is not None:
                        P.add("formula", "x", 100 * c / base)
                    if base and first:
                        P.add("formula", "x", 100 * base / first)
        for k in ("allocations_json", "decision_metrics_json", "comparisons_json"):
            for u, v in leaves(json.loads(row[k])):
                P.add("cell", u, v)
        P.add("cell", "usd", row["unallocated_budget_usd"])
        for u, v in leaves({k: self.allocate.get(k) for k in ("decision", "tests", "constraints_used")}):
            P.add("trace", u, v)
        read = next((s.get("output") or {} for s in self.trace["steps"] if s["step"] == "read"), {})
        for n in find_numbers(json.dumps([read.get("creative_notes"), read.get("clearances")], ensure_ascii=False)):
            P.add("image", "x", n["value"])
        return P

    def _count(self, ds, event):
        rs = [self.latest("outcome_reports", d["delivery_id"], "event", event) for d in ds]
        return sum(r["count"] for r in rs) if rs and all(r and r["count"] is not None for r in rs) else None

    def _group(self, P, label, ds, inc, single):
        db, req = self.db, self.req
        s = sum(d["spend_usd"] for d in ds)
        imp, clk = sum(d["impressions"] or 0 for d in ds), sum(d["clicks"] or 0 for d in ds)
        P.add("record" if single else "formula", "usd", s)
        for k in ("impressions", "clicks", "interactions", "video_starts"):
            tot = sum(d[k] or 0 for d in ds)
            P.add("record" if single else "formula", "raw", tot)
            if imp and k != "impressions":
                P.add("formula", "x", 100 * tot / imp)
        if clk:
            P.add("formula", "x", s / clk)
        if imp:
            P.add("formula", "x", 1000 * s / imp)
        events = {r["event"] for d in ds for r in db.rows("outcome_reports", "delivery_id", d["delivery_id"]) if r["reported_on"] <= self.as_of}
        counts = {}
        for e in sorted(events):
            c = self._count(ds, e)
            if c is None:
                continue
            counts[e] = c
            P.add("record" if single else "formula", "n", c)
            if c:
                P.add("formula", "usd", s / c)
                if s:
                    P.add("formula", "x", 100 * c / s)
                    P.add("formula", "x", c / s)
            if clk:
                P.add("formula", "x", 100 * c / clk)
            if imp:
                P.add("formula", "x", 100 * c / imp)
        for a in counts.values():
            for b in counts.values():
                if b and a < b:
                    P.add("formula", "x", 100 * a / b)
        if single:
            for r in db.rows("outcome_reports", "delivery_id", ds[0]["delivery_id"]):
                if r["reported_on"] <= self.as_of:
                    P.add("record", "n", r["count"])  # superseded snapshots can be quoted too
        n = counts.get(req["success_event"])
        if n is not None:
            ads = {d["ad_id"] for d in ds}
            scope = ds[0]["scope_id"] if len({d["scope_id"] for d in ds}) == 1 else None
            for ad in sorted(ads):
                for v in self.value_candidates(ad, scope):
                    P.add("formula", "usd", v - inc)
                    P.add("formula", "usd", n * (v - inc))
                    P.add("formula", "usd", n * (v - inc) - s)
                    if s:
                        P.add("formula", "usd", (n * (v - inc) - s) / s)
        metrics = {r["metric"] for d in ds for r in db.rows("secondary_reports", "delivery_id", d["delivery_id"]) if r["reported_on"] <= self.as_of}
        for m in sorted(metrics):
            rs = [self.latest("secondary_reports", d["delivery_id"], "metric", m) for d in ds]
            if single:
                for r in db.rows("secondary_reports", "delivery_id", ds[0]["delivery_id"]):
                    if r["reported_on"] <= self.as_of and r["metric"] == m:
                        for v in (r["numerator"], r["denominator"], r["window_days"]):
                            P.add("record", "n", v)
                        if r["numerator"] is not None and r["denominator"]:
                            P.add("formula", "pct", 100 * r["numerator"] / r["denominator"])
            if not all(r and r["numerator"] is not None and r["denominator"] for r in rs):
                continue
            num, den = sum(r["numerator"] for r in rs), sum(r["denominator"] for r in rs)
            rate = 100 * num / den
            for v in (num, den, den - num):
                P.add("record" if single else "formula", "n", v)
            P.add("formula", "pct", rate)
            P.add("formula", "pct", 100 - rate)
            P.add("formula", "pct", 100 * (num + 1) / den)
            P.add("formula", "pct", 100 * max(num - 1, 0) / den)
            if m == req["secondary_metric"]:
                P.add("formula", "pct", abs(float(req["secondary_limit_pct"]) - rate))


class Pool:
    """Values a number in the text may equal, in tiers from most to least independent of the agent."""
    TIERS = ("record", "formula", "text", "cell", "trace", "image")
    LABEL = {"record": "a record field", "formula": "recomputed here from the records", "text": "a number in the request, a note, the brief or ad copy",
             "cell": "a code-written output cell", "trace": "the agent's allocate step",
             "image": "the agent's reading of the image or video (read step); no record holds it", "sum": "a sum or difference of two such values",
             "ratio": "a ratio or percent change between two such values", "rounded": "equal only at the precision shown", "none": "nothing"}

    def __init__(self):
        self.v = defaultdict(list)
        self.ops = defaultdict(set)
        self._arr = None

    def add(self, tier, unit, x):
        if x is None or x == "" or isinstance(x, bool):
            return
        x = abs(float(x))
        if math.isnan(x) or math.isinf(x):
            return
        self.v[tier].append(x)
        if unit in ("usd", "n", "pct") and tier != "text":
            self.ops[unit].add(round(x, 4))

    def arrays(self):
        if self._arr is None:
            a = {t: np.array(sorted(set(self.v[t])) or [-1.0]) for t in self.TIERS}
            sums, ratios = [], []
            for unit, vals in self.ops.items():
                x = np.array(sorted(vals))
                if len(x):
                    sums += [np.abs(x[:, None] - x[None, :]).ravel(), (x[:, None] + x[None, :]).ravel()]
                    if unit != "pct":
                        nz = x[x > 0]
                        if len(nz):
                            r = x[:, None] / nz[None, :]
                            ratios += [r.ravel(), (100 * r).ravel(), np.abs(100 * (r - 1)).ravel()]
            a["sum"] = np.unique(np.concatenate(sums)) if sums else np.array([-1.0])
            a["ratio"] = np.unique(np.concatenate(ratios)) if ratios else np.array([-1.0])
            self._arr = a
        return self._arr

    @staticmethod
    def _near(arr, v, tol):
        i = np.searchsorted(arr, v)
        return any(0 <= j < len(arr) and abs(arr[j] - v) <= tol for j in (i - 1, i))

    def _small(self, a, v):
        """A bare small integer that only the image notes contain proves little; let the weaker tiers claim it first."""
        return next((t for t in ("sum", "ratio") if self._near(a[t], v, TOL)), "image")

    def match(self, v: float, decimals: int) -> str:
        a = self.arrays()
        for t in self.TIERS + ("sum", "ratio"):
            if self._near(a[t], v, TOL):
                return t if t != "image" or decimals or v >= 1000 else self._small(a, v)
        half = 0.5 * 10 ** -decimals + 1e-9
        if any(self._near(a[t], v, half) for t in self.TIERS[:5]):
            return "rounded"
        return "none"


def leaves(o, key=""):
    """Numeric leaves of a JSON value with a unit guessed from the key."""
    if isinstance(o, dict):
        if set(o) >= {"value", "unit"} and isinstance(o["value"], (int, float)) and not isinstance(o["value"], bool):
            yield {"USD": "usd", "percent": "pct", "count": "n"}.get(o["unit"], "x"), o["value"]
        for k, v in o.items():
            if not (k == "value" and "unit" in o):
                yield from leaves(v, k)
    elif isinstance(o, list):
        for v in o:
            yield from leaves(v, key)
    elif isinstance(o, (int, float)) and not isinstance(o, bool):
        k = key.lower()
        unit = "pct" if re.search(r"pct|percent|rate|points", k) or k == "limit" else \
            "usd" if re.search(r"usd|cost|net_value|spend|price|budget|room|fee", k) else "n" if isinstance(o, int) else "x"
        yield unit, o


# ---------------------------------------------------------------------------------------------------- text
def mask(text, spans):
    for a, b in spans:
        text = text[:a] + " " * (b - a) + text[b:]
    return text


def find_dates(text):
    out = []
    for m in DATE_ISO.finditer(text):
        out.append(((int(m[2]), int(m[3])), m.span()))
    for m in DATE_MD.finditer(text):
        mon = MONTHS[m[1][:3].lower()]
        out.append(((mon, int(m[2])), m.span()))
        if m[3]:
            out.append(((mon, int(m[3])), m.span()))
    for m in DATE_DM.finditer(text):
        out.append(((MONTHS[m[2][:3].lower()], int(m[1])), m.span()))
    return out


def month_years(text):
    return [m.span() for m in DATE_MY.finditer(text)]


def find_numbers(text):
    """Dollar figures, rates, and counts in a piece of prose. IDs, dates, clock times, and unit phrases are not numbers."""
    quotes = [m.span() for m in QUOTE.finditer(text)]
    t = mask(text, [m.span() for m in ID.finditer(text)])
    t = mask(t, [span for _, span in find_dates(t)])
    t = mask(t, month_years(t))
    t = mask(t, [m.span() for m in TIME.finditer(t)])
    t = mask(t, [m.span() for m in UNIT_PHRASE.finditer(t)])
    out = []
    for m in NUM.finditer(t):
        if re.match(r"(?:st|nd|rd|th)\b", t[m.end():]):
            continue
        tail = t[m.end():m.end() + 20].lower()
        kind = "money" if m[1] else "pct" if m[4] or re.match(r" ?(?:percent|percentage|points?\b|pp\b)", tail) else "count"
        a = max(0, m.start() - 70)
        out.append({"raw": m[0], "value": float(m[2].replace(",", "") + (m[3] or "")), "decimals": len(m[3]) - 1 if m[3] else 0, "kind": kind,
                    "quoted": any(x <= m.start() < y for x, y in quotes), "context": re.sub(r"\s+", " ", text[a:m.end() + 50]).strip()})
    return out


def find_times(text):
    quotes = [m.span() for m in QUOTE.finditer(text)]
    return [{"raw": m[0], "seconds": 60 * int(m[1]) + int(m[2]) + float(m[3] or 0), "label": bool(m[3]),
             "quoted": any(x <= m.start() < y for x, y in quotes)} for m in TIME.finditer(text)]


_LENGTH = {}


def video_seconds(path: Path):
    """Length of a video file, read locally. None when the file or OpenCV is missing."""
    if path not in _LENGTH:
        try:
            import cv2
            v = cv2.VideoCapture(str(path))
            n, fps = v.get(cv2.CAP_PROP_FRAME_COUNT), v.get(cv2.CAP_PROP_FPS)
            v.release()
            _LENGTH[path] = n / fps if n and fps else None
        except Exception:
            _LENGTH[path] = None
    return _LENGTH[path]


def norm(s):
    return re.sub(r"[^a-z0-9]+", " ", s.lower().replace("’", "'")).strip()


# ---------------------------------------------------------------------------------------------------- checks
def audit_case(case: Case, row: dict) -> dict:
    db, req, cid = case.db, case.req, case.cid
    alloc, metrics, recs, comps, refs = (json.loads(row[k]) for k in ("allocations_json", "decision_metrics_json", "creative_recommendations_json", "comparisons_json", "evidence_refs_json"))
    res = {"citations": [], "numbers": [], "dates": [], "times": [], "tests": {}, "recs": [], "status": []}

    # 1. citations: the evidence list, the IDs in structured fields, and the IDs written into prose
    def add(group, sid, text, whole=None):
        c = case.cite(sid)
        c |= {"group": group, "explained": bool(EXCLUDED.search(whole or text or "")), "text": re.sub(r"\s+", " ", text or "")[:220]}
        res["citations"].append(c)

    for r in refs:
        add("evidence list", r["source_id"], r.get("detail", ""))
    for a in alloc:
        add("structured field", a["ad_variant_id"], "")
        add("structured field", a["scope"]["scope_id"], "")
    for m in metrics:
        add("structured field", m["ad_variant_id"], "")
        add("structured field", m["scope"]["scope_id"], "metric row")
    for c in comps:
        if c.get("comparison_id"):
            add("structured field", c["comparison_id"], "")
    for r in recs:
        for k in ("ad_variant_id", "source_id"):
            if r.get(k):
                add("structured field", r[k], "")
    prose = [("rationale", row["rationale"])]
    prose += [("finding", " ".join([c.get("finding", "")] + c["varied"] + c["held_fixed"])) for c in comps if c["status"] == "analyzed"]
    prose += [("test proposal", " ".join([c.get("decision_rule", "")] + c["arms"] + c["varied"] + c["held_fixed"])) for c in comps if c["status"] == "proposed"]
    extra = [("creative recommendation", " ".join(str(r.get(k) or "") for k in ("element", "proposed_change", "reference", "reason"))) for r in recs]
    extra += [("evidence note", r.get("detail", "")) for r in refs]
    for group, text in prose + extra:
        for sent in re.split(r"(?<=[.!?])\s+", text):
            for sid in sorted(set(x.lower() for x in ID.findall(sent))):
                add(f"prose: {group}", sid, sent, text if group in ("evidence note", "creative recommendation") else None)

    # 2. numbers, dates, and timestamps in the prose
    P, dates = case.pool(row), case.dates()
    for c in comps + (case.allocate.get("tests") or []):
        for k in ("start_date", "result_date", "result_deadline"):
            if c.get(k):
                dates.add((int(c[k][5:7]), int(c[k][8:10])))
    segs = [(s["segment_start_ms"] / 1000, s["segment_end_ms"] / 1000) for d in case.deliveries
            for s in db.rows("video_segment_metrics", "delivery_id", d["delivery_id"]) if s["reported_on"] <= case.as_of]
    shown = next((s.get("creatives_shown", []) for s in case.trace["steps"] if s["step"] == "retrieve"), [])
    wins = [(w["window_ms"][0] / 1000, w["window_ms"][1] / 1000) for w in shown if w.get("window_ms")]
    paths = [(db.by["ads"].get(a) or {}).get("media_path") or "" for a in sorted(case.case_ads)]
    lengths = [video_seconds(ROOT / "dataset" / p.strip()) for p in paths if p.strip().endswith(".mp4")]
    longest = max((x for x in lengths if x), default=None)
    corpus = [norm(t) for t in case.texts()]
    read = next((s.get("output") or {} for s in case.trace["steps"] if s["step"] == "read"), {})
    seen = norm(json.dumps([read.get("creative_notes"), read.get("clearances")], ensure_ascii=False))
    for group, text in prose + extra:
        requested = (group, text) in prose
        for n in find_numbers(text):
            tier = P.match(n["value"], n["decimals"])
            if n["quoted"] and tier in ("sum", "ratio", "rounded", "none"):
                tier = "quoted"
            shifted = round(n["value"] * 1.07 + (0.37 if n["decimals"] else 3), n["decimals"])
            res["numbers"].append({"group": group, "requested": requested, "tier": tier, "control": P.match(shifted, n["decimals"]), **n})
        for (mo, da), span in find_dates(text):
            res["dates"].append({"group": group, "requested": requested, "ok": (mo, da) in dates, "raw": text[span[0]:span[1]],
                                 "context": re.sub(r"\s+", " ", text[max(0, span[0] - 60):span[1] + 40])})
        for t in find_times(text):
            where = "quoted" if t["quoted"] else "segment" if any(a - 0.6 <= t["seconds"] <= b + 0.6 for a, b in segs) else \
                "window" if any(a - 0.6 <= t["seconds"] <= b + 0.6 for a, b in wins) else "none" if not lengths else \
                "length unknown" if longest is None else "video" if t["seconds"] <= longest + 0.6 else "beyond video"
            res["times"].append({"group": group, "requested": requested, "where": where, "raw": t["raw"]})

    # 3. test proposals
    notes = [l["reason"] or "" for l in case.limits]
    sents = [s for s in re.split(r"(?<=[.!?])\s+", case.q) if ASKS.search(s)]
    proposed = [c for c in comps if c["status"] == "proposed"]
    per_arm = [float(x) for t in [case.q] + notes for x in PER_ARM.findall(t)]
    fees = [float(next(y for y in x if y)) for t in [case.q] + notes for x in FEE.findall(t)]
    totals = [float(x) for t in notes for x in TOTAL.findall(t)]
    quoted_costs = sorted({2 * a + f for a in per_arm for f in (fees or [0.0])} | set(totals))
    left = float(row["unallocated_budget_usd"])
    T = {"asks": "no" if not sents else "conditional" if all(CONDITIONAL.search(s) or CONDITIONAL.search(case.q) for s in sents) else "yes",
         "ask_sentence": sents[0][:160] if sents else "", "proposed": len(proposed), "prices_given": bool(quoted_costs),
         "date_given": bool(RESULT_DATE.search(case.q)) or any("result date" in n.lower() for n in notes),
         "cost": [c["estimated_cost_usd"] for c in proposed if "estimated_cost_usd" in c],
         "timing": [c for c in proposed if "result_date" in c or "fits_deadline" in c], "problems": []}
    m = re.search(r"test for (ad_\d+) only if the current cohort has a settled count of zero", case.q)
    if m:
        last = [case.latest("outcome_reports", d["delivery_id"], "event", req["success_event"]) for d in case.deliveries if d["ad_id"] == m[1]]
        T["zero_condition"] = any(r and r["count"] == 0 for r in last)
    if re.search(r"\brevis\w* the comparison\b[^.?!]*\bif the edit is not ready\b", case.q, re.I):
        rows = [d for v in case.arms.values() for d in v]
        T["not_ready"] = not rows or any(
            (o := case.latest("outcome_reports", d["delivery_id"], "event", req["success_event"])) is None or o["count"] is None
            or (s := case.latest("secondary_reports", d["delivery_id"], "metric", req["secondary_metric"])) is None or s["numerator"] is None
            for d in rows)
    if re.search(r"\bnext test need\w* a different assignment\b", case.q, re.I):
        T["assignment_answered"] = "assignment" in row["rationale"].lower() and bool(re.search(r"\btest", row["rationale"], re.I))
    for c in proposed:
        if "estimated_cost_usd" not in c:
            continue
        cost, avail = c["estimated_cost_usd"], c.get("available_for_test_usd")
        if avail is None or abs(avail - left) > 0.005:
            T["problems"].append(f"balance for the test is {avail}, but ${left:g} is unallocated")
        if c.get("fits_budget") != (cost <= left + 1e-9):
            T["problems"].append(f"fits_budget is {c.get('fits_budget')} with a ${cost:g} cost and ${left:g} left")
        if quoted_costs and not any(abs(cost - x) < 0.005 for x in quoted_costs):
            T["problems"].append(f"cost ${cost:g} is not what the quoted prices give ({quoted_costs})")
        T["fits"] = cost <= left + 1e-9
        said = " ".join([row["rationale"], c.get("decision_rule", "")] + c["held_fixed"])
        T["cost_in_text"] = any(abs(n["value"] - cost) < 0.005 for n in find_numbers(said) if n["kind"] == "money")
        if "result_date" in c:
            from datetime import date, timedelta
            start = date.fromisoformat(c["start_date"])
            if (start + timedelta(days=c["delivery_days"] + c["review_days"])).isoformat() != c["result_date"]:
                T["problems"].append("result date is not start plus delivery and review days")
            if c.get("fits_deadline") != (c["result_date"] <= c["result_deadline"]):
                T["problems"].append("fits_deadline disagrees with the dates")
            if c.get("sample_available") != (c["needed_per_arm"] <= c["available_per_arm"]):
                T["problems"].append("sample_available disagrees with the counts")
            slot_numbers = {n["value"] for t in notes for n in find_numbers(t)}
            for k in ("needed_per_arm", "available_per_arm"):
                if c[k] not in slot_numbers:
                    T["problems"].append(f"{k} {c[k]} is not in the signed note")
    res["tests"] = T

    # 4. creative recommendations
    cited = {r["source_id"] for r in refs}
    for r in recs:
        ad, src, ref = r.get("ad_variant_id"), r.get("source_id"), (r.get("reference") or "").strip()
        problems = []
        if not src:
            problems.append("no source_id")
        else:
            c = case.cite(src)
            if not c["exists"]:
                problems.append(f"source {src} does not exist")
            elif c["belongs"] in ("other_case", "peer_unnamed"):
                problems.append(f"source {src} is outside the case")
            if c["on_time"] is False:
                problems.append(f"source {src} is dated after the cutoff")
            if src not in cited:
                problems.append(f"source {src} is not in evidence_refs_json")
        if ad:
            c = case.cite(ad)
            if not c["exists"]:
                problems.append(f"ad {ad} does not exist")
            elif c["belongs"] == "other_case":
                problems.append(f"ad {ad} is outside the case")
        if not ref:
            problems.append("no reference to a timestamp, image detail or line of copy")
        quoted = [q[1:-1] for q in (m[0] for m in QUOTE.finditer(ref)) if len(norm(q)) >= 8]
        in_copy = [q for q in quoted if any(norm(q) in t for t in corpus)]
        labels = [t for t in find_times(ref) if t["label"]]
        res["recs"].append({"ad": ad, "src": src, "kind": (src or "").rsplit("_", 1)[0], "problems": problems,
                            "quotes_in_read": sum(1 for q in quoted if q not in in_copy and norm(q) in seen),
                            "hard": [p for p in problems if "evidence_refs_json" not in p], "ad_cited": not ad or ad in cited,
                            "src_cited": bool(src) and src in cited, "src_is_ad": src == ad, "quotes": len(quoted), "quotes_in_records": len(in_copy),
                            "quotes_missing": [q for q in quoted if q not in in_copy], "labels": len(labels),
                            "labels_in_footage": sum(1 for t in labels if any(a - 0.6 <= t["seconds"] <= b + 0.6 for a, b in segs + wins)
                                                     or (longest and t["seconds"] <= longest + 0.6)),
                            "reference": ref[:200]})

    # 5. statuses; a forecast is recomputed from the records as floor(block price x outcomes / spend)
    for m in metrics:
        ad, sid, pri = m["ad_variant_id"], m["scope"]["scope_id"], m["primary"]
        fc = {k: v for k, v in m.items() if k.startswith("projected")}
        check = None
        if fc:
            ds = [d for d in case.deliveries if d["ad_id"] == ad and d["scope_id"] == sid]
            n, s = case._count(ds, req["success_event"]), sum(d["spend_usd"] for d in ds)
            prices = {l["max_spend_usd"] for l in case.limits if l["ad_id"] == ad and l["scope_id"] == sid and l["max_spend_usd"]}
            check = bool(n and s) and any(math.floor(p * n / s + 1e-9) == fc.get("projected_outcomes") for p in prices)
        res["status"].append({"ad": ad, "scope": sid, "primary": pri.get("status"), "secondary": m["secondary"].get("status"),
                              "primary_name": pri.get("name"), "primary_value": pri.get("value"), "forecast": fc, "forecast_recomputed": check,
                              "historical": pri.get("historical_value"), "historical_status": pri.get("historical_status"),
                              "value_is_forecast": bool(fc) and pri.get("value") == (fc.get("projected_net_value_usd") if pri.get("name") == "net_value"
                                                                                     else fc.get("projected_outcomes"))})
    res["comparison_status"] = [c.get("status") for c in comps]
    return res


# ---------------------------------------------------------------------------------------------------- report
def table(head, rows):
    return ["| " + " | ".join(head) + " |", "| " + " | ".join("---" for _ in head) + " |"] + \
           ["| " + " | ".join(str(x).replace("|", "/").replace("\n", " ") for x in r) + " |" for r in rows]


def num_key(cid):
    return int(cid.split("_")[1])


def report(results: dict, guide: str) -> tuple[str, dict]:
    L, S = ["# Deterministic audit of output.csv", "", f"{len(results)} rows audited with no model calls. Written by `code/evaluation/audit.py`.", ""], {}
    order = sorted(results, key=num_key)

    # 1
    L += ["## 1. Citations", "", "A citation passes when the record exists, belongs to the case, and was published on or before `as_of`. "
          "Records in a scope the case lists as not eligible are counted apart, with whether the sentence (or, for a note, the note) that cites them says they are excluded. "
          "A peer record counts as belonging only when the request names its delivery.", ""]
    rows, bad = [], []
    for group in ["evidence list", "structured field"] + sorted({c["group"] for r in results.values() for c in r["citations"] if c["group"].startswith("prose")}):
        cs = [(cid, c) for cid in order for c in results[cid]["citations"] if c["group"] == group]
        k = Counter()
        for cid, c in cs:
            k["total"] += 1
            if not c["exists"]:
                k["missing"] += 1; bad.append((cid, group, c["id"], "does not exist", c["text"]))
            elif c["belongs"] in ("other_case", "peer_unnamed"):
                k["outside"] += 1; bad.append((cid, group, c["id"], "belongs to another case or an unnamed peer scope", c["text"]))
            elif c["on_time"] is False:
                k["late"] += 1; bad.append((cid, group, c["id"], f"dated {c['date']}, after the cutoff", c["text"]))
            elif c["belongs"] == "ineligible":
                k["ineligible, said so" if c["explained"] else "ineligible, not said"] += 1
            elif c["belongs"] == "named_in_request":
                k["named"] += 1
            else:
                k["ok"] += 1
            if c["future_effective"]:
                k["future"] += 1
        rows.append((group, k["total"], k["ok"], k["named"], k["ineligible, said so"], k["ineligible, not said"], k["missing"], k["outside"], k["late"], k["future"]))
        S[f"cite:{group}"] = dict(k)
    L += table(["Where the ID appears", "IDs", "In an eligible scope, the brief or the case itself", "Peer record named in the request", "Ineligible scope, sentence says so",
                "Ineligible scope, sentence does not say so", "Missing", "Outside the case", "After `as_of`", "Limit not yet in effect at `as_of`"], rows)
    L += ["", f"Failures (missing, outside the case, or late): {len(bad)}.", ""]
    if bad:
        L += table(["Case", "Where", "ID", "Problem", "Text"], bad[:200]) + [""]
    S["cite_bad"] = bad
    inel = [(cid, c["group"], c["id"], c["text"]) for cid in order for c in results[cid]["citations"] if c["belongs"] == "ineligible" and not c["explained"]]
    S["inel_unexplained"] = inel
    L += [f"Ineligible-scope records cited with no exclusion wording in the same sentence or note: {len(inel)}. "
          "A structured-field row here is the ID of a completed comparison in which one arm ran partly in a scope that is not eligible.", ""]
    L += table(["Case", "Where", "ID", "Text"], inel[:60]) + [""]
    fut = [(cid, c["group"], c["id"], c["text"]) for cid in order for c in results[cid]["citations"] if c["future_effective"] and c["group"] != "structured field"]
    S["future"] = fut
    L += [f"Limits published by the cutoff but not yet in effect: {len(fut)} citations. First 15:", ""] + table(["Case", "Where", "ID", "Text"], fut[:15]) + [""]

    # 2
    L += ["## 2. Numbers in the prose", "", "Each number is matched within 0.01 against, in this order: a record field; a value recomputed here from the records "
          "(cost per outcome, rates, net value, projections, test cost); a number in the request, a note, the brief or ad copy; a code-written output cell; "
          "the agent's allocate step. Sums, differences, ratios and percent changes of two such values are weaker matches and are counted apart, "
          "because with a few hundred values per case some match by chance.", ""]
    tiers = list(Pool.TIERS) + ["sum", "ratio", "rounded", "quoted", "none"]
    head = ["Text", "Numbers"] + [Pool.LABEL.get(t, "inside quoted creative text, not in the records") for t in tiers]
    rows = []
    groups = ["rationale", "finding", "test proposal", "creative recommendation", "evidence note"]
    for g in groups:
        ns = [n for cid in order for n in results[cid]["numbers"] if n["group"] == g]
        k = Counter(n["tier"] for n in ns)
        rows.append([g + ("" if g in groups[:3] else " (not requested)"), len(ns)] + [k[t] for t in tiers])
        S[f"num:{g}"] = dict(k) | {"total": len(ns)}
    L += table(head, rows) + [""]
    for kind in ("money", "pct", "count"):
        ns = [n for cid in order for n in results[cid]["numbers"] if n["requested"] and n["kind"] == kind]
        k = Counter(n["tier"] for n in ns)
        S[f"kind:{kind}"] = dict(k) | {"total": len(ns)}
    L += table(["Kind (requested text only)", "Numbers"] + tiers, [[kind, S[f"kind:{kind}"]["total"]] + [S[f"kind:{kind}"].get(t, 0) for t in tiers] for kind in ("money", "pct", "count")]) + [""]
    strong = set(Pool.TIERS[:5])
    rows = []
    for kind in ("money", "pct", "count"):
        ns = [n for cid in order for n in results[cid]["numbers"] if n["requested"] and n["kind"] == kind]
        real, ctl = sum(n["tier"] in strong for n in ns), sum(n["control"] in strong for n in ns)
        weak = sum(n["control"] in ("sum", "ratio", "rounded", "image") for n in ns)
        rows.append((kind, len(ns), f"{real} ({100 * real / max(len(ns), 1):.1f}%)", f"{ctl} ({100 * ctl / max(len(ns), 1):.1f}%)",
                     f"{weak} ({100 * weak / max(len(ns), 1):.1f}%)", len(ns) - ctl - weak))
    S["control"] = rows
    L += ["Control. Each number was also shifted (multiplied by 1.07, plus 0.37 for decimals or 3 for whole numbers) and matched again. "
          "A shifted number that still matches a record, formula, text, cell or trace value is a chance match, so this measures how often a wrong figure would pass.", ""]
    L += table(["Kind (requested text only)", "Numbers", "Real number matches a record, formula, text, cell or trace value", "Shifted number matches one",
                "Shifted number matches only a sum, ratio, rounding or image note", "Shifted number matches nothing"], rows) + [""]
    for tier, title in (("none", "Numbers that match nothing"), ("rounded", "Numbers that match only at the precision shown"),
                        ("quoted", "Numbers inside quoted creative text that no record contains"), ("ratio", "Numbers explained only as a ratio or percent change"),
                        ("sum", "Numbers explained only as a sum or difference"),
                        ("image", "Numbers found only in the agent's reading of the image or video")):
        for requested in (True, False):
            ns = [(cid, n["group"], n["raw"], n["context"]) for cid in order for n in results[cid]["numbers"] if n["tier"] == tier and n["requested"] == requested]
            S[f"list:{tier}:{requested}"] = ns
            cap = None if tier == "none" else 60
            L += [f"### {title}: {len(ns)} in {'the rationale, findings and test proposals' if requested else 'creative recommendations and evidence notes'}"
                  + ("" if cap is None or len(ns) <= cap else f" (first {cap})"), ""]
            if ns:
                L += table(["Case", "Text", "Number", "Context"], ns[:cap]) + [""]
    ds = [(cid, d) for cid in order for d in results[cid]["dates"]]
    badd = [(cid, d["group"], d["raw"], d["context"]) for cid, d in ds if not d["ok"]]
    S["dates"] = (len(ds), badd)
    L += [f"### Dates: {len(ds)} written, {len(badd)} not found among the case's record dates, request, notes or computed test dates", ""]
    if badd:
        L += table(["Case", "Text", "Date", "Context"], badd[:80]) + [""]
    ts = [(cid, t) for cid in order for t in results[cid]["times"]]
    k = Counter(t["where"] for _, t in ts)
    S["times"] = dict(k)
    L += [f"### Clock-style times: {len(ts)} written. Inside a reported video segment: {k['segment']}. Inside the window that played: {k['window']}. "
          f"No segment report, but inside the length of a video in the case (read from the file): {k['video']}. Past the end of every video in the case: {k['beyond video']}. "
          f"Video length unreadable: {k['length unknown']}. Inside quoted on-screen text: {k['quoted']}. In a case with no video: {k['none']}.", ""]
    other = [(cid, t["group"], t["raw"]) for cid, t in ts if t["where"] in ("none", "beyond video", "length unknown")]
    S["times_other"] = other
    if other:
        L += table(["Case", "Text", "Time"], other[:60]) + [""]

    # 3
    L += ["## 3. Test proposals", "", "A request counts as asking for a test when it contains one of the phrasings in `ASKS` in this file; "
          "it is conditional when the sentence says the test depends on something (\"only if\", \"if it addresses the question\", \"if needed\").", ""]
    T = {cid: results[cid]["tests"] for cid in order}
    rows = []
    for asks in ("yes", "conditional", "no"):
        cs = [t for t in T.values() if t["asks"] == asks]
        rows.append((asks, len(cs), sum(1 for t in cs if t["proposed"]), sum(1 for t in cs if t["cost"]), sum(1 for t in cs if t["timing"]),
                     sum(1 for t in cs if t["prices_given"]), sum(1 for t in cs if t["prices_given"] and t["cost"]),
                     sum(1 for t in cs if t["date_given"]), sum(1 for t in cs if t["date_given"] and t["timing"])))
    L += table(["Request asks for a test", "Cases", "With a proposal", "Proposal states a cost", "Proposal states a timing", "Request or signed note gives test prices",
                "…and the proposal states a cost", "Request or note gives a result date", "…and the proposal states a timing"], rows) + [""]
    S["tests_table"] = rows
    zero = [(c, t) for c, t in T.items() if "zero_condition" in t]
    S["zero"] = Counter((t["zero_condition"], bool(t["proposed"])) for _, t in zero)
    L += [f"One condition can be settled from the records: \"Recommend a follow-up creative test for <ad> only if the current cohort has a settled count of zero\" "
          f"({len(zero)} cases). A settled zero exists by the cutoff and a test is proposed: {S['zero'][True, True]}. A settled zero exists and no test is proposed: {S['zero'][True, False]}. "
          f"No settled zero and no test: {S['zero'][False, False]}. No settled zero but a test is proposed: {S['zero'][False, True]}.", ""]
    odd = [(c, f"settled zero by the cutoff: {t['zero_condition']}; proposals: {t['proposed']}") for c, t in zero if t["zero_condition"] != bool(t["proposed"])]
    S["zero_odd"] = odd
    if odd:
        L += table(["Case", "Detail"], odd) + [""]
    nr = [(c, t) for c, t in T.items() if "not_ready" in t]
    S["not_ready"] = [(c, t["not_ready"], bool(t["proposed"])) for c, t in nr]
    L += [f"A second condition the records settle: \"Say how to revise the comparison or what to wait for if the edit is not ready\" ({len(nr)} cases). "
          "The edit is not ready when an arm of the completed comparison still has a pending primary or secondary result at the cutoff.", ""]
    L += table(["Case", "Edit not ready at the cutoff", "Test proposed"], [(c, a, b) for c, a, b in S["not_ready"]]) + [""]
    aa = [(c, t["assignment_answered"], bool(t["proposed"])) for c, t in T.items() if "assignment_answered" in t]
    S["assignment"] = aa
    L += [f"\"Does the next test need a different assignment?\" ({len(aa)} cases). The check is on wording only: the rationale must mention both the assignment and a test.", ""]
    L += table(["Case", "Rationale mentions the assignment and a test", "Test proposed"], aa) + [""]
    lists = {
        "asks, no proposal": [(c, t["ask_sentence"]) for c, t in T.items() if t["asks"] == "yes" and not t["proposed"]],
        "conditional ask, no proposal": [(c, t["ask_sentence"]) for c, t in T.items() if t["asks"] == "conditional" and not t["proposed"]],
        "prices given, proposal has no cost": [(c, t["ask_sentence"]) for c, t in T.items() if t["prices_given"] and t["proposed"] and not t["cost"]],
        "prices given, no proposal at all": [(c, t["ask_sentence"]) for c, t in T.items() if t["prices_given"] and not t["proposed"]],
        "result date given, proposal has a cost but no timing": [(c, t["ask_sentence"]) for c, t in T.items() if t["date_given"] and t["cost"] and not t["timing"]],
        "cost stated, test does not fit the balance": [(c, f"cost {t['cost']}, cost named in the prose: {t.get('cost_in_text')}") for c, t in T.items() if t["cost"] and t.get("fits") is False],
        "cost stated, cost figure absent from rationale and decision rule": [(c, f"cost {t['cost']}") for c, t in T.items() if t["cost"] and not t.get("cost_in_text")],
        "arithmetic problems": [(c, "; ".join(t["problems"])) for c, t in T.items() if t["problems"]],
    }
    S["tests_lists"] = lists
    S["tests_fit"] = Counter(t.get("fits") for t in T.values() if t["cost"])
    L += [f"Of the {sum(1 for t in T.values() if t['cost'])} proposals with a cost, {S['tests_fit'][True]} fit the balance and {S['tests_fit'][False]} do not "
          "(each of those says so through `fits_budget: false`).", ""]
    for name, items in lists.items():
        L += [f"### {name}: {len(items)}", ""]
        if items:
            L += table(["Case", "Detail"], items[:60]) + [""]

    # 4
    L += ["## 4. Creative recommendations", ""]
    R = [(cid, r) for cid in order for r in results[cid]["recs"]]
    k = Counter()
    for _, r in R:
        k["total"] += 1
        k["names an ad"] += bool(r["ad"])
        k["source: " + (r["kind"] or "none")] += 1
        k["has reference"] += bool(r["reference"])
        k["problem"] += bool(r["hard"])
        k["src cited"] += r["src_cited"]
        k["ad cited"] += r["ad_cited"]
        k["src is ad"] += r["src_is_ad"]
        k["quotes"] += r["quotes"]; k["quotes found"] += r["quotes_in_records"]; k["quotes read"] += r["quotes_in_read"]
        k["labels"] += r["labels"]; k["labels in footage"] += r["labels_in_footage"]
    S["recs"] = dict(k)
    L += [f"{k['total']} recommendations in {len({c for c, _ in R})} cases. {k['names an ad']} name an existing ad and {k['total'] - k['names an ad']} are new ideas with a null ad. "
          f"All carry a `source_id` ({k['source: ad']} an ad, {k['source: video-segment']} a video segment report) and {k['has reference']} carry a `reference`.", "",
          f"Quoted strings of 8 or more characters in `reference`: {k['quotes']}, of which {k['quotes found']} appear word for word in the case's ad copy, notes, brief or request. "
          f"Of the other {k['quotes'] - k['quotes found']}, {k['quotes read']} repeat word for word what the agent's read step noted from the image or video frames; "
          "records cannot confirm on-image text, so those rest on the model's reading of the creative.", "",
          f"Frame timestamps in `reference`: {k['labels']}, of which {k['labels in footage']} fall inside a reported segment, the window that played, "
          "or the length of a video in the case.", "",
          f"The `source_id` is the recommended ad itself in {k['src is ad']} and another record (a peer ad or a segment report) in {k['total'] - k['src is ad']}.", "",
          f"Recommendations whose source is missing, outside the case, dated after the cutoff, or that have no `reference`: {k['problem']}.", "",
          f"Recommendations whose `source_id` is also listed in `evidence_refs_json`, as the field guide asks: {k['src cited']} of {k['total']}. "
          f"Not listed: {k['total'] - k['src cited']}. The ad the recommendation is about is listed in {k['ad cited']} of {k['total']}.", ""]
    hard = [(cid, r["ad"], r["src"], "; ".join(r["hard"])) for cid, r in R if r["hard"]]
    S["rec_hard"] = hard
    if hard:
        L += table(["Case", "Ad", "Source", "Problem"], hard) + [""]
    probs = [(cid, r["ad"], r["src"]) for cid, r in R if not r["src_cited"]]
    S["rec_problems"] = probs
    if probs:
        L += ["Recommendations whose source is not in `evidence_refs_json`:", ""] + table(["Case", "Ad", "Source"], probs) + [""]
    miss = [(cid, r["ad"], q[:120]) for cid, r in R for q in r["quotes_missing"]]
    S["rec_quotes_missing"] = miss
    L += [f"Quoted strings not found in any record text: {len(miss)}. First 15:", ""] + table(["Case", "Ad", "Quoted string"], miss[:15]) + [""]

    # 5
    L += ["## 5. Statuses", "", "Definitions, quoted from `dataset/output_json.md`:", ""]
    L += ["> " + line.strip() for line in guide.splitlines() if re.match(r"- `(confirmed|pending|unavailable|partial_window|projected)` means", line.strip())]
    L += [""] + ["> " + line.strip() for line in guide.splitlines() if re.match(r"For a (completed|proposed) test, set `status`", line.strip())] + [""]
    allowed = {"confirmed", "pending", "unavailable", "partial_window", "projected"}
    st = [(cid, s) for cid in order for s in results[cid]["status"]]
    kp, ks = Counter(s["primary"] for _, s in st), Counter(s["secondary"] for _, s in st)
    kc = Counter(x for cid in order for x in results[cid]["comparison_status"])
    S["status"] = {"primary": dict(kp), "secondary": dict(ks), "comparisons": dict(kc)}
    L += [f"Metric rows: {len(st)}. Primary status: {dict(kp)}. Secondary status: {dict(ks)}. Values outside the published list: "
          f"{sorted((set(kp) | set(ks)) - allowed) or 'none'}. Comparison status: {dict(kc)}.", ""]
    fc = [(cid, s) for cid, s in st if s["forecast"] or s["primary"] == "projected"]
    S["forecast"] = fc
    n_cases = len({c for c, _ in fc})
    k = Counter()
    for _, s in fc:
        k["projected"] += s["primary"] == "projected"
        k["value is forecast"] += s["value_is_forecast"]
        k["historical kept"] += s["historical"] is not None
        k["recomputed"] += bool(s["forecast_recomputed"])
    S["forecast_counts"] = dict(k) | {"rows": len(fc), "cases": n_cases}
    L += [f"Forecast rows: {len(fc)} metric rows in {n_cases} cases carry a forecast. Primary status `projected`: {k['projected']}. "
          f"`primary.value` equals the row's forecast field: {k['value is forecast']}. Historical value kept in `primary.historical_value`: {k['historical kept']}. "
          f"`projected_outcomes` equals floor(block price x settled outcomes / spend) recomputed here from the records: {k['recomputed']}. "
          f"Other statuses on these rows: {dict(Counter(s['primary'] for _, s in fc if s['primary'] != 'projected')) or 'none'}.", ""]
    flip = sorted({cid for cid, s in fc for cid2, s2 in fc if cid == cid2 and s is not s2 and isinstance(s["historical"], (int, float))
                   and isinstance(s2["historical"], (int, float)) and isinstance(s["primary_value"], (int, float)) and isinstance(s2["primary_value"], (int, float))
                   and (s["historical"] - s2["historical"]) * (s["primary_value"] - s2["primary_value"]) < 0}, key=num_key)
    S["forecast_flip"] = flip
    L += [f"In {len(flip)} of the {n_cases} cases the forecast ranks the two ads in the opposite order to the historical value, "
          f"which is why the forecast is the value reported as primary: {', '.join(flip) or 'none'}.", ""]
    L += table(["Case", "Ad", "Primary metric", "Primary value", "Primary status", "Historical value", "Historical status", "Forecast fields"],
               [(cid, s["ad"], s["primary_name"], s["primary_value"], s["primary"], s["historical"], s["historical_status"], json.dumps(s["forecast"])) for cid, s in fc]) + [""]
    return "\n".join(L) + "\n", S


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", type=Path, default=ROOT / "output.csv")
    ap.add_argument("--requests", type=Path, default=ROOT / "dataset" / "marketing_requests.csv")
    ap.add_argument("--traces", type=Path, default=HERE / "traces")
    ap.add_argument("--report-dir", type=Path, default=HERE)
    a = ap.parse_args()
    csv.field_size_limit(10 ** 9)
    db = Data(ROOT / "dataset")
    reqs = {r["case_id"]: r for r in csv.DictReader(open(a.requests, encoding="utf-8", newline=""))}
    rows = list(csv.DictReader(open(a.output, encoding="utf-8", newline="")))
    results = {}
    for row in rows:
        trace = json.loads((a.traces / f"{row['case_id']}.json").read_text(encoding="utf-8"))
        results[row["case_id"]] = audit_case(Case(db, reqs[row["case_id"]], trace), row)
    text, S = report(results, (ROOT / "dataset" / "output_json.md").read_text(encoding="utf-8"))
    a.report_dir.mkdir(parents=True, exist_ok=True)
    (a.report_dir / "audit.md").write_text(text, encoding="utf-8", newline="\n")
    print(f"{len(rows)} rows audited; report written to {a.report_dir / 'audit.md'}")
    for g in ("evidence list", "structured field"):
        print("citations,", g, S[f"cite:{g}"])
    print("citation failures:", len(S["cite_bad"]))
    for g in ("rationale", "finding", "test proposal"):
        print("numbers,", g, S[f"num:{g}"])
    print("numbers matching nothing (requested text):", len(S["list:none:True"]))
    print("control:", S["control"])
    print("zero-count condition:", dict(S["zero"]), S["zero_odd"])
    print("edit-not-ready condition (case, not ready, proposed):", S["not_ready"])
    print("different-assignment question (case, answered in words, proposed):", S["assignment"])
    print("test proposals:", S["tests_table"])
    print("creative recommendations:", S["recs"])
    print("statuses:", S["status"])
    print("forecast rows:", S["forecast_counts"], "ranked differently by history:", len(S["forecast_flip"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
