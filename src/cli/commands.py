"""
Em Fantasy Football utilities

This script exports CSVs from your fantasy league via the official League API.
Usage pattern:
    python main.py <command> [options]

Core ideas for new developers:
- Keep data fetching in small functions.
- Keep formatting/writing concerns separate from data fetching.
- Default outputs write to the current working directory with readable names.
- Every command prints a single confirmation line with the path it wrote.
"""
import warnings, urllib3
warnings.filterwarnings("ignore", category=urllib3.exceptions.NotOpenSSLWarning)

from src.clients.sportsdata_client import make_client
from src.integrations.stats_merge import fetch_starter_stats, fetch_starter_news
from src.config import SEASON_YEAR, _make_league

import csv, io
import pathlib
import statistics
from collections import defaultdict

from src.helpers import (
    _current_week,
    _dicts_to_csv_text,
    _iter_weeks,
    _parse_week_range,
    _projected_points_from_lineup,
    _result_letter,
    _sdio_outpath,
    _sum_points,
    _team_name,
    _team_record_tuple,
    _top3_starters,
    _top_scorer,
    _week_median_pf,
    _week_suffix_for_args,
    _weeks_before,
    _write_text,
)
def team_weekly_advanced_csv_text(league, start_week=None, end_week=None, week_range=None):
    """Per-team, per-week advanced context including bench usage and median luck.
    Columns: week,team_name,opponent_team,is_home,points_for,points_against,margin,bench_points,bench_max,top_scorer,top_scorer_pos,top_scorer_pts,beat_median,vs_median
    """
    sw, ew = _parse_week_range(start_week, end_week, week_range, default_end=_current_week(league))
    weeks = _iter_weeks(league, sw, ew)

    s = io.StringIO()
    w = csv.writer(s, quoting=csv.QUOTE_NONNUMERIC)
    w.writerow([
        "week","team_name","opponent_team","is_home","points_for","points_against","margin",
        "bench_points","bench_max","top_scorer","top_scorer_pos","top_scorer_pts","beat_median","vs_median"
    ])

    for wk in weeks:
        # Build the week median of team scores using both home and away PF
        week_pf = []
        pairs = []  # stash box score info to avoid recomputing
        for bs in league.box_scores(wk):
            hs = float(getattr(bs, "home_score", 0.0) or 0.0)
            as_ = float(getattr(bs, "away_score", 0.0) or 0.0)
            week_pf.extend([hs, as_])
            pairs.append(bs)
        median_pf = statistics.median(week_pf) if week_pf else 0.0

        for bs in pairs:
            home, away = _team_name(league, bs.home_team), _team_name(league, bs.away_team)
            hs = float(getattr(bs, "home_score", 0.0) or 0.0)
            as_ = float(getattr(bs, "away_score", 0.0) or 0.0)

            # Home row
            h_bench = _sum_points(bs.home_lineup, starters=False)
            h_bench_max = max([float(getattr(p, "points", 0.0) or 0.0) for p in bs.home_lineup if getattr(p, "slot_position", "") in ("BE", "IR")] or [0.0])
            h_top_name, h_top_pos, h_top_pts = _top_scorer(bs.home_lineup)
            w.writerow([
                wk, home, away, True, round(hs,2), round(as_,2), round(hs-as_,2),
                round(h_bench,2), round(h_bench_max,2), h_top_name, h_top_pos, round(h_top_pts,2),
                bool(hs >= median_pf), round(hs - median_pf, 2)
            ])

            # Away row
            a_bench = _sum_points(bs.away_lineup, starters=False)
            a_bench_max = max([float(getattr(p, "points", 0.0) or 0.0) for p in bs.away_lineup if getattr(p, "slot_position", "") in ("BE", "IR")] or [0.0])
            a_top_name, a_top_pos, a_top_pts = _top_scorer(bs.away_lineup)
            w.writerow([
                wk, away, home, False, round(as_,2), round(hs,2), round(as_-hs,2),
                round(a_bench,2), round(a_bench_max,2), a_top_name, a_top_pos, round(a_top_pts,2),
                bool(as_ >= median_pf), round(as_ - median_pf, 2)
            ])
    return s.getvalue()

def recap_md(league, week):
    lines = [f"# Week {week} Recap"]
    for bs in league.box_scores(week):
        home, away = _team_name(league, bs.home_team), _team_name(league, bs.away_team)
        hs, as_ = bs.home_score, bs.away_score
        lines.append(f"## {home} {hs:.2f} vs {away} {as_:.2f}")

        htop = ", ".join(f"{p.name} ({p.position}) {p.points:.1f}" for p in _top3_starters(bs.home_lineup))
        atop = ", ".join(f"{p.name} ({p.position}) {p.points:.1f}" for p in _top3_starters(bs.away_lineup))

        lines.append(f"- **{home} leaders:** {htop or '—'}")
        lines.append(f"- **{away} leaders:** {atop or '—'}\n")
    return "\n".join(lines)
def season_standings_csv_text(league) -> str:
    """Export season standings for the current SEASON_YEAR.
    Columns: rank,team_name,wins,losses,ties,points_for,points_against
    """
    teams = list(getattr(league, "teams", []) or [])
    # Prefer final_standing if populated; otherwise sort by wins, then PF
    rows = []
    for tm in teams:
        w, l, t, pf, pa, fs = _team_record_tuple(tm)
        rows.append({
            "rank": fs if fs else None,
            "team_name": getattr(tm, "team_name", "") or "",
            "wins": w,
            "losses": l,
            "ties": t,
            "points_for": round(pf, 2),
            "points_against": round(pa, 2),
        })
    # Ranking logic fallback if final_standing missing
    ranked = [r for r in rows if r["rank"]]
    unranked = [r for r in rows if not r["rank"]]
    unranked.sort(key=lambda r: (-(r["wins"]), -r["points_for"]))
    # Assign ranks after the ranked block only if needed
    if not ranked:
        for i, r in enumerate(unranked, start=1):
            r["rank"] = i
        ordered = unranked
    else:
        ranked.sort(key=lambda r: r["rank"])  # trust final_standing
        ordered = ranked + unranked

    s = io.StringIO()
    w = csv.writer(s, quoting=csv.QUOTE_NONNUMERIC)
    w.writerow(["rank","team_name","wins","losses","ties","points_for","points_against"])
    for r in ordered:
        w.writerow([r["rank"], r["team_name"], r["wins"], r["losses"], r["ties"], r["points_for"], r["points_against"]])
    return s.getvalue()


