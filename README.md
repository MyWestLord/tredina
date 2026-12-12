<p align="center">
  <img src="assets/tredina-banner.jpg" alt="TREDINA: a tiny robot that trades your terminal" width="100%">
</p>

<h1 align="center">TREDINA</h1>

<p align="center">
  <b>A tiny robot that trades your terminal.</b><br>
  It reads 30 levels of the order book, sizes every trade with ¼ Kelly,<br>
  falls asleep the second it's down 4%, and gets <code>$ $</code> eyes when it wins.
</p>

<p align="center">
  <a href="https://github.com/MyWestLord/tredina/actions/workflows/ci.yml"><img src="https://github.com/MyWestLord/tredina/actions/workflows/ci.yml/badge.svg" alt="tests"></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-38e6ff" alt="python 3.10+">
  <img src="https://img.shields.io/badge/dependencies-1%20(rich)-5ef0a6" alt="1 dependency">
  <img src="https://img.shields.io/badge/mode-paper%20only-ff7ad9" alt="paper only">
  <img src="https://img.shields.io/badge/license-MIT-dfe8f2" alt="MIT">
</p>

<p align="center">
  <img src="assets/tredi-lfg.gif" alt="TREDI closing a BTC long for +$194.78" width="360">
</p>

---

## 10 seconds to a robot trader

```bash
pipx install git+https://github.com/MyWestLord/tredina
tredina
```

That's it. TREDI boots up, says gm, plugs into 4 markets and starts trading a $25,000 paper account in your terminal.

<p align="center">
  <img src="assets/terminal.gif" alt="tredina run: the live terminal" width="100%">
</p>

No API keys. No exchange account. No way to lose real money, because TREDINA **never sends a real order**. It's a paper broker on purpose.

---

## How TREDI actually trades

Most bots buy because a line crossed another line. TREDI buys when **price got pushed somewhere the order book doesn't believe**.

| # | Step | What happens | Default |
|---|------|--------------|---------|
| 1 | **Arm risk first** | The kill switch is set before the first order. Down 4% from peak equity → flatten everything, halt for the day. | `--max-dd 0.04` |
| 2 | **Read the book** | Every tick, all 4 coins, 30 levels deep. Bid share = depth-weighted bids / (bids + asks). 0.50 is balanced. | `30 levels` |
| 3 | **Wait for the stretch** | Rolling z-score of price vs its last 60s. Nothing happens until price is ≥ 2 standard deviations away. | `--z 2.0` |
| 4 | **Confirm with the book** | Stretched **down** + bids leaning in (share ≥ 0.62) → **LONG**. Stretched **up** + asks leaning in (share ≤ 0.38) → **SHORT**. Either alone is ignored. | `--imbalance 0.62` |
| 5 | **Size with ¼ Kelly** | Win rate *p* and payoff *b* are learned from its own trades, shrunk toward a cautious prior. Stake = ¼ × (p − (1−p)/b), capped at 0.6% equity at risk. If Kelly says 0, TREDI stops trading. | `--kelly 0.25` |
| 6 | **Exit like a grown-up** | Hard stop at −0.25%. Trailing stop arms at +0.30%. Takes profit when the stretch snaps back. Max hold 3 minutes. | `--stop 0.25` |

The whole strategy fits on one screen: [`strategy/signal.py`](tredina/strategy/signal.py), [`strategy/sizing.py`](tredina/strategy/sizing.py), [`risk/engine.py`](tredina/risk/engine.py).

```text
00:00:04  risk.arm(max_dd=0.04, stop=0.25%, lev≤2x)
00:01:16  order SHORT SOL · z=+3.59 · imbalance 0.35 · 1/4 kelly $50,129
00:01:35  close SHORT SOL · reverted · +$155.08
00:02:17  order SHORT ETH · z=+2.45 · imbalance 0.35 · 1/4 kelly $50,656
00:02:39  close SHORT ETH · reverted · +$146.29
00:02:43  order LONG XRP · z=-2.49 · imbalance 0.62 · 1/4 kelly $50,948
00:02:57  close LONG XRP · stop · -$161.22
```

---

## TREDI has feelings

The face is the status bar. You can read the account from across the room.

<p align="center"><img src="assets/faces.jpg" alt="TREDI's moods" width="100%"></p>

The antenna is a live candle too: **green** while the open trade is winning, **red** while it's losing, **cyan** when flat. When the kill switch fires, TREDI closes its eyes and says *"max drawdown hit. going to sleep."*

```bash
tredina faces      # meet all of them in your terminal
```

---

## Backtest

```bash
tredina backtest --hours 1
```

```text
         TREDI · session report (paper)
  equity                $25,000.00 → $27,384.35
  pnl                       +$2,384.35 (+9.54%)
  trades                   82  (61W / 21L, 74%)
  profit factor                            1.88
  avg win / avg loss           $83.52 / $129.06
  best / worst              +$319.47 / -$186.72
  max drawdown                            1.56%
  fees paid                           $1,317.64
```

Same command, 10 different seeds, 1 hour each:

