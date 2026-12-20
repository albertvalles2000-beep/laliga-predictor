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


REAL_COLS = {("1X2", "1"): "h", ("1X2", "X"): "d", ("1X2", "2"): "a", ("TOT2.5", "más"): "o25", ("TOT2.5", "menos"): "u25"}


def real_odds(market: str, outcome: str, m, with_book: bool = False, match_id: str | None = None):
    """Cuota real: la de API-Football del día del partido si la hay (bet365, o la mediana de las casas);
    si no, la de bet365 de football-data (casa del usuario) y, si tampoco, la media del mercado."""
    if match_id:
        from . import apifootball
        api = apifootball.cuota(match_id, market, outcome)
        if api:
            return api if with_book else api[0]
    suf = REAL_COLS.get((market, outcome))
    if suf and m is not None:
        for pre, book in (("b365_", "bet365"), ("bet_", "media")):
            v = m.get(pre + suf) if hasattr(m, "get") else getattr(m, pre + suf, None)
            if v is not None and not pd.isna(v) and v > 1:
                return (float(v), book) if with_book else float(v)
    return (None, "") if with_book else None


def est_odds(market: str, p: float) -> float:
    """Cuota estimada «estilo bet365»: su curva de margen aprendida (ver b365.py)."""
    from . import b365
    return b365.odds(p, market)


def enrich(cat: pd.DataFrame, matches: pd.DataFrame, rel: pd.DataFrame | None) -> pd.DataFrame:
    c = cat[~cat.market.str.startswith("_")].copy()
    c["trust"] = trust_score(c, rel).to_numpy()
    info = matches.set_index("match_id")
    rows = []
    for r in c.itertuples():
        m = info.loc[r.match_id] if r.match_id in info.index else None
        ro, book = real_odds(r.market, r.outcome, m, with_book=True, match_id=r.match_id)
        rows.append((ro if ro else est_odds(r.market, r.prob), "real" if ro else "estimada", book or "≈bet365"))
    c["odds"], c["odds_src"], c["odds_book"] = zip(*rows) if rows else ([], [], [])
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

# 19/12/2026 (pedido del usuario): bet365 no deja combinar el hándicap asiático con otras selecciones. Ninguna apuesta de
# más de una selección (combinadas entre partidos, «con más cuota», las cuatro del partido, la escalera del generador) puede
# llevar una pata de estos mercados; como apuesta simple (la recomendada, el valor) sí. Claves: `HCP_*` (hándicap de media
# línea, ±1,5 y ±2,5, que las casas enseñan como «Hándicap asiático»; markets.py no tiene hándicap europeo de tres vías)
# y `AH` (línea asiática con cuota real de football-data, solo simple).
NO_COMBINABLES_PREFIJOS = ("HCP_",)
NO_COMBINABLES = frozenset({"AH"})


def no_combinable(market: str) -> bool:
    """¿El mercado es un hándicap asiático, que bet365 no deja combinar?"""
    return market in NO_COMBINABLES or market.startswith(NO_COMBINABLES_PREFIJOS)


def combo_pool(c: pd.DataFrame) -> pd.DataFrame:
    """Candidatas para combinadas: por partido, la mejor selección de cada tramo de probabilidad
    (así el buscador puede elegir pocas patas de más cuota o más patas de menos cuota).
    Se prefieren mercados principales (menos margen de la casa) y con cuota real."""
    s = c[(c.prob >= BANDS[-1][0]) & (c.prob <= BANDS[0][1]) & (c.odds >= MIN_LEG_ODDS)].copy()
    s = s[[mk.bettable(a, b) and not no_combinable(a) for a, b in zip(s.market, s.outcome)]]
    s["event"] = [mk.EVENT_ID[(a, b)] for a, b in zip(s.market, s.outcome)]
    s["main"] = [mk.BY_KEY[a].tier == "main" for a in s.market]
    s["band"] = np.digitize(s.prob, [b[0] for b in reversed(BANDS)])
    # dentro de cada tramo: mayor probabilidad por unidad de cuota (menos margen) primero
    s["eff"] = s.prob * s.odds
    s = s.sort_values(["eff", "prob"], ascending=False).drop_duplicates(["match_id", "event"])
    return s.groupby(["match_id", "band"]).head(1).reset_index(drop=True)


