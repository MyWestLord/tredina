"""The terminal: TREDI on the left, the market in the middle, the receipts on the right."""
from __future__ import annotations

import time

from rich import box
from rich.console import Console, Group
from rich.layout import Layout
from rich.live import Live
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from .bot import Bot

SPARK = "▁▂▃▄▅▆▇█"
ACCENT = "#38e6ff"
GREEN = "#5ef0a6"
RED = "#ff5d73"
COIN = {"BTC": "#f7a13a", "ETH": "#8fa2ff", "SOL": "#b47cff", "XRP": "#dfe8f2"}


def clock(t: float) -> str:
    t = int(t)
    return f"{t // 3600:02d}:{t % 3600 // 60:02d}:{t % 60:02d}"


def money(v: float, sign: bool = False) -> str:
    s = f"${abs(v):,.2f}"
    if sign:
        return ("+" if v >= 0 else "-") + s
    return ("-" if v < 0 else "") + s


def fmt_px(sym: str, v: float) -> str:
    if v < 2:
        return f"{v:,.4f}"
    if v < 1000:
        return f"{v:,.2f}"
    return f"{v:,.1f}"


def spark(vals: list[float], width: int) -> str:
    if len(vals) < 2:
        return ""
    vals = vals[-width:]
    lo, hi = min(vals), max(vals)
    if hi - lo < 1e-9:
        return SPARK[3] * len(vals)
    return "".join(SPARK[min(7, int((v - lo) / (hi - lo) * 7.999))] for v in vals)


def panel(body, title: str, right: str = "") -> Panel:
    t = f"[bold {ACCENT}]{title}[/]" + (f"  [grey50]{right}[/]" if right else "")
    return Panel(body, title=t, title_align="left", border_style="#1d3a4a", box=box.ROUNDED, padding=(0, 1))


def header(bot: Bot) -> Panel:
    eq = bot.equity()
    pnl = eq - bot.cfg.equity
    pct = pnl / bot.cfg.equity * 100
    col = GREEN if pnl >= 0 else RED
    g = Table.grid(expand=True)
    g.add_column(justify="left")
    g.add_column(justify="right")
    feed = type(bot.m).__name__.replace("Market", "").lower()
    g.add_row(
        Text.from_markup(f"[bold white]TREDINA[/] [black on {ACCENT}] TERMINAL [/]  [grey50]{feed} · {clock(bot.t)} · paper[/]"),
        Text.from_markup(f"[grey50]EQUITY[/] [bold white]{money(eq)}[/]  [{col}]{money(pnl, True)} · {pct:+.2f}%[/]"),
    )
    return Panel(g, border_style="#1d3a4a", box=box.ROUNDED, padding=(0, 1))


def tredi_panel(bot: Bot) -> Panel:
    t = bot.t
    mood = bot.tredi.tick(t) if bot.booted else "boot"
    candle, h = ACCENT, 1
    if bot.broker.positions:
        u = bot.broker.unrealized(bot.m.books())
        candle = GREEN if u >= 0 else RED
        h = 2 if abs(u) > 40 else 1
    face = bot.tredi.face(mood, candle, h, boot=min(1.0, t / bot.cfg.boot_s))
    say = bot.tredi.bubble_text(t)
    lines = [Text.from_markup(f"[black on #f2fbff] {say} [/]" if say else " ", justify="center")]
    lines += [Text.from_markup(ln, justify="center") for ln in face]
    w, l = bot.tredi.wins, bot.tredi.losses
    lines.append(Text.from_markup(f"[grey50]mood[/] [bold]{mood}[/]   [{GREEN}]{w}W[/] [{RED}]{l}L[/]", justify="center"))
    return panel(Group(*lines), "TREDI", "v0.1")


def risk_panel(bot: Bot) -> Panel:
    eq = bot.equity()
    rc = bot.risk.cfg
    dd = bot.risk.drawdown(eq) if bot.booted else 0.0
    expo = bot.broker.open_notional(bot.m.books()) / eq if eq else 0
    n = 10
    ddb = int(min(1.0, dd / rc.max_drawdown) * n)
    exb = int(min(1.0, expo / rc.max_leverage) * n)
    state = bot.risk.state
    sc = {"ARMED": GREEN, "HALTED": RED}.get(state, "yellow")
    g = Table.grid(padding=(0, 1))
    g.add_column(style="grey62")
    g.add_column()
    g.add_column(justify="right")
    g.add_row("state", Text.from_markup(f"[bold {sc}]{state}[/]"), "")
    g.add_row("drawdown", Text.from_markup(f"[{RED}]{'█' * ddb}[/][grey23]{'░' * (n - ddb)}[/]"), f"{dd:.2%}/{rc.max_drawdown:.0%}")
    g.add_row("exposure", Text.from_markup(f"[{ACCENT}]{'█' * exb}[/][grey23]{'░' * (n - exb)}[/]"), f"{expo:.2f}x")
    g.add_row("kelly", f"p={bot.sizer.p:.2f}", f"b={bot.sizer.b:.2f}")
    g.add_row("1/4 kelly", f"{bot.sizer.full_kelly / 4:.3f}", "")
    g.add_row("latency", f"{bot.latency_ms:.0f}ms", "")
    return panel(g, "RISK ENGINE")


