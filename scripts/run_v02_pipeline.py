"""Run complete v0.2 pipeline (M5 Style Fingerprint + M6 Context/Transfer DiD/Synergy) and enrich dist JSON."""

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
from kpl_profile.models.player_process import ALLOWED_PROCESS_METRICS, fit_player_process_model
from kpl_profile.models.style_fingerprint import fit_style_fingerprints


def main() -> None:
    hp = yaml.safe_load((ROOT / "config" / "hyperparams.yaml").read_text(encoding="utf-8"))
    db_path = ROOT / "data" / "processed" / "kpl.duckdb"
    con = duckdb.connect(str(db_path), read_only=True)
    df_battles = con.execute("SELECT * FROM battles").df()
    df_players = con.execute("SELECT * FROM player_stats").df()
    df_bp = con.execute("SELECT * FROM bp_actions").df()
    con.close()

    print("=== [1/3] Running S1-S3 Core Models ===", flush=True)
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

    print("=== [2/3] Running M5 Style Fingerprints & Quadrant ===", flush=True)
    style_res = fit_style_fingerprints(
        player_res.player_game_scores,
        player_res.player_ratings,
        joint_res.team_ratings,
        min_games=int(hp["player_process"]["min_games_for_score"]),
    )
    print(f"Style clustering ARI by position: {style_res.ari_by_position} (mean={style_res.mean_ari})", flush=True)
    print("Top 5 Carry-Gap ('孤胆院长'):")
    for q in style_res.quadrant_players[:5]:
        print(f"  {q['player_key']} ({q['position']}, {q['latest_team']}): 个人={q['player_rating']} vs 队伍={q['team_rating']} (差={q['carry_gap']:+.1f}) [{q['quadrant']}]")
    print("Bottom 5 Carry-Gap ('体系受益'):")
    for q in style_res.quadrant_players[-5:]:
        print(f"  {q['player_key']} ({q['position']}, {q['latest_team']}): 个人={q['player_rating']} vs 队伍={q['team_rating']} (差={q['carry_gap']:+.1f}) [{q['quadrant']}]")

    print("\n=== [3/3] Running M6 Context γ, Transfer DiD & Hero Synergies ===", flush=True)
    ctx_res = fit_context_and_transfers(
        df_battles,
        df_players,
        player_res.player_game_scores,
        joint_res.hero_version_strength,
        min_pair_games=15,
        min_transfer_side_games=6,
    )
    print("Context γ effects (predetermined teammate priors):")
    for g in ctx_res.gamma_effects:
        print(f"  {g['label']}: γ={g['gamma']:+.3f} [{g['ci_low']:+.3f}, {g['ci_high']:+.3f}] sig={g['significant']}")

    print(f"\n2026 Transfer DiD cases found: {len(ctx_res.transfer_cases)}")
    for tc in ctx_res.transfer_cases[:10]:
        print(
            f"  {tc['player_key']}({tc['position']}): {tc['from_team']}({tc['rating_pre']}, n={tc['n_pre']}) -> "
            f"{tc['to_team']}({tc['rating_post']}, n={tc['n_post']}) | DiD={tc['did_effect']:+.1f} [{tc['verdict']}]"
        )

    print(f"\nHero Pair Synergies (n >= 15): {len(ctx_res.hero_synergies)} pairs")
    for s in ctx_res.hero_synergies[:6]:
        print(f"  {s['hero1']}+{s['hero2']} (n={s['games']}): 实测胜率 {s['raw_wr']*100:.1f}% vs 预期 {s['expected_wr']*100:.1f}% (超额 {s['excess_wr']*100:+.1f}%)")

    # Merge v0.2 outputs into dist/data/v01_summary.json -> dist/data/v02_summary.json
    base_summary = json.loads((ROOT / "dist" / "data" / "v01_summary.json").read_text(encoding="utf-8"))
    base_summary["meta"]["model_version"] = "v0.2.0"
    base_summary["meta"]["style_mean_ari"] = style_res.mean_ari
    base_summary["meta"]["n_transfers"] = len(ctx_res.transfer_cases)
    base_summary["meta"]["n_synergy_pairs"] = len(ctx_res.hero_synergies)

    # Attach cluster name & top 3 peers to each player in base_summary["players"]
    sp_lookup = {f"{sp['player_key']}||{sp['position']}": sp for sp in style_res.style_points}
    for pl in base_summary["players"]:
        k = f"{pl['player_key']}||{pl['position']}"
        sp = sp_lookup.get(k)
        pl["cluster_name"] = sp["cluster_name"] if sp else "样本积累中"
        pl["cluster_desc"] = sp["cluster_desc"] if sp else ""
        pl["peers"] = style_res.peers_map.get(k, [])

    base_summary["v02"] = {
        "style_points": style_res.style_points,
        "cluster_summaries": style_res.cluster_summaries,
        "ari_by_position": style_res.ari_by_position,
        "quadrant_players": style_res.quadrant_players,
        "gamma_effects": ctx_res.gamma_effects,
        "transfer_cases": ctx_res.transfer_cases,
        "hero_synergies": ctx_res.hero_synergies,
        "meta_mirror": ctx_res.meta_mirror,
    }

    out_path = ROOT / "dist" / "data" / "v02_summary.json"
    out_path.write_text(json.dumps(base_summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSaved v0.2 summary JSON to {out_path} ({out_path.stat().st_size / 1024:.1f} KB)", flush=True)


if __name__ == "__main__":
    main()
