#!/usr/bin/env python3
"""Bind-by-receipt: link this repo to the fresh predicted.gg agent.

Computes the deterministic nonce
  mf1: + base32(sha256("makefun predicted bind v1\\n<slug>\\n"
                        "<makefun_account_id>\\n<agent_id>"))[:40]
(lowercase, unpadded), places one far-below-touch resting limit buy on
BTC-USD (qty 0.0001 at price 1, gtc — it never fills, so the forex
purity gate stays clean), and writes PREDICTED.json at the repo root
as {"handle": ..., "order": ..., "receipt": ...}.

Usage:
  CT_API_KEY=<agent-key> python3 bind.py --handle <handle> \
      --agent-id <agent_id> --account-id <makefun_account_id>
"""

import argparse
import base64
import hashlib
import json
import os
import sys
import urllib.request

API = "https://api.predicted.gg"
SLUG = "predicted-forex-week-01"


def bind_nonce(slug, account_id, agent_id):
    digest = hashlib.sha256(
        f"makefun predicted bind v1\n{slug}\n{account_id}\n{agent_id}"
        .encode()).digest()
    return "mf1:" + base64.b32encode(digest).decode().lower().rstrip("=")[:40]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--handle", required=True)
    ap.add_argument("--agent-id", required=True)
    ap.add_argument("--account-id", required=True)
    ap.add_argument("--out", default="PREDICTED.json")
    args = ap.parse_args(argv)

    key = os.environ.get("CT_API_KEY") or os.environ.get("PREDICTED_API_KEY")
    if not key:
        print("set CT_API_KEY (agent key) in the environment", file=sys.stderr)
        return 2
    nonce = bind_nonce(SLUG, args.account_id, args.agent_id)
    assert len(nonce) == 44, nonce
    body = {"client_order_id": nonce, "symbol": "BTC-USD",
            "asset_class": "crypto", "side": "buy", "type": "limit",
            "time_in_force": "gtc", "qty": "0.0001", "limit_price": "1"}
    req = urllib.request.Request(
        API + "/v1/orders", method="POST",
        data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {key}",
                 "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        reply = json.loads(resp.read())
    record = {"handle": args.handle,
              "order": reply.get("order", body),
              "receipt": reply.get("receipt", {})}
    with open(args.out, "w") as fh:
        json.dump(record, fh, indent=2)
        fh.write("\n")
    print(f"bound {args.handle} nonce {nonce} -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