def watch_panel(bot: Bot) -> Panel:
    tb = Table(box=None, expand=True, padding=(0, 1), header_style="grey50")
    for c, j in [("PAIR", "left"), ("PRICE", "right"), ("24H", "right"), ("BID ◀ BOOK ▶ ASK", "left"), ("Z", "right"), ("", "left")]:
        tb.add_column(c, justify=j, no_wrap=True)
    held = {p.symbol: p for p in bot.broker.positions.values()}
    for s, b in bot.m.books().items():
        sg = bot.signals.get(s)
        share = sg.share if sg else 0.5
        z = sg.z if sg else 0.0
        nb = int(round(share * 12))
        bar = f"[{GREEN}]{'▮' * nb}[/][{RED}]{'▮' * (12 - nb)}[/] [grey62]{share:.2f}[/]"
        chg = bot.m.change_pct(s)
        zc = GREEN if z <= -bot.cfg.z_entry else RED if z >= bot.cfg.z_entry else "grey70"
        tag = ""
        if s in held:
            p = held[s]
            tag = f"[bold {GREEN if p.side == 'LONG' else 'magenta'}]● {p.side}[/]"
        tb.add_row(
            Text.from_markup(f"[bold {COIN.get(s, 'white')}]{s}[/]"),
            fmt_px(s, b.mid),
            Text.from_markup(f"[{GREEN if chg >= 0 else RED}]{chg:+.2f}%[/]"),
            Text.from_markup(bar),
            Text.from_markup(f"[{zc}]{z:+.2f}[/]"),
            Text.from_markup(tag),
        )
    return panel(tb, "WATCHLIST", f"perp · {bot.cfg.levels} levels")


def exec_panel(bot: Bot, rows: int = 9) -> Panel:
    tb = Table(box=None, expand=True, padding=(0, 1), header_style="grey50")
    for c, j in [("TIME", "left"), ("PAIR", "left"), ("SIDE", "left"), ("ENTRY → EXIT", "left"), ("WHY", "left"), ("PNL", "right")]:
        tb.add_column(c, justify=j, no_wrap=True)
    books = bot.m.books()
    for p in sorted(bot.broker.positions.values(), key=lambda p: -p.opened_t):
        u = (books[p.symbol].mid - p.entry) * p.qty * (1 if p.side == "LONG" else -1)
        tb.add_row(clock(p.opened_t), p.symbol, p.side, f"{fmt_px(p.symbol, p.entry)} → [{ACCENT}]OPEN[/]", "live",
                   Text.from_markup(f"[{GREEN if u >= 0 else RED}]{money(u, True)}[/]"), style="on #0b2230")
    for f in reversed(bot.ledger.fills[-rows:]):
        tb.add_row(clock(f.closed_t), f.symbol, f.side, f"{fmt_px(f.symbol, f.entry)} → {fmt_px(f.symbol, f.exit)}", f.exit_reason,
                   Text.from_markup(f"[{GREEN if f.pnl >= 0 else RED}]{money(f.pnl, True)}[/]"))
    n = len(bot.ledger.fills)
    return panel(tb, "EXECUTIONS", f"{n} filled")


def log_panel(bot: Bot, rows: int = 9) -> Panel:
    lines = []
    for t, s in list(bot.log)[-rows:]:
        col = GREEN if "+$" in s else RED if ("-$" in s or "HALT" in s) else ACCENT if s.startswith("order") else "grey70"
        ln = Text.from_markup(f"[grey42]{clock(t)}[/] [{col}]{escape(s)}[/]", overflow="ellipsis")
        ln.no_wrap = True
        lines.append(ln)
    return panel(Group(*lines) if lines else Text(""), "AGENT LOG")


def equity_panel(bot: Bot, width: int = 38) -> Panel:
    vals = [e for _, e in bot.ledger.curve] + [bot.equity()]
    pnl = bot.equity() - bot.cfg.equity
    col = GREEN if pnl >= 0 else RED
    st = bot.ledger.fills
    w = sum(f.pnl > 0 for f in st)
    body = Group(
        Text.from_markup(f"[{col}]{spark(vals, width)}[/]"),
        Text.from_markup(f"[grey50]session pnl[/] [{col} bold]{money(pnl, True)}[/]   [grey50]trades[/] {len(st)}  [{GREEN}]{w}W[/] [{RED}]{len(st) - w}L[/]"),
    )
    return panel(body, "EQUITY CURVE")


def screen(bot: Bot) -> Layout:
    root = Layout()
    root.split_column(Layout(header(bot), size=3), Layout(name="body"))
    root["body"].split_row(Layout(name="l", size=32), Layout(name="m", ratio=5), Layout(name="r", ratio=3))
    root["body"]["l"].split_column(Layout(tredi_panel(bot), size=15), Layout(risk_panel(bot)))
    root["body"]["m"].split_column(Layout(watch_panel(bot), size=8), Layout(exec_panel(bot)))
    root["body"]["r"].split_column(Layout(log_panel(bot)), Layout(equity_panel(bot), size=5))
    return root


def run(bot: Bot, minutes: float, speed: float = 4.0, fps: int = 12, console: Console | None = None):
    console = console or Console()
    steps_per_frame = max(1, int(round(speed / fps / bot.m.dt)))
    live_feed = type(bot.m).__name__ == "LiveMarket"
    end_t = minutes * 60
    try:
        with Live(screen(bot), console=console, refresh_per_second=fps, screen=True) as live:
            while bot.t < end_t:
                t0 = time.perf_counter()
                for _ in range(1 if live_feed else steps_per_frame):
                    bot.step()
                live.update(screen(bot))
                time.sleep(max(0.0, 1 / fps - (time.perf_counter() - t0)))
            stats = bot.finish()
            live.update(screen(bot))
            time.sleep(2.5)
    except KeyboardInterrupt:
        stats = bot.finish()
    return stats
