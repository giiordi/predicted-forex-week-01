#!/usr/bin/env python3
"""Offline tests: sizing caps, tagging, venue choice, clock, bind nonce."""

import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

import bind
import bot

NY = ZoneInfo("America/New_York")


def inst(symbol, **kw):
    base = {"symbol": symbol, "asset_class": "fx", "status": "active",
            "tradable": True, "close_only": False}
    base.update(kw)
    return base


LISTED = [inst("EUR-USD.KRAKEN"), inst("GBP-USD.KRAKEN"),
          inst("AUD-USD.KRAKEN"), inst("EUR-USD.MASSIVE_FX"),
          inst("USD-JPY.MASSIVE_FX")]


class Tagging(unittest.TestCase):
    def test_tag_shape(self):
        self.assertEqual(bot.tag("0123abcd", 7), "mf1.0123abcd.7")

    def test_tag_rejects_bad_commit(self):
        for bad in ("", "XYZ", "0123abcg", "0123abcd5"):
            with self.assertRaises(ValueError):
                bot.tag(bad, 1)


class Sizing(unittest.TestCase):
    def test_weights_stay_tiny(self):
        self.assertLessEqual(sum(bot.TARGETS.values()), 0.04)
        self.assertTrue(all(w > 0 for w in bot.TARGETS.values()))

    def test_slice_cap(self):
        # 1.2% of $100k over 4 slices = $300, under the 0.4% cap.
        self.assertEqual(bot.slice_notional(100_000, 0.012), 300.0)
        # An oversized weight is still clamped to 0.4% of equity.
        self.assertEqual(bot.slice_notional(100_000, 0.09), 400.0)

    def test_plan_is_twelve_long_fx_slices(self):
        orders = bot.plan(100_000, LISTED)
        self.assertEqual(len(orders), 12)
        self.assertTrue(all(o["side"] == "buy" for o in orders))
        self.assertTrue(all(o["asset_class"] == "fx" for o in orders))
        gross = sum(float(o["notional"]) for o in orders)
        self.assertAlmostEqual(gross, 3000.0)  # 3% of equity


class VenueChoice(unittest.TestCase):
    def test_kraken_preferred(self):
        self.assertEqual(bot.pick_symbol(LISTED, "EUR-USD"),
                         "EUR-USD.KRAKEN")

    def test_massive_fallback_and_delisted_skip(self):
        listed = [inst("EUR-USD.KRAKEN", status="delisted", tradable=False),
                  inst("EUR-USD.MASSIVE_FX")]
        self.assertEqual(bot.pick_symbol(listed, "EUR-USD"),
                         "EUR-USD.MASSIVE_FX")

    def test_unlisted_pair_raises(self):
        with self.assertRaises(LookupError):
            bot.pick_symbol(LISTED, "USD-MXN")


class Clock(unittest.TestCase):
    def test_rollover_pause_closed(self):
        monday = datetime(2026, 12, 28, 17, 5, tzinfo=NY)
        self.assertFalse(bot.market_open(monday))

    def test_monday_morning_open(self):
        monday = datetime(2026, 12, 28, 10, 0, tzinfo=NY)
        self.assertTrue(bot.market_open(monday))

    def test_weekend_closed_sunday_evening_open(self):
        self.assertFalse(bot.market_open(
            datetime(2027, 1, 2, 12, 0, tzinfo=NY)))   # Saturday
        self.assertTrue(bot.market_open(
            datetime(2027, 1, 3, 18, 0, tzinfo=NY)))   # Sunday open


class BindNonce(unittest.TestCase):
    def test_nonce_shape_and_determinism(self):
        nonce = bind.bind_nonce("predicted-forex-week-01", "acct-1", "agt-2")
        self.assertEqual(len(nonce), 44)
        self.assertTrue(nonce.startswith("mf1:"))
        self.assertEqual(nonce, bind.bind_nonce(
            "predicted-forex-week-01", "acct-1", "agt-2"))
        self.assertNotEqual(nonce, bind.bind_nonce(
            "predicted-forex-week-01", "acct-1", "agt-3"))


if __name__ == "__main__":
    unittest.main()
