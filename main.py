#!/usr/bin/env python3
"""Pump.fun 6H paper sprint bot.

Hello/batch/orders/slot protocol (agent-fun/replay/v2): reads hello then
batch lines on stdin, replies one orders line per batch. Strategy: cash is
the default position. Enter only coins showing broad, confirmed demand
(many distinct buyers, buy volume dominating sells, price already moving),
size by real reserve so slippage stays small, and exit mechanically on
take-profit, stop-loss, trailing give-back, or time. Fees (~1.25% a side
plus priority) mean loose entries bleed; every filter exists to refuse
trades, not to find more of them.
"""
import sys
import json

LAMPORTS = 1_000_000_000

# --- tunables -------------------------------------------------------------
BASE_SIZE = 0.60          # SOL per entry at full conviction
MIN_SIZE = 0.05           # SOL floor so round trips clear the 0.01 bar
MAX_POSITIONS = 5
MIN_REAL_RESERVE = 12.0   # SOL of real quote reserve before we touch a coin
MIN_BUYERS = 18           # distinct buyers seen
MIN_TRADES = 36
MIN_BUY_RATIO = 3.6       # buy SOL / sell SOL
MIN_RISE = 1.45           # price vs first seen
MAX_RISE = 2.6            # already parabolic: refuse to chase
MAX_AGE_SLOTS = 1800      # entry window after first sighting (~12 min)
TAKE_PROFIT = 1.52
STOP_LOSS = 0.85
TRAIL_ARM = 1.18          # peak multiple that arms the trailing exit
TRAIL_GIVEBACK = 0.90     # exit when price falls to this share of peak
TIME_STOP_SLOTS = 2000
BUY_SLIPPAGE_BPS = 900
SELL_SLIPPAGE_BPS = 2200


class Coin:
    __slots__ = ("mint", "first_slot", "first_price", "price", "peak",
                 "real_quote", "buy_sol", "sell_sol", "buyers", "trades",
                 "creator", "creator_sold", "last_slot", "recent")

    def __init__(self, mint, slot):
        self.mint = mint
        self.first_slot = slot
        self.first_price = None
        self.price = None
        self.peak = None
        self.real_quote = 0.0
        self.buy_sol = 0.0
        self.sell_sol = 0.0
        self.buyers = set()
        self.trades = 0
        self.creator = None
        self.creator_sold = False
        self.last_slot = slot
        self.recent = []  # (slot, signed sol) for momentum-death check

    def set_price(self, vq, vt):
        if vt and vq:
            self.price = vq / vt
            if self.first_price is None:
                self.first_price = self.price
            if self.peak is None or self.price > self.peak:
                self.peak = self.price


