# ⚡ ImpulseCatcher V5

[![Download Latest](https://img.shields.io/github/v/release/dwfirst/=for-the-badge&label=Download%20Latest&color=brightgreen)](https://github.com/dwfirst/bybit-hft-impulse-bot/releases/latest) [![Downloads](https://img.shields.io/github/downloads/dwfirst/bybit-hft-impulse-bot/total?style=for-the-badge&color=blue)](https://github.com/dwfirst/bybit-hft-impulse-bot/releases/latest)

> Research prototype of a semi-automated HFT terminal for scalping Bybit perpetual futures. Catches the first micro-rebound after a liquidation cascade.

**Status: prototype / work in progress. Not production-ready. No live PnL published.**
![ImpulseCatcher UI](docs/screenshot.png)

[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![PyQt6](https://img.shields.io/badge/PyQt6-6.x-41CD52?logo=qt&logoColor=white)](https://pypi.org/project/PyQt6/)
[![Bybit V5](https://img.shields.io/badge/Bybit-API%20V5-F7A600)](https://bybit-exchange.github.io/docs/v5/intro)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

---

## ⚠️ Disclaimer

**This is not financial advice and not a money printer.** It is an experimental research tool for traders who understand derivatives, funding, liquidations, and slippage.

- Leveraged futures trading can result in **total loss of your deposit**.
- The author is **not responsible** for losses, API errors, network failures, or bugs.
- Before any live use:
  - Run for **48h on Bybit Testnet** with micro size.
  - Use API keys with **`Withdrawal — Disabled`**.
  - Understand funding, slippage, and exchange rate limits.
- **No live PnL is published.** All thresholds in this repo are design targets, not measured results.

## Acknowledgments

This project was built in collaboration with several AI coding tools across 
different stages of development:

- **Gemini** — initial prototype and architectural foundation.
- **Cursor (Composer)** — iterative fixes and refinement of the early codebase.
- **DeepSeek** (deepseek-chat) — final hardening, refactoring, and documentation 
  (P3 entry guard, P4 throttled REST, P5 instruments-info, kill switch resilience, 
  logging, and this README).

The human author reviewed, tested, and validated every line, and takes full 
responsibility for the final code. AI was a tool, not an autonomous agent — but 
genuinely useful, and its contribution is gratefully acknowledged.

Thanks also to the open-source community behind Bybit V5 API, pybit, PyQt6, 
qasync, and websockets — without these tools this project would not exist.

## 🎯 Concept

The bot does **not** try to predict trends. It exploits a specific microstructure pattern at the climax of a panic move:

```
Impulse ➡️ Exhaustion ➡️ Liquidation cascade ➡️ V-shaped rebound
```

It consumes tick-by-tick `publicTrade` and liquidation events, detects momentum acceleration confirmed by a liquidation cascade, and enters on the first pullback from the peak. Derived 1m candles power the anti-FOMO filter and ATR; the signal itself remains tick-driven.

**Tick-driven signals with 1m candle context for filtering and volatility.**

---

## 🧠 What's implemented

- **Async engine** — asyncio + `pybit` V5 + `qasync` + PyQt6.
- **Tick-based momentum detection** with explicit **UP / DOWN** direction.
- **Direction-aware orders** — Long or Short based on signal direction.
- **Twin entry** — Market scout (40%) + a 60% Limit add with up to three bounded price amendments, plus a **server-side SL**.
- **RiskGuard** — daily max loss, max consecutive losses, automatic day rollover.
- **PnL reporting** — every closed position reports realized PnL back to RiskGuard.
- **Real avgPrice** — read from the exchange after entry, used by the tracker for accurate trailing.
- **Trailing exit** — rollback distance is normalized to the rolling 14-period 1m ATR, with the percentage setting as a pre-ATR fallback.
- **Dynamic 2h volume baseline** — per-symbol rolling trade volume, optionally warmed from 120 one-minute REST klines at startup.
- **Liquidation-confirmed impulses** — Bybit V5 `allLiquidation.<symbol>` cascade direction and notional must confirm momentum before triggering.
- **14-period 1m ATR** — built from completed trade-derived candles and used to scale server stop-loss distance and trailing rollback.
- **Anti-FOMO candle filter** — blocks entries after the configured run of consecutive 1m candles in the impulse direction.
- **Kill Switch (F12)** — cancels all orders and closes all positions.
- **RiskGuard persistence** — atomic JSON state file survives restarts; day-rollover safe.
- **REST throttling** — global `RateLimiter` in `client_init` (default 120 ms).
- **Dynamic `recvWindow`** — resolved from `TimeSynchronizer.get_recv_window()` with config fallback.
- **`orderLinkId` on all orders** — Market / Limit / Close; returned in `order_report` for future reconciliation.

- **Entry guard (P3)** — per-symbol in-flight lock + configurable cooldown (`slider_entry_cooldown_sec`).
- **Throttled REST proxy (P4)** — all REST calls go through `client_init.throttled_call`, no fallback path.
- **Instruments-info rounding (P5)** — `warmup_instruments()` fetches `qtyStep`/`tickSize` at startup; fallback to hardcoded step if REST unavailable.
- **Funding-rate blackout** — 30 s before / 15 s after settlement (commit `49c2efe`).
- **Periodic position existence check** — `get_positions` every 5 s; detects externally closed positions (commit `c97d8f3`).
- **Leverage from config** — `slider_7_leverage_multiplier` controls leverage (no more hardcoded 20x).
- **Kill switch resilience** — `cancel_all_orders_for_safety` and `close_market_position` survive missing API keys.
- **UI logging** — UI callback mirrors to console and `bot_debug.log`.

## 🚧 What's NOT implemented yet

- Space / Escape hotkeys and a modal popup — `F12` works only when the window has focus.
- ATR requires 14 completed 1m candles to warm up; the stop falls back to 1.5% until then.
- A live 48h Bybit Testnet run and published PnL remain outstanding.

---

## 🏗 Architecture

Three isolated async layers communicating through shared state and callbacks:

```
┌──────────────────────┐   ┌──────────────────────┐   ┌──────────────────────┐
│        ENGINE        │── │       TRADING        │── │          UI          │
│  ticks, momentum,    │   │  orders, positions,  │   │  PyQt6, sliders,     │
│  direction, RiskGuard│   │  trailing, PnL       │   │  popup, Kill Switch  │
└──────────────────────┘   └──────────────────────┘   └──────────────────────┘
```

### Project tree

```
ImpulseCatcherV5/
├── main.py                     # Orchestrator
├── config.example.json         # Config template (copy to config.json)
├── requirements.txt
├── run_terminal.bat
├── LICENSE
├── README.md
│
├── engine/
│   ├── time_sync.py            # NTP sync + recvWindow (partially wired)
│   ├── ws_connector.py         # WebSocket publicTrade + allLiquidation
│   ├── hft_processor.py        # Rolling volume, confirmed momentum, anti-FOMO
│   ├── risk_guard.py           # Daily loss limit, consecutive losses
│   └── market_analyzer.py      # Derived 1m candles, ATR, trend exhaustion
│
├── trading/
│   ├── client_init.py          # pybit V5 HTTP session
│   ├── order_manager.py        # Twin order, ATR stop, bounded limit chase
│   └── position_tracker.py     # ATR-normalized trailing, RiskGuard PnL
│
└── ui/
    ├── interface.py            # PyQt6 sliders + Kill Switch
    └── popup_trigger.py        # Alert (print + beep; modal popup planned)
```

### How the orchestra plays

1. `main.py` calls `time_sync.sync_with_bybit()`.
2. Launches `interface.py` on the main thread via `qasync`.
3. Background: `ws_connector` subscribes to `publicTrade` and `allLiquidation` for all monitored symbols; REST klines optionally seed the 2h volume baseline.
4. `hft_processor` confirms momentum with a direction-matched liquidation cascade, then returns `TRIGGERED` / `ENTRY` events with a `direction` and current ATR.
5. On `ENTRY`, `main.py` checks `RiskGuard.can_trade()`, then calls `order_manager.execute_twin_entry(coin, price, direction)`.
6. On success, `position_tracker.track_position_loop()` manages the position: trailing activation → rollback exit → PnL report to RiskGuard.

---

##  Config

Copy `config.example.json` to `config.json` and fill in:

- `api.api_key`, `api.api_secret` — **use testnet first** (`api.testnet: true`).
- `risk_management.deposit_usdt` — your actual starting balance in USDT. **Required for daily loss limits to work.**
- `assets.monitored_coins` — symbols to scan.
- `sliders.*` — tuning parameters, editable from the UI at runtime.
- `sliders.slider_entry_cooldown_sec` — per-symbol cooldown after a successful entry (default 60s, P3).

**Never commit `config.json`.** It is listed in `.gitignore`.

---

##  Quick start

### Requirements

- Python **3.11+**
- Windows 10/11 / macOS / Linux
- Bybit **UTA** (Unified Trading Account)
- API keys with **withdrawal disabled**

### Install

```bash
git clone https://github.com/dwfirst/bybit-hft-impulse-bot.git
cd bybit-hft-impulse-bot
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS / Linux:
source .venv/bin/activate

pip install -r requirements.txt
```

### Configure

```bash
cp config.example.json config.json
```

Edit `config.json` — fill in API keys (testnet), `deposit_usdt`, and symbol list.

### Run

**Windows (one-click):**
~~~
run_terminal.bat
~~~

**Any OS (manual):**
~~~
python main.py
~~~

> `run_terminal.bat` is Windows-only. On macOS/Linux, use `python main.py` directly (venv setup: `python3 -m venv hft_env && source hft_env/bin/activate && pip install -r requirements.txt`).

On startup the bot:

1. Syncs time with Bybit.
2. Warms the rolling volume baseline from REST klines when API access is configured.
3. Opens WebSocket subscriptions to `publicTrade` and `allLiquidation`.
4. Displays the PyQt6 terminal with sliders.

**Hotkeys:**
- `F12` — **KILL SWITCH** (works when the terminal window has focus).

---

##  Roadmap

- [x] Async engine (asyncio + pybit V5 + qasync + PyQt6)
- [x] Tick-based momentum detection with UP/DOWN direction
- [x] Direction-aware twin orders (Long/Short)
- [x] RiskGuard with PnL reporting
- [x] Real `avgPrice` from exchange after entry
- [x] Kill Switch (F12)
- [x] `allLiquidation` stream subscription and liquidation-confirmed momentum
- [x] Rolling per-symbol 2h volume baseline with optional REST kline warmup
- [x] Anti-FOMO filter (consecutive 1m candle counter)
- [x] 14-period 1m ATR stop and normalized trailing exit
- [x] Bounded Chase Limit amendments for the limit leg
- [x] API throttle + rate-limit backoff
- [x] Instruments-info rounding for Price/Qty (P5)
- [ ] Space / Escape hotkeys + modal popup
- [x] Dynamic `recvWindow` wired into `client_init`
- [x] RiskGuard state persistence (JSON/SQLite)
- [x] Funding-rate blackout window
- [ ] 48h Bybit Testnet run

---

## 🛠 Tech stack

- **Python 3.11+** — core
- **asyncio** — async engine
- **pybit V5** — official Bybit SDK
- **PyQt6** — GUI
- **qasync** — bridge between asyncio and the Qt event loop
- **websockets** — HFT streams
- **aiohttp** — REST calls in `time_sync`

---

## ⚠️ Known limitations

These are documented on purpose. A serious trading tool is defined by what it honestly admits it does not yet do.

1. **No live PnL is published.** All thresholds are design targets.
2. **ATR warmup is candle-dependent.** Until 14 completed 1m candles exist, the server stop falls back to 1.5% and trailing uses the configured percentage fallback.
3. **Chase Limit is bounded.** The limit remainder is amended at most three times over a short timeout and then cancelled; it is not an indefinite repricing strategy.
4. **Kill Switch is client-side only.** No server-side dead-man's switch.
5. **Volume warmup is optional.** Without REST access the rolling baseline starts from live trades and builds over time.

---

## 🤝 Contributing

Pull requests are welcome. For bugs, open an issue with logs from `bot_debug.log` (**redact secrets first**).

Before submitting a PR: `pytest -v && ruff check . && black .`

---

## 📄 License

MIT — see [LICENSE](LICENSE).

---

## 🔗 References

- [Bybit API V5 Docs](https://bybit-exchange.github.io/docs/v5/intro)
- [pybit SDK](https://github.com/bybit-exchange/pybit)
- [PyQt6 Docs](https://www.riverbankcomputing.com/static/Docs/PyQt6/)

---

> ⚡ **Remember:** the market is fractal; risk is not. Trade only what you can afford to lose.