| seed | trades | W / L | return | profit factor | max DD | what happened |
|-----:|-------:|------:|-------:|--------------:|-------:|---------------|
| 1 | 86 | 63 / 23 | +9.75% | 2.07 | 2.00% | |
| 2 | 86 | 63 / 23 | +10.01% | 2.35 | 1.34% | |
| 3 | 88 | 59 / 29 | +2.08% | 1.23 | 2.48% | |
| 4 | 89 | 60 / 29 | +4.62% | 1.47 | 1.86% | |
| 5 | 82 | 61 / 21 | +9.54% | 1.88 | 1.56% | default demo |
| 6 | 88 | 63 / 25 | +5.10% | 1.31 | 4.02% | kill switch fired in the last 2 seconds |
| 7 | 17 | 7 / 10 | −0.97% | 0.39 | 1.00% | Kelly hit 0 after 17 trades, TREDI stood down |
| 8 | 71 | 49 / 22 | +3.73% | 1.40 | 2.67% | |
| 9 | 71 | 54 / 17 | +13.37% | 2.65 | 1.74% | |
| 10 | 76 | 47 / 29 | +1.32% | 1.10 | 4.05% | kill switch fired at 53 min |

> [!WARNING]
> **Read this before you screenshot the table.** These numbers come from TREDINA's built-in **synthetic** market. In that market, resting liquidity leans against price stretches by construction, which is exactly what the signal hunts for, so the strategy has an edge *there by design*. Real markets are adversarial, faster and full of people running the same idea. The simulator shows you how the machine behaves (sizing, stops, the kill switch, the moods), not what it would earn. Nothing here is financial advice.

The interesting rows are 6, 7 and 10. That's the risk engine and the Kelly sizer doing their job.

---

## Real order books, still zero risk

Point the paper broker at live public books (read-only, no keys):

```bash
pipx install "tredina[live] @ git+https://github.com/MyWestLord/tredina"
tredina run --feed live --exchange binance
```

TREDI fills paper orders against the real depth it sees. It still cannot place a real order. That's deliberate.

---

## Under the hood

```mermaid
flowchart LR
    F["market feed<br/>sim or live (ccxt)"] --> B["OrderBook<br/>30 levels · bid share"]
    B --> S["StretchSignal<br/>z-score + book lean"]
    S --> K["KellySizer<br/>¼ Kelly · learned p, b"]
    K --> R{"RiskEngine<br/>4% kill switch · stops · leverage"}
    R -->|ok| P["PaperBroker<br/>walks the book · fees"]
    P --> L["Ledger<br/>JSONL journal · stats"]
    P --> T["TREDI<br/>face · antenna · lines"]
    L --> U["rich terminal"]
    T --> U
```

```text
tredina/
├── market/      book.py (L2 math) · sim.py (deterministic market) · live.py (ccxt, read-only)
├── strategy/    signal.py (stretch + lean) · sizing.py (fractional Kelly)
├── risk/        engine.py (kill switch, stops, trailing, cooldown, leverage cap)
├── execution/   paper.py (book-walking fills, fees)
├── bot.py       the loop
├── ledger.py    journal + stats
├── mascot.py    TREDI
└── tui.py       the terminal
```

## All the knobs

| flag | default | meaning |
|------|---------|---------|
| `--feed` | `sim` | `sim` or `live` |
| `--symbols` | `BTC,ETH,SOL,XRP` | what to watch |
| `--equity` | `25000` | paper starting balance |
| `--z` | `2.0` | stretch needed to enter |
| `--imbalance` | `0.62` | book lean needed to confirm |
| `--kelly` | `0.25` | Kelly fraction |
| `--max-dd` | `0.04` | kill switch |
| `--stop` | `0.25` | hard stop, % |
| `--leverage` | `2.0` | max open notional / equity |
| `--minutes` | `15` | session length (`run`) |
| `--speed` | `6` | sim seconds per real second (`run`) |
| `--journal` | | write every fill to a JSONL file |
| `--seed` | `5` | change the market |

## FAQ

**Will this make me rich?**
No. It will make you a better-informed person who owns a very cute robot.

**Can I make it trade real money?**
Not out of the box, and that's on purpose. If you wire an exchange adapter yourself, you own every consequence. Run it on paper for weeks first. Then run it on paper some more.

**Why ¼ Kelly and not full Kelly?**
Full Kelly maximizes growth only if your estimate of the edge is perfect. It never is. ¼ Kelly gives up a little growth for a lot less pain.

**Why does it stop trading sometimes?**
Either the 4% kill switch fired, or its own Kelly estimate fell to 0. A bot that knows when it has no edge is rarer than one that wins.

## Roadmap

- [ ] `tredina replay` for recorded order books
- [ ] more moods (TREDI should look nervous near the kill switch)
- [ ] per-coin parameter sweeps
- [ ] web dashboard with the 3D TREDI

## Development

```bash
git clone https://github.com/MyWestLord/tredina && cd tredina
pip install -e ".[dev]"
pytest
```

---

<p align="center">
  MIT © 2026 <a href="https://github.com/MyWestLord">MyWestLord</a><br>
  <sub>Paper trading software for learning. Not financial advice. TREDI is not a licensed anything.</sub>
</p>
