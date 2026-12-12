"""JSON schemas for the two model calls (structured outputs).

The API refuses to compile an output schema above roughly 55 properties, so READ is the compact form the
model fills in and `expand` turns it back into the structure the rest of the code works with."""
S, N, I = {"type": "string"}, {"type": "number"}, {"type": "integer"}


def obj(**p):
    return {"type": "object", "properties": p, "required": list(p), "additionalProperties": False}


def arr(x):
    return {"type": "array", "items": x}


def enum(*v):
    return {"type": "string", "enum": list(v)}


READ = obj(
    creative_notes=arr(S),  # "ad_id | where | what is visible"
    clearances=arr(obj(ad_id=S, scope_id=S, quote=S, evidence=S,
                       verdict=enum("cleared", "cleared_with_approved_change", "not_cleared", "unclear"))),
    shared_caps=arr(obj(ad_ids=arr(S), cap_usd=N, effective_on=S, quote=S)),
    unit_values=arr(obj(ad_id=S, contribution_usd=N, effective_on=S, quote=S)),
    min_outcomes_count=I,
    min_outcomes_quote=S,
    extra_checks=arr(obj(metric=S, operator=enum("<=", ">="), limit_pct=N, quote=S)),
    count_bounds=arr(obj(ad_id=S, confirmed=I, max_additional=I, denominator=I)),
    booking_mode=enum("divisible", "one_full_block", "fixed_options"),
    fixed_options=arr(obj(name=S, ad_id=S, scope_id=S, usd=N, outcomes=I, secondary_count=I, secondary_denominator=I)),
    test_slots=arr(obj(name=S, media_per_arm_usd=N, setup_fee_usd=N, total_cost_usd=N, needed_per_arm=I,
                       available_per_arm=I, assigned_per_arm_per_day=I, start_date=S, review_days=I,
                       result_deadline=S, quote=S)),
    conditional_tests=arr(obj(ad_id=S, quote=S)),
)


def expand(wire: dict) -> dict:
    """Compact READ output -> the working structure: notes split into fields, the minimum as a list,
    option rows grouped into named options with legs."""
    out = {k: v for k, v in wire.items() if k not in ("min_outcomes_count", "min_outcomes_quote")}
    notes = []
    for line in wire["creative_notes"]:
        parts = [p.strip() for p in line.split("|", 2)]
        ad_id, where, detail = parts if len(parts) == 3 else ("", "", line.strip())
        notes.append({"ad_id": ad_id, "detail": detail, "where": where})
    out["creative_notes"] = notes
    out["min_outcomes"] = ([{"count": wire["min_outcomes_count"], "quote": wire["min_outcomes_quote"]}]
                           if wire["min_outcomes_count"] > 0 else [])
    options = {}
    for row in wire["fixed_options"]:
        leg = {k: v for k, v in row.items() if k != "name"}
        options.setdefault(row["name"], {"name": row["name"], "legs": []})["legs"].append(leg)
    out["fixed_options"] = list(options.values())
    out["conditional_tests"] = [dict(t, condition="settled_zero") for t in wire["conditional_tests"]]
    return out


WRITE = obj(
    creative_recommendations=arr(obj(ad_variant_id=S, element=S, proposed_change=S, reference=S, reason=S, source_id=S)),
    comparisons=arr(obj(status=enum("analyzed", "proposed"), comparison_id=S, arms=arr(S), varied=arr(S),
                        held_fixed=arr(S), finding=S, decision_rule=S)),
    evidence_notes=arr(obj(source_id=S, detail=S)),
    rationale=S,
    # A fixed closing field. When free text is the last value in the JSON, the model often leaves stray
    # characters at its end ("}", "</br>"); with a constant after it, the text closes cleanly.
    status=enum("complete"),
)
