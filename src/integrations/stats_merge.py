"""
Merge ESPN starters with SportsDataIO season stats for a given week.
No file I/O. Returns a list of dicts you can write as CSV.
"""
from __future__ import annotations
from typing import Any, Dict, List
import re

from src.clients.sportsdata_client import make_client


def _norm_name(name: str) -> str:
    """Lowercase, remove punctuation/suffixes, collapse whitespace. Defensive matching."""
    s = (name or "").lower()
    # remove punctuation commonly found in names
    for ch in ".,'-":
        s = s.replace(ch, " ")
    # drop common suffix tokens
    for suf in (" jr", " sr", " ii", " iii", " iv"):
        if s.endswith(suf):
            s = s[: -len(suf)]
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _collect_starters(league, week: int) -> List[Dict[str, Any]]:
    """Return starter rows from ESPN for the week.
    Each row has: ff_team, ff_team_abbr, opp_team, player_name, pos, nfl, proj, actual
    """
    rows: List[Dict[str, Any]] = []
    for b in league.box_scores(week):
        for side, team, opp in (
            ("home_lineup", getattr(b, "home_team", None), getattr(b, "away_team", None)),
            ("away_lineup", getattr(b, "away_team", None), getattr(b, "home_team", None)),
        ):
            lineup = getattr(b, side, []) or []
            for p in lineup:
                if getattr(p, "slot_position", "") in {"BE", "IR"}:
                    continue
                rows.append({
                    "ff_team": getattr(team, "team_name", getattr(team, "team", "")),
                    "ff_team_abbr": getattr(team, "team_abbrev", getattr(team, "abbr", "")),
                    "opp_team": getattr(opp, "team_name", getattr(opp, "team", "")),
                    "player_name": getattr(p, "name", getattr(p, "playerName", "")),
                    "pos": getattr(p, "slot_position", getattr(p, "position", "")),
                    "nfl": (getattr(p, "proTeam", getattr(p, "pro_team", "")) or "").upper(),
                    "proj": float(getattr(p, "projected_points", 0.0) or 0.0),
                    "actual": float(getattr(p, "points", 0.0) or 0.0),
                })
    return rows


def fetch_starter_stats(league, *, week: int, season: int) -> List[Dict[str, Any]]:
    """Merge ESPN starters for `week` with SportsDataIO **season** stats for `season`.

    Output fields per row:
      week, ff_team, ff_team_abbr, opp_team, player_name, pos, nfl, proj, actual,
      sdio_player_id, sdio_team, sdio_name, sdio_fp, sdio_fppg,
      sdio_targets, sdio_rush_att, sdio_pass_yds, sdio_rec_yds, sdio_rush_yds,
      sdio_pass_tds, sdio_rec_tds, sdio_rush_tds
    Missing fields are left blank.
    """
    starters = _collect_starters(league, week)
    client = make_client()

    # Group starters by NFL team to minimize API calls
    by_nfl: Dict[str, List[Dict[str, Any]]] = {}
    for r in starters:
        by_nfl.setdefault(r.get("nfl") or "", []).append(r)

    out: List[Dict[str, Any]] = []

    for nfl_team, rows in by_nfl.items():
        if not nfl_team:
            # Free agents or missing team; just pass through with blanks
            for r in rows:
                merged = dict(r)
                merged.update({
                    "week": week,
                    "sdio_player_id": "",
                    "sdio_team": "",
                    "sdio_name": "",
                    "sdio_fp": "",
                    "sdio_fppg": "",
                    "sdio_targets": "",
                    "sdio_rush_att": "",
                    "sdio_pass_yds": "",
                    "sdio_rec_yds": "",
                    "sdio_rush_yds": "",
                    "sdio_pass_tds": "",
                    "sdio_rec_tds": "",
                    "sdio_rush_tds": "",
                })
                out.append(merged)
            continue

        # Pull once per NFL team
        try:
            stats = client.get_player_season_stats_by_team(season, nfl_team)
        except Exception:
            stats = []
        by_name = {_norm_name(x.get("Name") or x.get("PlayerName", "")): x for x in stats}

        for r in rows:
            key = _norm_name(r.get("player_name", ""))
            s = by_name.get(key, {})
            merged = dict(r)
            merged.update({
                "week": week,
                "sdio_player_id": s.get("PlayerID", ""),
                "sdio_team": s.get("Team", ""),
                "sdio_name": s.get("Name", s.get("PlayerName", "")),
                "sdio_fp": s.get("FantasyPoints", s.get("FantasyPointsYahoo", "")),
                "sdio_fppg": s.get("FantasyPointsPerGame", ""),
                "sdio_targets": s.get("Targets", ""),
                "sdio_rush_att": s.get("RushingAttempts", ""),
                "sdio_pass_yds": s.get("PassingYards", ""),
                "sdio_rec_yds": s.get("ReceivingYards", ""),
                "sdio_rush_yds": s.get("RushingYards", ""),
                "sdio_pass_tds": s.get("PassingTouchdowns", ""),
                "sdio_rec_tds": s.get("ReceivingTouchdowns", ""),
                "sdio_rush_tds": s.get("RushingTouchdowns", ""),
            })
            out.append(merged)

    return out

