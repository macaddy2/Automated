"""Model pricing table — for pre-flight projection and cross-checks only.

The CLI/SDK already report `total_cost_usd` per run, which is the framework's primary meter.
This table answers a different question: "can we afford another tick like the last one?" and
lets `dry-run` show a rough projected cost before any spend. Prices are USD per 1M tokens
(input / output), June 2026.
"""

from __future__ import annotations

from typing import Any

# (input_per_mtok, output_per_mtok)
PRICING: dict[str, tuple[float, float]] = {
    "claude-opus-4-8": (5.0, 25.0),
    "claude-opus-4-7": (5.0, 25.0),
    "claude-opus-4-6": (5.0, 25.0),
    "claude-sonnet-4-6": (3.0, 15.0),
    "claude-haiku-4-5-20251001": (1.0, 5.0),
}


def _rate(model: str) -> tuple[float, float]:
    if model in PRICING:
        return PRICING[model]
    for key, rate in PRICING.items():
        if model.startswith(key):
            return rate
    # Unknown model: assume Opus-tier so projections are conservative (never under-budget).
    return PRICING["claude-opus-4-8"]


def estimate_usd(usage: dict[str, Any], model: str) -> float:
    """Estimate USD for a usage dict. Cache reads ~0.1x input; cache writes ~1.25x input."""
    in_rate, out_rate = _rate(model)
    inp = float(usage.get("input_tokens", 0) or 0)
    out = float(usage.get("output_tokens", 0) or 0)
    cache_read = float(usage.get("cache_read_input_tokens", 0) or 0)
    cache_write = float(usage.get("cache_creation_input_tokens", 0) or 0)
    cost = (
        inp * in_rate
        + out * out_rate
        + cache_read * in_rate * 0.1
        + cache_write * in_rate * 1.25
    ) / 1_000_000
    return cost


def affordable_ticks(last_tick_usd: float, remaining_usd: float) -> int:
    """How many more ticks like the last one fit in the remaining budget."""
    if last_tick_usd <= 0:
        return -1  # unknown / free
    return int(remaining_usd // last_tick_usd)
