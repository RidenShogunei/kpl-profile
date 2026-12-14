"""Append-only raw JSON storage with manifest tracking."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class RawStore:
    """Stores immutable raw API responses and appends fetch metadata to manifest."""

    def __init__(self, root_dir: Path) -> None:
        self.root_dir = Path(root_dir)
        self.root_dir.mkdir(parents=True, exist_ok=True)
        self.manifest_path = self.root_dir / "manifest.jsonl"

    def _record_manifest(self, kind: str, key: str, rel_path: str, status: int, raw: bytes) -> None:
        entry = {
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            "kind": kind,
            "key": key,
            "path": rel_path,
            "status": status,
            "bytes": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
        }
        with self.manifest_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def leagues_path(self) -> Path:
        return self.root_dir / "leagues.json"

    def matches_path(self, league_id: str) -> Path:
        return self.root_dir / str(league_id) / "matches.json"

    def battle_path(self, league_id: str, battle_id: str) -> Path:
        return self.root_dir / str(league_id) / "battles" / f"{battle_id}.json"

    def has_battle(self, league_id: str, battle_id: str) -> bool:
        p = self.battle_path(league_id, battle_id)
        return p.exists() and p.stat().st_size > 0

    def save_leagues(self, status: int, raw: bytes) -> Path:
        p = self.leagues_path()
        p.write_bytes(raw)
        self._record_manifest("leagues", "all", str(p.relative_to(self.root_dir)), status, raw)
        return p

    def save_matches(self, league_id: str, status: int, raw: bytes) -> Path:
        p = self.matches_path(league_id)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(raw)
        self._record_manifest("matches", str(league_id), str(p.relative_to(self.root_dir)), status, raw)
        return p

    def save_battle(self, league_id: str, battle_id: str, status: int, raw: bytes) -> Path:
        p = self.battle_path(league_id, battle_id)
        p.parent.mkdir(parents=True, exist_ok=True)
        if not p.exists():
            p.write_bytes(raw)
            self._record_manifest("battle", str(battle_id), str(p.relative_to(self.root_dir)), status, raw)
        return p

    def load_json(self, path: Path) -> dict[str, Any]:
        return json.loads(path.read_text(encoding="utf-8"))
