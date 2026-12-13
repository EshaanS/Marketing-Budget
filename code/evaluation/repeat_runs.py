"""Repeatability check:  python code/evaluation/repeat_runs.py --out-dir pilot/fresh_runs

Picks cases with a fixed seed, runs each one fresh more than once, and compares the allocations with the
submitted CSV and with each other. Every call is billed (about $0.03 per case per run).

Stored responses are not reused: each run gets its own empty response folder in --out-dir, so no call can
return an earlier answer. The agent's own cache (code/.cache), output.csv and evaluation/traces are never
written. The agent code is used as it is; only the folder its responses are stored in is redirected.

Writes run_N/output.csv, run_N/traces/ and run_N/responses/ under --out-dir, and repeat_runs.md next to this
file. Each run is also scored with the evaluator (no model calls), which writes run_N/evaluation.md; the report
lists those verdicts. --compare-only rebuilds the report from run folders that already exist, with no calls."""
from __future__ import annotations

import argparse
import csv
import json
import random
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
COLUMNS = ["case_id", "allocations_json", "unallocated_budget_usd", "decision_metrics_json", "creative_recommendations_json",
           "comparisons_json", "evidence_refs_json", "rationale"]
csv.field_size_limit(10 ** 9)


def num_key(cid: str) -> int:
    return int(cid.split("_")[1])


def plan(row: dict) -> tuple:
    """The decision in a row: who gets how much where, and what is left."""
    allocs = sorted((a["ad_variant_id"], json.dumps(a["scope"], sort_keys=True), round(float(a["allocation_usd"]), 2))
                    for a in json.loads(row["allocations_json"]))
    return tuple(allocs), round(float(row["unallocated_budget_usd"]), 2)


def show(row: dict) -> str:
    allocs, left = plan(row)
    parts = [f"{ad} ${usd:g} in {json.loads(scope).get('scope_id', scope)}" for ad, scope, usd in allocs] or ["nothing funded"]
    return "; ".join(parts) + f"; ${left:g} left"


def read_rows(path: Path) -> dict:
    with open(path, encoding="utf-8", newline="") as f:
        return {r["case_id"]: r for r in csv.DictReader(f)}


