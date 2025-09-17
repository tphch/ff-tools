"""Configuration helpers for league credentials and season context."""
from __future__ import annotations

import os
from datetime import datetime

from dotenv import load_dotenv
from espn_api.football import League

load_dotenv()

SEASON_YEAR = int(os.getenv("SEASON_YEAR") or datetime.now().year)
LEAGUE_ID = os.getenv("LEAGUE_ID")
ESPN_S2 = os.getenv("ESPN_S2")
SWID = os.getenv("SWID")


def _make_league() -> League:
    """Construct a League instance using credentials from the environment."""
    if not LEAGUE_ID or not ESPN_S2 or not SWID:
        raise RuntimeError("Missing LEAGUE_ID/ESPN_S2/SWID in .env")
    return League(
        league_id=int(LEAGUE_ID),
        year=int(SEASON_YEAR),
        espn_s2=ESPN_S2,
        swid=SWID,
    )


__all__ = ["SEASON_YEAR", "LEAGUE_ID", "ESPN_S2", "SWID", "_make_league"]
