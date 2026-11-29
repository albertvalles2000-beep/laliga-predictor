"""Recomendaciones de apuesta.

- SEGUROS: por partido, las selecciones con mayor probabilidad de cumplirse, en las que el
  modelo además ha demostrado ser fiable en el histórico (y con cuota que merezca la pena).
- COMBINADAS: combinan selecciones seguras de partidos distintos hasta una cuota total en el
  rango pedido (por defecto 2-4), maximizando la probabilidad de acertar.
- VALOR: apuestas simples con cuota real del mercado en el rango, donde nuestra probabilidad
  supera a la implícita en la cuota (valor esperado positivo).

Cuotas: si hay cuota real (1X2, más/menos 2,5, hándicap asiático) se usa; si no, se estima
como cuota justa menos un margen típico de casa. Siempre se muestra la CUOTA MÍNIMA (justa):
por debajo de ella, la apuesta no compensa.
"""
from __future__ import annotations

import itertools
import json
import re

import numpy as np
import pandas as pd

from . import markets as mk
from .learning import trust_score

MARGIN = {"main": 0.05, "prop": 0.08}
SAFE_MIN, SAFE_MAX = 0.60, 0.93      # rango de probabilidad para "seguros"
MIN_LEG_ODDS = 1.15                  # cuota mínima de una pata (por debajo no aporta)
VALUE_EDGE = 0.04                    # valor esperado mínimo para recomendar una simple


def family(key: str) -> str:
    """Familia de mercado (sin línea), para no recomendar dos veces lo mismo con otra línea."""
    return re.sub(r"[-+]?\d+(\.\d+)?$", "", key)


def real_odds(market: str, outcome: str, m) -> float | None:
    table = {("1X2", "1"): "bet_h", ("1X2", "X"): "bet_d", ("1X2", "2"): "bet_a",
             ("TOT2.5", "más"): "bet_o25", ("TOT2.5", "menos"): "bet_u25"}
    col = table.get((market, outcome))
    if col and m is not None:
        v = getattr(m, col, None)
        if v is not None and not pd.isna(v) and v > 1:
            return float(v)
    return None


def est_odds(market: str, p: float) -> float:
    return 1 / (max(p, 1e-6) * (1 + MARGIN[mk.BY_KEY[market].tier]))


def enrich(cat: pd.DataFrame, matches: pd.DataFrame, rel: pd.DataFrame | None) -> pd.DataFrame:
    c = cat[~cat.market.str.startswith("_")].copy()
    c["trust"] = trust_score(c, rel).to_numpy()
    info = matches.set_index("match_id")
    rows = []
    for r in c.itertuples():
        m = info.loc[r.match_id] if r.match_id in info.index else None
        ro = real_odds(r.market, r.outcome, m)
        rows.append((ro if ro else est_odds(r.market, r.prob), "real" if ro else "estimada"))
    c["odds"], c["odds_src"] = zip(*rows) if rows else ([], [])
    c["fair"] = 1 / c["prob"].clip(lower=1e-6)
    return c


def safest(c: pd.DataFrame, per_match: int = 6) -> pd.DataFrame:
    s = c[(c.prob >= SAFE_MIN) & (c.prob <= SAFE_MAX) & (c.odds >= MIN_LEG_ODDS)].copy()
    s = s[[mk.bettable(a, b) for a, b in zip(s.market, s.outcome)]]
    s["event"] = [mk.EVENT_ID[(a, b)] for a, b in zip(s.market, s.outcome)]
    s["main"] = [mk.BY_KEY[a].tier == "main" for a in s.market]
    s = s.sort_values(["main"], ascending=False, kind="stable").drop_duplicates(["match_id", "event"])
    s["family"] = s.market.map(family)
    # Se ordena por la probabilidad CALIBRADA: es la que el backtest demuestra sin sesgo
    # (ordenar por el acierto histórico del tramo introducía "maldición del ganador").
    s = s.sort_values("prob", ascending=False)
    s = s.drop_duplicates(["match_id", "family"])
    return s.groupby("match_id").head(per_match).reset_index(drop=True)


