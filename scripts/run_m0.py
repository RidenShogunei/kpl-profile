"""M0 Health Check & Statistical Power Diagnostic Runner."""

from __future__ import annotations

import itertools
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from kpl_profile.collect.client import KPLClient
from kpl_profile.collect.crawl import crawl_league
from kpl_profile.collect.raw_store import RawStore


def recursive_key_scan(obj: Any, prefix: str = "", found: set[str] | None = None) -> set[str]:
    if found is None:
        found = set()
    pattern = re.compile(r"(ver|patch|season|stage)", re.IGNORECASE)
    if isinstance(obj, dict):
        for k, v in obj.items():
            full = f"{prefix}.{k}" if prefix else str(k)
            if pattern.search(str(k)):
                found.add(full)
            recursive_key_scan(v, full, found)
    elif isinstance(obj, list) and obj:
        recursive_key_scan(obj[0], f"{prefix}[]", found)
    return found


def load_league_battles(store: RawStore, league_id: str) -> list[dict[str, Any]]:
    bdir = store.root_dir / str(league_id) / "battles"
    if not bdir.exists():
        return []
    battles = []
    for p in sorted(bdir.glob("*.json")):
        payload = json.loads(p.read_text(encoding="utf-8"))
        data = payload.get("data") or payload.get("results") or payload
        if isinstance(data, dict) and data.get("battle_id"):
            battles.append(data)
    return battles


