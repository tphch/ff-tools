"""
Preview exports (CSV + Markdown).

All functions here return strings so your CLI can decide where to write them.
We keep things defensive around espn_api object attributes so this works across
slightly different league settings.

Provided helpers (imported):
- _team_name(team)
- _projected_points_from_lineup(lineup)

Public functions:
- week_preview_matchups_csv_text(league, week)
- team_capsules_csv_text(league, week)
- player_spotlights_csv_text(league, week, top_n=12)
- dump_condensed(league, week)         # Markdown preview
- week_preview_dump(league, week)      # Convenience wrapper returns Markdown
- week_preview_matchups_with_injuries_csv_text(league, week, rosters_csv, injuries_csv)
- _injury_lists_from_csv(rosters_csv, injuries_csv)
"""

from __future__ import annotations
from typing import Any, Dict, Iterable, List, Tuple
import csv
import io
from datetime import date, datetime

try:
    from src.helpers import _team_name, _projected_points_from_lineup
except Exception:  # pragma: no cover
    def _team_name(team) -> str:  # type: ignore
        return str(getattr(team, "team_name", getattr(team, "team", "Team")))

    def _projected_points_from_lineup(lineup) -> float:  # type: ignore
        return sum(getattr(p, "projected_points", 0.0) for p in (lineup or []) )


# ----------------------------
# Internal utilities
# ----------------------------