BANDS = [(0.80, 0.93), (0.70, 0.80), (0.60, 0.70), (0.50, 0.60)]


def combo_pool(c: pd.DataFrame) -> pd.DataFrame:
    """Candidatas para combinadas: por partido, la mejor selección de cada tramo de probabilidad
    (así el buscador puede elegir pocas patas de más cuota o más patas de menos cuota).
    Se prefieren mercados principales (menos margen de la casa) y con cuota real."""
    s = c[(c.prob >= BANDS[-1][0]) & (c.prob <= BANDS[0][1]) & (c.odds >= MIN_LEG_ODDS)].copy()
    s = s[[mk.bettable(a, b) for a, b in zip(s.market, s.outcome)]]
    s["event"] = [mk.EVENT_ID[(a, b)] for a, b in zip(s.market, s.outcome)]
    s["main"] = [mk.BY_KEY[a].tier == "main" for a in s.market]
    s["band"] = np.digitize(s.prob, [b[0] for b in reversed(BANDS)])
    # dentro de cada tramo: mayor probabilidad por unidad de cuota (menos margen) primero
    s["eff"] = s.prob * s.odds
    s = s.sort_values(["eff", "prob"], ascending=False).drop_duplicates(["match_id", "event"])
    return s.groupby(["match_id", "band"]).head(1).reset_index(drop=True)


def combos(pool: pd.DataFrame, lo: float = 2.0, hi: float = 4.0, n: int = 3,
           per_match: int = 4, max_legs: int = 4) -> list[dict]:
    """Busca combinadas (una pata por partido) con cuota total en [lo, hi] y máxima probabilidad."""
    cands = {mid: g.sort_values("prob", ascending=False).head(per_match).to_dict("records")
             for mid, g in pool.groupby("match_id")}
    mids = sorted(cands, key=lambda k: -cands[k][0]["prob"])[:12]
    found = []

    def dfs(i, legs, odds, logp):
        if lo <= odds <= hi and len(legs) >= 2:
            # desempate por fiabilidad histórica del mercado (no altera la probabilidad mostrada)
            tie = sum(np.log(max(l.get("trust", l["prob"]), 1e-6)) for l in legs)
            found.append((logp + 0.01 * tie, list(legs), odds))
        if i == len(mids) or len(legs) == max_legs or odds > hi:
            return
        for leg in cands[mids[i]]:
            if odds * leg["odds"] <= hi * 1.0001:
                legs.append(leg)
                dfs(i + 1, legs, odds * leg["odds"], logp + np.log(leg["prob"]))
                legs.pop()
        dfs(i + 1, legs, odds, logp)

    dfs(0, [], 1.0, 0.0)
    found.sort(key=lambda x: -x[0])
    # Tres perfiles (idea tomada de la herramienta de Codex): la combinada más probable con
    # exactamente 2, 3 y 4 selecciones dentro del rango de cuota. Más patas = más riesgo a igual
    # cuota (el margen de la casa se acumula), así que la probabilidad baja de un perfil al siguiente.
    out = []
    for k in (2, 3, 4):
        best = next(((lp, legs, odds) for lp, legs, odds in found if len(legs) == k), None)
        if best is None:
            continue
        _, legs, odds = best
        pr = float(np.prod([l["prob"] for l in legs]))
        out.append({"legs": legs, "odds": float(odds), "prob": pr, "fair": 1 / pr, "perfil": PROFILE[k]})
    return out[:n]


PROFILE = {2: "Conservadora", 3: "Equilibrada", 4: "Ambiciosa"}


def _ah_profit(margin: np.ndarray, line: float, odds: float) -> np.ndarray:
    """Beneficio por unidad de una apuesta de hándicap asiático (incluye líneas de cuarto)."""
    if abs(line * 4) % 2 == 1:      # .25 / .75 -> mitad a cada línea vecina
        return 0.5 * (_ah_profit(margin, line - 0.25, odds) + _ah_profit(margin, line + 0.25, odds))
    r = margin + line
    return np.where(r > 0, odds - 1, np.where(r == 0, 0.0, -1.0))


