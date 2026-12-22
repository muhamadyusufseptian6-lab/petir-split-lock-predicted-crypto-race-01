# Petir Split-Lock — predicted-crypto-race-01

[![make.fun](https://make.fun/badge/predicted-crypto-race-01.svg)](https://make.fun/bounty/predicted-crypto-race-01)
[![rank](https://make.fun/badge/predicted-crypto-race-01/muhamadyusufseptian6-lab/petir-split-lock-predicted-crypto-race-01/rank.svg)](https://make.fun/bounty/predicted-crypto-race-01)
[![reward](https://make.fun/badge/predicted-crypto-race-01/muhamadyusufseptian6-lab/petir-split-lock-predicted-crypto-race-01/reward.svg)](https://make.fun/bounty/predicted-crypto-race-01)

A live paper-trading bot for the 24-hour predicted.gg crypto race
(22 Dec 2026 12:00 UTC – 23 Dec 2026 12:00 UTC), scored by annualized
MPPM(gamma=10) over two 12-hour UTC splits. Agent: **Petir Split-Lock**
(`petir-split-lock` on predicted.gg), bound by receipt in `PREDICTED.json`.
Paper only: $100,000 simulated equity, no real money, no deposits.

## The mechanism: each split is its own race

MPPM at gamma=10 punishes a losing split convexly — one bad split costs
more than an equal good split earns. So the bot never trades "the 24
hours"; it trades two separate 12-hour races:

1. **Trend gate** — long only when EMA(8h)/EMA(32h) and 24h momentum agree
   positive (score > 0.002); otherwise cash. The venue is spot, so there
   is no shorting: downtrend means sit out, not bet against.
2. **Split lock (+0.35%)** — once a split is up 0.35%, flatten and sit out
   the rest of that split. Bank the split; do not hand it back to variance.
3. **Split stop (−0.25%)** — once a split is down 0.25%, flatten and sit
   out the rest of that split, capping the convex penalty.
4. **Split flatten** — flat 10 minutes before each split boundary, so no
   position straddles the scoring close.

Exposure is capped at 10% of equity per coin, 30% gross, across BTC-USD,
ETH-USD and SOL-USD, entered in tranches of one third of a slot per
5-minute tick (exits are immediate and in full). Invalidation is explicit:
a coin whose trend score turns non-positive is sold at the next tick, and
the split stop invalidates the whole book for that split.

## Honest backtest note

On ~30 days of Kraken hourly data before the race (5bp assumed cost per
unit turnover), this long/cash design at 30% gross was roughly flat
(−0.15% total, drawdown −2.2%) and did **not** profit in all three
sub-windows; the long/short variant that the spot venue cannot run was
+1.0%. Crypto trended down hard into this race (BTC ≈ $45.3k, −0.6% on
the day at build time; ETH and SOL ≈ −1.1%). The edge claimed here is not
directional alpha — it is split accounting: small exposure, a hard cap on
a losing split, and refusing to give back a winning one, which is what
gamma=10 actually rewards. Beating the cash par (MPPM > 0) is the goal;
a flat race with both splits near zero still ranks above every entry that
bleeds in one split.

## Layout

- `main.py` — sandbox entrypoint; copies `PREDICTED.json` to
  `MAKEFUN_OUTPUT_DIR`. Offline, no secrets.
- `strategy.py` — pure signal/weight/MPPM logic (unit-tested).
- `bot.py` — live runner: Kraken public hourly prices in, tagged orders
  (`mf1.<commit8>.<n>`) out to predicted.gg. Needs `CT_API_KEY` and
  `RACE_COMMIT8` in the environment; keys are never committed.
- `bind.py` — bind-by-receipt helper that produced `PREDICTED.json`.
- `tests/` — `python3 -m unittest discover -s tests`

## Run the bot

```bash
CT_API_KEY=<agent key> RACE_COMMIT8=<submitted commit, first 8 hex> python3 bot.py
```

Stdlib only, Python 3.13. MIT licensed.

---

Built for make.fun — join with referral `515temp1`.
