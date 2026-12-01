"""Flujo del partido: cómo cambia el juego con el marcador (motor de lectura, paso 2).

Con la narración jugada a jugada se mide cuánto peligro (xG por minuto) genera cada equipo ganando,
empatando y perdiendo, comparado CONSIGO MISMO dentro del mismo partido (así no se confunde «el que va
ganando suele ser mejor» con «ir ganando cambia el juego»). Con esos factores, un simulador minuto a minuto
reparte los goles esperados del partido y responde lo que importa para la lectura: quién marca primero y
cuándo, qué pasa si se adelanta cada uno, cuántas veces se remonta.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import db

ESTADOS = ("per", "emp", "gan")          # -1, 0, +1 desde el punto de vista del equipo
MIN = 95
K_EQUIPO = 900.0                         # minutos «de liga» que pesa la media al estimar el factor de un equipo
# reparto de los goles a lo largo del partido (tramos de 5 minutos; Primera 2015-26, narración jugada a jugada).
# El tramo 45-50 incluye el añadido de la primera parte y el 90-95 el de la segunda.
INTENSIDAD = np.array([0.67, 0.85, 0.88, 0.86, 0.9, 0.9, 0.84, 0.99, 0.94, 1.37, 1.07, 1.06, 1.12, 1.02,
                       1.0, 1.04, 1.15, 1.13, 1.23])


def _base_table() -> pd.DataFrame:
    from . import lectura
    T = lectura.team_match_table()
    return T[(T.detalle == 1)].copy()


def factores_liga(T: pd.DataFrame | None = None, side: str | None = None) -> dict:
    """Factor de xG por minuto en cada estado respecto al empate, medido dentro de cada partido."""
    T = _base_table() if T is None else T
    g = T if side is None else T[T.side == side]
    tot_min = g[["min_per", "min_emp", "min_gan"]].sum(axis=1)
    rate = g.xg / tot_min.replace(0, np.nan)                     # ritmo medio del equipo en ese partido
    out = {}
    for nm in ESTADOS:
        esp = (rate * g[f"min_{nm}"]).sum()
        out[nm] = float(g[f"xg_{nm}"].sum() / esp) if esp > 0 else 1.0
    e = out["emp"]
    return {k: v / e for k, v in out.items()}


def factores_equipo(T: pd.DataFrame, team: str, before, n: int = 38, liga: dict | None = None) -> dict:
    """Factores del equipo (últimos `n` partidos), acercados a los de la liga según los minutos que los sostienen."""
    liga = liga or factores_liga(T)
    g = T[(T.team == team) & (pd.to_datetime(T.date) < pd.Timestamp(before))].sort_values("date").tail(n)
    if g.empty:
        return dict(liga)
    tot_min = g[["min_per", "min_emp", "min_gan"]].sum(axis=1)
    rate = g.xg / tot_min.replace(0, np.nan)
    raw = {}
    for nm in ESTADOS:
        esp = float((rate * g[f"min_{nm}"]).sum())
        obs = float(g[f"xg_{nm}"].sum())
        mins = float(g[f"min_{nm}"].sum())
        # contracción: observado y esperado se mezclan con la liga en proporción a los minutos
        w = mins / (mins + K_EQUIPO)
        raw[nm] = w * (obs / esp if esp > 0 else 1.0) + (1 - w) * liga[nm]
    e = raw["emp"]
    return {k: v / e for k, v in raw.items()}


def simular(lh: float, la: float, fh: dict, fa: dict, n: int = 20000, seed: int = 7,
            desde: int = 0, marcador: tuple[int, int] = (0, 0)) -> dict:
    """Simulación minuto a minuto. Las tasas de cada equipo se multiplican por su factor según el estado del
    marcador; las tasas base se ajustan para que los goles esperados del partido completo sean lh y la."""
    rng = np.random.default_rng(seed)
    bh, ba = lh / MIN, la / MIN

    def run(bh, ba, n_, keep=False):
        gh = np.full(n_, marcador[0]); ga = np.full(n_, marcador[1])
        first = np.zeros(n_, dtype=int); tfirst = np.full(n_, 999)
        if marcador != (0, 0):
            first[:] = 1 if marcador[0] > marcador[1] else (2 if marcador[1] > marcador[0] else 0)
        ht = None
        for t in range(desde, MIN):
            d = np.sign(gh - ga)
            mh = np.where(d > 0, fh["gan"], np.where(d < 0, fh["per"], 1.0))
            ma = np.where(d < 0, fa["gan"], np.where(d > 0, fa["per"], 1.0))
            it = INTENSIDAD[min(t // 5, len(INTENSIDAD) - 1)]
            xh = rng.random(n_) < bh * mh * it
            xa = rng.random(n_) < ba * ma * it
            nf = (first == 0) & (xh | xa)
            first = np.where(nf & xh & ~xa, 1, np.where(nf & xa & ~xh, 2, np.where(nf & xh & xa, rng.integers(1, 3, n_), first)))
            tfirst = np.where(nf, t, tfirst)
            gh = gh + xh; ga = ga + xa
            if t == 45:
                ht = (gh.copy(), ga.copy())
        return gh, ga, first, tfirst, ht

    if desde == 0 and marcador == (0, 0):     # calibrar las tasas base a los goles esperados
        for _ in range(3):
            gh, ga, *_ = run(bh, ba, 6000)
            bh *= lh / max(gh.mean(), 1e-6)
            ba *= la / max(ga.mean(), 1e-6)
    gh, ga, first, tfirst, ht = run(bh, ba, n)
    res = np.sign(gh - ga)
    out = {"p1": float((res > 0).mean()), "px": float((res == 0).mean()), "p2": float((res < 0).mean()),
           "goles_h": float(gh.mean()), "goles_a": float(ga.mean())}
    for k, cond in (("h", first == 1), ("a", first == 2)):
        c = cond.sum()
        out[f"primero_{k}"] = float(cond.mean())
        if c:
            out[f"si_{k}_primero"] = {"1": float((res[cond] > 0).mean()), "X": float((res[cond] == 0).mean()),
                                      "2": float((res[cond] < 0).mean())}
    out["sin_goles"] = float((first == 0).mean())
    out["primer_gol_antes_30"] = float((tfirst < 30).mean())
    out["primer_gol_2a_parte"] = float(((tfirst >= 45) & (tfirst < 999)).mean())
    out["base"] = (bh * MIN, ba * MIN)
    return out


# ---------------------------------------------------------------------------- validación
def backtest(seasons: list[str], equipo: bool = True, verbose: bool = True) -> pd.DataFrame:
    """En los partidos con al menos un gol: con el primer gol y su minuto conocidos, ¿predice mejor el resultado
    final el simulador con efecto del marcador que uno sin él (tasas constantes)? Log-loss del 1X2 final."""
    from . import markets as mk
    from .engine import market_implied
    T = _base_table()
    m = db.load_matches()
    G = db.query("SELECT * FROM pbp_goals")
    gfirst = G.sort_values("minuto").groupby("match_id").head(1).set_index("match_id")
    mi = market_implied(m).dropna().set_index("match_id") if "match_id" in market_implied(m).columns else market_implied(m).dropna()
    sel = m[m.season.isin(seasons) & m.played & m.match_id.isin(gfirst.index) & m.match_id.isin(mi.index)]
    rows = []
    neutro = {"per": 1.0, "emp": 1.0, "gan": 1.0}
    for r in sel.itertuples():
        g = gfirst.loc[r.match_id]
        t0 = int(min(max(g.minuto, 0), MIN - 1)) + 1
        sc = (1, 0) if g.side == "home" else (0, 1)
        x = mi.loc[r.match_id]
        lh, la = mk.fit_lambdas(float(x.mH), float(x.mA), float(x.mO), (1.4, 1.1))
        liga_h, liga_a = factores_liga(T[pd.to_datetime(T.date) < r.date], "home"), factores_liga(T[pd.to_datetime(T.date) < r.date], "away")
        fh = factores_equipo(T, r.home, r.date, liga=liga_h) if equipo else liga_h
        fa = factores_equipo(T, r.away, r.date, liga=liga_a) if equipo else liga_a
        # tasas base del simulador (calibradas al partido completo) y simulación desde el primer gol
        base_e = simular(lh, la, fh, fa, n=4000)["base"]
        base_0 = simular(lh, la, neutro, neutro, n=4000)["base"]
        real = 0 if r.fthg > r.ftag else (1 if r.fthg == r.ftag else 2)
        pe = simular(base_e[0], base_e[1], fh, fa, n=4000, desde=t0, marcador=sc)
        p0 = simular(base_0[0], base_0[1], neutro, neutro, n=4000, desde=t0, marcador=sc)
        le = -np.log(max([pe["p1"], pe["px"], pe["p2"]][real], 1e-4))
        l0 = -np.log(max([p0["p1"], p0["px"], p0["p2"]][real], 1e-4))
        rows.append({"match_id": r.match_id, "minuto": t0, "ll_marcador": le, "ll_constante": l0})
    D = pd.DataFrame(rows)
    if verbose and len(D):
        d = D.ll_marcador - D.ll_constante
        print(f"{len(D)} partidos · log-loss con efecto del marcador {D.ll_marcador.mean():.4f} · sin él {D.ll_constante.mean():.4f} · "
              f"diferencia {d.mean():+.4f} (±{1.96 * d.std() / np.sqrt(len(d)):.4f})")
    return D