def profile_bands(lo: float, hi: float) -> list[tuple[str, float, float]]:
    """Cuatro tramos de cuota crecientes: a más riesgo, más cuota. Para 2-4:
    muy conservadora 1,5-2,0 · conservadora 2,0-2,5 · equilibrada 2,5-3,2 · ambiciosa 3,2-4,0."""
    r = (hi / lo) ** (1 / 3)
    c1, c2 = lo * r, lo * r * r
    return [("Muy conservadora", lo * 0.75, lo), ("Conservadora", lo, c1), ("Equilibrada", c1, c2), ("Ambiciosa", c2, hi)]


PERFIL_N = {"Muy conservadora": 0, "Conservadora": 1, "Equilibrada": 2, "Ambiciosa": 3}


# Criterio dentro de cada tramo de cuota: "prob" (máxima probabilidad). Validado 2015-26: los tres
# escalones calibrados (46,4→46,9 %, 37,3→36,5 %, 29,7→30,1 %). "retorno" (prob x cuota) hacía que el
# tramo alto persiguiera discrepancias con el mercado y prometía 28,7 % para acertar 25,8 %.
COMBO_CRITERION = "prob"


def combos(pool: pd.DataFrame, lo: float = 2.0, hi: float = 4.0, n: int = 4,
           per_match: int = 4, max_legs: int = 4) -> list[dict]:
    """Tres combinadas (una selección por partido), una por tramo de cuota creciente. Dentro de
    cada tramo se elige el mejor equilibrio entre probabilidad y pago: máximo retorno esperado
    (probabilidad x cuota) y, a igualdad, más probabilidad. Eso favorece pocas patas (el margen de
    la casa se acumula), mercados principales y cuotas reales que pagan más de lo justo."""
    cands = {mid: g.sort_values("prob", ascending=False).head(per_match).to_dict("records")
             for mid, g in pool.groupby("match_id")}
    mids = sorted(cands, key=lambda k: -cands[k][0]["prob"])[:12]
    found = []

    def dfs(i, legs, odds, logp):
        if lo <= odds <= hi and len(legs) >= 2:
            found.append((logp, list(legs), odds))
        if i == len(mids) or len(legs) == max_legs or odds > hi:
            return
        for leg in cands[mids[i]]:
            if odds * leg["odds"] <= hi * 1.0001:
                legs.append(leg)
                dfs(i + 1, legs, odds * leg["odds"], logp + np.log(leg["prob"]))
                legs.pop()
        dfs(i + 1, legs, odds, logp)

    lo_all = profile_bands(lo, hi)[0][1]
    lo, lo_user = lo_all, lo
    dfs(0, [], 1.0, 0.0)
    out, used = [], []
    for name, a, b in profile_bands(lo_user, hi)[:n]:
        band = [(lp, legs, odds) for lp, legs, odds in found if a <= odds < b or (b == hi and a <= odds <= hi)]
        if not band:
            continue
        # retorno esperado = prob * cuota (redondeado para que empates se decidan por probabilidad)
        if COMBO_CRITERION == "prob":
            band.sort(key=lambda x: -x[0])
        else:
            band.sort(key=lambda x: (-round(np.exp(x[0]) * x[2], 3), -x[0]))
        for lp, legs, odds in band:
            ids = frozenset((l["match_id"], l["market"], l["outcome"]) for l in legs)
            if ids in used:
                continue
            used.append(ids)
            pr = float(np.prod([l["prob"] for l in legs]))
            out.append({"legs": legs, "odds": float(odds), "prob": pr, "fair": 1 / pr, "perfil": name,
                        "tramo": (round(a, 2), round(b, 2)), "retorno": pr * float(odds)})
            break
    return out


def _ah_profit(margin: np.ndarray, line: float, odds: float) -> np.ndarray:
    """Beneficio por unidad de una apuesta de hándicap asiático (incluye líneas de cuarto)."""
    if abs(line * 4) % 2 == 1:      # .25 / .75 -> mitad a cada línea vecina
        return 0.5 * (_ah_profit(margin, line - 0.25, odds) + _ah_profit(margin, line + 0.25, odds))
    r = margin + line
    return np.where(r > 0, odds - 1, np.where(r == 0, 0.0, -1.0))