def season_overview_md(league) -> str:
    """Short season recap section with standings table and key notes."""
    # Build a tiny Markdown table from current league teams
    teams = list(getattr(league, "teams", []) or [])
    rows = []
    for tm in teams:
        w, l, t, pf, pa, fs = _team_record_tuple(tm)
        name = getattr(tm, "team_name", "") or ""
        rows.append((fs if fs else 999, name, w, l, t, pf))
    rows.sort()
    md = ["# Season Recap", "", "| Rank | Team | W | L | T | PF |", "|---:|---|---:|---:|---:|---:|"]
    for rank, name, w, l, t, pf in rows:
        rk = "" if rank == 999 else rank
        md.append(f"| {rk} | {name} | {w} | {l} | {t} | {pf:.2f} |")
    md.append("")
    return "\n".join(md)


# --------------------
# CSV EXPORTERS (human-readable, heavily commented)
# --------------------

# Reads weekly box scores and flattens into one row per matchup.
def weekly_matchups_csv_text(league, start_week=None, end_week=None, week_range=None):
    """League-wide matchup results for each week.
    Columns: week,home_team,home_score,away_team,away_score,margin,winner_team
    """
    sw, ew = _parse_week_range(start_week, end_week, week_range, default_end=_current_week(league))
    weeks = _iter_weeks(league, sw, ew)

    s = io.StringIO()
    w = csv.writer(s, quoting=csv.QUOTE_NONNUMERIC)
    w.writerow(["week","home_team","home_score","away_team","away_score","margin","winner_team"])

    for wk in weeks:
        for bs in league.box_scores(wk):
            home, away = _team_name(league, bs.home_team), _team_name(league, bs.away_team)
            hs, as_ = float(bs.home_score), float(bs.away_score)
            margin = abs(hs - as_)
            if hs > as_:
                winner = home
            elif as_ > hs:
                winner = away
            else:
                winner = "TIE"
            w.writerow([wk, home, round(hs,2), away, round(as_,2), round(margin,2), winner])
    return s.getvalue()


# Iterates both home and away lineups to capture starters and bench.
def weekly_lineups_all_csv_text(league, start_week=None, end_week=None, week_range=None):
    """All lineups across a span of weeks by reusing per-week box scores.
    Columns: week,team_name,slot,player_name,position,points,starter_or_bench
    """
    sw, ew = _parse_week_range(start_week, end_week, week_range, default_end=_current_week(league))
    weeks = _iter_weeks(league, sw, ew)

    s = io.StringIO()
    w = csv.writer(s, quoting=csv.QUOTE_NONNUMERIC)
    w.writerow(["week","team_name","slot","player_name","position","points","starter_or_bench"])

    for wk in weeks:
        for bs in league.box_scores(wk):
            for team, lineup in ((bs.home_team, bs.home_lineup), (bs.away_team, bs.away_lineup)):
                tname = _team_name(league, team)
                for p in lineup:
                    slot = getattr(p, "slot_position", "") or ""
                    status = "starter" if slot not in ("BE", "IR") else "bench"
                    w.writerow([
                        wk,
                        tname,
                        slot,
                        getattr(p, "name", "") or "",
                        getattr(p, "position", "") or "",
                        float(getattr(p, "points", 0.0) or 0.0),
                        status,
                    ])
    return s.getvalue()


def weekly_top_performers_csv_text(league, start_week=None, end_week=None, week_range=None, top_n: int = 10):
    """Top N fantasy scorers per week across the league.
    Columns: week,player_name,position,team_name,points,starter_or_bench
    """
    sw, ew = _parse_week_range(start_week, end_week, week_range, default_end=_current_week(league))
    weeks = _iter_weeks(league, sw, ew)

    rows = []
    for wk in weeks:
        wk_rows = []
        for bs in league.box_scores(wk):
            for team, lineup in ((bs.home_team, bs.home_lineup), (bs.away_team, bs.away_lineup)):
                tname = getattr(team, "team_name", "") or ""
                for p in lineup:
                    pts = float(getattr(p, "points", 0.0) or 0.0)
                    slot = getattr(p, "slot_position", "") or ""
                    status = "starter" if slot not in ("BE", "IR") else "bench"
                    wk_rows.append((wk, getattr(p, "name", "") or "", getattr(p, "position", "") or "", tname, pts, status))
        wk_rows.sort(key=lambda r: -r[4])
        rows.extend(wk_rows[:top_n])

    s = io.StringIO()
    w = csv.writer(s, quoting=csv.QUOTE_NONNUMERIC)
    w.writerow(["week","player_name","position","team_name","points","starter_or_bench"])
    for r in rows:
        w.writerow(r)
    return s.getvalue()


