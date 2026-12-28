#!/usr/bin/env python3
"""Saffron Quiet Carry — a tiny long-only forex carry bot for predicted.gg.

Design notes (make.fun predicted-forex-week-01, MPPM gamma = 10):
gamma 10 punishes variance roughly (gamma/2) * sigma^2, so the winning
move is small, steady exposure, not size. The entrant's directional call
is long the majors against the dollar, so this bot only ever buys:

  EUR-USD  1.2% of equity      GBP-USD  1.0%      AUD-USD  0.8%

3.0% gross, hard-capped at 4%, each leg entered in four equal slices
(12 orders total) to average the entry and to clear the >=10 fill gate
without any single order mattering. One slice is at most 0.4% of equity,
nowhere near the venue's 25%-per-order cap or 5% major-pair margin
liquidation territory. Positions are then held; overnight financing on
long EUR/GBP/AUD versus USD is the quiet carry the name promises.

Forex only: symbols must end in .KRAKEN or .MASSIVE_FX and every order
carries asset_class "fx", keeping out_of_class_fills at zero. Every race
order is tagged client_order_id mf1.<commit8>.<n>.

The bot refuses to trade in the daily rollover pause (16:55-17:15 New
York) and over the weekend close (Fri 17:00 to Sun 17:00 New York).
It runs outside the make.fun sandbox, on the entrant's own machine;
the API key comes from the environment and is never committed.
"""

import argparse
import json
import os
import re
import sys
import time
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

API = "https://api.predicted.gg"
NEW_YORK = ZoneInfo("America/New_York")

# base pair -> target weight (fraction of equity). Long only, always.
TARGETS = {"EUR-USD": 0.012, "GBP-USD": 0.010, "AUD-USD": 0.008}
SLICES_PER_LEG = 4
MAX_GROSS = 0.04          # never more than 4% of equity in total
MAX_SLICE = 0.004         # never more than 0.4% of equity per order
VENUES = (".KRAKEN", ".MASSIVE_FX")  # preference order


def tag(commit8, n):
    """Repo-to-tape order tag: mf1.<commit8>.<n>."""
    if not re.fullmatch(r"[0-9a-f]{8}", commit8 or ""):
        raise ValueError("commit8 must be 8 lowercase hex chars")
    if n < 1:
        raise ValueError("order counter starts at 1")
    return f"mf1.{commit8}.{n}"


def pick_symbol(instruments, base):
    """Choose the listed symbol for a base pair, Kraken first.

    Only active, tradable fx instruments qualify; a pair that has left
    the list (close_only / halted / delisted) is never opened.
    """
    for venue in VENUES:
        want = base + venue
        for inst in instruments:
            if (inst.get("symbol") == want
                    and inst.get("asset_class") == "fx"
                    and inst.get("status") == "active"
                    and inst.get("tradable")
                    and not inst.get("close_only")):
                return want
    raise LookupError(f"no tradable fx symbol listed for {base}")


def slice_notional(equity, weight, slices=SLICES_PER_LEG):
    """USD notional for one slice, capped well under every venue limit."""
    if equity <= 0:
        raise ValueError("equity must be positive")
    if sum(TARGETS.values()) > MAX_GROSS:
        raise ValueError("target weights exceed the gross cap")
    notional = equity * weight / slices
    return round(min(notional, equity * MAX_SLICE), 2)


def market_open(now=None):
    """False in the rollover pause and across the weekend close (NY)."""
    now = now or datetime.now(NEW_YORK)
    minutes = now.hour * 60 + now.minute
    if 16 * 60 + 55 <= minutes < 17 * 60 + 15:
        return False  # daily rollover pause, orders refused by venue
    weekday = now.weekday()  # Mon=0 .. Sun=6
    if weekday == 5:
        return False  # Saturday
    if weekday == 4 and minutes >= 17 * 60:
        return False  # Friday after the 17:00 close
    if weekday == 6 and minutes < 17 * 60:
        return False  # Sunday before the 17:00 open
    return True