def margin_dist(lh: float, la: float, th: float = 0.0):
    P = mk.rejilla(lh, la, th)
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
        if not pd.isna(m.get("b365_ahh", np.nan)) and not pd.isna(m.get("b365_aha", np.nan)):
            oh, oa = m.get("b365_ahh"), m.get("b365_aha")   # bet365, la casa del usuario
        if pd.isna(line) or pd.isna(oh) or pd.isna(oa):
            continue
        p = dict(zip(g.outcome, g.prob_raw))
        d, w = margin_dist(p["lh"], p["la"], p.get("th", 0.0))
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


# ---------------------------------------------------------------------------- la recomendada de cada partido
# Una simple de mercado principal (resultado, doble oportunidad, goles, ambos marcan, hándicap…) con cuota entre
# 1,50 y 1,80: la más probable. Backtest 2015-26 (4.117 partidos): 60,2 % previsto, 61,2 % real, cuota media 1,59
# (a la cuota estimada, −2,6 %: el margen de la casa).
# Segunda, backtest 2022-26 (1.739 partidos): 61,1 % previsto y 60,9 % real en 2022-24; 59,5 % y 61,5 % en 2024-26.
# En esa banda, córners, tarjetas y tiros pierden un 13-16 % (más margen de la casa) y elegir por «menos margen»
# aparente empeora con cuota real: se elige por probabilidad.
REC_ODDS = (1.50, 1.80)


def recomendada(c: pd.DataFrame) -> pd.DataFrame:
    if c is None or c.empty:
        return pd.DataFrame(columns=list(c.columns) if c is not None else [])
    s = c[(c.odds >= REC_ODDS[0]) & (c.odds <= REC_ODDS[1])]
    # con una lista vacía, pandas elegía columnas en lugar de filas (y fallaba al ordenar): máscara de booleanos siempre
    s = s[np.array([a in mk.BY_KEY and mk.BY_KEY[a].tier == "main" and mk.bettable(a, b) for a, b in zip(s.market, s.outcome)],
                   dtype=bool)]
    return s.sort_values("prob", ascending=False).groupby("match_id").head(1).reset_index(drop=True)


def backfill_recomendada(verbose: bool = True) -> pd.DataFrame:
    """Reconstruye «la recomendada» del backtest desde el catálogo guardado (para el histórico de Resultados)."""
    from . import db, recap
    matches = db.load_matches()
    cat = db.query("SELECT match_id, created_at, market, outcome, prob_raw, prob FROM catalog WHERE kind='backtest' "
                   "AND prob BETWEEN 0.45 AND 0.75")
    cat = cat[[a in mk.BY_KEY and mk.BY_KEY[a].tier == "main" and mk.bettable(a, b) for a, b in zip(cat.market, cat.outcome)]]
    if verbose:
        print("candidatas:", len(cat), flush=True)
    c = enrich(cat, matches, None)
    rec = recomendada(c)
    created = dict(zip(cat.match_id, cat.created_at))
    pr = to_rows(c.iloc[0:0], [], pd.DataFrame(), None, rec)
    pr["created_at"] = pr.match_id.map(created)
    pr = pr.assign(kind="backtest", run_id="backtest-recomendada")
    pr = recap.settle_picks(pr, matches)
    db.execute_many("DELETE FROM picks WHERE kind=? AND ptype=?", [("backtest", "recomendada")])
    db.append("picks", pr[["kind", "run_id", "created_at", "ptype", "match_id", "legs", "odds", "prob", "result", "profit"]])
    if verbose:
        r = pr[pr.result.isin(["win", "lose"])]
        print(f"recomendadas del backtest: {len(r)} · acierto {(r.result == 'win').mean():.3f} · prob {r.prob.mean():.3f} · "
              f"cuota {r.odds.mean():.2f} · rentabilidad {100 * r.profit.mean():+.1f} %")
    return pr


