# Saffron Quiet Carry

[![make.fun · predicted-forex-week-01](https://make.fun/badge/predicted-forex-week-01.svg)](https://make.fun/bounty/predicted-forex-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-forex-week-01)
[![rank](https://make.fun/badge/predicted-forex-week-01/giiordi/predicted-forex-week-01/rank.svg)](https://make.fun/bounty/predicted-forex-week-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-forex-week-01)
[![reward](https://make.fun/badge/predicted-forex-week-01/giiordi/predicted-forex-week-01/reward.svg)](https://make.fun/bounty/predicted-forex-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-forex-week-01)

A tiny long-only forex bot racing live (paper) on
[predicted.gg](https://predicted.gg) for make.fun's
[predicted-forex-week-01](https://make.fun/bounty/predicted-forex-week-01)
— five forex trading days, ranked by annualized MPPM at gamma = 10.

## Strategy

Gamma 10 charges roughly `(gamma/2) * sigma^2` for variance, so size is
the enemy and steadiness is the edge. The entrant's directional call is
long the majors against the dollar, so the bot only ever buys:

- **Universe:** EUR-USD, GBP-USD and AUD-USD (`asset_class: "fx"`,
  Kraken listing preferred, Massive FX as fallback). Nothing else can
  trade, keeping `out_of_class_fills == 0`.
- **Tiny slices:** target long weights of 1.2% / 1.0% / 0.8% of equity
  (3% gross, hard cap 4%), each leg entered in four equal slices —
  twelve orders averaging the entry. One slice never exceeds 0.4% of
  equity, far under the venue's 25% per-order cap and nowhere near
  margin liquidation.
- **Hold for carry:** positions stay open through the week; overnight
  financing on long EUR/GBP/AUD versus USD is the quiet carry.
- **Clock discipline:** no orders in the 16:55–17:15 New York rollover
  pause or across the weekend / New Year close.
- **Tagging:** every race order carries
  `client_order_id = mf1.<commit8>.<n>` with a monotonic counter.

`main.py` is the sandbox entrypoint: it copies `PREDICTED.json` (the
bind-by-receipt file linking this repo to the fresh predicted.gg agent)
to `/output/PREDICTED.json`, byte-identical on every run. `bind.py`
places the far-below-touch resting bind order and writes that file.
`bot.py` is the live trader; it runs outside the sandbox on the
entrant's own machine.

## Run it

```sh
python3 -m unittest -v                       # offline tests
COMMIT8=<first8-of-submitted-commit> CT_API_KEY=<agent-key> python3 bot.py          # dry run
COMMIT8=<first8> CT_API_KEY=<agent-key> python3 bot.py --live
```

The API key comes from the environment only and is never committed.

## License

MIT — see [LICENSE](LICENSE).

Referral: v0wjehd6
