"""Prueba hacia atrás posible: en Segunda el «probable» de PitchAPI es el once del partido anterior (lastStarting11,
comprobado 8 de 8 equipos el 13/12/2026). Eso se puede reconstruir con nuestra base. Se compara, equipo a equipo y
partido a partido, cuántos titulares de 11 acierta:
  A) el once probable del motor (analysis.Analyzer.once_probable, sin bajas apuntadas: en la previa real además quita
     las bajas conocidas, así que A está algo por debajo de lo que da el motor de verdad);
  B) el once del partido anterior de liga (= PitchAPI en Segunda).
Solo información anterior a cada partido. Lee la base en solo lectura. No escribe nada en el proyecto.
Uso: cd laliga-predictor && python3 <este script> <1|2> <salida.csv>
"""
import sqlite3
import sys
from collections import defaultdict

import pandas as pd

sys.path.insert(0, ".")
from futbol import analysis as A  # noqa: E402

liga, salida = sys.argv[1], sys.argv[2]
db = "data/futbol.db" if liga == "1" else "data/segunda/futbol.db"
con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
ps = pd.read_sql("SELECT * FROM player_stats", con)
tb = pd.read_sql("SELECT * FROM team_box", con)
M = pd.read_sql("SELECT match_id, season, matchday, date, home, away, played FROM matches", con)
M["date"] = pd.to_datetime(M.date)
ps, tb = A.prepare(ps, tb)
P = {k: g for k, g in ps.groupby("match_id")}
TB = {k: g.set_index("side") for k, g in tb.groupby("match_id")}
an = A.Analyzer()
first = M[M.match_id.isin(set(ps.match_id))].date.min()
m = M[(M.date >= first) & M.match_id.isin(set(P))].sort_values(["date", "match_id"])
filas = []
for d, day in m.groupby("date", sort=True):
    for r in day.itertuples():
        pm = P[r.match_id]
        for sd, t in (("home", r.home), ("away", r.away)):
            real = set(pm[(pm.side == sd) & pm.starter].player_id)
            if len(real) < 10:
                continue
            a = an.once_probable(t)
            b = an.last_xi.get(t)
            if len(a) < 11 or not b:
                continue
            gk_real = set(pm[(pm.side == sd) & pm.starter & (pm.pos == "G")].player_id)
            gk_a = {i for i in a if an.pos.get(i) == "G"}
            gk_b = {i for i in b if an.pos.get(i) == "G"}
            filas.append({"match_id": r.match_id, "season": r.season, "matchday": r.matchday, "team": t, "side": sd,
                          "A_motor": len(set(a) & real), "B_ultimo": len(set(b) & real),
                          "A_por": int(bool(gk_a & gk_real)), "B_por": int(bool(gk_b & gk_real))})
    for r in day.itertuples():
        an.update(r.home, r.away, P[r.match_id], TB.get(r.match_id))
F = pd.DataFrame(filas)
F.to_csv(salida, index=False)
F = F[F.season >= "2022-23"]
F["dif"] = F.B_ultimo - F.A_motor
g = F.groupby("season").agg(n=("dif", "size"), A_motor=("A_motor", "mean"), B_ultimo=("B_ultimo", "mean"),
                            dif=("dif", "mean"), sd=("dif", "std"), A9=("A_motor", lambda s: (s >= 9).mean()),
                            B9=("B_ultimo", lambda s: (s >= 9).mean()), A_por=("A_por", "mean"), B_por=("B_por", "mean"))
g["et"] = g.sd / g.n ** 0.5
pd.set_option("display.width", 200)
print(f"Liga {liga}")
print(g.round(3).to_string())
