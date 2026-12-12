"""Fractional Kelly position sizing with a shrunk, self-updating edge estimate."""
from __future__ import annotations

from dataclasses import dataclass


def kelly_fraction(p: float, b: float) -> float:
    """Full Kelly for win probability p and win/loss payoff ratio b. Never negative."""
    if b <= 0:
        return 0.0
    return max(0.0, p - (1 - p) / b)


@dataclass
class KellySizer:
    """Learns p and b from closed trades, shrunk towards a cautious prior.

    The prior counts as `prior_n` imaginary trades, so 3 lucky wins cannot
    blow the size up. Output is the fraction of equity put *at risk* (i.e.
    lost if the stop is hit), not the notional.
    """

    fraction: float = 0.25  # 1/4 Kelly
    prior_p: float = 0.52
    prior_b: float = 1.3
    prior_n: int = 30
    kelly_scale: float = 0.1  # Kelly assumes independent bets; intraday trades are not
    max_risk: float = 0.006  # hard cap: 0.6% of equity at risk per trade
    min_risk: float = 0.001
    wins: int = 0
    losses: int = 0
    sum_win: float = 0.0
    sum_loss: float = 0.0

    def record(self, pnl: float) -> None:
        if pnl > 0:
            self.wins += 1
            self.sum_win += pnl
        elif pnl < 0:
            self.losses += 1
            self.sum_loss += -pnl

    @property
    def p(self) -> float:
        n = self.wins + self.losses
        return (self.prior_p * self.prior_n + self.wins) / (self.prior_n + n)

    @property
    def b(self) -> float:
        if self.wins == 0 or self.losses == 0:
            return self.prior_b
        observed = (self.sum_win / self.wins) / (self.sum_loss / self.losses)
        n = self.wins + self.losses
        w = n / (n + self.prior_n)
        return self.prior_b * (1 - w) + observed * w

    @property
    def full_kelly(self) -> float:
        return kelly_fraction(self.p, self.b)

    def risk_fraction(self, strength: float = 0.5) -> float:
        f = self.full_kelly * self.fraction * (0.6 + 0.8 * strength)
        if f <= 0:
            return 0.0
        return min(self.max_risk, max(self.min_risk, f * self.kelly_scale))
