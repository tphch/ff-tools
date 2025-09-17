

"""
Season-level export helpers.

These functions are intentionally light on assumptions and return CSV text so your CLI
can write them wherever it wants (usually to the `export/` folder).

They rely on espn_api.football's public attributes but use getattr defensively so
they won't explode if your league flavor is a little different.

Usage from main.py (example):
    from src.exports.season import season_standings_csv_text, draft_csv_text
    text = season_standings_csv_text(league)
    _write_text(_default_outpath(f"season_standings_{SEASON_YEAR}.csv"), text)
"""

from __future__ import annotations
from typing import List, Dict, Any
import csv
import io

# Optional helpers if you want nicer team names; safe to remove if unused.
try:
    from src.helpers import _team_name
except Exception:  # pragma: no cover
    def _team_name(team) -> str:  # fallback
        return str(getattr(team, "team_name", getattr(team, "team", "Team")))


def _as_float(value: Any) -> float:
    try:
        return float(value)
    except Exception:
        return 0.0


def _csv_string(rows: List[List[Any]]) -> str:
    """Return CSV text given a list of row lists."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    for row in rows:
        writer.writerow(row)
    return buf.getvalue()


# --------------------------
# Standings (season summary)
# --------------------------
def season_standings_csv_text(league) -> str:
    """
    Export basic standings for the full season.

    Columns:
        Rank, Team, Wins, Losses, Ties, Points For, Points Against, Streak, Moves, Acquisitions, Trades
    """
    teams = list(getattr(league, "teams", []))
    # ESPN sometimes returns standings ordered already; sort explicitly by wins, then PF as tie-breaker.
    teams.sort(key=lambda t: (-int(getattr(t, "wins", 0)), -_as_float(getattr(t, "points_for", 0.0))))

    rows: List[List[Any]] = [
        ["Rank", "Team", "Wins", "Losses", "Ties", "Points For", "Points Against", "Streak", "Moves", "Acquisitions", "Trades"]
    ]

    for idx, t in enumerate(teams, start=1):
        team_name = _team_name(getattr(t, "team_name", t))
        wins = int(getattr(t, "wins", 0))
        losses = int(getattr(t, "losses", 0))
        ties = int(getattr(t, "ties", 0))
        pf = round(_as_float(getattr(t, "points_for", 0.0)), 2)
        pa = round(_as_float(getattr(t, "points_against", 0.0)), 2)
        streak = getattr(t, "streak_length", 0)
        streak_type = getattr(t, "streak_type", None)  # 'W' or 'L'
        streak_disp = f"{streak_type}{streak}" if streak and streak_type else ""
        moves = int(getattr(t, "move_to_active", 0)) + int(getattr(t, "move_to_ir", 0)) if hasattr(t, "move_to_active") else ""
        acquisitions = int(getattr(t, "acquisitions", 0)) if hasattr(t, "acquisitions") else ""
        trades = int(getattr(t, "trades", 0)) if hasattr(t, "trades") else ""

        rows.append([idx, team_name, wins, losses, ties, pf, pa, streak_disp, moves, acquisitions, trades])

    return _csv_string(rows)


# --------------------------
# Draft exports
# --------------------------
def draft_csv_text(league) -> str:
    """
    Export raw draft picks.

    Columns:
        Overall, Round, Team, Player, Position, NFL Team, Bid/Salary
    """
    draft = list(getattr(league, "draft", []) or [])
    rows: List[List[Any]] = [["Overall", "Round", "Team", "Player", "Pos", "NFL", "Bid/Salary"]]

    for pick in draft:
        # ESPN objects vary by league settings; use getattr with fallbacks.
        overall = getattr(pick, "overallPickNumber", getattr(pick, "pick", ""))
        rnd = getattr(pick, "round", "")
        team = _team_name(getattr(pick, "team", getattr(pick, "teamName", "")))
        player = getattr(pick, "playerName", getattr(pick, "player", ""))
        pos = getattr(pick, "position", getattr(getattr(pick, "player", None), "position", ""))
        nfl = getattr(pick, "proTeam", getattr(getattr(pick, "player", None), "proTeam", ""))
        bid = getattr(pick, "bidAmount", getattr(pick, "salary", ""))

        rows.append([overall, rnd, team, player, pos, nfl, bid])

    return _csv_string(rows)


def draft_summary_csv_text(league) -> str:
    """
    Aggregate simple draft totals by team.

    Columns:
        Team, Picks, Total Bid/Salary
    """
    draft = list(getattr(league, "draft", []) or [])
    by_team: Dict[str, Dict[str, Any]] = {}

    for pick in draft:
        team_name = _team_name(getattr(pick, "team", getattr(pick, "teamName", "Unknown")))
        bid = _as_float(getattr(pick, "bidAmount", getattr(pick, "salary", 0)))
        if team_name not in by_team:
            by_team[team_name] = {"picks": 0, "total": 0.0}
        by_team[team_name]["picks"] += 1
        by_team[team_name]["total"] += bid

    rows: List[List[Any]] = [["Team", "Picks", "Total Bid/Salary"]]
    for team_name, agg in sorted(by_team.items(), key=lambda kv: (-kv[1]["picks"], -kv[1]["total"], kv[0])):
        rows.append([team_name, agg["picks"], round(agg["total"], 2)])

    return _csv_string(rows)


# ---------------------------------
# Combined season sheet (lightweight)
# ---------------------------------
def season_combined_csv_text(league) -> str:
    """
    Merge a few season metrics per team into one sheet.

    Columns:
        Team, Wins, Losses, Ties, PF, PA, Streak
    """
    teams = list(getattr(league, "teams", []))
    rows: List[List[Any]] = [["Team", "Wins", "Losses", "Ties", "PF", "PA", "Streak"]]

    for t in teams:
        team_name = _team_name(getattr(t, "team_name", t))
        wins = int(getattr(t, "wins", 0))
        losses = int(getattr(t, "losses", 0))
        ties = int(getattr(t, "ties", 0))
        pf = round(_as_float(getattr(t, "points_for", 0.0)), 2)
        pa = round(_as_float(getattr(t, "points_against", 0.0)), 2)
        streak = getattr(t, "streak_length", 0)
        streak_type = getattr(t, "streak_type", None)
        streak_disp = f"{streak_type}{streak}" if streak and streak_type else ""
        rows.append([team_name, wins, losses, ties, pf, pa, streak_disp])

    return _csv_string(rows)