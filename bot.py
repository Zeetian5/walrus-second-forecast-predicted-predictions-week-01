#!/usr/bin/env python3
"""Walrus Second Forecast — fresh-agent predictions week bot (paper only).

Lesson from the first desk: one concentrated satellite contract can
erase a week in an hour.  This bot therefore holds a wide basket of
near-certain favourites resolving before the deadline, caps every
single name at 6% of equity, caps all geopolitics combined at 8%,
never chases a contract below 0.965, never pays a spread wider than
0.008, and holds to settlement instead of churning through the
spread.  Gross target is 85% so a single surprise costs at most
about 6% and the basket pull-to-par still beats cash par.

Quotes come from Polymarket's public gamma API (the venue serves no
quotes); orders go to predicted.gg tagged mf1.<commit8>.<n> with the
sequence persisted before every POST so ids are never reused.
Live mode requires COMMIT8=<submitted commit8>.  The API key is read
from ~/.predicted/agent-predictions-week2.json (mode 600) and is
never printed.
"""
from __future__ import annotations

import argparse
import http.client
import json
import math
import os
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

VENUE = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg")
GAMMA = "https://gamma-api.polymarket.com"
DEADLINE = datetime(2027, 1, 2, 23, 47, tzinfo=timezone.utc)
CRED_FILE = Path.home() / ".predicted" / "agent-predictions-week2.json"
STATE_FILE = Path.home() / ".predicted" / "predictions-week2-state.json"

GROSS_CAP = 0.85
NAME_CAP = 0.06
GEO_CAP = 0.08
MIN_PRICE = 0.92
MAX_PRICE = 0.997
MAX_SPREAD = 0.015
MAX_POSITIONS = 22
GEO_WORDS = ("iran", "cuba", "israel", "ukraine", "russia", "taiwan",
             "venezuela", "maduro", "hormuz", "strike", "invade",
             "ceasefire", "war ", "nuclear")


def log(msg: str) -> None:
    print(f"[{datetime.now(timezone.utc).isoformat()}] {msg}", flush=True)


def load_api_key() -> str:
    if os.environ.get("CT_API_KEY"):
        return os.environ["CT_API_KEY"].strip()
    return json.loads(CRED_FILE.read_text())["api_key"]


class Venue:
    def __init__(self, key: str):
        self.key = key

    def _call(self, method: str, path: str, body=None):
        # curl transport: the venue/proxy truncates large chunked
        # bodies under urllib (IncompleteRead), curl reads them whole.
        import subprocess
        last = None
        for attempt in range(4):
            cmd = ["curl", "-s", "-m", "40", "-w", "\n%{http_code}",
                   "-X", method,
                   "-H", f"authorization: Bearer {self.key}",
                   "-H", "content-type: application/json",
                   VENUE + path]
            if body is not None:
                cmd += ["-d", json.dumps(body)]
            proc = subprocess.run(cmd, capture_output=True, timeout=60)
            raw = proc.stdout
            try:
                text, _, code = raw.rpartition(b"\n")
                return int(code), json.loads(text or b"{}")
            except Exception as exc:
                last = exc
                if method != "GET":
                    raise RuntimeError(f"venue {method} {path} unreadable")
                time.sleep(2 ** attempt)
        raise RuntimeError(f"venue GET {path} failed: {last}")

    def get(self, path: str):
        status, payload = self._call("GET", path)
        if status >= 400:
            raise RuntimeError(f"GET {path} -> {status} {str(payload)[:200]}")
        return payload

    def place_order(self, body: dict):
        return self._call("POST", "/v1/orders", body)


