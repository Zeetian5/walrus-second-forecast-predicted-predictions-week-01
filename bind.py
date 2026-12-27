#!/usr/bin/env python3
"""Bind-by-receipt for predicted-predictions-week-01 (fresh agent).

Nonce = mf1: + base32(sha256("makefun predicted bind v1\\n" + slug
+ "\\n" + makefun_account_id + "\\n" + agent_id))[:40], lowercase
unpadded.  Places the resting never-filling BTC-USD limit buy
(qty 0.0001 @ 1, gtc) with that nonce and writes PREDICTED.json.
Idempotent: same client_order_id replays the original receipt.
Key read from ~/.predicted/agent-predictions-week2.json, never printed.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import sys
from pathlib import Path

from bot import CRED_FILE, Venue, load_api_key, log

SLUG = "predicted-predictions-week-01"
ROOT = Path(__file__).resolve().parent


def bind_nonce(slug: str, account_id: str, agent_id: str) -> str:
    digest = hashlib.sha256(
        f"makefun predicted bind v1\n{slug}\n{account_id}\n{agent_id}"
        .encode()).digest()
    return "mf1:" + base64.b32encode(digest).decode().lower().rstrip("=")[:40]


def main() -> int:
    account_id = os.environ.get("MAKEFUN_ACCOUNT_ID", "").strip()
    if not account_id:
        log("set MAKEFUN_ACCOUNT_ID")
        return 2
    creds = json.loads(CRED_FILE.read_text())
    nonce = bind_nonce(SLUG, account_id, creds["agent_id"])
    assert len(nonce) == 44
    status, payload = Venue(load_api_key()).place_order({
        "client_order_id": nonce, "symbol": "BTC-USD",
        "asset_class": "crypto", "side": "buy", "type": "limit",
        "time_in_force": "gtc", "qty": "0.0001", "limit_price": "1"})
    if status not in (200, 202):
        log(f"bind refused {status} {str(payload)[:300]}")
        return 1
    out = ROOT / "PREDICTED.json"
    out.write_text(json.dumps(
        {"handle": creds["handle"], "order": payload["order"],
         "receipt": payload["receipt"]}, indent=2) + "\n")
    log(f"bind ok handle={creds['handle']} -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
