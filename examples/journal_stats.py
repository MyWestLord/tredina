"""Run a headless session, write a JSONL journal, then read it back.

    python examples/journal_stats.py
"""
import json
from pathlib import Path

from tredina.bot import Bot, BotConfig
from tredina.market.sim import SimMarket

path = Path("tredi_journal.jsonl")
path.unlink(missing_ok=True)
bot = Bot(SimMarket(seed=5), BotConfig(seed=5, journal=path))
stats = bot.run(30 * 60)

fills = [json.loads(line) for line in path.read_text().splitlines()]
by_coin = {}
for f in fills:
    by_coin.setdefault(f["symbol"], 0.0)
    by_coin[f["symbol"]] += f["pnl"]

print(f"{stats.trades} trades, {stats.ret_pct:+.2f}%")
for coin, pnl in sorted(by_coin.items(), key=lambda kv: -kv[1]):
    print(f"  {coin}: {'+' if pnl >= 0 else '-'}${abs(pnl):,.2f}")
