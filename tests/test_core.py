import math

import pytest

from tredina.bot import Bot, BotConfig
from tredina.execution.paper import PaperBroker
from tredina.market.book import OrderBook
from tredina.market.sim import SimMarket
from tredina.mascot import EYES, Tredi
from tredina.risk.engine import RiskConfig, RiskEngine
from tredina.strategy.signal import RollingZ, StretchSignal
from tredina.strategy.sizing import KellySizer, kelly_fraction


def book(bid_q=1.0, ask_q=1.0, mid=100.0, n=30):
    bids = [(mid - 0.05 - i * 0.1, bid_q) for i in range(n)]
    asks = [(mid + 0.05 + i * 0.1, ask_q) for i in range(n)]
    return OrderBook("TST", bids, asks)


# ---------------------------------------------------------------- book
def test_mid_and_spread():
    b = book()
    assert b.mid == pytest.approx(100.0)
    assert b.spread == pytest.approx(0.1)


def test_bid_share_balanced_and_lopsided():
    assert book().bid_share() == pytest.approx(0.5)
    assert book(bid_q=3, ask_q=1).bid_share() == pytest.approx(0.75)
    assert book(bid_q=1, ask_q=3).bid_share() < 0.5


def test_fill_price_walks_the_book():
    b = book(ask_q=1.0)
    assert b.fill_price("buy", 1.0) == pytest.approx(100.05)
    assert b.fill_price("buy", 2.0) == pytest.approx((100.05 + 100.15) / 2)
    assert b.fill_price("sell", 1.0) == pytest.approx(99.95)


# -------------------------------------------------------------- signal
def test_rolling_z_matches_definition():
    rz = RollingZ(50)
    vals = [math.sin(i / 3) for i in range(80)]
    for v in vals:
        rz.push(v)
    w = vals[-50:]
    m = sum(w) / 50
    sd = math.sqrt(sum((x - m) ** 2 for x in w) / 50)
    assert rz.mean == pytest.approx(m)
    assert rz.std == pytest.approx(sd)


def test_signal_needs_both_stretch_and_lean():
    s = StretchSignal(window=60, z_entry=2.0, imb_min=0.62)
    for i in range(60):
        s.update("X", 100 + 0.01 * math.sin(i), 0.5)
    assert s.update("X", 99.0, 0.50).side is None  # stretched, but book not leaning
    s2 = StretchSignal(window=60, z_entry=2.0, imb_min=0.62)
    for i in range(60):
        s2.update("X", 100 + 0.01 * math.sin(i), 0.5)
    sig = s2.update("X", 99.0, 0.70)
    assert sig.side == "LONG" and sig.z < -2
    s3 = StretchSignal(window=60, z_entry=2.0, imb_min=0.62)
    for i in range(60):
        s3.update("X", 100 + 0.01 * math.sin(i), 0.5)
    assert s3.update("X", 101.0, 0.30).side == "SHORT"


# -------------------------------------------------------------- sizing
def test_kelly_formula():
    assert kelly_fraction(0.6, 1.0) == pytest.approx(0.2)
    assert kelly_fraction(0.4, 1.0) == 0.0  # never bet a negative edge


def test_sizer_is_capped_and_shrunk():
    k = KellySizer()
    for _ in range(3):
        k.record(+500)
    assert k.p < 0.6  # 3 wins don't make you a genius
    assert k.risk_fraction(1.0) <= k.max_risk


# ---------------------------------------------------------------- risk
def test_kill_switch_fires_at_max_drawdown():
    r = RiskEngine(RiskConfig(max_drawdown=0.04))
    r.arm(10_000)
    assert not r.on_equity(10_500)
    assert not r.on_equity(10_100)
    assert r.on_equity(10_500 * 0.959)
    assert r.state == "HALTED"
    ok, why = r.can_open(0, 0, 0, 10_000, 10)
    assert not ok and "halted" in why


def test_exit_rules():
    r = RiskEngine(RiskConfig(stop_pct=0.0025, trail_arm_pct=0.003, trail_gap_pct=0.0015))
    assert r.exit_reason("LONG", 100, 99.7, 100, 1, -2) == "stop"
    assert r.exit_reason("SHORT", 100, 100.3, 100, 1, 2) == "stop"
    assert r.exit_reason("LONG", 100, 100.2, 100.4, 1, -1) == "trail"
    assert r.exit_reason("LONG", 100, 100.1, 100.1, 1, 0.7) == "reverted"
    assert r.exit_reason("LONG", 100, 100.1, 100.1, 999, -1) == "time"
    assert r.exit_reason("LONG", 100, 100.1, 100.1, 1, -1) is None


def test_notional_respects_leverage():
    r = RiskEngine(RiskConfig(stop_pct=0.0025, max_leverage=2.0))
    assert r.notional_for(10_000, 0.004, 0) == pytest.approx(16_000)
    assert r.notional_for(10_000, 0.004, 15_000) == pytest.approx(5_000)


# --------------------------------------------------------------- paper
def test_paper_round_trip_pnl_and_fees():
    br = PaperBroker(cash=10_000, fee_bps=2)
    p = br.open(book(100, 100, mid=100), "LONG", 1_000, 0.0)
    f = br.close(p.id, book(100, 100, mid=101), 5.0, "test")
    gross = (100.95 - 100.05) * p.qty
    assert f.pnl == pytest.approx(gross - f.fees)
    assert br.cash == pytest.approx(10_000 + f.pnl)
    assert not br.positions


# ------------------------------------------------------------- mascot
def test_every_face_is_15_cells():
    from rich.text import Text

    for mood in EYES:
        for line in Tredi.face(mood, "green", 2, 0.5):
            assert Text.from_markup(line).cell_len == 15, (mood, line)


def test_tredi_reacts():
    t = Tredi(seed=1, big_win_usd=100)
    t.on_boot(0)
    t.on_open("LONG", 1)
    assert t.tick(1.1) == "long"
    t.on_close(250, 2)
    assert t.tick(2.1) == "big"
    t.on_close(-20, 10)
    assert t.tick(10.1) == "loss"
    assert "stop" in t.bubble_text(10.1) or "$" in t.bubble_text(10.1) or "cut" in t.bubble_text(10.1)


# ---------------------------------------------------------- end to end
def test_sim_is_deterministic():
    a = SimMarket(seed=3)
    b = SimMarket(seed=3)
    for _ in range(50):
        a.step()
        b.step()
    assert a.books()["BTC"].mid == b.books()["BTC"].mid


def test_session_runs_and_books_balance():
    bot = Bot(SimMarket(seed=5), BotConfig(seed=5))
    stats = bot.run(900)
    assert stats.trades > 0
    assert stats.wins + stats.losses == stats.trades
    assert stats.end_equity == pytest.approx(bot.cfg.equity + sum(f.pnl for f in bot.ledger.fills))
    assert not bot.broker.positions
    assert stats.max_drawdown_pct < 4.0 or bot.risk.state == "HALTED"
