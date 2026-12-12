"""Paper broker: fills market orders against the real book, charges fees, never touches an exchange."""
from __future__ import annotations

from dataclasses import dataclass, field

from ..market.book import OrderBook


@dataclass
class Position:
    id: int
    symbol: str
    side: str  # LONG | SHORT
    qty: float
    entry: float
    opened_t: float
    best: float
    reason: str = ""
    fee_open: float = 0.0


@dataclass
class Fill:
    id: int
    symbol: str
    side: str
    qty: float
    entry: float
    exit: float
    opened_t: float
    closed_t: float
    pnl: float
    fees: float
    exit_reason: str
    entry_reason: str

    @property
    def ret_pct(self) -> float:
        s = 1 if self.side == "LONG" else -1
        return (self.exit / self.entry - 1) * 100 * s


@dataclass
class PaperBroker:
    cash: float = 25_000.0
    fee_bps: float = 2.0  # taker fee per side
    latency_ms: float = 11.0
    positions: dict[int, Position] = field(default_factory=dict)
    _next_id: int = 1

    def open(self, book: OrderBook, side: str, notional: float, t: float, reason: str = "") -> Position:
        qty = notional / book.mid
        px = book.fill_price("buy" if side == "LONG" else "sell", qty)
        fee = px * qty * self.fee_bps / 1e4
        self.cash -= fee
        pos = Position(self._next_id, book.symbol, side, qty, px, t, best=px, reason=reason, fee_open=fee)
        self.positions[pos.id] = pos
        self._next_id += 1
        return pos

    def close(self, pos_id: int, book: OrderBook, t: float, why: str) -> Fill:
        pos = self.positions.pop(pos_id)
        px = book.fill_price("sell" if pos.side == "LONG" else "buy", pos.qty)
        sgn = 1 if pos.side == "LONG" else -1
        fee = px * pos.qty * self.fee_bps / 1e4
        gross = (px - pos.entry) * pos.qty * sgn
        self.cash += gross - fee
        fees = fee + pos.fee_open
        return Fill(pos.id, pos.symbol, pos.side, pos.qty, pos.entry, px, pos.opened_t, t, gross - fees, fees, why, pos.reason)

    def mark(self, books: dict[str, OrderBook]) -> None:
        for p in self.positions.values():
            m = books[p.symbol].mid
            p.best = max(p.best, m) if p.side == "LONG" else min(p.best, m)

    def unrealized(self, books: dict[str, OrderBook]) -> float:
        u = 0.0
        for p in self.positions.values():
            s = 1 if p.side == "LONG" else -1
            u += (books[p.symbol].mid - p.entry) * p.qty * s
        return u

    def equity(self, books: dict[str, OrderBook]) -> float:
        return self.cash + self.unrealized(books)

    def open_notional(self, books: dict[str, OrderBook]) -> float:
        return sum(books[p.symbol].mid * p.qty for p in self.positions.values())
