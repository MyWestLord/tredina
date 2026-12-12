"""The loop: read books -> manage exits -> check risk -> maybe enter -> journal."""
from __future__ import annotations

import random
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

from .execution.paper import Fill, PaperBroker
from .ledger import Ledger
from .mascot import Tredi
from .risk.engine import RiskConfig, RiskEngine
from .strategy.signal import Signal, StretchSignal
from .strategy.sizing import KellySizer


@dataclass
class BotConfig:
    equity: float = 25_000.0
    seed: int = 7
    levels: int = 30
    window: int = 240  # ticks in the rolling z-score (240 x 0.25s = 60s)
    z_entry: float = 2.0
    imb_min: float = 0.62
    kelly_fraction: float = 0.25
    min_notional: float = 250.0
    fee_bps: float = 2.0
    boot_s: float = 4.0
    journal: Path | None = None
    risk: RiskConfig = field(default_factory=RiskConfig)


@dataclass
class Event:
    t: float
    kind: str  # boot | open | close | halt | end
    text: str
    symbol: str = ""
    side: str = ""
    pnl: float = 0.0


class Bot:
    def __init__(self, market, cfg: BotConfig | None = None) -> None:
        self.m = market
        self.cfg = cfg = cfg or BotConfig()
        self.signal = StretchSignal(cfg.window, cfg.z_entry, cfg.imb_min, cfg.levels)
        self.sizer = KellySizer(fraction=cfg.kelly_fraction)
        self.risk = RiskEngine(cfg.risk)
        self.broker = PaperBroker(cash=cfg.equity, fee_bps=cfg.fee_bps)
        self.ledger = Ledger(cfg.equity, path=cfg.journal)
        self.tredi = Tredi(seed=cfg.seed, big_win_usd=cfg.equity * 0.006)
        self.rng = random.Random(cfg.seed + 1)
        self.signals: dict[str, Signal] = {}
        self.log: deque[tuple[float, str]] = deque(maxlen=200)
        self.events: list[Event] = []
        self.booted = False
        self._no_edge = False
        self.latency_ms = 11.0
        self._say(0.0, f"boot · {len(self.m.symbols)} feeds · {cfg.levels} levels")

    # ------------------------------------------------------------ helpers
    @property
    def t(self) -> float:
        return self.m.t

    def _say(self, t: float, s: str) -> None:
        self.log.append((t, s))

    def _event(self, e: Event) -> Event:
        self.events.append(e)
        return e

    def equity(self) -> float:
        return self.broker.equity(self.m.books())

    # --------------------------------------------------------------- loop
    def step(self) -> list[Event]:
        books = self.m.step()
        t = self.m.t
        out: list[Event] = []
        self.latency_ms = 7 + self.rng.random() * 7
        self.broker.mark(books)

        for s, b in books.items():
            self.signals[s] = self.signal.update(s, b.mid, b.bid_share(self.cfg.levels))

        if not self.booted:
            if t >= self.cfg.boot_s:
                self.booted = True
                self.risk.arm(self.equity())
                self.tredi.on_boot(t)
                rc = self.cfg.risk
                self._say(t, f"risk.arm(max_dd={rc.max_drawdown}, stop={rc.stop_pct:.2%}, lev≤{rc.max_leverage:g}x)")
                self._say(t, "optics.on() · " + " ".join(self.m.symbols))
                out.append(self._event(Event(t, "boot", "armed")))
            self.ledger.mark(t, self.equity())
            return out

        # exits first: the risk engine outranks the strategy
        for pid, p in list(self.broker.positions.items()):
            b = books[p.symbol]
            why = self.risk.exit_reason(p.side, p.entry, b.mid, p.best, t - p.opened_t, self.signals[p.symbol].z)
            if why:
                out.append(self._close(pid, why))

        eq = self.equity()
        if self.risk.on_equity(eq):
            for pid in list(self.broker.positions):
                out.append(self._close(pid, "kill switch"))
            self.tredi.on_halt(t)
            self._say(t, f"HALT · {self.risk.halt_reason} · flat")
            out.append(self._event(Event(t, "halt", self.risk.halt_reason)))

        # entries
        held = {p.symbol for p in self.broker.positions.values()}
        cands = sorted((sg for sg in self.signals.values() if sg.side and sg.symbol not in held), key=lambda s: -s.strength)
        for sg in cands:
            ok, why = self.risk.can_open(t, len(self.broker.positions), self.broker.open_notional(books), eq, self.latency_ms)
            if not ok:
                break
            rf = self.sizer.risk_fraction(sg.strength)
            if rf <= 0:
                if not self._no_edge:
                    self._no_edge = True
                    self._say(t, f"kelly p={self.sizer.p:.2f} b={self.sizer.b:.2f} -> 0 · no edge, standing down")
                    self.tredi.say("noedge", t, 6.0)
                break
            self._no_edge = False
            notional = self.risk.notional_for(eq, rf, self.broker.open_notional(books))
            if notional < self.cfg.min_notional:
                continue
            reason = f"z={sg.z:+.2f} · imbalance {sg.share:.2f}"
            p = self.broker.open(books[sg.symbol], sg.side, notional, t, reason)
            self.tredi.on_open(sg.side, t)
            self._say(t, f"order {sg.side} {sg.symbol} · {reason} · 1/4 kelly ${notional:,.0f}")
            out.append(self._event(Event(t, "open", reason, sg.symbol, sg.side)))

        self.ledger.mark(t, self.equity())
        return out

    def _close(self, pid: int, why: str) -> Event:
        t = self.m.t
        f: Fill = self.broker.close(pid, self.m.books()[self.broker.positions[pid].symbol], t, why)
        self.ledger.record(f)
        self.sizer.record(f.pnl)
        self.risk.on_close(f.pnl, t)
        self.tredi.on_close(f.pnl, t)
        sign = "+" if f.pnl >= 0 else "-"
        self._say(t, f"close {f.side} {f.symbol} · {why} · {sign}${abs(f.pnl):,.2f}")
        return self._event(Event(t, "close", why, f.symbol, f.side, f.pnl))

    def finish(self):
        for pid in list(self.broker.positions):
            self._close(pid, "session end")
        eq = self.equity()
        self.tredi.on_end(self.m.t, eq >= self.cfg.equity)
        self._say(self.m.t, "ledger.commit() · session closed · 0 manual clicks")
        self._event(Event(self.m.t, "end", "session closed"))
        return self.ledger.stats(eq)

    def run(self, seconds: float):
        n = int(seconds / self.m.dt)
        for _ in range(n):
            self.step()
        return self.finish()
