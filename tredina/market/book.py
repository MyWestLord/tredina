"""L2 order book snapshot and the depth math TREDI trades on."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

Level = tuple[float, float]  # (price, quantity)


@dataclass
class OrderBook:
    symbol: str
    bids: list[Level] = field(default_factory=list)  # best (highest) first
    asks: list[Level] = field(default_factory=list)  # best (lowest) first
    ts: float = 0.0

    @property
    def best_bid(self) -> float:
        return self.bids[0][0]

    @property
    def best_ask(self) -> float:
        return self.asks[0][0]

    @property
    def mid(self) -> float:
        return (self.best_bid + self.best_ask) / 2

    @property
    def spread(self) -> float:
        return self.best_ask - self.best_bid

    @property
    def spread_bps(self) -> float:
        return self.spread / self.mid * 1e4

    def bid_share(self, levels: int = 30, decay: float = 12.0) -> float:
        """Share of resting size on the bid side, 0..1 (0.5 = balanced).

        Levels closer to the touch matter more: each level i is weighted by
        exp(-i / decay). With decay=inf every level counts the same.
        """
        b = a = 0.0
        for i, (_, q) in enumerate(self.bids[:levels]):
            b += q * math.exp(-i / decay)
        for i, (_, q) in enumerate(self.asks[:levels]):
            a += q * math.exp(-i / decay)
        if b + a == 0:
            return 0.5
        return b / (b + a)

    def depth_notional(self, side: str, levels: int = 30) -> float:
        book = self.bids if side == "bid" else self.asks
        return sum(p * q for p, q in book[:levels])

    def fill_price(self, side: str, qty: float) -> float:
        """Average price for a market order of `qty` walking the book."""
        book = self.asks if side == "buy" else self.bids
        left, cost = qty, 0.0
        for p, q in book:
            take = min(left, q)
            cost += take * p
            left -= take
            if left <= 1e-12:
                return cost / qty
        # book exhausted: price the remainder 0.5% through the last level
        last = book[-1][0] * (1.005 if side == "buy" else 0.995)
        cost += left * last
        return cost / qty