def team_weekly_totals_csv_text(league, start_week=None, end_week=None, week_range=None):
    """Per-team weekly points for and against, plus result.
    Columns: week,team_name,points_for,points_against,result
    """
    sw, ew = _parse_week_range(start_week, end_week, week_range, default_end=_current_week(league))
    weeks = _iter_weeks(league, sw, ew)

    s = io.StringIO()
    w = csv.writer(s, quoting=csv.QUOTE_NONNUMERIC)
    w.writerow(["week","team_name","points_for","points_against","result"])

    for wk in weeks:
        for bs in league.box_scores(wk):
            home, away = _team_name(league, bs.home_team), _team_name(league, bs.away_team)
            hs, as_ = float(bs.home_score), float(bs.away_score)
            # Home row
            w.writerow([wk, home, round(hs,2), round(as_,2), "W" if hs>as_ else ("L" if hs<as_ else "T")])
            # Away row
            w.writerow([wk, away, round(as_,2), round(hs,2), "W" if as_>hs else ("L" if as_<hs else "T")])
    return s.getvalue()


# --------------------
# Team schedules (home/away, opponent, result)
# --------------------
def team_schedules_csv_text(league, start_week=None, end_week=None, week_range=None):
    """Per-team schedule with opponent and home/away, plus result and scores.
    Columns: week,team_name,opponent_team,is_home,points_for,points_against,result
    """
    sw, ew = _parse_week_range(start_week, end_week, week_range, default_end=_current_week(league))
    weeks = _iter_weeks(league, sw, ew)

    s = io.StringIO()
    w = csv.writer(s, quoting=csv.QUOTE_NONNUMERIC)
    w.writerow(["week","team_name","opponent_team","is_home","points_for","points_against","result"])

    for wk in weeks:
        for bs in league.box_scores(wk):
            home, away = _team_name(league, bs.home_team), _team_name(league, bs.away_team)
            hs, as_ = float(getattr(bs, "home_score", 0.0) or 0.0), float(getattr(bs, "away_score", 0.0) or 0.0)
            # Home perspective
            w.writerow([wk, home, away, True, round(hs,2), round(as_,2), _result_letter(hs, as_)])
            # Away perspective
            w.writerow([wk, away, home, False, round(as_,2), round(hs,2), _result_letter(as_, hs)])
    return s.getvalue()


def h2h_matrix_csv_text(league, start_week=None, end_week=None, week_range=None):
    """Head-to-head aggregates across a span of weeks.
    Produces a long-form CSV with per-team vs opponent totals.
    Columns: team_name,opponent_team,games,wins,losses,ties,points_for,points_against
    """
    sw, ew = _parse_week_range(start_week, end_week, week_range, default_end=_current_week(league))
    weeks = _iter_weeks(league, sw, ew)

    # Build a stable list of team names for consistent lookups
    teams = getattr(league, "teams", []) or []
    name_by_id = {getattr(t, "team_id", None): _team_name(league, t) for t in teams}

    # Aggregation dict: (team, opponent) -> stats
    agg = {}

    def _get(key):
        if key not in agg:
            agg[key] = {
                "games": 0,
                "wins": 0,
                "losses": 0,
                "ties": 0,
                "pf": 0.0,
                "pa": 0.0,
            }
        return agg[key]

    for wk in weeks:
        for bs in league.box_scores(wk):
            home_name = _team_name(league, bs.home_team)
            away_name = _team_name(league, bs.away_team)
            hs = float(getattr(bs, "home_score", 0.0) or 0.0)
            as_ = float(getattr(bs, "away_score", 0.0) or 0.0)

            # Home perspective
            a = _get((home_name, away_name))
            a["games"] += 1
            a["pf"] += hs
            a["pa"] += as_
            if hs > as_:
                a["wins"] += 1
            elif hs < as_:
                a["losses"] += 1
            else:
                a["ties"] += 1

            # Away perspective
            b = _get((away_name, home_name))
            b["games"] += 1
            b["pf"] += as_
            b["pa"] += hs
            if as_ > hs:
                b["wins"] += 1
            elif as_ < hs:
                b["losses"] += 1
            else:
                b["ties"] += 1

    s = io.StringIO()
    w = csv.writer(s, quoting=csv.QUOTE_NONNUMERIC)
    w.writerow(["team_name","opponent_team","games","wins","losses","ties","points_for","points_against"])

    # Sort output by team then opponent for readability
    for (team, opp) in sorted(agg.keys(), key=lambda k: (k[0].lower(), k[1].lower())):
        st = agg[(team, opp)]
        w.writerow([
            team,
            opp,
            st["games"],
            st["wins"],
            st["losses"],
            st["ties"],
            round(st["pf"], 2),
            round(st["pa"], 2),
        ])

    return s.getvalue()

# --------------------
# WEEK PREVIEW EXPORTERS
# --------------------

