from types import SimpleNamespace

from src.integrations.stats_merge import fetch_starter_news


class FakeClient:
    def __init__(self):
        self.stats_calls = []
        self.news_calls = []

    def get_player_season_stats_by_team(self, season, team):
        self.stats_calls.append((season, team))
        if team == "BUF":
            return [{"PlayerID": 1, "Name": "Josh Allen", "Position": "QB"}]
        if team == "KC":
            return [{"PlayerID": 2, "Name": "Travis Kelce", "Position": "TE"}]
        return []

    def get_news_by_player_id(self, player_id, limit=None):
        self.news_calls.append((player_id, limit))
        return [{"Title": f"Update {player_id}", "Source": "Wire", "Updated": "2025-01-01", "Url": "http://example", "Content": "Blah"}]


def make_player(name, slot, position, team):
    return SimpleNamespace(
        name=name,
        slot_position=slot,
        position=position,
        proTeam=team,
        projected_points=10.0,
        points=15.0,
    )


class FakeBoxScore:
    def __init__(self):
        self.home_team = SimpleNamespace(team_name="Alpha", team_abbrev="ALP")
        self.away_team = SimpleNamespace(team_name="Beta", team_abbrev="BET")
        self.home_lineup = [
            make_player("Josh Allen", "QB", "QB", "BUF"),
            SimpleNamespace(slot_position="BE", name="Bench Player", position="RB", proTeam="BUF", projected_points=0, points=0),
        ]
        self.away_lineup = [
            make_player("Travis Kelce", "TE", "TE", "KC"),
        ]


class FakeLeague:
    def __init__(self):
        self.current_week = 1

    def box_scores(self, week):
        assert week == 1
        return [FakeBoxScore()]


def test_fetch_starter_news_merges_player_ids(monkeypatch):
    client = FakeClient()
    monkeypatch.setattr("src.integrations.stats_merge.make_client", lambda: client)

    league = FakeLeague()
    rows = fetch_starter_news(league, week=1, season=2025, per_player_limit=2)

    # Should request stats per NFL team and then news per player with provided limit
    assert (2025, "BUF") in client.stats_calls
    assert (2025, "KC") in client.stats_calls
    assert client.news_calls == [(1, 2), (2, 2)]

    # Output rows should include merged identifiers and original fantasy context
    assert {row["sdio_player_id"] for row in rows} == {1, 2}
    alpha_rows = [row for row in rows if row["ff_team"] == "Alpha"]
    assert alpha_rows and alpha_rows[0]["headline"].startswith("Update 1")
    beta_rows = [row for row in rows if row["ff_team"] == "Beta"]
    assert beta_rows and beta_rows[0]["sdio_name"].startswith("Travis")