def to_rows(safe: pd.DataFrame, combo_list: list[dict], values: pd.DataFrame, sgp: dict | None = None,
            rec: pd.DataFrame | None = None, sgp_prob: str = "prob") -> pd.DataFrame:
    """Serializa recomendaciones para guardarlas en la tabla `picks`. `sgp_prob`: qué probabilidad guarda de las
    combinadas del mismo partido: «prob» (la corregida con `sgp_cal`, la que se enseña) o «prob_modelo» (la conjunta
    sin corregir; la que usa el backtest para que `fit_sgp_calibration` no ajuste sobre lo ya corregido)."""
    rows = []
    leg = lambda r: {"match_id": r["match_id"], "market": r["market"], "outcome": r["outcome"],
                     "prob": float(r["prob"]), "trust": float(r.get("trust", np.nan)),
                     "odds": float(r["odds"]), "odds_src": r.get("odds_src", "real")}
    for r in safe.to_dict("records"):
        rows.append(("seguro", r["match_id"], json.dumps([leg(r)]), float(r["odds"]), float(r["prob"])))
    for i, cmb in enumerate(combo_list):
        rows.append((f"combinada{i + 1}", None, json.dumps([leg(l) for l in cmb["legs"]]), cmb["odds"], cmb["prob"]))
    for mid, lst in (sgp or {}).items():
        for i, cmb in enumerate(lst):
            # por tramo, no por posición: si un tramo queda vacío, la «con más cuota» (partido2) sigue siendo la conservadora
            i = PERFIL_N.get(cmb.get("perfil"), i)
            rows.append((f"partido{i + 1}", mid, json.dumps([leg(l) for l in cmb["legs"]]), cmb["odds"],
                         cmb.get(sgp_prob, cmb["prob"])))
    for r in rec.to_dict("records") if rec is not None and not rec.empty else []:
        rows.append(("recomendada", r["match_id"], json.dumps([leg(r)]), float(r["odds"]), float(r["prob"])))
    for r in values.to_dict("records") if not values.empty else []:
        rows.append(("valor", r["match_id"], json.dumps([{**leg({**r, "odds_src": "real"}), "ev": float(r["ev"])}]),
                     float(r["odds"]), float(r["prob"]) if r["prob"] == r["prob"] else np.nan))
    return pd.DataFrame(rows, columns=["ptype", "match_id", "legs", "odds", "prob"])


# ----------------------------------------------------------------------------
# Combinadas del mismo partido ("crear apuesta")
# ----------------------------------------------------------------------------
SGP_MARGIN = 0.10                 # las casas cobran más margen en las combinadas del mismo partido
SGP_GOALS_GROUPS = {"Resultado": "res", "Hándicap": "res", "Goles": "goles", "Goles por equipo": "eq",
                    "Mitades": "mit"}
SGP_OTHER_GROUPS = {"Córners": "cor", "Tarjetas": "tar", "Tiros": "tir", "Faltas": "fal"}


# ---------------------------------------------------------------------------- coherencia entre apuestas
# Las apuestas de un partido no pueden tirar en sentidos opuestos (15/12/2026, Espanyol-Celta: la recomendada era
# «Doble oportunidad: Empate o visitante» y la combinada «con más cuota» llevaba «Doble oportunidad: Local o visitante»).
# Dos selecciones chocan si:
#   · las dos van del resultado (1X2, doble oportunidad, empate no válido, hándicap, margen, «X y más de…») y los
#     resultados con los que gana cada una no están uno dentro del otro (X2 frente a 12, 1X o empate no válido local);
#   · una va del ganador de una mitad y la otra descarta a ese equipo como ganador del partido;
#   · las dos son del total de goles y no están una dentro de la otra (más de 2,5 frente a menos de 3,5);
#   · ganar una hace bastante menos probable la otra (P(A | B) < 0,9 · P(A)), p. ej. ambos marcan frente a portería a cero.
_GG = mk._ARR["goals"]
_GD = (_GG["h"] - _GG["a"]).ravel()
_GT = (_GG["h"] + _GG["a"]).ravel()
_DIR_GRUPOS = {"Resultado", "Hándicap", "Crear apuesta"}
_DIR_CLAVES = {"HT_FT", "GANA_AMBAS_L", "GANA_AMBAS_V"}
_MITAD_DIR = {"HT_1X2", "H2_1X2"}
LIFT_MIN = 0.90   # backtest 2022-26 (manual, sección 6): acierto de «con más cuota» 47,2→43,7 / 48,8→48,3 % en Primera y
                  # 44,5→43,1 / 44,9→44,6 % en Segunda; con 0,5 cambia menos pero acierta peor en tres de las cuatro celdas


