"""Read-only live order books through ccxt (optional dependency).

TREDINA never sends orders to an exchange. This feed only *reads* public
order books so the paper broker can trade against real depth.

    pip install "tredina[live]"
    tredina run --feed live --exchange binance
"""
from __future__ import annotations

import time

from .book import OrderBook


class LiveMarket:
    levels = 30

    def __init__(self, symbols: list[str], exchange: str = "binance", quote: str = "USDT") -> None:
        try:
            import ccxt  # type: ignore
        except ImportError as e:  # pragma: no cover - depends on optional extra
            raise SystemExit('Live feed needs ccxt:  pip install "tredina[live]"') from e
        self.ex = getattr(ccxt, exchange)({"enableRateLimit": True})
        self.quote = quote
        self._symbols = symbols
        self.t0 = time.time()
        self.t = 0.0
        self.dt = 1.0
        self._books: dict[str, OrderBook] = {}
        self._open: dict[str, float] = {}
        self.step()
        self._open = {s: b.mid for s, b in self._books.items()}

    @property
    def symbols(self) -> list[str]:
        return list(self._symbols)

    def books(self) -> dict[str, OrderBook]:
        return self._books

    def step(self) -> dict[str, OrderBook]:  # pragma: no cover - network
        for s in self._symbols:
            ob = self.ex.fetch_order_book(f"{s}/{self.quote}", limit=self.levels)
            self._books[s] = OrderBook(
                s,
                [(float(p), float(q)) for p, q, *_ in ob["bids"][: self.levels]],
                [(float(p), float(q)) for p, q, *_ in ob["asks"][: self.levels]],
                ts=time.time() - self.t0,
            )
        self.t = time.time() - self.t0
        return self._books

    def change_pct(self, symbol: str) -> float:  # pragma: no cover - network
        o = self._open.get(symbol)
        return (self._books[symbol].mid / o - 1) * 100 if o else 0.0
