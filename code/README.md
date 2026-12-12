# Campaign budget agent

Recommends which ads to fund, where, and how much, for each request in `dataset/marketing_requests.csv`.

## Run it

Python 3.11 or later. Put this folder at `code/` in the challenge repository, next to `dataset/`.

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r code/requirements.txt   # macOS/Linux: .venv/bin/python
```

Set `ANTHROPIC_API_KEY` in your environment, or put `ANTHROPIC_API_KEY=...` in a `.env` file at the repository root (a variable set in the environment wins). Then:

```bash
.venv/Scripts/python code/main.py               # writes output.csv and evaluation/traces/
.venv/Scripts/python code/evaluation/main.py    # writes evaluation/evaluation.md and usage_report.md
.venv/Scripts/python code/evaluation/audit.py   # writes evaluation/audit.md, no model calls
.venv/Scripts/python code/tests/check_samples.py  # allocator check on the 37 samples, no model calls
```

If a run stops, rerun the same command. Finished model calls are kept in `code/.cache` and are not billed again.

## How it decides

1. **Retrieve** (`data.py`, `dossier.py`). Pulls the brief, scopes, limits, deliveries, reports, comparisons, and video segments for the case. Anything published after `as_of` is dropped.
2. **Read** (`prompts/read.md`, first model call). The model reads the request, the limit notes, and the creatives, and returns typed constraints: placement clearances, shared caps, contribution terms, minimum outcomes, whole-block bookings, test prices. Videos are shown as timestamped frames from the window that played in that delivery.
3. **Validate** (`constraints.py`). Each constraint must quote the request or the limit note now in force, and its numbers must appear in the quote. Dollar amounts nobody explained, unresolved ties, and missing clearances trigger one re-read.
4. **Allocate** (`core.py`, no model). Drops every ad that fails a hard check, ranks the rest by outcomes per dollar (or net contribution per dollar), and gives each the smallest of budget left, scope cap left, ad limit, and shared cap left. Whole blocks and fixed packages are solved by enumeration.
5. **Write** (`prompts/write.md`, second model call). The model explains the fixed plan, interprets completed comparisons, and designs the next test.
6. **Verify** (`verify.py`). Every number in the text must exist in the supplied facts, every citation must resolve, and every completed comparison must be covered. Failures trigger one rewrite.

The model never sets a dollar amount. The allocation rule came from the 37 samples and matches all of them exactly.

## How comparisons are used

Code computes each arm from its assigned deliveries. The model gets those figures with the assignment notes and decides what the result can support: a single element gets credit only when it was the only change and the assignment was clean. Test cost, sample, and result date come from `feasibility.py`.

## How the evaluator works

`evaluation/main.py` rebuilds metrics, caps, and the hard rules from the databases and the request text without using the agent's metric or allocation code. It gives one verdict per case under evidence, reasoning, and decision. It confirms that a creative clearance was made and followed. It cannot confirm the model read the picture correctly.

`evaluation/audit.py` is a second, record-level pass over the finished CSV with no model calls. It resolves every cited ID to a record and checks its case, scope eligibility, and date against `as_of`. It matches every dollar figure, rate, and count in the rationale, findings, and test proposals against record values, values it recomputes from the records, and the code-computed cells, within 0.01, and lists what matches nothing. A built-in control shifts each number and reports how often the shifted value still matches, which is the chance that a wrong figure would pass. It also checks test proposals for cost, timing, and fit to the balance, checks that each creative recommendation names its source, and tabulates statuses. Results are in `evaluation/audit.md`.

## Cost and repeatability

One model, `claude-sonnet-5-5`, two calls per case plus a retry where a check fails. Measured cost is in `evaluation/usage_report.md`. Allocation is deterministic once the constraints are read. The reading and the wording can vary between fresh runs. Video audio is not used.
