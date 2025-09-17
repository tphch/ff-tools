from types import SimpleNamespace

import pytest

from src.clients import sportsdata_client as sdio


class DummyResp:
    def __init__(self, payload):
        self._payload = payload

    def json(self):
        return self._payload


def test_get_news_by_player_id_returns_limited_items(monkeypatch):
    captured = {}

    def fake_get(url, **kwargs):
        captured["url"] = url
        return DummyResp([
            {"Title": "Headline", "Source": "Wire", "Updated": "2025-01-01", "Url": "http://example"},
            {"Title": "Extra"},
        ])

    monkeypatch.setattr(sdio, "_http_get", fake_get)
    client = sdio.SportsDataClient(api_key="KEY", base_url="https://api.test/")

    items = client.get_news_by_player_id(1234, limit=1)

    assert captured["url"].endswith("/NewsByPlayerID/1234")
    assert len(items) == 1
    assert items[0]["Title"] == "Headline"


def test_get_news_by_player_id_requires_identifier(monkeypatch):
    client = sdio.SportsDataClient(api_key="KEY", base_url="https://api.test/")
    with pytest.raises(ValueError):
        client.get_news_by_player_id(0)
