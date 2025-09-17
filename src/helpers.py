"""Shared helper utilities for fantasy exports and CLI commands."""
from __future__ import annotations

import csv
import io
import pathlib
import statistics
from collections import defaultdict
from typing import Iterable, List, Mapping, Optional, Sequence, Tuple

DEFAULT_PLAYOFF_WEEKS = [15, 16, 17]


# ---------------------------------------------------------------------------
# Week / range helpers
# ---------------------------------------------------------------------------

def _current_week(league) -> int:
    """Return the league's current week, defaulting to 1 when missing."""
    return (
        getattr(league, "current_week", None)
        or getattr(league, "currentMatchupPeriod", None)
        or 1
    )


def _parse_week_range(
    start_week: Optional[int] = None,
    end_week: Optional[int] = None,
    range_str: Optional[str] = None,
    default_end: Optional[int] = None,
) -> Tuple[int, int]:
    """Return an inclusive (start, end) week pair derived from CLI inputs."""
    if range_str:
        try:
            a, b = range_str.split("-", 1)
            sw, ew = int(a), int(b)
            return sw, ew
        except Exception:
            pass  # Fall back to explicit args
    if start_week is None:
        start_week = 1
    if end_week is None:
        end_week = default_end or start_week
    if start_week > end_week:
        start_week, end_week = end_week, start_week
    return start_week, end_week


def _iter_weeks(league, start_week: int, end_week: int) -> List[int]:
    """Yield valid weeks within the requested range for the given league."""
    max_wk = getattr(league, "current_week", None) or end_week
    end = min(end_week, max_wk) if max_wk else end_week
    return list(range(start_week, end + 1))


def _weeks_before(target_week: Optional[int], n: int) -> List[int]:
    """Return the previous n weeks in descending order, clipped at week 1."""
    if not target_week:
        return []
    return [w for w in range(target_week - 1, max(0, target_week - n) - 1, -1) if w >= 1]


def _expand_with_playoffs(
    start_week: int,
    end_week: int,
    include_playoffs: bool,
    playoff_weeks: Optional[Sequence[int]] = None,
) -> Tuple[int, int]:
    """Extend the end week to cover playoff weeks when requested."""
    if not include_playoffs:
        return start_week, end_week
    pw = playoff_weeks or DEFAULT_PLAYOFF_WEEKS
    return start_week, max(end_week, max(pw))


class _RangeArgs:
    """Small argparse-like container to reuse naming helpers."""

    def __init__(self, start_week: int, end_week: int):
        self.start_week = start_week
        self.end_week = end_week
        self.weeks = f"{start_week}-{end_week}"


# ---------------------------------------------------------------------------
# Output helpers
# ---------------------------------------------------------------------------

def _week_suffix_for_args(args, league) -> str:
    """Return a suffix like 'w1-14' based on provided CLI arguments."""
    sw = getattr(args, "start_week", None)
    ew = getattr(args, "end_week", None)
    wr = getattr(args, "weeks", None)
    if wr:
        try:
            a, b = wr.split("-", 1)
            return f"w{int(a)}-{int(b)}"
        except Exception:
            pass
    if sw is None and ew is None:
        wk = _current_week(league)
        return f"w{wk}"
    if sw is None:
        sw = 1
    if ew is None:
        ew = _current_week(league)
    if sw == ew:
        return f"w{sw}"
    if sw > ew:
        sw, ew = ew, sw
    return f"w{sw}-{ew}"


def _default_outpath(name_core: str, *, season_year: Optional[int] = None, ext: str = "csv") -> str:
    """Return export/<season_year>/eff_<core>.ext, creating directories as needed."""
    fname = f"eff_{name_core}.{ext}" if ext else f"eff_{name_core}"
    base = pathlib.Path.cwd() / "export"
    if season_year is not None:
        base /= str(season_year)
    base.mkdir(parents=True, exist_ok=True)
    return str(base / fname)


def _sdio_outpath(name_core: str, *, season_year: Optional[int] = None, ext: str = "csv") -> str:
    """Return export/<season_year>/sdio_<core>.ext for SportsDataIO exports."""
    fname = f"sdio_{name_core}.{ext}" if ext else f"sdio_{name_core}"
    base = pathlib.Path.cwd() / "export"
    if season_year is not None:
        base /= str(season_year)
    base.mkdir(parents=True, exist_ok=True)
    return str(base / fname)


def _dicts_to_csv_text(rows: Sequence[Mapping[str, object]]) -> str:
    """Convert a list of dict-like rows into CSV text with stable headers."""
    if not rows:
        return ""
    headers: List[str] = []
    seen = set()
    for row in rows:
        for key in row.keys():
            if key not in seen:
                headers.append(key)
                seen.add(key)
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=headers)
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()


