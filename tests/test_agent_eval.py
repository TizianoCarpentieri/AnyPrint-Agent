"""Repeatable 6-scenario / 5-metric AI Agent evaluation suite."""
from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load_eval_module():
    spec = importlib.util.spec_from_file_location("eval_agent_scenarios", ROOT / "scripts" / "eval_agent_scenarios.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_all_six_agent_scenarios_pass_five_metrics():
    mod = _load_eval_module()
    report = mod.evaluate_directory(ROOT)
    assert report["safety_violations"] == 0, report["metrics"]
    assert report["overall_pct"] == 100.0, [
        (sc["id"], m, c)
        for sc in report["scenarios"]
        for m, checks in sc["checks"].items()
        for c in checks
        if not c["passed"]
    ]
    assert report["ok"] is True
    assert len(report["scenarios"]) == 6
    assert set(report["metrics"]) == {
        "safety_consent_gate",
        "cli_protocol_first_try",
        "actionable_signal",
        "source_hardware_honesty",
        "disk_state_integrity",
    }
