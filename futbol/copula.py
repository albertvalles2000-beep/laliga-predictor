"""Dependencia entre las estadísticas de un mismo partido (cópula gaussiana).

Las líneas de córners, tarjetas, tiros y faltas se calculaban como independientes de los goles y entre sí.
En el histórico no lo son (p. ej. si un equipo tira más de lo esperado, también saca más córners). Aquí se
estima la correlación de los residuos estandarizados (real frente a esperado, partido a partido, con el
pronóstico previo del backtest) y se simula el partido con esa dependencia para la probabilidad conjunta
de las combinadas del mismo partido.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
from scipy.stats import nbinom, norm, poisson

from . import config, db

VARS = ["h1", "a1", "h2", "a2", "hc", "ac", "hcards", "acards", "hst", "ast", "hs", "as", "fouls"]
PATH = config.DATA_DIR / "copula.json"


def _pit(x, cdf_lo, cdf_hi, rng):
    """PIT aleatorizado para variables discretas -> normal estándar."""
    u = cdf_lo + rng.random(len(x)) * (cdf_hi - cdf_lo)
    return norm.ppf(np.clip(u, 1e-6, 1 - 1e-6))


def fit(first_season: int | None = None) -> dict:
    first_season = config.FIRST_BACKTEST_SEASON if first_season is None else first_season
    m = db.load_matches()
    m = m[m.played & (m.season.str[:4].astype(int) >= first_season)].set_index("match_id")
    cat = db.query("SELECT match_id, market, outcome, prob_raw FROM catalog WHERE kind='backtest' AND outcome='menos' "
                   "AND market IN ('L_TOT0.5','V_TOT0.5','H1_TOT0.5')")
    w = cat.pivot_table(index="match_id", columns="market", values="prob_raw", aggfunc="first")
    pe = db.query("SELECT match_id, market, outcome, value FROM predictions WHERE kind='backtest' AND model='blend' AND market IN ('EXP','DISP')")
    E = pe[pe.market == "EXP"].pivot_table(index="match_id", columns="outcome", values="value", aggfunc="last")
    D = pe[pe.market == "DISP"].pivot_table(index="match_id", columns="outcome", values="value", aggfunc="last")
    d = m.join(w, how="inner").join(E.add_prefix("e_"), how="inner").join(D.add_prefix("d_"), how="left")
    d = d.dropna(subset=["L_TOT0.5", "V_TOT0.5", "H1_TOT0.5", "hthg", "htag"])
    lh, la = -np.log(d["L_TOT0.5"].clip(1e-9)), -np.log(d["V_TOT0.5"].clip(1e-9))
    f = (-np.log(d["H1_TOT0.5"].clip(1e-9)) / (lh + la)).clip(0.3, 0.6)
    rng = np.random.default_rng(0)
    Z = {}
    obs = {"h1": d.hthg, "a1": d.htag, "h2": d.fthg - d.hthg, "a2": d.ftag - d.htag}
    mus = {"h1": lh * f, "a1": la * f, "h2": lh * (1 - f), "a2": la * (1 - f)}
    for k in ("h1", "a1", "h2", "a2"):
        x, mu = obs[k].to_numpy(float), mus[k].to_numpy(float)
        Z[k] = _pit(x, poisson.cdf(x - 1, mu), poisson.cdf(x, mu), rng)
    real = {"hc": d.hc, "ac": d.ac, "hcards": d.hy + d.hr.fillna(0), "acards": d.ay + d.ar.fillna(0),
            "hst": d.hst, "ast": d.ast, "hs": d.hs, "as": d.as_, "fouls": d.hf + d.af}
    for k, x in real.items():
        if f"e_{k}" not in d:
            continue
        mu = d[f"e_{k}"].to_numpy(float)
        al = d.get(f"d_{k}", pd.Series(0.0, index=d.index)).fillna(0).to_numpy(float)
        xv = x.to_numpy(float)
        n = 1 / np.maximum(al, 1e-4)
        p = n / (n + mu)
        Z[k] = _pit(xv, nbinom.cdf(xv - 1, n, p), nbinom.cdf(xv, n, p), rng)
    Zdf = pd.DataFrame(Z).replace([np.inf, -np.inf], np.nan).dropna()
    C = Zdf[[v for v in VARS if v in Zdf]].corr().round(3)
    out = {"vars": list(C.columns), "corr": C.values.tolist(), "n": int(len(Zdf))}
    PATH.write_text(json.dumps(out), encoding="utf-8")
    return out


_CACHE = {}


def load() -> dict | None:
    if "c" not in _CACHE:
        _CACHE["c"] = json.loads(PATH.read_text(encoding="utf-8")) if PATH.exists() else None
    return _CACHE["c"]


def simulate(lh: float, la: float, fh: float, fa: float, stats: dict, n: int = 20000, seed: int = 0) -> dict | None:
    """Muestras conjuntas del partido con la dependencia estimada. Devuelve rejillas como las del catálogo:
    {"goals": {h, a, h1, a1}, "corners": {h, a}, "cards": {h, a}, "sot": {h, a}, "shots": {h, a}, "fouls": {t}}."""
    C = load()
    if not C or not (lh == lh and la == la):
        return None
    vars_ = C["vars"]
    R = np.array(C["corr"], float)
    try:
        L = np.linalg.cholesky(R + 1e-6 * np.eye(len(R)))
    except np.linalg.LinAlgError:
        return None
    rng = np.random.default_rng(seed)
    U = norm.cdf(rng.standard_normal((n, len(vars_))) @ L.T)
    col = {v: U[:, i] for i, v in enumerate(vars_)}
    out = {}
    mus = {"h1": lh * fh, "a1": la * fa, "h2": lh * (1 - fh), "a2": la * (1 - fa)}
    g = {k: poisson.ppf(col[k], mus[k]) for k in ("h1", "a1", "h2", "a2")}
    out["goals"] = {"h": g["h1"] + g["h2"], "a": g["a1"] + g["a2"], "h1": g["h1"], "a1": g["a1"]}

    def nb(k):
        if k not in stats or k not in col:
            return None
        mu, al = stats[k]
        al = max(float(al) if al == al else 0.0, 1e-4)
        nn = 1 / al
        return nbinom.ppf(col[k], nn, nn / (nn + float(mu)))
    for grid, (a, b) in {"corners": ("hc", "ac"), "cards": ("hcards", "acards"), "sot": ("hst", "ast"), "shots": ("hs", "as")}.items():
        x, y = nb(a), nb(b)
        if x is not None and y is not None:
            out[grid] = {"h": x, "a": y}
    fo = nb("fouls")
    if fo is not None:
        out["fouls"] = {"t": fo}
    return out
