"""
Preview exports (Markdown text, no file I/O).

This module focuses on per-week league views using espn_api.football. Everything is
written defensively with getattr so it works across different league settings.

Public functions:
- dump_condensed(league, start_week, end_week)
"""

from __future__ import annotations
from typing import Any, List
import datetime

try:
    from src.helpers import (
        _team_name,
        _result_letter,
        _projected_points_from_lineup,
        _projected_total_for_team_in_box,
    )
except Exception:  # pragma: no cover
    def _team_name(team) -> str:  # type: ignore
        return str(getattr(team, "team_name", getattr(team, "team", "Team")))

    def _result_letter(score: float, opponent_score: float) -> str:  # type: ignore
        if score > opponent_score:
            return "W"
        if score < opponent_score:
            return "L"
        return "T"

    def _projected_points_from_lineup(lineup) -> float:  # type: ignore
        return sum(getattr(p, "projected_points", 0.0) for p in (lineup or []))

    def _projected_total_for_team_in_box(box, is_home: bool) -> float:  # type: ignore
        lineup = getattr(box, "home_lineup" if is_home else "away_lineup", []) or []
        return _projected_points_from_lineup(lineup)


def _starters_markdown_table(box, is_home: bool) -> str:
    """Return a Markdown table listing starters with projected and actual fantasy points.
    Columns: Player, Pos, NFL, Proj, Actual.
    """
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
    # Convert to Markdown
    if len(rows) == 1:
        return "_No starters found._\n"
    header = "| " + " | ".join(rows[0]) + " |\n"
    sep = "| " + " | ".join(["---"] * len(rows[0])) + " |\n"
    body = "".join(["| " + " | ".join(map(str, r)) + " |\n" for r in rows[1:]])
    return header + sep + body


def dump_condensed(league, start_week: int, end_week: int) -> str:
    lines: List[str] = []
    for week in range(start_week, end_week + 1):
        boxes = []
        try:
            boxes = list(league.box_scores(week))
        except Exception:
            pass
        lines.append(f"## Week {week}\n")
        if not boxes:
            lines.append("_No matchups found._\n")
            continue
        for b in boxes:
            h = getattr(b, "home_team", None)
            a = getattr(b, "away_team", None)
            if not h or not a:
                continue
            hs = getattr(b, "home_score", getattr(b, "home_final_score", 0.0))
            as_ = getattr(b, "away_score", getattr(b, "away_final_score", 0.0))
            hp = _projected_total_for_team_in_box(b, is_home=True)
            ap = _projected_total_for_team_in_box(b, is_home=False)
            result = _result_letter(hs, as_)
            matchup = f"**{_team_name(h)} ({hp:.2f} proj) vs {_team_name(a)} ({ap:.2f} proj)**"
            line = f"{_team_name(h)} {hs:.2f} - {as_:.2f} {_team_name(a)} ({result})"
            lines.append(matchup)
            lines.append(line)
            # Full starting rosters with projected and actual points
            lines.append(f"**{_team_name(h)} starters**")
            lines.append(_starters_markdown_table(b, is_home=True))
            lines.append(f"**{_team_name(a)} starters**")
            lines.append(_starters_markdown_table(b, is_home=False))
            lines.append("")
    return "\n".join(lines)
