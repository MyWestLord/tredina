"""The entry signal: a stretched price that the order book refuses to follow.

LONG  when price is stretched down  (z <= -z_entry) and bids lean in (share >= imb_min)
SHORT when price is stretched up    (z >= +z_entry) and asks lean in (share <= 1 - imb_min)

The z-score is the mid price against its own rolling mean, in rolling
standard deviations. The lean is the depth-weighted bid share of the top
30 levels (see OrderBook.bid_share).
"""
from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass


class RollingZ:
    """O(1) rolling mean / std over the last `window` values."""

    def __init__(self, window: int) -> None:
        self.window = window
        self.buf: deque[float] = deque()
        self.s = 0.0
        self.s2 = 0.0

    def push(self, v: float) -> None:
        self.buf.append(v)
        self.s += v
        self.s2 += v * v
        if len(self.buf) > self.window:
            o = self.buf.popleft()
            self.s -= o
            self.s2 -= o * o

    @property
    def ready(self) -> bool:
        return len(self.buf) >= max(20, self.window // 2)

    @property
    def mean(self) -> float:
        return self.s / len(self.buf) if self.buf else 0.0

    @property
    def std(self) -> float:
        n = len(self.buf)
        if n < 2:
            return 0.0
        var = max(0.0, self.s2 / n - (self.s / n) ** 2)
        return math.sqrt(var)

    def z(self, v: float) -> float:
        sd = self.std
        return 0.0 if sd <= 1e-12 else (v - self.mean) / sd


@dataclass
class Signal:
    symbol: str
    side: str | None  # "LONG" | "SHORT" | None
    z: float
    share: float
    strength: float  # 0..1, how far past the thresholds we are


class StretchSignal:
    def __init__(self, window: int = 240, z_entry: float = 2.0, imb_min: float = 0.62, levels: int = 30) -> None:
        self.window = window
        self.z_entry = z_entry
        self.imb_min = imb_min
        self.levels = levels
        self._z: dict[str, RollingZ] = {}

    def update(self, symbol: str, mid: float, share: float) -> Signal:
        rz = self._z.setdefault(symbol, RollingZ(self.window))
        lm = math.log(mid)
        z = rz.z(lm) if rz.ready else 0.0
        rz.push(lm)
        side = None
        if rz.ready:
            if z <= -self.z_entry and share >= self.imb_min:
                side = "LONG"
            elif z >= self.z_entry and share <= 1 - self.imb_min:
                side = "SHORT"
        strength = 0.0
        if side:
            lean = share if side == "LONG" else 1 - share
            strength = min(1.0, (abs(z) - self.z_entry) / 1.5 * 0.5 + (lean - self.imb_min) / (1 - self.imb_min) * 0.5)
        return Signal(symbol, side, z, share, max(0.0, strength))

    def z_of(self, symbol: str, mid: float) -> float:
        rz = self._z.get(symbol)
        return rz.z(math.log(mid)) if rz and rz.ready else 0.0
