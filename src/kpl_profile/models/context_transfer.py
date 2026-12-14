"""M6: Predetermined context adjustment (γ), 2026 Transfer DiD, Hero Pair EB Synergy, and True/False Meta Mirror."""

from __future__ import annotations

import itertools
from collections import Counter
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.preprocessing import OneHotEncoder, SplineTransformer

from .player_process import (
    ALLOWED_PROCESS_METRICS,
    POSITIONS,
    _compute_prior_pace,
    validate_context_metrics,
)

METRIC_LABELS_CN = {
    "participation_rate": "打架参团率",
    "hurt_to_hero_per_min": "分均对英雄伤害",
    "gold_per_min": "分均经济",
    "death_per_min": "分均阵亡",
    "assist_per_min": "分均助攻",
}


@dataclass
class ContextTransferResult:
    gamma_effects: list[dict[str, Any]]
    transfer_cases: list[dict[str, Any]]
    hero_synergies: list[dict[str, Any]]
    meta_mirror: dict[str, list[dict[str, Any]]]


def fit_context_and_transfers(
    df_battles: pd.DataFrame,
    df_players: pd.DataFrame,
    df_game_scores: pd.DataFrame,
    df_hero_version: pd.DataFrame,
    min_pair_games: int = 15,
    min_transfer_side_games: int = 6,
) -> ContextTransferResult:
    """Run M6:
    1) Context adjustment γ_m using ONLY non-zero-sum metrics & predetermined teammate priors.
    2) 2026 Transfer DiD (before vs after, matched same-position control, context prediction vs actual).
    3) Hero-pair Empirical Bayes excess win rate (strict n >= 15 gate).
    4) True vs False Meta Hero Mirror (raw win rate vs team-adjusted η).
    """
    validate_context_metrics(ALLOWED_PROCESS_METRICS)

    p = df_game_scores.sort_values(["dt", "battle_id"]).reset_index(drop=True).copy()
    pace_df = _compute_prior_pace(df_battles)
    if "pace_prior_dur" not in p.columns:
        p = p.merge(pace_df, on="battle_id", how="left")

    # 1. Compute strictly predetermined player prior style (expanding mean strictly before each battle date)
    p["match_date"] = p["dt"].dt.date
    # Standardize raw metrics within position for comparable γ interpretation
    for m in ALLOWED_PROCESS_METRICS:
        p[f"std_{m}"] = p.groupby("position_desc")[m].transform(lambda s: (s - s.mean()) / (s.std() + 1e-6))

    # Build strictly prior running average per player across chronological match dates
    prior_hist: dict[str, dict[str, list[float]]] = {}
    player_prior_rows = []
    for mdate, dgrp in p.groupby("match_date", sort=True):
        # First read priors strictly before mdate
        for row in dgrp.itertuples(index=True):
            pkey = str(row.player_key)
            h = prior_hist.get(pkey)
            rec = {"row_idx": row.Index}
            for m in ALLOWED_PROCESS_METRICS:
                vals = h[m] if (h and len(h[m]) >= 3) else None
                rec[f"prior_{m}"] = float(np.mean(vals[-30:])) if vals else 0.0
            player_prior_rows.append(rec)
        # Then update history with mdate games
        for row in dgrp.itertuples(index=False):
            pkey = str(row.player_key)
            h = prior_hist.setdefault(pkey, {m: [] for m in ALLOWED_PROCESS_METRICS})
            for m in ALLOWED_PROCESS_METRICS:
                h[m].append(float(getattr(row, f"std_{m}")))

    df_priors = pd.DataFrame(player_prior_rows).set_index("row_idx")
    for m in ALLOWED_PROCESS_METRICS:
        p[f"prior_{m}"] = df_priors[f"prior_{m}"]

    # Compute predetermined teammate LOO prior mean: â_{-i}^{(prior)}
    for m in ALLOWED_PROCESS_METRICS:
        grp_sum = p.groupby(["battle_id", "camp"])[f"prior_{m}"].transform("sum")
        grp_cnt = p.groupby(["battle_id", "camp"])[f"prior_{m}"].transform("count")
        p[f"teammate_prior_{m}"] = (grp_sum - p[f"prior_{m}"]) / (grp_cnt - 1).clip(lower=1)

    # Fit γ_m via OLS/Ridge with player fixed effects + Spline(dur_sec) + pace_prior
    # Only evaluate after first 20% of dates so priors are warm
    all_dates = sorted(p["match_date"].unique())
    warm_cut = all_dates[max(1, int(len(all_dates) * 0.20))]
    pw = p[p["match_date"] >= warm_cut].copy()

    ohe_p = OneHotEncoder(handle_unknown="ignore", sparse_output=True)
    X_pf = ohe_p.fit_transform(pw[["player_key", "version_stage"]])
    spline = SplineTransformer(n_knots=4, degree=2, include_bias=False)
    X_dur = spline.fit_transform(pw[["dur_sec"]].to_numpy(dtype=float))
    X_pace = pw[["pace_prior_dur", "pace_prior_kpm"]].to_numpy(dtype=float)
    X_pace = (X_pace - X_pace.mean(axis=0)) / (X_pace.std(axis=0) + 1e-6)

    from scipy import sparse

    gamma_map: dict[str, float] = {}
    gamma_effects: list[dict[str, Any]] = []
    rng = np.random.default_rng(42)

    for m in ALLOWED_PROCESS_METRICS:
        tm_col = pw[f"teammate_prior_{m}"].to_numpy(dtype=float).reshape(-1, 1)
        y_m = pw[f"std_{m}"].to_numpy(dtype=float)
        X_m = sparse.hstack([sparse.csr_matrix(tm_col), X_pf, sparse.csr_matrix(X_dur), sparse.csr_matrix(X_pace)], format="csr")
        reg = Ridge(alpha=15.0)
        reg.fit(X_m, y_m)
        gamma_val = float(reg.coef_[0])

        # Bootstrap SE over battles (60 resamples for speed & cluster robustness)
        unique_bids = pw["battle_id"].unique()
        bid_groups = pw.groupby("battle_id").indices
        boot_g = []
        for _ in range(40):
            sb = rng.choice(unique_bids, size=len(unique_bids), replace=True)
            idx = np.concatenate([bid_groups[b] for b in sb])
            r_b = Ridge(alpha=15.0).fit(X_m[idx], y_m[idx])
            boot_g.append(float(r_b.coef_[0]))
        ci_l, ci_h = float(np.percentile(boot_g, 2.5)), float(np.percentile(boot_g, 97.5))
        sig = (ci_l > 0) or (ci_h < 0)
        gamma_map[m] = gamma_val if sig else 0.0

        if sig:
            interp = f"队友该项风格每高 1 档，个人表现平均被带动 {gamma_val:+.2f} 档（显著受队伍体系影响）"
        else:
            interp = "受队友历史风格直接带动不显著，更多由选手个人习惯决定"

        gamma_effects.append(
            {
                "metric": m,
                "label": METRIC_LABELS_CN[m],
                "gamma": round(gamma_val, 3),
                "ci_low": round(ci_l, 3),
                "ci_high": round(ci_h, 3),
                "significant": bool(sig),
                "interpretation": interp,
            }
        )

    # 2. 2026 Transfer DiD Cases
    # Scale single-game process score to 70 + 10*z per position for consistent rating scale
    pos_score_stats = {}
    for pos, grp in p.groupby("position_desc"):
        pos_score_stats[str(pos)] = (float(grp["game_process_score"].mean()), float(grp["game_process_score"].std()) + 1e-6)
    p["game_rating_70"] = [
        70.0 + 10.0 * (s - pos_score_stats[str(pos)][0]) / pos_score_stats[str(pos)][1]
        for s, pos in zip(p["game_process_score"], p["position_desc"])
    ]

    # Identify players who played for 2+ teams in the same position with >= min_transfer_side_games each
    transfer_cases: list[dict[str, Any]] = []
    non_transfer_players: set[tuple[str, str]] = set()
    for (pkey, pos), grp in p.groupby(["player_key", "position_desc"]):
        if str(pos) not in POSITIONS:
            continue
        t_counts = grp["team_name"].value_counts()
        if len(t_counts) == 1:
            non_transfer_players.add((str(pkey), str(pos)))

    for (pkey, pos), grp in p.sort_values("dt").groupby(["player_key", "position_desc"]):
        if str(pos) not in POSITIONS:
            continue
        teams_ordered = list(dict.fromkeys(grp["team_name"].astype(str).tolist()))
        if len(teams_ordered) < 2:
            continue
        # Compare primary old team (earliest with >= min_games) vs primary new team (latest with >= min_games)
        valid_teams = [t for t in teams_ordered if (grp["team_name"] == t).sum() >= min_transfer_side_games]
        if len(valid_teams) < 2:
            continue
        t_old, t_new = valid_teams[0], valid_teams[-1]
        g_old = grp[grp["team_name"] == t_old]
        g_new = grp[grp["team_name"] == t_new]
        split_dt = g_new["dt"].min()

        # Matched control: same-position non-transferred players before vs after split_dt
        ctrl = p[(p["position_desc"] == pos) & (p["player_key"].isin([k for k, pp in non_transfer_players if pp == pos]))]
        ctrl_pre = ctrl[ctrl["dt"] < split_dt]["game_rating_70"]
        ctrl_post = ctrl[ctrl["dt"] >= split_dt]["game_rating_70"]
        ctrl_delta = float(ctrl_post.mean() - ctrl_pre.mean()) if (len(ctrl_pre) >= 10 and len(ctrl_post) >= 10) else 0.0

        r_pre = float(g_old["game_rating_70"].mean())
        r_post = float(g_new["game_rating_70"].mean())
        raw_delta = r_post - r_pre
        did_effect = raw_delta - ctrl_delta

        # Approximate SE of DiD
        se_pre = float(g_old["game_rating_70"].std() / np.sqrt(len(g_old))) if len(g_old) > 1 else 3.0
        se_post = float(g_new["game_rating_70"].std() / np.sqrt(len(g_new))) if len(g_new) > 1 else 3.0
        did_se = float(np.sqrt(se_pre**2 + se_post**2))

        wr_pre = float(g_old["is_win"].mean())
        wr_post = float(g_new["is_win"].mean())

        # Style shift & Context prediction vs actual
        metric_shifts = []
        style_shift_norm = 0.0
        for m in ALLOWED_PROCESS_METRICS:
            act_pre = float(g_old[f"std_{m}"].mean())
            act_post = float(g_new[f"std_{m}"].mean())
            act_diff = act_post - act_pre
            style_shift_norm += act_diff**2

            tm_pre = float(g_old[f"teammate_prior_{m}"].mean())
            tm_post = float(g_new[f"teammate_prior_{m}"].mean())
            pred_diff = gamma_map.get(m, 0.0) * (tm_post - tm_pre)

            metric_shifts.append(
                {
                    "metric": m,
                    "label": METRIC_LABELS_CN[m],
                    "raw_pre": round(float(g_old[m].mean()), 3 if m in ("participation_rate", "death_per_min", "assist_per_min") else 0),
                    "raw_post": round(float(g_new[m].mean()), 3 if m in ("participation_rate", "death_per_min", "assist_per_min") else 0),
                    "actual_shift_sd": round(act_diff, 2),
                    "pred_shift_sd": round(pred_diff, 2),
                }
            )
        style_shift_mag = float(np.sqrt(style_shift_norm / len(ALLOWED_PROCESS_METRICS)))

        # Plain-Chinese verdict
        if did_effect >= 3.5:
            verdict = "换队起飞"
            verdict_note = f"扣除同位置环境波动后净涨 {did_effect:+.1f} 分，在新队伍打出了更高个人价值"
        elif did_effect <= -3.5:
            verdict = "水土不服"
            verdict_note = f"扣除同位置环境波动后净降 {did_effect:+.1f} 分，换队后个人状态或体系适配明显回落"
        elif r_pre >= 73.0 and r_post >= 73.0:
            verdict = "自带体系"
            verdict_note = "无论在老东家还是新队伍都保持一线水准，个人实力不依赖单一体系"
        elif style_shift_mag >= 0.45:
            verdict = "打法重塑"
            verdict_note = "个人评分波动不大，但多项局内风格明显转向，被新队战术重新定位"
        else:
            verdict = "平稳过渡"
            verdict_note = "换队前后个人评分与打法均保持稳定"

        transfer_cases.append(
            {
                "player_key": str(pkey),
                "position": str(pos),
                "from_team": t_old,
                "to_team": t_new,
                "transfer_date": str(split_dt.date()),
                "n_pre": int(len(g_old)),
                "n_post": int(len(g_new)),
                "rating_pre": round(r_pre, 1),
                "rating_post": round(r_post, 1),
                "raw_delta": round(raw_delta, 1),
                "did_effect": round(did_effect, 1),
                "did_ci_low": round(did_effect - 1.96 * did_se, 1),
                "did_ci_high": round(did_effect + 1.96 * did_se, 1),
                "win_rate_pre": round(wr_pre, 3),
                "win_rate_post": round(wr_post, 3),
                "style_shift": round(style_shift_mag, 2),
                "verdict": verdict,
                "verdict_note": verdict_note,
                "metric_shifts": metric_shifts,
            }
        )

    transfer_cases.sort(key=lambda x: abs(x["did_effect"]), reverse=True)

    # 3. Hero Pair Empirical Bayes Excess Win Rate (strict n >= min_pair_games)
    hero_wr = df_players.groupby("hero_name")["is_win"].agg(["mean", "count"]).to_dict("index")
    pair_games = Counter()
    pair_wins = Counter()
    for (bid, camp), grp in df_players.groupby(["battle_id", "camp"]):
        win = int(grp["is_win"].iloc[0])
        hs = sorted(grp["hero_name"].dropna().astype(str).unique().tolist())
        for h1, h2 in itertools.combinations(hs, 2):
            pair_games[(h1, h2)] += 1
            pair_wins[(h1, h2)] += win

    synergy_rows = []
    prior_k = 12.0  # EB shrinkage strength
    for (h1, h2), cnt in pair_games.items():
        if cnt < min_pair_games:
            continue
        w = pair_wins[(h1, h2)]
        raw_wr = w / cnt
        # Expected win rate under independence of hero main win rates (logit additive approx)
        w1 = np.clip(hero_wr.get(h1, {}).get("mean", 0.5), 0.15, 0.85)
        w2 = np.clip(hero_wr.get(h2, {}).get("mean", 0.5), 0.15, 0.85)
        exp_logit = np.log(w1 / (1 - w1)) + np.log(w2 / (1 - w2))
        exp_wr = float(1.0 / (1.0 + np.exp(-exp_logit)))
        # EB-shrunk pair win rate toward exp_wr
        eb_wr = (w + prior_k * exp_wr) / (cnt + prior_k)
        excess = eb_wr - exp_wr
        se = float(np.sqrt(eb_wr * (1 - eb_wr) / (cnt + prior_k)))
        synergy_rows.append(
            {
                "hero1": h1,
                "hero2": h2,
                "games": int(cnt),
                "raw_wr": round(raw_wr, 3),
                "expected_wr": round(exp_wr, 3),
                "eb_wr": round(eb_wr, 3),
                "excess_wr": round(excess, 3),
                "ci_low": round(excess - 1.96 * se, 3),
                "ci_high": round(excess + 1.96 * se, 3),
            }
        )
    synergy_rows.sort(key=lambda x: x["excess_wr"], reverse=True)

    # 4. True vs False Meta Hero Mirror (全年 picks >= 25)
    h_all = (
        df_hero_version.groupby("hero_name")
        .agg(
            picks=("picks", "sum"),
            bans=("bans", "sum"),
            wins=("wins", "sum"),
            avg_eta=("eta_gdpm", "mean"),
            main_pos=("main_pos", lambda s: s.mode().iloc[0] if len(s) else "未知"),
        )
        .reset_index()
    )
    h_all = h_all[h_all["picks"] >= 25].copy()
    h_all["raw_wr"] = h_all["wins"] / h_all["picks"]
    # Standardize raw_wr and avg_eta to find biggest divergence
    h_all["wr_z"] = (h_all["raw_wr"] - h_all["raw_wr"].mean()) / (h_all["raw_wr"].std() + 1e-6)
    h_all["eta_z"] = (h_all["avg_eta"] - h_all["avg_eta"].mean()) / (h_all["avg_eta"].std() + 1e-6)
    # illusion_gap > 0 means raw_wr looks high, but team-adjusted eta is much lower ("被强队抬起来的虚高英雄")
    h_all["illusion_gap"] = h_all["wr_z"] - h_all["eta_z"]

    overrated = [
        {
            "hero_name": str(r.hero_name),
            "main_pos": str(r.main_pos),
            "picks": int(r.picks),
            "raw_wr": round(float(r.raw_wr), 3),
            "avg_eta": round(float(r.avg_eta), 1),
            "note": "裸胜率偏高，但扣除强队光环后真实带队加分偏低",
        }
        for r in h_all.sort_values("illusion_gap", ascending=False).head(8).itertuples(index=False)
    ]
    underrated = [
        {
            "hero_name": str(r.hero_name),
            "main_pos": str(r.main_pos),
            "picks": int(r.picks),
            "raw_wr": round(float(r.raw_wr), 3),
            "avg_eta": round(float(r.avg_eta), 1),
            "note": "裸胜率吃亏（常被中下游队伍选），扣除队伍差距后真实强度突出",
        }
        for r in h_all.sort_values("illusion_gap", ascending=True).head(8).itertuples(index=False)
    ]

    return ContextTransferResult(
        gamma_effects=gamma_effects,
        transfer_cases=transfer_cases,
        hero_synergies=synergy_rows,
        meta_mirror={"overrated": overrated, "underrated": underrated},
    )