def _mask(market: str, outcome: str):
    m = mk.BY_KEY.get(market)
    return m.masks[outcome].ravel() if m is not None and m.grid == "goals" and outcome in m.masks else None


def _proy(eje, market: str, outcome: str) -> frozenset:
    M = _mask(market, outcome)
    return frozenset() if M is None else frozenset(np.unique(eje[M]).tolist())


def _descarta(market: str, outcome: str) -> set:
    """Resultados del partido (1, X, 2) con los que la selección no puede ganar."""
    D = _proy(_GD, market, outcome)
    return {r for r, ok in (("1", lambda d: d > 0), ("X", lambda d: d == 0), ("2", lambda d: d < 0))
            if not any(ok(d) for d in D)}


def _es_dir(market: str) -> bool:
    m = mk.BY_KEY.get(market)
    return m is not None and m.grid == "goals" and (m.group in _DIR_GRUPOS or market in _DIR_CLAVES)


def _anidados(a: frozenset, b: frozenset) -> bool:
    return a <= b or b <= a


def choque(a: tuple, b: tuple, P: np.ndarray | None = None) -> bool:
    """¿Las selecciones a y b (mercado, resultado) tiran en sentidos opuestos? Ver arriba. `P`: rejilla de
    marcadores del partido (aplanada), para la última regla."""
    (ma, oa), (mb, ob) = a, b
    if (ma, oa) == (mb, ob):
        return False
    if _es_dir(ma) and _es_dir(mb) and not _anidados(_proy(_GD, ma, oa), _proy(_GD, mb, ob)):
        return True
    for (m1, o1), (m2, o2) in (((ma, oa), (mb, ob)), ((mb, ob), (ma, oa))):
        if m1 in _MITAD_DIR and o1 in ("1", "2") and _es_dir(m2) and o1 in _descarta(m2, o2):
            return True
    if ma.startswith("TOT") and mb.startswith("TOT") and not _anidados(_proy(_GT, ma, oa), _proy(_GT, mb, ob)):
        return True
    if P is not None:
        A, B = _mask(ma, oa), _mask(mb, ob)
        if A is not None and B is not None:
            pa, pb, pab = float(P[A].sum()), float(P[B].sum()), float(P[A & B].sum())
            if pa > 0 and pb > 0 and pab / pb < LIFT_MIN * pa:
                return True
    return False


def coherente(legs: list, rec: tuple | None, P: np.ndarray | None = None) -> bool:
    """La combinada no choca por dentro (selecciones del resultado entre sí) ni con la recomendada del partido."""
    sel = [(l["market"], l["outcome"]) for l in legs]
    if any(choque(x, y) for k, x in enumerate(sel) for y in sel[k + 1:]):
        return False
    return rec is None or not any(choque(rec, x, P) for x in sel)


def rec_por_partido(rec: pd.DataFrame | None) -> dict:
    if rec is None or rec.empty:
        return {}
    return {m: (a, b) for m, a, b in zip(rec.match_id, rec.market, rec.outcome)}


