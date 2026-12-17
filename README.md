# ⚡ ImpulseCatcher V5

[![Download Latest](https://img.shields.io/github/v/release/dwfirst/=for-the-badge&label=Download%20Latest&color=brightgreen)](https://github.comdwfirst/bybit-hft-impulse-bot/releases/latest) [![Downloads](https://img.shields.io/github/downloads/dwfirst/bybit-hft-impulse-bot/total?style=for-the-badge&color=blue)](https://github.comdwfirst/bybit-hft-impulse-bot/releases/latest)

Experimental Bybit V5 perpetual futures scalping terminal (PyQt6 + asyncio + websockets). Catches micro-rebounds after liquidation cascades.

> **Disclaimer:** Research prototype only—not financial advice and not production-ready. Always test on **Bybit Testnet** first and use API keys with **Withdrawal disabled**.

![UI](docs/screenshot.png)

## How It Works

1. **Stream & Warmup:** Syncs time with Bybit, seeds a 2h rolling volume baseline from 1m REST klines, and subscribes to publicTrade and llLiquidation streams.
2. **Signal & Filters:** Detects tick-level momentum confirmed by a direction-matched liquidation cascade, filtered by consecutive 1m candle anti-FOMO rules and funding-rate blackout windows.
3. **Execution & Risk:** Places direction-aware twin orders (40% Market + 60% bounded Chase Limit) with a server-side 14-period 1m ATR stop-loss, ATR-normalized trailing exit, and persistent daily/consecutive loss limits (RiskGuard).

## Quick Start

1. **Install (Python 3.11+):**
   ```powershell
   git clone https://github.comdwfirst/bybit-hft-impulse-bot.git
   cd bybit-hft-impulse-bot
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```
2. **Configure:** Copy config.example.json to config.json (never commit it) and add your Bybit Testnet API keys, deposit_usdt, and symbols.
3. **Run:** Launch un_terminal.bat on Windows (or python main.py on macOS/Linux). Press **F12** while focused to trigger the emergency **Kill Switch**.

## Project Layout

- main.py — Async orchestrator (qasync + PyQt6).
- engine/ — Time sync, WebSocket feeds, tick/liquidation processor, 1m ATR analyzer, and RiskGuard.
- 	rading/ — Rate-limited Bybit V5 REST client, twin-order manager, and trailing position tracker.
- ui/ — PyQt6 control terminal and alert triggers.

## Known Limitations

- **No live PnL published:** Thresholds are design targets; 48h Testnet run is still pending.
- **ATR warmup:** Falls back to a fixed 1.5% stop until 14 completed 1m candles are collected.
- **Client-side Kill Switch:** F12 requires window focus; no server-side dead-man's switch.

## License

MIT — see LICENSE. Built with assistance from Gemini, Cursor, and DeepSeek; reviewed and tested by the author.