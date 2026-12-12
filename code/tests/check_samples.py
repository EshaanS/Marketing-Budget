"""Allocator regression on the 37 worked samples, no model calls:  python code/tests/check_samples.py"""
import copy
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from campaign_agent import core, data  # noqa: E402

gold = {r["case_id"]: r for r in csv.DictReader(open(data.DATASET / "sample_output.csv", encoding="utf-8", newline=""))}
bad = []
for r in data.load_requests(data.DATASET / "sample_marketing_requests.csv"):
    g = gold[r["case_id"]]
    want = {(a["ad_variant_id"], a["scope"]["scope_id"]): float(a["allocation_usd"]) for a in json.loads(g["allocations_json"])}
    p = core.allocate(r, core.candidates(r), copy.deepcopy(core.EMPTY))
    got = {(a["ad_id"], a["scope_id"]): a["usd"] for a in p["allocations"]}
    if got != want or p["unallocated_usd"] != float(g["unallocated_budget_usd"]):
        bad.append(r["case_id"])
print(f"{37 - len(bad)}/37 sample allocations match exactly", bad)
sys.exit(bool(bad))
