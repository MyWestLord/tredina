"""Risk engine: armed before the first order, and it outranks the strategy."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class RiskConfig:
    max_drawdown: float = 0.04  # kill switch: flatten and halt at -4% from peak equity
    max_positions: int = 2
    max_leverage: float = 2.0  # total open notional / equity
    stop_pct: float = 0.0025  # hard stop per trade, 0.25%
    trail_arm_pct: float = 0.0030  # trailing stop arms after +0.30%
    trail_gap_pct: float = 0.0015  # ...and trails 0.15% behind the best mark
    max_hold_s: float = 180.0
    cooldown_after_loss_s: float = 20.0
    max_latency_ms: float = 250.0  # refuse to trade on a stale feed


@dataclass
class RiskEngine:
    cfg: RiskConfig = field(default_factory=RiskConfig)
    peak_equity: float = 0.0
    state: str = "BOOT"  # BOOT -> ARMED -> HALTED
    halt_reason: str = ""
    last_loss_t: float = -1e9

    def arm(self, equity: float) -> None:
        self.peak_equity = equity
        self.state = "ARMED"

    def drawdown(self, equity: float) -> float:
        if self.peak_equity <= 0:
            return 0.0
        return max(0.0, 1 - equity / self.peak_equity)

    def on_equity(self, equity: float) -> bool:
        """Update the peak; returns True if the kill switch just fired."""
        self.peak_equity = max(self.peak_equity, equity)
        if self.state == "ARMED" and self.drawdown(equity) >= self.cfg.max_drawdown:
            self.state = "HALTED"
            self.halt_reason = f"max drawdown {self.cfg.max_drawdown:.0%} hit"
            return True
        return False

    def on_close(self, pnl: float, t: float) -> None:
        if pnl < 0:
            self.last_loss_t = t

    def can_open(self, t: float, open_positions: int, open_notional: float, equity: float, latency_ms: float) -> tuple[bool, str]:
        if self.state != "ARMED":
            return False, f"risk {self.state.lower()}"
        if open_positions >= self.cfg.max_positions:
            return False, "max positions"
        if t - self.last_loss_t < self.cfg.cooldown_after_loss_s:
            return False, "cooling down after a loss"
        if latency_ms > self.cfg.max_latency_ms:
            return False, f"feed stale ({latency_ms:.0f}ms)"
        if open_notional >= equity * self.cfg.max_leverage:
            return False, "leverage cap"
        return True, "ok"

    def notional_for(self, equity: float, risk_fraction: float, open_notional: float) -> float:
        """Size so that hitting the stop loses `risk_fraction` of equity, within the leverage cap."""
        want = equity * risk_fraction / self.cfg.stop_pct
        room = max(0.0, equity * self.cfg.max_leverage - open_notional)
        return min(want, room)

    def exit_reason(self, side: str, entry: float, mark: float, best: float, held_s: float, z: float) -> str | None:
        sgn = 1 if side == "LONG" else -1
        pnl = (mark / entry - 1) * sgn
        best_pnl = (best / entry - 1) * sgn
        if pnl <= -self.cfg.stop_pct:
            return "stop"
        if best_pnl >= self.cfg.trail_arm_pct and pnl <= best_pnl - self.cfg.trail_gap_pct:
            return "trail"
        if (side == "LONG" and z >= 0.6) or (side == "SHORT" and z <= -0.6):
            return "reverted"
        if held_s >= self.cfg.max_hold_s:
            return "time"
        return None
