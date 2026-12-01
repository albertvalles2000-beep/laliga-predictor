"""Plantilla de experimento del motor: perfiles rápidos, caché de medias y comparación por periodos.

Uso: copia este fichero al scratchpad, rellena `variante()` y lanza en segundo plano:
    nohup python3 <scratchpad>/exp.py > <scratchpad>/exp.log 2>&1 &
(con LIGA=2 delante para Segunda)."""
import sys
from functools import lru_cache

import numpy as np
import pandas as pd

sys.path.insert(0, "/home/user/laliga-predictor")
from futbol import db, lectura as LE  # noqa: E402

T = LE.team_match_table()
T["date"] = pd.to_datetime(T.date)
M = db.load_matches()
M = M[M.played]
BY = {t: g.sort_values("date") for t, g in T.groupby("team")}
CANALES = [("tiros", "tiros_c"), ("xg", "xg_c"), ("corners", "corners_c"), ("tiros_cabeza", "cabeza_c"),
           ("tiros_abp", "tiros_abp_c"), ("tiros_contra", "tiros_contra_c")]
PERIODOS = {"2022-24": ["2022-23", "2023-24"], "2024-26": ["2024-25", "2025-26"]}


@lru_cache(maxsize=None)
def medias(fecha):
    return LE.league_means(T, fecha)


def perfil(equipo, antes, n=LE.N_PERFIL, vida=LE.HALF_LIFE):
    g = BY.get(equipo)
    if g is None:
        return None
    g = g[g.date < antes].tail(n)
    if len(g) < 5:
        return None
    w = 0.5 ** (np.arange(len(g))[::-1] / vida)
    out = {"n": len(g)}
    for f, c in CANALES + [("posesion", "posesion")]:
        for col in (f, c):
            v = g[col].to_numpy(float)
            ok = ~np.isnan(v)
            out[col] = float(np.sum(v[ok] * w[ok]) / w[ok].sum()) if ok.any() else np.nan
    return out


def base(r, A, B, lm):
    """Lo que hace hoy el motor: cruce con factor de campo."""
    return LE.esperado(A, B, lm, lado="home"), LE.esperado(B, A, lm, lado="away")


def variante(r, A, B, lm):
    """La idea a probar. Devuelve lo mismo que base()."""
    return base(r, A, B, lm)


def evaluar(fn, temporadas):
    err = {f: [] for f, _ in CANALES}
    for r in M[M.season.isin(temporadas)].itertuples():
        d = pd.Timestamp(r.date)
        A, B = perfil(r.home, d), perfil(r.away, d)
        if not A or not B:
            continue
        eh, ea = fn(r, A, B, medias(d))
        real = T[T.match_id == r.match_id].set_index("side")
        for side, E in (("home", eh), ("away", ea)):
            if side not in real.index:
                continue
            for f, _ in CANALES:
                v, x = real.loc[side, f], E.get(f)
                if v == v and x is not None and x == x:
                    err[f].append(abs(v - x))
    return {f: float(np.mean(e)) for f, e in err.items() if e}


if __name__ == "__main__":
    for nombre, temps in PERIODOS.items():
        b, v = evaluar(base, temps), evaluar(variante, temps)
        fila = "  ".join(f"{f} {b[f]:.3f}→{v[f]:.3f} ({100 * (v[f] / b[f] - 1):+.1f} %)" for f in b if f in v)
        print(f"{nombre}: {fila}", flush=True)
