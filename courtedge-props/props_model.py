"""CourtEdge props v1: Points / Rebounds / Assists projections.

Projection = projected minutes x per-minute rate x opponent factor x pace factor
Every feature for a game uses ONLY games played before that game's date.
"""
import sys
import numpy as np
import pandas as pd
from scipy import stats

DATA = sys.argv[1] if len(sys.argv) > 1 else "data"
STATS = ["points", "rebounds", "assists"]
LEAGUE_WINDOW = 15  # team games for opponent/pace form


# ---------------------------------------------------------------- load
def load():
    p = pd.concat([pd.read_parquet(f"{DATA}/player_box_{y}.parquet") for y in (2025, 2026, 2027)], ignore_index=True)
    t = pd.concat([pd.read_parquet(f"{DATA}/team_box_{y}.parquet") for y in (2025, 2026, 2027)], ignore_index=True)
    p["game_date"] = pd.to_datetime(p["game_date"])
    t["game_date"] = pd.to_datetime(t["game_date"])
    p = p[p["season_type"].isin([2, 3])]
    t = t[t["season_type"].isin([2, 3])]
    p = p[(p["did_not_play"] != True) & (p["minutes"].fillna(0) > 0)].copy()
    p["athlete_id"] = p["athlete_id"].astype("int64")
    p["pos"] = p["athlete_position_abbreviation"].fillna("F").str[0].map({"G": "G", "F": "F", "C": "C"}).fillna("F")
    return p, t


# ---------------------------------------------------------------- team context
def team_context(t):
    t = t.copy()
    tov = t["total_turnovers"].fillna(t["turnovers"])
    t["poss"] = t["field_goals_attempted"] - t["offensive_rebounds"] + tov + 0.44 * t["free_throws_attempted"]
    t = t.dropna(subset=["poss"])
    g = t[["game_id", "team_id", "poss", "team_score", "assists", "total_rebounds"]]
    opp = g.rename(columns={"team_id": "opponent_team_id", "poss": "opp_poss", "team_score": "allowed_pts",
                            "assists": "allowed_ast", "total_rebounds": "allowed_reb"})
    m = t[["game_id", "game_date", "team_id", "opponent_team_id"]].merge(g[["game_id", "team_id", "poss"]], on=["game_id", "team_id"])
    m = m.merge(opp, on=["game_id", "opponent_team_id"])
    # "allowed" = what this team's opponents produced against it
    m = m.rename(columns={"allowed_pts": "x_pts", "allowed_ast": "x_ast", "allowed_reb": "x_reb"})
    m["pace"] = (m["poss"] + m["opp_poss"]) / 2
    for s in ["x_pts", "x_ast", "x_reb"]:
        m[s + "_pp"] = m[s] / m["pace"]  # allowed per possession
    m = m.sort_values(["team_id", "game_date"])
    cols = ["pace", "x_pts_pp", "x_ast_pp", "x_reb_pp"]
    roll = m.groupby("team_id")[cols].transform(lambda s: s.shift(1).rolling(LEAGUE_WINDOW, min_periods=5).mean())
    for c in cols:
        m["form_" + c] = roll[c]
    # league reference: trailing mean over all team-games in the last 30 days before date
    daily = m.groupby("game_date")[cols].mean().sort_index()
    lg = daily.rolling("30D").mean().shift(1, freq="D")
    lg = lg.reindex(pd.date_range(daily.index.min(), daily.index.max() + pd.Timedelta(days=1))).ffill()
    lg.columns = ["lg_" + c for c in cols]
    return m, lg