def _sgp_found(cm: pd.DataFrame, max_legs: int = 4, recom: tuple | None = None) -> list[tuple[float, list]]:
    """Cuatro combinadas dentro de un mismo partido, una por tramo de cuota (muy conservadora,
    conservadora, equilibrada, ambiciosa), la más probable de cada tramo.
    Probabilidad conjunta EXACTA para las selecciones de goles/resultado/mitades (se calculan
    sobre la misma rejilla de marcadores por mitades, así que la correlación entre ellas cuenta)
    y, como máximo, una selección de córners, tarjetas, tiros y faltas, tratadas como
    independientes del resto (aproximación). Cuota estimada con margen de "crear apuesta"."""
    if cm.empty:
        return []
    raw = {(a, b): v for a, b, v in zip(cm.market, cm.outcome, cm.prob_raw)}
    try:
        lh, la, th = mk.params_de_probs(raw[("L_TOT0.5", "menos")], raw[("V_TOT0.5", "menos")], raw.get(("1X2", "X")))
        p_h1_0 = raw.get(("H1_TOT0.5", "menos"))
        f = float(np.clip(-np.log(max(p_h1_0, 1e-9)) / (lh + la), 0.3, 0.6)) if p_h1_0 else 0.44
    except KeyError:
        return []
    P = mk.goals_grid(lh, la, f, f, th).ravel()
    c = cm[(cm.prob >= 0.45) & (cm.prob <= 0.93)].copy()
    c = c[[mk.bettable(a, b) and mk.BY_KEY.get(a) is not None and not no_combinable(a)
           for a, b in zip(c.market, c.outcome)]]
    c["grp"] = [{**SGP_GOALS_GROUPS, **SGP_OTHER_GROUPS}.get(mk.BY_KEY[a].group) for a in c.market]
    c = c[c.grp.notna()]
    c["event"] = [mk.EVENT_ID[(a, b)] for a, b in zip(c.market, c.outcome)]
    c = c.sort_values("prob", ascending=False).drop_duplicates("event")
    # por tipo de mercado, la mejor selección de cada nivel de probabilidad (así hay patas para
    # todos los tramos de cuota, de la muy conservadora a la ambiciosa)
    c["nivel"] = np.digitize(c.prob, [0.6, 0.75, 0.85])
    c["main"] = [mk.BY_KEY[a].tier == "main" for a in c.market]
    c = c.sort_values(["main", "prob"], ascending=False)
    groups = [g.groupby("nivel").head(1).to_dict("records") for _, g in c.groupby("grp")]
    goals_keys = set(SGP_GOALS_GROUPS.values())
    for g in groups:
        for leg in g:
            if leg["grp"] in goals_keys:
                leg["_mask"] = mk.BY_KEY[leg["market"]].masks[leg["outcome"]].ravel()
    found = []

    def rec(i, legs):
        if len(legs) >= 2:
            gm = [l["_mask"] for l in legs if "_mask" in l]
            # sin patas contenidas en otra (p. ej. "visitante +1,5" ya implica "total +1,5")
            if any(not (a & ~b).any() or not (b & ~a).any() for k, a in enumerate(gm) for b in gm[k + 1:]):
                gm = None
        if len(legs) >= 2 and gm is not None:
            pg = float(P[np.logical_and.reduce(gm)].sum()) if gm else 1.0  # noqa: E501
            po = float(np.prod([l["prob"] for l in legs if "_mask" not in l])) if any("_mask" not in l for l in legs) else 1.0
            joint = pg * po
            # sin patas redundantes: si una selección ya implica otra, la combinada no aporta nada
            if joint < 0.97 * min(l["prob"] for l in legs) and joint > 0 and coherente(legs, recom, P):
                found.append((joint, list(legs)))
        if len(legs) == max_legs or i == len(groups):
            return
        for leg in groups[i]:
            legs.append(leg)
            rec(i + 1, legs)
            legs.pop()
        rec(i + 1, legs)

    rec(0, [])
    return found


def _clean(legs: list) -> list:
    return [{k: v for k, v in l.items() if not k.startswith("_") and k not in ("grp", "event")} for l in legs]