def _write_text(path: str | pathlib.Path, text: str) -> None:
    """Write text to a file, ensuring parent directories exist."""
    p = pathlib.Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", encoding="utf-8", newline="") as fh:
        fh.write(text)


# ---------------------------------------------------------------------------
# League data helpers
# ---------------------------------------------------------------------------

def _team_name(league, team_like) -> str:
    """Resolve a readable team name given a team object or ID."""
    name = getattr(team_like, "team_name", None)
    if isinstance(name, str) and name:
        return name
    try:
        tid = int(team_like)
    except Exception:
        return str(team_like) if team_like is not None else ""
    for t in getattr(league, "teams", []) or []:
        if getattr(t, "team_id", None) == tid:
            return getattr(t, "team_name", "") or str(tid)
    return str(tid)


def _projected_points_from_lineup(lineup: Iterable) -> float:
    """Sum projected points for starters in a lineup list."""
    total = 0.0
    for player in lineup:
        slot = getattr(player, "slot_position", "") or ""
        if slot in {"BE", "IR"}:
            continue
        proj = (
            getattr(player, "projected_points", None)
            or getattr(player, "projected_total_points", None)
            or getattr(player, "projected", None)
            or getattr(player, "points_projected", None)
            or 0.0
        )
        try:
            total += float(proj or 0.0)
        except Exception:
            total += 0.0
    return total


def _result_letter(points_for: float, points_against: float) -> str:
    """Return W/L/T based on points scored versus opponent."""
    return "W" if points_for > points_against else ("L" if points_for < points_against else "T")


def _week_median_pf(league, week: int) -> float:
    """Return league-wide median points-for for the given week."""
    vals: List[float] = []
    for box in league.box_scores(week):
        vals.append(float(getattr(box, "home_score", 0.0) or 0.0))
        vals.append(float(getattr(box, "away_score", 0.0) or 0.0))
    return statistics.median(vals) if vals else 0.0


def _sum_points(lineup: Iterable, starters: bool = True) -> float:
    """Sum fantasy points for starters or bench players in a lineup list."""
    total = 0.0
    for player in lineup:
        slot = getattr(player, "slot_position", "") or ""
        is_starter = slot not in {"BE", "IR"}
        if (starters and is_starter) or ((not starters) and (not is_starter)):
            total += float(getattr(player, "points", 0.0) or 0.0)
    return total


def _top3_starters(players: Iterable) -> List:
    """Return the top three scoring starters from the given iterable."""
    starters = [p for p in players if getattr(p, "slot_position", "") not in {"BE", "IR"}]
    starters.sort(key=lambda player: float(getattr(player, "points", 0.0) or 0.0), reverse=True)
    return starters[:3]


def _top_scorer(players: Iterable) -> Tuple[str, str, float]:
    """Return (name, position, points) for the highest scoring starter."""
    starters = [p for p in players if getattr(p, "slot_position", "") not in {"BE", "IR"}]
    if not starters:
        return "", "", 0.0
    best = max(starters, key=lambda p: float(getattr(p, "points", 0.0) or 0.0))
    return (
        getattr(best, "name", "") or "",
        getattr(best, "position", "") or "",
        float(getattr(best, "points", 0.0) or 0.0),
    )


def _team_record_tuple(team) -> Tuple[int, int, int, float, float, int]:
    """Return wins, losses, ties, PF, PA, final standing for a team."""
    wins = int(getattr(team, "wins", 0) or 0)
    losses = int(getattr(team, "losses", 0) or 0)
    ties = int(getattr(team, "ties", 0) or 0)
    pf = float(getattr(team, "points_for", getattr(team, "pointsFor", 0.0)) or 0.0)
    pa = float(getattr(team, "points_against", getattr(team, "pointsAgainst", 0.0)) or 0.0)
    standing = int(getattr(team, "final_standing", getattr(team, "finalStanding", 0)) or 0)
    return wins, losses, ties, pf, pa, standing


__all__ = [
    "DEFAULT_PLAYOFF_WEEKS",
    "_RangeArgs",
    "_current_week",
    "_parse_week_range",
    "_iter_weeks",
    "_weeks_before",
    "_expand_with_playoffs",
    "_week_suffix_for_args",
    "_default_outpath",
    "_sdio_outpath",
    "_dicts_to_csv_text",
    "_write_text",
    "_team_name",
    "_projected_points_from_lineup",
    "_result_letter",
    "_week_median_pf",
    "_sum_points",
    "_top3_starters",
    "_top_scorer",
    "_team_record_tuple",
]
