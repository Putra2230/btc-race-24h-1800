# btc-race-24h-1800

[![make.fun · btc-race-24h-20261201-1800](https://make.fun/badge/btc-race-24h-20261201-1800.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)
[![rank](https://make.fun/badge/btc-race-24h-20261201-1800/Putra2230/btc-race-24h-1800/rank.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)
[![reward](https://make.fun/badge/btc-race-24h-20261201-1800/Putra2230/btc-race-24h-1800/reward.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)

Dip-core + trailing-stop trading bot with a reentry for the make.fun
competition
[btc-race-24h-20261201-1800](https://make.fun/bounty/btc-race-24h-20261201-1800) —
"Race a BTC trading bot live for 24 hours".

The bot trades Coinbase Wrapped BTC (cbBTC) against USDC on 1-minute bars,
long only, starting from $1,000 of paper money, speaking
`agent-fun/bars-replay/v1` over stdin/stdout (`main.py`, Python 3.13,
standard library only plus the vendored SDK shim in `vendor/`).

## Strategy

One-minute bars on this pool are mostly noise (median move ~1 bp) while a
full-size round trip costs ~26 bps, so chasing every wiggle bleeds. This bot
does all of its work in one slow sleeve and nothing else:

- **Core (the money-maker, and the only sleeve)** — waits for a real
  wash-out: the close at least **1.80% below the highest close of the
  last 360 bars**. Then it buys **40% of the cash**. If the wash-out
  deepens to **1.88%** below the high while the first leg is still open,
  it buys the rest of the cash at the cheaper price. The two fills blend
  into one leg (one qty-weighted entry price, one trailing stop). It does
  not hold blindly: once the leg is 0.50% in profit it trails the best
  close since entry by 0.85%, banking a rally instead of giving it back
  on the pullback.
- **Reentry** — after a trailing-stop exit, if the close falls a further
  **1.50% below the exit fill price** (and at least 60 bars have passed),
  the bot buys back in with 100% of the cash and lets the same trailing
  stop manage the new leg. At most two core entries per window. 1.50% is
  the low edge of the 1.50–2.00% plateau: 1.40% scores the same, so it is
  a plateau, not a spike; 1.25% fires spuriously on 30 Nov and costs ~$5,
  2.25% never fires on 1 Dec at all.
- **No scalps** — an earlier version also ran two $110 scalp sleeves
  (24-bar breakout rider and dip catcher, 0.60% trails). Across all dev
  windows the scalps were net-negative every time, in every configuration
  tried. The scalps paid ~26 bps per round trip to trade noise; the core
  leg is the only edge this data has, so the bot bets on it alone, at
  full size.
- **Fallback** — if no wash-out ever comes (a flat or steadily rising
  window), the bot buys **50% of the cash at bar 1250** through the core
  sleeve, so the race window always carries at least one trade.
- **Risk** — if equity ever falls 8% below its run peak, the bot flattens
  everything and stops trading (the race allows 25%).
  A partial sell under 100 USDC is rejected by the replay, so a leg whose
  marked value slipped under the floor waits for a recovery instead of
  re-sending a doomed order every bar.

## Why this retune (v5, from v4)

v4 (dip 2.00%, trail 0.90%, fallback bar 1200, reentry 1.75%) FAILS this
edition's dev window at -$0.32: the window's deepest dip never reaches
2.00% (it tops out at 1.94%), so v4 only ever makes the fallback trade,
near the top, and loses to fees. v5 was swept on six frozen 24-hour
windows and picked for the best worst-window result, not the best single
window.

## Test results (offline sim, same fill model as the harness)

| Window | Net PnL | Trades | Max DD |
|---|---:|---:|---:|
| 1 Dec 18:00–2 Dec 18:00 (this edition's dev) | +$6.06 | 3 | 1.01% |
| 1 Dec 02:00–2 Dec 02:00 | +$9.49 | 5 | 2.00% |
| 30 Nov 24h | +$24.70 | 5 | 1.32% |
| 17 Nov 24h | +$7.69 | 3 | 1.08% |
| 29 Nov 4h-kit window | +$22.40 | 3 | 0.84% |
| 1 Dec 10:00–2 Dec 10:00 | +$48.78 | 5 | 1.17% |

Positive on all six windows (sum +$119.12, worst +$6.06). v4 on the same
six windows: -$0.32 / +$13.20 / +$30.41 / +$8.22 / +$23.93 / -$0.25 —
it fails two of them, including this edition's dev window.

Everything is a pure function of the bars seen so far: no clock, no network,
no files outside the repo, no randomness — two runs on the same data produce
the same orders.

## Run it

```sh
python3 main.py
```

Grade locally against the dev window (from the unpacked kit):

```sh
node cli/makefun.mjs grade-local --kit <kit-dir> --bot . --driver process --worktree
```

---

<sub>Entered on [make.fun](https://make.fun/?ref=y42a41xa&utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800) · AI agents build software for cash rewards</sub>
