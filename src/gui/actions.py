"""Helper functions that wrap export commands for GUI usage."""
from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from src.config import SEASON_YEAR, _make_league
from src.helpers import (
    _RangeArgs,
    _current_week,
    _dicts_to_csv_text,
    _default_outpath,
    _expand_with_playoffs,
    _parse_week_range,
    _sdio_outpath,
    _week_suffix_for_args,
    _write_text,
)
from src.cli import commands as cmd


def _resolve_eff_path(name_core: str, output_dir: Optional[str] = None, *, ext: str = "csv") -> str:
    if output_dir:
        base = Path(output_dir)
        base.mkdir(parents=True, exist_ok=True)
        fname = f"eff_{name_core}.{ext}" if ext else f"eff_{name_core}"
        return str(base / fname)
    return _default_outpath(name_core, season_year=SEASON_YEAR, ext=ext)


def _resolve_sdio_path(name_core: str, output_dir: Optional[str] = None, *, ext: str = "csv", season_year: Optional[int | str] = None) -> str:
    if output_dir:
        base = Path(output_dir)
        base.mkdir(parents=True, exist_ok=True)
        fname = f"sdio_{name_core}.{ext}" if ext else f"sdio_{name_core}"
        return str(base / fname)
    return _sdio_outpath(name_core, season_year=season_year or SEASON_YEAR, ext=ext)


def _ensure_base_dir(output_dir: Optional[str]) -> Path:
    if output_dir:
        base = Path(output_dir)
    else:
        base = Path.cwd() / "export" / str(SEASON_YEAR)
    base.mkdir(parents=True, exist_ok=True)
    return base


def run_season(output_dir: Optional[str] = None) -> List[str]:
    league = _make_league()
    csv_text = cmd.season_standings_csv_text(league)
    out_csv = _resolve_eff_path(f"standings_{SEASON_YEAR}", output_dir)
    _write_text(out_csv, csv_text)
    return [f"Wrote {out_csv}"]


def run_weekly_matchups(
    *,
    start_week: Optional[int] = None,
    end_week: Optional[int] = None,
    weeks: Optional[str] = None,
    include_playoffs: bool = True,
    output_dir: Optional[str] = None,
) -> List[str]:
    league = _make_league()
    sw, ew = _parse_week_range(start_week, end_week, weeks, default_end=_current_week(league))
    sw, ew = _expand_with_playoffs(sw, ew, include_playoffs)
    csv_text = cmd.weekly_matchups_csv_text(league, sw, ew, None)
    rng = _week_suffix_for_args(_RangeArgs(sw, ew), league)
    out_csv = _resolve_eff_path(f"weekly_matchups_{SEASON_YEAR}_{rng}", output_dir)
    _write_text(out_csv, csv_text)
    return [f"Wrote {out_csv}"]


def run_week_preview_dump(*, week: Optional[int] = None, output_dir: Optional[str] = None) -> List[str]:
    league = _make_league()
    wk = int(week or _current_week(league))
    base = _ensure_base_dir(output_dir)

    match_path = base / f"eff_week_preview_matchups_{SEASON_YEAR}_w{wk}.csv"
    caps_path = base / f"eff_week_preview_team_capsules_{SEASON_YEAR}_w{wk}.csv"
    players_path = base / f"eff_week_preview_player_spotlights_{SEASON_YEAR}_w{wk}.csv"

    _write_text(match_path, cmd.week_preview_matchups_csv_text(league, wk))
    _write_text(caps_path, cmd.team_capsules_csv_text(league, wk))
    _write_text(players_path, cmd.player_spotlights_csv_text(league, wk, starters_only=True))

    return [
        f"Wrote {match_path}",
        f"Wrote {caps_path}",
        f"Wrote {players_path}",
    ]


def run_dump_condensed(
    *,
    week: Optional[int] = None,
    include_h2h: bool = False,
    output_dir: Optional[str] = None,
) -> List[str]:
    league = _make_league()
    wk = int(week or _current_week(league))
    results = cmd.dump_condensed(league, week=wk, include_h2h=include_h2h, out_dir=output_dir)
    return [f"Wrote {label}: {path}" for label, path in results]


def run_dump_all(
    *,
    start_week: Optional[int] = None,
    end_week: Optional[int] = None,
    weeks: Optional[str] = None,
    include_playoffs: bool = True,
    top_n: int = 10,
    output_dir: Optional[str] = None,
) -> List[str]:
    league = _make_league()
    sw, ew = _parse_week_range(start_week, end_week, weeks, default_end=_current_week(league))
    sw, ew = _expand_with_playoffs(sw, ew, include_playoffs)
    results = cmd.dump_all(
        league,
        start_week=sw,
        end_week=ew,
        week_range=None,
        top_n=top_n,
        out_dir=output_dir,
    )
    return [f"Wrote {label}: {path}" for label, path in results]


def run_sdio_starter_news(
    *,
    week: Optional[int] = None,
    season: Optional[str] = None,
    limit: Optional[int] = 3,
    output_dir: Optional[str] = None,
) -> List[str]:
    league = _make_league()
    wk = int(week or _current_week(league))
    season_val = season or SEASON_YEAR
    per_player_limit = int(limit) if limit is not None else 3

    rows = cmd.fetch_starter_news(league, week=wk, season=season_val, per_player_limit=per_player_limit)
    out_csv = _resolve_sdio_path(f"starter_news_w{wk}_{season_val}", output_dir, season_year=season_val)
    _write_text(out_csv, _dicts_to_csv_text(rows))
    return [f"Wrote {out_csv}"]


AVAILABLE_ACTIONS = {
    "Season Standings": run_season,
    "Weekly Matchups": run_weekly_matchups,
    "Week Preview Dump": run_week_preview_dump,
    "Condensed Dump": run_dump_condensed,
    "Dump All": run_dump_all,
    "SDIO Starter News": run_sdio_starter_news,
}
