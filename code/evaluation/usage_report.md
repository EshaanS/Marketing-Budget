# Token usage and cost

Run that produced `output.csv`: 500 requests.

| Provider | Model | Calls | Input tokens (all) | of which cache reads | of which cache writes | Output tokens | Estimated cost |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Anthropic | claude-sonnet-5-5 | 1,064 | 7,991,173 | 3,140,120 | 44,552 | 597,320 | $16.01 |

- Total tokens: 8,588,493. Average per request: 17,177.
- Estimated total cost: $16.01. Average per request: $0.0320.
- Calls by step: read 500, read_retry 36, write 500, write_retry 28.
- Output tokens include the model's thinking tokens.
- Prices in USD per million tokens: claude-sonnet-5-5 input 2.0, output 10.0, cache read 0.1, cache write 2.5.
