"""Tests for v0.3 FM Match Prediction Engine & Tempo Profiles."""

from __future__ import annotations

import json
from pathlib import Path


def test_v03_fm_summary_exists_and_calibrated() -> None:
    root = Path(__file__).resolve().parents[1]
    p = root / "dist" / "data" / "v03_summary.json"
    assert p.exists(), "v03_summary.json must be generated"
    data = json.loads(p.read_text(encoding="utf-8"))
    fm = data["fm"]

    # Honest rolling-origin OOF validation
    assert fm["oof_n_eval"] >= 500
    assert fm["oof_auc"] >= 0.58
    assert 0.15 < fm["oof_brier"] < 0.26

    # Calibration monotonicity: highest confidence bucket must beat lowest bucket
    bins = fm["calibration_bins"]
    assert len(bins) >= 4
    assert bins[-1]["actual_wr"] > bins[0]["actual_wr"] + 15.0

    # Learned weights must be finite and non-negative for positive strength signals
    w = fm["weights"]
    for k in ("w_team", "w_roster", "w_hero", "w_mastery", "w_synergy", "w_pool_deep"):
        assert w[k] > 0, f"Expected positive weight for {k}"

    # Teams, FM players, and heroes populated
    assert len(fm["teams"]) >= 15
    assert len(fm["players"]) >= 100
    assert len(fm["heroes"]) >= 70
    assert len(fm["landmark_series"]) >= 4

    # Every team has objective/tempo fields and 5-pos lineup
    t0 = fm["teams"][0]
    for fld in ("early_dragon_ctrl", "late_dragon_ctrl", "storm_dragon_rate", "avg_dur_min", "tempo_tag", "latest_lineup"):
        assert fld in t0
    assert set(t0["latest_lineup"].keys()) == {"对抗路", "打野", "中路", "发育路", "游走"}
