from __future__ import annotations
import json
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import stats as st
from sklearn.isotonic import IsotonicRegression
from props_model import load, team_context, player_features, attach_context, project, STATS

FLOOR={"points":9.5,"rebounds":3.5,"assists":2.5}

def fair_line(values):
    h=np.asarray(values[-15:],dtype=float); med=np.median(h)
    c=np.unique([np.floor(med)-.5,np.floor(med)+.5,np.ceil(med)+.5]); c=c[c>0]
    return float(c[np.argmin([abs((h>x).mean()-.5) for x in c])])

def nb_over(mu,line,alpha):
    r=1/alpha; pp=r/(r+mu); return float(1-st.nbinom.cdf(np.floor(line),r,pp))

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
        self.p,self.t,self.m,self.lg,self.f=p,t,m,lg,f
        self.cal=self._calibrators(f)
        self._ready=True

    def _calibrators(self,f):
        rows=[]
        tune=f[(f.season==2026)&(f.season_type==2)&(f.n_prior>=10)&(f.proj_min>=20)&(f.season_gp>=10)]
        for aid,g in tune.groupby("athlete_id",sort=False):
            for ix,r in g.iterrows():
                hist=self.p[(self.p.athlete_id==aid)&(self.p.game_date<r.game_date)]
                for s in STATS:
                    if len(hist)<10: continue
                    line=fair_line(hist[s].to_numpy())
                    if line<FLOOR[s]: continue
                    pov=nb_over(r[f"proj_{s}"],line,self.params["skew_alpha_negative_binomial"][s]); side="OVER" if pov>=.5 else "UNDER"
                    win=(r[s]>line) if side=="OVER" else (r[s]<line)
                    rows.append((s,side,max(pov,1-pov),int(win)))
        d=pd.DataFrame(rows,columns=["lane","side","raw","win"]); out={}
        for lane in STATS:
            for side in ("OVER","UNDER"):
                q=d[(d.lane==lane)&(d.side==side)]
                out[(lane,side)]=IsotonicRegression(y_min=.5,y_max=.85,out_of_bounds="clip").fit(q.raw,q.win)
        return out

    def board(self,day,games):
        if not self._ready:self.prepare()
        latest=self.p.sort_values("game_date").groupby("athlete_id").tail(1)
        season_counts=self.p[self.p.season==2027].groupby("athlete_id").size()
        contexts=self.m.sort_values("game_date").groupby("team_id").tail(1).set_index("team_id")
        lg=self.lg.iloc[-1]; picks=[]
        for game in games:
            for team_id,opp_id,opp_name in ((game["home_team_id"],game["away_team_id"],game["away"]),(game["away_team_id"],game["home_team_id"],game["home"])):
                roster=latest[latest.team_id==team_id]
                if team_id not in contexts.index or opp_id not in contexts.index: continue
                tc,oc=contexts.loc[team_id],contexts.loc[opp_id]
                exp_pace=(tc.form_pace+oc.form_pace)/2
                for r in roster.itertuples():
                    hist=self.f[(self.f.athlete_id==r.athlete_id)].sort_values("game_date")
                    last=hist.iloc[-1]
                    if len(hist)<10 or season_counts.get(r.athlete_id,0)<10 or last.proj_min<20: continue
                    choices=[]
                    for lane in STATS:
                        line=fair_line(hist[lane].to_numpy())
                        if line<FLOOR[lane]: continue
                        c={"points":"x_pts_pp","rebounds":"x_reb_pp","assists":"x_ast_pp"}[lane]
                        opp_ratio=oc[f"form_{c}"]/lg[f"lg_{c}"]
                        opp_factor=1+self.params["opponent_weight"][lane]*(opp_ratio-1)
                        pace_ratio=exp_pace/tc.form_pace
                        pace_factor=1+self.params["pace_weight"][lane]*(pace_ratio-1)
                        mu=float(last.proj_min*last[f"rate_{lane}"]*opp_factor*pace_factor)
                        pov=nb_over(mu,line,self.params["skew_alpha_negative_binomial"][lane]); side="OVER" if pov>=.5 else "UNDER"
                        raw=max(pov,1-pov); conf=float(self.cal[(lane,side)].predict([raw])[0])
                        if lane=="points" and conf<.60: continue
                        recent_min=float(hist.tail(5).minutes.mean()); changes={"minutes":last.proj_min/recent_min-1 if recent_min else 0,"opponent":opp_factor-1,"pace":pace_factor-1}
                        drivers=[]
                        for key,val in sorted(changes.items(),key=lambda x:abs(x[1]),reverse=True)[:2]:
                            drivers.append(f"{key} {'up' if val>=0 else 'down'} {abs(val)*100:.0f}%")
                        choices.append({"lane":lane,"projection":round(mu),"cardi_line":line,"side":side,"confidence":round(conf,4),"drivers":drivers})
                    if choices:
                        best=max(choices,key=lambda x:x["confidence"])
                        picks.append({"pick_id":f"{day}:{game['game_id']}:{int(r.athlete_id)}:{best['lane']}","game_id":game["game_id"],"athlete_id":int(r.athlete_id),"player":r.athlete_display_name,"team_id":team_id,"opponent_team_id":opp_id,"opponent":opp_name,"tip_time":game["start"],"status":"PENDING",**best})
        return sorted(picks,key=lambda x:x["confidence"],reverse=True)
