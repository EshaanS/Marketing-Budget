"""Blind re-read of on-image quotes:  python code/evaluation/reread_quotes.py --out-dir pilot/reread_opus

Some quoted strings in creative_recommendations_json are held by no record: the agent's read step took them from
an image or a video frame. This script finds them all, sends each creative to a second model (claude-opus-5-5 by
default; the agent uses claude-sonnet-5-5) and asks it only to transcribe the visible text. The second model never
sees the quote. Code then checks whether the quote is in the transcript.

Every call is billed. One call is made per distinct creative and frame set, so a quote that appears in several
cases is read once. For a video, the frames sent are the ones the agent's note places the text at. When a quote is
not found there and the recommendation names another time, a second call sends the frames at that time. Results are saved after every call in --out-dir, so a rerun resumes without paying twice.
Nothing in the agent, its cache, output.csv or the traces is written. Writes reread_quotes.md next to this file.
Verdicts in reread_review.json (optional, written by hand after looking at the saved frames) are merged into the report."""
from __future__ import annotations

import argparse
import base64
import csv
import difflib
import json
import re
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import audit  # noqa: E402  the deterministic audit: record lookup, quote pattern, text normalisation

# USD per million tokens: input, output
PRICES = {"claude-opus-5-5": (4.00, 20.00), "claude-sonnet-5-5": (2.00, 10.00)}
SYSTEM = ("You transcribe the text visible in advertising creatives. For each image supplied, list every piece of visible text exactly "
          "as written, keeping spelling, capitals, punctuation and numbers, one entry per line or text block, from top to bottom. "
          "Do not correct, complete or guess text. If something is too small or blurred to read, write [illegible] for it. "
          "Then describe the scene in one sentence.")
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["images"], "properties": {"images": {"type": "array", "items": {
    "type": "object", "additionalProperties": False, "required": ["label", "text_lines", "scene"],
    "properties": {"label": {"type": "string"}, "text_lines": {"type": "array", "items": {"type": "string"}}, "scene": {"type": "string"}}}}}}
csv.field_size_limit(10 ** 9)


def find_quotes(output: Path, requests: Path, traces: Path) -> list:
    """Quoted strings in recommendation references that no record text holds and that a read-step creative note does."""
    db = audit.Data(ROOT / "dataset")
    reqs = {r["case_id"]: r for r in csv.DictReader(open(requests, encoding="utf-8", newline=""))}
    rows = list(csv.DictReader(open(output, encoding="utf-8", newline="")))
    items = []
    for row in sorted(rows, key=lambda r: audit.num_key(r["case_id"])):
        cid = row["case_id"]
        trace = json.loads((traces / f"{cid}.json").read_text(encoding="utf-8"))
        case = audit.Case(db, reqs[cid], trace)
        corpus = [audit.norm(t) for t in case.texts()]
        read = next((s.get("output") or {} for s in trace["steps"] if s["step"] == "read"), {})
        for s in trace["steps"]:
            if s["step"] == "read_retry":
                read = s.get("output") or read
        notes = read.get("creative_notes") or []
        shown = {x["ad_id"]: x["window_ms"] for s in trace["steps"] if s["step"] == "retrieve" for x in s["creatives_shown"]}
        for i, r in enumerate(json.loads(row["creative_recommendations_json"])):
            ref = (r.get("reference") or "").strip()
            for m in audit.QUOTE.finditer(ref):
                q = m[0][1:-1]
                if len(audit.norm(q)) < 8 or any(audit.norm(q) in t for t in corpus):
                    continue
                hit = [n for n in notes if audit.norm(q) in audit.norm(json.dumps(n, ensure_ascii=False))]
                if not hit:
                    continue
                ad = hit[0]["ad_id"]
                items.append({"case_id": cid, "rec": i, "quote": q, "ad_id": ad, "where": hit[0].get("where"),
                              "media_path": (db.by["ads"].get(ad) or {}).get("media_path"), "window_ms": shown.get(ad), "reference": ref})
    return items


def jpeg(img, side=1568):
    s = min(1, side / max(img.shape[:2]))
    if s < 1:
        img = cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    return cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 90])[1].tobytes()


def stamp(ms):
    return f"{int(ms // 60000):02d}:{ms % 60000 / 1000:04.1f}"


