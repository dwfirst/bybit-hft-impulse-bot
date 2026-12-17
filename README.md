# ImpulseCatcher V5

[![Download](https://img.shields.io/github/v/release/dwfirst/=for-the-badge&color=brightgreen)](https://github.comdwfirst/bybit-hft-impulse-bot/releases/latest) [![Downloads](https://img.shields.io/github/downloads/dwfirst/bybit-hft-impulse-bot/total?style=for-the-badge&color=blue)](https://github.comdwfirst/bybit-hft-impulse-bot/releases/latest)

Experimental Bybit V5 scalping terminal (PyQt6 + asyncio + websockets). Testnet only.

![UI](docs/screenshot.png)

## Quick Start
1. Copy `config.example.json` to `config.json` and set Testnet API keys.
2. Run `run_terminal.bat` (Windows) or `python main.py` (macOS/Linux).
3. Press **F12** while focused for the emergency Kill Switch.

## Structure
- `main.py` — orchestrator | `engine/` — tick and liquidation feed, ATR, RiskGuard
- `trading/` — Bybit V5 client & orders | `ui/` — PyQt6 control terminal
