"""FM-style Match Prediction Engine, Roster Chemistry & Tempo Profiles (v0.3).

Strictly adheres to all statistical guardrails:
- Rolling-origin out-of-fold validation (zero future leakage)
- No zero-sum share metrics in context/win-shares regressions
- No contemporaneous in-game stats as pre-game predictors
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score

POSITIONS = ["对抗路", "打野", "中路", "发育路", "游走"]


@dataclass
class MatchPredictorResult:
    oof_auc: float
    oof_brier: float
    oof_logloss: float
    oof_n_eval: int
    calibration_bins: list[dict[str, Any]]
    model_weights: dict[str, float]
    teams: list[dict[str, Any]]
    fm_players: list[dict[str, Any]]
    hero_catalog: list[dict[str, Any]]
    synergy_pairs: dict[str, float]
    landmark_series: list[dict[str, Any]]


def _sigmoid(x: float | np.ndarray) -> float | np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(x, -12.0, 12.0)))


def _compute_tempo_tag(avg_dur: float, early_ctrl: float, storm_rate: float, kpm: float) -> str:
    if avg_dur <= 15.8 and early_ctrl >= 0.52:
        return "前期控龙速推"
    if storm_rate >= 0.12 or avg_dur >= 17.2:
        return "大后期拉扯王"
    if kpm >= 1.35:
        return "高烈度打架队"
    if early_ctrl >= 0.51:
        return "稳健控龙运营"
    return "均衡拉扯体系"


def fit_match_predictor(
    df_battles: pd.DataFrame,
    df_players: pd.DataFrame,
    df_matches: pd.DataFrame,
    oof_team_ratings: pd.DataFrame,
    team_ratings: pd.DataFrame,
    hero_version_strength: pd.DataFrame,
    player_ratings: pd.DataFrame,
    player_game_scores: pd.DataFrame,
    hero_synergies: list[dict[str, Any]],
    style_points: list[dict[str, Any]],
    min_player_games: int = 10,
) -> MatchPredictorResult:
    """Fit rolling-origin pre-game win probability model and build FM simulator assets."""
    b = df_battles.copy()
    b["start_dt"] = pd.to_datetime(b["start_time"], errors="coerce")
    b = b.dropna(subset=["camp1_win", "start_dt"]).sort_values(["start_dt", "match_id", "battle_seq"]).reset_index(drop=True)

    # Merge strictly past-only OOF team ratings from S1
    oof_t = oof_team_ratings[["battle_id", "camp1_theta_oof", "camp2_theta_oof"]].drop_duplicates("battle_id")
    b = b.merge(oof_t, on="battle_id", how="left")
    b["camp1_theta_oof"] = b["camp1_theta_oof"].fillna(0.0)
    b["camp2_theta_oof"] = b["camp2_theta_oof"].fillna(0.0)

    # Prepare per-battle player & hero lists in chronological order for strict OOF feature tracking
    pg = player_game_scores[["battle_id", "camp", "player_key", "position_desc", "hero_name", "game_process_score", "is_win"]].copy()
    pg_by_battle: dict[str, list[dict[str, Any]]] = {}
    for row in pg.itertuples(index=False):
        pg_by_battle.setdefault(row.battle_id, []).append(
            {
                "camp": int(row.camp),
                "player_key": str(row.player_key),
                "pos": str(row.position_desc),
                "hero": str(row.hero_name),
                "score": float(row.game_process_score) if pd.notna(row.game_process_score) else 0.0,
                "win": int(row.is_win),
            }
        )

    # Sequential strict past-only accumulators (zero leakage!)
    player_score_sum: dict[str, float] = {}
    player_games_cnt: dict[str, int] = {}
    hero_win_sum: dict[str, float] = {}
    hero_games_cnt: dict[str, int] = {}
    ph_win_sum: dict[tuple[str, str], float] = {}
    ph_games_cnt: dict[tuple[str, str], int] = {}
    pair_win_sum: dict[tuple[str, str], float] = {}
    pair_games_cnt: dict[tuple[str, str], int] = {}
    team_hero_counts: dict[str, dict[str, int]] = {}

    feat_rows: list[dict[str, Any]] = []
    for row in b.itertuples(index=False):
        bid = row.battle_id
        plist = pg_by_battle.get(bid, [])
        c1_pl = [x for x in plist if x["camp"] == 1]
        c2_pl = [x for x in plist if x["camp"] == 2]

        # 1. OOF team strength diff
        diff_team = float(row.camp1_theta_oof - row.camp2_theta_oof)

        # 2. OOF 5-player average process rating diff (EB shrunk toward 0)
        def _roster_oof(side_pl: list[dict[str, Any]]) -> float:
            vals = []
            for x in side_pl:
                n = player_games_cnt.get(x["player_key"], 0)
                s = player_score_sum.get(x["player_key"], 0.0)
                vals.append(s / (n + 8.0))
            return float(np.mean(vals)) if vals else 0.0

        diff_roster = _roster_oof(c1_pl) - _roster_oof(c2_pl)

        # 3. OOF hero strength diff (EB shrunk toward 0.5)
        def _hero_oof(side_pl: list[dict[str, Any]]) -> float:
            tot = 0.0
            for x in side_pl:
                n = hero_games_cnt.get(x["hero"], 0)
                w = hero_win_sum.get(x["hero"], 0.0)
                tot += ((w + 6.0) / (n + 12.0)) - 0.5
            return tot

        diff_hero = _hero_oof(c1_pl) - _hero_oof(c2_pl)

        # 4. OOF player-hero mastery diff (EB shrunk excess win rate)
        def _mastery_oof(side_pl: list[dict[str, Any]]) -> float:
            tot = 0.0
            for x in side_pl:
                hn = hero_games_cnt.get(x["hero"], 0)
                h_wr = (hero_win_sum.get(x["hero"], 0.0) + 6.0) / (hn + 12.0)
                key = (x["player_key"], x["hero"])
                pn = ph_games_cnt.get(key, 0)
                pw = ph_win_sum.get(key, 0.0)
                if pn > 0:
                    shrunk = (pw + 5.0 * h_wr) / (pn + 5.0) - h_wr
                    tot += shrunk
            return tot

        diff_mastery = _mastery_oof(c1_pl) - _mastery_oof(c2_pl)

        # 5. OOF hero-pair synergy diff (shrunk pairs within each camp)
        def _syn_oof(side_pl: list[dict[str, Any]]) -> float:
            heroes = sorted({x["hero"] for x in side_pl})
            tot = 0.0
            for i in range(len(heroes)):
                for j in range(i + 1, len(heroes)):
                    k = (heroes[i], heroes[j])
                    pn = pair_games_cnt.get(k, 0)
                    if pn >= 6:
                        p_wr = (pair_win_sum.get(k, 0.0) + 5.0) / (pn + 10.0)
                        tot += (p_wr - 0.5)
            return tot

        diff_syn = _syn_oof(c1_pl) - _syn_oof(c2_pl)

        # 6. Deep-series hero pool depth (active in Game 5/6)
        bseq = int(row.battle_seq) if pd.notna(row.battle_seq) else 1
        t1 = str(row.camp1_team_id)
        t2 = str(row.camp2_team_id)
        p1_depth = sum(1 for c in team_hero_counts.get(t1, {}).values() if c >= 2)
        p2_depth = sum(1 for c in team_hero_counts.get(t2, {}).values() if c >= 2)
        diff_pool_deep = ((p1_depth - p2_depth) / 20.0) if bseq in (5, 6) else 0.0

        feat_rows.append(
            {
                "battle_id": bid,
                "camp1_win": int(row.camp1_win),
                "diff_team": diff_team,
                "diff_roster": diff_roster,
                "diff_hero": diff_hero,
                "diff_mastery": diff_mastery,
                "diff_syn": diff_syn,
                "diff_pool_deep": diff_pool_deep,
            }
        )

        # Update accumulators AFTER computing features (strictly causal)
        for side_pl, tid in ((c1_pl, t1), (c2_pl, t2)):
            th = team_hero_counts.setdefault(tid, {})
            for x in side_pl:
                pk = x["player_key"]
                h = x["hero"]
                w = x["win"]
                player_score_sum[pk] = player_score_sum.get(pk, 0.0) + x["score"]
                player_games_cnt[pk] = player_games_cnt.get(pk, 0) + 1
                hero_win_sum[h] = hero_win_sum.get(h, 0.0) + w
                hero_games_cnt[h] = hero_games_cnt.get(h, 0) + 1
                ph_win_sum[(pk, h)] = ph_win_sum.get((pk, h), 0.0) + w
                ph_games_cnt[(pk, h)] = ph_games_cnt.get((pk, h), 0) + 1
                th[h] = th.get(h, 0) + 1
            heroes = sorted({x["hero"] for x in side_pl})
            side_win = side_pl[0]["win"] if side_pl else 0
            for i in range(len(heroes)):
                for j in range(i + 1, len(heroes)):
                    k = (heroes[i], heroes[j])
                    pair_win_sum[k] = pair_win_sum.get(k, 0.0) + side_win
                    pair_games_cnt[k] = pair_games_cnt.get(k, 0) + 1

    df_feat = pd.DataFrame(feat_rows)
    feature_cols = ["diff_team", "diff_roster", "diff_hero", "diff_mastery", "diff_syn", "diff_pool_deep"]
    X_all = df_feat[feature_cols].to_numpy(dtype=float)
    y_all = df_feat["camp1_win"].to_numpy(dtype=int)

    # Expanding-window rolling-origin evaluation (start after 250 warmup battles, step 50)
    warmup = min(250, max(60, len(df_feat) // 4))
    step = 50
    oof_preds: list[float] = []
    oof_truth: list[int] = []
    for start in range(warmup, len(df_feat), step):
        end = min(start + step, len(df_feat))
        X_tr, y_tr = X_all[:start], y_all[:start]
        X_te, y_te = X_all[start:end], y_all[start:end]
        if len(np.unique(y_tr)) < 2:
            continue
        clf = LogisticRegression(C=0.08, max_iter=500)
        clf.fit(X_tr, y_tr)
        p = clf.predict_proba(X_te)[:, 1]
        oof_preds.extend(p.tolist())
        oof_truth.extend(y_te.tolist())

    oof_p_arr = np.array(oof_preds, dtype=float)
    oof_y_arr = np.array(oof_truth, dtype=int)
    oof_auc = float(roc_auc_score(oof_y_arr, oof_p_arr)) if len(np.unique(oof_y_arr)) == 2 else 0.5
    oof_brier = float(brier_score_loss(oof_y_arr, oof_p_arr)) if len(oof_y_arr) > 0 else 0.25
    oof_logloss = float(log_loss(oof_y_arr, np.clip(oof_p_arr, 1e-6, 1 - 1e-6))) if len(oof_y_arr) > 0 else 0.693

    # Calibration bins (5 quantile-ish probability buckets)
    bins = [(0.0, 0.35, "<35%"), (0.35, 0.45, "35-45%"), (0.45, 0.55, "45-55%"), (0.55, 0.65, "55-65%"), (0.65, 1.01, ">65%")]
    cal_bins = []
    for lo, hi, lbl in bins:
        mask = (oof_p_arr >= lo) & (oof_p_arr < hi)
        if mask.sum() > 0:
            cal_bins.append(
                {
                    "bucket": lbl,
                    "n": int(mask.sum()),
                    "pred_avg": round(float(oof_p_arr[mask].mean()) * 100, 1),
                    "actual_wr": round(float(oof_y_arr[mask].mean()) * 100, 1),
                }
            )

    # Fit final regularized logistic model on post-warmup data for clean simulation weights
    final_clf = LogisticRegression(C=0.08, max_iter=500)
    final_clf.fit(X_all[warmup:], y_all[warmup:])
    coef = final_clf.coef_[0]
    model_weights = {
        "intercept_blue": round(float(final_clf.intercept_[0]), 4),
        "w_team": round(float(max(coef[0], 0.0005)), 6),
        "w_roster": round(float(max(coef[1], 0.02)), 4),
        "w_hero": round(float(max(coef[2], 0.15)), 4),
        "w_mastery": round(float(max(coef[3], 0.10)), 4),
        "w_synergy": round(float(max(coef[4], 0.10)), 4),
        "w_pool_deep": round(float(max(coef[5], 0.05)), 4),
    }

    # --- Build Team Tempo, Objective & Roster Profiles ---
    max_dt = b["start_dt"].max()
    b["days_ago"] = (max_dt - b["start_dt"]).dt.total_seconds() / 86400.0
    b["w_tempo"] = np.exp(-b["days_ago"] / 75.0)

    # Map player_ratings to 0..100 display scale (consistent with v0.1/v0.2)
    pr_df = player_ratings.copy()
    pr_lookup: dict[tuple[str, str], dict[str, Any]] = {}
    for r in pr_df.itertuples(index=False):
        pr_lookup[(str(r.player_key), str(r.position))] = {
            "rating": float(r.rating),
            "process_z": float(r.process_score_raw),
            "games": int(r.n_games),
        }

    # Latest 5-man starting roster per team (most frequent player per position in last 15 games of that team)
    df_p_sorted = df_players.copy()
    df_p_sorted["start_dt"] = pd.to_datetime(df_p_sorted["start_time"], errors="coerce")
    df_p_sorted = df_p_sorted.sort_values("start_dt")

    tr_map = {str(r.team_name): r for r in team_ratings.itertuples(index=False)}
    teams_out: list[dict[str, Any]] = []

    # Collect per-team battle records from both camp1 and camp2 perspectives
    team_ids = sorted(set(b["camp1_team_id"].astype(str)).union(set(b["camp2_team_id"].astype(str))))
    for tid in team_ids:
        sub1 = b[b["camp1_team_id"].astype(str) == tid]
        sub2 = b[b["camp2_team_id"].astype(str) == tid]
        n_games = len(sub1) + len(sub2)
        if n_games < 10:
            continue
        tname = str(sub1["camp1_team_name"].iloc[-1]) if len(sub1) else str(sub2["camp2_team_name"].iloc[-1])
        t_rating = float(tr_map[tname].rating_100) if tname in tr_map else 50.0
        t_theta = float(tr_map[tname].theta_gdpm) if tname in tr_map else 0.0

        # Weighted tempo & objective stats
        w_list, dur_list, kpm_list, td_list, storm_list = [], [], [], [], []
        ed_own, ed_tot, ld_own, ld_tot = 0.0, 0.0, 0.0, 0.0
        wins = 0
        for sub, is_c1 in ((sub1, True), (sub2, False)):
            for r in sub.itertuples(index=False):
                w = float(r.w_tempo)
                w_list.append(w)
                dur_list.append(float(r.dur_sec) / 60.0 if pd.notna(r.dur_sec) else 16.0)
                kpm_list.append(float(r.total_kills_per_min) if pd.notna(r.total_kills_per_min) else 1.2)
                c1_tw = int(getattr(r, "camp1_push_tower", 0) or 0)
                c2_tw = int(getattr(r, "camp2_push_tower", 0) or 0)
                td_list.append((c1_tw - c2_tw) if is_c1 else (c2_tw - c1_tw))
                c1_st = int(getattr(r, "camp1_storm_dragon", 0) or 0)
                c2_st = int(getattr(r, "camp2_storm_dragon", 0) or 0)
                storm_list.append(1.0 if (c1_st + c2_st) > 0 else 0.0)

                c1_ed = int(getattr(r, "camp1_tyrant", 0) or 0) + int(getattr(r, "camp1_prophet_dragon", 0) or 0)
                c2_ed = int(getattr(r, "camp2_tyrant", 0) or 0) + int(getattr(r, "camp2_prophet_dragon", 0) or 0)
                c1_ld = int(getattr(r, "camp1_dark_tyrant", 0) or 0) + int(getattr(r, "camp1_shadow_dragon", 0) or 0)
                c2_ld = int(getattr(r, "camp2_dark_tyrant", 0) or 0) + int(getattr(r, "camp2_shadow_dragon", 0) or 0)
                ed_own += w * (c1_ed if is_c1 else c2_ed)
                ed_tot += w * (c1_ed + c2_ed)
                ld_own += w * (c1_ld if is_c1 else c2_ld)
                ld_tot += w * (c1_ld + c2_ld)
                if (is_c1 and int(r.camp1_win) == 1) or ((not is_c1) and int(r.camp1_win) == 0):
                    wins += 1

        w_arr = np.array(w_list, dtype=float)
        w_sum = float(w_arr.sum()) or 1.0
        avg_dur = float(np.sum(w_arr * np.array(dur_list)) / w_sum)
        avg_kpm = float(np.sum(w_arr * np.array(kpm_list)) / w_sum)
        avg_td = float(np.sum(w_arr * np.array(td_list)) / w_sum)
        storm_rate = float(np.sum(w_arr * np.array(storm_list)) / w_sum)
        early_ctrl = float(ed_own / ed_tot) if ed_tot > 0 else 0.5
        late_ctrl = float(ld_own / ld_tot) if ld_tot > 0 else 0.5

        # Latest active 5-man lineup (last 20 battles of this team)
        tp = df_p_sorted[df_p_sorted["team_id"].astype(str) == tid]
        recent_bids = tp["battle_id"].drop_duplicates().tail(20).tolist()
        tp_rec = tp[tp["battle_id"].isin(recent_bids)]
        lineup: dict[str, str] = {}
        lineup_ratings: list[float] = []
        for pos in POSITIONS:
            pos_sub = tp_rec[tp_rec["position_desc"] == pos]
            if len(pos_sub) == 0:
                pos_sub = tp[tp["position_desc"] == pos]
            if len(pos_sub) > 0:
                top_pk = str(pos_sub["player_key"].value_counts().index[0])
                lineup[pos] = top_pk
                pr_info = pr_lookup.get((top_pk, pos))
                if pr_info:
                    lineup_ratings.append(pr_info["rating"])
            else:
                lineup[pos] = ""

        roster_avg = float(np.mean(lineup_ratings)) if lineup_ratings else 50.0
        pool_depth = sum(1 for c in team_hero_counts.get(tid, {}).values() if c >= 2)

        teams_out.append(
            {
                "team_id": tid,
                "team_name": tname,
                "team_rating": round(t_rating, 1),
                "theta_team": round(t_theta, 2),
                "roster_avg_rating": round(roster_avg, 1),
                "team_chemistry": round(t_rating - roster_avg, 1),
                "games": n_games,
                "win_rate": round(wins / n_games * 100, 1),
                "avg_dur_min": round(avg_dur, 1),
                "avg_kpm": round(avg_kpm, 2),
                "tower_diff": round(avg_td, 2),
                "early_dragon_ctrl": round(early_ctrl * 100, 1),
                "late_dragon_ctrl": round(late_ctrl * 100, 1),
                "storm_dragon_rate": round(storm_rate * 100, 1),
                "hero_pool_depth": int(pool_depth),
                "tempo_tag": _compute_tempo_tag(avg_dur, early_ctrl, storm_rate, avg_kpm),
                "latest_lineup": lineup,
            }
        )

    teams_out.sort(key=lambda x: x["team_rating"], reverse=True)

    # --- Build FM Player Pool (for Custom 5-Man Dream Team Sandbox) ---
    sp_lookup = {f"{s['player_key']}||{s['position']}": s for s in style_points}

    # Global hero win rates for EB player-hero mastery
    hero_stats_all = (
        df_players.groupby("hero_name")
        .agg(games=("battle_id", "count"), wins=("is_win", "sum"), primary_pos=("position_desc", lambda s: s.value_counts().index[0]))
        .reset_index()
    )
    hero_wr_map = {
        str(r.hero_name): float((r.wins + 6.0) / (r.games + 12.0)) for r in hero_stats_all.itertuples(index=False)
    }

    # Latest version hero strength from S1
    hv = hero_version_strength.copy()
    if len(hv) > 0 and "version_order" in hv.columns:
        hv_latest = hv.sort_values("version_order").groupby("hero_name", as_index=False).last()
        hero_eta_map = {str(r.hero_name): float(r.eta_logit) for r in hv_latest.itertuples(index=False)}
    else:
        hero_eta_map = {}

    hero_catalog: list[dict[str, Any]] = []
    for r in hero_stats_all.sort_values("games", ascending=False).itertuples(index=False):
        if int(r.games) < 5:
            continue
        hname = str(r.hero_name)
        eta = hero_eta_map.get(hname, 0.0)
        hero_catalog.append(
            {
                "hero": hname,
                "pos": str(r.primary_pos),
                "games": int(r.games),
                "wr": round(float(r.wins) / int(r.games) * 100, 1),
                "strength": round(eta, 3),
                "wr_shrunk": round(hero_wr_map[hname] - 0.5, 4),
            }
        )

    # Player-hero mastery table
    ph_agg = (
        df_players.groupby(["player_key", "position_desc", "hero_name"])
        .agg(games=("battle_id", "count"), wins=("is_win", "sum"))
        .reset_index()
    )
    ph_map: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for r in ph_agg.sort_values(["games", "wins"], ascending=[False, False]).itertuples(index=False):
        h = str(r.hero_name)
        h_base = hero_wr_map.get(h, 0.5)
        n = int(r.games)
        w = int(r.wins)
        mastery = ((w + 5.0 * h_base) / (n + 5.0)) - h_base
        ph_map.setdefault((str(r.player_key), str(r.position_desc)), []).append(
            {
                "hero": h,
                "games": n,
                "wr": round(w / n * 100, 1),
                "mastery": round(float(mastery), 4),
            }
        )

    # Descriptive gold_share & aggression per player (used ONLY for FM roster budget balance check)
    p_desc = (
        df_players.groupby(["player_key", "position_desc"])
        .agg(
            gold_share=("gold_share", "mean"),
            hurt_pm=("hurt_to_hero_per_min", "mean"),
            part=("participation_rate", "mean"),
            dpm=("death_per_min", "mean"),
            dur_min=("dur_sec", lambda s: float(s.mean()) / 60.0),
        )
        .reset_index()
    )
    p_desc_map = {(str(r.player_key), str(r.position_desc)): r for r in p_desc.itertuples(index=False)}

    fm_players: list[dict[str, Any]] = []
    for r in pr_df.itertuples(index=False):
        if int(r.n_games) < min_player_games:
            continue
        pk = str(r.player_key)
        pos = str(r.position)
        d_row = p_desc_map.get((pk, pos))
        sp = sp_lookup.get(f"{pk}||{pos}", {})
        heroes = ph_map.get((pk, pos), [])
        pool_cnt = sum(1 for h in heroes if h["games"] >= 2)
        fm_players.append(
            {
                "player_key": pk,
                "position": pos,
                "latest_team": str(r.latest_team),
                "rating": round(float(r.rating), 1),
                "process_z": round(float(r.process_score_raw), 3),
                "games": int(r.n_games),
                "cluster_name": str(sp.get("cluster_name", "均衡型")),
                "gold_share": round(float(d_row.gold_share) if d_row and pd.notna(d_row.gold_share) else 0.20, 4),
                "participation": round(float(d_row.part) if d_row and pd.notna(d_row.part) else 0.65, 3),
                "avg_dur_min": round(float(d_row.dur_min) if d_row and pd.notna(d_row.dur_min) else 16.0, 1),
                "hero_pool": int(pool_cnt),
                "top_heroes": heroes[:8],
            }
        )

    fm_players.sort(key=lambda x: x["rating"], reverse=True)

    # Compact synergy lookup dict ("heroA||heroB" -> excess_wr)
    syn_pairs: dict[str, float] = {}
    for s in hero_synergies:
        a, c = sorted([str(s["hero1"]), str(s["hero2"])])
        syn_pairs[f"{a}||{c}"] = round(float(s["excess_wr"]), 4)

    # Landmark 2026 BO7 / Finals series presets for 1-click simulation & verification
    landmark_series: list[dict[str, Any]] = []
    if len(df_matches) > 0:
        b_match = (
            b.groupby("match_id")
            .agg(
                league_name=("league_name", "first"),
                stage_desc=("stage_desc", "first"),
                start_dt=("start_dt", "max"),
                n_battles=("battle_id", "count"),
                t1_id=("camp1_team_id", "first"),
                t1_name=("camp1_team_name", "first"),
                t2_id=("camp2_team_id", "first"),
                t2_name=("camp2_team_name", "first"),
            )
            .reset_index()
        )
        # Compute actual series wins for t1 vs t2
        valid_tids = {t["team_id"] for t in teams_out}
        high_stakes = b_match[
            (b_match["n_battles"] >= 5)
            & (b_match["t1_id"].astype(str).isin(valid_tids))
            & (b_match["t2_id"].astype(str).isin(valid_tids))
        ].sort_values(["n_battles", "start_dt"], ascending=[False, False])

        seen_pairs: set[tuple[str, str]] = set()
        for r in high_stakes.itertuples(index=False):
            sub_b = b[b["match_id"] == r.match_id]
            t1_w = int(((sub_b["camp1_team_id"] == r.t1_id) & (sub_b["camp1_win"] == 1)).sum() + ((sub_b["camp2_team_id"] == r.t1_id) & (sub_b["camp1_win"] == 0)).sum())
            t2_w = int(len(sub_b) - t1_w)
            pair_key = tuple(sorted([str(r.t1_id), str(r.t2_id)]))
            if pair_key in seen_pairs and len(landmark_series) >= 4:
                continue
            seen_pairs.add(pair_key)
            landmark_series.append(
                {
                    "match_id": str(r.match_id),
                    "label": f"{r.league_name}·{r.stage_desc or '淘汰赛'}：{r.t1_name} vs {r.t2_name}",
                    "blue_team_id": str(r.t1_id),
                    "red_team_id": str(r.t2_id),
                    "actual_score": f"{t1_w}:{t2_w}",
                    "bo": 7 if max(t1_w, t2_w) >= 4 else 5,
                }
            )
            if len(landmark_series) >= 8:
                break

    return MatchPredictorResult(
        oof_auc=round(oof_auc, 4),
        oof_brier=round(oof_brier, 4),
        oof_logloss=round(oof_logloss, 4),
        oof_n_eval=int(len(oof_y_arr)),
        calibration_bins=cal_bins,
        model_weights=model_weights,
        teams=teams_out,
        fm_players=fm_players,
        hero_catalog=hero_catalog,
        synergy_pairs=syn_pairs,
        landmark_series=landmark_series,
    )
