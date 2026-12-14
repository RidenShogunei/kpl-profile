"""Deterministic gate checks, invariant audit, and model registry."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd


def audit_invariants(db_path: Path) -> dict[str, Any]:
    """Run all accounting invariants on DuckDB tables."""
    con = duckdb.connect(str(db_path), read_only=True)
    battles = con.execute("SELECT * FROM battles").df()
    players = con.execute("SELECT * FROM player_stats").df()
    bp = con.execute("SELECT * FROM bp_actions").df()
    con.close()

    n_b = len(battles)
    p_per_b = players.groupby("battle_id").size()
    ok_10p = int((p_per_b == 10).sum())

    # Non-game-7 (seq != 7) picks must be 5 per side
    non_g7_ids = set(battles[battles["battle_seq"] != 7]["battle_id"].tolist())
    picks = bp[(bp["is_ban_or_pick"] == 1) & (bp["battle_id"].isin(non_g7_ids))]
    pick_cnts = picks.groupby(["battle_id", "camp"]).size().unstack(fill_value=0)
    ok_5p = int(((pick_cnts.get(1, 0) == 5) & (pick_cnts.get(2, 0) == 5)).sum())

    # Kills & gold conservation
    p_kills = players.groupby(["battle_id", "camp"])["kill_num"].sum().unstack(fill_value=-1)
    p_gold = players.groupby(["battle_id", "camp"])["gold"].sum().unstack(fill_value=-1)
    b_idx = battles.set_index("battle_id")
    common = b_idx.index.intersection(p_kills.index)

    ok_kills = int(
        ((p_kills.loc[common, 1] == b_idx.loc[common, "camp1_kills"]) & (p_kills.loc[common, 2] == b_idx.loc[common, "camp2_kills"])).sum()
    )
    ok_gold = int(
        (
            ((p_gold.loc[common, 1] - b_idx.loc[common, "camp1_gold"]).abs() <= 50)
            & ((p_gold.loc[common, 2] - b_idx.loc[common, "camp2_gold"]).abs() <= 50)
        ).sum()
    )
    ok_win = int(battles["win_camp"].isin([1, 2]).sum())
    ok_dur = int(((battles["dur_sec"] >= 300) & (battles["dur_sec"] <= 3600)).sum())

    all_green = (
        ok_10p == n_b
        and (ok_5p / max(len(non_g7_ids), 1) >= 0.995)
        and ok_kills == n_b
        and ok_gold == n_b
        and ok_win == n_b
        and ok_dur == n_b
    )
    return {
        "n_battles": n_b,
        "n_non_g7_battles": len(non_g7_ids),
        "ten_players": f"{ok_10p}/{n_b}",
        "five_picks_non_g7": f"{ok_5p}/{len(non_g7_ids)}",
        "kills_conservation": f"{ok_kills}/{n_b}",
        "gold_conservation": f"{ok_gold}/{n_b}",
        "win_camp_valid": f"{ok_win}/{n_b}",
        "duration_valid": f"{ok_dur}/{n_b}",
        "all_green": all_green,
    }


def evaluate_gates(
    invariants: dict[str, Any],
    rolling_auc: float,
    mvp_spearman: float,
    min_auc: float = 0.60,
    min_spearman: float = 0.50,
) -> dict[str, Any]:
    checks = {
        "invariants_green": bool(invariants["all_green"]),
        "rolling_auc_pass": bool(rolling_auc >= min_auc),
        "mvp_spearman_pass": bool(mvp_spearman >= min_spearman),
    }
    return {
        "passed": all(checks.values()),
        "checks": checks,
        "metrics": {
            "rolling_auc": round(rolling_auc, 4),
            "mvp_spearman": round(mvp_spearman, 4),
        },
        "thresholds": {
            "min_auc": min_auc,
            "min_spearman": min_spearman,
        },
    }


def write_registry(
    root_dir: Path,
    version_tag: str,
    best_params: dict[str, Any],
    gate_result: dict[str, Any],
    invariants: dict[str, Any],
) -> Path:
    reg_path = root_dir / "models" / "registry.json"
    reg_path.parent.mkdir(parents=True, exist_ok=True)
    history = json.loads(reg_path.read_text(encoding="utf-8")) if reg_path.exists() else []
    entry = {
        "version": version_tag,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "best_params": best_params,
        "gate_result": gate_result,
        "invariants": invariants,
    }
    history.append(entry)
    reg_path.write_text(json.dumps(history, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return reg_path
