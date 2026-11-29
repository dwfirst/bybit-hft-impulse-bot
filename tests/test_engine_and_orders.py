from pathlib import Path
import sys
import json
from unittest.mock import MagicMock
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine.hft_processor import HFTProcessor
from trading.order_manager import TwinOrderExecutor


@pytest.fixture
def cfg():
    data = json.loads((ROOT / "config.example.json").read_text(encoding="utf-8"))
    data["assets"]["monitored_coins"] = ["BTC", "SOL"]
    data["sliders"]["slider_1_momentum_threshold_pct"] = 1.0
    data["sliders"]["slider_2_panic_window_sec"] = 5.0
    data["sliders"]["slider_4_rebound_entry_trigger_pct"] = 0.5
    return data


def test_hft_processor_up_impulse_and_rebound_entry(cfg):
    proc = HFTProcessor(cfg)

    # 1. Стартовый тик
    r1 = proc.process_new_tick("BTC", price=100.0, volume=10.0)
    assert r1["status"] == "SCANNING"

    # 2. Резкий импульс вверх (+2%) с объёмом выше базового -> TRIGGERED (UP)
    r2 = proc.process_new_tick("BTC", price=102.0, volume=200.0)
    assert r2["status"] == "TRIGGERED"
    assert r2["direction"] == "UP"

    # 3. Небольшой откат (меньше 0.5%) -> ждём ребаунд
    r3 = proc.process_new_tick("BTC", price=101.8, volume=10.0)
    assert r3["status"] == "WAIT_REBOUND"

    # 4. Откат >= 0.5% от пика 102.0 (<= 101.49) -> ENTRY
    r4 = proc.process_new_tick("BTC", price=101.4, volume=15.0)
    assert r4["status"] == "ENTRY"
    assert r4["direction"] == "UP"
    assert proc.coin_states["BTC"] == "IN_POSITION"


def test_hft_processor_down_impulse_and_rebound_entry(cfg):
    proc = HFTProcessor(cfg)
    proc.process_new_tick("SOL", price=100.0, volume=10.0)

    # Резкий пролив вниз (-2%) -> TRIGGERED (DOWN)
    r2 = proc.process_new_tick("SOL", price=98.0, volume=200.0)
    assert r2["status"] == "TRIGGERED"
    assert r2["direction"] == "DOWN"

    # Отскок вверх >= 0.5% от дна 98.0 (>= 98.49) -> ENTRY
    r3 = proc.process_new_tick("SOL", price=98.6, volume=20.0)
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