def main() -> None:
    raw_dir = ROOT / "data" / "raw"
    store = RawStore(raw_dir)
    client = KPLClient(min_interval_sec=0.30)

    print("=== [1/3] Fetching leagues/open ===", flush=True)
    st, raw, leagues_payload = client.fetch_leagues()
    store.save_leagues(st, raw)
    leagues = leagues_payload.get("results", [])
    print(f"Leagues saved: {len(leagues)}", flush=True)

    print("\n=== [2/3] Crawling 20260004 (full) & 20260001 (roster sample) ===", flush=True)
    s_20260004 = crawl_league(client, store, "20260004", verbose=True)
    print(f"20260004 done: {s_20260004}", flush=True)

    # Sample 1 battle per match across first 45 matches of 20260001 (Spring) to cover all 18 teams
    s_20260001 = crawl_league(
        client,
        store,
        "20260001",
        max_battles_per_match=1,
        max_total_battles=45,
        verbose=True,
    )
    print(f"20260001 sample done: {s_20260001}", flush=True)

    print("\n=== [3/3] Running M0 Diagnostics ===", flush=True)
    battles_04 = load_league_battles(store, "20260004")
    battles_01 = load_league_battles(store, "20260001")
    matches_04 = store.load_json(store.matches_path("20260004")).get("results", [])

    # Build match_id -> stage map for 20260004
    battle_to_match = {}
    for m in matches_04:
        for b in m.get("match_battle_video_list") or []:
            battle_to_match[str(b.get("battle_id"))] = m

    # --- A. Field Health Check ---
    player_rows = []
    battle_rows = []
    bp_pick_total = 0
    bp_pick_pos_filled = 0
    bp_pos_values = Counter()

    inv_10_players = 0
    inv_5_picks_each = 0
    inv_kills_match = 0
    inv_gold_close = 0
    inv_win_camp = 0

    version_like_keys: set[str] = set()
    unverified_samples: dict[str, Any] = {}

    for b in battles_04:
        if not version_like_keys:
            version_like_keys = recursive_key_scan(b)

        bid = str(b.get("battle_id"))
        dur_ms = b.get("game_duration")
        dur_sec = dur_ms / 1000.0 if isinstance(dur_ms, (int, float)) else np.nan
        win_camp = b.get("win_camp")
        camp1 = b.get("camp1") or {}
        camp2 = b.get("camp2") or {}
        plist = b.get("battle_player_list") or []
        bplist = b.get("bp_list") or []

        if len(plist) == 10:
            inv_10_players += 1
        if win_camp in (1, 2):
            inv_win_camp += 1

        picks_c1 = [x for x in bplist if x.get("is_ban_or_pick") == 1 and x.get("camp") == 1]
        picks_c2 = [x for x in bplist if x.get("is_ban_or_pick") == 1 and x.get("camp") == 2]
        if len(picks_c1) == 5 and len(picks_c2) == 5:
            inv_5_picks_each += 1

        for x in bplist:
            if x.get("is_ban_or_pick") == 1:
                bp_pick_total += 1
                pos = x.get("position")
                if pos is not None and str(pos).strip() != "" and pos != 0:
                    bp_pick_pos_filled += 1
                bp_pos_values[str(pos)] += 1

        # Team accounting checks
        c1_players = [p for p in plist if p.get("camp") == 1]
        c2_players = [p for p in plist if p.get("camp") == 2]
        k1_ok = sum(p.get("kill_num", 0) or 0 for p in c1_players) == (camp1.get("kill_num", -1))
        k2_ok = sum(p.get("kill_num", 0) or 0 for p in c2_players) == (camp2.get("kill_num", -1))
        if k1_ok and k2_ok:
            inv_kills_match += 1

        g1_sum = sum(p.get("gold", 0) or 0 for p in c1_players)
        g2_sum = sum(p.get("gold", 0) or 0 for p in c2_players)
        g1_team = camp1.get("gold")
        g2_team = camp2.get("gold")
        if (
            isinstance(g1_team, (int, float))
            and isinstance(g2_team, (int, float))
            and abs(g1_sum - g1_team) <= 50
            and abs(g2_sum - g2_team) <= 50
        ):
            inv_gold_close += 1

        gdpm = np.nan
        if isinstance(g1_team, (int, float)) and isinstance(g2_team, (int, float)) and dur_sec and dur_sec > 0:
            gdpm = (g1_team - g2_team) / (dur_sec / 60.0)

        m_info = battle_to_match.get(bid, {})
        battle_rows.append(
            {
                "battle_id": bid,
                "start_time": m_info.get("start_time", ""),
                "stage_desc": m_info.get("match_stage_desc", ""),
                "dur_sec": dur_sec,
                "win_camp": win_camp,
                "camp1_win": 1 if win_camp == 1 else (0 if win_camp == 2 else np.nan),
                "gold_diff_per_min": gdpm,
                "camp1_team_id": str(camp1.get("team_id", "")),
                "camp1_team_name": camp1.get("team_name", ""),
                "camp2_team_id": str(camp2.get("team_id", "")),
                "camp2_team_name": camp2.get("team_name", ""),
            }
        )

        # Map (camp, hero_id) -> bp position
        bp_pos_map = {
            (x.get("camp"), x.get("hero_id")): x.get("position")
            for x in bplist
            if x.get("is_ban_or_pick") == 1
        }

        for p in plist:
            if not unverified_samples:
                for fld in ["SummonerAbilityInfo", "BriefHeroSkillList", "BriefEquipList", "symbol_ids"]:
                    unverified_samples[fld] = p.get(fld)
            team_gold = g1_sum if p.get("camp") == 1 else g2_sum
            player_rows.append(
                {
                    "battle_id": bid,
                    "camp": p.get("camp"),
                    "team_id": str(p.get("team_id", "")),
                    "team_name": p.get("team_name", ""),
                    "player_name": p.get("player_name"),
                    "actual_player_name": p.get("actual_player_name"),
                    "hero_id": p.get("hero_id"),
                    "hero_name": p.get("hero_name"),
                    "position": bp_pos_map.get((p.get("camp"), p.get("hero_id"))),
                    "kill_num": p.get("kill_num"),
                    "assist_num": p.get("assist_num"),
                    "death_num": p.get("death_num"),
                    "kda": p.get("kda"),
                    "gold": p.get("gold"),
                    "gold_share": (p.get("gold") / team_gold) if (p.get("gold") is not None and team_gold) else np.nan,
                    "gold_per_min": (p.get("gold") / (dur_sec / 60.0)) if (p.get("gold") is not None and dur_sec) else np.nan,
                    "hurt_total": p.get("hurt_total"),
                    "hurt_per_min": (p.get("hurt_total") / (dur_sec / 60.0)) if (p.get("hurt_total") is not None and dur_sec) else np.nan,
                    "hurt_total_rate": p.get("hurt_total_rate"),
                    "be_hurt_total_rate": p.get("be_hurt_total_rate"),
                    "participation_rate": p.get("participation_rate"),
                    "mvp_score": p.get("mvp_score"),
                }
            )

    df_b = pd.DataFrame(battle_rows)
    df_p = pd.DataFrame(player_rows)
    n_battles = len(df_b)

    # Fill rates
    check_fields = [
        "participation_rate",
        "hurt_total_rate",
        "be_hurt_total_rate",
        "mvp_score",
        "gold",
        "kda",
        "position",
    ]
    fill_rates = {f: float(df_p[f].notna().mean()) for f in check_fields}

    # player_name vs actual_player_name
    same_name_rate = float((df_p["player_name"].fillna("") == df_p["actual_player_name"].fillna("")).mean())
    diff_examples = (
        df_p[df_p["player_name"].fillna("") != df_p["actual_player_name"].fillna("")][
            ["team_name", "player_name", "actual_player_name"]
        ]
        .drop_duplicates()
        .head(10)
        .to_dict(orient="records")
    )

    # matches league_name check
    league_name_null_rate = float(np.mean([m.get("league_name") is None for m in matches_04]))

    # mvp_score & duration quantiles
    mvp_q = df_p["mvp_score"].dropna().quantile([0.0, 0.1, 0.5, 0.9, 1.0]).to_dict()
    dur_q = (df_b["dur_sec"].dropna() / 60.0).quantile([0.0, 0.1, 0.5, 0.9, 1.0]).to_dict()

    # --- B. Statistical Power Diagnostics ---
    # 1. Lineups per team in 20260004
    team_lineups: dict[str, list[tuple[str, ...]]] = defaultdict(list)
    for (bid, team_name), grp in df_p.groupby(["battle_id", "team_name"]):
        key_col = "actual_player_name" if grp["actual_player_name"].notna().all() else "player_name"
        lineup = tuple(sorted(grp[key_col].astype(str).tolist()))
        team_lineups[team_name].append(lineup)

    lineup_stats = []
    for tname, llist in sorted(team_lineups.items()):
        c = Counter(llist)
        top_cnt = c.most_common(1)[0][1]
        lineup_stats.append(
            {
                "team": tname,
                "battles": len(llist),
                "distinct_lineups": len(c),
                "top_lineup_share": top_cnt / len(llist),
            }
        )
    df_lineups = pd.DataFrame(lineup_stats)

    # 2. Per-player battle count distribution
    p_counts = df_p.groupby("actual_player_name")["battle_id"].nunique()
    p_count_q = p_counts.quantile([0.0, 0.1, 0.5, 0.9, 1.0]).to_dict()
    p_ge_10_rate = float((p_counts >= 10).mean())

    # 3. Hero pair frequency (same team)
    hero_pairs = Counter()
    for (bid, camp), grp in df_p.groupby(["battle_id", "camp"]):
        heroes = sorted(grp["hero_name"].dropna().astype(str).tolist())
        for h1, h2 in itertools.combinations(heroes, 2):
            hero_pairs[(h1, h2)] += 1
    pair_vals = list(hero_pairs.values())
    pairs_ge_15 = sum(1 for v in pair_vals if v >= 15)
    pairs_ge_10 = sum(1 for v in pair_vals if v >= 10)
    pairs_ge_5 = sum(1 for v in pair_vals if v >= 5)
    top_pairs = hero_pairs.most_common(10)

    # 4. gold_diff_per_min vs win
    gd_valid = df_b.dropna(subset=["gold_diff_per_min", "camp1_win"])
    gd_corr = float(gd_valid["gold_diff_per_min"].corr(gd_valid["camp1_win"]))
    gd_sign_acc = float(((gd_valid["gold_diff_per_min"] > 0) == (gd_valid["camp1_win"] == 1)).mean())

    # 5. Empirical zero-sum trap check
    zero_sum_results = {}
    for col in ["hurt_total_rate", "be_hurt_total_rate", "gold_share", "participation_rate", "gold_per_min", "hurt_per_min"]:
        sub = df_p[["battle_id", "camp", col]].dropna().copy()
        grp_sum = sub.groupby(["battle_id", "camp"])[col].transform("sum")
        grp_cnt = sub.groupby(["battle_id", "camp"])[col].transform("count")
        sub["loo_mean"] = (grp_sum - sub[col]) / (grp_cnt - 1)
        sub = sub[grp_cnt == 5]
        zero_sum_results[col] = float(sub[col].corr(sub["loo_mean"]))

    # 6. Cross-season transfers: 20260001 (Spring sample) -> 20260004 (Annual Finals)
    p_team_01: dict[str, Counter] = defaultdict(Counter)
    for b in battles_01:
        for p in b.get("battle_player_list") or []:
            pname = p.get("actual_player_name") or p.get("player_name")
            tname = p.get("team_name")
            if pname and tname:
                p_team_01[str(pname)][str(tname)] += 1

    p_team_04: dict[str, Counter] = defaultdict(Counter)
    for b in battles_04:
        for p in b.get("battle_player_list") or []:
            pname = p.get("actual_player_name") or p.get("player_name")
            tname = p.get("team_name")
            if pname and tname:
                p_team_04[str(pname)][str(tname)] += 1

    shared_players = sorted(set(p_team_01.keys()) & set(p_team_04.keys()))
    transfers = []
    for pname in shared_players:
        t01 = p_team_01[pname].most_common(1)[0][0]
        t04 = p_team_04[pname].most_common(1)[0][0]
        if t01 != t04:
            transfers.append((pname, t01, t04))

    # --- Generate Markdown Report ---
    report_lines = [
        "# M0 字段体检与统计效力诊断报告",
        "",
        f"- 体检主样本：`20260004`（2026年KPL年度总决赛），共 **{n_battles} 局** / **{len(df_p)} 条选手对局记录**",
        f"- 跨赛季转会对照样本：`20260001`（2026年KPL春季赛）抽样 **{len(battles_01)} 局**（覆盖 {len({t for c in p_team_01.values() for t in c})} 支队伍）",
        "",
        "## A. 字段体检与不变量",
        "",
        "### 1. 关键字段填充率（`20260004`）",
        "",
        "| 字段 | 填充率 |",
        "| --- | --- |",
    ]
    for k, v in fill_rates.items():
        report_lines.append(f"| `{k}` | {v*100:.2f}% |")

    report_lines += [
        "",
        f"- `bp_list.position`（pick 侧非空非零填充率）：**{bp_pick_pos_filled}/{bp_pick_total} ({bp_pick_pos_filled/max(bp_pick_total,1)*100:.2f}%)**；取值分布：`{dict(bp_pos_values)}`",
        f"- `matches/open` 中 `league_name` 为 null 比例：**{league_name_null_rate*100:.1f}%**（需从 `leagues/open` 按 `league_id` 关联）",
        f"- `battle/open` 递归扫描含 `ver/patch/season/stage` 的键：`{sorted(version_like_keys) if version_like_keys else '无'}`",
        "",
        "### 2. 口径不变量检查（`20260004`）",
        "",
        "| 不变量 | 通过局数 | 通过率 |",
        "| --- | --- | --- |",
        f"| 每局恰好 10 名选手 | {inv_10_players}/{n_battles} | {inv_10_players/n_battles*100:.2f}% |",
        f"| 蓝红双方各 5 pick | {inv_5_picks_each}/{n_battles} | {inv_5_picks_each/n_battles*100:.2f}% |",
        f"| `Σ(队伍 kills) == Σ(选手 kills)` | {inv_kills_match}/{n_battles} | {inv_kills_match/n_battles*100:.2f}% |",
        f"| `Σ(队伍 gold) ≈ Σ(选手 gold)`（±50） | {inv_gold_close}/{n_battles} | {inv_gold_close/n_battles*100:.2f}% |",
        f"| `win_camp ∈ {1,2}` | {inv_win_camp}/{n_battles} | {inv_win_camp/n_battles*100:.2f}% |",
        "",
        "### 3. 选手名稳定性与关键分布",
        "",
        f"- `player_name == actual_player_name` 一致率：**{same_name_rate*100:.2f}%**",
        f"- 不一致样本（前 10）：`{json.dumps(diff_examples, ensure_ascii=False)}`",
        f"- `mvp_score` 分位数（min / P10 / P50 / P90 / max）：`{mvp_q[0.0]:.2f} / {mvp_q[0.1]:.2f} / {mvp_q[0.5]:.2f} / {mvp_q[0.9]:.2f} / {mvp_q[1.0]:.2f}`",
        f"- 对局时长（分钟）分位数（min / P10 / P50 / P90 / max）：`{dur_q[0.0]:.2f} / {dur_q[0.1]:.2f} / {dur_q[0.5]:.2f} / {dur_q[0.9]:.2f} / {dur_q[1.0]:.2f}`",
        "",
        "### 4. 四个未核验字段结构样本",
        "",
        "```json",
        json.dumps(unverified_samples, ensure_ascii=False, indent=2),
        "```",
        "",
        "## B. 统计效力诊断",
        "",
        "### 1. 跨赛季转会（`20260001` 春季赛抽样 → `20260004` 年度总决赛）",
        "",
        f"- 两赛事共同出现选手数：**{len(shared_players)}**",
        f"- 发生跨队转会人次：**{len(transfers)}**（占共同选手 {len(transfers)/max(len(shared_players),1)*100:.1f}%）",
        "- 转会样本：" + (", ".join(f"{p}({a}→{b})" for p, a, b in transfers[:15]) if transfers else "无"),
        "",
        "### 2. 同队首发五人组变动率（`20260004`）",
        "",
        f"- 队伍数：**{len(df_lineups)}**",
        f"- 单队 distinct lineup 数：中位数 **{df_lineups['distinct_lineups'].median():.1f}**，均值 **{df_lineups['distinct_lineups'].mean():.2f}**，范围 **{df_lineups['distinct_lineups'].min()}–{df_lineups['distinct_lineups'].max()}**",
        f"- 主力五人组出场占比均值：**{df_lineups['top_lineup_share'].mean()*100:.1f}%**（完全固定 1 套首发队伍数：**{int((df_lineups['distinct_lineups']==1).sum())}/{len(df_lineups)}**）",
        "",
        "### 3. 每选手局数分布（`20260004`）",
        "",
        f"- 独立选手数：**{len(p_counts)}**；局数分位数（min / P10 / P50 / P90 / max）：`{int(p_count_q[0.0])} / {p_count_q[0.1]:.1f} / {p_count_q[0.5]:.1f} / {p_count_q[0.9]:.1f} / {int(p_count_q[1.0])}`",
        f"- `n ≥ 10` 选手占比：**{p_ge_10_rate*100:.1f}%**（{int((p_counts>=10).sum())}/{len(p_counts)}）",
        "",
        "### 4. 同队英雄对频次（`20260004`，共 244 局）",
        "",
        f"- 出现过的不同英雄对总数：**{len(hero_pairs)}**",
        f"- `n ≥ 15` 英雄对：**{pairs_ge_15}** 个；`n ≥ 10`：**{pairs_ge_10}** 个；`n ≥ 5`：**{pairs_ge_5}** 个",
        "- Top 10 英雄对：" + ", ".join(f"{h1}+{h2}({c})" for (h1, h2), c in top_pairs),
        "",
        "### 5. 连续结局 `gold_diff_per_min` 有效性",
        "",
        f"- 可用率：**{len(gd_valid)/n_battles*100:.2f}%**",
        f"- 与 `camp1_win` 相关系数 r = **{gd_corr:.4f}**；仅凭正负号判断胜负准确率 = **{gd_sign_acc*100:.2f}%**",
        "",
        "### 6. 实证零和陷阱（指标 vs 队友 LOO 均值相关系数）",
        "",
        "| 指标 | 类型 | 与队友 LOO 均值 r |",
        "| --- | --- | --- |",
    ]
    for col, rval in zero_sum_results.items():
        typ = "零和占比（已禁用）" if col in ("hurt_total_rate", "be_hurt_total_rate", "gold_share") else "非零和（可用）"
        report_lines.append(f"| `{col}` | {typ} | **{rval:+.4f}** |")

    report_path = ROOT / "docs" / "m0_report.md"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text("\n".join(report_lines) + "\n", encoding="utf-8")
    print(f"\nReport written to {report_path}")
    print("\n".join(report_lines))


if __name__ == "__main__":
    main()
