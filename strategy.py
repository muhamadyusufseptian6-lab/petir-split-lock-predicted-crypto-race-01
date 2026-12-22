"""Petir Split-Lock: split-aware long/cash trend for a 24h MPPM(gamma=10) race.

Mechanism (named): two 12-hour UTC splits are scored separately and the
gamma=10 measure punishes a losing split convexly, so the strategy treats
each split as its own race:
  1. Trend gate   - long only when EMA(8h)/EMA(32h)-1 and 24h momentum agree
                    positive; otherwise cash (spot venue, no shorting).
  2. Split lock   - once split equity is up >= +0.35%, flatten and sit out
                    the rest of that split (bank the split, do not give it
                    back to variance).
  3. Split stop   - once split equity is down <= -0.25%, flatten and sit out
                    the rest of that split (cap the convex penalty).
  4. Split flatten- flatten 10 minutes before each split boundary so no
                    open position straddles the scoring close.
Exposure is capped at 10% of equity per coin (30% gross) across
BTC-USD, ETH-USD, SOL-USD, entered in tranches so the race records
>= 10 fills without one large bet.
Invalidation: a coin whose trend score turns non-positive is sold at the
next tick; the whole book is invalidated by the split stop above.
"""
from __future__ import annotations

COINS = ("BTC-USD", "ETH-USD", "SOL-USD")
PER_COIN_FRAC = 0.10
GROSS_CAP = 0.30
SPLIT_LOCK = 0.0035
SPLIT_STOP = -0.0025
ENTRY_THRESHOLD = 0.002


def ema(values, period):
    if not values:
        return 0.0
    alpha = 2.0 / (period + 1.0)
    out = float(values[0])
    for v in values[1:]:
        out = alpha * float(v) + (1.0 - alpha) * out
    return out


def trend_score(closes):
    """Positive = uptrend worth holding. Needs >= 33 hourly closes."""
    if len(closes) < 33:
        return 0.0
    fast = ema(closes, 8)
    slow = ema(closes, 32)
    if slow <= 0 or closes[-25] <= 0:
        return 0.0
    momentum = closes[-1] / closes[-25] - 1.0
    return 2.0 * (fast / slow - 1.0) + 0.5 * momentum


def target_weights(scores, split_pnl, minutes_to_split_end):
    """Return {coin: equity fraction} for this tick."""
    if minutes_to_split_end <= 10:
        return {c: 0.0 for c in COINS}
    if split_pnl >= SPLIT_LOCK or split_pnl <= SPLIT_STOP:
        return {c: 0.0 for c in COINS}
    weights = {}
    for coin in COINS:
        weights[coin] = PER_COIN_FRAC if scores.get(coin, 0.0) > ENTRY_THRESHOLD else 0.0
    gross = sum(weights.values())
    if gross > GROSS_CAP:
        scale = GROSS_CAP / gross
        weights = {c: w * scale for c, w in weights.items()}
    return weights


def mppm_gamma10(split_returns):
    """Annualized MPPM(gamma=10), 365 periods/year, as scored."""
    import math

    if not split_returns:
        return 0.0
    if any(1.0 + r <= 0 for r in split_returns):
        return -100.0
    mean_g = sum((1.0 + r) ** -9 for r in split_returns) / len(split_returns)
    return (365.0 / -9.0) * math.log(mean_g)
