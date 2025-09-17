from types import SimpleNamespace

import pytest

from src.helpers import (
    _current_week,
    _parse_week_range,
    _expand_with_playoffs,
    _week_suffix_for_args,
    _weeks_before,
    _projected_points_from_lineup,
    _week_median_pf,
)


def test_parse_week_range_prefers_range_string():
    assert _parse_week_range(range_str="2-5") == (2, 5)


def test_parse_week_range_sorts_inputs_when_reversed():
    assert _parse_week_range(start_week=6, end_week=2) == (2, 6)


def test_expand_with_playoffs_extends_to_default_playoff_weeks():
    assert _expand_with_playoffs(1, 13, True) == (1, 17)


def test_week_suffix_defaults_to_current_week_when_missing_args():
    league = SimpleNamespace(current_week=7)
    args = SimpleNamespace(start_week=None, end_week=None, weeks=None)
    assert _week_suffix_for_args(args, league) == "w7"


def test_weeks_before_returns_descending_sequence():
    assert _weeks_before(6, 3) == [5, 4, 3]


def test_projected_points_from_lineup_uses_multiple_attribute_fallbacks():
    players = [
        SimpleNamespace(slot_position="QB", projected_points=10.5),
        SimpleNamespace(slot_position="WR", projected_points=None, projected_total_points=4.25),
        SimpleNamespace(slot_position="BE", projected_points=99.0),
        SimpleNamespace(slot_position="RB", projected_points=None, projected=1.25),
    ]
    assert _projected_points_from_lineup(players) == pytest.approx(16.0)


def test_week_median_pf_calculates_combined_scores():
    class FakeBox:
        def __init__(self, home, away):
            self.home_score = home
            self.away_score = away

    class FakeLeague:
        def box_scores(self, week):
            return [FakeBox(100, 90), FakeBox(80, 110)]

    assert _week_median_pf(FakeLeague(), 1) == 95.0


def test_current_week_prefers_current_matchup_period_when_missing():
    league = SimpleNamespace(current_week=None, currentMatchupPeriod=4)
    assert _current_week(league) == 4