def frame_times(path: Path, where, window) -> list:
    """Up to eight frame times: the ones the agent's note names, otherwise the ones the agent's contact sheet used."""
    cap = cv2.VideoCapture(str(path))
    total = 1000 * cap.get(cv2.CAP_PROP_FRAME_COUNT) / (cap.get(cv2.CAP_PROP_FPS) or 30)
    cap.release()
    named = [60000 * int(m) + 1000 * float(s) for m, s in re.findall(r"(\d{2}):(\d{2}(?:\.\d)?)", where or "")]
    a, b = window or (0, total)
    edge = min(150, (min(b, total) - a) / 10)
    sheet = list(np.linspace(a + edge, min(b, total) - edge, 6)) if window else \
        list(np.concatenate([[edge, 1000, 2500], np.linspace(4000, total - edge, 5)]))
    if len(named) >= 2 and re.search(r"\d\s*(?:-|–|to)\s*\d{2}:", where):
        lo, hi = min(named), max(named)
        times = list(np.linspace(lo, hi, 4)) + [t for t in sheet if lo - 60 <= t <= hi + 60]
    else:
        times = [x for t in named for x in (t - 400, t, t + 400)] or sheet
    return sorted({int(round(min(max(t, 0), total - 60))) for t in times})[:8]


def follow_up_times(path: Path, reference: str, sent: list) -> list:
    """Frame times the recommendation names that were not among the frames already sent."""
    cap = cv2.VideoCapture(str(path))
    total = 1000 * cap.get(cv2.CAP_PROP_FRAME_COUNT) / (cap.get(cv2.CAP_PROP_FPS) or 30)
    cap.release()
    named = [60000 * int(m) + 1000 * float(s) for m, s in re.findall(r"(\d{2}):(\d{2}(?:\.\d)?)", reference or "")]
    times = sorted({int(round(min(max(t + d, 0), total - 60))) for t in named for d in (-400, 0, 400)})
    return [t for t in times if all(abs(t - x) > 100 for x in sent)][:8]


def images_for(group: dict) -> list:
    cards = group["cards"]
    if group["times"] is not None:
        cap, out = cv2.VideoCapture(str(ROOT / "dataset" / cards[0])), []
        for t in group["times"]:
            cap.set(cv2.CAP_PROP_POS_MSEC, float(t))
            ok, f = cap.read()
            if ok:
                out.append((f"frame at {stamp(t)}", jpeg(f, 1280)))
        cap.release()
        return out
    return [(f"card {n}" if len(cards) > 1 else "still image",
             jpeg(cv2.imdecode(np.fromfile(ROOT / "dataset" / c, np.uint8), cv2.IMREAD_COLOR))) for n, c in enumerate(cards, 1)]


def norm(s):
    return re.sub(r"[^a-z0-9]+", " ", s.lower().replace("’", "'")).strip()


def nearest(q: str, texts: list) -> tuple:
    """Best-matching run of words in any transcript: (ratio, words)."""
    qw, best = q.split(), (0.0, "")
    for t in texts:
        w = t.split()
        for n in range(max(1, len(qw) - 2), len(qw) + 3):
            for k in range(0, max(1, len(w) - n + 1)):
                cand = " ".join(w[k:k + n])
                r = difflib.SequenceMatcher(None, q, cand).ratio()
                if r > best[0]:
                    best = (r, cand)
    return best


def judge(quote: str, transcript: list) -> dict:
    q = norm(quote)
    per = [norm(" ".join(im["text_lines"])) for im in transcript]
    joined = " ".join(per)
    ratio, text = nearest(q, per + [joined])
    if any(q in t for t in per):
        kind = "exact"
    elif q in joined:
        kind = "exact across frames"
    elif q.replace(" ", "") in joined.replace(" ", ""):
        kind = "spacing differs"
    elif ratio >= 0.9:
        kind = "near"
    else:
        kind = "not found"
    return {"result": kind, "ratio": round(ratio, 3), "nearest": text,
            "in_images": [i + 1 for i, t in enumerate(per) if q in t]}


def md(s) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ")


def transcript_for(it: dict, results: dict) -> list:
    keys = [it["group"]] + ([it["follow_up"]] if it.get("follow_up") in results else [])
    return [im for k in keys for im in results[k].get("transcript", [])]


