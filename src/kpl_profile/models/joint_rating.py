"""S1: Joint estimation of dynamic team rating Θ_team(t) and hero×version strength η(h, v)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from scipy import sparse
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import r2_score, roc_auc_score


@dataclass
class JointModelResult:
    team_ratings: pd.DataFrame
    hero_version_strength: pd.DataFrame
    oof_team_ratings: pd.DataFrame  # battle_id -> camp1_theta_oof, camp2_theta_oof
    rolling_auc: float
    rolling_r2: float
    best_params: dict[str, Any]
    side_effect_gdpm: float
    side_effect_logit: float


def _build_design_matrix(
    df_battles: pd.DataFrame,
    df_players: pd.DataFrame,
    team_to_idx: dict[str, int],
    hero_to_idx: dict[str, int],
    hv_to_idx: dict[tuple[str, str], int],
    hero_scale: float = 0.15,
    hv_scale: float = 0.08,
) -> sparse.csr_matrix:
    """Build sparse design matrix with hierarchical shrinkage scaling:
    y = side + (Θ_A - Θ_B) + hero_scale * Σ(μ_h) + hv_scale * Σ(δ_{h,v})
    Smaller scales on μ_h and δ_{h,v} act as tighter L2 priors so 600+ hero×version
    dummies do not drown out team strength Θ_team(t).
    """
    n_b = len(df_battles)
    n_t = len(team_to_idx)
    n_h = len(hero_to_idx)
    n_hv = len(hv_to_idx)
    offset_t = 1
    offset_h = offset_t + n_t
    offset_hv = offset_h + n_h
    n_cols = offset_hv + n_hv

    bid_to_row = {bid: i for i, bid in enumerate(df_battles["battle_id"].tolist())}
    rows: list[int] = []
    cols: list[int] = []
    vals: list[float] = []

    for i, row in enumerate(df_battles.itertuples(index=False)):
        rows.append(i)
        cols.append(0)
        vals.append(1.0)

        t1 = team_to_idx.get(str(row.camp1_team_name))
        if t1 is not None:
            rows.append(i)
            cols.append(offset_t + t1)
            vals.append(1.0)
        t2 = team_to_idx.get(str(row.camp2_team_name))
        if t2 is not None:
            rows.append(i)
            cols.append(offset_t + t2)
            vals.append(-1.0)

    sub_p = df_players[df_players["battle_id"].isin(bid_to_row)]
    for row in sub_p.itertuples(index=False):
        r_idx = bid_to_row[row.battle_id]
        sign = 1.0 if int(row.camp) == 1 else -1.0
        hname = str(row.hero_name)
        vstage = str(row.version_stage)
        hi = hero_to_idx.get(hname)
        if hi is not None and hero_scale > 0:
            rows.append(r_idx)
            cols.append(offset_h + hi)
            vals.append(sign * hero_scale)
        hvi = hv_to_idx.get((hname, vstage))
        if hvi is not None and hv_scale > 0:
            rows.append(r_idx)
            cols.append(offset_hv + hvi)
            vals.append(sign * hv_scale)

    return sparse.csr_matrix((vals, (rows, cols)), shape=(n_b, n_cols))


def _time_weights(dates: pd.Series, ref_date: pd.Timestamp, tau_days: float) -> np.ndarray:
    delta = (ref_date - dates).dt.total_seconds().to_numpy() / 86400.0
    delta = np.clip(delta, 0.0, None)
    return np.exp(-delta / float(tau_days))


def fit_joint_team_hero_model(
    df_battles: pd.DataFrame,
    df_players: pd.DataFrame,
    df_bp: pd.DataFrame,
    tau_grid: list[float] | None = None,
    alpha_grid: list[float] | None = None,
    hero_scale: float = 0.15,
    hv_scale: float = 0.08,
) -> JointModelResult:
    """Jointly estimate Θ_team(t) and η(h, v) with hierarchical L2 shrinkage & rolling-origin CV."""
    tau_grid = tau_grid or [45.0, 75.0, 120.0]
    alpha_grid = alpha_grid or [15.0, 40.0, 80.0]

    b = df_battles.dropna(subset=["gold_diff_per_min", "camp1_win"]).copy()
    b["dt"] = pd.to_datetime(b["start_time"], errors="coerce")
    b = b.dropna(subset=["dt"]).sort_values(["dt", "battle_id"]).reset_index(drop=True)

    teams = sorted(set(b["camp1_team_name"].astype(str)) | set(b["camp2_team_name"].astype(str)))
    heroes = sorted(df_players["hero_name"].dropna().astype(str).unique())
    hvs = sorted(
        {(str(r.hero_name), str(r.version_stage)) for r in df_players[["hero_name", "version_stage"]].drop_duplicates().itertuples(index=False)}
    )

    team_to_idx = {t: i for i, t in enumerate(teams)}
    hero_to_idx = {h: i for i, h in enumerate(heroes)}
    hv_to_idx = {hv: i for i, hv in enumerate(hvs)}

    X_all = _build_design_matrix(
        b, df_players, team_to_idx, hero_to_idx, hv_to_idx, hero_scale=hero_scale, hv_scale=hv_scale
    )
    y_gdpm = b["gold_diff_per_min"].to_numpy(dtype=float)
    y_win = b["camp1_win"].to_numpy(dtype=int)

    unique_dates = sorted(b["dt"].dt.date.unique())
    eval_start_idx = max(int(len(unique_dates) * 0.35), 10)
    eval_dates = unique_dates[eval_start_idx:]
    n_blocks = min(10, len(eval_dates))
    block_edges = [eval_dates[int(i * len(eval_dates) / n_blocks)] for i in range(n_blocks)]

    best_auc = -1.0
    best_r2 = -1e9
    best_params = {"tau_days": tau_grid[-1], "ridge_alpha": alpha_grid[-1], "hero_scale": hero_scale, "hv_scale": hv_scale}

    for tau in tau_grid:
        for alpha in alpha_grid:
            preds_gdpm = []
            trues_win = []
            trues_gdpm = []
            for bi, start_d in enumerate(block_edges):
                end_d = block_edges[bi + 1] if bi + 1 < len(block_edges) else None
                tr_mask = (b["dt"].dt.date < start_d).to_numpy()
                if end_d is not None:
                    te_mask = ((b["dt"].dt.date >= start_d) & (b["dt"].dt.date < end_d)).to_numpy()
                else:
                    te_mask = (b["dt"].dt.date >= start_d).to_numpy()
                if tr_mask.sum() < 40 or te_mask.sum() == 0:
                    continue
                ref_ts = pd.Timestamp(start_d)
                w_tr = _time_weights(b.loc[tr_mask, "dt"], ref_ts, tau)

                ridge = Ridge(alpha=alpha, fit_intercept=False)
                ridge.fit(X_all[tr_mask], y_gdpm[tr_mask], sample_weight=w_tr)
                p_g = ridge.predict(X_all[te_mask])

                preds_gdpm.append(p_g)
                trues_gdpm.append(y_gdpm[te_mask])
                trues_win.append(y_win[te_mask])

            if preds_gdpm:
                tw = np.concatenate(trues_win)
                pg = np.concatenate(preds_gdpm)
                tg = np.concatenate(trues_gdpm)
                # Use continuous gold_diff_per_min prediction to rank win probability (higher power!)
                auc = float(roc_auc_score(tw, pg))
                r2 = float(r2_score(tg, pg))
                if auc > best_auc:
                    best_auc = auc
                    best_r2 = r2
                    best_params = {
                        "tau_days": float(tau),
                        "ridge_alpha": float(alpha),
                        "hero_scale": hero_scale,
                        "hv_scale": hv_scale,
                    }

    # Strictly out-of-fold rolling Θ_team_oof(t)
    best_tau = best_params["tau_days"]
    best_alpha = best_params["ridge_alpha"]
    oof_c1 = np.zeros(len(b), dtype=float)
    oof_c2 = np.zeros(len(b), dtype=float)
    offset_t = 1
    n_t = len(teams)

    step = max(1, len(unique_dates) // 25)
    checkpoint_dates = unique_dates[::step]
    for ci, start_d in enumerate(checkpoint_dates):
        end_d = checkpoint_dates[ci + 1] if ci + 1 < len(checkpoint_dates) else None
        tr_mask = (b["dt"].dt.date < start_d).to_numpy()
        if end_d is not None:
            te_mask = ((b["dt"].dt.date >= start_d) & (b["dt"].dt.date < end_d)).to_numpy()
        else:
            te_mask = (b["dt"].dt.date >= start_d).to_numpy()
        if tr_mask.sum() < 20 or te_mask.sum() == 0:
            continue
        w_tr = _time_weights(b.loc[tr_mask, "dt"], pd.Timestamp(start_d), best_tau)
        ridge = Ridge(alpha=best_alpha, fit_intercept=False)
        ridge.fit(X_all[tr_mask], y_gdpm[tr_mask], sample_weight=w_tr)
        theta_vec = ridge.coef_[offset_t : offset_t + n_t]
        std_th = float(np.std(theta_vec)) if np.std(theta_vec) > 1e-6 else 1.0
        theta_std = (theta_vec - float(np.mean(theta_vec))) / std_th
        for idx in np.where(te_mask)[0]:
            t1 = team_to_idx[str(b.at[idx, "camp1_team_name"])]
            t2 = team_to_idx[str(b.at[idx, "camp2_team_name"])]
            oof_c1[idx] = theta_std[t1]
            oof_c2[idx] = theta_std[t2]

    df_oof = pd.DataFrame(
        {
            "battle_id": b["battle_id"].values,
            "camp1_theta_oof": oof_c1,
            "camp2_theta_oof": oof_c2,
        }
    )

    # Full-sample joint fit (EW weighted to latest date)
    latest_dt = b["dt"].max()
    w_full = _time_weights(b["dt"], latest_dt, best_tau)
    ridge_full = Ridge(alpha=best_alpha, fit_intercept=False)
    ridge_full.fit(X_all, y_gdpm, sample_weight=w_full)

    logit_full = LogisticRegression(C=0.2, fit_intercept=False, max_iter=500)
    logit_full.fit(X_all, y_win, sample_weight=w_full)

    coef_g = ridge_full.coef_
    coef_w = logit_full.coef_[0]
    side_g = float(coef_g[0])
    side_w = float(coef_w[0])

    theta_g = coef_g[offset_t : offset_t + n_t]
    theta_w = coef_w[offset_t : offset_t + n_t]
    theta_g = theta_g - np.mean(theta_g)
    theta_w = theta_w - np.mean(theta_w)

    team_rows = []
    for tname, ti in team_to_idx.items():
        m1 = b["camp1_team_name"] == tname
        m2 = b["camp2_team_name"] == tname
        n_games = int((m1 | m2).sum())
        wins = int((b.loc[m1, "camp1_win"] == 1).sum() + (b.loc[m2, "camp1_win"] == 0).sum())
        last_dt = b.loc[m1 | m2, "dt"].max()
        team_rows.append(
            {
                "team_name": tname,
                "theta_gdpm": float(theta_g[ti]),
                "theta_logit": float(theta_w[ti]),
                "rating_100": float(50.0 + 15.0 * (theta_g[ti] / (np.std(theta_g) + 1e-6))),
                "n_games": n_games,
                "win_rate": wins / max(n_games, 1),
                "last_played": str(last_dt.date()) if pd.notna(last_dt) else "",
            }
        )
    df_teams = pd.DataFrame(team_rows).sort_values("theta_gdpm", ascending=False).reset_index(drop=True)

    # Unscale hero & hero×version coefficients back to native gold_diff_per_min units
    offset_h = offset_t + n_t
    offset_hv = offset_h + len(heroes)
    mu_h_g = coef_g[offset_h : offset_h + len(heroes)] * hero_scale
    delta_hv_g = coef_g[offset_hv:] * hv_scale
    mu_h_w = coef_w[offset_h : offset_h + len(heroes)] * hero_scale
    delta_hv_w = coef_w[offset_hv:] * hv_scale

    stage_battles = b.groupby("version_stage")["battle_id"].nunique().to_dict()
    stage_orders = b.groupby("version_stage")["version_order"].min().to_dict()
    picks_agg = (
        df_players.groupby(["version_stage", "hero_name"])
        .agg(
            picks=("battle_id", "count"),
            wins=("is_win", "sum"),
            main_pos=("position_desc", lambda s: s.mode().iloc[0] if len(s) else "未知"),
        )
        .reset_index()
    )
    bans_agg = (
        df_bp[df_bp["is_ban_or_pick"] == 0]
        .groupby(["version_stage", "hero_name"])["battle_id"]
        .count()
        .rename("bans")
        .reset_index()
    )
    hv_df = picks_agg.merge(bans_agg, on=["version_stage", "hero_name"], how="left")
    hv_df["bans"] = hv_df["bans"].fillna(0).astype(int)

    eta_g_list = []
    eta_w_list = []
    for row in hv_df.itertuples(index=False):
        hi = hero_to_idx.get(str(row.hero_name))
        hvi = hv_to_idx.get((str(row.hero_name), str(row.version_stage)))
        eg = (mu_h_g[hi] if hi is not None else 0.0) + (delta_hv_g[hvi] if hvi is not None else 0.0)
        ew = (mu_h_w[hi] if hi is not None else 0.0) + (delta_hv_w[hvi] if hvi is not None else 0.0)
        eta_g_list.append(float(eg))
        eta_w_list.append(float(ew))

    hv_df["eta_gdpm"] = eta_g_list
    hv_df["eta_logit"] = eta_w_list
    hv_df["stage_battles"] = hv_df["version_stage"].map(stage_battles).fillna(1).astype(int)
    hv_df["version_order"] = hv_df["version_stage"].map(stage_orders).fillna(99).astype(int)
    hv_df["pick_rate"] = hv_df["picks"] / hv_df["stage_battles"]
    hv_df["ban_rate"] = hv_df["bans"] / hv_df["stage_battles"]
    hv_df["bp_rate"] = (hv_df["picks"] + hv_df["bans"]) / hv_df["stage_battles"]
    hv_df["win_rate"] = hv_df["wins"] / hv_df["picks"].clip(lower=1)

    hv_df["eta_z"] = hv_df.groupby("version_stage")["eta_gdpm"].transform(lambda s: (s - s.mean()) / (s.std() + 1e-6))
    hv_df["bp_z"] = hv_df.groupby("version_stage")["bp_rate"].transform(lambda s: (s - s.mean()) / (s.std() + 1e-6))
    hv_df["meta_score"] = 0.65 * hv_df["eta_z"] + 0.35 * hv_df["bp_z"]

    def _assign_tier(sub: pd.DataFrame) -> pd.Series:
        ranks = sub["meta_score"].rank(pct=True)
        tiers = []
        for r, bp, pk in zip(ranks, sub["bp_rate"], sub["picks"]):
            if (bp >= 0.15 or pk >= 12) and r >= 0.88:
                tiers.append("T0")
            elif (bp >= 0.08 or pk >= 8) and r >= 0.68:
                tiers.append("T1")
            elif r >= 0.35:
                tiers.append("T2")
            else:
                tiers.append("T3")
        return pd.Series(tiers, index=sub.index)

    hv_df["tier"] = hv_df.groupby("version_stage", group_keys=False).apply(_assign_tier)
    hv_df = hv_df.sort_values(["version_order", "meta_score"], ascending=[True, False]).reset_index(drop=True)

    return JointModelResult(
        team_ratings=df_teams,
        hero_version_strength=hv_df,
        oof_team_ratings=df_oof,
        rolling_auc=best_auc,
        rolling_r2=best_r2,
        best_params=best_params,
        side_effect_gdpm=side_g,
        side_effect_logit=side_w,
    )
