"""Build normalized DuckDB database from immutable raw JSON files."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd
import yaml


def load_version_map(config_path: Path) -> dict[tuple[str, str], tuple[str, int]]:
    cfg = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    mapping: dict[tuple[str, str], tuple[str, int]] = {}
    for item in cfg.get("stages", []):
        lid = str(item["league_id"])
        vid = str(item["version_id"])
        order = int(item["order"])
        for st in item.get("stage_names", []):
            mapping[(lid, str(st))] = (vid, order)
    return mapping


def load_aliases(config_path: Path) -> dict[str, str]:
    if not config_path.exists():
        return {}
    cfg = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    return {str(k): str(v) for k, v in (cfg.get("aliases") or {}).items()}


def build_duckdb(root_dir: Path, db_path: Path | None = None) -> dict[str, int]:
    """Replay all raw JSONs under data/raw into data/processed/kpl.duckdb."""
    raw_dir = root_dir / "data" / "raw"
    out_db = db_path or (root_dir / "data" / "processed" / "kpl.duckdb")
    out_db.parent.mkdir(parents=True, exist_ok=True)

    version_map = load_version_map(root_dir / "config" / "versions.yaml")
    aliases = load_aliases(root_dir / "config" / "aliases.yaml")

    leagues_rows: list[dict[str, Any]] = []
    league_name_map: dict[str, str] = {}
    leagues_file = raw_dir / "leagues.json"
    if leagues_file.exists():
        l_data = json.loads(leagues_file.read_text(encoding="utf-8"))
        for lg in l_data.get("results", []):
            lid = str(lg.get("league_id", ""))
            lname = str(lg.get("league_name", ""))
            league_name_map[lid] = lname
            leagues_rows.append(
                {
                    "league_id": lid,
                    "league_name": lname,
                    "league_type_name": str(lg.get("league_type_name", "")),
                    "status": lg.get("status"),
                    "start_time": lg.get("start_time"),
                    "end_time": lg.get("end_time"),
                }
            )

    matches_rows: list[dict[str, Any]] = []
    battles_rows: list[dict[str, Any]] = []
    player_rows: list[dict[str, Any]] = []
    bp_rows: list[dict[str, Any]] = []

    for lid_dir in sorted(raw_dir.iterdir()):
        if not lid_dir.is_dir():
            continue
        lid = lid_dir.name
        m_file = lid_dir / "matches.json"
        b_dir = lid_dir / "battles"
        if not m_file.exists() or not b_dir.exists():
            continue

        m_data = json.loads(m_file.read_text(encoding="utf-8"))
        battle_to_match: dict[str, dict[str, Any]] = {}
        for m in m_data.get("results", []):
            if m.get("status") != 2:
                continue
            mid = str(m.get("match_id", ""))
            sname = str(m.get("match_stage_name") or "")
            sdesc = str(m.get("match_stage_desc") or "")
            v_stage, v_order = version_map.get((lid, sname), (f"{lid}-{sname or 'other'}", 99))
            m_rec = {
                "match_id": mid,
                "league_id": lid,
                "league_name": league_name_map.get(lid, lid),
                "start_time": m.get("start_time"),
                "end_time": m.get("end_time"),
                "bo": m.get("bo"),
                "win_camp": m.get("win_camp"),
                "stage_name": sname,
                "stage_desc": sdesc,
                "version_stage": v_stage,
                "version_order": v_order,
            }
            matches_rows.append(m_rec)
            for b in m.get("match_battle_video_list") or []:
                bid = str(b.get("battle_id", ""))
                if bid:
                    battle_to_match[bid] = m_rec

        for bf in sorted(b_dir.glob("*.json")):
            payload = json.loads(bf.read_text(encoding="utf-8"))
            b = payload.get("data") or payload.get("results") or payload
            if not isinstance(b, dict) or not b.get("battle_id"):
                continue

            bid = str(b["battle_id"])
            m_rec = battle_to_match.get(bid, {})
            dur_ms = b.get("game_duration")
            dur_sec = float(dur_ms) / 1000.0 if isinstance(dur_ms, (int, float)) and dur_ms > 0 else np.nan
            dur_min = dur_sec / 60.0 if not np.isnan(dur_sec) else np.nan
            win_camp = b.get("win_camp")
            camp1 = b.get("camp1") or {}
            camp2 = b.get("camp2") or {}
            plist = b.get("battle_player_list") or []
            bplist = b.get("bp_list") or []

            c1_gold = camp1.get("gold")
            c2_gold = camp2.get("gold")
            gdpm = (
                (float(c1_gold) - float(c2_gold)) / dur_min
                if (c1_gold is not None and c2_gold is not None and dur_min and dur_min > 0)
                else np.nan
            )

            # Determine pick_order map from bp_list (0..4)
            pick_order_map: dict[tuple[int, int], int] = {}
            first_pick_camp = 1  # In KPL camp 1 (blue) picks first unless bp_list indicates otherwise
            for x in bplist:
                is_bp = x.get("is_ban_or_pick")
                c_val = x.get("camp")
                h_id = x.get("hero_id")
                p_ord = x.get("position")
                bp_rows.append(
                    {
                        "battle_id": bid,
                        "league_id": lid,
                        "version_stage": m_rec.get("version_stage", lid),
                        "version_order": m_rec.get("version_order", 99),
                        "camp": c_val,
                        "is_ban_or_pick": is_bp,
                        "hero_id": h_id,
                        "hero_name": x.get("hero_name"),
                        "pick_order": p_ord,
                    }
                )
                if is_bp == 1 and c_val is not None and h_id is not None:
                    pick_order_map[(int(c_val), int(h_id))] = int(p_ord) if p_ord is not None else -1

            c1_kills = camp1.get("kill_num", 0) or 0
            c2_kills = camp2.get("kill_num", 0) or 0
            battles_rows.append(
                {
                    "battle_id": bid,
                    "match_id": m_rec.get("match_id", ""),
                    "league_id": lid,
                    "league_name": m_rec.get("league_name", league_name_map.get(lid, lid)),
                    "battle_seq": b.get("battle_seq"),
                    "start_time": m_rec.get("start_time", ""),
                    "stage_desc": m_rec.get("stage_desc", ""),
                    "version_stage": m_rec.get("version_stage", lid),
                    "version_order": m_rec.get("version_order", 99),
                    "dur_sec": dur_sec,
                    "win_camp": win_camp,
                    "camp1_win": 1 if win_camp == 1 else (0 if win_camp == 2 else np.nan),
                    "camp1_team_id": str(camp1.get("team_id", "")),
                    "camp1_team_name": str(camp1.get("team_name", "")),
                    "camp2_team_id": str(camp2.get("team_id", "")),
                    "camp2_team_name": str(camp2.get("team_name", "")),
                    "camp1_gold": c1_gold,
                    "camp2_gold": c2_gold,
                    "camp1_kills": c1_kills,
                    "camp2_kills": c2_kills,
                    "total_kills_per_min": (c1_kills + c2_kills) / dur_min if (dur_min and dur_min > 0) else np.nan,
                    "gold_diff_per_min": gdpm,
                    "first_pick_camp": first_pick_camp,
                    "camp1_push_tower": int(camp1.get("push_tower_num") or 0),
                    "camp2_push_tower": int(camp2.get("push_tower_num") or 0),
                    "camp1_tyrant": int(camp1.get("kill_tyrant_num") or 0),
                    "camp2_tyrant": int(camp2.get("kill_tyrant_num") or 0),
                    "camp1_dark_tyrant": int(camp1.get("kill_dark_tyrant_num") or 0),
                    "camp2_dark_tyrant": int(camp2.get("kill_dark_tyrant_num") or 0),
                    "camp1_prophet_dragon": int(camp1.get("kill_prophet_dragon_num") or 0),
                    "camp2_prophet_dragon": int(camp2.get("kill_prophet_dragon_num") or 0),
                    "camp1_shadow_dragon": int(camp1.get("kill_shadow_dragon_num") or 0),
                    "camp2_shadow_dragon": int(camp2.get("kill_shadow_dragon_num") or 0),
                    "camp1_storm_dragon": int(camp1.get("kill_storm_dragon_king_num") or 0),
                    "camp2_storm_dragon": int(camp2.get("kill_storm_dragon_king_num") or 0),
                    "video_url": ((b.get("video_list") or [{}])[0].get("video_url") or ""),
                }
            )

            c1_gold_sum = sum(p.get("gold", 0) or 0 for p in plist if p.get("camp") == 1)
            c2_gold_sum = sum(p.get("gold", 0) or 0 for p in plist if p.get("camp") == 2)

            for p in plist:
                camp = int(p.get("camp", 0))
                raw_pname = str(p.get("player_name") or "").strip()
                player_key = aliases.get(raw_pname, raw_pname)
                team_gold = c1_gold_sum if camp == 1 else c2_gold_sum
                opp_tid = str(camp2.get("team_id", "")) if camp == 1 else str(camp1.get("team_id", ""))
                opp_tname = str(camp2.get("team_name", "")) if camp == 1 else str(camp1.get("team_name", ""))
                is_win = 1 if (win_camp == camp) else 0
                gold = p.get("gold")
                hth = p.get("hurt_to_hero_total")
                bhth = p.get("be_hurt_by_hero_total")
                deaths = p.get("death_num")
                assists = p.get("assist_num")
                kills = p.get("kill_num")
                summ = (p.get("SummonerAbilityInfo") or {}).get("summoner_ability_name", "")
                h_id = p.get("hero_id")

                player_rows.append(
                    {
                        "battle_id": bid,
                        "league_id": lid,
                        "start_time": m_rec.get("start_time", ""),
                        "version_stage": m_rec.get("version_stage", lid),
                        "version_order": m_rec.get("version_order", 99),
                        "dur_sec": dur_sec,
                        "camp": camp,
                        "team_id": str(p.get("team_id", "")),
                        "team_name": str(p.get("team_name", "")),
                        "opp_team_id": opp_tid,
                        "opp_team_name": opp_tname,
                        "is_win": is_win,
                        "player_key": player_key,
                        "player_name": raw_pname,
                        "actual_player_name": str(p.get("actual_player_name") or ""),
                        "hero_id": h_id,
                        "hero_name": str(p.get("hero_name") or ""),
                        "position": p.get("position"),
                        "position_desc": "打野" if "惩击" in str(summ) else str(p.get("position_desc") or "未知"),
                        "pick_order": pick_order_map.get((camp, int(h_id)), -1) if h_id is not None else -1,
                        "kill_num": kills,
                        "assist_num": assists,
                        "death_num": deaths,
                        "kda": p.get("kda"),
                        "gold": gold,
                        "gold_per_min": (float(gold) / dur_min) if (gold is not None and dur_min) else np.nan,
                        "gold_share": (float(gold) / team_gold) if (gold is not None and team_gold) else np.nan,
                        "hurt_to_hero_total": hth,
                        "hurt_to_hero_per_min": (float(hth) / dur_min) if (hth is not None and dur_min) else np.nan,
                        "be_hurt_by_hero_total": bhth,
                        "be_hurt_by_hero_per_min": (float(bhth) / dur_min) if (bhth is not None and dur_min) else np.nan,
                        "hurt_total_rate": p.get("hurt_total_rate"),
                        "be_hurt_total_rate": p.get("be_hurt_total_rate"),
                        "participation_rate": p.get("participation_rate"),
                        "death_per_min": (float(deaths) / dur_min) if (deaths is not None and dur_min) else np.nan,
                        "assist_per_min": (float(assists) / dur_min) if (assists is not None and dur_min) else np.nan,
                        "mvp_score": p.get("mvp_score"),
                        "is_mvp": bool(p.get("is_mvp")),
                        "is_lose_mvp": bool(p.get("is_lose_mvp")),
                        "summoner_ability": summ,
                    }
                )

    df_leagues = pd.DataFrame(leagues_rows)
    df_matches = pd.DataFrame(matches_rows)
    df_battles = pd.DataFrame(battles_rows)
    df_players = pd.DataFrame(player_rows)
    df_bp = pd.DataFrame(bp_rows)

    con = duckdb.connect(str(out_db))
    con.execute("DROP TABLE IF EXISTS leagues")
    con.execute("DROP TABLE IF EXISTS matches")
    con.execute("DROP TABLE IF EXISTS battles")
    con.execute("DROP TABLE IF EXISTS player_stats")
    con.execute("DROP TABLE IF EXISTS bp_actions")

    con.register("v_leagues", df_leagues)
    con.register("v_matches", df_matches)
    con.register("v_battles", df_battles)
    con.register("v_players", df_players)
    con.register("v_bp", df_bp)

    con.execute("CREATE TABLE leagues AS SELECT * FROM v_leagues")
    con.execute("CREATE TABLE matches AS SELECT * FROM v_matches")
    con.execute("CREATE TABLE battles AS SELECT * FROM v_battles")
    con.execute("CREATE TABLE player_stats AS SELECT * FROM v_players")
    con.execute("CREATE TABLE bp_actions AS SELECT * FROM v_bp")
    con.close()

    return {
        "leagues": len(df_leagues),
        "matches": len(df_matches),
        "battles": len(df_battles),
        "player_stats": len(df_players),
        "bp_actions": len(df_bp),
    }