def report(items: list, groups: dict, results: dict, model: str, effort: str, review: dict) -> str:
    done = [it for it in items if it["group"] in results and "transcript" in results[it["group"]]]
    for it in done:
        it.update(judge(it["quote"], transcript_for(it, results)))
        it["review"] = review.get(f"{it['case_id']}|{it['quote']}")
    first = {it["group"] for it in items}
    second = {it["follow_up"] for it in items if it.get("follow_up")}
    counts = {k: sum(it["result"] == k for it in done) for k in ("exact", "exact across frames", "spacing differs", "near", "not found")}
    cost = sum(r.get("usd", 0) for r in results.values())
    calls = sum("usd" in r for r in results.values())
    errors = {k: r["error"] for k, r in results.items() if "error" in r}
    out = ["# Blind re-read of on-image quotes", "",
           f"{len(items)} quoted strings in `creative_recommendations_json` are held by no record; the agent's read step "
           f"(`claude-sonnet-5-5`) took them from an image or a video frame. They sit on {len(first)} distinct creatives or frame sets. "
           f"Each was sent to `{model}` (effort {effort}) with an instruction to transcribe the visible text. The model was not shown "
           "the quote; code compared it with the transcript afterwards, ignoring letter case and punctuation.", "",
           f"- **Calls:** {calls} of {len(groups)}, cost ${cost:.4f} "
           f"({sum(r.get('tokens', [0, 0])[0] for r in results.values()):,} input and {sum(r.get('tokens', [0, 0])[1] for r in results.values()):,} output tokens)."
           + (f" {len(second)} of the calls took a second look, at other frames, for a quote not found in the first frames." if second else ""),
           f"- **Quotes checked:** {len(done)} of {len(items)}."]
    if errors:
        out.append(f"- **Calls that returned no transcript:** {len(errors)} ({', '.join(sorted(set(errors.values())))}).")
    out += ["", "## Result", "", "| Outcome by code | Quotes |", "|---|---|",
            f"| Quote is in the transcript of one image or frame | {counts['exact']} |",
            f"| Quote is in the transcript, split across frames | {counts['exact across frames']} |",
            f"| Same letters, spacing differs | {counts['spacing differs']} |",
            f"| Close but not the same (similarity 0.90 or more) | {counts['near']} |",
            f"| Not found in the transcript | {counts['not found']} |", ""]
    found_later = [it for it in done if it.get("follow_up") in results and it["result"].startswith("exact")]
    if found_later:
        out += ["Found only in the follow-up frames (the agent's note gave one time for the text and the recommendation another): "
                + "; ".join(f"{it['case_id']} {it['ad_id']} '{it['quote']}'" for it in found_later) + ".", ""]
    rest = [it for it in done if not it["result"].startswith("exact")]
    if rest:
        out += ["## Quotes the transcript does not contain word for word", "",
                "\"Not found\" can mean a misread quote, or text that is on screen between the frames that were sent."
                + (" The last column is a verdict reached by looking at the saved frames, from `reread_review.json`." if review else ""), "",
                "| Case | Ad | Quote in the output | Outcome | Closest text in the transcript | Verdict by eye |", "|---|---|---|---|---|---|"]
        for it in rest:
            out.append(f"| {it['case_id']} | {it['ad_id']} | {md(it['quote'])} | {it['result']} ({it['ratio']:.2f}) | {md(it['nearest'])} | "
                       f"{md(it['review'] or '')} |")
        out.append("")
    out += ["## All quotes", "", "| Case | Ad | Media | Quote | Outcome |", "|---|---|---|---|---|"]
    for it in items:
        kind = "video" if groups[it["group"]]["times"] is not None else "image"
        out.append(f"| {it['case_id']} | {it['ad_id']} | {kind} | {md(it['quote'])} | {it.get('result', 'not checked')} |")
    out.append("")
    return "\n".join(out)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, required=True, help="scratch folder for transcripts and the frames that were sent")
    ap.add_argument("--model", default="claude-opus-5-5")
    ap.add_argument("--effort", default="medium")
    ap.add_argument("--max-usd", type=float, default=2.5, help="stop making calls once this much has been spent")
    ap.add_argument("--limit", type=int, default=0, help="make at most this many new calls (for a cost estimate)")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--output", type=Path, default=ROOT / "output.csv")
    ap.add_argument("--requests", type=Path, default=ROOT / "dataset" / "marketing_requests.csv")
    ap.add_argument("--traces", type=Path, default=HERE / "traces")
    ap.add_argument("--report", type=Path, default=HERE / "reread_quotes.md")
    ap.add_argument("--review", type=Path, default=HERE / "reread_review.json")
    ap.add_argument("--no-calls", action="store_true", help="rebuild the report from saved transcripts")
    a = ap.parse_args()

    items, groups = find_quotes(a.output, a.requests, a.traces), {}
    for it in items:
        cards = [c.strip() for c in it["media_path"].splitlines() if c.strip()]
        video = cards[0].lower().endswith(".mp4")
        times = frame_times(ROOT / "dataset" / cards[0], it["where"], it["window_ms"]) if video else None
        it["group"] = key = json.dumps([cards, times])
        groups.setdefault(key, {"cards": cards, "times": times})
    print(f"{len(items)} on-image quotes on {len(groups)} distinct creatives or frame sets", flush=True)

    (a.out_dir / "frames").mkdir(parents=True, exist_ok=True)
    store = a.out_dir / f"results_{a.model}.json"
    results = json.loads(store.read_text(encoding="utf-8")) if store.exists() else {}
    lock, state = threading.Lock(), {}

    def read(todo):
        if a.limit:
            todo = todo[:a.limit]
        if not todo or a.no_calls:
            return
        if not state:
            sys.path.insert(0, str(ROOT / "code"))
            import campaign_agent  # noqa: F401  fills ANTHROPIC_API_KEY from .env; the key is never printed or written
            import anthropic
            state["client"] = anthropic.Anthropic(max_retries=4, timeout=300)
        client, price = state["client"], PRICES[a.model]
        index = {k: n for n, k in enumerate(groups, 1)}

        def one(key):
            with lock:
                if sum(r.get("usd", 0) for r in results.values()) >= a.max_usd:
                    return
            imgs, content = images_for(groups[key]), []
            for n, (label, data) in enumerate(imgs, 1):
                (a.out_dir / "frames" / f"{index[key]:03d}_{n}.jpg").write_bytes(data)
                content += [{"type": "text", "text": f"Image {n}: {label}"},
                            {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": base64.standard_b64encode(data).decode()}}]
            m = client.messages.create(model=a.model, max_tokens=8000, system=SYSTEM, messages=[{"role": "user", "content": content}],
                                       output_config={"effort": a.effort, "format": {"type": "json_schema", "schema": SCHEMA}})
            usd = (m.usage.input_tokens * price[0] + m.usage.output_tokens * price[1]) / 1e6
            res = {"index": index[key], "labels": [label for label, _ in imgs], "usd": usd, "tokens": [m.usage.input_tokens, m.usage.output_tokens]}
            if m.stop_reason == "end_turn":
                res["transcript"] = json.loads("".join(b.text for b in m.content if b.type == "text"))["images"]
            else:
                res["error"] = m.stop_reason
            with lock:
                results[key] = res
                store.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
                total = sum(r.get("usd", 0) for r in results.values())
            print(f"[{len(results)}/{len(groups)}] #{index[key]:03d} images={len(imgs)} ${usd:.4f} total=${total:.4f} {res.get('error', '')}", flush=True)

        with ThreadPoolExecutor(a.workers) as ex:
            list(ex.map(one, todo))

    read([k for k in groups if k not in results])
    # Second look: a quote not found in the first frames, where the recommendation names another time in the video.
    for it in items:
        g = groups[it["group"]]
        if g["times"] is None or it["group"] not in results or "transcript" not in results[it["group"]]:
            continue
        if judge(it["quote"], results[it["group"]]["transcript"])["result"].startswith("exact"):
            continue
        extra = follow_up_times(ROOT / "dataset" / g["cards"][0], it["reference"], g["times"])
        if extra:
            it["follow_up"] = key = json.dumps([g["cards"], extra])
            groups.setdefault(key, {"cards": g["cards"], "times": extra})
    read([k for k in groups if k not in results])
    left = [k for k in groups if k not in results]
    if left:
        print(f"{len(left)} creatives not read yet (spending cap, --limit or --no-calls)", flush=True)
    review = json.loads(a.review.read_text(encoding="utf-8")) if a.review.exists() else {}
    a.report.write_text(report(items, groups, results, a.model, a.effort, review), encoding="utf-8", newline="\n")
    (a.out_dir / "items.json").write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"total ${sum(r.get('usd', 0) for r in results.values()):.4f} for {sum('usd' in r for r in results.values())} calls; wrote {a.report}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
