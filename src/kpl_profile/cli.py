"""Unified CLI for KPL-FM autonomous update & offline rebuild."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def run_step(cmd: list[str], label: str) -> None:
    print(f"\n>>> [{label}] {' '.join(cmd)}", flush=True)
    res = subprocess.run(cmd, cwd=str(ROOT))
    if res.returncode != 0:
        raise SystemExit(f"Step failed ({label}) with exit code {res.returncode}")


def cmd_update(skip_crawl: bool = False) -> None:
    py = sys.executable
    if not skip_crawl:
        run_step([py, "scripts/crawl_2026.py"], "1/5 Incremental Crawl")
    run_step([py, "-c", "import sys; sys.path.insert(0,'src'); from pathlib import Path; from kpl_profile.parse.builder import build_duckdb; print(build_duckdb(Path('.')))"], "2/5 Rebuild DuckDB")
    run_step([py, "scripts/run_v01_pipeline.py"], "3/5 Core Rating + Publish Gate")
    run_step([py, "scripts/run_v02_pipeline.py"], "4/5 Style + Transfer DiD + Synergies")
    run_step([py, "scripts/run_v03_pipeline.py"], "5/5 FM Match Engine + Tempo")

    # Enforce publish gate before overwriting static site
    v03 = json.loads((ROOT / "dist" / "data" / "v03_summary.json").read_text(encoding="utf-8"))
    if not v03.get("meta", {}).get("gate_passed", False):
        raise SystemExit("Publish gate FAILED — refusing to overwrite dist/site/index.html")

    run_step([py, "src/kpl_profile/site/build.py"], "Build Unified Static Site")
    print("\nAll steps succeeded and passed publish gate.", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="KPL-FM autonomous analytics & simulator CLI")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("update", help="Incremental crawl + rebuild DuckDB + retrain all models + build site")
    sub.add_parser("build", help="Rebuild DuckDB + retrain all models + build site without crawling")
    args = parser.parse_args()
    if args.command == "update":
        cmd_update(skip_crawl=False)
    elif args.command == "build":
        cmd_update(skip_crawl=True)


if __name__ == "__main__":
    main()