def plan(equity, instruments):
    """The full slice schedule: round-robin across legs, buys only."""
    legs = []
    for base, weight in TARGETS.items():
        legs.append((pick_symbol(instruments, base),
                     slice_notional(equity, weight)))
    orders = []
    for _ in range(SLICES_PER_LEG):
        for symbol, notional in legs:
            orders.append({"symbol": symbol, "asset_class": "fx",
                           "side": "buy", "type": "market",
                           "time_in_force": "day",  # venue takes day/gtc only
                           "notional": f"{notional:.2f}"})
    return orders


class Api:
    def __init__(self, key):
        self.key = key

    def call(self, method, path, body=None):
        # The venue drops connections often enough that one attempt is
        # not a plan. Retrying is safe: reads are reads, and every
        # order carries its client_order_id as an idempotency key, so
        # a re-sent slice can never double-fill.
        last = None
        for attempt in range(5):
            req = urllib.request.Request(
                API + path, method=method,
                data=json.dumps(body).encode() if body is not None else None,
                headers={"Authorization": f"Bearer {self.key}",
                         "Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=30) as resp:
                    return json.loads(resp.read() or b"{}")
            except urllib.error.HTTPError:
                raise  # a refused order stays refused; never re-send it
            except Exception as exc:  # disconnect / truncated chunk
                last = exc
                time.sleep(1.5 * (attempt + 1))
        raise last

    def equity(self):
        acct = self.call("GET", "/v1/account")
        for field in ("equity", "equity_usd", "net_liquidation",
                      "account_value", "balance"):
            if acct.get(field) is not None:
                return float(acct[field])
        raise KeyError(f"no equity field in account reply: {sorted(acct)}")

    def instruments(self):
        # Probe each candidate symbol on its own: the full fx list is a
        # large payload and this venue's chunked replies to it arrive
        # truncated often enough to matter; per-symbol reads are small
        # and reliable, and we only ever trade three base pairs.
        found = []
        for base in TARGETS:
            for venue in VENUES:
                symbol = base + venue
                try:
                    inst = self.call("GET", f"/v1/instruments/{symbol}")
                except Exception:
                    continue  # not listed on this venue; try the next
                if isinstance(inst, dict) and inst.get("symbol"):
                    found.append(inst)
        if not found:
            raise LookupError("no candidate fx symbols answered")
        return found


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--live", action="store_true",
                    help="actually place the slices (default: dry run)")
    ap.add_argument("--start", type=int, default=1,
                    help="first order counter value for the mf1 tag")
    ap.add_argument("--gap", type=float, default=2.0,
                    help="seconds between slices when live")
    args = ap.parse_args(argv)

    commit8 = os.environ.get("COMMIT8", "")
    key = os.environ.get("CT_API_KEY") or os.environ.get("PREDICTED_API_KEY")
    if not key:
        print("set CT_API_KEY (agent key) in the environment", file=sys.stderr)
        return 2
    api = Api(key)
    equity = api.equity()
    orders = plan(equity, api.instruments())
    print(f"equity ${equity:,.2f}; {len(orders)} long slices planned, "
          f"gross ${sum(float(o['notional']) for o in orders):,.2f}")

    if not args.live:
        for i, order in enumerate(orders):
            print("dry", tag(commit8, args.start + i), order)
        return 0
    if not market_open():
        print("market closed / rollover pause in New York; not trading",
              file=sys.stderr)
        return 3
    for i, order in enumerate(orders):
        order["client_order_id"] = tag(commit8, args.start + i)
        reply = api.call("POST", "/v1/orders", order)
        placed = reply.get("order", reply)
        print(order["client_order_id"], order["symbol"],
              order["notional"], "->", placed.get("status"),
              placed.get("id") or placed.get("order_id"))
        if i + 1 < len(orders):
            time.sleep(args.gap)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
