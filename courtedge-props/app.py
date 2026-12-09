from __future__ import annotations
import os
from datetime import date, datetime, timezone, timedelta
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from data_source import download, health
from espn import scoreboard, final_players
from model_runtime import Runtime
from storage import Store

app=FastAPI(title="CourtEdge Props v1",version="1.0.0")
DATA=os.getenv("DATA_DIR","data"); runtime=Runtime(DATA,"params.json")

def enabled(): return os.getenv("PROPS_ENABLED","false").lower()=="true"

@app.get("/health")
def get_health():
    try: source=health(DATA)
    except Exception as e: source={"ok":False,"reason":str(e)}
    return {"ok":True,"props_enabled":enabled(),"source":source,"winners_isolated":True}

@app.post("/jobs/refresh-data")
def refresh_data():
    download(DATA); return health(DATA)

@app.post("/jobs/build/{day}")
def build(day:date):
    source=health(DATA,day)
    if not source["ok"]: return {"published":False,"status":"Props unavailable: data source stale","reason":source["reason"]}
    if not enabled(): return {"published":False,"status":"PROPS_ENABLED is off","source_health":source}
    store=Store(); old=store.slate(str(day))
    if old:return {"published":False,"status":"already published; immutable","topic":old["topic"]}
    games=scoreboard(day); picks=runtime.board(day,games)
    payload={"version":"courtedge-props-v1","slate_date":str(day),"published_at":datetime.now(timezone.utc).isoformat(),"source_health":source,"games":games,"picks":picks,"top10":[p["pick_id"] for p in picks[:10]],"home_top4":[p["pick_id"] for p in picks[:4]]}
    row=store.publish(str(day),payload); return {"published":True,"topic":row["topic"],"picks":len(picks)}

@app.get("/home/{day}")
def home(day:date):
    store=Store(); slate=store.slate(str(day))
    if not slate:return {"slate_date":str(day),"status":"Props unavailable","top4":[],"top10":[]}
    p=slate["payload"]; by={x["pick_id"]:x for x in p["picks"]}
    return {"slate_date":str(day),"topic":slate["topic"],"top4":[by[x] for x in p["home_top4"]],"top10":[by[x] for x in p["top10"]]}

@app.post("/jobs/grade/{day}")
def grade(day:date):
    store=Store(); slate=store.slate(str(day))
    if not slate: raise HTTPException(404,"slate not found")
    latest={x["pick_id"]:x for x in store.outcomes(str(day))}
    now=datetime.now(timezone.utc); pending=[]
    current_games={g["game_id"]:g for g in scoreboard(day)}
    for pick in slate["payload"]["picks"]:
        old=latest.get(pick["pick_id"]); terminal=old and old["status"] in ("WON","LOST","VOID")
        if terminal: continue
        game=current_games.get(pick["game_id"],next(g for g in slate["payload"]["games"] if g["game_id"]==pick["game_id"]))
        tip=datetime.fromisoformat(game["start"].replace("Z","+00:00"))
        if game["completed"]:
            actual=final_players(game["game_id"]).get(pick["athlete_id"],{}).get(pick["lane"])
            if actual is None: status="AWAITING_RESULT"
            else: status="WON" if (actual>pick["cardi_line"] if pick["side"]=="OVER" else actual<pick["cardi_line"]) else "LOST"
        elif now<tip: status="PENDING"; actual=None
        elif now>tip+timedelta(hours=4): status="AWAITING_RESULT"; actual=None
        else: status="IN_PROGRESS"; actual=None
        if not old or old["status"]!=status:
            pending.append({"slate_date":str(day),"pick_id":pick["pick_id"],"game_id":pick["game_id"],"athlete_id":pick["athlete_id"],"status":status,"actual":actual,"source":"ESPN summary JSON"})
    made=store.outcomes_batch(pending)
    return {"appended":len(made),"events":made}

class BookLine(BaseModel):
    pick_id:str; line:float; book:str|None=None

@app.post("/book-line/{day}")
def book_line(day:date,item:BookLine):
    store=Store(); return store._post("courtedge_prop_book_lines",{"slate_date":str(day),**item.model_dump()})[0]
