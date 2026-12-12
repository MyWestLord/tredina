"""TREDI, the little robot that does the clicking.

TREDI's face is a status display you can read from across the room:

    idle   ●   ●     watching the books
    long   ▲   ▲     just bought
    short  ▼   ▼     just sold
    win    $   $     closed green
    loss   ×   ×     stop hit (it's fine)
    happy  ^   ^     session green
    halted ─   ─     kill switch fired, asleep

The antenna is a live candle: green and taller while the open position is
winning, red while it is losing, cyan when flat.
"""
from __future__ import annotations

import random
from dataclasses import dataclass

EYES = {
    "off": ("     ", "dim"),
    "boot": (None, "cyan"),
    "idle": ("●   ●", "bright_cyan"),
    "blink": ("─   ─", "bright_cyan"),
    "look": ("◑   ◑", "bright_cyan"),
    "long": ("▲   ▲", "bright_green"),
    "short": ("▼   ▼", "magenta"),
    "win": ("$   $", "bright_green"),
    "big": ("$   $", "bold bright_green"),
    "loss": ("×   ×", "bright_red"),
    "happy": ("^   ^", "bright_cyan"),
    "wink": ("^   -", "bright_cyan"),
    "halted": ("─   ─", "grey50"),
}
MOUTH = {
    "off": " ", "boot": " ", "idle": "◡", "blink": "◡", "look": "o", "long": "◡", "short": "◡",
    "win": "▽", "big": "▽", "loss": "∩", "happy": "▽", "wink": "◡", "halted": "z",
}

LINES = {
    "boot": ["gm.", "13/13 parts locked. 0 faults.", "coffee loaded. books loading."],
    "scan": ["scanning 4 markets…", "30 levels deep. nobody's hiding.", "waiting for the book to tilt.",
             "patience is a position.", "no setup, no trade."],
    "long": ["bids are stacking. in.", "long. stretched too far down.", "buying what they're dumping."],
    "short": ["asks are stacking. short.", "short. stretched too far up.", "selling what they're chasing."],
    "win": ["+${pnl:.2f}", "paid. +${pnl:.2f}", "+${pnl:.2f}. next.", "that one's for the ledger."],
    "big": ["+${pnl:.2f} LFG", "+${pnl:.2f}. i felt that.", "+${pnl:.2f}. call your mom."],
    "loss": ["stop hit. it's fine.", "-${pnl:.2f}. the stop did its job.", "cut it. next."],
    "halted": ["max drawdown hit. going to sleep.", "kill switch. see you tomorrow."],
    "noedge": ["no edge. sitting this one out.", "kelly says no. i listen to kelly."],
    "end": ["same time tomorrow?", "session closed. ledger committed."],
}


@dataclass
class Bubble:
    text: str
    until: float


class Tredi:
    def __init__(self, seed: int = 7, big_win_usd: float = 150.0) -> None:
        self.rng = random.Random(seed)
        self.mood = "off"
        self.mood_until = 0.0
        self.base = "boot"
        self.bubble: Bubble | None = None
        self.big_win_usd = big_win_usd
        self.wins = 0
        self.losses = 0

    # ----------------------------------------------------------- events
    def say(self, key: str, t: float, hold: float = 5.0, **kw) -> None:
        self.bubble = Bubble(self.rng.choice(LINES[key]).format(**kw), t + hold)

    def flash(self, mood: str, t: float, hold: float) -> None:
        self.mood, self.mood_until = mood, t + hold

    def on_boot(self, t: float) -> None:
        self.base = "idle"
        self.say("boot", t)

    def on_open(self, side: str, t: float) -> None:
        self.flash("long" if side == "LONG" else "short", t, 3.0)
        self.say("long" if side == "LONG" else "short", t, 4.0)

    def on_close(self, pnl: float, t: float) -> None:
        if pnl >= self.big_win_usd:
            self.flash("big", t, 5.0)
            self.say("big", t, 6.0, pnl=pnl)
        elif pnl > 0:
            self.flash("win", t, 3.0)
            self.say("win", t, 4.0, pnl=pnl)
        else:
            self.flash("loss", t, 4.0)
            self.say("loss", t, 5.0, pnl=-pnl)
        self.wins += pnl > 0
        self.losses += pnl <= 0

    def on_halt(self, t: float) -> None:
        self.base = "halted"
        self.flash("halted", t, 1e9)
        self.say("halted", t, 1e9)

    def on_end(self, t: float, green: bool) -> None:
        self.base = "happy" if green else "idle"
        self.say("end", t, 1e9)

    def tick(self, t: float) -> str:
        if t >= self.mood_until and self.mood != "halted":
            self.mood = self.base
        if self.mood == "idle":
            ph = t % 6.0
            if ph < 0.15:
                return "blink"
            if 3.0 < ph < 3.8:
                return "look"
            if self.bubble is None or t > self.bubble.until:
                if self.rng.random() < 0.01:
                    self.say("scan", t)
        if self.mood == "happy" and int(t * 2) % 9 == 0:
            return "wink"
        return self.mood

    def bubble_text(self, t: float) -> str:
        return self.bubble.text if self.bubble and t <= self.bubble.until else ""

    # ----------------------------------------------------------- drawing
    @staticmethod
    def face(mood: str, candle: str = "cyan", candle_h: int = 1, boot: float = 1.0) -> list[str]:
        """Rich-markup lines, 15 cells wide."""
        eyes, col = EYES.get(mood, EYES["idle"])
        if mood == "boot" or eyes is None:
            n = int(round(boot * 5))
            eyes, col = "▓" * n + "░" * (5 - n), "cyan"
        mouth = MOUTH.get(mood, "◡")
        body = "█" if candle_h >= 2 else "▄"
        lines = [
            f"       [{candle}]•[/]       ",
            f"       [{candle}]{body}[/]       ",
            f"       [{candle}]│[/]       ",
            "   ╭───┴───╮   ",
            f" ▐ │ [{col}]{eyes}[/] │ ▌ ",
            f"   │   [{col}]{mouth}[/]   │   ",
            "   ╰──┬─┬──╯   ",
            "    ╭─┴─┴─╮    ",
            "    │ ◉ T │    ",
            "    ╰─────╯    ",
        ]
        if mood == "big":
            lines[3] = "  ✦╭───┴───╮✦  "
            lines[6] = "  ✦╰──┬─┬──╯✦  "
        if mood == "loss":
            lines[4] = f" ▐ │ [{col}]{eyes}[/] │ ▌[bright_blue]'[/]"
        return lines
