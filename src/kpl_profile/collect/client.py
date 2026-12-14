"""Rate-limited, retrying HTTP client for KPL public open APIs."""

from __future__ import annotations

import time
from typing import Any
from urllib.parse import quote

import requests

BASE_URL = "https://prod.comp.smoba.qq.com/leaguesite"
DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (compatible; Google-Agent; "
        "+https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"
    ),
    "Referer": "https://pvp.qq.com/",
}


class KPLClient:
    """Serial, rate-limited client adhering to 300ms minimum interval."""

    def __init__(
        self,
        min_interval_sec: float = 0.30,
        timeout_sec: float = 20.0,
        max_retries: int = 4,
    ) -> None:
        self.min_interval_sec = min_interval_sec
        self.timeout_sec = timeout_sec
        self.max_retries = max_retries
        self._last_request_ts = 0.0
        self.session = requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)

    def _throttle(self) -> None:
        elapsed = time.monotonic() - self._last_request_ts
        if elapsed < self.min_interval_sec:
            time.sleep(self.min_interval_sec - elapsed)

    def get_json(self, url: str) -> tuple[int, bytes, dict[str, Any]]:
        """Fetch URL with serial throttling and exponential backoff."""
        last_err: Exception | None = None
        for attempt in range(self.max_retries):
            self._throttle()
            try:
                resp = self.session.get(url, timeout=self.timeout_sec)
                self._last_request_ts = time.monotonic()
                if resp.status_code == 200:
                    raw = resp.content
                    return resp.status_code, raw, resp.json()
                last_err = RuntimeError(f"HTTP {resp.status_code} for {url}")
            except Exception as exc:  # noqa: BLE001
                self._last_request_ts = time.monotonic()
                last_err = exc
            backoff = min(1.5 * (2**attempt), 15.0)
            time.sleep(backoff)
        raise RuntimeError(f"Failed after {self.max_retries} attempts: {url}") from last_err

    def fetch_leagues(self) -> tuple[int, bytes, dict[str, Any]]:
        return self.get_json(f"{BASE_URL}/leagues/open")

    def fetch_matches(self, league_id: str) -> tuple[int, bytes, dict[str, Any]]:
        lid = quote(str(league_id), safe="")
        return self.get_json(f"{BASE_URL}/matches/open?league_id={lid}")

    def fetch_battle(self, battle_id: str) -> tuple[int, bytes, dict[str, Any]]:
        bid = quote(str(battle_id), safe="")
        return self.get_json(f"{BASE_URL}/battle/open?battle_id={bid}")
