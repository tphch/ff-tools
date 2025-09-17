"""
SportsDataIO NFL client (minimal, pragmatic).

Docs:
- Auth header: Ocp-Apim-Subscription-Key (value is your API key)
- NFL docs: https://sportsdata.io/developers/api-documentation/nfl
"""
from __future__ import annotations

import os
import time
import json
from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional

import urllib.parse
import urllib.request
import urllib.error

DEFAULT_BASE = os.environ.get("SPORTSDATAIO_BASE", "https://api.sportsdata.io")
API_KEY = os.environ.get("SPORTSDATAIO_API_KEY", "")

PATHS = {
    "news_recent": "/v3/nfl/scores/json/News",
    "news_by_team": "/v3/nfl/scores/json/NewsByTeam/{team}",
    "news_by_player": "/v3/nfl/scores/json/NewsByPlayerID/{player_id}",
    "player_season_stats": "/v3/nfl/stats/json/PlayerSeasonStats/{season}",
    "player_season_stats_by_player": "/v3/nfl/stats/json/PlayerSeasonStatsByPlayerID/{season}/{player_id}",
    "player_season_stats_by_team": "/v3/nfl/stats/json/PlayerSeasonStatsByTeam/{season}/{team}",
    "team_season_stats": "/v3/nfl/stats/json/TeamSeasonStats/{season}",
    "fantasy_player_rankings": "/v3/nfl/projections/json/FantasyPlayerRankings/{season}/{format}",
}

@dataclass
class _Resp:
    status: int
    headers: Mapping[str, str]
    text: str
    def json(self) -> Any:
        try:
            return json.loads(self.text)
        except Exception:
            return None

def _http_get(url: str, *, query: Optional[Mapping[str, Any]] = None, headers: Optional[Mapping[str, str]] = None, timeout: float = 15.0, retries: int = 2, backoff: float = 0.6) -> _Resp:
    if not API_KEY:
        raise RuntimeError("SPORTSDATAIO_API_KEY is not set in environment")
    req_headers = {"Ocp-Apim-Subscription-Key": API_KEY}
    if headers:
        req_headers.update(headers)
    if query:
        url = f"{url}?{urllib.parse.urlencode(query)}"
    last_err: Optional[Exception] = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers=req_headers, method="GET")
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                text = resp.read().decode("utf-8", errors="replace")
                return _Resp(status=resp.status, headers=dict(resp.headers.items()), text=text)
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise RuntimeError(f"SportsDataIO auth error {e.code}: check SPORTSDATAIO_API_KEY") from e
            last_err = e
        except Exception as e:
            last_err = e
        time.sleep(backoff * (2 ** attempt))
    raise RuntimeError(f"SportsDataIO GET failed for {url}: {last_err}")

class SportsDataClient:
    def __init__(self, api_key: Optional[str] = None, base_url: Optional[str] = None):
        self.api_key = api_key or API_KEY
        if not self.api_key:
            raise RuntimeError("SPORTSDATAIO_API_KEY is not set in the environment or constructor")
        self.base = base_url or DEFAULT_BASE

    def _url(self, path_key: str, **fmt: Any) -> str:
        return urllib.parse.urljoin(self.base, PATHS[path_key].format(**fmt))

    # News
    def get_recent_news(self, *, limit: Optional[int] = None) -> List[Dict[str, Any]]:
        resp = _http_get(self._url("news_recent"))
        items = resp.json() or []
        return items[: int(limit)] if limit else items

    def get_news_by_team(self, team: str, *, limit: Optional[int] = None) -> List[Dict[str, Any]]:
        if not team:
            raise ValueError("team must be NFL abbr, e.g., BUF, KC, DAL")
        resp = _http_get(self._url("news_by_team", team=team.upper()))
        items = resp.json() or []
        return items[: int(limit)] if limit else items

    def get_news_by_player_id(self, player_id: int, *, limit: Optional[int] = None) -> List[Dict[str, Any]]:
        if not player_id:
            raise ValueError("player_id must be a valid SportsDataIO PlayerID")
        resp = _http_get(self._url("news_by_player", player_id=int(player_id)))
        items = resp.json() or []
        return items[: int(limit)] if limit else items

    # Player stats
    def get_player_season_stats(self, season: str | int, *, team: Optional[str] = None) -> List[Dict[str, Any]]:
        resp = _http_get(self._url("player_season_stats", season=season))
        items = resp.json() or []
        if team:
            team = team.upper()
            items = [x for x in items if (x.get("Team") or x.get("TeamAbbr")) == team]
        return items

    def get_player_season_stats_by_player(self, season: str | int, player_id: int) -> Dict[str, Any]:
        resp = _http_get(self._url("player_season_stats_by_player", season=season, player_id=player_id))
        data = resp.json()
        if isinstance(data, list) and data:
            return data[0]
        return data or {}

    def get_player_season_stats_by_team(self, season: str | int, team: str) -> List[Dict[str, Any]]:
        team = team.upper()
        resp = _http_get(self._url("player_season_stats_by_team", season=season, team=team))
        return resp.json() or []

    # Team stats
    def get_team_season_stats(self, season: str | int) -> List[Dict[str, Any]]:
        resp = _http_get(self._url("team_season_stats", season=season))
        return resp.json() or []

    # Rankings / projections
    def get_fantasy_player_rankings(self, season: str | int, *, scoring_format: str = "PPR", week: Optional[int] = None) -> List[Dict[str, Any]]:
        q: Dict[str, Any] = {}
        if week is not None:
            q["week"] = int(week)
        resp = _http_get(self._url("fantasy_player_rankings", season=season, format=scoring_format), query=q)
        return resp.json() or []


def make_client() -> SportsDataClient:
    return SportsDataClient()
