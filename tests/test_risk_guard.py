from pathlib import Path
import sys
import json
from unittest.mock import MagicMock
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

for mod in ("PyQt6", "PyQt6.QtWidgets", "PyQt6.QtCore", "PyQt6.QtGui", "qasync"):
    sys.modules.setdefault(mod, MagicMock())

from engine.risk_guard import RiskGuard
from trading.position_tracker import PositionTracker


@pytest.fixture
def base_config():
    cfg = json.loads((ROOT / "config.example.json").read_text(encoding="utf-8"))
    cfg["risk_management"]["deposit_usdt"] = 100.0
    cfg["risk_management"]["daily_max_loss_pct"] = 10.0
    cfg["risk_management"]["max_consecutive_losses"] = 3
    return cfg


def test_three_losses_lock_trading_via_tracker(base_config, tmp_path, monkeypatch):
    monkeypatch.setattr("engine.risk_guard.STATE_FILE", tmp_path / "rg_state.json")
    monkeypatch.setattr(RiskGuard, "is_funding_blackout", lambda self: False)

    rg = RiskGuard(base_config, log_fn=lambda _: None)
    tracker = PositionTracker(base_config, order_manager=MagicMock(), risk_guard=rg, log_fn=lambda _: None)

    assert rg.can_trade() is True
    assert rg.consecutive_losses == 0

    for _ in range(3):
        tracker._report_pnl_to_risk_guard(pnl_pct=-1.0, entry_price=100.0, exit_price=99.0)

    assert rg.consecutive_losses == 3
    assert rg.is_locked_out is True
    assert rg.can_trade() is False


def test_orchestrator_wires_risk_guard_into_tracker(base_config, tmp_path, monkeypatch):
    from main import ImpulseCatcherOrchestrator

    monkeypatch.setattr("engine.risk_guard.STATE_FILE", tmp_path / "rg_state.json")
    cfg_file = tmp_path / "config.json"
    cfg_file.write_text(json.dumps(base_config), encoding="utf-8")

    orch = ImpulseCatcherOrchestrator(str(cfg_file))
    assert isinstance(orch.position_tracker.risk_guard, RiskGuard)
    assert orch.position_tracker.risk_guard is orch.risk_guard
