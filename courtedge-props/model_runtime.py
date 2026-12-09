from __future__ import annotations
import json
import numpy as np
import pandas as pd
from props_model import load, team_context, player_features, attach_context, project, STATS
from guards import evaluate

class Runtime:
    def __init__(self,data_dir="data",params_path="params.json"):
        self.data_dir=data_dir; self.params=json.load(open(params_path)); self._ready=False

    def prepare(self):
        import props_model
        props_model.DATA=self.data_dir
        p,t=load(); p=p.sort_values(["athlete_id","game_date"]).reset_index(drop=True)
        p["season_gp"]=p.groupby(["athlete_id","season"]).cumcount()
        m,lg=team_context(t)
        f=attach_context(player_features(p,5,20,60,.2),m,lg)
        for s in STATS:
            wo=self.params["opponent_weight"][s]; wp=self.params["pace_weight"][s]
            f[f"proj_{s}"]=project(f.copy(),{k:wo for k in STATS},wp)[f"proj_{s}"]
        self.p,self.t,self.m,self.lg,self.f=p,t,m,lg,f; self._ready=True

    def board(self,day,games,book_lines,availability):
        if not self._ready:self.prepare()
        latest=self.p.sort_values("game_date").groupby("athlete_id").tail(1)
        season_counts=self.p[self.p.season==2027].groupby("athlete_id").size()
        contexts=self.m.sort_values("game_date").groupby("team_id").tail(1).set_index("team_id")
        lg=self.lg.iloc[-1]; picks=[]; rejected=[]
        for game in games:
            for team_id,opp_id,opp_name in ((game["home_team_id"],game["away_team_id"],game["away"]),(game["away_team_id"],game["home_team_id"],game["home"])):
                roster=latest[latest.team_id==team_id]
                if team_id not in contexts.index or opp_id not in contexts.index: continue
                tc,oc=contexts.loc[team_id],contexts.loc[opp_id]
                exp_pace=(tc.form_pace+oc.form_pace)/2
                for r in roster.itertuples():
                    hist=self.f[self.f.athlete_id==r.athlete_id].sort_values("game_date")
                    last=hist.iloc[-1]
                    if len(hist)<10 or season_counts.get(r.athlete_id,0)<10 or last.proj_min<20: continue
                    choices=[]
                    for lane in STATS:
                        key=f"{day}:{game['game_id']}:{int(r.athlete_id)}:{lane}"
                        c={"points":"x_pts_pp","rebounds":"x_reb_pp","assists":"x_ast_pp"}[lane]
                        opp_ratio=oc[f"form_{c}"]/lg[f"lg_{c}"]
                        opp_factor=1+self.params["opponent_weight"][lane]*(opp_ratio-1)
                        pace_ratio=exp_pace/tc.form_pace
                        pace_factor=1+self.params["pace_weight"][lane]*(pace_ratio-1)
                        mu=float(last.proj_min*last[f"rate_{lane}"]*opp_factor*pace_factor)
                        history_sd=float(hist.tail(20)[lane].std()) if len(hist.tail(20))>1 else None
                        gate=evaluate(lane,mu,book_lines.get(key),availability.get(int(r.athlete_id)),game["start"],history_sd)
                        if not gate["publishable"]:
                            rejected.append({"pick_id":key,"player":r.athlete_display_name,"lane":lane,"reasons":gate["reasons"]}); continue
                        recent_min=float(hist.tail(5).minutes.mean())
                        changes={"minutes":last.proj_min/recent_min-1 if recent_min else 0,"opponent":opp_factor-1,"pace":pace_factor-1}
                        drivers=[f"{k} {'up' if v>=0 else 'down'} {abs(v)*100:.0f}%" for k,v in sorted(changes.items(),key=lambda x:abs(x[1]),reverse=True)[:2]]
                        line=book_lines[key]
                        choices.append({"lane":lane,"projection":round(mu),"projection_raw":round(mu,3),"line":float(line["line"]),
                                        "cardi_line":float(line["line"]),"line_source":str(line["book"]).lower(),
                                        "line_captured_at":line["recorded_at"],"side":gate["side"],"edge":gate["edge"],
                                        "confidence":gate["confidence"],"top4_eligible":gate["top4_eligible"],"drivers":drivers})
                    if choices:
                        best=max(choices,key=lambda x:(x["confidence"],x["edge"]))
                        picks.append({"pick_id":f"{day}:{game['game_id']}:{int(r.athlete_id)}:{best['lane']}","game_id":game["game_id"],
                                      "athlete_id":int(r.athlete_id),"player":r.athlete_display_name,"team_id":team_id,
                                      "opponent_team_id":opp_id,"opponent":opp_name,"tip_time":game["start"],"status":"PENDING",**best})
        picks=sorted(picks,key=lambda x:(x["confidence"],x["edge"]),reverse=True)
        return picks,rejected