def week_preview_matchups_csv_text(league, week: int) -> str:
    """One row per matchup with projections and recent form.
    Columns: week,home_team,proj_home_pts,away_team,proj_away_pts,spread_proj,team_form_home,team_form_away,avg_last3_home,avg_last3_away,season_pf_home,season_pf_away,season_pa_home,season_pa_away,median_vs_league_home,median_vs_league_away,inj_questionable_home,inj_questionable_away
    """
    s = io.StringIO()
    w = csv.writer(s, quoting=csv.QUOTE_NONNUMERIC)
    w.writerow([
        "week","home_team","proj_home_pts","away_team","proj_away_pts","spread_proj",
        "team_form_home","team_form_away","avg_last3_home","avg_last3_away",
        "season_pf_home","season_pf_away","season_pa_home","season_pa_away",
        "median_vs_league_home","median_vs_league_away","inj_questionable_home","inj_questionable_away"
    ])

    last_weeks = _weeks_before(week, 3)
    # Build last3 PF per team and last3 W-L strings
    last3_points = defaultdict(list)
    last3_results = defaultdict(list)
    for wk in last_weeks:
        for bs in league.box_scores(wk):
            home, away = _team_name(league, bs.home_team), _team_name(league, bs.away_team)
            hs, as_ = float(bs.home_score or 0.0), float(bs.away_score or 0.0)
            last3_points[home].append(hs)
            last3_points[away].append(as_)
            last3_results[home].append(_result_letter(hs, as_))
            last3_results[away].append(_result_letter(as_, hs))

    # Season PF/PA lookup
    season_pf = {}
    season_pa = {}
    for t in getattr(league, "teams", []) or []:
        w_, l_, t_, pf, pa, _ = _team_record_tuple(t)
        name = getattr(t, "team_name", "") or ""
        season_pf[name] = pf
        season_pa[name] = pa

    # Median last completed week (if any)
    median_last = _week_median_pf(league, last_weeks[0]) if last_weeks else 0.0

    for bs in league.box_scores(week):
        home, away = _team_name(league, bs.home_team), _team_name(league, bs.away_team)
        proj_h = _projected_points_from_lineup(getattr(bs, "home_lineup", []) or [])
        proj_a = _projected_points_from_lineup(getattr(bs, "away_lineup", []) or [])
        spread = proj_h - proj_a

        def _form(team):
            res = last3_results.get(team, [])
            wcnt = res.count("W"); lcnt = res.count("L")
            return f"{wcnt}-{lcnt}"

        def _avg3(team):
            pts = last3_points.get(team, [])
            return round(sum(pts)/len(pts), 2) if pts else 0.0

        # crude injury counts from current roster
        def _injuries(team_obj):
            cnt = 0
            for p in getattr(team_obj, "roster", []) or []:
                st = str(getattr(p, "injuryStatus", getattr(p, "injury_status", "")) or "").upper()
                if st in {"QUESTIONABLE","DOUBTFUL","OUT"}:
                    cnt += 1
            return cnt

        inj_h = _injuries(bs.home_team)
        inj_a = _injuries(bs.away_team)

        w.writerow([
            week,
            home, round(proj_h,2),
            away, round(proj_a,2),
            round(spread,2),
            _form(home), _form(away),
            _avg3(home), _avg3(away),
            round(season_pf.get(home, 0.0),2), round(season_pf.get(away, 0.0),2),
            round(season_pa.get(home, 0.0),2), round(season_pa.get(away, 0.0),2),
            round((last3_points.get(home, [0.0])[0] - median_last) if last_weeks and last3_points.get(home) else 0.0, 2),
            round((last3_points.get(away, [0.0])[0] - median_last) if last_weeks and last3_points.get(away) else 0.0, 2),
            inj_h, inj_a,
        ])
    return s.getvalue()


def team_capsules_csv_text(league, week: int) -> str:
    """One row per team with season summary and last-3 context for preview.
    Columns: week,team_name,record_season,pf_per_game,pa_per_game,streak,avg_last3,std_last3,proj_lineup_total,bench_utilization_last3,top_scorer_last_week,top_scorer_pos,top_scorer_pts,beat_median_last_week,inj_Q,inj_D,inj_O,all_play_rank_last_week
    """
    s = io.StringIO()
    w = csv.writer(s, quoting=csv.QUOTE_NONNUMERIC)
    w.writerow([
        "week","team_name","record_season","pf_per_game","pa_per_game","streak","avg_last3","std_last3",
        "proj_lineup_total","bench_utilization_last3","top_scorer_last_week","top_scorer_pos","top_scorer_pts",
        "beat_median_last_week","inj_Q","inj_D","inj_O","all_play_rank_last_week"
    ])

    last_week = (week - 1) if week and week > 1 else None
    median_last = _week_median_pf(league, last_week) if last_week else 0.0

    # Build last-week PFs for all-play rank
    last_pf_by_team = {}
    if last_week:
        for bs in league.box_scores(last_week):
            last_pf_by_team[_team_name(league, bs.home_team)] = float(bs.home_score or 0.0)
            last_pf_by_team[_team_name(league, bs.away_team)] = float(bs.away_score or 0.0)
        # ranks (1 is best)
        sorted_pf = sorted(((t, pf) for t, pf in last_pf_by_team.items()), key=lambda x: -x[1])
        rank_idx = {t: i+1 for i, (t, _) in enumerate(sorted_pf)}
    else:
        rank_idx = {}

    last3 = _weeks_before(week, 3)
    last3_pts = defaultdict(list)
    last3_bench = defaultdict(float)
    for wk in last3:
        for bs in league.box_scores(wk):
            home, away = _team_name(league, bs.home_team), _team_name(league, bs.away_team)
            hs, as_ = float(bs.home_score or 0.0), float(bs.away_score or 0.0)
            last3_pts[home].append(hs); last3_pts[away].append(as_)
            last3_bench[home] += _sum_points(bs.home_lineup, starters=False)
            last3_bench[away] += _sum_points(bs.away_lineup, starters=False)

    # projected starters totals for the coming week
    proj_totals = {}
    for bs in league.box_scores(week):
        proj_totals[_team_name(league, bs.home_team)] = _projected_points_from_lineup(bs.home_lineup)
        proj_totals[_team_name(league, bs.away_team)] = _projected_points_from_lineup(bs.away_lineup)

    for t in getattr(league, "teams", []) or []:
        name = _team_name(league, t)
        w_, l_, t_, pf, pa, _ = _team_record_tuple(t)
        games = max(1, w_ + l_ + t_)
        pf_pg = round(pf / games, 2)
        pa_pg = round(pa / games, 2)
        # streak from last weeks
        streak_seq = []
        for wk in last3:
            for bs in league.box_scores(wk):
                if _team_name(league, bs.home_team) == name:
                    streak_seq.append(_result_letter(float(bs.home_score or 0.0), float(bs.away_score or 0.0)))
                elif _team_name(league, bs.away_team) == name:
                    streak_seq.append(_result_letter(float(bs.away_score or 0.0), float(bs.home_score or 0.0)))
        wins = streak_seq.count("W"); losses = streak_seq.count("L")
        streak = f"W{wins}" if wins >= losses else (f"L{losses}" if losses else "")

        pts3 = last3_pts.get(name, [])
        avg3 = round(sum(pts3)/len(pts3), 2) if pts3 else 0.0
        std3 = round(statistics.pstdev(pts3), 2) if pts3 and len(pts3) > 1 else 0.0

        proj_total = round(proj_totals.get(name, 0.0), 2)

        # bench utilization: bench / (bench + starters) across last3 weeks
        bench = last3_bench.get(name, 0.0)
        starters_pts = sum(pts3)
        denom = bench + starters_pts
        bench_util = round((bench / denom), 3) if denom > 0 else 0.0

        # last week top scorer and beat_median
        top_name = top_pos = ""; top_pts = 0.0; beat_med = None
        if last_week:
            for bs in league.box_scores(last_week):
                if _team_name(league, bs.home_team) == name:
                    n, p, pts = _top_scorer(bs.home_lineup); top_name, top_pos, top_pts = n, p, round(pts,2)
                    beat_med = float(bs.home_score or 0.0) >= median_last
                elif _team_name(league, bs.away_team) == name:
                    n, p, pts = _top_scorer(bs.away_lineup); top_name, top_pos, top_pts = n, p, round(pts,2)
                    beat_med = float(bs.away_score or 0.0) >= median_last

        # injuries split by Q/D/O
        q = d = o = 0
        for p in getattr(t, "roster", []) or []:
            st = str(getattr(p, "injuryStatus", getattr(p, "injury_status", "")) or "").upper()
            if st == "QUESTIONABLE": q += 1
            elif st == "DOUBTFUL": d += 1
            elif st == "OUT": o += 1

        w.writerow([
            week, name, f"{w_}-{l_}-{t_}", pf_pg, pa_pg, streak, avg3, std3, proj_total,
            bench_util, top_name, top_pos, top_pts, bool(beat_med) if beat_med is not None else "",
            q, d, o, rank_idx.get(name, "")
        ])
    return s.getvalue()


