"""Run complete v0.1 pipeline: Build DuckDB -> Audit -> Joint Model -> Player Process -> Gate -> Export JSON."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from kpl_profile.models.joint_rating import fit_joint_team_hero_model
from kpl_profile.models.player_process import ALLOWED_PROCESS_METRICS, POSITIONS, fit_player_process_model
from kpl_profile.ops.gate import audit_invariants, evaluate_gates, write_registry
from kpl_profile.parse.builder import build_duckdb


def main() -> None:
    hp = yaml.safe_load((ROOT / "config" / "hyperparams.yaml").read_text(encoding="utf-8"))

    print("=== [1/5] Building DuckDB from raw JSON ===", flush=True)
    counts = build_duckdb(ROOT)
    print("Table counts:", counts, flush=True)

    db_path = ROOT / "data" / "processed" / "kpl.duckdb"
    print("\n=== [2/5] Auditing Accounting Invariants ===", flush=True)
    inv = audit_invariants(db_path)
    print(json.dumps(inv, ensure_ascii=False, indent=2), flush=True)

    con = duckdb.connect(str(db_path), read_only=True)
    df_battles = con.execute("SELECT * FROM battles").df()
    df_players = con.execute("SELECT * FROM player_stats").df()
    df_bp = con.execute("SELECT * FROM bp_actions").df()
    con.close()

    print("\n=== [3/5] Fitting S1 Joint Team + Hero×Version Model ===", flush=True)
    joint_res = fit_joint_team_hero_model(
        df_battles,
        df_players,
        df_bp,
        tau_grid=hp["team_hero_joint"]["tau_days"],
        alpha_grid=hp["team_hero_joint"]["ridge_alpha"],
    )
    print(f"Best params: {joint_res.best_params}", flush=True)
    print(f"Rolling-origin AUC: {joint_res.rolling_auc:.4f}, R2(gold_diff_per_min): {joint_res.rolling_r2:.4f}", flush=True)
    print(f"Blue side effect: {joint_res.side_effect_gdpm:+.1f} gold/min, {joint_res.side_effect_logit:+.3f} logit", flush=True)
    print("\nTop 8 Teams (Θ_team):")
    print(joint_res.team_ratings.head(8)[["team_name", "rating_100", "theta_gdpm", "n_games", "win_rate"]].to_string(index=False))

    print("\n=== [4/5] Fitting S2 & S3 Player Process + Win-Shares Model ===", flush=True)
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
    print(f"Spearman vs official mvp_score: {player_res.mvp_spearman:.4f}", flush=True)
    print(f"Win-shares fit accuracy: {player_res.winshares_fit_acc:.4f}", flush=True)
    print("\nTop 3 Players per Position (n >= 10):")
    elig = player_res.player_ratings[~player_res.player_ratings["insufficient_sample"]]
    for pos in POSITIONS:
        sub = elig[elig["position"] == pos].head(3)
        rows_str = ", ".join(
            f"{r.player_key}({r.latest_team} {r.rating:.1f} [{r.ci_low:.1f},{r.ci_high:.1f}] n={r.n_games})"
            for r in sub.itertuples(index=False)
        )
        print(f"  {pos}: {rows_str}")

    print("\n=== [5/5] Evaluating Publish Gates & Exporting Anonymized Aggregate JSON ===", flush=True)
    gate = evaluate_gates(
        inv,
        rolling_auc=joint_res.rolling_auc,
        mvp_spearman=player_res.mvp_spearman,
        min_auc=float(hp["gates"]["min_rolling_auc"]),
        min_spearman=float(hp["gates"]["min_mvp_spearman"]),
    )
    print(json.dumps(gate, ensure_ascii=False, indent=2), flush=True)
    write_registry(ROOT, "v0.1.0", joint_res.best_params, gate, inv)

    # Export clean anonymized aggregate JSON for static site (no raw battle rows!)
    stages_meta = (
        df_battles.groupby(["version_order", "version_stage"])
        .agg(
            n_battles=("battle_id", "nunique"),
            start_date=("start_time", "min"),
            end_date=("start_time", "max"),
        )
        .reset_index()
        .sort_values("version_order")
        .to_dict(orient="records")
    )
    for s in stages_meta:
        s["start_date"] = str(s["start_date"])[:10]
        s["end_date"] = str(s["end_date"])[:10]

    # Timelines grouped by player_key + position
    tl_grouped: dict[str, list[dict]] = {}
    for row in player_res.player_timelines.sort_values("version_order").itertuples(index=False):
        k = f"{row.player_key}||{row.position}"
        tl_grouped.setdefault(k, []).append(
            {
                "version_order": int(row.version_order),
                "version_stage": str(row.version_stage),
                "team_name": str(row.team_name),
                "n_games": int(row.n_games),
                "rating": round(float(row.rating), 1),
                "ci_low": round(float(row.ci_low), 1),
                "ci_high": round(float(row.ci_high), 1),
                "win_rate": round(float(row.win_rate), 3),
            }
        )

    players_out = []
    for row in player_res.player_ratings.itertuples(index=False):
        k = f"{row.player_key}||{row.position}"
        players_out.append(
            {
                "player_key": str(row.player_key),
                "position": str(row.position),
                "latest_team": str(row.latest_team),
                "teams_2026": list(row.teams_2026),
                "n_games": int(row.n_games),
                "insufficient_sample": bool(row.insufficient_sample),
                "rating": round(float(row.rating), 1),
                "ci_low": round(float(row.ci_low), 1),
                "ci_high": round(float(row.ci_high), 1),
                "pos_percentile": round(float(row.pos_percentile), 1),
                "win_rate": round(float(row.win_rate), 3),
                "avg_mvp_score": round(float(row.avg_mvp_score), 2),
                "avg_participation": round(float(row.avg_participation), 3),
                "avg_hurt_to_hero_pm": round(float(row.avg_hurt_to_hero_pm), 0),
                "avg_gold_pm": round(float(row.avg_gold_pm), 0),
                "avg_death_pm": round(float(row.avg_death_pm), 2),
                "hero_pool_size": int(row.hero_pool_size),
                "top_heroes": row.top_heroes,
                "version_adaptability": float(row.version_adaptability),
                "t01_hero_share": float(row.t01_hero_share),
                "trend_label": str(row.trend_label),
                "timeline": tl_grouped.get(k, []),
            }
        )

    hv_out = []
    for row in joint_res.hero_version_strength.itertuples(index=False):
        hv_out.append(
            {
                "version_order": int(row.version_order),
                "version_stage": str(row.version_stage),
                "hero_name": str(row.hero_name),
                "main_pos": str(row.main_pos),
                "picks": int(row.picks),
                "bans": int(row.bans),
                "pick_rate": round(float(row.pick_rate), 3),
                "ban_rate": round(float(row.ban_rate), 3),
                "bp_rate": round(float(row.bp_rate), 3),
                "win_rate": round(float(row.win_rate), 3),
                "eta_gdpm": round(float(row.eta_gdpm), 1),
                "meta_score": round(float(row.meta_score), 2),
                "tier": str(row.tier),
            }
        )

    teams_out = [
        {
            "team_name": str(r.team_name),
            "rating_100": round(float(r.rating_100), 1),
            "theta_gdpm": round(float(r.theta_gdpm), 1),
            "n_games": int(r.n_games),
            "win_rate": round(float(r.win_rate), 3),
            "last_played": str(r.last_played),
        }
        for r in joint_res.team_ratings.itertuples(index=False)
    ]

    ws_out = {
        pos: {m: round(float(player_res.winshares_weights.get((pos, m), 0.0)), 3) for m in ALLOWED_PROCESS_METRICS}
        for pos in POSITIONS
    }

    summary = {
        "meta": {
            "model_version": "v0.1.0",
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "data_latest_date": str(df_battles["start_time"].max())[:10],
            "coverage": "2026年KPL春季赛 + 2026年KPL夏季赛 + 2026年KPL年度总决赛",
            "n_battles": int(len(df_battles)),
            "n_players": int(len(players_out)),
            "rolling_auc": round(joint_res.rolling_auc, 4),
            "rolling_r2": round(joint_res.rolling_r2, 4),
            "mvp_spearman": round(player_res.mvp_spearman, 4),
            "gate_passed": bool(gate["passed"]),
            "best_params": joint_res.best_params,
            "side_effect_gdpm": round(joint_res.side_effect_gdpm, 1),
        },
        "stages": stages_meta,
        "teams": teams_out,
        "players": players_out,
        "hero_version": hv_out,
        "winshares_weights": ws_out,
    }

    out_path = ROOT / "dist" / "data" / "v01_summary.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSaved anonymized aggregate summary to {out_path} ({out_path.stat().st_size / 1024:.1f} KB)", flush=True)


if __name__ == "__main__":
    main()
