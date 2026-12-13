"""Anthropic client wrapper: structured output, prompt caching, on-disk response cache, and usage accounting."""
from __future__ import annotations

import hashlib
import json
import os
import threading
from pathlib import Path

import anthropic

MODEL = os.environ.get("CAMPAIGN_MODEL", "claude-sonnet-5-5")
# USD per million tokens: input, output, cache read, 5-minute cache write
PRICES = {"claude-sonnet-5-5": (2.00, 10.00, 0.10, 2.50)}
CACHE = Path(__file__).resolve().parents[1] / ".cache"
_client = None
_lock = threading.Lock()


def require_priced_model() -> None:
    """Stops before any call when CAMPAIGN_MODEL names a model with no entry in PRICES. The prompts, the cost
    accounting and the usage report were built and tested for the models listed there, and for no other."""
    if MODEL not in PRICES:
        raise SystemExit(f"CAMPAIGN_MODEL is set to {MODEL!r}, which is not supported. Supported: {', '.join(sorted(PRICES))}. "
                         "Unset CAMPAIGN_MODEL to use the default. To run another model, first add its prices to PRICES "
                         "in code/campaign_agent/llm.py and code/evaluation/main.py.")


def client() -> anthropic.Anthropic:
    """Reads ANTHROPIC_API_KEY from the environment, which the package fills from a local .env file when the
    variable is not already set. The key is never written to disk or logged."""
    global _client
    with _lock:
        if _client is None:
            _client = anthropic.Anthropic(max_retries=6, timeout=300)
    return _client


def cost(u: dict) -> float:
    i, o, r, w = PRICES[u["model"]]
    return (u["input_tokens"] * i + u["output_tokens"] * o + u["cache_read_input_tokens"] * r
            + u["cache_creation_input_tokens"] * w) / 1e6


def call(system: str, content: list, schema: dict, effort: str) -> tuple[dict, dict]:
    require_priced_model()
    params = dict(
        model=MODEL, max_tokens=16000,
        system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": content}],
        output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
    )
    key = hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest()
    path = CACHE / f"{key}.json"
    if path.exists():
        hit = json.loads(path.read_text(encoding="utf-8"))
        return hit["output"], hit["usage"] | {"from_local_cache": True}
    m = client().messages.create(**params)
    if m.stop_reason != "end_turn":
        raise RuntimeError(f"model stopped with {m.stop_reason}")
    out = json.loads("".join(b.text for b in m.content if b.type == "text"))
    usage = {"model": MODEL, "input_tokens": m.usage.input_tokens, "output_tokens": m.usage.output_tokens,
             "cache_read_input_tokens": m.usage.cache_read_input_tokens or 0,
             "cache_creation_input_tokens": m.usage.cache_creation_input_tokens or 0}
    CACHE.mkdir(exist_ok=True)
    path.write_text(json.dumps({"output": out, "usage": usage}, ensure_ascii=False), encoding="utf-8")
    return out, usage | {"from_local_cache": False}