def player_spotlights_csv_text(league, week: int, starters_only: bool = True) -> str:
    """Likely starters with projection and short recent form.
    Columns: week,team_name,player_name,position,starter_or_bench,proj_points_week,avg_points_last3,std_points_last3
    """
    s = io.StringIO()
    w = csv.writer(s, quoting=csv.QUOTE_NONNUMERIC)
    w.writerow(["week","team_name","player_name","position","starter_or_bench","proj_points_week","avg_points_last3","std_points_last3"])

    # Build last 3 games per player name+team
    last_weeks = _weeks_before(week, 3)
    hist = defaultdict(list)  # (team, player) -> list of pts
    for wk in last_weeks:
        for bs in league.box_scores(wk):
            for team, lineup in ((bs.home_team, bs.home_lineup), (bs.away_team, bs.away_lineup)):
                tname = _team_name(league, team)
                for p in lineup:
                    name = getattr(p, "name", "") or ""
                    pts = float(getattr(p, "points", 0.0) or 0.0)
                    hist[(tname, name)].append(pts)

    # Current week expected lineups
    for bs in league.box_scores(week):
        for team, lineup in ((bs.home_team, bs.home_lineup), (bs.away_team, bs.away_lineup)):
            tname = _team_name(league, team)
            for p in lineup:
                slot = getattr(p, "slot_position", "") or ""
                starter = slot not in ("BE", "IR")
                if starters_only and not starter:
                    continue
                proj = (
                    getattr(p, "projected_points", None)
                    or getattr(p, "projected_total_points", None)
                    or getattr(p, "projected", None)
                    or getattr(p, "points_projected", None)
                    or 0.0
                )
                past = hist.get((tname, getattr(p, "name", "") or ""), [])
                avg3 = round(sum(past)/len(past), 2) if past else 0.0
                std3 = round(statistics.pstdev(past), 2) if past and len(past) > 1 else 0.0

                w.writerow([
                    week,
                    tname,
                    getattr(p, "name", "") or "",
                    getattr(p, "position", "") or "",
                    "starter" if starter else "bench",
                    round(float(proj or 0.0), 2),
                    avg3,
                    std3,
                ])
    return s.getvalue()


# --------------------
# CURRENT ROSTERS (pre-week lineups; not tied to box scores)
# --------------------

def current_rosters_csv_text(league):
    """Export each team's current roster as of now.
    Not week-specific; useful before Week 1 or between matchups.
    Columns: team_name,player_name,position,pro_team,injury_status,acq_type
    """
    s = io.StringIO()
    w = csv.writer(s, quoting=csv.QUOTE_NONNUMERIC)
    w.writerow(["team_name","player_name","position","pro_team","injury_status","acq_type","proj_points"])

    teams = getattr(league, "teams", []) or []
    for team in teams:
        tname = getattr(team, "team_name", "") or ""
        roster = getattr(team, "roster", []) or []
        for p in roster:
            name = getattr(p, "name", "") or ""
            pos = getattr(p, "position", "") or ""
            pro = getattr(p, "proTeam", getattr(p, "pro_team", "")) or ""
            inj = getattr(p, "injuryStatus", getattr(p, "injury_status", "")) or ""
            acq = getattr(p, "acquisitionType", getattr(p, "acquisition_type", "")) or ""
            proj = float(
                getattr(p, "projected_points", None)
                or getattr(p, "projectedPoints", None)
                or getattr(p, "projected_total_points", None)
                or getattr(p, "projectedTotal", None)
                or 0.0
            )
            w.writerow([tname, name, pos, pro, inj, acq, round(proj, 2)])
    return s.getvalue()