def _csv_string(rows: List[List[Any]]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    for r in rows:
        writer.writerow(r)
    return buf.getvalue()


def _safe_num(x: Any, dflt: float = 0.0) -> float:
    try:
        return float(x)
    except Exception:
        return dflt


def _team_abbrev(team) -> str:
    abbr = getattr(team, "team_abbrev", None) or getattr(team, "abbr", None)
    if not abbr:
        name = _team_name(team)
        abbr = (name[:3] if name else "TM").upper()
    return abbr


def _record_str(team) -> str:
    w = int(getattr(team, "wins", 0))
    l = int(getattr(team, "losses", 0))
    t = int(getattr(team, "ties", 0))
    return f"{w}-{l}-{t}" if t else f"{w}-{l}"


def _boxscores(league, week: int):
    # espn_api.football.League.box_scores(week) → List[BoxScore]
    try:
        return list(league.box_scores(week))
    except Exception:
        return []


def _projected_total_for_team_in_box(box, is_home: bool) -> float:
    lineup = getattr(box, "home_lineup" if is_home else "away_lineup", [])
    return _projected_points_from_lineup(lineup)


def _injury_lists_from_csv(rosters_csv: str, injuries_csv: str) -> Dict[str, Dict[str, List[str]]]:
    """Return {fantasy_team -> {"Out": [...], "Doubtful": [...], "Questionable": [...]}} by joining
    a simple rosters CSV (team, player_id, player_name) with an injuries CSV (player_id, status).

    Expected headers:
      rosters_csv: fantasy_team, player_id, player_name [, ...]
      injuries_csv: player_id, status [, player_name, ...]

    Status normalization: accepts full words or single-letter O/D/Q.
    Any missing files or parse errors yield an empty mapping.
    """
    from collections import defaultdict
    import os

    result: Dict[str, Dict[str, List[str]]] = {}
    if not rosters_csv or not injuries_csv:
        return result
    if not (os.path.exists(rosters_csv) and os.path.exists(injuries_csv)):
        return result

    # Build player_id -> (team, name)
    id_to_team: Dict[str, Tuple[str, str]] = {}
    try:
        with open(rosters_csv, newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                pid = str(row.get("player_id", "")).strip()
                team = str(row.get("fantasy_team", "")).strip()
                name = str(row.get("player_name", "")).strip()
                if pid and team and name:
                    id_to_team[pid] = (team, name)
    except Exception:
        return result

    # Accumulate per-team, per-status name lists
    per_team: Dict[str, Dict[str, List[str]]] = defaultdict(lambda: {"Out": [], "Doubtful": [], "Questionable": []})

    def _norm_status(s: str) -> str:
        s = (s or "").strip().lower()
        if s in {"o", "out"}:
            return "Out"
        if s in {"d", "doubtful"}:
            return "Doubtful"
        if s in {"q", "questionable"}:
            return "Questionable"
        return ""  # ignore other codes like IR/PUP unless you extend columns

    try:
        with open(injuries_csv, newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                pid = str(row.get("player_id", "")).strip()
                status = _norm_status(str(row.get("status", "")))
                if not pid or not status:
                    continue
                meta = id_to_team.get(pid)
                if not meta:
                    continue
                team, name = meta
                if name and team:
                    bucket = per_team[team].get(status)
                    if bucket is not None and name not in bucket:
                        bucket.append(name)
    except Exception:
        return result

    # Sort names consistently and finalize
    for team, buckets in per_team.items():
        result[team] = {k: "; ".join(sorted(v)) for k, v in buckets.items() if v}
    return result


def week_preview_matchups_with_injuries_csv_text(league, week: int, rosters_csv: str, injuries_csv: str) -> str:
    """CSV: one row per matchup with projections, spread, and raw injury name lists.

    Additional columns per side: inj_out_*, inj_doubtful_*, inj_questionable_*.
    rosters_csv and injuries_csv are simple files joined via player_id.
    If files are missing or unreadable, injury columns will be empty strings.
    """
    inj_map = _injury_lists_from_csv(rosters_csv, injuries_csv)

    header = [
        "Week",
        "Home Team",
        "Away Team",
        "Home Proj",
        "Away Proj",
        "Spread (Home - Away)",
        "inj_out_home",
        "inj_doubtful_home",
        "inj_questionable_home",
        "inj_out_away",
        "inj_doubtful_away",
        "inj_questionable_away",
    ]
    rows: List[List[Any]] = [header]

    for b in _boxscores(league, week):
        home = getattr(b, "home_team", None)
        away = getattr(b, "away_team", None)
        if not home or not away:
            continue
        home_proj = round(_projected_total_for_team_in_box(b, True), 2)
        away_proj = round(_projected_total_for_team_in_box(b, False), 2)
        spread = round(home_proj - away_proj, 2)

        home_name = _team_name(home)
        away_name = _team_name(away)

        home_inj = inj_map.get(home_name, {})
        away_inj = inj_map.get(away_name, {})

        rows.append([
            week,
            f"{home_name} ({_team_abbrev(home)})",
            f"{away_name} ({_team_abbrev(away)})",
            home_proj,
            away_proj,
            spread,
            home_inj.get("Out", ""),
            home_inj.get("Doubtful", ""),
            home_inj.get("Questionable", ""),
            away_inj.get("Out", ""),
            away_inj.get("Doubtful", ""),
            away_inj.get("Questionable", ""),
        ])

    return _csv_string(rows)


# ----------------------------------
# 1) Matchups preview (CSV)
# ----------------------------------

def week_preview_matchups_csv_text(league, week: int) -> str:
    """CSV: one row per matchup with projected totals and simple spread."""
    rows: List[List[Any]] = [
        [
            "Week",
            "Home Team",
            "Away Team",
            "Home Proj",
            "Away Proj",
            "Spread (Home - Away)",
        ]
    ]

    for b in _boxscores(league, week):
        home = getattr(b, "home_team", None)
        away = getattr(b, "away_team", None)
        if not home or not away:
            continue
        home_proj = round(_projected_total_for_team_in_box(b, True), 2)
        away_proj = round(_projected_total_for_team_in_box(b, False), 2)
        spread = round(home_proj - away_proj, 2)

        rows.append(
            [
                week,
                f"{_team_name(home)} ({_team_abbrev(home)})",
                f"{_team_name(away)} ({_team_abbrev(away)})",
                home_proj,
                away_proj,
                spread,
            ]
        )

    return _csv_string(rows)


# ----------------------------------
# 2) Team capsules (CSV)
# ----------------------------------

def team_capsules_csv_text(league, week: int) -> str:
    """CSV: one row per team with record, PF/PA to date, opponent, and proj total."""
    # Preindex opponents by team id for the week
    opponents: Dict[int, Any] = {}
    proj_totals: Dict[int, float] = {}

    for b in _boxscores(league, week):
        h = getattr(b, "home_team", None)
        a = getattr(b, "away_team", None)
        if not h or not a:
            continue
        opponents[getattr(h, "team_id", id(h))] = a
        opponents[getattr(a, "team_id", id(a))] = h
        proj_totals[getattr(h, "team_id", id(h))] = _projected_total_for_team_in_box(b, True)
        proj_totals[getattr(a, "team_id", id(a))] = _projected_total_for_team_in_box(b, False)

    rows: List[List[Any]] = [[
        "Team",
        "Abbr",
        "Record",
        "PF",
        "PA",
        "Opponent",
        "Opp Abbr",
        "Proj Total (Week)",
    ]]

    for t in getattr(league, "teams", []):
        team_id = getattr(t, "team_id", id(t))
        opp = opponents.get(team_id)
        rows.append([
            _team_name(t),
            _team_abbrev(t),
            _record_str(t),
            round(_safe_num(getattr(t, "points_for", 0.0)), 2),
            round(_safe_num(getattr(t, "points_against", 0.0)), 2),
            _team_name(opp) if opp else "",
            _team_abbrev(opp) if opp else "",
            round(proj_totals.get(team_id, 0.0), 2),
        ])

    return _csv_string(rows)


# ----------------------------------
# 3) Player spotlights (CSV)
# ----------------------------------

def _iter_starters_in_box(box) -> Iterable[Any]:
    for side in ("home_lineup", "away_lineup"):
        for p in getattr(box, side, []) or []:
            if getattr(p, "slot_position", "") not in {"BE", "IR"}:
                yield p


def player_spotlights_csv_text(league, week: int, top_n: int = 12) -> str:
    """CSV: Top-N projected starters across all matchups for the week."""
    players: List[Tuple[float, Any, Any]] = []  # (proj, player, box)
    for b in _boxscores(league, week):
        for p in _iter_starters_in_box(b):
            proj = _safe_num(getattr(p, "projected_points", 0.0))
            players.append((proj, p, b))

    players.sort(key=lambda t: -t[0])
    rows: List[List[Any]] = [[
        "Rank",
        "Player",
        "Pos",
        "NFL",
        "Fantasy Team",
        "Opponent",
        "Projected Pts",
    ]]

    for i, (proj, p, b) in enumerate(players[:top_n], start=1):
        name = getattr(p, "name", getattr(p, "playerName", "Player"))
        pos = getattr(p, "slot_position", getattr(p, "position", ""))
        nfl = getattr(p, "proTeam", getattr(p, "pro_team", ""))
        owner = getattr(p, "team", None) or getattr(p, "proTeamOwnedBy", None)
        # Opponent fantasy team
        opp_team = getattr(b, "away_team" if getattr(p, "on_home_team", False) else "home_team", None)
        rows.append([
            i,
            name,
            pos,
            nfl,
            _team_name(owner) if owner else "",
            _team_name(opp_team) if opp_team else "",
            round(proj, 2),
        ])

    return _csv_string(rows)


# ----------------------------------
# 3b) Player spotlights (FULL with 2024 + 2025 context)
# ----------------------------------

def _aggregate_points_by_player_for_weeks(league, weeks: Iterable[int]) -> Dict[str, float]:
    """Return {player_name -> total_points} summed across the given weeks for starters only.
    We key by player name defensively; ESPN objects don't always expose a stable player_id.
    """
    totals: Dict[str, float] = {}
    for w in weeks:
        try:
            boxes = league.box_scores(w)
        except Exception:
            boxes = []
        for b in boxes:
            for side in ("home_lineup", "away_lineup"):
                for p in getattr(b, side, []) or []:
                    if getattr(p, "slot_position", "") in {"BE", "IR"}:
                        continue
                    name = getattr(p, "name", getattr(p, "playerName", ""))
                    pts = float(getattr(p, "points", 0.0) or 0.0)
                    if not name:
                        continue
                    totals[name] = totals.get(name, 0.0) + pts
    return totals


def player_spotlights_full_csv_text(
    league,
    week: int,
    *,
    prev_season: int = 2024,
    curr_season: int = 2025,
    top_n: int | None = None,
) -> str:
    """CSV: One row per **starter** in Week `week` with 2025 projection and 2024 totals/avg.

    Columns:
      week, team_name, player_name, position, nfl_team, starter_or_bench,
      proj_points_week_2025, season_to_date_pts_2025, avg_pts_2025_to_date,
      total_pts_2024, avg_pts_2024

    Notes:
    - 2025 S2D/avg are computed by summing prior weeks' starter points (1..week-1).
    - 2024 totals/avg are read defensively from `player.stats` if present; else blank.
    - We key by player name; if your league has duplicate names, consider upgrading to
      a canonical ID mapping later (outside this exporter).
    """
    # Season-to-date for current season (through previous week)
    prior_weeks = range(1, max(1, week))
    s2d_2025_by_name = _aggregate_points_by_player_for_weeks(league, prior_weeks)

    # Collect Week `week` starters with projections
    rows: List[List[Any]] = [[
        "week",
        "team_name",
        "player_name",
        "position",
        "nfl_team",
        "starter_or_bench",
        f"proj_points_week_{curr_season}",
        f"season_to_date_pts_{curr_season}",
        f"avg_pts_{curr_season}_to_date",
        "total_pts_2024",
        "avg_pts_2024",
    ]]

    starters: List[Tuple[float, Any, Any]] = []  # (proj, player, box)
    for b in _boxscores(league, week):
        for p in _iter_starters_in_box(b):
            proj = _safe_num(getattr(p, "projected_points", 0.0))
            starters.append((proj, p, b))

    # If caller wants only top N
    if top_n is not None:
        starters.sort(key=lambda t: -t[0])
        starters = starters[:top_n]

    for proj, p, b in starters:
        name = getattr(p, "name", getattr(p, "playerName", "Player"))
        pos = getattr(p, "slot_position", getattr(p, "position", ""))
        nfl = getattr(p, "proTeam", getattr(p, "pro_team", ""))
        owner = getattr(p, "team", None)
        team_name = _team_name(owner) if owner else ""

        # S2D for current season
        s2d = float(s2d_2025_by_name.get(name, 0.0))
        avg_to_date = round((s2d / max(1, (week - 1))), 2) if week > 1 else 0.0

        # Prior season totals/avg (best-effort from ESPN objects)
        total_2024 = ""
        avg_2024 = ""
        stats = getattr(p, "stats", {}) or {}
        # ESPN sometimes keys by str year, sometimes int
        y = stats.get(str(prev_season)) or stats.get(prev_season) or {}
        if isinstance(y, dict):
            total_2024 = y.get("total_points") or y.get("applied_total") or ""
            avg_2024 = y.get("avg_points") or y.get("applied_avg") or ""

        rows.append([
            week,
            team_name,
            name,
            pos,
            nfl,
            "starter",
            round(_safe_num(proj), 2),
            round(_safe_num(s2d), 2),
            round(_safe_num(avg_to_date), 2),
            total_2024,
            avg_2024,
        ])

    return _csv_string(rows)


# ----------------------------------
# Helper: Starters markdown table
# ----------------------------------

def _starters_markdown_table(box, is_home: bool) -> str:
    """Return a Markdown table of starters with projected and actual fantasy points."""
    lineup = getattr(box, "home_lineup" if is_home else "away_lineup", []) or []
    rows = [("Player", "Pos", "NFL", "Proj", "Actual")]
    for p in lineup:
        if getattr(p, "slot_position", "") in {"BE", "IR"}:
            continue
        name = getattr(p, "name", getattr(p, "playerName", "Player"))
        pos = getattr(p, "slot_position", getattr(p, "position", ""))
        nfl = getattr(p, "proTeam", getattr(p, "pro_team", ""))
        proj = getattr(p, "projected_points", 0.0) or 0.0
        actual = getattr(p, "points", 0.0) or 0.0
        rows.append((name, pos, nfl, f"{float(proj):.2f}", f"{float(actual):.2f}"))
    if len(rows) == 1:
        return "_No starters found._\n"
    header = "| " + " | ".join(rows[0]) + " |\n"
    sep = "| " + " | ".join(["---"] * len(rows[0])) + " |\n"
    body = "".join(["| " + " | ".join(map(str, r)) + " |\n" for r in rows[1:]])
    return header + sep + body


# ----------------------------------
# 4) Condensed Markdown dump
# ----------------------------------

def dump_condensed(league, week: int) -> str:
    """Markdown: Week preview with matchup lines and a short notes block."""
    today = date.today().isoformat()
    lines: List[str] = [f"# Week {week} Preview", f"_As of {today}._", ""]

    for b in _boxscores(league, week):
        h = getattr(b, "home_team", None)
        a = getattr(b, "away_team", None)
        if not h or not a:
            continue
        h_proj = round(_projected_total_for_team_in_box(b, True), 2)
        a_proj = round(_projected_total_for_team_in_box(b, False), 2)
        spread = h_proj - a_proj
        matchup = f"**{_team_name(a)} ({_team_abbrev(a)}) at {_team_name(h)} ({_team_abbrev(h)})**"
        line = f"Projected: {_team_abbrev(h)} {h_proj:.1f}, {_team_abbrev(a)} {a_proj:.1f} (spread {spread:+.1f})"
        lines.extend([matchup, line])

        # Full starting rosters with projected and actual points
        lines.append(f"**{_team_name(h)} starters**")
        lines.append(_starters_markdown_table(b, is_home=True))
        lines.append(f"**{_team_name(a)} starters**")
        lines.append(_starters_markdown_table(b, is_home=False))
        lines.append("")

    # Optional: quick top players list
    lines.append("**Top projected starters (quick list)**")
    try:
        csv_text = player_spotlights_csv_text(league, week, top_n=8)
        # show as a simple Markdown table by reusing the CSV header and rows
        import csv as _csv
        reader = _csv.reader(io.StringIO(csv_text))
        rows = list(reader)
        if rows:
            header = rows[0]
            lines.append("| " + " | ".join(header) + " |")
            lines.append("| " + " | ".join(["---"] * len(header)) + " |")
            for r in rows[1:]:
                lines.append("| " + " | ".join(map(str, r)) + " |")
    except Exception:
        pass

    return "\n".join(lines).strip() + "\n"


def week_preview_dump(league, week: int) -> str:
    """Convenience: just return the condensed Markdown preview."""
    return dump_condensed(league, week)
