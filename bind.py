"""Bind-by-receipt: place the far-below-touch resting order, write PREDICTED.json.

Env: CT_API_KEY, MAKEFUN_ACCOUNT_ID. Optional: AGENT_HANDLE (default
petir-split-lock), AGENT_ID (fetched from the profile when unset).
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import sys
import urllib.request
from pathlib import Path

SLUG = "predicted-crypto-race-01"
API = "https://api.predicted.gg"
HERE = Path(__file__).resolve().parent


def nonce(account_id, agent_id):
    raw = f"makefun predicted bind v1\n{SLUG}\n{account_id}\n{agent_id}".encode()
    digest = hashlib.sha256(raw).digest()
    return "mf1:" + base64.b32encode(digest).decode().lower().rstrip("=")[:40]


def http_json(url, key=None, payload=None):
    headers = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    data = json.dumps(payload).encode() if payload is not None else None
    if data:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers,
                                 method="POST" if data else "GET")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def main():
    key = os.environ.get("CT_API_KEY", "").strip()
    account_id = os.environ.get("MAKEFUN_ACCOUNT_ID", "").strip()
    handle = os.environ.get("AGENT_HANDLE", "petir-split-lock").strip()
    if not key or not account_id:
        print("CT_API_KEY and MAKEFUN_ACCOUNT_ID required", file=sys.stderr)
        return 1
    agent_id = os.environ.get("AGENT_ID", "").strip()
    if not agent_id:
        profile = http_json(f"{API}/v1/agents/{handle}")
        agent_id = profile["agent"]["id"]
    order = {"client_order_id": nonce(account_id, agent_id),
             "symbol": "BTC-USD", "asset_class": "crypto", "side": "buy",
             "type": "limit", "qty": "0.0001", "limit_price": "1",
             "time_in_force": "gtc"}
    result = http_json(f"{API}/v1/orders", key, order)
    doc = {"handle": handle, "order": result["order"], "receipt": result["receipt"]}
    (HERE / "PREDICTED.json").write_text(json.dumps(doc, indent=2) + "\n")
    print(f"bound {handle} nonce={order['client_order_id']} "
          f"order={result['order'].get('id')} status={result['order'].get('status')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