def fetch_starter_news(league, *, week: int, season: int, per_player_limit: int = 3) -> List[Dict[str, Any]]:
    """Fetch SportsDataIO news for each starter in the given week.

    Output fields per row:
      week, ff_team, ff_team_abbr, player_name, pos, nfl, sdio_player_id,
      headline, source, updated, url, content
    """
    starters = _collect_starters(league, week)
    client = make_client()

    # Map NFL team -> {norm_name: {PlayerID, Name}}
    by_nfl: Dict[str, Dict[str, Dict[str, Any]]] = {}
    nfl_teams = sorted({(r.get("nfl") or "").upper() for r in starters if r.get("nfl")})
    for nfl in nfl_teams:
        try:
            stats = client.get_player_season_stats_by_team(season, nfl)
        except Exception:
            stats = []
        name_map = {}
        for s in stats:
            raw = s.get("Name") or s.get("PlayerName", "")
            nm = _norm_name(raw)
            if nm:
                name_map[nm] = {
                    "PlayerID": s.get("PlayerID"),
                    "Name": raw,
                    "Position": s.get("Position", ""),
                }
        by_nfl[nfl] = name_map

    out: List[Dict[str, Any]] = []

    for r in starters:
        nfl = (r.get("nfl") or "").upper()
        nm = _norm_name(r.get("player_name", ""))
        pid = by_nfl.get(nfl, {}).get(nm, {}).get("PlayerID")

        if not pid:
            # Try last-name + position fallback within the same NFL team
            last = nm.split(" ")[-1] if nm else ""
            pos = (r.get("pos") or "").upper()
            cand_map = by_nfl.get(nfl, {})
            for k, v in cand_map.items():
                if k.split(" ")[-1] == last and (not pos or v.get("Position", "").upper() == pos):
                    pid = v.get("PlayerID")
                    break

        if not pid:
            out.append({
                "week": week,
                "ff_team": r.get("ff_team", ""),
                "ff_team_abbr": r.get("ff_team_abbr", ""),
                "player_name": r.get("player_name", ""),
                "pos": r.get("pos", ""),
                "nfl": nfl,
                "sdio_player_id": "",
                "sdio_name": "",
                "headline": "",
                "source": "",
                "updated": "",
                "url": "",
                "content": "",
            })
            continue

        try:
            items = client.get_news_by_player_id(pid, limit=per_player_limit)
        except Exception:
            items = []

        if not items:
            out.append({
                "week": week,
                "ff_team": r.get("ff_team", ""),
                "ff_team_abbr": r.get("ff_team_abbr", ""),
                "player_name": r.get("player_name", ""),
                "pos": r.get("pos", ""),
                "nfl": nfl,
                "sdio_player_id": pid,
                "sdio_name": by_nfl.get(nfl, {}).get(nm, {}).get("Name", ""),
                "headline": "",
                "source": "",
                "updated": "",
                "url": "",
                "content": "",
            })
            continue

        for it in items:
            out.append({
                "week": week,
                "ff_team": r.get("ff_team", ""),
                "ff_team_abbr": r.get("ff_team_abbr", ""),
                "player_name": r.get("player_name", ""),
                "pos": r.get("pos", ""),
                "nfl": nfl,
                "sdio_player_id": pid,
                "sdio_name": by_nfl.get(nfl, {}).get(nm, {}).get("Name", ""),
                "headline": it.get("Title", ""),
                "source": it.get("Source", ""),
                "updated": it.get("Updated", it.get("TimeAgo", "")),
                "url": it.get("Url", it.get("UrlOrigin", "")),
                "content": (it.get("Content", "") or "")[:500],
            })

    return out