def fit_sgp_calibration(forzar: bool = False) -> dict:
    """Corrección de la probabilidad conjunta de las combinadas del mismo partido aprendida del backtest:
    p' = sigmoide(a·logit(j) + b), con j la conjunta SIN corregir (`prob_modelo`). El backtest tiene que haberse
    guardado con `to_rows(..., sgp_prob="prob_modelo")`; si no, la `prob` guardada ya va corregida y el ajuste se
    haría sobre lo ya corregido (el fichero oscilaría en cada rehecho). Guarda: si el `sgp_cal.json` actual no dice
    `"sobre": "prob_modelo"`, el backtest guardado es anterior al arreglo y no se ajusta salvo con `forzar=True`.
    Validada fuera de muestra (entreno hasta 2022-23, prueba 2023-26)."""
    import json
    from scipy.optimize import minimize
    from . import config, db
    f = config.DATA_DIR / "sgp_cal.json"
    try:
        actual = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    except ValueError:
        actual = {}
    if actual.get("sobre") != "prob_modelo" and not forzar:
        print("[aviso] sgp_cal.json no marca «sobre: prob_modelo»: el backtest guardado es anterior al arreglo (su prob "
              "ya va corregida). No se ajusta; rehaz el backtest y llama a fit_sgp_calibration(forzar=True).")
        return {}
    p = db.query("SELECT run_id, prob, result FROM picks WHERE kind='backtest' AND ptype LIKE 'partido%' AND result IN ('win','lose')")
    if len(p) < 500:
        return {}
    y = (p.result == "win").to_numpy(float)
    x = np.log(np.clip(p.prob, 1e-6, 1 - 1e-6) / (1 - np.clip(p.prob, 1e-6, 1 - 1e-6))).to_numpy()
    nll = lambda t: -(y * np.log(1 / (1 + np.exp(-(t[0] * x + t[1])))) + (1 - y) * np.log(1 - 1 / (1 + np.exp(-(t[0] * x + t[1]))))).sum()
    a, b = minimize(nll, [1.0, 0.0]).x
    out = {"a": float(a), "b": float(b), "n": int(len(p)), "sobre": "prob_modelo",
           "run_id": ",".join(sorted(set(map(str, p.run_id)))[:5])}
    f.write_text(json.dumps(out), encoding="utf-8")
    _SGP_CAL.clear()
    return out


_SGP_CAL: dict = {}


def sgp_cal(j):
    """Probabilidad conjunta corregida con el histórico (identidad si no hay corrección)."""
    import json
    from . import config
    if not _SGP_CAL:
        f = config.DATA_DIR / "sgp_cal.json"
        _SGP_CAL.update(json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"a": 1.0, "b": 0.0})
    j = np.clip(np.asarray(j, float), 1e-6, 1 - 1e-6)
    z = _SGP_CAL["a"] * np.log(j / (1 - j)) + _SGP_CAL["b"]
    out = 1 / (1 + np.exp(-z))
    return float(out) if out.ndim == 0 else out


def _builder_odds(j: float, legs: list) -> float:
    """Cuota de «crear apuesta» estilo bet365: producto de las cuotas de cada selección (cada una con su margen)
    corregido por la correlación (prob. conjunta frente al producto de probabilidades). El margen se acumula
    por selección, como en la casa."""
    from . import b365
    ratio = float(np.prod([1 / (l["prob"] * l["odds"]) for l in legs]))
    extra = b365.factors().get("crear_apuesta", {"factor": 1.0})["factor"]
    return float(1 / (j * ratio * extra))


def _sgp_odds(j: float) -> float:
    """Cuota de «crear apuesta» estilo bet365 para una probabilidad conjunta j."""
    from . import b365
    return b365.odds(j, fam="crear_apuesta")


def same_match_combos(cm: pd.DataFrame, lo: float = 2.0, hi: float = 4.0, per_group: int = 2,
                      max_legs: int = 4, found: list | None = None, rec: tuple | None = None) -> list[dict]:
    """Cuatro combinadas dentro de un mismo partido, una por tramo de cuota (muy conservadora,
    conservadora, equilibrada, ambiciosa), la más probable de cada tramo (ver _sgp_found). `rec`: la recomendada
    del partido (mercado, resultado); ninguna combinada choca con ella."""
    found = _sgp_found(cm, max_legs, recom=rec) if found is None else found
    od = [_builder_odds(j, legs) for j, legs in found]
    out = []
    for name, a, b in profile_bands(lo, hi):
        band = [(j, legs) for (j, legs), o in zip(found, od) if a <= o < b or (b == hi and a <= o <= hi)]
        if not band:
            continue
        j, legs = max(band, key=lambda x: x[0])
        clean = _clean(legs)
        pc = sgp_cal(j)
        out.append({"legs": clean, "odds": _builder_odds(j, legs), "prob": pc, "fair": float(1 / pc), "prob_modelo": float(j),
                    "perfil": name, "tramo": (round(a, 2), round(b, 2)), "mismo_partido": True,
                    "prob_si_independientes": float(np.prod([l["prob"] for l in legs]))})
    return out


