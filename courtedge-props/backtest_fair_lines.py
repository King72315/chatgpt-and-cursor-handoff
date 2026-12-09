"""Under-bias check: re-test against FAIR (50/50) lines built from each player's own recent games,
calibrate OVER and UNDER separately, and report side balance."""
import sys, json
import numpy as np, pandas as pd
from scipy import stats as st
from sklearn.isotonic import IsotonicRegression
sys.path.insert(0, "/home/claude")
from props_model import load, team_context, player_features, attach_context, project, STATS, mae

R = json.load(open("/home/claude/backtest_results.json"))["params"]; R["alpha"] = {"points": 0.04, "rebounds": 0.08, "assists": 0.04}
p0, t = load()
p0 = p0.sort_values(["athlete_id", "game_date"]).reset_index(drop=True)
p0["season_gp"] = p0.groupby(["athlete_id", "season"]).cumcount()
m, lg = team_context(t)

# fair line: from the player's previous 15 games only, pick the .5 line whose historical over-rate is closest to 50%
def fair_lines(g, s):
    v = g[s].to_numpy(float)
    out = np.full(len(v), np.nan)
    for i in range(10, len(v)):
        h = v[max(0, i - 15):i]
        med = np.median(h)
        cands = np.unique([np.floor(med) - 0.5, np.floor(med) + 0.5, np.ceil(med) + 0.5])
        cands = cands[cands > 0]
        out[i] = cands[np.argmin([abs((h > c).mean() - 0.5) for c in cands])]
    return out
for s in STATS:
    p0[f"fair_{s}"] = np.concatenate([fair_lines(g, s) for _, g in p0.groupby("athlete_id", sort=False)])

f = attach_context(player_features(p0, R["H_min"], R["H_rate"], R["prior_min"], 0.2), m, lg)
for s in STATS:
    wo, wp = R["w_opp_pace"][s]
    f[f"proj_{s}"] = project(f.copy(), {k: wo for k in STATS}, wp)[f"proj_{s}"]

FLOOR = {"points": 9.5, "rebounds": 3.5, "assists": 2.5}
ELIG = lambda d: (d.n_prior >= 10) & (d.proj_min >= 20) & (d.season_gp >= 10)

def nb_over(mu, line, a):
    r = 1 / a; pp = r / (r + mu)
    return 1 - st.nbinom.cdf(np.floor(line), r, pp)

def picks(D):
    rows = []
    for s in STATS:
        D2 = D[D[f"fair_{s}"] >= FLOOR[s]]
        line = D2[f"fair_{s}"].to_numpy(); y = D2[s].to_numpy()
        pov = nb_over(D2[f"proj_{s}"].to_numpy(), line, R["alpha"][s])
        over = pov >= 0.5
        rows.append(pd.DataFrame({"date": D2.game_date.to_numpy(), "athlete_id": D2.athlete_id.to_numpy(), "player": D2.athlete_display_name.to_numpy(),
            "stat": s, "line": line, "proj": D2[f"proj_{s}"].round(1).to_numpy(), "side": np.where(over, "OVER", "UNDER"),
            "raw_conf": np.where(over, pov, 1 - pov), "actual": y, "win": np.where(over, y > line, y < line).astype(int),
            "under_win": (y < line).astype(int), "over_win": (y > line).astype(int)}))
    return pd.concat(rows, ignore_index=True)

Ptune = picks(f[(f.season == 2026) & (f.season_type == 2) & ELIG(f)])
Ptest = picks(f[(f.season == 2027) & (f.season_type == 2) & ELIG(f)])

# calibrate each stat AND each side separately, on last season only
for s in STATS:
    for side in ("OVER", "UNDER"):
        k = (Ptune.stat == s) & (Ptune.side == side)
        iso = IsotonicRegression(y_min=0.5, y_max=0.85, out_of_bounds="clip").fit(Ptune.loc[k, "raw_conf"], Ptune.loc[k, "win"])
        kt = (Ptest.stat == s) & (Ptest.side == side)
        Ptest.loc[kt, "conf"] = iso.predict(Ptest.loc[kt, "raw_conf"])

res = {"test_days": int(Ptest.date.nunique()), "lanes": {}, "calibration_by_side": [], "daily": {}}
for s in STATS:
    q = Ptest[Ptest.stat == s]
    res["lanes"][s] = {"picks": len(q), "always_under": round(q.under_win.mean(), 3), "always_over": round(q.over_win.mean(), 3),
        "model_hit": round(q.win.mean(), 3), "pct_under_picks": round((q.side == "UNDER").mean(), 3),
        "over_hit": round(q[q.side == "OVER"].win.mean(), 3), "under_hit": round(q[q.side == "UNDER"].win.mean(), 3),
        "conf60_n": int((q.conf >= .6).sum()), "conf60_hit": round(q[q.conf >= .6].win.mean(), 3),
        "conf60_pct_under": round((q[q.conf >= .6].side == "UNDER").mean(), 3)}
Ptest["bucket"] = pd.cut(Ptest.conf, [0.5, 0.55, 0.6, 0.65, 0.86], right=False)
for r in Ptest.groupby(["side", "bucket"], observed=True).agg(n=("win", "size"), hit=("win", "mean"), conf=("conf", "mean")).reset_index().itertuples():
    res["calibration_by_side"].append(f"{r.side:5} {str(r.bucket):12} n={r.n:5} stated={r.conf:.3f} actual={r.hit:.3f}")
board = Ptest.sort_values("conf", ascending=False).drop_duplicates(["date", "athlete_id"])
for N in (4, 10):
    top = board.groupby("date").head(N)
    res["daily"][f"top{N}"] = {"picks": len(top), "hit": round(top.win.mean(), 3), "pct_under": round((top.side == "UNDER").mean(), 3),
        "over_hit": round(top[top.side == "OVER"].win.mean(), 3), "under_hit": round(top[top.side == "UNDER"].win.mean(), 3),
        "by_lane": {k: [int(v["size"]), round(v["mean"], 3)] for k, v in top.groupby("stat").win.agg(["size", "mean"]).iterrows()}}
# projection bias (mean and median) on test
T = f[(f.season == 2027) & (f.season_type == 2) & ELIG(f)]
res["projection_bias"] = {s: {"mean_err": round(float((T[f"proj_{s}"] - T[s]).mean()), 2),
                              "pct_actual_below_proj": round(float((T[s] < T[f"proj_{s}"]).mean()), 3)} for s in STATS}
Ptest.to_csv("/home/claude/test_picks_final.csv", index=False)
print(json.dumps(res, indent=1, default=str))
