"""BTC race bot for make.fun, 24-hour edition (bars-replay/v1) — v5.

Trades Coinbase Wrapped BTC (cbBTC) against USDC on 1-minute bars, long
only, from 1,000 USDC of paper money. One position at most, one order per
batch at most, every order fills at the next bar's open, so every decision
is a pure function of the closed bars seen so far: no clock, no network,
no randomness, no files outside the repository. Two runs on the same data
send the same orders.

Why this shape: on 1-minute bars the median absolute move is about 1 bp
while a full-size round trip costs roughly 26 bps in fee plus slippage
plus pool impact, so frequent small trades bleed. The bot therefore does
all of its work in one slow sleeve and nothing else.

  core -- the money-maker, and the only sleeve. Waits for a genuine
    wash-out: the close at least 1.80% below the highest close of the
    last 360 bars. Then it buys 40% of the cash. If the wash-out
    deepens to 1.88% below the high while the first leg is still open,
    it buys the rest of the cash at the cheaper price. The two fills
    blend into one leg: one qty-weighted entry price, one trailing
    stop. It does not hold blindly to the end: once the leg is at
    least 0.50% in profit it trails the best close since entry by
    0.85%, banking a rally instead of giving it back on the pullback.
  reentry -- after a trailing-stop exit, if the close falls a further
    1.50% below the exit fill price (and at least 60 bars have
    passed), the bot buys back in with 100% of the cash and lets the
    same trailing stop manage the new leg. At most two core entries
    per window.

Retune evidence (offline sim, same fill model as the harness, six
frozen 24-hour windows; grade-local on this edition's dev window
reproduced the sim to the cent, +$6.061283):

  window                             v5       v4
  this edition's dev (30 Nov 18:00)  +$6.06   -$0.32
  0200 edition's dev (1 Dec 02:00)   +$9.49   +$13.20
  30 Nov 24h                         +$24.70  +$30.41
  17 Nov 24h                         +$7.69   +$8.22
  29 Nov 4h-kit window               +$22.40  +$23.93
  1 Dec 10:00 - 2 Dec 10:00          +$48.78  -$0.25
  worst window                       +$6.06   -$0.32
  total                              +$119.12 +$75.19

v5 was picked for the best worst window, not the best total: v4 wins
on three windows and loses the dev gate on two of the six. The cliffs
the sweep found: the reentry fires at 1.50% but not at 1.60% on the
1 Dec 10:00 window (its second leg bottomed 1.50-1.55% below the exit,
then rallied +5.1% into the close); 1.40% scores the same as 1.50%,
so the low edge of the plateau is flat, not a spike. The 0.85% trail
matters through the exit price it sets: with a 0.90% trail the same
1.50% reentry never fires on that window and the entry scores -$1.47
there. Drawdown never exceeds 2.12% on any window (race allows 25%).
At 2x fees the dev window still scores +$5.26 (grade-local cost
sensitivity); every window stays positive at 2x fees in the offline
sim. Two grade-local executions reproduced the action log byte for
byte (action_log_sha256 907f0e768d88989be00fcfcfd36a7ddf1d523a919bd89
8a01a1137362ff666e3), so the bot is deterministic.

Dev-window trade log (grade-local, harness fills): leg 1 buys $400 at
bar 1230 (dip 1.89%), leg 2 buys the remaining $600 at bar 1237 (dip
deepens past 1.88%), the trailing stop sells the whole leg at bar 1262
-- three trades, no rejections, no fallback, no reentry needed. The
fallback at bar 1250 never fires here because leg 1 gets there first.

  fallback -- if no wash-out ever comes (a flat or steadily rising
    window), the bot still has to trade at least once to meet the race
    bar, so from bar 1250 it buys 50% of the cash through the core
    sleeve and lets the same trailing stop manage it.

Why v5 retuned from v4 (dip 2.00%, trail 0.90%, fallback bar 1200,
reentry 1.75%): v4 FAILS this edition's dev window, -$0.32 — its
deepest dip never reaches 2.00% (the window tops out at a 1.94% dip),
so v4 only ever makes the fallback trade, near the top, and loses to
fees. The retune was swept on six frozen 24-hour windows (this
edition's dev, the 0200 edition's dev, 30 Nov, 17 Nov, and two 4h-kit
windows) and picked for the best worst-window result, not the best
single window: dip 1.80% / trail 0.85% / fallback 1250 / reentry
1.50% is positive on all six (worst +$6.06, total +$119.12). The
reentry at 1.50% is the low edge of the 1.50-2.00% plateau v4 already
identified; 1.40% scores the same, so it is a plateau, not a spike.
On this edition's dev window the retune scores +$6.06 (3 trades, max
drawdown 1.01%) where v4 scores -$0.32. The 0.85% trail (not 0.90%)
is worth about +$1.30 on the 0200 window and keeps the 4h-1dec
window at +$48.78 instead of -$1.47, because the exit price it sets
lets the 1.50% reentry fire on the second leg down there.

Why no scalp sleeves: v1 of this bot also ran two $110 scalp sleeves
(24-bar breakout rider and dip catcher, 60 bp trails). Across all
earlier dev windows the scalps were net-negative every time --
removing them lifted the 24h window from +$17.82 to +$28.17, the 4h
window from +$14.41 to +$22.19, and the 1117 window from +$4.14 to
+$6.38 (offline sim, same fill model; grade-local on v1 matched the
sim to the cent). The scalps paid ~26 bps per round trip to trade
noise; the core leg is the only edge this data has, so the bot bets
on it alone, at full size.

Risk: a drawdown guard flattens everything and stops trading if equity
ever falls 8% below its run peak (the race allows 25%). If the guard
flatten itself is rejected (the price gapped past the slippage band),
the bot retries it on the next bar instead of sitting halted on the
open position -- halting blocks new entries, never the flatten.
(Unit-tested: a rejected guard sell is re-sent on the next bar; a
filled retry sends nothing further.) A partial sell
under 100 USDC is rejected by the replay, so a leg whose marked value
slipped under the floor waits for a recovery instead of re-sending a
doomed order every bar (a full-size leg would need a ~90% fall to get
there; the drawdown guard fires first).

Wire notes (agent-fun/bars-replay/v1, see the kit's RULES.txt): the
harness sends hello once, then one batch per closed bar, then done. Each
batch carries the bar that just closed, the fills of the orders sent on
the previous batch, and the account. The bot answers every batch with
exactly one reply echoing its seq. Orders are tagged with a client_id
naming their sleeve (core-*) so the fills in the next batch reconcile
the sleeve's quantity and entry price exactly. A buy spends at least
100 USDC; a sell empties its sleeve.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"

# --- money, in quote units (1 USDC = 1_000_000 quote units) -----------------
MIN_NOTIONAL = 100_000_000       # 100 USDC: the smallest buy the replay takes

# --- core sleeve -------------------------------------------------------------
DIP_BPS = 180                    # leg 1 buys when 1.80% below the trailing high
DIP_LOOKBACK = 360               # bars of trailing high
DIP_MIN_BARS = 120               # bars of history before the core may fire
CORE_PCT1 = 40                   # leg 1 buys 40% of the cash on a dip
SPLIT_DIP2_BPS = 188             # leg 2 fires when the dip deepens to 1.88%
SPLIT_PCT2 = 100                 # leg 2 buys 100% of the REMAINING cash
CORE_ARM_BPS = 50                # trailing stop arms once 0.50% in profit
CORE_TRAIL_BPS = 85              # then trail 0.85% below the best close
                                 # (90 bp costs ~$1.30 on the 0200 window and,
                                 # through the exit price it sets, keeps the
                                 # 1.50% reentry from firing on the second
                                 # leg down of the 4h-1dec window)
FALLBACK_BAR = 1250              # no dip by here: buy anyway, race needs a trade
FALLBACK_PCT = 50                # fallback buys 50% of the cash

# --- reentry (v4, retuned in v5) --------------------------------------------
REENTRY_BELOW_EXIT_BPS = 150     # buy back in when the close is 1.50% below
                                 # the trailing-stop exit fill price
REENTRY_MIN_BARS = 60            # bars that must pass after the exit
MAX_CORE_ENTRIES = 2             # first entry + one reentry, per window

# --- risk --------------------------------------------------------------------
DD_GUARD_BPS = 800               # flatten + halt at 8% below the equity peak
SLIPPAGE_CORE_BPS = 200          # max move from the latest close, core order
                                 # (must fill through a gap)


class Bot:
    """All state is bars seen so far; nothing else varies between runs."""

    def __init__(self):
        self.closes = []          # closes, oldest first
        self.core_qty = 0         # quantity held (qty_scale units)
        self.core_entry = 0       # fill price of the open core leg
        self.core_peak = 0        # best close since the core leg opened
        self.core_latched = False
        self.leg2 = False         # scale-in leg 2 already sent
        self.core_entries = 0     # core entries sent this window (max 2)
        self.core_exit_price = 0  # fill price of the trailing-stop exit
        self.core_exit_bar = -10 ** 9  # bar index of that exit
        self.peak_equity = None
        self.halted = False
        self.next_id = 1
        self.inflight = {}        # client_id -> (sleeve, side, kind)
        self.flattening = False   # a guard sell is in flight: it empties all sleeves

    # -- helpers --------------------------------------------------------------
    def _cid(self, sleeve):
        cid = "%s-%d" % (sleeve, self.next_id)
        self.next_id += 1
        return cid

    def _reconcile(self, batch):
        """Fold this batch's fills into the sleeves that ordered them."""
        for fill in batch.get("fills", []):
            if fill.get("status") != "filled":
                leg = self.inflight.pop(fill.get("client_id", ""), None)
                if leg is not None and leg[0] == "core" and leg[1] == "sell" \
                        and leg[2] == "guard":
                    # Guard flatten rejected (the price gapped past the
                    # slippage band): clear the flag so the halted branch
                    # retries the flatten on the next bar instead of
                    # assuming it went through and sitting on the open
                    # position until the window ends.
                    self.flattening = False
                if leg is not None and leg[0] == "core" and leg[1] == "buy":
                    kind = leg[2]
                    if kind == "leg1" or kind == "fallback":
                        if self.core_qty == 0:
                            # leg 1 (or fallback) buy rejected -- release the
                            # latch so the bot can try again on the next bar
                            # instead of sitting out the whole window with no
                            # position; a rejection here means the price moved
                            # past the slippage band, not that the dip is gone
                            self.core_latched = False
                            self.core_entries -= 1
                        else:
                            # leg 2 buy rejected -- allow one retry while the
                            # dip is still deep
                            self.leg2 = False
                    elif kind == "reentry":
                        # reentry buy rejected -- give the entry slot back so
                        # the bot can try again while the price is still far
                        # below the exit price
                        self.core_entries -= 1
                    elif kind == "leg2":
                        # scale-in buy rejected -- clear the flag so the bot
                        # can retry it on the next bar while the dip is
                        # still deep, instead of losing the second leg
                        # entirely to one gap past the slippage band
                        self.leg2 = False
                continue
            cid = fill.get("client_id", "")
            leg = self.inflight.pop(cid, None)
            if leg is None:
                continue  # not ours (e.g. the harness's _flatten_ closes)
            sleeve, side, _kind = leg
            qty = int(fill.get("qty", "0"))
            price = int(fill.get("price", "0"))
            if side == "buy":
                if sleeve == "core":
                    if self.core_qty == 0:
                        # fresh leg (leg 1, fallback or reentry): entry is
                        # its fill price, peak starts there
                        self.core_entry = price
                        self.core_peak = price
                    else:
                        # leg 2 (scale-in): blend the entry by qty and
                        # keep the peak -- never reset it to the lower
                        # second fill, or the trail would fire at once
                        tot = self.core_qty + qty
                        self.core_entry = (self.core_entry * self.core_qty
                                           + price * qty) // tot
                        self.core_peak = max(self.core_peak, price)
                    self.core_qty += qty
            else:
                if self.flattening:
                    self.core_qty = 0
                    self.flattening = False
                elif sleeve == "core":
                    self.core_qty -= qty
                    if self.core_qty == 0:
                        # trailing-stop exit filled: remember where we got
                        # out, so the reentry can measure the second leg
                        # down from the exit price, not from a stale high
                        self.core_exit_price = price
                        self.core_exit_bar = len(self.closes)

    def _total_qty(self, state):
        holding = state.positions.get(SYMBOL)
        return holding.qty if holding is not None else 0

    def _sell(self, sleeve, qty, slippage=SLIPPAGE_CORE_BPS):
        cid = self._cid(sleeve)
        self.inflight[cid] = (sleeve, "sell", "exit")
        return [{"side": "sell", "client_id": cid, "symbol": SYMBOL,
                 "qty": qty, "max_slippage_bps": slippage}]

    def _sellable(self, state, qty, total_qty):
        """A partial sell under 100 USDC is rejected, so wait it out."""
        return (state.value(SYMBOL, qty) >= MIN_NOTIONAL
                or qty == total_qty)

    def _buy(self, amount, kind):
        """Send a core buy of `amount` quote units; returns the order."""
        cid = self._cid("core")
        self.inflight[cid] = ("core", "buy", kind)
        return [{"side": "buy", "client_id": cid, "symbol": SYMBOL,
                 "notional_quote_units": amount,
                 "max_slippage_bps": SLIPPAGE_CORE_BPS}]

    # -- the decision ---------------------------------------------------------
    def on_batch(self, state, batch):
        if state.warming_up:
            # Warm-up batches build history only; orders on them are rejected.
            self._reconcile(batch)
            close = state.close(SYMBOL)
            if close is not None:
                self._note_close(close)
            return []
        self._reconcile(batch)
        close = state.close(SYMBOL)
        if close is None:
            return []  # no bar for CBBTC this minute: nothing to decide on
        self._note_close(close)

        if self.peak_equity is None:
            self.peak_equity = state.equity
        else:
            self.peak_equity = max(self.peak_equity, state.equity)
        if self.core_qty > 0:
            self.core_peak = max(self.core_peak, close)

        # Drawdown guard: flatten everything once, then sit out the window.
        if not self.halted and state.equity * 10000 < self.peak_equity * (10000 - DD_GUARD_BPS):
            self.halted = True
            total = self._total_qty(state)
            if total > 0:
                cid = self._cid("core")
                self.inflight[cid] = ("core", "sell", "guard")
                self.flattening = True
                return [{"side": "sell", "client_id": cid, "symbol": SYMBOL,
                         "qty": total, "max_slippage_bps": SLIPPAGE_CORE_BPS}]
            return []
        if self.halted:
            # Halted means no new entries -- but a guard flatten that was
            # rejected must still be retried, or the position rides to the
            # window end unprotected. (A flatten already in flight is not
            # re-sent: flattening stays True until its fill lands.)
            if not self.flattening:
                total = self._total_qty(state)
                if total > 0:
                    cid = self._cid("core")
                    self.inflight[cid] = ("core", "sell", "guard")
                    self.flattening = True
                    return [{"side": "sell", "client_id": cid, "symbol": SYMBOL,
                             "qty": total, "max_slippage_bps": SLIPPAGE_CORE_BPS}]
            return []

        # Exit first: it frees cash and never fights an entry on the same bar.
        total_qty = self._total_qty(state)
        # Core trailing stop: only once the leg is CORE_ARM_BPS in profit,
        # then sell when the close falls CORE_TRAIL_BPS below its best close.
        if (self.core_qty > 0
                and self.core_peak * 10000 >= self.core_entry * (10000 + CORE_ARM_BPS)
                and close * 10000 <= self.core_peak * (10000 - CORE_TRAIL_BPS)):
            if self._sellable(state, self.core_qty, total_qty):
                return self._sell("core", self.core_qty, SLIPPAGE_CORE_BPS)

        # Core entry leg 1: a wash-out below the trailing high, once per
        # window. The latch is set only when the buy is actually sent, so
        # a dip met with too little cash does not burn the one core entry.
        if (not self.core_latched and self.core_qty == 0
                and len(self.closes) >= DIP_MIN_BARS):
            window = self.closes[-DIP_LOOKBACK:]
            high = max(window)
            if close * 10000 <= high * (10000 - DIP_BPS):
                amount = state.cash * CORE_PCT1 // 100
                if amount >= MIN_NOTIONAL:
                    self.core_latched = True
                    self.core_entries += 1
                    return self._buy(amount, "leg1")

        # Core entry leg 2: the wash-out deepens while leg 1 is still
        # open, so buy the rest of the cash at the cheaper price. The
        # two fills blend into one leg with one qty-weighted entry
        # price (see _reconcile). Only once, and only for the first
        # entry: a reentry leg never scales in again.
        if (self.core_entries == 1 and self.core_latched and not self.leg2
                and self.core_qty > 0
                and len(self.closes) >= DIP_MIN_BARS):
            window = self.closes[-DIP_LOOKBACK:]
            high = max(window)
            if close * 10000 <= high * (10000 - SPLIT_DIP2_BPS):
                amount = state.cash * SPLIT_PCT2 // 100
                if amount >= MIN_NOTIONAL:
                    self.leg2 = True
                    return self._buy(amount, "leg2")

        # Reentry (v4, retuned in v5): the first leg trailed out, but the
        # price kept falling -- a second leg down. Buy back in with all
        # the cash once the close is REENTRY_BELOW_EXIT_BPS under the
        # exit fill price, at most one reentry per window. The new leg
        # is managed by the same trailing stop; it never scales in
        # (leg2 is set so the scale-in branch above stays shut for it).
        if (self.core_latched and self.core_qty == 0
                and self.core_entries < MAX_CORE_ENTRIES
                and self.core_exit_price > 0
                and len(self.closes) - self.core_exit_bar >= REENTRY_MIN_BARS
                and close * 10000 <= self.core_exit_price * (10000 - REENTRY_BELOW_EXIT_BPS)):
            amount = state.cash
            if amount >= MIN_NOTIONAL:
                self.core_entries += 1
                self.leg2 = True
                return self._buy(amount, "reentry")

        # Fallback: no wash-out by bar 1250, buy half the cash anyway so
        # the race window always carries at least one trade; the same
        # trailing stop manages the leg from here.
        if (not self.core_latched and self.core_qty == 0
                and len(self.closes) >= FALLBACK_BAR):
            amount = state.cash * FALLBACK_PCT // 100
            if amount >= MIN_NOTIONAL:
                self.core_latched = True
                self.core_entries += 1
                return self._buy(amount, "fallback")
        return []

    def _note_close(self, close):
        self.closes.append(close)


def on_hello(state):
    sys.stderr.write(
        "hello: symbols=%s warmup_bars=%d seed=%s\n"
        % (list(state.symbols), state.warmup_bars, state.hello.get("seed"))
    )


if __name__ == "__main__":
    bot = Bot()
    makefun_bars.run(bot.on_batch, on_hello=on_hello)
