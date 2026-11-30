"""Backtest: ¿cuánto hay que aplicar las bajas del once confirmado sobre unas cuotas previas al once?
Variantes: sin ajuste; actual (toda ausencia de un titular habitual, banquillo incluido); banquillo a la mitad;
solo los que no están convocados. Métrica: log-loss del 1X2 con λ ajustadas a las cuotas pre-cierre."""
import json, sys
import numpy as np, pandas as pd
from scipy.stats import poisson
from futbol import db, config, players, bajas, markets as mk
from futbol.engine import market_implied
from futbol.espn import pos_group

m = db.load_matches()
seasons = sys.argv[1].split(",") if len(sys.argv) > 1 else ["2022-23", "2023-24", "2024-25", "2025-26"]
m = m[m.played & m.season.isin(seasons)].sort_values("date")
mi = market_implied(m).dropna()
ps = db.load_table("player_stats")
ps = ps[ps.match_id.isin(set(m.match_id))]
ev = db.load_table("espn_events"); EV = dict(zip(ev.match_id, ev.event_id.astype(str)))
k = np.arange(13); hg, ag = np.indices((13, 13))

def p1x2(lh, la):
    P = np.outer(poisson.pmf(k, lh), poisson.pmf(k, la))
    return P[hg > ag].sum(), P[hg == ag].sum(), P[hg < ag].sum()

starts = ps[ps.starter == 1][["match_id", "team", "player", "pos"]]
order = m[["match_id", "date", "season", "home", "away"]]
team_games = {}
for r in order.itertuples():
    for t in (r.home, r.away):
        team_games.setdefault((t, r.season), []).append(r.match_id)
st_by = starts.groupby(["match_id", "team"])
cache_st = {key: set(g.player) for key, g in st_by}
pos_by = {(r.team, r.player): r.pos for r in starts.itertuples()}

def roster(mid, team):
    eid = EV.get(mid)
    if not eid:
        return None
    f = players.CACHE / f"sum_{eid}.json"
    if not f.exists():
        return None
    d = json.loads(f.read_text(encoding="utf-8"))
    for r in d.get("rosters", []):
        from futbol.teams import canonical
        if canonical(r["team"]["displayName"]) == team:
            return {p["athlete"]["displayName"]: bool(p.get("starter")) for p in r.get("roster", [])}
    return None

rows = []
for r in order.itertuples():
    if r.match_id not in mi.index:
        continue
    mm = mi.loc[r.match_id]
    out = {}
    ok = True
    for side, t in (("h", r.home), ("a", r.away)):
        g = team_games[(t, r.season)]
        i = g.index(r.match_id)
        prev = [x for x in g[max(0, i - 10):i] if (x, t) in cache_st]
        if len(prev) < 5:
            ok = False; break
        cnt = {}
        for x in prev:
            for pl in cache_st[(x, t)]:
                cnt[pl] = cnt.get(pl, 0) + 1
        xi = cache_st.get((r.match_id, t))
        ro = roster(r.match_id, t)
        if not xi or ro is None:
            ok = False; break
        miss = []
        for pl, c in cnt.items():
            rate = c / len(prev)
            if rate >= 0.6 and pl not in xi:
                pg = pos_group(pos_by.get((t, pl)))
                imp = "clave" if (rate >= 0.85 or pg == "POR") else "titular"
                miss.append((pg, imp, pl in ro))   # en la convocatoria (banquillo) o no
        out[side] = miss
    if not ok:
        continue
    res = 0 if r.match_id and m.loc[m.match_id == r.match_id].iloc[0].fthg > m.loc[m.match_id == r.match_id].iloc[0].ftag else None
    x = m.loc[m.match_id == r.match_id].iloc[0]
    res = 0 if x.fthg > x.ftag else (1 if x.fthg == x.ftag else 2)
    rows.append((r.match_id, r.season, mm.mH, mm.mD, mm.mA, mm.mO, out["h"], out["a"], res))
print("partidos:", len(rows))

def mult(miss_h, miss_a, wb):
    own = {"h": 0.0, "a": 0.0}; opp = {"h": 0.0, "a": 0.0}
    for side, miss in (("h", miss_h), ("a", miss_a)):
        for pg, imp, banq in miss:
            if pg not in ("POR", "DEF", "MED", "DEL"):
                continue
            o, rr = bajas.IMPACT[(pg, imp)]
            w = wb if banq else 1.0
            own[side] += w * o; opp[side] += w * rr
    clip = lambda v: max(-bajas.CAP, min(bajas.CAP, v))
    return 1 + clip(own["h"] + opp["a"]), 1 + clip(own["a"] + opp["h"])

variants = {"sin ajuste": None, "actual (banquillo = baja)": 1.0, "banquillo a la mitad": 0.5, "banquillo no cuenta": 0.0}
ll = {v: [] for v in variants}
n_aff = 0
for mid, season, pH, pD, pA, pO, mh_, ma_, res in rows:
    lh, la = mk.fit_lambdas(pH, pA, pO, (1.4, 1.1))
    if mh_ or ma_:
        n_aff += 1
    for v, wb in variants.items():
        if wb is None:
            p = p1x2(lh, la)
        else:
            a, b = mult(mh_, ma_, wb)
            p = p1x2(lh * a, la * b)
        p = np.array(p) / sum(p)
        ll[v].append(-np.log(max(p[res], 1e-9)))
print(f"{config.LEAGUE_SHORT}: {len(rows)} partidos ({n_aff} con algún titular habitual fuera del once)")
base = np.array(ll["sin ajuste"])
for v in variants:
    a = np.array(ll[v]); d = a - base
    se = d.std() / np.sqrt(len(d)) if d.std() > 0 else 0
    print(f"  {v:28s} log-loss {a.mean():.5f}  diferencia {d.mean():+.5f} (±{1.96*se:.5f})")
