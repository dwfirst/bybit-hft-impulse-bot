# - ImpulseCatcher V5

[![Release](https://img.shields.io/badge/Release-v5.1.0-brightgreen?style=for-the-badge)](https://github.com/dwfirst/bybit-hft-impulse-bot/releases/latest) [![Downloads](https://img.shields.io/github/downloads/dwfirst/bybit-hft-impulse-bot/total?style=for-the-badge&color=blue)](https://github.com/dwfirst/bybit-hft-impulse-bot/releases/latest)

Experimental Bybit V5 perpetual futures scalping terminal built with Python, PyQt6, asyncio, and websockets. Designed to catch micro-rebounds right after liquidation cascades.

> **Disclaimer:** Research prototype only-not financial advice and not a money printer. Always run on **Bybit Testnet** first and use API keys with **Withdrawal disabled**.

![ImpulseCatcher UI](docs/screenshot.png)

## Concept & Core Logic

Instead of predicting trends, the bot monitors tick-by-tick publicTrade and -allLiquidation streams to spot climax exhaustion:

**Impulse - Exhaustion - Liquidation Cascade - Micro-Rebound**

- **Liquidation-Confirmed Entries:** Triggers only when price momentum aligns with a direction-matched liquidation cascade and exceeds the rolling 2h volume baseline.
- **Twin-Order Execution:** Enters with a 40% Market scout order + a 60% bounded Chase Limit order, protected by a server-side 14-period 1m ATR Stop-Loss.
- **ATR-Normalized Trailing & Anti-FOMO:** Scales trailing rollback distance to current 1m ATR, blocks overextended moves after consecutive 1m candles, and respects funding-rate blackout windows.
- **Persistent RiskGuard & Kill Switch:** Enforces daily max loss and consecutive loss limits across restarts, with an instant **F12** emergency Kill Switch.

## Quick Start

1. **Install (Python 3.11+):**
   ```powershell
   git clone https://github.com/dwfirst/bybit-hft-impulse-bot.git
   cd bybit-hft-impulse-bot
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```
2. **Configure:** Copy config.example.json to config.json (never commit it) and set your Bybit Testnet API keys, deposit_usdt, and monitored_coins.
3. **Run:** Double-click un_terminal.bat on Windows (or run python main.py on macOS/Linux). Press **F12** while the window is focused to cancel all orders and close positions.

## Architecture

- main.py - Async orchestrator bridging `asyncio` (qasync) and PyQt6.
- engine/ - NTP time sync, WebSocket feeds, tick/liquidation processor, 1m ATR analyzer, and RiskGuard.
- -trading/ - Rate-limited Bybit V5 REST client, twin-order manager, and trailing position tracker.
- ui/ - PyQt6 control terminal with live parameter sliders and audio/console alerts.

## License

MIT - see LICENSE. Built in collaboration with Gemini, Cursor, and DeepSeek; reviewed and tested by the author.