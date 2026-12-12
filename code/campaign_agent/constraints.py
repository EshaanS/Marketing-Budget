"""Accepts a constraint read by the model only when code can trace it to the source text."""
from __future__ import annotations

import datetime as dt
import re

# Case-insensitive: "Ad_123" at the start of a sentence is still an ID, not the number 123.
ID = re.compile(r"\b(?:ad-limit|ab-test|video-segment|[a-z]+(?:-[a-z]+)*)_\d+\b", re.I)


def norm(s: str) -> str:
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"').replace("–", "-").replace("—", "-")
    return re.sub(r"\s+", " ", s).strip().strip('"').lower()


def numbers(text: str) -> set[float]:
    return {float(x.replace(",", "")) for x in re.findall(r"\d[\d,]*(?:\.\d+)?", ID.sub(" ", text))}


def _iso(s):
    try:
        return dt.date.fromisoformat(s)
    except (TypeError, ValueError):
        return None


def sources(req: dict, dossier: dict) -> dict[str, str]:
    """Binding text: the request and the latest in-effect limit note per ad and scope. Superseded and
    future-dated notes are deliberately absent, so a constraint quoted from one is rejected."""
    out = {"request": req["question"]}
    for c in dossier["computed"]:
        if c["limit"]:
            out[c["limit"]["limit_id"]] = c["limit"]["reason"]
    return out


def validate(req: dict, dossier: dict, raw: dict) -> tuple[dict, list[str]]:
    src = {k: norm(v) for k, v in sources(req, dossier).items()}
    pairs = {(c["ad_id"], c["scope_id"]): c for c in dossier["computed"]}
    ads = {a for a, _ in pairs}
    metrics = {r["metric"] for d in dossier["deliveries"] for r in d["secondary_reports"]}
    errs: list[str] = []
    out = {k: ([] if isinstance(v, list) else v) for k, v in raw.items()}

    def traced(x, *fields):
        q = norm(x["quote"])
        if len(q) < 8 or not any(q in t for t in src.values()):
            return "quote is not in the request or in a limit note currently in effect"
        have = numbers(x["quote"])
        bad = [f for f in fields if x[f] and float(x[f]) not in have]
        return f"{', '.join(bad)} not found in the quoted text" if bad else None

    def take(kind, x, why):
        if why:
            errs.append(f"{kind} rejected: {why}: {str(x)[:260]}")
        else:
            out[kind].append(x)

    for x in raw["clearances"]:
        c, why = pairs.get((x["ad_id"], x["scope_id"])), traced(x)
        if not c:
            why = "unknown ad and scope pair"
        elif not why and norm(x["quote"]) not in src["request"]:
            if not c["limit"] or norm(x["quote"]) not in src[c["limit"]["limit_id"]]:
                why = "quote comes from a note that is not the current one for this ad and scope"
        if not why and len(x["evidence"]) < 12:
            why = "no visual or copy evidence given"
        take("clearances", x, why)
    for x in raw["shared_caps"]:
        take("shared_caps", x, traced(x, "cap_usd") or (None if _iso(x["effective_on"]) else "bad date")
             or (None if set(x["ad_ids"]) <= ads else "unknown ad"))
    for x in raw["unit_values"]:
        why = traced(x, "contribution_usd") or (None if _iso(x["effective_on"]) else "bad date")
        if not why and norm(x["quote"]) not in src["request"]:
            if not any(a == x["ad_id"] and c["limit"] and norm(x["quote"]) in src[c["limit"]["limit_id"]] for (a, _), c in pairs.items()):
                why = "quote belongs to a different ad"
        take("unit_values", x, why or (None if x["ad_id"] in ads else "unknown ad"))
    for x in raw["min_outcomes"]:
        take("min_outcomes", x, traced(x, "count"))
    for x in raw["extra_checks"]:
        why = traced(x, "limit_pct") or (None if x["metric"] in metrics else "metric has no reports")
        if x["metric"] == req["secondary_metric"]:
            continue  # already enforced from the request fields
        take("extra_checks", x, why)
    for x in raw["count_bounds"]:
        take("count_bounds", x, (None if x["ad_id"] in ads else "unknown ad") or (None if x["confirmed"] >= 0 <= x["max_additional"] else "negative") or
             (None if float(x["denominator"]) in numbers(req["question"]) else "denominator not in request"))
    for x in raw["fixed_options"]:
        n = numbers(req["question"])
        why = None
        for l in x["legs"]:
            if (l["ad_id"], l["scope_id"]) not in pairs:
                why = "unknown ad and scope pair"
            elif not {float(l["usd"]), float(l["outcomes"]), float(l["secondary_denominator"])} <= n:
                why = "option figures are not in the request"
        take("fixed_options", x, why)
    for x in raw["test_slots"]:
        why = traced(x, "media_per_arm_usd", "setup_fee_usd", "total_cost_usd")
        if not why and any(x[f] and not _iso(x[f]) for f in ("start_date", "result_deadline")):
            why = "bad date"
        take("test_slots", x, why)
    for x in raw["conditional_tests"]:
        take("conditional_tests", x, traced(x) or (None if x["ad_id"] in ads else "unknown ad"))

    # Coverage: every dollar amount in the binding text should be explained by something.
    known = {req["budget_usd"]} | {c["limit"]["max_spend_usd"] for c in pairs.values() if c["limit"]} | {req["outcome_value_usd"], req["incentive_cost_usd"]}
    for k in ("shared_caps", "unit_values", "test_slots"):
        for x in out[k]:
            known |= {v for f, v in x.items() if f.endswith("_usd")}
    for o in out["fixed_options"]:
        known |= {l["usd"] for l in o["legs"]}
    known = {float(k) for k in known if k is not None}
    for name, text in sources(req, dossier).items():
        for amt in re.findall(r"\$(\d[\d,]*(?:\.\d+)?)", text):
            if float(amt.replace(",", "")) not in known:
                errs.append(f"${amt} in {name} is not captured by any constraint; re-read that sentence")
    binding = " ".join(src.values())
    if out["booking_mode"] == "one_full_block" and not re.search(r"block|full|reservation|indivisible", binding):
        errs.append("booking_mode one_full_block has no support in the text"); out["booking_mode"] = "divisible"
    if out["booking_mode"] != "one_full_block" and re.search(r"indivisible booking|no partial|full-budget alternatives", binding):
        errs.append("the text says bookings cannot be split; check booking_mode")
    if out["booking_mode"] == "fixed_options" and not out["fixed_options"]:
        errs.append("booking_mode is fixed_options but no valid option was read")
    return out, errs
