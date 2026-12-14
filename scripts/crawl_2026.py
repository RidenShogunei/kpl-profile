"""Idempotently crawl all 4 KPL 2026 tournaments (20260001..20260004)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from kpl_profile.collect.client import KPLClient
from kpl_profile.collect.crawl import crawl_league
from kpl_profile.collect.raw_store import RawStore


def main() -> None:
    store = RawStore(ROOT / "data" / "raw")
    client = KPLClient(min_interval_sec=0.30)

    # Refresh leagues list once
    st, raw, _ = client.fetch_leagues()
    store.save_leagues(st, raw)

    for lid in ["20260003", "20260001", "20260002", "20260004"]:
        print(f"=== Crawling {lid} ===", flush=True)
        stats = crawl_league(client, store, lid, verbose=True)
        print(f"=== Done {lid}: {stats} ===", flush=True)


if __name__ == "__main__":
    main()
