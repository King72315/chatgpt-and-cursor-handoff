from __future__ import annotations
from datetime import date
import requests

SCOREBOARD="https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard"
SUMMARY="https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary"

def scoreboard(day: date):
    r=requests.get(SCOREBOARD,params={"dates":day.strftime("%Y%m%d"),"limit":100},timeout=20); r.raise_for_status()
    games=[]
    for e in r.json().get("events",[]):
        c=e["competitions"][0]; teams=c.get("competitors",[])
        if len(teams)!=2: continue
        by={x["homeAway"]:x for x in teams}
        games.append({"game_id":int(e["id"]),"start":e["date"],"status":e["status"]["type"]["state"],
                      "completed":e["status"]["type"].get("completed",False),
                      "home_team_id":int(by["home"]["team"]["id"]),"home":by["home"]["team"]["displayName"],
                      "away_team_id":int(by["away"]["team"]["id"]),"away":by["away"]["team"]["displayName"]})
    return games

def final_players(game_id: int):
    r=requests.get(SUMMARY,params={"event":game_id},timeout=20); r.raise_for_status(); body=r.json()
    rows={}
    labels={"PTS":"points","REB":"rebounds","AST":"assists"}
    for team in body.get("boxscore",{}).get("players",[]):
        for group in team.get("statistics",[]):
            keys=group.get("labels",[])
            for a in group.get("athletes",[]):
                athlete=a.get("athlete",{}); stats=a.get("stats",[])
                if not athlete.get("id") or len(stats)!=len(keys): continue
                row={}
                for k,v in zip(keys,stats):
                    if k in labels:
                        try: row[labels[k]]=int(float(v))
                        except (TypeError,ValueError): pass
                rows[int(athlete["id"])]=row
    return rows