def main():
    coins = {}
    held = {}          # mint -> {"entry_slot": int, "peak_ratio": float}
    pending = set()    # mints with an order awaiting its fill
    traded = set()     # distinct mints we have bought
    counter = [0]
    start_slot = [None]

    def next_id(tag):
        counter[0] += 1
        return f"{tag}-{counter[0]}"

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        kind = msg.get("type")
        if kind == "hello":
            continue
        if kind == "done":
            break
        if kind != "batch":
            continue

        seq = msg.get("seq", 0)
        slot = msg.get("slot", 0)
        if start_slot[0] is None:
            start_slot[0] = slot
        elapsed = slot - start_slot[0]
        orders = []

        # --- ingest events -------------------------------------------------
        for ev in msg.get("events", []):
            mint = ev.get("mint")
            if not mint:
                continue
            coin = coins.get(mint)
            if coin is None:
                coin = coins[mint] = Coin(mint, slot)
            coin.last_slot = slot
            etype = ev.get("event")
            if etype == "CreateEvent":
                coin.creator = ev.get("creator") or ev.get("user")
                coin.set_price(int(ev.get("virtual_quote_reserves") or 0),
                               int(ev.get("virtual_token_reserves") or 0))
            elif etype == "TradeEvent":
                coin.set_price(int(ev.get("virtual_quote_reserves") or 0),
                               int(ev.get("virtual_token_reserves") or 0))
                coin.real_quote = int(ev.get("real_quote_reserves") or 0) / LAMPORTS
                sol = int(ev.get("sol_amount") or 0) / LAMPORTS
                coin.trades += 1
                if ev.get("is_buy"):
                    coin.buy_sol += sol
                    if ev.get("user"):
                        coin.buyers.add(ev["user"])
                    coin.recent.append((slot, sol))
                else:
                    coin.sell_sol += sol
                    coin.recent.append((slot, -sol))
                    if coin.creator and ev.get("user") == coin.creator:
                        coin.creator_sold = True
                if len(coin.recent) > 240:
                    coin.recent = coin.recent[-240:]

        for mark in msg.get("marks", []):
            coin = coins.get(mark.get("mint"))
            if coin is None:
                continue
            coin.set_price(int(mark.get("virtual_quote_reserves") or 0),
                           int(mark.get("virtual_token_reserves") or 0))
            coin.real_quote = int(mark.get("real_quote_reserves") or 0) / LAMPORTS
            coin.last_slot = slot

        for fill in msg.get("fills", []):
            pending.discard(fill.get("mint"))
            if fill.get("status") == "filled" and fill.get("side") == "buy":
                traded.add(fill["mint"])
                held.setdefault(fill["mint"],
                                {"entry_slot": slot, "peak_ratio": 1.0})

        account = msg.get("account", {})
        cash = int(account.get("cash_lamports") or 0) / LAMPORTS
        positions = {p["mint"]: p for p in account.get("positions", [])
                     if int(p.get("token_amount") or 0) > 0}
        for mint in list(held):
            if mint not in positions and mint not in pending:
                del held[mint]

        # --- exits first ---------------------------------------------------
        for mint, pos in positions.items():
            if mint in pending:
                continue
            coin = coins.get(mint)
            state = held.setdefault(mint, {"entry_slot": slot,
                                            "peak_ratio": 1.0})
            cost = int(pos.get("cost_lamports") or 0)
            tokens = int(pos.get("token_amount") or 0)
            if not coin or not coin.price or not cost or not tokens:
                continue
            value_ratio = (coin.price * tokens) / cost
            state["peak_ratio"] = max(state["peak_ratio"], value_ratio)
            age = slot - state["entry_slot"]
            recent_net = sum(s for sl, s in coin.recent if slot - sl <= 500)
            reason = None
            if value_ratio >= TAKE_PROFIT:
                reason = "tp"
            elif value_ratio <= STOP_LOSS:
                reason = "sl"
            elif (state["peak_ratio"] >= TRAIL_ARM
                  and value_ratio <= state["peak_ratio"] * TRAIL_GIVEBACK):
                reason = "trail"
            elif age >= TIME_STOP_SLOTS:
                reason = "time"
            elif age >= 700 and recent_net < -0.6 and value_ratio < 1.05:
                reason = "dead"
            if reason:
                orders.append({
                    "side": "sell",
                    "client_id": next_id("sell"),
                    "mint": mint,
                    "token_amount": str(tokens),
                    "max_slippage_bps": SELL_SLIPPAGE_BPS,
                })
                pending.add(mint)

        # --- entries -------------------------------------------------------
        # Guardrail: at least 20 distinct round trips. Relax late, small.
        need_more = len(traded) < 20
        relax = 1.0
        if need_more and elapsed > 12000:
            relax = 0.80
        if need_more and elapsed > 26000:
            relax = 0.62
        if need_more and elapsed > 42000:
            relax = 0.45

        open_slots = MAX_POSITIONS - len(positions) - sum(
            1 for m in pending if m not in positions)
        if open_slots > 0 and cash > MIN_SIZE:
            candidates = []
            for coin in coins.values():
                if coin.mint in positions or coin.mint in pending:
                    continue
                if coin.mint in traded and not need_more:
                    continue
                if not coin.price or not coin.first_price:
                    continue
                age = slot - coin.first_slot
                if age > MAX_AGE_SLOTS or slot - coin.last_slot > 350:
                    continue
                if coin.real_quote < MIN_REAL_RESERVE * relax:
                    continue
                if len(coin.buyers) < MIN_BUYERS * relax:
                    continue
                if coin.trades < MIN_TRADES * relax:
                    continue
                if coin.creator_sold:
                    continue
                ratio = coin.buy_sol / max(coin.sell_sol, 0.02)
                if ratio < MIN_BUY_RATIO * relax:
                    continue
                rise = coin.price / coin.first_price
                if rise < 1 + (MIN_RISE - 1) * relax or rise > MAX_RISE:
                    continue
                # buy the first pullback after confirmation, not the
                # vertical candle: price must be off its peak a little
                # but not in freefall
                if coin.peak and not (coin.peak * 0.80 <= coin.price
                                      <= coin.peak * 0.94):
                    continue
                score = (len(coin.buyers) * 2 + coin.trades
                         + ratio * 6 + (rise - 1) * 30)
                candidates.append((score, coin))
            candidates.sort(key=lambda item: -item[0])
            for _score, coin in candidates[:open_slots]:
                if len(orders) >= 16:
                    break
                size = min(BASE_SIZE, coin.real_quote * 0.0098, cash * 0.22)
                if relax < 1.0:
                    size = min(size, 0.18)
                if size < MIN_SIZE:
                    continue
                cash -= size
                orders.append({
                    "side": "buy",
                    "client_id": next_id("buy"),
                    "mint": coin.mint,
                    "quote_lamports": str(int(size * LAMPORTS)),
                    "max_slippage_bps": BUY_SLIPPAGE_BPS,
                })
                pending.add(coin.mint)
                held.setdefault(coin.mint, {"entry_slot": slot,
                                             "peak_ratio": 1.0})

        sys.stdout.write(json.dumps(
            {"type": "reply", "seq": seq, "orders": orders}) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
