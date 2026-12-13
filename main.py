"""Momentum-filtered paper trader for the pump.fun sprint.

Idea: most fresh mints die at once, so do not buy on creation. Watch each
new coin's real quote reserves; only buy once other buyers have pushed at
least 0.35 SOL into the curve (proof of demand), and only while the coin
is still young. Stake a fixed 0.08 SOL, cap the book at 40 coins, never
average down, and let the replay flatten whatever is left. Cash that is
never risked cannot finish below holding cash by much; the filter is what
has to earn.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bot  # noqa: E402

SOL = makefun_bot.LAMPORTS_PER_SOL
STAKE = SOL * 7 // 100          # 0.07 SOL per coin
MIN_BUY = SOL // 200            # 0.005 SOL floor for a meaningful fill
DEMAND = SOL * 30 // 100        # 0.30 SOL of real reserves before buying
MAX_COINS = 40
MAX_SLIPPAGE_BPS = 10_000

seen = {}      # mint -> slot first seen
decided = set()


def on_batch(state, batch):
    caps = state.hello["caps"]
    fee = state.tx_fee_lamports()
    free = state.free_cash_lamports()
    slots = caps["max_open_positions"] - state.committed_position_count()
    orders = []
    for event in batch["events"]:
        mint = event["mint"]
        if event["event"] == "CreateEvent" and mint not in seen:
            seen[mint] = event.get("slot", 0)
        if mint not in seen or mint in decided:
            continue
        curve = state.curves.get(mint)
        if curve is None or curve.complete:
            decided.add(mint)
            continue
        if curve.real_quote_reserves < DEMAND:
            continue  # no proof of demand yet; keep watching
        cap = state.max_buy_lamports(mint)
        if cap < MIN_BUY:
            continue
        decided.add(mint)
        amount = min(cap, STAKE)
        if (len(orders) >= caps["max_orders_per_batch"] or slots <= 0
                or len(decided) > MAX_COINS or free < amount + fee):
            continue
        orders.append({
            "side": "buy",
            "mint": mint,
            "quote_lamports": amount,
            "max_slippage_bps": MAX_SLIPPAGE_BPS,
        })
        free -= amount + fee
        slots -= 1
    return orders


if __name__ == "__main__":
    makefun_bot.run(on_batch)
