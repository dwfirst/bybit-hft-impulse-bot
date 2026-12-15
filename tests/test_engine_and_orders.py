import asyncio
import json
import sys
import time
from pathlib import Path
from unittest.mock import MagicMock

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine.hft_processor import HFTProcessor
from engine.market_analyzer import MarketAnalyzer
from trading.order_manager import TwinOrderExecutor


@pytest.fixture
def cfg():
    data = json.loads((ROOT / "config.example.json").read_text(encoding="utf-8"))
    data["assets"]["monitored_coins"] = ["BTC", "SOL"]
    data["sliders"]["slider_1_momentum_threshold_pct"] = 1.0
    data["sliders"]["slider_2_panic_window_sec"] = 5.0
    data["sliders"]["slider_4_rebound_entry_trigger_pct"] = 0.5
    data["sliders"]["slider_3_liquidation_volume_threshold_usdt"] = 100.0
    return data


def test_hft_processor_up_impulse_and_rebound_entry(cfg):
    proc = HFTProcessor(cfg)

    # 1. Стартовый тик
    r1 = proc.process_new_tick("BTC", price=100.0, volume=10.0, timestamp_ms=100_000)
    assert r1["status"] == "SCANNING"

    # 2. Резкий импульс вверх (+2%) с объёмом выше базового -> TRIGGERED (UP)
    r2 = proc.process_new_tick("BTC", price=102.0, volume=200.0, timestamp_ms=100_100)
    assert r2["status"] == "SCANNING"
    r2 = proc.process_new_liquidation(
        "BTC", side="Buy", quantity=2, price=102.0, timestamp_ms=100_150
    )
    assert r2["status"] == "TRIGGERED"
    assert r2["direction"] == "UP"

    # 3. Небольшой откат (меньше 0.5%) -> ждём ребаунд
    r3 = proc.process_new_tick("BTC", price=101.8, volume=10.0, timestamp_ms=100_200)
    assert r3["status"] == "WAIT_REBOUND"

    # 4. Откат >= 0.5% от пика 102.0 (<= 101.49) -> ENTRY
    r4 = proc.process_new_tick("BTC", price=101.4, volume=15.0, timestamp_ms=100_300)
    assert r4["status"] == "ENTRY"
    assert r4["direction"] == "UP"
    assert proc.coin_states["BTC"] == "IN_POSITION"


def test_hft_processor_down_impulse_and_rebound_entry(cfg):
    proc = HFTProcessor(cfg)
    proc.process_new_tick("SOL", price=100.0, volume=10.0, timestamp_ms=200_000)

    # Резкий пролив вниз (-2%) -> TRIGGERED (DOWN)
    proc.process_new_tick("SOL", price=98.0, volume=200.0, timestamp_ms=200_100)
    r2 = proc.process_new_liquidation(
        "SOL", side="Sell", quantity=2, price=98.0, timestamp_ms=200_150
    )
    assert r2["status"] == "TRIGGERED"
    assert r2["direction"] == "DOWN"

    # Отскок вверх >= 0.5% от дна 98.0 (>= 98.49) -> ENTRY
    r3 = proc.process_new_tick("SOL", price=98.6, volume=20.0, timestamp_ms=200_200)
    assert r3["status"] == "ENTRY"
    assert r3["direction"] == "DOWN"


def test_order_executor_rounding_and_link_id(cfg):
    executor = TwinOrderExecutor(cfg, client_init=MagicMock(), log_fn=lambda _: None)

    assert executor._round_to_step(1.23456, 0.001) == 1.234
    assert executor._round_to_step(10.99, 0.1) == 10.9
    assert executor._round_to_step(50.0, 0.01) == 50.0

    link_id = executor._make_order_link_id("BTC", "scout")
    assert len(link_id) <= 36
    assert "BTC" in link_id


def test_rolling_volume_window_expires_old_samples(cfg):
    proc = HFTProcessor(cfg)
    proc._update_volume("BTC", 25.0, 1_000_000)
    proc._update_volume("BTC", 10.0, 1_000_001)
    assert proc.average_2h_volume["BTC"] == 35.0

    proc._update_volume("BTC", 7.0, 1_000_000 + proc.VOLUME_WINDOW_MS + 2)
    assert proc.average_2h_volume["BTC"] == 7.0


def test_volume_warmup_uses_throttled_kline_results(cfg):
    proc = HFTProcessor(cfg)
    timestamp = int(time.time() * 1000) - 60_000

    class FakeSession:
        def get_kline(self, **kwargs):
            return {
                "result": {
                    "list": [[str(timestamp), "1", "2", "1", "2", "12", "24"]]
                }
            }

    class FakeClient:
        def get_rest_session(self):
            return FakeSession()

        async def throttled_call(self, func, *args, **kwargs):
            return func(*args, **kwargs)

    asyncio.run(proc.warmup_volume_baselines(FakeClient(), log_fn=lambda _: None))
    assert proc.average_2h_volume["BTC"] == 12


def test_market_analyzer_calculates_atr_after_fourteen_closed_candles():
    analyzer = MarketAnalyzer(period=14)
    for _ in range(13):
        analyzer.update_kline("BTC", high=101, low=99, close=100)
    assert analyzer.get_atr("BTC") is None

    analyzer.update_kline("BTC", high=101, low=99, close=100)
    assert analyzer.get_atr("BTC") == 2


def test_market_analyzer_updates_atr_from_trade_derived_candles():
    analyzer = MarketAnalyzer(period=1)
    analyzer.update_trade("BTC", price=100, timestamp_ms=0)
    analyzer.update_trade("BTC", price=102, timestamp_ms=30_000)
    assert analyzer.get_atr("BTC") is None

    analyzer.update_trade("BTC", price=101, timestamp_ms=60_000)
    assert analyzer.get_atr("BTC") == 2


def test_liquidation_must_confirm_momentum_in_same_direction(cfg):
    proc = HFTProcessor(cfg)
    proc.process_new_tick("BTC", 100, 10, timestamp_ms=300_000)
    proc.process_new_tick("BTC", 102, 200, timestamp_ms=300_100)

    wrong_side = proc.process_new_liquidation(
        "BTC", side="Sell", quantity=2, price=102, timestamp_ms=300_150
    )
    assert wrong_side["status"] == "SCANNING"
    confirmed = proc.process_new_liquidation(
        "BTC", side="Buy", quantity=2, price=102, timestamp_ms=300_200
    )
    assert confirmed["status"] == "TRIGGERED"
    assert confirmed["direction"] == "UP"
    assert confirmed["liquidation_notional"] >= cfg["sliders"][
        "slider_3_liquidation_volume_threshold_usdt"
    ]


def test_anti_fomo_blocks_entry_after_consecutive_trend_candles(cfg):
    proc = HFTProcessor(cfg)
    for offset in range(5):
        proc.market_analyzer.update_kline(
            "BTC",
            high=101 + offset,
            low=99 + offset,
            close=100.5 + offset,
            open_price=100 + offset,
        )
    proc.coin_states["BTC"] = "TRIGGERED"
    proc.trigger_directions["BTC"] = "UP"
    proc.peak_prices["BTC"] = 100

    result = proc.process_new_tick("BTC", 99.4, 1, timestamp_ms=400_000)
    assert result["status"] == "BLOCKED_ANTI_FOMO"
    assert result["trend_candles"] == 5
    assert proc.coin_states["BTC"] == "SCANNING"