# ---------------- SDIO commands ----------------
def cmd_sdio_news(args):
    c = make_client()
    if args.team:
        data = c.get_news_by_team(args.team, limit=args.limit)
        core = f"news_{args.team.upper()}"
    else:
        data = c.get_recent_news(limit=args.limit)
        core = "news_recent"
    out = _sdio_outpath(f"{core}_{SEASON_YEAR}", season_year=SEASON_YEAR)
    _write_text(out, _dicts_to_csv_text(data))
    print(f"Wrote {out}")

def cmd_sdio_player_stats(args):
    c = make_client()
    season = args.season or SEASON_YEAR
    if args.team:
        data = c.get_player_season_stats_by_team(season, args.team)
        core = f"player_season_stats_{season}_{args.team.upper()}"
    else:
        data = c.get_player_season_stats(season)
        core = f"player_season_stats_{season}"
    out = _sdio_outpath(core, season_year=season)
    _write_text(out, _dicts_to_csv_text(data))
    print(f"Wrote {out}")

def cmd_sdio_team_stats(args):
    c = make_client()
    season = args.season or SEASON_YEAR
    data = c.get_team_season_stats(season)
    core = f"team_season_stats_{season}"
    out = _sdio_outpath(core, season_year=season)
    _write_text(out, _dicts_to_csv_text(data))
    print(f"Wrote {out}")


def cmd_sdio_rankings(args):
    c = make_client()
    season = args.season or SEASON_YEAR
    fmt = args.format
    data = c.get_fantasy_player_rankings(season, scoring_format=fmt, week=args.week)
    suffix = f"_w{args.week}" if args.week is not None else ""
    core = f"fantasy_player_rankings_{season}{suffix}_{fmt}"
    out = _sdio_outpath(core, season_year=season)
    _write_text(out, _dicts_to_csv_text(data))
    print(f"Wrote {out}")


# --- SDIO: starter news dump ---
def cmd_sdio_starter_news(args):
    league = _make_league()
    wk = int(getattr(args, "week", _current_week(league)) or _current_week(league))
    season = args.season or SEASON_YEAR
    per_limit = int(getattr(args, "limit", 3))
    rows = fetch_starter_news(league, week=wk, season=season, per_player_limit=per_limit)
    out = _sdio_outpath(f"starter_news_w{wk}_{season}", season_year=season)
    _write_text(out, _dicts_to_csv_text(rows))
    print(f"Wrote {out}")

# --------------------
# Bulk dump helper (one-shot export of everything needed for a season recap)
# --------------------

def dump_all(league, *, start_week=None, end_week=None, week_range=None, top_n: int = 10, out_dir: str = None) -> list:
    """Export the common CSV set in one call.
    Returns a list of (label, path) tuples for easy logging.
    """
    # Resolve week range once
    sw, ew = _parse_week_range(start_week, end_week, week_range, default_end=_current_week(league))
    # Fake an argparse-like object so we can reuse the naming helpers
    class _Args: pass
    args = _Args(); args.start_week = sw; args.end_week = ew; args.weeks = f"{sw}-{ew}"

    rng = _week_suffix_for_args(args, league)
    season = SEASON_YEAR

    # Decide output directory (optional); defaults to CWD
    if out_dir:
        base = pathlib.Path(out_dir)
    else:
        base = pathlib.Path.cwd() / "export" / str(SEASON_YEAR)
        base.mkdir(parents=True, exist_ok=True)

    outputs = []

    # 1) Standings
    standings_text = season_standings_csv_text(league)
    standings_path = base / f"eff_standings_{season}.csv"
    _write_text(standings_path, standings_text)
    outputs.append(("standings", str(standings_path)))

    # 2) Weekly matchups
    wm_text = weekly_matchups_csv_text(league, sw, ew, None)
    wm_path = base / f"eff_weekly_matchups_{season}_{rng}.csv"
    _write_text(wm_path, wm_text)
    outputs.append(("weekly_matchups", str(wm_path)))

    # 3) Weekly lineups (all)
    wla_text = weekly_lineups_all_csv_text(league, sw, ew, None)
    wla_path = base / f"eff_weekly_lineups_{season}_{rng}.csv"
    _write_text(wla_path, wla_text)
    outputs.append(("weekly_lineups_all", str(wla_path)))

    # 4) Top performers per week
    top_text = weekly_top_performers_csv_text(league, sw, ew, None, top_n=top_n)
    top_path = base / f"eff_weekly_top_performers_{season}_{rng}_top{top_n}.csv"
    _write_text(top_path, top_text)
    outputs.append(("weekly_top_performers", str(top_path)))

    # 5) Team weekly totals
    twt_text = team_weekly_totals_csv_text(league, sw, ew, None)
    twt_path = base / f"eff_team_weekly_totals_{season}_{rng}.csv"
    _write_text(twt_path, twt_text)
    outputs.append(("team_weekly_totals", str(twt_path)))

    # 5b) Team weekly advanced context
    twa_text = team_weekly_advanced_csv_text(league, sw, ew, None)
    twa_path = base / f"eff_team_weekly_advanced_{season}_{rng}.csv"
    _write_text(twa_path, twa_text)
    outputs.append(("team_weekly_advanced", str(twa_path)))

    # 6) Head-to-head matrix
    h2h_text = h2h_matrix_csv_text(league, sw, ew, None)
    h2h_path = base / f"eff_h2h_matrix_{season}_{rng}.csv"
    _write_text(h2h_path, h2h_text)
    outputs.append(("h2h_matrix", str(h2h_path)))

    # 7) SDIO: starter season stats for upcoming/current week
    try:
        wk_upcoming = _current_week(league)
        sdio_rows = fetch_starter_stats(league, week=wk_upcoming, season=season)
        sdio_csv = _dicts_to_csv_text(sdio_rows)
        sdio_path = base / f"sdio_starter_stats_w{wk_upcoming}_{season}.csv"
        _write_text(sdio_path, sdio_csv)
        outputs.append(("sdio_starter_stats", str(sdio_path)))
    except Exception as e:
        # Don't fail the whole dump if SDIO call or merge has an issue; just log
        outputs.append(("sdio_starter_stats_error", str(e)))

    return outputs


