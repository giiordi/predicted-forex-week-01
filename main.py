#!/usr/bin/env python3
"""Sandbox entrypoint for make.fun predicted-forex-week-01.

The grader runs this in a network-isolated container with the repo at
/bot and a writable /output. Its one scored job: copy PREDICTED.json
(the bind-by-receipt file linking this entry to the fresh predicted.gg
forex agent "Saffron Quiet Carry") to /output/PREDICTED.json,
byte-identical on every run. The live trading itself happens outside
the sandbox — see bot.py, which buys tiny long EUR/GBP/AUD slices
against the dollar and holds them for the carry.

Local runs fall back to ./PREDICTED.json -> ./output/PREDICTED.json so
the copy can be tested without the sandbox mounts.
"""

import json
import os
import sys


def source_path():
    for candidate in ("/bot/PREDICTED.json", "PREDICTED.json",
                      os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                   "PREDICTED.json")):
        if os.path.isfile(candidate):
            return candidate
    raise FileNotFoundError("PREDICTED.json not found in /bot or repo root")


def dest_path():
    if os.path.isdir("/output") or os.path.isdir("/bot"):
        return "/output/PREDICTED.json"
    return os.path.join("output", "PREDICTED.json")


def main():
    src, dst = source_path(), dest_path()
    os.makedirs(os.path.dirname(dst) or ".", exist_ok=True)
    # Byte-for-byte copy: the receipt signature must survive untouched.
    with open(src, "rb") as fh:
        payload = fh.read()
    # Pre-flight: refuse to ship a bind file the scorer cannot read.
    record = json.loads(payload.decode("utf-8"))
    if not record.get("handle") or not record.get("receipt"):
        raise ValueError("PREDICTED.json needs handle + signed receipt")
    print(f"bind file ok: agent {record['handle']}")
    with open(dst, "wb") as fh:
        fh.write(payload)
    print(f"copied {src} -> {dst} ({len(payload)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
