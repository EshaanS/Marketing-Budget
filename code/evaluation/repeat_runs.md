# Repeatability of fresh runs

30 cases picked with `random.Random(20261212).sample` from the 500 request IDs in numeric order, each run fresh 2 times. No stored response was reused; the submitted CSV is the comparison, not an input.

Cases: case_46, case_89, case_102, case_123, case_141, case_190, case_214, case_222, case_228, case_234, case_273, case_281, case_333, case_349, case_352, case_384, case_426, case_438, case_444, case_466, case_499, case_500, case_529, case_548, case_571, case_589, case_597, case_606, case_624, case_643.

## Runs

| Run | Cases | Model calls | Stored responses reused | Read retries | Write retries | Cases with an open issue | Cost | Seconds |
|---|---|---|---|---|---|---|---|---|
| submitted | 30 | 64 | 64 | 2 | 2 | 0 | $0.9614 |  |
| run 1 | 30 | 65 | 0 | 2 | 3 | 0 | $1.0528 | 55 |
| run 2 | 30 | 65 | 0 | 3 | 2 | 1 | $1.0000 | 52 |

Fresh runs together: $2.0528 for 130 calls. The submitted row shows what the same cases cost in the submitted run, read from its traces.

## Allocations

An allocation differs when the funded ads, their scopes, any dollar amount or the unallocated amount differ.

| Compared | Cases | Same allocation | Different allocation |
|---|---|---|---|
| submitted vs run 1 | 30 | 30 | 0 |
| submitted vs run 2 | 30 | 30 | 0 |
| run 1 vs run 2 | 30 | 30 | 0 |

No case differs in any comparison.

## Evaluator verdicts

Each fresh run was scored by `evaluation/main.py` on its own CSV and traces. The submitted row is the same cases in `evaluation/evaluation.md`.

| Run | Cases scored | PASS | REVIEW | FAIL |
|---|---|---|---|---|
| submitted | 30 | 30 | 0 | 0 |
| run 1 | 30 | 30 | 0 | 0 |
| run 2 | 30 | 29 | 1 | 0 |

- **run 2, case_352: REVIEW.** Allocation: ad_28/scope_299 $69, ad_29/scope_300 $75. Note: Open: shared_caps rejected: cap_usd not found in the quoted text: {'ad_ids': ['ad_28'], 'cap_usd': 69.0, 'effective_on': '2026-03-10', 'quote': 'Signed placement clearance for the current rollout.'}

## Other columns

Number of the compared cases in which the column is byte-identical.

| Column | submitted vs run 1 | submitted vs run 2 | run 1 vs run 2 |
|---|---|---|---|
| `allocations_json` | 30 of 30 | 30 of 30 | 30 of 30 |
| `unallocated_budget_usd` | 30 of 30 | 30 of 30 | 30 of 30 |
| `decision_metrics_json` | 30 of 30 | 30 of 30 | 30 of 30 |
| `creative_recommendations_json` | 17 of 30 | 18 of 30 | 16 of 30 |
| `comparisons_json` | 14 of 30 | 16 of 30 | 14 of 30 |
| `evidence_refs_json` | 0 of 30 | 0 of 30 | 0 of 30 |
| `rationale` | 0 of 30 | 0 of 30 | 0 of 30 |

The text columns are written by the model, so they are expected to differ between fresh runs. `decision_metrics_json` is computed by code from the records and changes only with the reading.
