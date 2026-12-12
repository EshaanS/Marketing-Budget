"""JSON schemas for the two model calls (structured outputs)."""
S, N, I = {"type": "string"}, {"type": "number"}, {"type": "integer"}


def obj(**p):
    return {"type": "object", "properties": p, "required": list(p), "additionalProperties": False}


def arr(x):
    return {"type": "array", "items": x}


def enum(*v):
    return {"type": "string", "enum": list(v)}


READ = obj(
    creative_notes=arr(obj(ad_id=S, detail=S, where=S)),
    clearances=arr(obj(ad_id=S, scope_id=S, quote=S, evidence=S, where=S,
                       verdict=enum("cleared", "cleared_with_approved_change", "not_cleared", "unclear"))),
    shared_caps=arr(obj(ad_ids=arr(S), cap_usd=N, effective_on=S, quote=S)),
    unit_values=arr(obj(ad_id=S, contribution_usd=N, effective_on=S, quote=S)),
    min_outcomes=arr(obj(count=I, quote=S)),
    extra_checks=arr(obj(metric=S, operator=enum("<=", ">="), limit_pct=N, quote=S)),
    count_bounds=arr(obj(ad_id=S, confirmed=I, max_additional=I, denominator=I)),
    booking_mode=enum("divisible", "one_full_block", "fixed_options"),
    fixed_options=arr(obj(name=S, legs=arr(obj(ad_id=S, scope_id=S, usd=N, outcomes=I, secondary_count=I,
                                               secondary_denominator=I)))),
    test_slots=arr(obj(name=S, media_per_arm_usd=N, setup_fee_usd=N, total_cost_usd=N, needed_per_arm=I,
                       available_per_arm=I, assigned_per_arm_per_day=I, start_date=S, review_days=I,
                       result_deadline=S, quote=S)),
    conditional_tests=arr(obj(ad_id=S, condition=enum("settled_zero"), quote=S)),
)

WRITE = obj(
    creative_recommendations=arr(obj(ad_variant_id=S, element=S, proposed_change=S, reference=S, reason=S, source_id=S)),
    comparisons=arr(obj(status=enum("analyzed", "proposed"), comparison_id=S, arms=arr(S), varied=arr(S),
                        held_fixed=arr(S), finding=S, decision_rule=S)),
    evidence_notes=arr(obj(source_id=S, detail=S)),
    rationale=S,
)