# ---------------------------------------------------------------- player features
def player_features(p, H_min, H_rate, prior_min, carry=1.0):
    p = p.sort_values(["athlete_id", "game_date"]).copy()
    # position prior: per-minute rates from the 2024-25 season (before any test data)
    base = p[p["season"] == 2025]
    prior = {s: (base.groupby("pos")[s].sum() / base.groupby("pos")["minutes"].sum()).to_dict() for s in STATS}

    out = {k: np.full(len(p), np.nan) for k in ["proj_min", "n_prior", "avg_season", "avg_l10", "avg_l5"] + [f"rate_{s}" for s in STATS]}
    for s in STATS:
        out[f"seasonavg_{s}"] = np.full(len(p), np.nan)
        out[f"l10_{s}"] = np.full(len(p), np.nan)
        out[f"l5_{s}"] = np.full(len(p), np.nan)
    idx = 0
    dm = 0.5 ** (1 / H_min)
    dr = 0.5 ** (1 / H_rate)
    for aid, g in p.groupby("athlete_id", sort=False):
        n = len(g)
        mins = g["minutes"].to_numpy(float)
        season = g["season"].to_numpy()
        pos = g["pos"].iloc[-1]
        vals = {s: g[s].to_numpy(float) for s in STATS}
        wm = wsum_m = 0.0
        wr_min = 0.0
        wr = {s: 0.0 for s in STATS}
        for i in range(n):
            j = idx + i
            if i > 0 and season[i] != season[i - 1]:
                # new season: keep only a fraction of last season's evidence
                wm *= carry; wsum_m *= carry; wr_min *= carry
                for s in STATS:
                    wr[s] *= carry
            out["n_prior"][j] = i
            if i > 0:
                out["proj_min"][j] = wm / wsum_m
                for s in STATS:
                    pr = prior[s].get(pos, prior[s]["F"])
                    out[f"rate_{s}"][j] = (wr[s] + pr * prior_min) / (wr_min + prior_min)
                    same = season[:i] == season[i]
                    if same.any():
                        out[f"seasonavg_{s}"][j] = vals[s][:i][same].mean()
                    out[f"l10_{s}"][j] = vals[s][max(0, i - 10):i].mean()
                    out[f"l5_{s}"][j] = vals[s][max(0, i - 5):i].mean()
            # update decayed sums with game i (available for later games)
            wm = wm * dm + mins[i]
            wsum_m = wsum_m * dm + 1
            wr_min = wr_min * dr + mins[i]
            for s in STATS:
                wr[s] = wr[s] * dr + vals[s][i]
        idx += n
    for k, v in out.items():
        p[k] = v
    return p


# ---------------------------------------------------------------- projection
OPP_COL = {"points": "x_pts_pp", "rebounds": "x_reb_pp", "assists": "x_ast_pp"}


def attach_context(p, m, lg):
    team = m[["game_id", "team_id", "form_pace"]].rename(columns={"form_pace": "team_pace"})
    oppf = m[["game_id", "team_id", "form_pace", "form_x_pts_pp", "form_x_ast_pp", "form_x_reb_pp"]].rename(
        columns={"team_id": "opponent_team_id", "form_pace": "opp_pace", "form_x_pts_pp": "opp_x_pts_pp",
                 "form_x_ast_pp": "opp_x_ast_pp", "form_x_reb_pp": "opp_x_reb_pp"})
    p = p.merge(team, on=["game_id", "team_id"], how="left").merge(oppf, on=["game_id", "opponent_team_id"], how="left")
    p = p.merge(lg, left_on="game_date", right_index=True, how="left")
    return p


def project(p, w_opp, w_pace):
    exp_pace = (p["team_pace"] + p["opp_pace"]) / 2
    pace_f = 1 + w_pace * (exp_pace / p["team_pace"] - 1)
    for s in STATS:
        c = OPP_COL[s]
        opp_f = 1 + w_opp[s] * (p["opp_" + c] / p["lg_" + c] - 1)
        p[f"proj_{s}"] = p["proj_min"] * p[f"rate_{s}"] * opp_f.fillna(1) * pace_f.fillna(1)
    return p


def mae(a, b):
    return float(np.mean(np.abs(a - b)))
