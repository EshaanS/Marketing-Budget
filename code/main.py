"""Generate output.csv:  python code/main.py

Options: --cases case_36,case_43 (subset), --requests FILE, --out FILE, --traces DIR, --workers N"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from campaign_agent import agent, data, llm  # noqa: E402

COLUMNS = ["case_id", "allocations_json", "unallocated_budget_usd", "decision_metrics_json", "creative_recommendations_json",
           "comparisons_json", "evidence_refs_json", "rationale"]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    llm.require_priced_model()  # stop here, before any call, if CAMPAIGN_MODEL names a model this code cannot price
    p = argparse.ArgumentParser()
    p.add_argument("--requests", type=Path, default=data.DATASET / "marketing_requests.csv")
    p.add_argument("--out", type=Path, default=data.ROOT / "output.csv")
    p.add_argument("--traces", type=Path, default=Path(__file__).resolve().parent / "evaluation" / "traces")
    p.add_argument("--cases", default="")
    p.add_argument("--workers", type=int, default=8)
    a = p.parse_args()
    reqs = data.load_requests(a.requests)
    if a.cases:
        want = set(a.cases.split(","))
        reqs = [r for r in reqs if r["case_id"] in want]
    a.traces.mkdir(parents=True, exist_ok=True)
    t0, done, failed, spend = time.time(), {}, {}, 0.0
    with ThreadPoolExecutor(a.workers) as ex:
        futs = {ex.submit(agent.run_case, r): r["case_id"] for r in reqs}
        for f in as_completed(futs):
            cid = futs[f]
            try:
                tr = f.result()
            except Exception as e:  # keep going; a rerun resumes from the response cache
                failed[cid] = f"{type(e).__name__}: {e}"
                print(f"{cid} FAILED {failed[cid][:200]}", flush=True)
                continue
            (a.traces / f"{cid}.json").write_text(json.dumps(tr, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
            done[cid] = tr["output"]
            c = sum(llm.cost(u) for u in tr["usage"])
            spend += c
            print(f"[{len(done)}/{len(reqs)}] {cid} ${c:.4f} calls={len(tr['usage'])} open_issues={len(tr['open_issues'])}", flush=True)
    print(f"{len(done)} done, {len(failed)} failed, ${spend:.2f}, {time.time() - t0:.0f}s")
    if failed:
        print("output not written: rerun the same command to resume", file=sys.stderr)
        return 1
    with open(a.out, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(done[r["case_id"]] for r in reqs)
    return 0


if __name__ == "__main__":
    sys.exit(main())
