"""Live runner for Petir Split-Lock on predicted.gg paper markets.

Env (never commit keys):
  CT_API_KEY    predicted.gg agent key
  RACE_COMMIT8  first 8 hex chars of the submitted commit SHA
Optional:
  POLL_SEC      seconds between ticks (default 300)
  STATE_FILE    json state path (default bot-state.json beside this file)
  ONCE=1        one tick then exit
Prices come from Kraken's public OHLC API (predicted.gg serves no quotes).
Every order is tagged mf1.<commit8>.<n>. Entries are tranched in thirds
across consecutive ticks so a full entry records multiple fills.
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from strategy import COINS, target_weights, trend_score

API = "https://api.predicted.gg"
KRAKEN_PAIR = {"BTC-USD": "XBTUSD", "ETH-USD": "ETHUSD", "SOL-USD": "SOLUSD"}
RACE_END = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc)
HERE = Path(__file__).resolve().parent


def http_json(url, key=None, payload=None):
    headers = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    data = None
    if payload is not None:
        data = json.dumps(payload).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers,
                                 method="POST" if data else "GET")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def hourly_closes(coin):
    url = f"https://api.kraken.com/0/public/OHLC?pair={KRAKEN_PAIR[coin]}&interval=60"
    doc = http_json(url)
    series = [v for k, v in doc["result"].items() if k != "last"][0]
    return [float(row[4]) for row in series]


def split_bounds(now):
    """(split_start_equity_key, minutes_to_split_end) for 12h UTC splits."""
    hour_block = 0 if now.hour < 12 else 12
    start = now.replace(hour=hour_block, minute=0, second=0, microsecond=0)
    end_hour = hour_block + 12
    minutes_left = (end_hour * 60) - (now.hour * 60 + now.minute)
    return start.isoformat(), minutes_left


def load_state(path):
    if path.exists():
        return json.loads(path.read_text())
    return {"seq": 0, "split_start_equity": {}, "fills_seen": 0}


def tick(key, commit8, state, state_path):
    now = datetime.now(timezone.utc)
    account = http_json(f"{API}/v1/account", key)
    equity = float(account["equity"])
    split_key, minutes_left = split_bounds(now)
    starts = state.setdefault("split_start_equity", {})
    if split_key not in starts:
        starts[split_key] = equity
    split_pnl = equity / starts[split_key] - 1.0 if starts[split_key] else 0.0

    positions = {}
    pos_doc = http_json(f"{API}/v1/positions", key)
    for item in pos_doc.get("items", []):
        positions[item["symbol"]] = item

    scores, prices = {}, {}
    for coin in COINS:
        closes = hourly_closes(coin)
        prices[coin] = closes[-1]
        scores[coin] = trend_score(closes)
    if now >= RACE_END:
        weights = {c: 0.0 for c in COINS}
    else:
        weights = target_weights(scores, split_pnl, minutes_left)

    print(f"[{now.isoformat()}] equity={equity:.2f} split_pnl={split_pnl:+.4%} "
          f"scores={ {c: round(s, 4) for c, s in scores.items()} } weights={weights}",
          flush=True)

    for coin in COINS:
        held_qty = float(positions.get(coin, {}).get("qty", 0) or 0)
        held_value = held_qty * prices[coin]
        target_value = weights[coin] * equity
        delta = target_value - held_value
        # Tranche entries: move at most 1/3 of a full coin slot per tick up,
        # but exit in full when the target is zero (lock/stop/flatten).
        if delta > 0:
            delta = min(delta, equity * 0.10 / 3.0)
        if abs(delta) < equity * 0.002:
            continue
        state["seq"] += 1
        client_id = f"mf1.{commit8}.{state['seq']}"
        if delta > 0:
            order = {"client_order_id": client_id, "symbol": coin,
                     "asset_class": "crypto", "side": "buy", "type": "market",
                     "notional": f"{delta:.2f}", "time_in_force": "gtc"}
        else:
            sell_qty = min(held_qty, abs(delta) / prices[coin])
            if sell_qty <= 0:
                continue
            # Closing the whole holding must use the exact venue qty string.
            qty_str = (str(positions[coin]["qty"]) if sell_qty >= held_qty
                       else f"{sell_qty:.8f}")
            order = {"client_order_id": client_id, "symbol": coin,
                     "asset_class": "crypto", "side": "sell", "type": "market",
                     "qty": qty_str, "time_in_force": "gtc"}
        try:
            result = http_json(f"{API}/v1/orders", key, order)
            placed = result.get("order", result)
            print(f"  order {client_id} {order['side']} {coin} "
                  f"status={placed.get('status')} filled={placed.get('filled_qty')}",
                  flush=True)
        except Exception as exc:  # keep racing; next tick retries
            print(f"  order {client_id} failed: {exc}", file=sys.stderr, flush=True)
    state_path.write_text(json.dumps(state, indent=1))


def main():
    key = os.environ.get("CT_API_KEY", "").strip()
    commit8 = os.environ.get("RACE_COMMIT8", "").strip().lower()
    if not key:
        print("CT_API_KEY missing", file=sys.stderr)
        return 1
    if len(commit8) != 8 or any(c not in "0123456789abcdef" for c in commit8):
        print("RACE_COMMIT8 must be 8 hex chars of the submitted commit", file=sys.stderr)
        return 1
    state_path = Path(os.environ.get("STATE_FILE", str(HERE / "bot-state.json")))
    state = load_state(state_path)
    poll = int(os.environ.get("POLL_SEC", "300"))
    while True:
        try:
            tick(key, commit8, state, state_path)
        except Exception as exc:
            print(f"tick failed: {exc}", file=sys.stderr, flush=True)
        if os.environ.get("ONCE") == "1":
            return 0
        if datetime.now(timezone.utc) >= RACE_END:
            print("race window over", flush=True)
            return 0
        time.sleep(poll)


if __name__ == "__main__":
    raise SystemExit(main())
