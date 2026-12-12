"""Trade journal, equity curve and the numbers that matter."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .execution.paper import Fill


@dataclass
class Stats:
    start_equity: float
    end_equity: float
    trades: int
    wins: int
    losses: int
    win_rate: float
    profit_factor: float
    avg_win: float
    avg_loss: float
    best: float
    worst: float
    max_drawdown_pct: float
    fees: float

    @property
    def pnl(self) -> float:
        return self.end_equity - self.start_equity

    @property
    def ret_pct(self) -> float:
        return (self.end_equity / self.start_equity - 1) * 100


@dataclass
class Ledger:
    start_equity: float
    fills: list[Fill] = field(default_factory=list)
    curve: list[tuple[float, float]] = field(default_factory=list)  # (t, equity)
    path: Path | None = None

    def record(self, f: Fill) -> None:
        self.fills.append(f)
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a") as fh:
                fh.write(json.dumps(asdict(f)) + "\n")

    def mark(self, t: float, equity: float) -> None:
        if not self.curve or t - self.curve[-1][0] >= 1.0:
            self.curve.append((t, equity))

    def stats(self, end_equity: float) -> Stats:
        wins = [f.pnl for f in self.fills if f.pnl > 0]
        losses = [f.pnl for f in self.fills if f.pnl <= 0]
        peak, mdd = self.start_equity, 0.0
        for _, e in self.curve + [(0, end_equity)]:
            peak = max(peak, e)
            mdd = max(mdd, 1 - e / peak)
        gl = -sum(losses)
        return Stats(
            start_equity=self.start_equity,
            end_equity=end_equity,
            trades=len(self.fills),
            wins=len(wins),
            losses=len(losses),
            win_rate=len(wins) / len(self.fills) if self.fills else 0.0,
            profit_factor=(sum(wins) / gl) if gl > 0 else float("inf") if wins else 0.0,
            avg_win=sum(wins) / len(wins) if wins else 0.0,
            avg_loss=sum(losses) / len(losses) if losses else 0.0,
            best=max((f.pnl for f in self.fills), default=0.0),
            worst=min((f.pnl for f in self.fills), default=0.0),
            max_drawdown_pct=mdd * 100,
            fees=sum(f.fees for f in self.fills),
        )
