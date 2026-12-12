# Campaign budget agent

For each request in `dataset/marketing_requests.csv`, the agent decides which ads to fund, in which placement, and for how much, and writes one row of `output.csv`. It gathers the case's records up to `as_of`, has a model read the request, the limit notes, and the creatives into typed constraints, and then splits the budget in code. A second model call explains the fixed plan, interprets any completed comparison, and proposes a test or creative change where the request asks for one. Code checks both model outputs against the records before the row is written.

## Reproduce

Python 3.11 or later (developed and tested on 3.14.5). Put this folder at `code/` in the challenge repository, next to `dataset/`. Commands run from the repository root.

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r code/requirements.txt     # macOS/Linux: .venv/bin/python
```

Configuration is two environment variables. Set them in the environment or in a `.env` file at the repository root; the environment wins.

```text
# required for model calls
ANTHROPIC_API_KEY=...
# optional; this is the default and the model used for the submitted run
CAMPAIGN_MODEL=claude-sonnet-5-5
```

One command reproduces `output.csv`:

```bash
.venv/Scripts/python code/main.py                 # writes output.csv and code/evaluation/traces/
```

The checks need no model calls and no key:

```bash
.venv/Scripts/python code/evaluation/main.py      # writes evaluation/evaluation.md and evaluation/usage_report.md
.venv/Scripts/python code/evaluation/audit.py     # writes evaluation/audit.md
.venv/Scripts/python code/tests/check_samples.py  # allocator against the 37 published samples
```

A fresh run of all 500 requests took 11.5 minutes at the default 8 workers and costs about $16. `--cases case_36,case_43` runs a subset and `--workers N` changes concurrency. If a run stops, rerun the same command; finished model calls are not billed again.

## Why allocation is in code

The model never sets a dollar amount. A budget split has to add up exactly, respect every cap, and come out the same way twice, and arithmetic in code does all three and can be rebuilt by a checker. The model is used where the input is prose or pictures: reading what a request or a signed note allows, and writing the explanation.

1. **Retrieve** (`data.py`, `dossier.py`). Pulls the brief, scopes, limits, deliveries, reports, comparisons, and video segments for the case. Anything published after `as_of` is dropped.
2. **Read** (`prompts/read.md`, model call 1). Returns typed constraints: placement clearances, shared caps, contribution terms, minimum outcomes, whole-block bookings, test prices. Videos are shown as timestamped frames from the window that played.
3. **Validate** (`constraints.py`). Each constraint must quote the request or the limit note in force, and its numbers must appear in the quote. A failure triggers one re-read.
4. **Allocate** (`core.py`, no model). Drops every ad that fails a hard check, ranks the rest on the client's objective (outcomes per dollar, or net contribution per dollar), and gives each the smallest of budget left, scope cap left, ad limit, and shared cap left. Whole blocks and fixed packages are solved by enumeration.
5. **Write** (`prompts/write.md`, model call 2). Explains the plan, interprets completed comparisons, proposes tests and creative changes.
6. **Verify** (`verify.py`). Every number in the text must be in the supplied facts, every cited ID must exist in the case, and every completed comparison must be covered. A failure triggers one rewrite. Code then assembles the row, so allocations, metrics, test cost and timing, and the evidence list for the decision never come from the model.

The allocation rule was derived from the 37 published samples and reproduces all 37 allocations exactly.

## How comparisons are used

- **Figures come from code.** For each completed comparison published by `as_of`, code computes every arm from its assigned deliveries: spend, qualifying outcomes, cost per outcome, secondary rate, whether each delivery ran in an eligible scope, and the change between arms.
- **The model judges what the result supports,** using those figures and the assignment notes. One element gets credit only if it was the only change and the assignment was clean. Several changes credit the whole ad. A broken assignment, overlapping subjects, or an arm that ran partly outside the approved scope means the lift is not credited and the arms are not pooled.
- **A comparison does not move money by itself.** The split ranks each ad on its own settled results in eligible scopes. The comparison decides what can be claimed about why an ad won, and what to test next.
- **Proposed tests are priced in code** (`feasibility.py`). When the request or a signed note gives test prices or a result date, code computes the cost, the balance left after the rollout, whether it fits, the sample per arm, and the result date against the deadline.

The submitted run has 96 analyzed comparisons and 179 proposed tests.

## How the output is checked

Two scripts check the finished CSV. Neither imports the agent's metric or allocation code, and neither calls a model.

`evaluation/main.py` gives each case a verdict with reasons, in `evaluation/evaluation.md`. It derives rates, costs, caps, and the hard rules again with SQL and text patterns, so a misread constraint shows up as a disagreement.

- **Evidence.** Every cited ID resolves to a record, was published by `as_of`, belongs to the case, and the reports that decided the funding are cited.
- **Reasoning.** Metric values match the records. Every completed comparison is analyzed with the recorded arms. Proposed tests have arms, variables, and a decision rule, and their cost and timing arithmetic is right. Forecast rows carry status `projected`. Video timestamps fall inside the footage that played.
- **Decision.** Funded ads are in eligible scopes with settled outcomes and pass the secondary limit. Ad limits, scope caps, shared caps, whole blocks, and placement clearances hold. Allocations plus the unallocated amount equal the budget. No unblocked ad with room was left unfunded, and no better ad was skipped.

Result: 499 PASS, 1 REVIEW, 0 FAIL. REVIEW means the plan is inside its limits but the agent's own verifier left a note open.

`evaluation/audit.py` is a record-level pass over every ID and number, in `evaluation/audit.md`.

- **Citations.** 5,310 evidence entries and 3,876 IDs in structured fields: none missing, outside the case, or dated after `as_of`. 193 evidence entries point to records in a scope the case marks not eligible, and 191 of them say so.
- **Numbers.** 5,277 dollar figures, rates, and counts in rationales, findings, and test proposals. 5,260 match a record value, a value recomputed from the records, or a code-written cell within 0.01. 17 match only weakly and none match nothing.
- **Control.** Each number is also shifted and matched again. A shifted figure still passes in 6.8% of dollar amounts, 12.5% of rates, and 15.4% of counts, which is the chance a wrong figure would slip through.
- **Tests.** Prices are given in 20 cases and all 20 proposals state the cost; 8 do not fit the balance and say so. A result date is given in 6 and all 6 state the timing.
- **Recommendations and statuses.** All 206 creative recommendations cite a source that is in the evidence list. All 40 forecast rows are `projected`, and the forecast is recomputed from the records.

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

## Nondeterminism and the cache

- **Deterministic:** retrieval, validation, allocation, test pricing, row assembly, the evaluator, and the audit. Given the same model outputs, the CSV is byte-identical; this was confirmed from a clean clone.
- **Not deterministic:** the two model calls. A fresh run can read a constraint differently and will word rationales, findings, and proposals differently. Allocations change only if a constraint is read differently.
- **Cache:** every model response is stored in `code/.cache`, keyed by a hash of the full request, so a rerun on the same machine is free and repeats the submitted CSV exactly. The cache is excluded from `code.zip` as the packaging rules require, so a run from the archive is a fresh, billed run. The model outputs behind the submitted CSV are in `evaluation/traces/`, one file per case.

## Cost

The run that produced the submitted CSV made 1,063 calls to `claude-sonnet-5-5` and cost $15.99, or $0.032 per request: 500 reads, 36 read retries, 500 writes, 27 write retries. Tokens are in `evaluation/usage_report.md`. Development spend outside that run was about $0.85 (a 10-case pilot, probes, two superseded retries, and a 10-image re-read).

## Known limits

- **case_459 is REVIEW.** The agent's verifier rejected a clearance for ad_25 because it quoted ad_24's limit note. The allocation does not depend on it: ad_24 is the cheapest ad in the only eligible scope and takes the full $110 cap.
- **On-image reading rests on the model.** Placement clearances and 118 quoted strings in creative recommendations come from the model's reading of images and video frames. No record holds that text, so the checks confirm that a reading was made and followed, not that it is right. A blind re-read of 10 of the 118 with a fresh model call matched all 10.
- **One known misread.** In case_315 a recommendation quotes a caption as 'Being along'; the frame reads "Being a long". The allocation is unaffected.
- **Wording rules are proxies.** The next-test rules and several evaluator checks match request phrasing with text patterns. A request phrased differently would not trigger them.
- **Two forms have no sample to confirm them:** the `projected` status with `historical_value`, and the test proposals for next-test requests. Both follow the wording of the field guide and the request.
- **Video audio is not used,** and video is sampled as six to eight frames, so text shown briefly between frames can be missed.
