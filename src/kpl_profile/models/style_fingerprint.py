"""M5: Per-position style clustering, 2D PCA map, kNN style peers, and Carry vs System quadrant."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.metrics import adjusted_rand_score, silhouette_score
from sklearn.preprocessing import StandardScaler

from .player_process import ALLOWED_PROCESS_METRICS, POSITIONS

STYLE_RESID_COLS = [f"z_{m}" for m in ALLOWED_PROCESS_METRICS]

# Position-specific human-readable style cluster naming heuristics based on dominant feature
def _name_cluster(pos: str, center: dict[str, float], rank_idx: int) -> tuple[str, str]:
    hurt = center.get("z_hurt_to_hero_per_min", 0.0)
    gold = center.get("z_gold_per_min", 0.0)
    part = center.get("z_participation_rate", 0.0)
    asst = center.get("z_assist_per_min", 0.0)
    death = center.get("z_death_per_min", 0.0)
    fp = center.get("first_pick_z", 0.0)

    if pos == "打野":
        if gold >= 0.35 or hurt >= 0.35:
            return "野核刷钱流", "高经济/高输出，偏向吃资源接管比赛"
        if part >= 0.25 or asst >= 0.25:
            return "节奏带动流", "高参团/高助攻，主打前期联动与控图"
        if death <= -0.25:
            return "稳健控野流", "阵亡极低，容错率高、失误少"
        return ["均衡节奏流", "蓝领工具流", "侵略压制流"][rank_idx % 3], "各项指标贴近同位置中枢，打法全面"
    if pos == "对抗路":
        if hurt >= 0.30 or gold >= 0.30:
            return "战边输出核", "偏重对线发育与团战切C输出"
        if part >= 0.25 or asst >= 0.25:
            return "支援开团边", "频繁参团支援，团队配合紧密"
        if death <= -0.25:
            return "稳健抗压边", "低阵亡稳线，不易被抓突破口"
        return ["全能战坦边", "抗压蓝领边", "侵略对线边"][rank_idx % 3], "战坦切换自如，打法均衡"
    if pos == "中路":
        if hurt >= 0.30 or gold >= 0.30:
            return "法核大C流", "高输出/高发育，团队中后期核心炮台"
        if part >= 0.25 or asst >= 0.25:
            return "工具支援流", "高参团高助攻，主打游走帮边路"
        if death <= -0.25:
            return "稳健控线流", "极难击杀，站位谨慎保发育"
        return ["节奏法刺流", "均衡中单流", "功能控制流"][rank_idx % 3], "输出与支援平衡，适配多体系"
    if pos == "发育路":
        if hurt >= 0.30 and gold >= 0.25:
            return "大核发育流", "高经济高火力，中后期绝对输出核心"
        if death <= -0.30:
            return "极稳防切流", "生存能力拉满，团战几乎不掉点"
        if part >= 0.25 or asst >= 0.25:
            return "参团功能射", "早参团高助攻，偏团队节奏型射手"
        return ["稳健推进流", "侵略对线流", "均衡射手流"][rank_idx % 3], "对线与团战输出均衡"
    # 游走
    if asst >= 0.30 or part >= 0.30:
        return "节奏发动机", "超高参团与助攻，全场带节奏"
    if death <= -0.30:
        return "极稳保排流", "低阵亡稳健保护，几乎不送节奏"
    if hurt >= 0.30 or fp >= 0.35:
        return "侵略开团辅", "高先手与换血能力，主打压制开团"
    return ["全能游走流", "硬辅先手流", "软辅保核流"][rank_idx % 3], "开团与保护兼顾，适配多种阵容"


@dataclass
class StyleResult:
    style_points: list[dict[str, Any]]
    cluster_summaries: dict[str, list[dict[str, Any]]]
    peers_map: dict[str, list[dict[str, Any]]]
    ari_by_position: dict[str, float]
    mean_ari: float
    quadrant_players: list[dict[str, Any]]


def fit_style_fingerprints(
    df_game_scores: pd.DataFrame,
    df_player_ratings: pd.DataFrame,
    df_team_ratings: pd.DataFrame,
    min_games: int = 10,
) -> StyleResult:
    """Fit per-position style clusters, 2D PCA map, kNN peers, and Carry vs System quadrant."""
    p = df_game_scores.copy()
    team_score_map = dict(zip(df_team_ratings["team_name"].astype(str), df_team_ratings["rating_100"].astype(float)))
    rating_lookup = {
        (str(r.player_key), str(r.position)): r
        for r in df_player_ratings.itertuples(index=False)
    }

    # Aggregate style features per (player_key, position_desc)
    agg_rows = []
    for (pkey, pos), grp in p.groupby(["player_key", "position_desc"]):
        if str(pos) not in POSITIONS or len(grp) < min_games:
            continue
        valid_po = grp[grp["pick_order"] >= 0]["pick_order"]
        fp_rate = float((valid_po <= 1).mean()) if len(valid_po) > 0 else 0.4
        # Hero pool entropy (normalized)
        hc = grp["hero_name"].value_counts(normalize=True).to_numpy()
        entropy = float(-np.sum(hc * np.log(hc + 1e-12)))
        rec: dict[str, Any] = {
            "player_key": str(pkey),
            "position": str(pos),
            "latest_team": str(grp.sort_values("dt").iloc[-1]["team_name"]),
            "n_games": len(grp),
            "first_pick_rate": fp_rate,
            "hero_entropy": entropy,
        }
        for col in STYLE_RESID_COLS:
            rec[col] = float(grp[col].mean())
        agg_rows.append(rec)

    df_style = pd.DataFrame(agg_rows)
    feat_cols = STYLE_RESID_COLS + ["first_pick_rate", "hero_entropy"]

    style_points: list[dict[str, Any]] = []
    cluster_summaries: dict[str, list[dict[str, Any]]] = {}
    peers_map: dict[str, list[dict[str, Any]]] = {}
    ari_by_pos: dict[str, float] = {}

    for pos in POSITIONS:
        sub = df_style[df_style["position"] == pos].reset_index(drop=True)
        if len(sub) < 6:
            ari_by_pos[pos] = 1.0
            continue

        scaler = StandardScaler()
        X = scaler.fit_transform(sub[feat_cols].to_numpy(dtype=float))

        # Choose k in {2, 3} with best stability + silhouette
        best_k = 3 if len(sub) >= 12 else 2
        best_score = -1.0
        best_ari = 0.0
        for k_cand in ([2, 3] if len(sub) >= 12 else [2]):
            labels_runs = [
                KMeans(n_clusters=k_cand, n_init=20, random_state=seed).fit_predict(X)
                for seed in (11, 22, 33, 44, 55)
            ]
            aris = [
                adjusted_rand_score(labels_runs[i], labels_runs[j])
                for i in range(len(labels_runs))
                for j in range(i + 1, len(labels_runs))
            ]
            m_ari = float(np.mean(aris))
            sil = float(silhouette_score(X, labels_runs[0]))
            combined = 0.7 * m_ari + 0.3 * sil
            if combined > best_score:
                best_score = combined
                best_k = k_cand
                best_ari = m_ari

        ari_by_pos[pos] = round(best_ari, 3)
        km = KMeans(n_clusters=best_k, n_init=30, random_state=42)
        labels = km.fit_predict(X)
        sub["cluster_id"] = labels

        # PCA 2D projection
        pca = PCA(n_components=2, random_state=42)
        coords = pca.fit_transform(X)
        sub["pc1"] = coords[:, 0]
        sub["pc2"] = coords[:, 1]

        # Name clusters uniquely
        used_names: set[str] = set()
        c_name_map: dict[int, tuple[str, str]] = {}
        c_list = []
        for cid in range(best_k):
            cmask = labels == cid
            center_vec = X[cmask].mean(axis=0)
            c_dict = {feat_cols[i]: float(center_vec[i]) for i in range(len(feat_cols))}
            c_dict["first_pick_z"] = c_dict["first_pick_rate"]
            cname, cdesc = _name_cluster(pos, c_dict, cid)
            if cname in used_names:
                cname = f"{cname}·{cid + 1}"
            used_names.add(cname)
            c_name_map[cid] = (cname, cdesc)

            # Top distinguishing traits in plain Chinese
            trait_labels = {
                "z_participation_rate": "参团率",
                "z_hurt_to_hero_per_min": "对英雄伤害",
                "z_gold_per_min": "发育刷钱",
                "z_death_per_min": "阵亡频率",
                "z_assist_per_min": "团队助攻",
                "first_pick_rate": "BP抢手度",
                "hero_entropy": "英雄池广度",
            }
            sorted_traits = sorted(trait_labels.items(), key=lambda kv: abs(c_dict[kv[0]]), reverse=True)[:3]
            traits_str = [f"{lbl}{'偏高' if c_dict[col] > 0 else '偏低'}" for col, lbl in sorted_traits]
            c_list.append(
                {
                    "cluster_id": int(cid),
                    "name": cname,
                    "desc": cdesc,
                    "count": int(cmask.sum()),
                    "top_traits": traits_str,
                }
            )
        cluster_summaries[pos] = c_list

        # kNN similarity within position
        for i in range(len(sub)):
            dists = np.linalg.norm(X - X[i], axis=1)
            order = np.argsort(dists)
            peers = []
            for j in order:
                if j == i:
                    continue
                sim = float(np.exp(-dists[j] / 3.0) * 100.0)
                peer_row = sub.iloc[j]
                p_rat = rating_lookup.get((peer_row["player_key"], pos))
                peers.append(
                    {
                        "player_key": str(peer_row["player_key"]),
                        "latest_team": str(peer_row["latest_team"]),
                        "similarity": round(min(99.0, max(35.0, sim)), 1),
                        "rating": round(float(p_rat.rating), 1) if p_rat else 70.0,
                        "cluster_name": c_name_map[int(peer_row["cluster_id"])][0],
                    }
                )
                if len(peers) >= 3:
                    break
            key = f"{sub.iloc[i]['player_key']}||{pos}"
            peers_map[key] = peers

            # Check if this player transferred in 2026 -> compute pre/post PCA coords for trajectory arrow
            pkey = str(sub.iloc[i]["player_key"])
            p_sub_games = p[(p["player_key"] == pkey) & (p["position_desc"] == pos)].sort_values("dt")
            teams_seq = list(dict.fromkeys(p_sub_games["team_name"].astype(str).tolist()))
            traj = None
            if len(teams_seq) >= 2:
                t_old, t_new = teams_seq[0], teams_seq[-1]
                g_old = p_sub_games[p_sub_games["team_name"] == t_old]
                g_new = p_sub_games[p_sub_games["team_name"] == t_new]
                if len(g_old) >= 6 and len(g_new) >= 6:
                    def _vec(g_df: pd.DataFrame) -> np.ndarray:
                        vpo = g_df[g_df["pick_order"] >= 0]["pick_order"]
                        fpr = float((vpo <= 1).mean()) if len(vpo) > 0 else 0.4
                        hc_ = g_df["hero_name"].value_counts(normalize=True).to_numpy()
                        ent = float(-np.sum(hc_ * np.log(hc_ + 1e-12)))
                        arr = [float(g_df[c].mean()) for c in STYLE_RESID_COLS] + [fpr, ent]
                        return pca.transform(scaler.transform([arr]))[0]
                    c_old = _vec(g_old)
                    c_new = _vec(g_new)
                    traj = {
                        "from_team": t_old,
                        "to_team": t_new,
                        "x0": round(float(c_old[0]), 3),
                        "y0": round(float(c_old[1]), 3),
                        "x1": round(float(c_new[0]), 3),
                        "y1": round(float(c_new[1]), 3),
                    }

            p_rat = rating_lookup.get((pkey, pos))
            style_points.append(
                {
                    "player_key": pkey,
                    "position": pos,
                    "latest_team": str(sub.iloc[i]["latest_team"]),
                    "n_games": int(sub.iloc[i]["n_games"]),
                    "rating": round(float(p_rat.rating), 1) if p_rat else 70.0,
                    "cluster_id": int(sub.iloc[i]["cluster_id"]),
                    "cluster_name": c_name_map[int(sub.iloc[i]["cluster_id"])][0],
                    "cluster_desc": c_name_map[int(sub.iloc[i]["cluster_id"])][1],
                    "x": round(float(sub.iloc[i]["pc1"]), 3),
                    "y": round(float(sub.iloc[i]["pc2"]), 3),
                    "trajectory": traj,
                }
            )

    # Carry vs System Quadrant (孤胆院长 vs 体系红利)
    quad_rows = []
    for row in df_player_ratings.itertuples(index=False):
        if row.insufficient_sample:
            continue
        t_score = team_score_map.get(str(row.latest_team), 50.0)
        # Normalize team_score to same center (~70, std~10) so carry_gap is apples-to-apples
        t_vals = list(team_score_map.values())
        t_norm = 70.0 + 10.0 * (t_score - float(np.mean(t_vals))) / (float(np.std(t_vals)) + 1e-6)
        gap = float(row.rating) - t_norm
        if row.rating >= 70.0 and t_norm < 70.0:
            q_label = "孤胆院长"
        elif row.rating >= 70.0 and t_norm >= 70.0:
            q_label = "豪门真核"
        elif row.rating < 70.0 and t_norm >= 70.0:
            q_label = "体系受益"
        else:
            q_label = "低谷承压"

        quad_rows.append(
            {
                "player_key": str(row.player_key),
                "position": str(row.position),
                "latest_team": str(row.latest_team),
                "n_games": int(row.n_games),
                "player_rating": round(float(row.rating), 1),
                "team_rating": round(float(t_norm), 1),
                "carry_gap": round(gap, 1),
                "win_rate": round(float(row.win_rate), 3),
                "quadrant": q_label,
            }
        )
    quad_rows.sort(key=lambda x: x["carry_gap"], reverse=True)

    mean_ari = float(np.mean(list(ari_by_pos.values()))) if ari_by_pos else 1.0
    return StyleResult(
        style_points=style_points,
        cluster_summaries=cluster_summaries,
        peers_map=peers_map,
        ari_by_position=ari_by_pos,
        mean_ari=round(mean_ari, 3),
        quadrant_players=quad_rows,
    )