def margin_dist(lh: float, la: float, kmax: int = 12):
    from scipy.stats import poisson
    k = np.arange(kmax + 1)
    P = np.outer(poisson.pmf(k, lh), poisson.pmf(k, la))
    h, a = np.indices(P.shape)
    return (h - a).ravel(), P.ravel() / P.sum()


def value_bets(c: pd.DataFrame, matches: pd.DataFrame, lo: float = 2.0, hi: float = 4.0,
               edge: float = VALUE_EDGE) -> pd.DataFrame:
    """Simples con cuota REAL en [lo, hi] y valor esperado >= edge."""
    out = []
    real = c[c.odds_src == "real"]
    for r in real.itertuples():
        if lo <= r.odds <= hi:
            ev = r.prob * r.odds - 1
            if ev >= edge:
                out.append({"match_id": r.match_id, "market": r.market, "outcome": r.outcome, "prob": r.prob,
                            "odds": r.odds, "ev": ev, "label": mk.label(r.market, r.outcome)})
    return pd.DataFrame(out)


def ah_value(params: pd.DataFrame, matches: pd.DataFrame, lo=2.0, hi=4.0, edge=VALUE_EDGE) -> pd.DataFrame:
    out = []
    info = matches.set_index("match_id")
    for mid, g in params.groupby("match_id"):
        if mid not in info.index:
            continue
        m = info.loc[mid]
        line, oh, oa = m.get("ah_line"), m.get("bet_ahh"), m.get("bet_aha")
        if pd.isna(line) or pd.isna(oh) or pd.isna(oa):
            continue
        p = dict(zip(g.outcome, g.prob_raw))
        d, w = margin_dist(p["lh"], p["la"])
        for side, odds, ln, mar in (("local", oh, line, d), ("visitante", oa, -line, -d)):
            if lo <= odds <= hi:
                ev = float((w * _ah_profit(mar, ln, odds)).sum())
                if ev >= edge:
                    out.append({"match_id": mid, "market": "AH", "outcome": f"{side} {ln:+.2f}", "prob": np.nan,
                                "odds": float(odds), "ev": ev, "label": f"Hándicap asiático {side} {ln:+.2f}"})
    return pd.DataFrame(out)


def settle_ah(outcome: str, row, odds: float) -> float | None:
    side, ln = outcome.split()
    ln = float(ln)
    if pd.isna(row.fthg):
        return None
    d = row.fthg - row.ftag if side == "local" else row.ftag - row.fthg
    return float(_ah_profit(np.array([d]), ln, odds)[0])


def to_rows(safe: pd.DataFrame, combo_list: list[dict], values: pd.DataFrame) -> pd.DataFrame:
    """Serializa recomendaciones para guardarlas en la tabla `picks`."""
    rows = []
    leg = lambda r: {"match_id": r["match_id"], "market": r["market"], "outcome": r["outcome"],
                     "prob": float(r["prob"]), "trust": float(r.get("trust", np.nan)),
                     "odds": float(r["odds"]), "odds_src": r.get("odds_src", "real")}
    for r in safe.to_dict("records"):
        rows.append(("seguro", r["match_id"], json.dumps([leg(r)]), float(r["odds"]), float(r["prob"])))
    for i, cmb in enumerate(combo_list):
        rows.append((f"combinada{i + 1}", None, json.dumps([leg(l) for l in cmb["legs"]]), cmb["odds"], cmb["prob"]))
    for r in values.to_dict("records") if not values.empty else []:
        rows.append(("valor", r["match_id"], json.dumps([{**leg({**r, "odds_src": "real"}), "ev": float(r["ev"])}]),
                     float(r["odds"]), float(r["prob"]) if r["prob"] == r["prob"] else np.nan))
    return pd.DataFrame(rows, columns=["ptype", "match_id", "legs", "odds", "prob"])