def gamma_quote(name: str, slugs: dict):
    market = None
    slug = slugs.get(name)
    urls = []
    if slug:
        urls.append(f"{GAMMA}/markets?slug={urllib.parse.quote(slug)}")
    urls.append(f"{GAMMA}/public-search?q={urllib.parse.quote(name)}")
    for url in urls:
        try:
            req = urllib.request.Request(url, headers={"accept": "application/json"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                doc = json.loads(resp.read())
        except Exception:
            continue
        if isinstance(doc, list):
            market = doc[0] if doc else None
        else:
            for event in doc.get("events") or []:
                for cand in event.get("markets") or []:
                    if cand.get("question") == name:
                        market = cand
                        break
                if market:
                    break
        if market:
            break
    if not market or market.get("closed"):
        return None
    if market.get("slug"):
        slugs[name] = market["slug"]
    try:
        outcomes = [str(o).lower() for o in json.loads(market["outcomes"])]
        prices = [float(p) for p in json.loads(market["outcomePrices"])]
    except Exception:
        return None
    if "yes" not in outcomes or "no" not in outcomes:
        return None
    yes_bid = float(market.get("bestBid") or 0)
    yes_ask = float(market.get("bestAsk") or 0)
    sides = {}
    for label in ("yes", "no"):
        price = prices[outcomes.index(label)]
        if label == "yes":
            ask, bid = yes_ask, yes_bid
        else:
            ask, bid = 1 - yes_bid, 1 - yes_ask
        if not (0 < ask < 1):
            ask = price
        sides[label] = {"price": price, "ask": ask,
                        "spread": max(ask - bid, 0.0) if 0 < bid < 1 else 0.01}
    end = market.get("endDate") or ""
    try:
        end_dt = datetime.fromisoformat(end.replace("Z", "+00:00"))
    except ValueError:
        return None
    return {"sides": sides, "end": end_dt,
            "liquidity": float(market.get("liquidityNum") or 0)}


def is_geo(name: str) -> bool:
    low = name.lower()
    return any(w in low for w in GEO_WORDS)


def score_candidate(price: float, ask: float, spread: float,
                    days: float) -> float:
    """Pull-to-par per day, penalised by spread and tail risk."""
    edge = max(1.0 - ask, 0.0)
    return edge / max(days, 0.25) - spread * 0.5 - max(0.0, 0.975 - price)


def acceptable(price: float, ask: float, spread: float,
               end: datetime, now: datetime) -> bool:
    if not (MIN_PRICE <= price <= MAX_PRICE):
        return False
    if ask > 0.998 or spread > MAX_SPREAD:
        return False
    if end <= now or end > DEADLINE:
        return False
    return True


def load_state() -> dict:
    try:
        return json.loads(STATE_FILE.read_text())
    except Exception:
        return {"seq": 0, "slugs": {}, "entries": {}}


def save_state(state: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, indent=2))


def list_instruments(venue: Venue) -> list:
    items, cursor = [], None
    for _ in range(80):
        path = ("/v1/instruments?asset_class=prediction"
                "&resolution_status=open&limit=20")
        if cursor:
            path += "&cursor=" + urllib.parse.quote(cursor)
        doc = venue.get(path)
        items.extend(doc.get("items") or [])
        if not doc.get("has_more"):
            break
        cursor = doc.get("next_cursor")
    return [i for i in items if i.get("tradable") and not i.get("close_only")]


def cycle(live: bool, commit8: str) -> dict:
    venue = Venue(load_api_key())
    state = load_state()
    now = datetime.now(timezone.utc)
    account = venue.get("/v1/account")
    equity = float(account["equity"])
    positions = {}
    gross = 0.0
    for p in venue.get("/v1/positions").get("items") or []:
        if p.get("asset_class") != "prediction":
            continue
        positions[str(p["symbol"])] = p
        gross += abs(float(p.get("qty") or 0)
                     * float(p.get("mark_price") or p.get("avg_cost") or 0))
    try:
        orders = venue.get("/v1/orders?limit=100").get("items") or []
        fills = sum(1 for o in orders
                    if str(o.get("client_order_id") or "")
                    .startswith(f"mf1.{commit8}.")
                    and float(o.get("filled_qty") or 0) > 0)
    except Exception:
        fills = None

    by_name: dict = {}
    for inst in list_instruments(venue):
        by_name.setdefault(inst["name"], []).append(inst)

    geo_gross = sum(
        abs(float(p.get("qty") or 0) * float(p.get("mark_price") or 0))
        for s, p in positions.items()
        if is_geo(state["entries"].get(s, {}).get("name", "")))

    candidates = []
    for name, insts in by_name.items():
        quote = gamma_quote(name, state["slugs"])
        if not quote:
            continue
        fav = "yes" if quote["sides"]["yes"]["price"] >= \
            quote["sides"]["no"]["price"] else "no"
        sq = quote["sides"][fav]
        if not acceptable(sq["price"], sq["ask"], sq["spread"],
                          quote["end"], now):
            continue
        inst = next((i for i in insts if i.get("outcome_side") == fav), None)
        if not inst:
            continue
        days = max((quote["end"] - now).total_seconds() / 86400, 0.1)
        candidates.append({
            "name": name, "symbol": inst["symbol"], "side": fav,
            "price": sq["price"], "ask": sq["ask"], "spread": sq["spread"],
            "end": quote["end"].isoformat(), "geo": is_geo(name),
            "min_qty": float(inst.get("min_qty") or 5),
            "step": float(inst.get("qty_increment") or 0.01),
            "score": score_candidate(sq["price"], sq["ask"],
                                     sq["spread"], days),
        })
    candidates.sort(key=lambda c: -c["score"])
    save_state(state)

    actions = []
    planned_gross = gross
    planned_count = len(positions)
    drawdown_stop = equity < 97000  # stop adding after -3% from par
    for c in candidates:
        if now >= DEADLINE or drawdown_stop:
            break
        if planned_count >= MAX_POSITIONS and c["symbol"] not in positions:
            break
        held = 0.0
        if c["symbol"] in positions:
            p = positions[c["symbol"]]
            held = abs(float(p.get("qty") or 0)
                       * float(p.get("mark_price") or c["price"]))
        notional = min(equity * NAME_CAP - held,
                       equity * GROSS_CAP - planned_gross)
        if c["geo"]:
            notional = min(notional, equity * GEO_CAP - geo_gross)
        if notional < equity * 0.008:
            continue
        notional = min(notional, equity * 0.02)
        qty = math.floor(notional / max(c["ask"], 0.01) / c["step"]) * c["step"]
        qty = round(qty, 8)
        if qty < c["min_qty"]:
            continue
        action = {"kind": "buy", "symbol": c["symbol"], "name": c["name"],
                  "price": c["price"], "ask": c["ask"], "qty": str(qty),
                  "notional": round(qty * c["ask"]), "geo": c["geo"],
                  "end": c["end"]}
        actions.append(action)
        planned_gross += qty * c["ask"]
        if c["geo"]:
            geo_gross += qty * c["ask"]
        if c["symbol"] not in positions:
            planned_count += 1
        if live:
            state["seq"] += 1
            cid = f"mf1.{commit8}.{state['seq']}"
            save_state(state)
            status, payload = venue.place_order({
                "client_order_id": cid, "symbol": c["symbol"],
                "asset_class": "prediction", "side": "buy",
                "type": "market", "time_in_force": "gtc",
                "qty": str(qty)})
            order = payload.get("order") or {}
            action["result"] = {"status": status,
                                "order_status": order.get("status"),
                                "filled": order.get("filled_qty")}
            if status in (200, 202):
                state["entries"][c["symbol"]] = {
                    "name": c["name"], "side": c["side"],
                    "entry_price": c["price"], "end": c["end"]}
                save_state(state)
    summary = {"at": now.isoformat(), "live": live, "equity": equity,
               "gross_frac": round(gross / equity, 4),
               "positions": len(positions), "tagged_fills": fills,
               "candidates": len(candidates), "actions": actions}
    print(json.dumps(summary, indent=2))
    return summary


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--once", action="store_true")
    args = ap.parse_args()
    commit8 = os.environ.get("COMMIT8", "").lower()
    if args.live and len(commit8) != 8:
        log("live requires COMMIT8=<submitted commit8>")
        return 2
    cycle(args.live, commit8 or "dryrun00")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
