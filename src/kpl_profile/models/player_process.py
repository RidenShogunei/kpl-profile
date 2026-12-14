"""S2 & S3: Player process rating (hero/version/duration/pace_prior/SOS adjusted) + win-shares."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Sequence

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.preprocessing import OneHotEncoder, SplineTransformer

POSITIONS = ("对抗路", "打野", "中路", "发育路", "游走")

# Hard guardrails (tested by pytest)
ALLOWED_PROCESS_METRICS = (
    "participation_rate",
    "hurt_to_hero_per_min",
    "gold_per_min",
    "death_per_min",
    "assist_per_min",
)
FORBIDDEN_ZERO_SUM_METRICS = (
    "hurt_total_rate",
    "be_hurt_total_rate",
    "gold_share",
    "kill_share",
    "hurt_to_hero_total_rate",
    "be_hurt_by_hero_total_rate",
)
FORBIDDEN_BAD_CONTROLS = (
    "team_kills_per_min",
    "battle_kills_per_min",
    "total_kills_per_min",
    "camp1_kills",
    "camp2_kills",
)


def validate_context_metrics(metrics: Sequence[str]) -> None:
    """Reject any zero-sum share metrics to prevent the mechanical γ=-4 zero-sum trap."""
    bad = [m for m in metrics if m in FORBIDDEN_ZERO_SUM_METRICS]
    if bad:
        raise ValueError(f"Zero-sum share metrics are forbidden in context/process modeling: {bad}")


def validate_process_controls(control_cols: Sequence[str]) -> None:
    """Reject contemporaneous in-game pace variables (bad controls)."""
    bad = [c for c in control_cols if c in FORBIDDEN_BAD_CONTROLS]
    if bad:
        raise ValueError(f"Contemporaneous in-game pace variables are forbidden bad controls: {bad}")


def _compute_prior_pace(df_battles: pd.DataFrame) -> pd.DataFrame:
    """Compute strictly pre-game expected pace (historical avg duration & kills/min of both teams)."""
    b = df_battles.copy()
    b["dt"] = pd.to_datetime(b["start_time"], errors="coerce")
    b = b.sort_values(["dt", "battle_id"]).reset_index(drop=True)

    global_dur = float(b["dur_sec"].median())
    global_kpm = float(b["total_kills_per_min"].median())

    team_dur_hist: dict[str, list[float]] = {}
    team_kpm_hist: dict[str, list[float]] = {}

    prior_dur = []
    prior_kpm = []
    for row in b.itertuples(index=False):
        t1, t2 = str(row.camp1_team_name), str(row.camp2_team_name)
        h1_d = team_dur_hist.get(t1, [])
        h2_d = team_dur_hist.get(t2, [])
        h1_k = team_kpm_hist.get(t1, [])
        h2_k = team_kpm_hist.get(t2, [])

        # Shrink toward global mean when a team has < 5 prior games
        d1 = (sum(h1_d[-20:]) + 5 * global_dur) / (len(h1_d[-20:]) + 5)
        d2 = (sum(h2_d[-20:]) + 5 * global_dur) / (len(h2_d[-20:]) + 5)
        k1 = (sum(h1_k[-20:]) + 5 * global_kpm) / (len(h1_k[-20:]) + 5)
        k2 = (sum(h2_k[-20:]) + 5 * global_kpm) / (len(h2_k[-20:]) + 5)

        prior_dur.append(0.5 * (d1 + d2))
        prior_kpm.append(0.5 * (k1 + k2))

        if pd.notna(row.dur_sec):
            team_dur_hist.setdefault(t1, []).append(float(row.dur_sec))
            team_dur_hist.setdefault(t2, []).append(float(row.dur_sec))
        if pd.notna(row.total_kills_per_min):
            team_kpm_hist.setdefault(t1, []).append(float(row.total_kills_per_min))
            team_kpm_hist.setdefault(t2, []).append(float(row.total_kills_per_min))

    return pd.DataFrame(
        {
            "battle_id": b["battle_id"].values,
            "pace_prior_dur": prior_dur,
            "pace_prior_kpm": prior_kpm,
        }
    )


def fit_winshares_weights(
    df_battles: pd.DataFrame,
    df_player_z: pd.DataFrame,
    df_oof_team: pd.DataFrame,
    metrics: Sequence[str] = ALLOWED_PROCESS_METRICS,
    target_col: str = "camp1_win",
) -> tuple[dict[tuple[str, str], float], float]:
    """Fit per-position win-shares weights w_{p,m} on binary win using A - B differences."""
    if target_col == "gold_diff_per_min":
        raise ValueError(
            "Circularity guard: win-shares regression MUST NOT use gold_diff_per_min as target "
            "(it is algebraically identical to sum of 5 players' gold_per_min differences)."
        )
    validate_context_metrics(metrics)

    # Pivot single-game standardized residuals to battle-level (camp 1 - camp 2) by (position, metric)
    feat_names = [(pos, m) for pos in POSITIONS for m in metrics]
    p_sub = df_player_z[df_player_z["position_desc"].isin(POSITIONS)].copy()

    # Aggregate mean per (battle_id, camp, position_desc) in case of rare duplicate pos
    agg = p_sub.groupby(["battle_id", "camp", "position_desc"])[[f"z_{m}" for m in metrics]].mean().unstack("position_desc")

    c1 = agg.xs(1, level="camp")
    c2 = agg.xs(2, level="camp")
    common_bids = c1.index.intersection(c2.index)

    diff_cols = {}
    for pos in POSITIONS:
        for m in metrics:
            col_key = (f"z_{m}", pos)
            if col_key in c1.columns and col_key in c2.columns:
                diff_cols[f"{pos}__{m}"] = (c1.loc[common_bids, col_key] - c2.loc[common_bids, col_key]).fillna(0.0)
            else:
                diff_cols[f"{pos}__{m}"] = pd.Series(0.0, index=common_bids)

    df_diff = pd.DataFrame(diff_cols, index=common_bids).reset_index()
    merged = (
        df_battles[["battle_id", target_col]]
        .merge(df_oof_team, on="battle_id", how="inner")
        .merge(df_diff, on="battle_id", how="inner")
        .dropna(subset=[target_col])
    )
    merged["theta_diff_oof"] = merged["camp1_theta_oof"] - merged["camp2_theta_oof"]

    feature_cols = [f"{pos}__{m}" for pos, m in feat_names] + ["theta_diff_oof"]
    X = merged[feature_cols].to_numpy(dtype=float)
    y = merged[target_col].to_numpy(dtype=int)

    clf = LogisticRegression(C=0.25, max_iter=500)
    clf.fit(X, y)
    coefs = clf.coef_[0]

    weights: dict[tuple[str, str], float] = {}
    for idx, (pos, m) in enumerate(feat_names):
        weights[(pos, m)] = float(coefs[idx])

    # Normalize weights per position so L2 norm = 1.0 (clean comparable scale across positions)
    for pos in POSITIONS:
        norm = float(np.sqrt(sum(weights[(pos, m)] ** 2 for m in metrics)))
        if norm > 1e-6:
            for m in metrics:
                weights[(pos, m)] /= norm

    train_acc = float((clf.predict(X) == y).mean())
    return weights, train_acc


@dataclass
class PlayerProcessResult:
    player_ratings: pd.DataFrame
    player_timelines: pd.DataFrame
    player_game_scores: pd.DataFrame
    winshares_weights: dict[tuple[str, str], float]
    mvp_spearman: float
    winshares_fit_acc: float


def _detect_trend_label(scores: list[float]) -> str:
    """Simple two-half + CUSUM-style trend classification for player timeline."""
    if len(scores) < 12:
        return "样本积累中"
    mid = len(scores) // 2
    first_mean = float(np.mean(scores[:mid]))
    second_mean = float(np.mean(scores[mid:]))
    diff = second_mean - first_mean
    if diff >= 0.25:
        return "上升期"
    if diff <= -0.25:
        return "下滑期"
    if float(np.mean(scores[-min(10, len(scores)) :])) >= 0.45:
        return "巅峰稳定"
    return "状态平稳"


def fit_player_process_model(
    df_battles: pd.DataFrame,
    df_players: pd.DataFrame,
    df_oof_team: pd.DataFrame,
    df_hero_version: pd.DataFrame,
    metrics: Sequence[str] = ALLOWED_PROCESS_METRICS,
    tau_days: float = 75.0,
    ridge_alpha: float = 20.0,
    min_games: int = 10,
    n_bootstrap: int = 200,
    seed: int = 42,
) -> PlayerProcessResult:
    """Run S2 (residual extraction) + S3 (win-shares, EB shrinkage, bootstrap CI, timelines)."""
    validate_context_metrics(metrics)
    control_cols = ["dur_sec", "pace_prior_dur", "pace_prior_kpm", "opp_theta_oof"]
    validate_process_controls(control_cols)

    pace_df = _compute_prior_pace(df_battles)

    p = df_players.merge(df_oof_team, on="battle_id", how="inner").merge(pace_df, on="battle_id", how="inner")
    p["dt"] = pd.to_datetime(p["start_time"], errors="coerce")
    p = p.dropna(subset=["dt", "dur_sec"] + list(metrics)).copy()
    p["opp_theta_oof"] = np.where(p["camp"] == 1, p["camp2_theta_oof"], p["camp1_theta_oof"])

    # Design matrix for Step 1: μ(hero, version, position) + Spline(dur_sec) + pace_prior + Θ_opp_oof
    p["hv_pos"] = p["hero_name"].astype(str) + "|" + p["version_stage"].astype(str) + "|" + p["position_desc"].astype(str)
    p["h_pos"] = p["hero_name"].astype(str) + "|" + p["position_desc"].astype(str)

    ohe = OneHotEncoder(handle_unknown="ignore", sparse_output=True)
    X_cat = ohe.fit_transform(p[["hv_pos", "h_pos", "version_stage", "position_desc"]])

    spline = SplineTransformer(n_knots=4, degree=2, include_bias=False)
    X_dur = spline.fit_transform(p[["dur_sec"]].to_numpy(dtype=float))

    num_mat = p[["pace_prior_dur", "pace_prior_kpm", "opp_theta_oof"]].to_numpy(dtype=float)
    num_mat = (num_mat - num_mat.mean(axis=0)) / (num_mat.std(axis=0) + 1e-6)

    from scipy import sparse

    X_ctrl = sparse.hstack([X_cat, sparse.csr_matrix(X_dur), sparse.csr_matrix(num_mat)], format="csr")

    for m in metrics:
        y_m = p[m].to_numpy(dtype=float)
        reg = Ridge(alpha=ridge_alpha)
        reg.fit(X_ctrl, y_m)
        resid = y_m - reg.predict(X_ctrl)
        p[f"r_{m}"] = resid
        # Position-standardized single-game residual z_{ij,m}
        p[f"z_{m}"] = p.groupby("position_desc")[f"r_{m}"].transform(lambda s: (s - s.mean()) / (s.std() + 1e-6))

    # Step 2: Fit per-position win-shares weights on binary win (single-game z, A - B diff)
    weights, fit_acc = fit_winshares_weights(df_battles, p, df_oof_team, metrics=metrics, target_col="camp1_win")

    # Single-game process score s_{ij} = Σ_m w_{p(i),m} · z_{ij,m}
    score_vals = np.zeros(len(p), dtype=float)
    pos_arr = p["position_desc"].to_numpy()
    for m in metrics:
        z_arr = p[f"z_{m}"].to_numpy(dtype=float)
        w_arr = np.array([weights.get((pos, m), 0.0) for pos in pos_arr], dtype=float)
        score_vals += w_arr * z_arr
    p["game_process_score"] = score_vals

    # Validation anchor: Spearman vs official mvp_score
    valid_mvp = p.dropna(subset=["mvp_score", "game_process_score"])
    mvp_rho = float(spearmanr(valid_mvp["game_process_score"], valid_mvp["mvp_score"]).statistic)

    # Step 3: Player aggregation with EW weighting, EB shrinkage, Bootstrap 95% CI, and Version Adaptability
    latest_dt = p["dt"].max()
    delta_days = (latest_dt - p["dt"]).dt.total_seconds().to_numpy() / 86400.0
    p["ew_w"] = np.exp(-np.clip(delta_days, 0.0, None) / float(tau_days))

    # Latest version stage hero meta scores for version adaptability
    latest_order = int(df_hero_version["version_order"].max())
    latest_hv = df_hero_version[df_hero_version["version_order"] == latest_order]
    hero_meta_map = dict(zip(latest_hv["hero_name"].astype(str), latest_hv["meta_score"].astype(float)))
    hero_tier_map = dict(zip(latest_hv["hero_name"].astype(str), latest_hv["tier"].astype(str)))

    # Variance-component EB shrinkage factor k per position
    pos_prior_k: dict[str, float] = {}
    pos_mean_map: dict[str, float] = {}
    for pos, grp in p.groupby("position_desc"):
        pos_mean_map[str(pos)] = float(grp["game_process_score"].mean())
        p_means = grp.groupby("player_key")["game_process_score"].agg(["mean", "count", "var"])
        eligible = p_means[p_means["count"] >= 10]
        within_var = float(eligible["var"].mean()) if len(eligible) > 3 else 1.0
        between_var = max(float(eligible["mean"].var()) - within_var / max(float(eligible["count"].mean()), 1.0), 0.05) if len(eligible) > 3 else 0.25
        pos_prior_k[str(pos)] = float(np.clip(within_var / between_var, 4.0, 25.0))

    rng = np.random.default_rng(seed)
    rating_rows = []
    timeline_rows = []

    for (pkey, pos), grp in p.sort_values("dt").groupby(["player_key", "position_desc"]):
        if str(pos) not in POSITIONS:
            continue
        n = len(grp)
        scores = grp["game_process_score"].to_numpy(dtype=float)
        ws = grp["ew_w"].to_numpy(dtype=float)
        raw_ew = float(np.sum(ws * scores) / (np.sum(ws) + 1e-9))

        k = pos_prior_k.get(str(pos), 10.0)
        mu_pos = pos_mean_map.get(str(pos), 0.0)
        n_eff = float((np.sum(ws) ** 2) / (np.sum(ws**2) + 1e-9))
        shrunk = (n_eff * raw_ew + k * mu_pos) / (n_eff + k)

        # Bootstrap 95% CI
        boot_vals = np.empty(n_bootstrap, dtype=float)
        for bi in range(n_bootstrap):
            idx = rng.integers(0, n, size=n)
            b_s = scores[idx]
            b_w = ws[idx]
            b_raw = float(np.sum(b_w * b_s) / (np.sum(b_w) + 1e-9))
            boot_vals[bi] = (n_eff * b_raw + k * mu_pos) / (n_eff + k)
        ci_low, ci_high = float(np.percentile(boot_vals, 2.5)), float(np.percentile(boot_vals, 97.5))

        # Hero pool & version adaptability
        hero_cnts = grp["hero_name"].value_counts()
        top_heroes = [
            {
                "hero": str(h),
                "games": int(c),
                "win_rate": round(float(grp.loc[grp["hero_name"] == h, "is_win"].mean()), 3),
                "tier": hero_tier_map.get(str(h), "T3"),
            }
            for h, c in hero_cnts.head(6).items()
        ]
        # Adaptability: share of player's games on current T0/T1 heroes + weighted meta_score
        t01_share = float(np.mean([1.0 if hero_tier_map.get(str(h)) in ("T0", "T1") else 0.0 for h in grp["hero_name"]]))
        avg_meta = float(np.mean([hero_meta_map.get(str(h), -0.5) for h in grp["hero_name"]]))
        adapt_score = float(np.clip(50.0 + 25.0 * avg_meta + 25.0 * (t01_share - 0.5), 0.0, 100.0))

        # Latest team
        latest_team = str(grp.iloc[-1]["team_name"])
        all_teams = list(dict.fromkeys(grp["team_name"].astype(str).tolist()))
        trend = _detect_trend_label(scores.tolist())

        rating_rows.append(
            {
                "player_key": str(pkey),
                "position": str(pos),
                "latest_team": latest_team,
                "teams_2026": all_teams,
                "n_games": int(n),
                "insufficient_sample": bool(n < min_games),
                "process_score_raw": shrunk,
                "ci_low_raw": ci_low,
                "ci_high_raw": ci_high,
                "win_rate": float(grp["is_win"].mean()),
                "avg_mvp_score": float(grp["mvp_score"].mean()),
                "avg_participation": float(grp["participation_rate"].mean()),
                "avg_hurt_to_hero_pm": float(grp["hurt_to_hero_per_min"].mean()),
                "avg_gold_pm": float(grp["gold_per_min"].mean()),
                "avg_death_pm": float(grp["death_per_min"].mean()),
                "hero_pool_size": int(hero_cnts.size),
                "top_heroes": top_heroes,
                "version_adaptability": round(adapt_score, 1),
                "t01_hero_share": round(t01_share, 3),
                "trend_label": trend,
            }
        )

        # Stage-level timeline points per player
        for (v_order, v_stage), sgrp in grp.groupby(["version_order", "version_stage"]):
            sn = len(sgrp)
            sm = float(sgrp["game_process_score"].mean())
            sse = float(sgrp["game_process_score"].std() / np.sqrt(sn)) if sn > 1 else 0.45
            timeline_rows.append(
                {
                    "player_key": str(pkey),
                    "position": str(pos),
                    "version_order": int(v_order),
                    "version_stage": str(v_stage),
                    "team_name": str(sgrp.iloc[-1]["team_name"]),
                    "n_games": int(sn),
                    "score_raw": sm,
                    "ci_low_raw": sm - 1.96 * sse,
                    "ci_high_raw": sm + 1.96 * sse,
                    "win_rate": float(sgrp["is_win"].mean()),
                }
            )

    df_ratings = pd.DataFrame(rating_rows)
    # Convert raw process scores to readable 0-100 scale per position (mean=70, std=10) + percentile
    for pos in POSITIONS:
        mask = (df_ratings["position"] == pos) & (~df_ratings["insufficient_sample"])
        if mask.sum() > 1:
            mu = float(df_ratings.loc[mask, "process_score_raw"].mean())
            sd = float(df_ratings.loc[mask, "process_score_raw"].std()) + 1e-6
        else:
            mu, sd = 0.0, 1.0
        all_pos_mask = df_ratings["position"] == pos
        df_ratings.loc[all_pos_mask, "rating"] = 70.0 + 10.0 * (df_ratings.loc[all_pos_mask, "process_score_raw"] - mu) / sd
        df_ratings.loc[all_pos_mask, "ci_low"] = 70.0 + 10.0 * (df_ratings.loc[all_pos_mask, "ci_low_raw"] - mu) / sd
        df_ratings.loc[all_pos_mask, "ci_high"] = 70.0 + 10.0 * (df_ratings.loc[all_pos_mask, "ci_high_raw"] - mu) / sd
        df_ratings.loc[all_pos_mask, "pos_percentile"] = df_ratings.loc[all_pos_mask, "process_score_raw"].rank(pct=True) * 100.0

    # Also scale timeline points using the same position transform
    df_timelines = pd.DataFrame(timeline_rows)
    for pos in POSITIONS:
        mask = (df_ratings["position"] == pos) & (~df_ratings["insufficient_sample"])
        mu = float(df_ratings.loc[mask, "process_score_raw"].mean()) if mask.sum() > 1 else 0.0
        sd = (float(df_ratings.loc[mask, "process_score_raw"].std()) + 1e-6) if mask.sum() > 1 else 1.0
        tmask = df_timelines["position"] == pos
        df_timelines.loc[tmask, "rating"] = 70.0 + 10.0 * (df_timelines.loc[tmask, "score_raw"] - mu) / sd
        df_timelines.loc[tmask, "ci_low"] = 70.0 + 10.0 * (df_timelines.loc[tmask, "ci_low_raw"] - mu) / sd
        df_timelines.loc[tmask, "ci_high"] = 70.0 + 10.0 * (df_timelines.loc[tmask, "ci_high_raw"] - mu) / sd

    df_ratings = df_ratings.sort_values(["insufficient_sample", "rating"], ascending=[True, False]).reset_index(drop=True)
    return PlayerProcessResult(
        player_ratings=df_ratings,
        player_timelines=df_timelines,
        player_game_scores=p,
        winshares_weights=weights,
        mvp_spearman=mvp_rho,
        winshares_fit_acc=fit_acc,
    )
