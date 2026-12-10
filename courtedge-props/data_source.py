from __future__ import annotations
import os
from pathlib import Path
from datetime import date, timedelta
import pandas as pd
import requests

BASE = "https://github.com/sportsdataverse/sportsdataverse-data/releases/download"
REQUIRED_PLAYER = {"game_id","season","season_type","game_date","athlete_id","athlete_display_name","team_id","opponent_team_id","minutes","points","rebounds","assists","did_not_play","athlete_position_abbreviation"}
REQUIRED_TEAM = {"game_id","season","season_type","game_date","team_id","opponent_team_id","field_goals_attempted","offensive_rebounds","free_throws_attempted","assists","total_rebounds"}

def download(data_dir: str, seasons=(2025, 2026, 2027)):
    root=Path(data_dir); root.mkdir(parents=True, exist_ok=True)
    for season in seasons:
        for kind,tag in (("player","espn_nba_player_boxscores"),("team","espn_nba_team_boxscores")):
            target=root/f"{kind}_box_{season}.parquet"
            url=f"{BASE}/{tag}/{kind}_box_{season}.parquet"
            tmp=target.with_suffix(".tmp")
            with requests.get(url,stream=True,timeout=120) as r:
                r.raise_for_status()
                with open(tmp,"wb") as f:
                    for chunk in r.iter_content(1024*1024): f.write(chunk)
            os.replace(tmp,target)

def health(data_dir: str, today: date|None=None):
    today=today or date.today(); root=Path(data_dir)
    p=pd.read_parquet(root/"player_box_2027.parquet")
    t=pd.read_parquet(root/"team_box_2027.parquet")
    missing={"player":sorted(REQUIRED_PLAYER-set(p.columns)),"team":sorted(REQUIRED_TEAM-set(t.columns))}
    latest=max(pd.to_datetime(p.game_date).dt.date.max(),pd.to_datetime(t.game_date).dt.date.max())
    sane=len(p)>=1000 and len(t)>=100
    fresh=latest>=today-timedelta(days=1)
    ok=not missing["player"] and not missing["team"] and sane and fresh
    reason=None if ok else f"data source stale: latest={latest}, player_rows={len(p)}, team_rows={len(t)}, missing={missing}"
    return {"ok":ok,"latest_game_date":str(latest),"player_rows":len(p),"team_rows":len(t),"missing":missing,"reason":reason}