def fresh_run(reqs: list, folder: Path, workers: int, budget: dict) -> dict:
    from campaign_agent import agent, llm
    store = folder / "responses"
    if store.exists() and any(store.iterdir()):
        raise SystemExit(f"{store} already holds responses, so this would not be a fresh run. Use a new --out-dir or --compare-only.")
    store.mkdir(parents=True, exist_ok=True)
    (folder / "traces").mkdir(exist_ok=True)
    llm.CACHE = store  # an empty folder: nothing to reuse, and code/.cache is left alone
    stop, lock, done, failed, t0 = threading.Event(), threading.Lock(), {}, {}, time.time()

    def one(req):
        if stop.is_set():
            raise RuntimeError("skipped: spending cap reached")
        return agent.run_case(req)

    with ThreadPoolExecutor(workers) as ex:
        futs = {ex.submit(one, r): r["case_id"] for r in reqs}
        for f in as_completed(futs):
            cid = futs[f]
            try:
                tr = f.result()
            except Exception as e:
                failed[cid] = f"{type(e).__name__}: {e}"
                print(f"{folder.name} {cid} FAILED {failed[cid][:160]}", flush=True)
                continue
            (folder / "traces" / f"{cid}.json").write_text(json.dumps(tr, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
            done[cid] = tr["output"]
            c = sum(llm.cost(u) for u in tr["usage"])
            with lock:
                budget["spent"] += c
                if budget["spent"] > budget["cap"]:
                    stop.set()
            print(f"{folder.name} [{len(done)}/{len(reqs)}] {cid} ${c:.4f} calls={len(tr['usage'])} total=${budget['spent']:.2f}", flush=True)
    with open(folder / "output.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(done[r["case_id"]] for r in reqs if r["case_id"] in done)
    (folder / "run.json").write_text(json.dumps({"seconds": round(time.time() - t0), "failed": failed}, indent=1), encoding="utf-8")
    return failed


def run_stats(traces: Path, ids: list) -> dict:
    from campaign_agent import llm
    calls, cost, reused, retries, open_issues, missing = 0, 0.0, 0, {"read_retry": 0, "write_retry": 0}, 0, []
    for cid in ids:
        p = traces / f"{cid}.json"
        if not p.exists():
            missing.append(cid)
            continue
        tr = json.loads(p.read_text(encoding="utf-8"))
        for u in tr["usage"]:
            calls += 1
            cost += llm.cost(u)
            reused += bool(u.get("from_local_cache"))
            if u["call"] in retries:
                retries[u["call"]] += 1
        open_issues += bool(tr["open_issues"])
    meta = json.loads((traces.parent / "run.json").read_text(encoding="utf-8")) if (traces.parent / "run.json").exists() else {}
    return {"calls": calls, "cost": cost, "reused": reused, **retries, "open_issues": open_issues, "missing": missing,
            "seconds": meta.get("seconds")}


def verdicts(evaluation: Path, ids: list) -> dict:
    """Verdict rows of an evaluator report for the given cases: {case_id: (verdict, allocation, note)}."""
    out = {}
    if evaluation.exists():
        for line in evaluation.read_text(encoding="utf-8").splitlines():
            cells = [c.strip() for c in line.split(" | ")]
            if line.startswith("| case_") and len(cells) >= 4 and cells[0].lstrip("| ") in ids:
                out[cells[0].lstrip("| ")] = (cells[1], cells[2], cells[3])
    return out


def score(folder: Path) -> None:
    """Run the evaluator on a fresh run's own CSV and traces. It reads records and text only; no model calls."""
    if (folder / "output.csv").exists() and not (folder / "evaluation.md").exists():
        subprocess.run([sys.executable, str(HERE / "main.py"), "--partial", "--output", str(folder / "output.csv"),
                        "--traces", str(folder / "traces"), "--report-dir", str(folder)], check=False, stdout=subprocess.DEVNULL)


def constraint_diff(a: Path, b: Path) -> list:
    """Which parts of the reading (the typed constraints the allocator used) differ between two traces."""
    def used(p):
        tr = json.loads(p.read_text(encoding="utf-8"))
        return next(s for s in tr["steps"] if s["step"] == "allocate")["constraints_used"]
    x, y = used(a), used(b)
    return [k for k in sorted(set(x) | set(y)) if json.dumps(x.get(k), sort_keys=True) != json.dumps(y.get(k), sort_keys=True)]


def report(ids: list, seed: int, sources: dict, trace_dirs: dict, stats: dict, scored: dict) -> str:
    names = list(sources)
    pairs = [(a, b) for i, a in enumerate(names) for b in names[i + 1:]]
    have = [c for c in ids if all(c in sources[n] for n in names)]
    out = ["# Repeatability of fresh runs", "",
           f"{len(ids)} cases picked with `random.Random({seed}).sample` from the 500 request IDs in numeric order, each run fresh "
           f"{len(names) - 1} times. No stored response was reused; the submitted CSV is the comparison, not an input.", "",
           "Cases: " + ", ".join(ids) + ".", ""]
    if len(have) < len(ids):
        out += [f"**Incomplete:** {len(ids) - len(have)} cases are missing from at least one run and are left out below: "
                + ", ".join(c for c in ids if c not in have) + ".", ""]
    out += ["## Runs", "", "| Run | Cases | Model calls | Stored responses reused | Read retries | Write retries | Cases with an open issue | Cost | Seconds |",
            "|---|---|---|---|---|---|---|---|---|"]
    for n, s in stats.items():
        out.append(f"| {n} | {len(ids) - len(s['missing'])} | {s['calls']} | {s['reused']} | {s['read_retry']} | {s['write_retry']} | "
                   f"{s['open_issues']} | ${s['cost']:.4f} | {s['seconds'] if s['seconds'] is not None else ''} |")
    fresh = [s for n, s in stats.items() if n != "submitted"]
    out += ["", f"Fresh runs together: ${sum(s['cost'] for s in fresh):.4f} for {sum(s['calls'] for s in fresh)} calls. "
                "The submitted row shows what the same cases cost in the submitted run, read from its traces.", "",
            "## Allocations", "", "An allocation differs when the funded ads, their scopes, any dollar amount or the unallocated amount differ.", "",
            "| Compared | Cases | Same allocation | Different allocation |", "|---|---|---|---|"]
    differing = {}
    for a, b in pairs:
        d = [c for c in have if plan(sources[a][c]) != plan(sources[b][c])]
        differing[(a, b)] = d
        out.append(f"| {a} vs {b} | {len(have)} | {len(have) - len(d)} | {len(d)} |")
    union = sorted({c for d in differing.values() for c in d}, key=num_key)
    out += [""]
    if union:
        out += ["### Cases where an allocation differs", ""]
        for c in union:
            out += [f"**{c}**", ""] + [f"- {n}: {show(sources[n][c])}" for n in names]
            for a, b in pairs:
                if c in differing[(a, b)]:
                    keys = constraint_diff(trace_dirs[a] / f"{c}.json", trace_dirs[b] / f"{c}.json")
                    out.append(f"- Reading differs between {a} and {b} in: {', '.join(keys) if keys else 'nothing the allocator used'}")
            out.append("")
    else:
        out += ["No case differs in any comparison.", ""]
    out += ["## Evaluator verdicts", "",
            "Each fresh run was scored by `evaluation/main.py` on its own CSV and traces. The submitted row is the same cases in "
            "`evaluation/evaluation.md`.", "", "| Run | Cases scored | PASS | REVIEW | FAIL |", "|---|---|---|---|---|"]
    for n, v in scored.items():
        out.append(f"| {n} | {len(v)} | " + " | ".join(str(sum(x[0] == k for x in v.values())) for k in ("PASS", "REVIEW", "FAIL")) + " |")
    out.append("")
    for n, v in scored.items():
        for c in sorted((c for c in v if v[c][0] != "PASS"), key=num_key):
            note = v[c][2].replace("|", "\\|")
            out.append(f"- **{n}, {c}: {v[c][0]}.** Allocation: {v[c][1]}. Note: {note[:400]}")
    if any(x[0] != "PASS" for v in scored.values() for x in v.values()):
        out.append("")
    out += ["## Other columns", "", "Number of the compared cases in which the column is byte-identical.", "",
            "| Column | " + " | ".join(f"{a} vs {b}" for a, b in pairs) + " |", "|---|" + "---|" * len(pairs)]
    for col in COLUMNS[1:]:
        out.append(f"| `{col}` | " + " | ".join(
            f"{sum(sources[a][c][col] == sources[b][c][col] for c in have)} of {len(have)}" for a, b in pairs) + " |")
    out += ["", "The text columns are written by the model, so they are expected to differ between fresh runs. "
                "`decision_metrics_json` is computed by code from the records and changes only with the reading.", ""]
    return "\n".join(out)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, required=True, help="scratch folder for the fresh runs")
    ap.add_argument("--n", type=int, default=30)
    ap.add_argument("--seed", type=int, default=20261212)
    ap.add_argument("--runs", type=int, default=2)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--max-usd", type=float, default=2.5, help="stop starting new cases once this much has been spent")
    ap.add_argument("--submitted", type=Path, default=ROOT / "output.csv")
    ap.add_argument("--submitted-traces", type=Path, default=HERE / "traces")
    ap.add_argument("--submitted-evaluation", type=Path, default=HERE / "evaluation.md")
    ap.add_argument("--report", type=Path, default=HERE / "repeat_runs.md")
    ap.add_argument("--compare-only", action="store_true")
    a = ap.parse_args()
    sys.path.insert(0, str(ROOT / "code"))
    from campaign_agent import data
    reqs = {r["case_id"]: r for r in data.load_requests(data.DATASET / "marketing_requests.csv")}
    ids = sorted(random.Random(a.seed).sample(sorted(reqs, key=num_key), a.n), key=num_key)
    print("cases:", ",".join(ids), flush=True)
    budget = {"spent": 0.0, "cap": a.max_usd}
    folders = {f"run {k}": a.out_dir / f"run_{k}" for k in range(1, a.runs + 1)}
    if not a.compare_only:
        for name, folder in folders.items():
            if budget["spent"] > budget["cap"]:
                print(f"spending cap reached (${budget['spent']:.2f}); {name} not started", flush=True)
                break
            failed = fresh_run([reqs[c] for c in ids], folder, a.workers, budget)
            print(f"{name}: {len(ids) - len(failed)} done, {len(failed)} failed, running total ${budget['spent']:.2f}", flush=True)
    sources = {"submitted": read_rows(a.submitted)} | {n: read_rows(f / "output.csv") for n, f in folders.items() if (f / "output.csv").exists()}
    trace_dirs = {"submitted": a.submitted_traces} | {n: f / "traces" for n, f in folders.items()}
    stats = {n: run_stats(trace_dirs[n], ids) for n in sources}
    for n, f in folders.items():
        if n in sources:
            score(f)
    scored = {"submitted": verdicts(a.submitted_evaluation, ids)} | {n: verdicts(f / "evaluation.md", ids) for n, f in folders.items() if n in sources}
    a.report.write_text(report(ids, a.seed, sources, trace_dirs, stats, scored), encoding="utf-8", newline="\n")
    print("wrote", a.report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
