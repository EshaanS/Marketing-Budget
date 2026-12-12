"""Cost, sample and timing arithmetic for proposed tests."""
from __future__ import annotations

import datetime as dt
import math


def assess(slots: list[dict], available: float) -> list[dict]:
    out = []
    for s in slots:
        cost = s["total_cost_usd"] or 2 * s["media_per_arm_usd"] + s["setup_fee_usd"]
        r = {"name": s["name"], "estimated_cost_usd": round(cost, 2), "available_for_test_usd": available,
             "fits_budget": cost <= available + 1e-9, "shortfall_usd": round(max(cost - available, 0), 2)}
        ok = r["fits_budget"]
        if s["needed_per_arm"]:
            r["needed_per_arm"] = s["needed_per_arm"]
            if s["available_per_arm"]:
                r["available_per_arm"], r["sample_available"] = s["available_per_arm"], s["available_per_arm"] >= s["needed_per_arm"]
                ok &= r["sample_available"]
            if s["assigned_per_arm_per_day"] and s["start_date"]:
                days = math.ceil(s["needed_per_arm"] / s["assigned_per_arm_per_day"])
                done = dt.date.fromisoformat(s["start_date"]) + dt.timedelta(days=days + s["review_days"])
                r |= {"start_date": s["start_date"], "delivery_days": days, "review_days": s["review_days"], "result_date": done.isoformat()}
                if s["result_deadline"]:
                    r["result_deadline"], r["fits_deadline"] = s["result_deadline"], done.isoformat() <= s["result_deadline"]
                    ok &= r["fits_deadline"]
        r["feasible"] = bool(ok)
        out.append(r)
    best = max((r for r in out if r["feasible"]), key=lambda r: r.get("needed_per_arm", 0), default=None)
    for r in out:
        r["recommended"] = r is best
    return out
