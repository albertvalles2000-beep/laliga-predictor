"""Aprendizaje a partir de aciertos y fallos.

1. Liquida cada selección predicha con el resultado real (win / lose / void).
2. Calibración por mercado: si en un mercado el modelo dice 70 % y solo acierta el 64 %,
   aprende una corrección (escalado de Platt, regularizado hacia "no corregir") y la aplica
   a las siguientes predicciones de ese mercado.
3. Fiabilidad: para cada mercado y tramo de probabilidad guarda cuántas veces acertó en el
   histórico. Las recomendaciones priorizan lo que históricamente se cumple.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.optimize import minimize

from . import markets as mk

MIN_SAMPLES = 300
REG = 30.0            # fuerza del prior "sin corrección" (en nº de partidos equivalentes)
BUCKET = 0.05
SHRINK_K = 60         # partidos de prior al mezclar acierto histórico con la probabilidad


# ----------------------------------------------------------------------------
# Liquidación vectorizada mediante las máscaras del catálogo
# ----------------------------------------------------------------------------
def _grid_index(grid: str, a: dict):
    vals = a[grid]
    if grid == "goals":
        keys = ("h1", "a1", "h", "a")
        if any(np.isnan(vals[k]) for k in ("h", "a")):
            return None, False
        h, aa = int(vals["h"]), int(vals["a"])
        has_ht = not (np.isnan(vals["h1"]) or np.isnan(vals["a1"]))
        h1, a1 = (int(vals["h1"]), int(vals["a1"])) if has_ht else (0, 0)
        idx = (h1, a1, h - h1, aa - a1)
        if max(idx) > mk.HALF_MAX or min(idx) < 0:
            return "slow", has_ht
        return idx, has_ht
    if grid in mk.PAIR_MAX:
        if np.isnan(vals["h"]) or np.isnan(vals["a"]):
            return None, True
        idx = (min(int(vals["h"]), mk.PAIR_MAX[grid]), min(int(vals["a"]), mk.PAIR_MAX[grid]))
        return idx, True
    if grid == "first":
        if np.isnan(vals["w"]) or np.isnan(vals["t"]):
            return None, True
        return (int(vals["w"]), int(vals["t"]) if vals["w"] > 0 else 0), True
    if np.isnan(vals["t"]):
        return None, True
    top = mk.POSS_MAX if grid == "poss" else mk.TOTAL_MAX[grid]
    return (min(max(int(vals["t"]), 0), top),), True


def settle_match(row) -> dict:
    """{(market, outcome): 'win'|'lose'|'void'} para todo el catálogo de un partido jugado."""
    a = mk.actual_values(row)
    out = {}
    idx_cache = {g: _grid_index(g, a) for g in ("goals", *mk.PAIR_MAX, *mk.TOTAL_MAX, "poss", "first")}
    for m in mk.CATALOG:
        idx, has_ht = idx_cache[m.grid]
        if idx is None or (m.group == "Mitades" and not has_ht):
            continue
        for code, _, _ in m.outcomes:
            if idx == "slow":
                res = mk.settle(m.key, code, a)
            elif m.void is not None and m.masks["__void__"][idx]:
                res = "void"
            else:
                res = "win" if m.masks[code][idx] else "lose"
            if res is not None:
                out[(m.key, code)] = res
    return out


def settle_catalog(cat: pd.DataFrame, matches: pd.DataFrame) -> pd.DataFrame:
    """Añade la columna `result` a filas del catálogo (solo partidos jugados)."""
    played = matches[matches.played & matches.match_id.isin(set(cat.match_id))]
    rows = []
    for r in played.itertuples():
        for (mkey, oc), res in settle_match(r).items():
            rows.append((r.match_id, mkey, oc, res))
    s = pd.DataFrame(rows, columns=["match_id", "market", "outcome", "result"])
    return cat.merge(s, on=["match_id", "market", "outcome"], how="inner")


# ----------------------------------------------------------------------------
# Calibración por mercado (Platt regularizado)
# ----------------------------------------------------------------------------
def _logit(p):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def fit_calibrators(hist: pd.DataFrame, prob_col: str = "prob_raw") -> dict:
    """hist: filas liquidadas. Devuelve {market: (a, b, n)} para mercados binarios."""
    cal = {}
    for m in mk.CATALOG:
        if not m.binary:
            continue
        pos = m.outcomes[0][0]
        g = hist[(hist.market == m.key) & (hist.outcome == pos) & (hist.result != "void")]
        n = len(g)
        if n < MIN_SAMPLES:
            continue
        x = _logit(g[prob_col].to_numpy(float))
        y = (g.result == "win").to_numpy(float)

        def nll(t):
            a, b = t
            z = a * x + b
            p = 1 / (1 + np.exp(-z))
            ll = -(y * np.log(np.clip(p, 1e-12, 1)) + (1 - y) * np.log(np.clip(1 - p, 1e-12, 1))).sum()
            return ll + REG * ((a - 1) ** 2 + b ** 2)

        res = minimize(nll, [1.0, 0.0], method="L-BFGS-B", bounds=[(0.3, 2.0), (-2, 2)])
        cal[m.key] = (float(res.x[0]), float(res.x[1]), n)
    return cal


def apply_calibration(cat: pd.DataFrame, cal: dict) -> pd.DataFrame:
    cat = cat.copy()
    cat["prob"] = cat["prob_raw"]
    for key, (a, b, _) in cal.items():
        m = mk.BY_KEY[key]
        pos, neg = m.outcomes[0][0], m.outcomes[1][0]
        sel = cat.market == key
        if not sel.any():
            continue
        p_pos = cat.loc[sel & (cat.outcome == pos), ["match_id", "prob_raw"]].set_index("match_id").prob_raw
        new = 1 / (1 + np.exp(-(a * _logit(p_pos.to_numpy(float)) + b)))
        new = pd.Series(new, index=p_pos.index)
        ip, ineg = sel & (cat.outcome == pos), sel & (cat.outcome == neg)
        cat.loc[ip, "prob"] = cat.loc[ip, "match_id"].map(new).to_numpy()
        cat.loc[ineg, "prob"] = 1 - cat.loc[ineg, "match_id"].map(new).to_numpy()
    return cat


# ----------------------------------------------------------------------------
# Fiabilidad histórica por mercado y tramo
# ----------------------------------------------------------------------------
def reliability(hist: pd.DataFrame, prob_col: str = "prob") -> pd.DataFrame:
    h = hist[hist.result != "void"].copy()
    h["bucket"] = (h[prob_col] / BUCKET).astype(int).clip(0, int(1 / BUCKET) - 1)
    h["win"] = (h.result == "win").astype(float)
    return h.groupby(["market", "outcome", "bucket"]).agg(n=("win", "size"), hits=("win", "sum"),
                                                          pred=(prob_col, "mean")).reset_index()


def market_quality(hist: pd.DataFrame, prob_col: str = "prob") -> pd.DataFrame:
    """Por mercado: nº, probabilidad media, acierto real, Brier y mejora sobre la frecuencia base."""
    h = hist[hist.result != "void"].copy()
    h["win"] = (h.result == "win").astype(float)
    out = []
    for (key, oc), g in h.groupby(["market", "outcome"]):
        base = g.win.mean()
        brier = ((g[prob_col] - g.win) ** 2).mean()
        brier0 = ((base - g.win) ** 2).mean()
        out.append((key, oc, len(g), g[prob_col].mean(), base, brier, 1 - brier / brier0 if brier0 > 0 else 0.0))
    return pd.DataFrame(out, columns=["market", "outcome", "n", "pred", "real", "brier", "skill"])


def trust_score(cat: pd.DataFrame, rel: pd.DataFrame | None) -> pd.Series:
    """Probabilidad "de confianza": mezcla la probabilidad calibrada con el acierto histórico
    real del mismo mercado en el mismo tramo de probabilidad."""
    p = cat["prob"].to_numpy(float)
    if rel is None or rel.empty:
        return pd.Series(p, index=cat.index)
    b = (cat["prob"] / BUCKET).astype(int).clip(0, int(1 / BUCKET) - 1)
    key = pd.DataFrame({"market": cat.market, "outcome": cat.outcome, "bucket": b})
    j = key.merge(rel, on=["market", "outcome", "bucket"], how="left")
    n = j.n.fillna(0).to_numpy(float)
    hits = j.hits.fillna(0).to_numpy(float)
    return pd.Series((hits + SHRINK_K * p) / (n + SHRINK_K), index=cat.index)