# Escalera de cuotas objetivo para el generador «a la carta» del panel (más / menos riesgo)
LADDER = [1.3, 1.4, 1.5, 1.65, 1.8, 2.0, 2.25, 2.5, 2.8, 3.2, 3.6, 4.0, 4.5, 5.0, 6.0, 7.0, 8.5, 10.0]


def _ladder_bands():
    """Cada cuota objetivo t cubre [t, siguiente): la combinada propuesta paga al menos lo pedido."""
    t = LADDER
    return list(zip(t, t, t[1:] + [t[-1] * 1.2]))


def _pick_diverse(cands: list, key, k: int = 3) -> list:
    """Las k más probables, evitando repetir más de la mitad de las selecciones de otra ya elegida."""
    out = []
    for c in cands:
        ids = key(c)
        if any(len(ids & key(o)) > len(ids) / 2 for o in out):
            continue
        out.append(c)
        if len(out) == k:
            break
    return out


def _leg_json(l: dict, with_match: bool = False) -> list:
    lab = mk.label(l["market"], l["outcome"])
    if with_match:
        lab = f"{l.get('home', '')} - {l.get('away', '')}: {lab}" if l.get("home") else lab
    return [lab, round(float(l["prob"]), 3)]


def sgp_ladder(cm: pd.DataFrame, found: list | None = None, k: int = 6) -> list[dict]:
    """Para cada cuota objetivo de LADDER, hasta k combinadas del mismo partido distintas, las más probables."""
    found = _sgp_found(cm) if found is None else found
    od = [_builder_odds(j, legs) for j, legs in found]
    out = []
    for t, a, b in _ladder_bands():
        band = sorted([(j, legs) for (j, legs), o in zip(found, od) if a <= o < b], key=lambda x: -x[0])
        sel = _pick_diverse(band, lambda x: frozenset((l["market"], l["outcome"]) for l in x[1]), k)
        if sel:
            out.append({"t": t, "o": [{"odds": round(_builder_odds(j, legs), 2), "prob": round(sgp_cal(j), 4),
                                       "legs": [_leg_json(l) for l in legs]} for j, legs in sel]})
    return out


def sgp_both(cm: pd.DataFrame, lo: float = 2.0, hi: float = 4.0, rec: tuple | None = None) -> tuple[list[dict], list[dict]]:
    found = _sgp_found(cm, recom=rec)
    return same_match_combos(cm, lo, hi, found=found), sgp_ladder(cm, found)


def combo_ladder(pool: pd.DataFrame, k: int = 6, per_match: int = 4, max_legs: int = 4) -> list[dict]:
    """Escalera de combinadas entre partidos (una selección por partido) para el generador del panel."""
    if pool.empty:
        return []
    cands = {mid: g.sort_values("prob", ascending=False).head(per_match).to_dict("records")
             for mid, g in pool.groupby("match_id")}
    mids = sorted(cands, key=lambda m: -cands[m][0]["prob"])[:12]
    bands = _ladder_bands()
    top = bands[-1][2]
    found = []

    def dfs(i, legs, odds, logp):
        if len(legs) >= 2:
            found.append((logp, list(legs), odds))
        if i == len(mids) or len(legs) == max_legs:
            return
        for leg in cands[mids[i]]:
            if odds * leg["odds"] <= top:
                legs.append(leg)
                dfs(i + 1, legs, odds * leg["odds"], logp + np.log(leg["prob"]))
                legs.pop()
        dfs(i + 1, legs, odds, logp)

    dfs(0, [], 1.0, 0.0)
    out = []
    for t, a, b in bands:
        band = sorted([x for x in found if a <= x[2] < b], key=lambda x: -x[0])
        sel = _pick_diverse(band, lambda x: frozenset((l["match_id"], l["market"], l["outcome"]) for l in x[1]), k)
        if sel:
            out.append({"t": t, "o": [{"odds": round(float(o), 2), "prob": round(float(np.exp(lp)), 4),
                                       "legs": [_leg_json(l, True) for l in legs]} for lp, legs, o in sel]})
    return out