def _players_by_id(league, ids):
    if not ids:
        return {}
    res = league.player_info(playerId=ids)
    arr = res if isinstance(res, list) else [res]
    out = {}
    for pl in arr:
        out[getattr(pl, "playerId", None)] = pl
    return out


def draft_csv_text(league):
    """Return CSV text of all draft picks. All strings quoted (team names included)."""
    picks = getattr(league, "draft", []) or []
    ids = [getattr(p, "playerId", None) for p in picks if getattr(p, "playerId", None)]
    id_map = _players_by_id(league, ids)
    team_count = len(league.teams)

    s = io.StringIO()
    w = csv.writer(s, quoting=csv.QUOTE_NONNUMERIC)
    w.writerow([
        "row_type","pick_overall","round_num","round_pick",
        "team_name","player_name","position","pro_team",
        "keeper_status","bid_amount","nominating_team"
    ])

    for p in picks:
        rn = getattr(p, "round_num", 0) or 0
        rp = getattr(p, "round_pick", 0) or 0
        overall = (rn - 1) * team_count + rp if rn and rp else 0

        team_name = getattr(getattr(p, "team", None), "team_name", "") or ""
        player_name = getattr(p, "playerName", "") or ""
        keeper = bool(getattr(p, "keeper_status", False))
        bid = getattr(p, "bid_amount", 0) or 0
        nom_team = getattr(getattr(p, "nominatingTeam", None), "team_name", "") or ""

        pos = pro = ""
        pl = id_map.get(getattr(p, "playerId", None))
        if pl:
            pos = getattr(pl, "position", "") or ""
            pro = getattr(pl, "proTeam", getattr(pl, "pro_team", "")) or ""

        w.writerow(["pick", overall, rn, rp, team_name, player_name, pos, pro, keeper, bid, nom_team])

    return s.getvalue()


def draft_summary_csv_text(league):
    """Per-team summary: position counts and keeper/bid totals. Strings quoted."""
    picks = getattr(league, "draft", []) or []
    ids = [getattr(p, "playerId", None) for p in picks if getattr(p, "playerId", None)]
    id_map = _players_by_id(league, ids)

    agg = {}
    for p in picks:
        tname = getattr(getattr(p, "team", None), "team_name", "") or ""
        keep = bool(getattr(p, "keeper_status", False))
        bid = float(getattr(p, "bid_amount", 0) or 0)
        pos = ""
        pl = id_map.get(getattr(p, "playerId", None))
        if pl:
            pos = getattr(pl, "position", "") or ""
        a = agg.setdefault(tname, {"keepers":0, "bid_total":0.0, "by_pos":{}})
        if keep:
            a["keepers"] += 1
        a["bid_total"] += bid
        a["by_pos"][pos] = a["by_pos"].get(pos, 0) + 1

    s = io.StringIO()
    w = csv.writer(s, quoting=csv.QUOTE_NONNUMERIC)
    all_positions = sorted({p for a in agg.values() for p in a["by_pos"].keys() if p})
    header = ["team_name","keepers","bid_total"] + [f"count_{p}" for p in all_positions]
    w.writerow(header)
    for team_name, a in sorted(agg.items()):
        row = [team_name, a["keepers"], round(a["bid_total"], 2)]
        row += [a["by_pos"].get(p, 0) for p in all_positions]
        w.writerow(row)
    return s.getvalue()


# --------------------
# Combined season-wide CSV: standings + draft summary
# --------------------
def season_combined_csv_text(league) -> str:
    """One wide season sheet: standings joined with draft summary by team.
    Columns: rank,team_name,wins,losses,ties,points_for,points_against,keepers,bid_total,count_<POS>...
    """
    # Build standings rows
    teams = list(getattr(league, "teams", []) or [])
    st = {}
    for tm in teams:
        w_, l_, t_, pf, pa, fs = _team_record_tuple(tm)
        st[getattr(tm, "team_name", "") or ""] = {
            "rank": fs if fs else None,
            "wins": w_,
            "losses": l_,
            "ties": t_,
            "points_for": round(pf, 2),
            "points_against": round(pa, 2),
        }
    # Draft summary as dict keyed by team_name
    picks = getattr(league, "draft", []) or []
    ids = [getattr(p, "playerId", None) for p in picks if getattr(p, "playerId", None)]
    id_map = _players_by_id(league, ids)
    ds = {}
    all_pos = set()
    for p in picks:
        tname = getattr(getattr(p, "team", None), "team_name", "") or ""
        keep = bool(getattr(p, "keeper_status", False))
        bid = float(getattr(p, "bid_amount", 0) or 0)
        pos = ""
        pl = id_map.get(getattr(p, "playerId", None))
        if pl:
            pos = getattr(pl, "position", "") or ""
        rec = ds.setdefault(tname, {"keepers": 0, "bid_total": 0.0, "by_pos": {}})
        if keep:
            rec["keepers"] += 1
        rec["bid_total"] += bid
        if pos:
            rec["by_pos"][pos] = rec["by_pos"].get(pos, 0) + 1
            all_pos.add(pos)

    pos_cols = [f"count_{p}" for p in sorted(all_pos)]

    s = io.StringIO()
    w = csv.writer(s, quoting=csv.QUOTE_NONNUMERIC)
    w.writerow(["rank","team_name","wins","losses","ties","points_for","points_against","keepers","bid_total", *pos_cols])

    # Output in rank order when available, else by wins/PF
    def _sort_key(team_name: str):
        r = st.get(team_name, {}).get("rank") or 999
        return (r, -(st.get(team_name, {}).get("wins", 0)), -(st.get(team_name, {}).get("points_for", 0)))

    for team_name in sorted(set(list(st.keys()) + list(ds.keys())), key=_sort_key):
        srow = st.get(team_name, {"rank": "", "wins": 0, "losses": 0, "ties": 0, "points_for": 0.0, "points_against": 0.0})
        drow = ds.get(team_name, {"keepers": 0, "bid_total": 0.0, "by_pos": {}})
        row = [
            srow.get("rank", ""), team_name, srow.get("wins", 0), srow.get("losses", 0), srow.get("ties", 0), srow.get("points_for", 0.0), srow.get("points_against", 0.0),
            drow.get("keepers", 0), round(drow.get("bid_total", 0.0), 2)
        ]
        row += [drow.get("by_pos", {}).get(col.replace("count_", ""), 0) for col in pos_cols]
        w.writerow(row)
    return s.getvalue()


