# Campaign budget agent

For each request in `dataset/marketing_requests.csv`, the agent decides which ads to fund, in which placement, and for how much, and writes one row of `output.csv`. A model reads the request, the limit notes, and the creatives into typed constraints. Code splits the budget. A second model call explains the plan, interprets any completed comparison, and proposes a test or creative change where the request asks for one. Code checks both model outputs against the records before the row is written.

## Reproduce

Tested on Python 3.14.5. Put this folder at `code/` in the challenge repository, next to `dataset/`, and run from the repository root.

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r code/requirements.txt     # macOS/Linux: .venv/bin/python
```

Copy the template `code/.env.example` to `.env` at the repository root and put your key in it, or set the same variables in the environment. The environment wins.

```text
# required for model calls
ANTHROPIC_API_KEY=...
# leave as is, or leave out: claude-sonnet-5-5 is the default and the only supported model
CAMPAIGN_MODEL=claude-sonnet-5-5
```

`CAMPAIGN_MODEL` is not a free choice. The prompts, results, and cost accounting were tested with `claude-sonnet-5-5` only, and the run stops at startup, before any call, if the variable names a model with no price in `campaign_agent/llm.py`.

One command reproduces `output.csv`:

```bash
.venv/Scripts/python code/main.py                 # writes output.csv and code/evaluation/traces/
```

The checks make no model calls and need no key:

```bash
.venv/Scripts/python code/evaluation/main.py      # writes evaluation/evaluation.md and evaluation/usage_report.md
.venv/Scripts/python code/evaluation/audit.py     # writes evaluation/audit.md
.venv/Scripts/python code/tests/check_samples.py  # allocator against the 37 published samples
```

A fresh run of all 500 requests took 11.5 minutes at the default 8 workers and costs about $16. `--cases case_36,case_43` runs a subset. If a run stops, rerun the same command; finished model calls are not billed again.

## Why allocation is in code

The model never sets a dollar amount. A budget split has to add up exactly, respect every cap, and come out the same way twice, and code does all three and can be rebuilt by a checker. The model is used where the input is prose or pictures.

1. **Retrieve** (`data.py`, `dossier.py`). Collects the case's records. Anything published after `as_of` is dropped.
2. **Read** (`prompts/read.md`, model call 1). Returns typed constraints: placement clearances, shared caps, contribution terms, minimum outcomes, whole-block bookings, test prices. Videos are shown as timestamped frames from the window that played.
3. **Validate** (`constraints.py`). Each constraint must quote the request or the limit note in force, with its numbers in the quote. A failure triggers one re-read.
4. **Allocate** (`core.py`, no model). Drops every ad that fails a hard check, ranks the rest on the client's objective, and gives each the smallest of budget left, scope cap, ad limit, and shared cap. Whole blocks and fixed packages are solved by enumeration.
5. **Write** (`prompts/write.md`, model call 2). Explains the plan, interprets comparisons, proposes tests and creative changes.
6. **Verify** (`verify.py`). Every number in the text must be in the supplied facts and every cited ID in the case. A failure triggers one rewrite. Code then assembles the row: allocations, metrics, test cost and timing, and the evidence for the decision.

The allocation rule reproduces all 37 published sample allocations exactly.

## How comparisons are used

- **Code computes the figures.** For each comparison completed by `as_of`: every arm's spend, qualifying outcomes, cost per outcome, and secondary rate, whether each delivery ran in an eligible scope, and the change between arms.
- **The model judges what the result supports.** One element gets credit only if it was the only change and the assignment was clean. Several changes credit the whole ad. A broken assignment, or an arm that ran partly outside the approved scope, means the lift is not credited.
- **A comparison does not move money.** The split ranks each ad on its own settled results. The comparison decides what can be claimed and what to test next.
- **Proposed tests are priced in code** (`feasibility.py`): cost, balance left after the rollout, sample per arm, and result date against the deadline.

The submitted run has 96 analyzed comparisons and 179 proposed tests.

## How the output is checked

Two scripts check the finished CSV. Neither uses the agent's metric or allocation code, and neither calls a model.

`evaluation/main.py` rebuilds rates, costs, caps, and the hard rules with SQL and text patterns, and gives each case a verdict in `evaluation/evaluation.md`.

- **Evidence.** Every cited ID is a real record of the case, published by `as_of`, and the reports that decided the funding are cited.
- **Reasoning.** Metric values match the records. Every completed comparison is analyzed. Proposed tests are complete, with correct cost and timing arithmetic. Forecasts carry status `projected`. Video timestamps fall inside the footage that played.
- **Decision.** Funded ads are eligible, have settled outcomes, and pass the secondary limit. Ad limits, scope caps, shared caps, whole blocks, and placement clearances hold. The budget adds up. No better ad was skipped and no usable room was left.

Result: 499 PASS, 1 REVIEW, 0 FAIL.

`evaluation/audit.py` checks every ID and number, in `evaluation/audit.md`.

- **Citations.** 5,310 evidence entries and 3,876 IDs in structured fields: none missing, outside the case, or dated after `as_of`.
- **Numbers.** Of 5,278 dollar figures, rates, and counts in rationales, findings, and test proposals, 5,261 match a record value, a value recomputed from the records, or a code-written cell within 0.01. Of the other 17, 7 are figures the agent read from an image or video frame, which no record holds, and 10 are weak matches: 9 equal a sum or difference of two record values and 1 a ratio. None match nothing.
- **Control.** Each number is also shifted and matched again. A shifted figure still passes in 7% of dollar amounts, 13% of rates, and 15% of counts, which is the chance a wrong figure would slip through.
- **Tests and recommendations.** All 20 priced tests state their cost and all 6 dated tests state their timing. All 206 creative recommendations cite a source in the evidence list.

## Changes made after the audit

The audit found three gaps. Each is fixed in code, and `output.csv` was regenerated by running the solution.

- **Recommendation sources are cited.** `verify.assemble` adds the `source_id` of every creative recommendation to `evidence_refs_json` when it is not already there, with the recommendation's `reference` as the detail. This added 68 entries in 65 cases.
- **Forecasts carry status `projected`.** Where at most one whole block can be bought, the decision rests on the forecast for that block. In those 20 cases (40 metric rows) `primary.value` is now the forecast with status `projected`, and the settled figure stays in `primary.historical_value` with `primary.historical_status`. The `projected_outcomes` and `projected_net_value_usd` fields are unchanged.
- **A request about the next test gets a proposed test.** `verify.check_text` sends a draft back to the write step when one of these is missing. The rules live in the verifier and reach the model in the retry prompt. `prompts/write.md` is unchanged on purpose: editing it would change every write call and discard the cached responses for all 500 cases.
  - A request that asks for the next test, or what to test next, needs a proposed comparison. All 10 such requests had one in the first draft.
  - "Say how to revise the comparison or what to wait for if the edit is not ready" needs a proposed comparison only while an arm of the completed comparison still has a pending primary or secondary result at `as_of`. case_58 is not ready and has a proposal; case_565 is ready and has none.
  - "Does the next test need a different assignment?" needs a proposed comparison, and a rationale that mentions both the assignment and the test. The wording check is a proxy; the retry instruction asks for the answer in plain words. case_219 passed on its first draft and case_412 needed one retry.
  - Billed calls for these rules: two retries behind the final CSV (case_58 $0.0324, case_412 $0.0355), which are in `evaluation/usage_report.md`, and two earlier retries that the narrower rule replaced (case_412 $0.0359, case_565 $0.0334), which are not.

The evaluator fails a row that breaks either of the last two rules, and `audit.py` counts all three.

Two later fixes came from a review of the finished output:

- **Text must agree with money left over.** When the plan leaves money unallocated, `verify.check_text` sends back a draft that says the budget is already committed, spent or used up, or that none is left. Saying that a test has no approved budget of its own is allowed. Run over all 500 cached drafts, the rule flagged one case: case_82, whose test text said "The current $125 is already committed to the rollout" with $15 unallocated. One billed retry ($0.0249) fixed it and is in `evaluation/usage_report.md`. The evaluator and `audit.py` do not repeat this check.
- **Tie-break under a ">=" limit.** Two fundable ads with equal efficiency are ordered by the secondary rate: the lower rate first under "<=", and now the higher rate first under ">=". No two fundable ads tie in any of the 500 requests, so no plan changed.

## Nondeterminism and the cache

- **Deterministic:** everything except the two model calls. Given the same model outputs, the CSV is byte-identical.
- **Not deterministic:** the model calls. A fresh run words the text differently, and an allocation changes only if a constraint is read differently.
- **Cache:** every model response is stored in `code/.cache`, keyed by a hash of the full request, so a rerun on the same machine is free and repeats the CSV exactly. The cache is excluded from `code.zip`, as the packaging rules require, so a run from the archive is a fresh, billed run. The model outputs behind the submitted CSV are in `evaluation/traces/`.
- **Measured:** `evaluation/repeat_runs.py` picked 30 cases with a fixed seed and ran each fresh twice, with no stored responses (report in `evaluation/repeat_runs.md`; 130 calls, $2.05).
  - All 30 allocations and all 30 `decision_metrics_json` cells matched the submitted CSV in both runs, and matched each other.
  - The wording differed: `rationale` and `evidence_refs_json` in all 30 cases, recommendations in 12 to 14, comparisons in 14 to 16.
  - Evaluator verdicts, listed in `evaluation/repeat_runs.md`: 30 PASS on run 1, and 29 PASS, 1 REVIEW on run 2. In case_352 the agent's verifier rejected a shared-cap reading whose quote did not contain the amount; the allocation was unchanged.
  - Thirty matching cases do not rule out a changed allocation elsewhere: the true rate could still be as high as about one case in ten.

## Cost

The run behind the submitted CSV made 1,064 calls to `claude-sonnet-5-5` and cost $16.01, or $0.032 per request: 500 reads, 36 read retries, 500 writes, 28 write retries. Token counts are in `evaluation/usage_report.md`. Development spend outside that run was about $4.19: $3.34 measured for the two fresh runs and the Opus re-read described above, and about $0.85 for the pilot, schema probes, superseded retries and an earlier 10-quote re-read, part of which is an estimate.

## Known limits

- **case_459 is REVIEW.** The agent's verifier rejected a clearance for ad_25 because it quoted ad_24's limit note. The allocation does not depend on it: ad_24 is the cheapest ad in the only eligible scope and takes the full $110 cap.
- **On-image reading rests on the model.** Placement clearances and 118 quoted strings in creative recommendations come from the model's reading of images and video frames. No record holds that text, so the checks confirm that a reading was made and followed, not that it is right.
- **Re-read of all 118 quotes.** `evaluation/reread_quotes.py` sent each creative to `claude-opus-5-5`, which transcribed the visible text without seeing the quote; code then compared (report in `evaluation/reread_quotes.md`; 58 calls, $1.29). 117 quotes are in the transcript word for word and one is not. 'Switchers' in case_533 was found at the time the recommendation names, not the time in the agent's note. Placement clearances were not re-read.
- **One known misread.** In case_315 a recommendation quotes a caption as 'Being along'; the frame reads "Being a long", and the re-read confirms it. The allocation is unaffected.
- **A read retry is accepted as it comes.** The agent does not compare the second reading with the first, as it does for the write retry. In the submitted run, 0 of 36 read retries had more validation problems than the first read: 35 cleared them all and case_459 kept the same two.
- **Two output forms have no sample to confirm them:** the `projected` status with `historical_value`, and the test proposals for next-test requests.
- **Video audio is not used,** and video is sampled as six to eight frames, so text shown between frames can be missed.
