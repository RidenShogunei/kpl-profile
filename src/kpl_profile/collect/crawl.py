"""Idempotent incremental crawler for KPL leagues, matches, and battles."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .client import KPLClient
from .raw_store import RawStore


@dataclass
class CrawlStats:
    league_id: str
    finished_matches: int
    total_battles: int
    fetched: int
    skipped: int
    failed: int


def crawl_league(
    client: KPLClient,
    store: RawStore,
    league_id: str,
    max_battles_per_match: int | None = None,
    max_total_battles: int | None = None,
    verbose: bool = True,
) -> CrawlStats:
    """Idempotently crawl finished matches and battles for a league."""
    status, raw, data = client.fetch_matches(league_id)
    store.save_matches(league_id, status, raw)
    matches = [m for m in data.get("results", []) if m.get("status") == 2]

    battle_ids: list[str] = []
    for m in matches:
        bl = m.get("match_battle_video_list") or []
        if max_battles_per_match is not None:
            bl = bl[:max_battles_per_match]
        for b in bl:
            bid = b.get("battle_id")
            if bid:
                battle_ids.append(str(bid))
        if max_total_battles is not None and len(battle_ids) >= max_total_battles:
            battle_ids = battle_ids[:max_total_battles]
            break

    fetched = 0
    skipped = 0
    failed = 0
    for idx, bid in enumerate(battle_ids, start=1):
        if store.has_battle(league_id, bid):
            skipped += 1
            continue
        try:
            b_status, b_raw, _ = client.fetch_battle(bid)
            store.save_battle(league_id, bid, b_status, b_raw)
            fetched += 1
        except Exception as exc:  # noqa: BLE001
            failed += 1
            if verbose:
                print(f"[WARN] league={league_id} battle={bid} failed: {exc}", flush=True)
        if verbose and idx % 40 == 0:
            print(
                f"[PROGRESS] league={league_id} {idx}/{len(battle_ids)} "
                f"(fetched={fetched}, skipped={skipped}, failed={failed})",
                flush=True,
            )

    return CrawlStats(
        league_id=league_id,
        finished_matches=len(matches),
        total_battles=len(battle_ids),
        fetched=fetched,
        skipped=skipped,
        failed=failed,
    )
