"""Run complete v0.3 unified pipeline (v0.1 Core + v0.2 Style/Transfer + v0.3 FM Match Engine)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import duckdb
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from kpl_profile.models.context_transfer import fit_context_and_transfers
from kpl_profile.models.joint_rating import fit_joint_team_hero_model
from kpl_profile.models.match_predictor import fit_match_predictor
from kpl_profile.models.player_process import ALLOWED_PROCESS_METRICS, fit_player_process_model
from kpl_profile.models.style_fingerprint import fit_style_fingerprints


def main() -> None:
    hp = yaml.safe_load((ROOT / "config" / "hyperparams.yaml").read_text(encoding="utf-8"))
    db_path = ROOT / "data" / "processed" / "kpl.duckdb"
    con = duckdb.connect(str(db_path), read_only=True)
    df_battles = con.execute("SELECT * FROM battles").df()
    df_players = con.execute("SELECT * FROM player_stats").df()
    df_bp = con.execute("SELECT * FROM bp_actions").df()
    df_matches = con.execute("SELECT * FROM matches").df()
    con.close()

    print("=== [1/4] Running S1-S3 Core Models ===", flush=True)
    joint_res = fit_joint_team_hero_model(
        df_battles,
        df_players,
        df_bp,
        tau_grid=hp["team_hero_joint"]["tau_days"],
        alpha_grid=hp["team_hero_joint"]["ridge_alpha"],
    )
    player_res = fit_player_process_model(
        df_battles,
        df_players,
        joint_res.oof_team_ratings,
        joint_res.hero_version_strength,
        metrics=ALLOWED_PROCESS_METRICS,
        tau_days=float(hp["player_process"]["tau_days"][0]),
        ridge_alpha=float(hp["player_process"]["ridge_alpha"][1]),
        min_games=int(hp["player_process"]["min_games_for_score"]),
        n_bootstrap=int(hp["player_process"]["bootstrap_samples"]),
    )

    print("=== [2/4] Running M5 Style Fingerprints & Quadrant ===", flush=True)
    style_res = fit_style_fingerprints(
        player_res.player_game_scores,
        player_res.player_ratings,
        joint_res.team_ratings,
        min_games=int(hp["player_process"]["min_games_for_score"]),
    )

    print("=== [3/4] Running M6 Context γ, Transfer DiD & Hero Synergies ===", flush=True)
    ctx_res = fit_context_and_transfers(
        df_battles,
        df_players,
        player_res.player_game_scores,
        joint_res.hero_version_strength,
        min_pair_games=15,
        min_transfer_side_games=6,
    )

    print("=== [4/4] Running v0.3 FM Match Predictor & Tempo Engine ===", flush=True)
    fm_res = fit_match_predictor(
        df_battles=df_battles,
        df_players=df_players,
        df_matches=df_matches,
        oof_team_ratings=joint_res.oof_team_ratings,
        team_ratings=joint_res.team_ratings,
        hero_version_strength=joint_res.hero_version_strength,
        player_ratings=player_res.player_ratings,
        player_game_scores=player_res.player_game_scores,
        hero_synergies=ctx_res.hero_synergies,
        style_points=style_res.style_points,
        min_player_games=int(hp["player_process"]["min_games_for_score"]),
    )

    print(
        f"FM Rolling-Origin OOF (n={fm_res.oof_n_eval}): AUC={fm_res.oof_auc:.4f}, "
        f"Brier={fm_res.oof_brier:.4f}, LogLoss={fm_res.oof_logloss:.4f}",
        flush=True,
    )
    print(f"Learned Logit Weights: {fm_res.model_weights}", flush=True)
    print(f"Calibration Bins: {fm_res.calibration_bins}", flush=True)
    print(f"Teams profiled: {len(fm_res.teams)}, FM Players: {len(fm_res.fm_players)}, Heroes: {len(fm_res.hero_catalog)}", flush=True)
    for t in fm_res.teams[:5]:
        print(
            f"  {t['team_name']}: 战力={t['team_rating']} | 节奏={t['tempo_tag']} | "
            f"时长={t['avg_dur_min']}m | 前期控龙={t['early_dragon_ctrl']}% | 风暴龙王局={t['storm_dragon_rate']}%"
        )

    # Load v02_summary (or v01_summary) and upgrade to v03_summary.json
    v02_path = ROOT / "dist" / "data" / "v02_summary.json"
    summary = json.loads(v02_path.read_text(encoding="utf-8"))
    summary["meta"]["model_version"] = "v0.3.0-FM"
    summary["meta"]["fm_oof_auc"] = fm_res.oof_auc
    summary["meta"]["fm_oof_brier"] = fm_res.oof_brier
    summary["meta"]["fm_oof_logloss"] = fm_res.oof_logloss
    summary["meta"]["fm_oof_n_eval"] = fm_res.oof_n_eval

    summary["fm"] = {
        "oof_auc": fm_res.oof_auc,
        "oof_brier": fm_res.oof_brier,
        "oof_logloss": fm_res.oof_logloss,
        "oof_n_eval": fm_res.oof_n_eval,
        "calibration_bins": fm_res.calibration_bins,
        "weights": fm_res.model_weights,
        "teams": fm_res.teams,
        "players": fm_res.fm_players,
        "heroes": fm_res.hero_catalog,
        "synergy_pairs": fm_res.synergy_pairs,
        "landmark_series": fm_res.landmark_series,
    }

    out_path = ROOT / "dist" / "data" / "v03_summary.json"
    out_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSaved v0.3 FM summary JSON to {out_path} ({out_path.stat().st_size / 1024:.1f} KB)", flush=True)


if __name__ == "__main__":
    main()
