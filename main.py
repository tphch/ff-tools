"""Command-line entry point for Em Fantasy Football tools."""
from __future__ import annotations

import argparse
import pathlib

from src.config import SEASON_YEAR, _make_league
from src.helpers import (
    _RangeArgs,
    _current_week,
    _default_outpath,
    _expand_with_playoffs,
    _parse_week_range,
    _week_suffix_for_args,
    _write_text,
)
from src.cli.commands import (
    cmd_sdio_news,
    cmd_sdio_player_stats,
    cmd_sdio_rankings,
    cmd_sdio_starter_news,
    cmd_sdio_team_stats,
    draft_csv_text,
    draft_summary_csv_text,
    dump_all,
    dump_condensed,
    h2h_matrix_csv_text,
    player_spotlights_csv_text,
    recap_md,
    season_combined_csv_text,
    season_overview_md,
    season_standings_csv_text,
    team_capsules_csv_text,
    team_schedules_csv_text,
    team_weekly_advanced_csv_text,
    team_weekly_totals_csv_text,
    week_preview_matchups_csv_text,
    weeklies_combined_csv_text,
    weekly_lineups_all_csv_text,
    weekly_matchups_csv_text,
    weekly_top_performers_csv_text,
    rosters_csv_text,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Em Fantasy tools (league exports + NFL public data)")
    sub = parser.add_subparsers(dest="cmd")

    # Fantasy league exports (require .env auth)
    p_recap = sub.add_parser("recap", help="Weekly recap (Markdown)")
    p_recap.add_argument("--week", type=int, required=False, help="Week number (defaults to current)")
    p_recap.add_argument("--out", type=str, required=False, help="Output MD path")

    p_draft = sub.add_parser("draft", help="Draft export (CSV, quoted strings)")
    p_draft.add_argument("--summary", action="store_true", help="Write per-team summary instead of raw picks")
    p_draft.add_argument("--out", type=str, required=False, help="Output CSV path")

    p_ro = sub.add_parser("rosters", help="Export team rosters (starters + bench) for a week")
    p_ro.add_argument("--week", type=int, required=False, help="Week number (defaults to current)")
    p_ro.add_argument("--out", type=str, required=False, help="Output CSV path (defaults to weekly_lineup_<season>_wN.csv)")

    p_season = sub.add_parser("season", help="Season summary exports")
    p_season.add_argument("--out", type=str, required=False, help="CSV standings path (defaults to standings_<season>.csv)")
    p_season.add_argument("--md", type=str, required=False, help="Optional Markdown recap path")

    p_wm = sub.add_parser("weekly_matchups", help="Export weekly matchup scores and winners for a range of weeks")
    p_wm.add_argument("--weeks", type=str, required=False, help="Range like 1-14 (you can also use --start_week/--end_week)")
    p_wm.add_argument("--start_week", type=int, required=False)
    p_wm.add_argument("--end_week", type=int, required=False)
    p_wm.add_argument("--include_playoffs", action="store_true", default=True, help="Extend the range to include playoff weeks (15–17)")
    p_wm.add_argument("--out", type=str, required=False, help="Output CSV path")

    p_wla = sub.add_parser("weekly_lineups_all", help="Export all lineups across a range of weeks into one CSV")
    p_wla.add_argument("--weeks", type=str, required=False)
    p_wla.add_argument("--start_week", type=int, required=False)
    p_wla.add_argument("--end_week", type=int, required=False)
    p_wla.add_argument("--include_playoffs", action="store_true", default=True, help="Extend the range to include playoff weeks (15–17)")
    p_wla.add_argument("--out", type=str, required=False)

    p_top = sub.add_parser("weekly_top_performers", help="Export top N scorers per week across the league")
    p_top.add_argument("--weeks", type=str, required=False)
    p_top.add_argument("--start_week", type=int, required=False)
    p_top.add_argument("--end_week", type=int, required=False)
    p_top.add_argument("--include_playoffs", action="store_true", default=True, help="Extend the range to include playoff weeks (15–17)")
    p_top.add_argument("--top_n", type=int, default=10)
    p_top.add_argument("--out", type=str, required=False)

    p_twt = sub.add_parser("team_weekly_totals", help="Export per-team weekly PF/PA plus result across a range")
    p_twt.add_argument("--weeks", type=str, required=False)
    p_twt.add_argument("--start_week", type=int, required=False)
    p_twt.add_argument("--end_week", type=int, required=False)
    p_twt.add_argument("--include_playoffs", action="store_true", default=True, help="Extend the range to include playoff weeks (15–17)")
    p_twt.add_argument("--out", type=str, required=False)

    p_sched = sub.add_parser("team_schedules", help="Export per-team schedule with opponent and home/away")
    p_sched.add_argument("--weeks", type=str, required=False)
    p_sched.add_argument("--start_week", type=int, required=False)
    p_sched.add_argument("--end_week", type=int, required=False)
    p_sched.add_argument("--include_playoffs", action="store_true", default=True, help="Extend the range to include playoff weeks (15–17)")
    p_sched.add_argument("--out", type=str, required=False)

    p_twa = sub.add_parser("team_weekly_advanced", help="Export per-team weekly advanced context (bench, median luck, top scorer)")
    p_twa.add_argument("--weeks", type=str, required=False)
    p_twa.add_argument("--start_week", type=int, required=False)
    p_twa.add_argument("--end_week", type=int, required=False)
    p_twa.add_argument("--include_playoffs", action="store_true", default=True, help="Extend the range to include playoff weeks (15–17)")
    p_twa.add_argument("--out", type=str, required=False)

    p_h2h = sub.add_parser("h2h_matrix", help="Export head-to-head aggregates across a range")
    p_h2h.add_argument("--weeks", type=str, required=False)
    p_h2h.add_argument("--start_week", type=int, required=False)
    p_h2h.add_argument("--end_week", type=int, required=False)
    p_h2h.add_argument("--include_playoffs", action="store_true", default=True, help="Extend the range to include playoff weeks (15–17)")
    p_h2h.add_argument("--out", type=str, required=False)

    # --- Week preview subcommands ---
    p_wpm = sub.add_parser("week_preview_matchups", help="Week preview: matchup table with projections and form")
    p_wpm.add_argument("--week", type=int, required=True)
    p_wpm.add_argument("--out", type=str, required=False)

    p_wpc = sub.add_parser("week_preview_capsules", help="Week preview: team capsules for all teams")
    p_wpc.add_argument("--week", type=int, required=True)
    p_wpc.add_argument("--out", type=str, required=False)

    p_wpp = sub.add_parser("week_preview_players", help="Week preview: player spotlights")
    p_wpp.add_argument("--week", type=int, required=True)
    p_wpp.add_argument("--starters_only", action="store_true", default=True)
    p_wpp.add_argument("--out", type=str, required=False)

    # Combined preview/dump helpers
    p_dump = sub.add_parser("dump_all", help="Dump the common CSV set for a range of weeks")
    p_dump.add_argument("--weeks", type=str, required=False)
    p_dump.add_argument("--start_week", type=int, required=False)
    p_dump.add_argument("--end_week", type=int, required=False)
    p_dump.add_argument("--include_playoffs", action="store_true", default=True)
    p_dump.add_argument("--top_n", type=int, default=10)
    p_dump.add_argument("--out_dir", type=str, required=False, help="Directory to write outputs (defaults to export/<season>/)")

    p_cond = sub.add_parser("dump_condensed", help="Condensed weekly dump: overview + preview sheets")
    p_cond.add_argument("--week", type=int, required=False)
    p_cond.add_argument("--include_h2h", action="store_true", default=False)
    p_cond.add_argument("--out_dir", type=str, required=False)

    p_wp_dump = sub.add_parser("week_preview_dump", help="Write all week preview CSVs in one call")
    p_wp_dump.add_argument("--week", type=int, required=False)
    p_wp_dump.add_argument("--out_dir", type=str, required=False)

    # Draft exports
    p = sub.add_parser("season_combined", help="One wide season sheet: standings joined with draft summary")
    p.add_argument("--out", type=str, required=False)

    p = sub.add_parser("weeklies_combined", help="One wide per-team-per-week sheet combining totals and advanced")
    p.add_argument("--weeks", type=str, required=False)
    p.add_argument("--start_week", type=int, required=False)
    p.add_argument("--end_week", type=int, required=False)
    p.add_argument("--include_playoffs", action="store_true", default=True)
    p.add_argument("--out", type=str, required=False)

    # --- SportsDataIO (real NFL data) ---
    p = sub.add_parser("sdio_news", help="SportsDataIO: recent news or news by team")
    p.add_argument("--team", default=None, help="NFL team abbr, e.g., BUF, KC, DAL (optional)")
    p.add_argument("--limit", type=int, default=25)

    p = sub.add_parser("sdio_player_stats", help="SportsDataIO: player season stats (optionally by team)")
    p.add_argument("--season", default=None, help="Season, e.g., 2025 or 2025POST (defaults to SEASON_YEAR)")
    p.add_argument("--team", default=None, help="NFL team abbr to filter (optional)")

    p = sub.add_parser("sdio_team_stats", help="SportsDataIO: team season stats")
    p.add_argument("--season", default=None, help="Season, e.g., 2025 or 2025POST (defaults to SEASON_YEAR)")

    p = sub.add_parser("sdio_rankings", help="SportsDataIO: fantasy player rankings/projections")
    p.add_argument("--season", default=None, help="Season, e.g., 2025 (defaults to SEASON_YEAR)")
    p.add_argument("--week", type=int, default=None, help="Week number (optional)")
    p.add_argument("--format", default="PPR", choices=["PPR", "HalfPPR", "Standard"], help="Scoring format")

    p = sub.add_parser("sdio_starter_news", help="SportsDataIO: news for all starters in a given week")
    p.add_argument("--week", type=int, required=False, help="Week number (defaults to current)")
    p.add_argument("--season", default=None, help="Season, e.g., 2025 (defaults to SEASON_YEAR)")
    p.add_argument("--limit", type=int, default=3, help="Max news items per player")

    return parser


def handle_command(args: argparse.Namespace, parser: argparse.ArgumentParser) -> None:
    if not getattr(args, "cmd", None):
        parser.print_help()
        return

    if args.cmd == "recap":
        league = _make_league()
        wk = int(getattr(args, "week", _current_week(league)) or _current_week(league))
        text = recap_md(league, wk)
        outp = getattr(args, "out", None) or _default_outpath(f"recap_{SEASON_YEAR}_w{wk}", season_year=SEASON_YEAR, ext="md")
        _write_text(outp, text)
        print(f"Wrote {outp}")

    elif args.cmd == "draft":
        league = _make_league()
        if getattr(args, "summary", False):
            text = draft_summary_csv_text(league)
            name = "draft_summary"
        else:
            text = draft_csv_text(league)
            name = "draft"
        outp = getattr(args, "out", None) or _default_outpath(f"{name}_{SEASON_YEAR}", season_year=SEASON_YEAR)
        _write_text(outp, text)
        print(f"Wrote {outp}")

    elif args.cmd == "rosters":
        league = _make_league()
        wk = int(getattr(args, "week", _current_week(league)) or _current_week(league))
        text = rosters_csv_text(league, week=wk)
        outp = getattr(args, "out", None) or _default_outpath(f"weekly_lineup_{SEASON_YEAR}_w{wk}", season_year=SEASON_YEAR)
        _write_text(outp, text)
        print(f"Wrote {outp}")

    elif args.cmd == "season":
        league = _make_league()
        csv_text = season_standings_csv_text(league)
        out_csv = getattr(args, "out", None) or _default_outpath(f"standings_{SEASON_YEAR}", season_year=SEASON_YEAR)
        _write_text(out_csv, csv_text)
        print(f"Wrote {out_csv}")

        md_path = getattr(args, "md", None)
        if md_path:
            md_text = season_overview_md(league)
            _write_text(md_path, md_text)
            print(f"Wrote {md_path}")

    elif args.cmd == "weekly_matchups":
        league = _make_league()
        sw, ew = _parse_week_range(getattr(args, "start_week", None), getattr(args, "end_week", None), getattr(args, "weeks", None), default_end=_current_week(league))
        sw, ew = _expand_with_playoffs(sw, ew, getattr(args, "include_playoffs", True))
        text = weekly_matchups_csv_text(league, sw, ew, None)
        rng = _week_suffix_for_args(_RangeArgs(sw, ew), league)
        outp = getattr(args, "out", None) or _default_outpath(
            f"weekly_matchups_{SEASON_YEAR}_{rng}",
            season_year=SEASON_YEAR,
        )
        _write_text(outp, text)
        print(f"Wrote {outp}")

    elif args.cmd == "weekly_lineups_all":
        league = _make_league()
        sw, ew = _parse_week_range(getattr(args, "start_week", None), getattr(args, "end_week", None), getattr(args, "weeks", None), default_end=_current_week(league))
        sw, ew = _expand_with_playoffs(sw, ew, getattr(args, "include_playoffs", True))
        text = weekly_lineups_all_csv_text(league, sw, ew, None)
        rng = _week_suffix_for_args(_RangeArgs(sw, ew), league)
        outp = getattr(args, "out", None) or _default_outpath(
            f"weekly_lineups_{SEASON_YEAR}_{rng}",
            season_year=SEASON_YEAR,
        )
        _write_text(outp, text)
        print(f"Wrote {outp}")

    elif args.cmd == "weekly_top_performers":
        league = _make_league()
        sw, ew = _parse_week_range(getattr(args, "start_week", None), getattr(args, "end_week", None), getattr(args, "weeks", None), default_end=_current_week(league))
        sw, ew = _expand_with_playoffs(sw, ew, getattr(args, "include_playoffs", True))
        top_n = getattr(args, "top_n", 10)
        text = weekly_top_performers_csv_text(league, sw, ew, None, top_n=top_n)
        rng = _week_suffix_for_args(_RangeArgs(sw, ew), league)
        outp = getattr(args, "out", None) or _default_outpath(
            f"weekly_top_performers_{SEASON_YEAR}_{rng}_top{top_n}",
            season_year=SEASON_YEAR,
        )
        _write_text(outp, text)
        print(f"Wrote {outp}")

    elif args.cmd == "team_weekly_totals":
        league = _make_league()
        sw, ew = _parse_week_range(getattr(args, "start_week", None), getattr(args, "end_week", None), getattr(args, "weeks", None), default_end=_current_week(league))
        sw, ew = _expand_with_playoffs(sw, ew, getattr(args, "include_playoffs", True))
        text = team_weekly_totals_csv_text(league, sw, ew, None)
        rng = _week_suffix_for_args(_RangeArgs(sw, ew), league)
        outp = getattr(args, "out", None) or _default_outpath(
            f"team_weekly_totals_{SEASON_YEAR}_{rng}",
            season_year=SEASON_YEAR,
        )
        _write_text(outp, text)
        print(f"Wrote {outp}")

    elif args.cmd == "team_schedules":
        league = _make_league()
        sw, ew = _parse_week_range(getattr(args, "start_week", None), getattr(args, "end_week", None), getattr(args, "weeks", None), default_end=_current_week(league))
        sw, ew = _expand_with_playoffs(sw, ew, getattr(args, "include_playoffs", True))
        text = team_schedules_csv_text(league, sw, ew, None)
        rng = _week_suffix_for_args(_RangeArgs(sw, ew), league)
        outp = getattr(args, "out", None) or _default_outpath(
            f"team_schedules_{SEASON_YEAR}_{rng}",
            season_year=SEASON_YEAR,
        )
        _write_text(outp, text)
        print(f"Wrote {outp}")

    elif args.cmd == "team_weekly_advanced":
        league = _make_league()
        sw, ew = _parse_week_range(getattr(args, "start_week", None), getattr(args, "end_week", None), getattr(args, "weeks", None), default_end=_current_week(league))
        sw, ew = _expand_with_playoffs(sw, ew, getattr(args, "include_playoffs", True))
        text = team_weekly_advanced_csv_text(league, sw, ew, None)
        rng = _week_suffix_for_args(_RangeArgs(sw, ew), league)
        outp = getattr(args, "out", None) or _default_outpath(
            f"team_weekly_advanced_{SEASON_YEAR}_{rng}",
            season_year=SEASON_YEAR,
        )
        _write_text(outp, text)
        print(f"Wrote {outp}")

    elif args.cmd == "h2h_matrix":
        league = _make_league()
        sw, ew = _parse_week_range(getattr(args, "start_week", None), getattr(args, "end_week", None), getattr(args, "weeks", None), default_end=_current_week(league))
        sw, ew = _expand_with_playoffs(sw, ew, getattr(args, "include_playoffs", True))
        text = h2h_matrix_csv_text(league, sw, ew, None)
        rng = _week_suffix_for_args(_RangeArgs(sw, ew), league)
        outp = getattr(args, "out", None) or _default_outpath(
            f"h2h_matrix_{SEASON_YEAR}_{rng}",
            season_year=SEASON_YEAR,
        )
        _write_text(outp, text)
        print(f"Wrote {outp}")

    elif args.cmd == "week_preview_matchups":
        league = _make_league()
        wk = int(getattr(args, "week", _current_week(league)) or _current_week(league))
        text = week_preview_matchups_csv_text(league, wk)
        outp = getattr(args, "out", None) or _default_outpath(
            f"week_preview_matchups_{SEASON_YEAR}_w{wk}",
            season_year=SEASON_YEAR,
        )
        _write_text(outp, text)
        print(f"Wrote {outp}")

    elif args.cmd == "week_preview_capsules":
        league = _make_league()
        wk = int(getattr(args, "week", _current_week(league)) or _current_week(league))
        text = team_capsules_csv_text(league, wk)
        outp = getattr(args, "out", None) or _default_outpath(
            f"week_preview_team_capsules_{SEASON_YEAR}_w{wk}",
            season_year=SEASON_YEAR,
        )
        _write_text(outp, text)
        print(f"Wrote {outp}")

    elif args.cmd == "week_preview_players":
        league = _make_league()
        wk = int(getattr(args, "week", _current_week(league)) or _current_week(league))
        starters_only = bool(getattr(args, "starters_only", True))
        text = player_spotlights_csv_text(league, wk, starters_only=starters_only)
        outp = getattr(args, "out", None) or _default_outpath(
            f"week_preview_player_spotlights_{SEASON_YEAR}_w{wk}",
            season_year=SEASON_YEAR,
        )
        _write_text(outp, text)
        print(f"Wrote {outp}")

    elif args.cmd == "season_combined":
        league = _make_league()
        text = season_combined_csv_text(league)
        outp = getattr(args, "out", None) or _default_outpath(
            f"season_combined_{SEASON_YEAR}",
            season_year=SEASON_YEAR,
        )
        _write_text(outp, text)
        print(f"Wrote {outp}")

    elif args.cmd == "weeklies_combined":
        league = _make_league()
        sw, ew = _parse_week_range(getattr(args, "start_week", None), getattr(args, "end_week", None), getattr(args, "weeks", None), default_end=_current_week(league))
        sw, ew = _expand_with_playoffs(sw, ew, getattr(args, "include_playoffs", True))
        text = weeklies_combined_csv_text(league, sw, ew, None)
        rng = _week_suffix_for_args(_RangeArgs(sw, ew), league)
        outp = getattr(args, "out", None) or _default_outpath(
            f"weeklies_combined_{SEASON_YEAR}_{rng}",
            season_year=SEASON_YEAR,
        )
        _write_text(outp, text)
        print(f"Wrote {outp}")

    elif args.cmd == "dump_condensed":
        league = _make_league()
        wk = int(getattr(args, "week", _current_week(league)) or _current_week(league))
        results = dump_condensed(
            league,
            week=wk,
            include_h2h=bool(getattr(args, "include_h2h", False)),
            out_dir=getattr(args, "out_dir", None),
        )
        for label, path in results:
            print(f"Wrote {label}: {path}")

    elif args.cmd == "week_preview_dump":
        league = _make_league()
        wk = int(getattr(args, "week", _current_week(league)) or _current_week(league))
        if getattr(args, "out_dir", None):
            base = pathlib.Path(args.out_dir)
        else:
            base = pathlib.Path.cwd() / "export" / str(SEASON_YEAR)
            base.mkdir(parents=True, exist_ok=True)
        m_path = base / f"eff_week_preview_matchups_{SEASON_YEAR}_w{wk}.csv"
        c_path = base / f"eff_week_preview_team_capsules_{SEASON_YEAR}_w{wk}.csv"
        p_path = base / f"eff_week_preview_player_spotlights_{SEASON_YEAR}_w{wk}.csv"
        _write_text(m_path, week_preview_matchups_csv_text(league, wk))
        _write_text(c_path, team_capsules_csv_text(league, wk))
        _write_text(p_path, player_spotlights_csv_text(league, wk, starters_only=True))
        print(f"Wrote week preview: {m_path}\nWrote week preview: {c_path}\nWrote week preview: {p_path}")

    elif args.cmd == "dump_all":
        league = _make_league()
        sw, ew = _parse_week_range(getattr(args, "start_week", None), getattr(args, "end_week", None), getattr(args, "weeks", None), default_end=_current_week(league))
        sw, ew = _expand_with_playoffs(sw, ew, getattr(args, "include_playoffs", True))
        results = dump_all(
            league,
            start_week=sw,
            end_week=ew,
            week_range=None,
            top_n=getattr(args, "top_n", 10),
            out_dir=getattr(args, "out_dir", None),
        )
        for label, path in results:
            print(f"Wrote {label}: {path}")

    elif args.cmd == "sdio_news":
        cmd_sdio_news(args)

    elif args.cmd == "sdio_player_stats":
        cmd_sdio_player_stats(args)

    elif args.cmd == "sdio_team_stats":
        cmd_sdio_team_stats(args)

    elif args.cmd == "sdio_rankings":
        cmd_sdio_rankings(args)

    elif args.cmd == "sdio_starter_news":
        cmd_sdio_starter_news(args)

    else:
        parser.print_help()


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    handle_command(args, parser)


if __name__ == "__main__":
    main()
