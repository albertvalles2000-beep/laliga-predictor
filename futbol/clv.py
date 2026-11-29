"""¿Tenemos ventaja real sobre el mercado? (CLV, closing line value)

Estar bien calibrado no basta para ganar: el mercado de cierre (Pinnacle) también lo está. Dos pruebas:
  1. Información: cuando el modelo discrepa de la cuota de APERTURA, ¿el cierre se mueve hacia el modelo?
     Pendiente > 0 de (cierre - apertura) sobre (modelo - apertura) = el modelo sabe algo que el mercado
     incorpora después. Se compara también el error (Brier) de modelo, apertura y cierre.
  2. CLV de las recomendaciones con cuota real (1X2 y más/menos 2,5): cuota tomada x probabilidad justa de
     cierre - 1. Media > 0 de forma sostenida = se apuesta mejor que el precio final.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from . import db


def _fair(df: pd.DataFrame, cols: list[str]) -> np.ndarray:
    inv = 1 / df[cols].to_numpy(float)
    return inv / inv.sum(1, keepdims=True)


def information(kind: str = "backtest", model: str = "ml") -> dict:
    """Prueba 1 con las predicciones de 1X2 del modelo (sin mezclar con el mercado)."""
    m = db.load_matches()
    m = m[m.played].dropna(subset=["ps_open_h", "ps_open_d", "ps_open_a", "ps_close_h", "ps_close_d", "ps_close_a"])
    p = db.query("SELECT match_id, outcome, value FROM predictions WHERE kind=? AND model=? AND market='1X2'", (kind, model))
    if p.empty or m.empty:
        return {}
    p = p.pivot_table(index="match_id", columns="outcome", values="value", aggfunc="last")
    d = m.set_index("match_id").join(p, how="inner").dropna(subset=["H", "D", "A"])
    if len(d) < 50:
        return {}
    op = _fair(d, ["ps_open_h", "ps_open_d", "ps_open_a"])
    cl = _fair(d, ["ps_close_h", "ps_close_d", "ps_close_a"])
    md = d[["H", "D", "A"]].to_numpy(float)
    md = md / md.sum(1, keepdims=True)
    y = np.stack([(d.fthg > d.ftag), (d.fthg == d.ftag), (d.fthg < d.ftag)], 1).astype(float)
    brier = lambda P: float(((P - y) ** 2).sum(1).mean())
    x = (md - op)[:, [0, 2]].ravel()       # local y visitante
    mv = (cl - op)[:, [0, 2]].ravel()
    slope = float(np.polyfit(x, mv, 1)[0])
    corr = float(np.corrcoef(x, mv)[0, 1])
    # error típico de la pendiente (aprox.) para saber si es distinta de 0
    resid = mv - slope * x - (mv.mean() - slope * x.mean())
    se = float(np.sqrt((resid ** 2).sum() / (len(x) - 2) / ((x - x.mean()) ** 2).sum()))
    # cuando el modelo discrepa en más de 5 puntos: ¿hacia dónde se movió el cierre?
    big = np.abs(x) > 0.05
    toward = float(np.mean(np.sign(mv[big]) == np.sign(x[big]))) if big.any() else None
    return {"n": int(len(d)), "brier_modelo": brier(md), "brier_apertura": brier(op), "brier_cierre": brier(cl),
            "pendiente": slope, "pendiente_se": se, "correlacion": corr,
            "discrepancias": int(big.sum()), "cierre_hacia_modelo": toward}


def picks_clv(kind: str = "backtest") -> dict:
    """Prueba 2: recomendaciones de 1X2 y más/menos 2,5 con cuota real frente al cierre de Pinnacle."""
    m = db.load_matches().set_index("match_id")
    p = db.query("SELECT ptype, legs FROM picks WHERE kind=?", (kind,))
    if p.empty:
        return {}
    rows = []
    cols = {("1X2", "1"): 0, ("1X2", "X"): 1, ("1X2", "2"): 2}
    for r in p.itertuples():
        for l in json.loads(r.legs):
            key = (l.get("market"), l.get("outcome"))
            if l.get("odds_src") != "real" or l.get("match_id") not in m.index:
                continue
            x = m.loc[l["match_id"]]
            if key in cols:
                c = [x.ps_close_h, x.ps_close_d, x.ps_close_a]
                if any(pd.isna(v) or v <= 1 for v in c):
                    continue
                fair = (1 / np.array(c, float)) / (1 / np.array(c, float)).sum()
                pc = fair[cols[key]]
            elif key[0] == "TOT2.5":
                c = [x.ps_close_o25, x.ps_close_u25]
                if any(pd.isna(v) or v <= 1 for v in c):
                    continue
                fair = (1 / np.array(c, float)) / (1 / np.array(c, float)).sum()
                pc = fair[0 if key[1] == "más" else 1]
            else:
                continue
            rows.append((r.ptype, float(l["odds"]) * pc - 1))
    if not rows:
        return {"n": 0}
    d = pd.DataFrame(rows, columns=["tipo", "clv"])
    return {"n": int(len(d)), "clv_medio": float(d.clv.mean()), "positivos": float((d.clv > 0).mean()),
            "por_tipo": {k: {"n": int(len(g)), "clv": float(g.clv.mean())} for k, g in d.groupby("tipo")}}
