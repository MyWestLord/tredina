"""Deterministic synthetic market with full 30-level books.

Honest note: this market is a toy. Each coin's price is a slow random-walk
trend plus a mean-reverting stretch, and resting liquidity leans against the
stretch (bids pile up when price is pushed down, asks pile up when it is
pushed up). That planted relationship is exactly what TREDINA's signal looks
for, so the strategy has an edge *here by construction*. Real markets are not
this polite. Use the simulator to see how the machine behaves, not to
estimate what it would earn.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass

from .book import OrderBook

DEFAULT_COINS = {
    # symbol: (start price, tick size, notional per level in USD)
    "BTC": (48210.0, 0.1, 90_000),
    "ETH": (1476.2, 0.01, 55_000),
    "SOL": (59.62, 0.001, 30_000),
    "XRP": (0.7963, 0.0001, 20_000),
}


@dataclass
class _CoinState:
    symbol: str
    tick: float
    level_usd: float
    trend: float  # log price of the slow trend
    x: float = 0.0  # mean-reverting stretch (log)
    lean: float = 0.0  # smoothed liquidity lean, -1..1
    open_px: float = 0.0


class SimMarket:
    """Steps every coin by `dt` seconds and hands back fresh order books."""

    levels = 30

    def __init__(
        self,
        symbols: list[str] | None = None,
        seed: int = 7,
        dt: float = 0.25,
        reversion_halflife_s: float = 35.0,
        stretch_vol: float = 0.0016,
        trend_vol_per_sqrt_s: float = 0.00035,
        lean_strength: float = 0.10,
        lean_noise: float = 0.12,
    ) -> None:
        symbols = symbols or list(DEFAULT_COINS)
        self.dt = dt
        self.t = 0.0
        self.kappa = math.log(2) / reversion_halflife_s
        self.stretch_sd = stretch_vol
        self.sig_x = stretch_vol * math.sqrt(2 * self.kappa)
        self.sig_trend = trend_vol_per_sqrt_s
        self.lean_strength = lean_strength
        self.lean_noise = lean_noise
        self.rng = random.Random(seed)
        self.coins: dict[str, _CoinState] = {}
        for s in symbols:
            px, tick, usd = DEFAULT_COINS.get(s, (100.0, 0.01, 25_000))
            c = _CoinState(s, tick, usd, trend=math.log(px), open_px=px)
            c.x = self.rng.gauss(0, stretch_vol * 0.5)
            self.coins[s] = c
        self._books: dict[str, OrderBook] = {}
        self._build_all()

    # ------------------------------------------------------------------ api
    @property
    def symbols(self) -> list[str]:
        return list(self.coins)

    def books(self) -> dict[str, OrderBook]:
        return self._books

    def step(self) -> dict[str, OrderBook]:
        self.t += self.dt
        sq = math.sqrt(self.dt)
        for c in self.coins.values():
            c.trend += self.rng.gauss(0, self.sig_trend * sq)
            c.x += -self.kappa * c.x * self.dt + self.rng.gauss(0, self.sig_x * sq)
            # occasional liquidity shocks: fat tails keep the bot honest
            if self.rng.random() < 0.0015:
                c.x += self.rng.gauss(0, self.stretch_sd * 2.2)
            target = math.tanh(-c.x / self.stretch_sd * 0.8)
            c.lean += 0.25 * (target - c.lean) + self.rng.gauss(0, self.lean_noise)
            c.lean = max(-1.0, min(1.0, c.lean))
        self._build_all()
        return self._books

    def change_pct(self, symbol: str) -> float:
        c = self.coins[symbol]
        return (self._books[symbol].mid / c.open_px - 1) * 100

    # ------------------------------------------------------------- internals
    def _round(self, px: float, tick: float) -> float:
        return round(round(px / tick) * tick, 10)

    def _build_all(self) -> None:
        for s, c in self.coins.items():
            self._books[s] = self._build(c)

    def _build(self, c: _CoinState) -> OrderBook:
        mid = math.exp(c.trend + c.x)
        half = max(c.tick, mid * 0.4e-4)
        step = max(c.tick, mid * 1.1e-4)
        share = 0.5 + self.lean_strength * c.lean
        kb, ka = 2 * share, 2 * (1 - share)
        bids, asks = [], []
        bb = self._round(mid - half, c.tick)
        ba = self._round(mid + half, c.tick)
        if ba <= bb:
            ba = self._round(bb + c.tick, c.tick)
        for i in range(self.levels):
            shape = 0.6 + 0.4 * math.exp(-i / 8) + 0.25 * (i / self.levels)
            qb = c.level_usd / mid * shape * kb * math.exp(self.rng.gauss(0, 0.35))
            qa = c.level_usd / mid * shape * ka * math.exp(self.rng.gauss(0, 0.35))
            bids.append((self._round(bb - i * step, c.tick), qb))
            asks.append((self._round(ba + i * step, c.tick), qa))
        return OrderBook(c.symbol, bids, asks, ts=self.t)
