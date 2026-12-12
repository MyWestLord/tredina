"""tredina run | backtest | faces"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .bot import Bot, BotConfig
from .risk.engine import RiskConfig


def _market(a):
    syms = [s.strip().upper() for s in a.symbols.split(",") if s.strip()]
    if a.feed == "live":
        from .market.live import LiveMarket

        return LiveMarket(syms, exchange=a.exchange)
    from .market.sim import SimMarket

    return SimMarket(syms, seed=a.seed)


def _cfg(a) -> BotConfig:
    return BotConfig(
        equity=a.equity,
        seed=a.seed,
        z_entry=a.z,
        imb_min=a.imbalance,
        kelly_fraction=a.kelly,
        journal=Path(a.journal) if a.journal else None,
        risk=RiskConfig(max_drawdown=a.max_dd, stop_pct=a.stop / 100, max_leverage=a.leverage),
    )


def _common(p: argparse.ArgumentParser) -> None:
    p.add_argument("--feed", choices=["sim", "live"], default="sim", help="sim = built-in synthetic market, live = public books via ccxt (read-only)")
    p.add_argument("--exchange", default="binance", help="ccxt exchange id for --feed live")
    p.add_argument("--symbols", default="BTC,ETH,SOL,XRP")
    p.add_argument("--equity", type=float, default=25_000.0, help="paper starting equity in USD")
    p.add_argument("--seed", type=int, default=5)
    p.add_argument("--z", type=float, default=2.0, help="price z-score needed to enter")
    p.add_argument("--imbalance", type=float, default=0.62, help="bid share (or ask share) needed to confirm")
    p.add_argument("--kelly", type=float, default=0.25, help="Kelly fraction, 0.25 = quarter Kelly")
    p.add_argument("--max-dd", type=float, default=0.04, help="kill switch drawdown, 0.04 = 4%%")
    p.add_argument("--stop", type=float, default=0.25, help="hard stop per trade in %%")
    p.add_argument("--leverage", type=float, default=2.0, help="max open notional / equity")
    p.add_argument("--journal", default="", help="append every fill to this JSONL file")


def _sgn(v: float) -> str:
    return f"{'+' if v >= 0 else '-'}${abs(v):,.2f}"


def _print_stats(s, as_json: bool) -> None:
    d = {
        "start": round(s.start_equity, 2), "end": round(s.end_equity, 2), "pnl": round(s.pnl, 2), "return_pct": round(s.ret_pct, 2),
        "trades": s.trades, "wins": s.wins, "losses": s.losses, "win_rate": round(s.win_rate, 3),
        "profit_factor": round(s.profit_factor, 2) if s.profit_factor != float("inf") else None,
        "avg_win": round(s.avg_win, 2), "avg_loss": round(s.avg_loss, 2), "best": round(s.best, 2), "worst": round(s.worst, 2),
        "max_drawdown_pct": round(s.max_drawdown_pct, 2), "fees": round(s.fees, 2),
    }
    if as_json:
        print(json.dumps(d, indent=2))
        return
    from rich.console import Console
    from rich.table import Table

    t = Table(title="TREDI · session report (paper)", title_style="bold #38e6ff", show_header=False, box=None, padding=(0, 2))
    t.add_column(style="grey62")
    t.add_column(justify="right", style="bold")
    col = "#5ef0a6" if s.pnl >= 0 else "#ff5d73"
    rows = [
        ("equity", f"${s.start_equity:,.2f} → ${s.end_equity:,.2f}"),
        ("pnl", f"[{col}]{'+' if s.pnl >= 0 else '-'}${abs(s.pnl):,.2f} ({s.ret_pct:+.2f}%)[/]"),
        ("trades", f"{s.trades}  ([#5ef0a6]{s.wins}W[/] / [#ff5d73]{s.losses}L[/], {s.win_rate:.0%})"),
        ("profit factor", f"{s.profit_factor:.2f}"),
        ("avg win / avg loss", f"${s.avg_win:,.2f} / ${abs(s.avg_loss):,.2f}"),
        ("best / worst", f"{_sgn(s.best)} / {_sgn(s.worst)}"),
        ("max drawdown", f"{s.max_drawdown_pct:.2f}%"),
        ("fees paid", f"${s.fees:,.2f}"),
    ]
    for k, v in rows:
        t.add_row(k, v)
    Console().print(t)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="tredina", description="A tiny robot that trades your terminal. Paper only.")
    ap.add_argument("--version", action="version", version=f"tredina {__version__}")
    sub = ap.add_subparsers(dest="cmd")

    r = sub.add_parser("run", help="open the live terminal and let TREDI trade (paper)")
    _common(r)
    r.add_argument("--minutes", type=float, default=15.0, help="session length in market minutes")
    r.add_argument("--speed", type=float, default=6.0, help="sim seconds per real second")

    b = sub.add_parser("backtest", help="run a headless session and print the report")
    _common(b)
    b.add_argument("--hours", type=float, default=1.0)
    b.add_argument("--json", action="store_true")

    sub.add_parser("faces", help="meet TREDI")

    a = ap.parse_args(argv)
    if a.cmd is None:
        a = ap.parse_args(["run"] + (argv if argv is not None else sys.argv[1:]))

    if a.cmd == "faces":
        from rich.columns import Columns
        from rich.console import Console, Group
        from rich.panel import Panel
        from rich.text import Text

        from .mascot import EYES, Tredi

        cards = []
        for mood in ["idle", "long", "short", "win", "big", "loss", "happy", "wink", "halted", "boot"]:
            cand = "#5ef0a6" if mood in ("long", "win", "big", "happy") else "#ff5d73" if mood == "loss" else "#38e6ff"
            face = [Text.from_markup(x) for x in Tredi.face(mood, cand, 2, boot=0.6)]
            cards.append(Panel(Group(*face), title=mood, border_style="#1d3a4a", width=19))
        Console().print(Columns(cards))
        return 0

    bot = Bot(_market(a), _cfg(a))
    if a.cmd == "backtest":
        if a.feed == "live":
            print("backtest runs on the simulator only", file=sys.stderr)
            return 2
        stats = bot.run(a.hours * 3600)
        _print_stats(stats, a.json)
        return 0

    from .tui import run as run_tui

    stats = run_tui(bot, a.minutes, a.speed)
    _print_stats(stats, False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