def rosters_csv_text(league, week=None):
    """Return CSV text of each team's starters and bench for the given week.
    Uses weekly box scores to capture true week-specific slots (starter/bench).
    Columns: team_name,slot,player_name,position,points,week,starter_or_bench
    """
    wk = week or getattr(league, "current_week", 1)
    s = io.StringIO()
    w = csv.writer(s, quoting=csv.QUOTE_NONNUMERIC)
    w.writerow(["team_name","slot","player_name","position","points","week","starter_or_bench"])

    # Iterate matchups to get week-specific lineups
    for bs in league.box_scores(wk):
        for team, lineup in (
            (bs.home_team, bs.home_lineup),
            (bs.away_team, bs.away_lineup),
        ):
            for p in lineup:
                slot = getattr(p, "slot_position", "") or ""
                status = "starter" if slot not in ("BE", "IR") else "bench"
                w.writerow([
                    getattr(team, "team_name", "") or "",
                    slot,
                    getattr(p, "name", "") or "",
                    getattr(p, "position", "") or "",
                    float(getattr(p, "points", 0.0) or 0.0),
                    wk,
                    status,
                ])
    return s.getvalue()


# --------------------
# Combined per-team-per-week CSV: totals + advanced + ranks
# --------------------
def weeklies_combined_csv_text(league, start_week=None, end_week=None, week_range=None) -> str:
    """One wide sheet: per-team-per-week combining totals + advanced + ranks.
    Columns: week,team_name,opponent_team,is_home,points_for,points_against,margin,result,bench_points,bench_max,top_scorer,top_scorer_pos,top_scorer_pts,beat_median,vs_median,week_pf_rank,week_pf_pct
    """
    sw, ew = _parse_week_range(start_week, end_week, week_range, default_end=_current_week(league))
    weeks = _iter_weeks(league, sw, ew)

    s = io.StringIO()
    w = csv.writer(s, quoting=csv.QUOTE_NONNUMERIC)
    w.writerow([
        "week","team_name","opponent_team","is_home","points_for","points_against","margin","result",
        "bench_points","bench_max","top_scorer","top_scorer_pos","top_scorer_pts","beat_median","vs_median",
        "week_pf_rank","week_pf_pct"
    ])

    for wk in weeks:
        # Build weekly PF list for rank/percentile
        pf_list = []
        bs_cache = []
        for bs in league.box_scores(wk):
            hs = float(getattr(bs, "home_score", 0.0) or 0.0)
            as_ = float(getattr(bs, "away_score", 0.0) or 0.0)
            pf_list.extend([hs, as_])
            bs_cache.append(bs)
        if pf_list:
            sorted_pf = sorted(pf_list, reverse=True)
            def _rank(val):
                return sorted_pf.index(val) + 1 if val in sorted_pf else len(sorted_pf)
            def _pct(val):
                # percentile among teams that week, simple rank-based
                rk = _rank(val)
                return round(100.0 * (len(sorted_pf) - rk) / (len(sorted_pf) - 1), 1) if len(sorted_pf) > 1 else 0.0
        else:
            def _rank(val):
                return ""
            def _pct(val):
                return 0.0
        median_pf = statistics.median(pf_list) if pf_list else 0.0

        for bs in bs_cache:
            home, away = _team_name(league, bs.home_team), _team_name(league, bs.away_team)
            hs = float(getattr(bs, "home_score", 0.0) or 0.0)
            as_ = float(getattr(bs, "away_score", 0.0) or 0.0)

            # Home row
            h_bench = _sum_points(bs.home_lineup, starters=False)
            h_bench_max = max([float(getattr(p, "points", 0.0) or 0.0) for p in bs.home_lineup if getattr(p, "slot_position", "") in ("BE", "IR")] or [0.0])
            h_top_name, h_top_pos, h_top_pts = _top_scorer(bs.home_lineup)
            w.writerow([
                wk, home, away, True, round(hs,2), round(as_,2), round(hs-as_,2), _result_letter(hs, as_),
                round(h_bench,2), round(h_bench_max,2), h_top_name, h_top_pos, round(h_top_pts,2),
                bool(hs >= median_pf), round(hs - median_pf, 2), _rank(hs), _pct(hs)
            ])

            # Away row
            a_bench = _sum_points(bs.away_lineup, starters=False)
            a_bench_max = max([float(getattr(p, "points", 0.0) or 0.0) for p in bs.away_lineup if getattr(p, "slot_position", "") in ("BE", "IR")] or [0.0])
            a_top_name, a_top_pos, a_top_pts = _top_scorer(bs.away_lineup)
            w.writerow([
                wk, away, home, False, round(as_,2), round(hs,2), round(as_-hs,2), _result_letter(as_, hs),
                round(a_bench,2), round(a_bench_max,2), a_top_name, a_top_pos, round(a_top_pts,2),
                bool(as_ >= median_pf), round(as_ - median_pf, 2), _rank(as_), _pct(as_)
            ])
    return s.getvalue()
