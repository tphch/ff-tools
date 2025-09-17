from types import SimpleNamespace

import pytest

from src.gui import actions


@pytest.fixture(autouse=True)
def reset_helpers(monkeypatch):
    # Ensure each test has a clean league stub and captures writes
    league = SimpleNamespace(current_week=3)
    monkeypatch.setattr(actions, "_make_league", lambda: league)
    return league


def test_run_season_uses_output_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(actions.cmd, "season_standings_csv_text", lambda league: "csv" )
    written = {}
    monkeypatch.setattr(actions, "_write_text", lambda path, text: written.setdefault(path, text))

    messages = actions.run_season(output_dir=str(tmp_path))

    assert len(messages) == 1
    out_path = next(iter(written))
    assert out_path.startswith(str(tmp_path))
    assert written[out_path] == "csv"


def test_run_weekly_matchups_builds_range(tmp_path, monkeypatch):
    captured = {}

    def fake_weekly(league, start, end, _range):
        captured["start"] = start
        captured["end"] = end
        return "weekly"

    monkeypatch.setattr(actions.cmd, "weekly_matchups_csv_text", fake_weekly)
    monkeypatch.setattr(actions, "_write_text", lambda path, text: None)

    messages = actions.run_weekly_matchups(start_week=1, end_week=2, include_playoffs=False, output_dir=str(tmp_path))

    assert captured == {"start": 1, "end": 2}
    assert any("weekly_matchups" in msg for msg in messages)


def test_run_week_preview_dump_writes_all(tmp_path, monkeypatch):
    monkeypatch.setattr(actions.cmd, "week_preview_matchups_csv_text", lambda league, wk: "match")
    monkeypatch.setattr(actions.cmd, "team_capsules_csv_text", lambda league, wk: "caps")
    monkeypatch.setattr(actions.cmd, "player_spotlights_csv_text", lambda league, wk, starters_only=True: "players")

    writes = []
    monkeypatch.setattr(actions, "_write_text", lambda path, text: writes.append((str(path), text)))

    messages = actions.run_week_preview_dump(week=5, output_dir=str(tmp_path))

    assert len(writes) == 3
    assert all(str(tmp_path) in path for path, _ in writes)
    assert len(messages) == 3


def test_run_dump_condensed_returns_messages(monkeypatch):
    monkeypatch.setattr(actions.cmd, "dump_condensed", lambda league, week, include_h2h, out_dir: [("label", "path")])

    messages = actions.run_dump_condensed(week=4, include_h2h=True, output_dir=None)
    assert messages == ["Wrote label: path"]


def test_run_dump_all_calls_underlying(monkeypatch):
    monkeypatch.setattr(actions.cmd, "dump_all", lambda league, start_week, end_week, week_range, top_n, out_dir: [("weekly", "foo")])

    messages = actions.run_dump_all(start_week=1, end_week=3, include_playoffs=False, top_n=5, output_dir=None)
    assert messages == ["Wrote weekly: foo"]


def test_run_sdio_starter_news_uses_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(actions.cmd, "fetch_starter_news", lambda league, week, season, per_player_limit: [ {"Title": "A"} ])
    monkeypatch.setattr(actions, "_write_text", lambda path, text: None)

    messages = actions.run_sdio_starter_news(week=2, season="2025", limit=1, output_dir=str(tmp_path))
    assert len(messages) == 1
    assert messages[0].startswith("Wrote")
