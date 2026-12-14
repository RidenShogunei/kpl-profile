"""Unit tests for v0.2 models (style clustering stability, synergy threshold, transfer DiD)."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_v02_summary_gates() -> None:
    p = ROOT / "dist" / "data" / "v02_summary.json"
    assert p.exists(), "Run scripts/run_v02_pipeline.py first"
    data = json.loads(p.read_text(encoding="utf-8"))

    # 1. Style clustering stability ARI >= 0.70
    assert data["meta"]["style_mean_ari"] >= 0.70
    for pos, ari in data["v02"]["ari_by_position"].items():
        assert ari >= 0.70, f"Low ARI for {pos}: {ari}"

    # 2. Hero pair synergy strictly enforces n >= 15
    synergies = data["v02"]["hero_synergies"]
    assert len(synergies) >= 50
    for s in synergies:
        assert s["games"] >= 15

    # 3. Context gamma only uses non-zero-sum metrics
    forbidden = {"hurt_total_rate", "be_hurt_total_rate", "gold_share", "kill_share"}
    for g in data["v02"]["gamma_effects"]:
        assert g["metric"] not in forbidden

    # 4. Transfer DiD cases present with sample sizes
    transfers = data["v02"]["transfer_cases"]
    assert len(transfers) >= 10
    for tc in transfers:
        assert tc["n_pre"] >= 6 and tc["n_post"] >= 6
