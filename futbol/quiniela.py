"""Tablero de la quiniela: los 15 partidos oficiales de la jornada (Primera y Segunda), con el 1X2 de cada
uno, dónde poner los dobles y el Pleno al 15.

- Probabilidades: la última predicción en vivo de cada partido en la base de SU liga (Primera o Segunda).
- Dobles: con un presupuesto (p. ej. 4 dobles), se ponen donde más sube la probabilidad de acertar los 14
  (máxima ganancia de log P(acierto) al añadir el segundo signo más probable). Así se maximiza P(14).
- Reparto de aciertos: Poisson-binomial (probabilidad de acertar 14, 13, 12…).
- Pleno al 15: goles de cada equipo en 0 / 1 / 2 / M (3 o más), con la rejilla de goles del partido.

Lista oficial: data/quiniela/<fecha>.json → {"jornada": n, "fecha": "AAAA-MM-DD", "fuente": url,
  "partidos": [{"local": "...", "visitante": "..."}, ... 15]} (el 15.º es el Pleno al 15).
"""
from __future__ import annotations

import json
import sqlite3

import numpy as np
import pandas as pd

from . import config
from .teams import canonical

DIR = config.ROOT / "data" / "quiniela"
DBS = {"1": config.ROOT / "data" / "futbol.db", "2": config.ROOT / "data" / "segunda" / "futbol.db"}
SIGNS = ("1", "X", "2")


def _league_probs(liga: str) -> pd.DataFrame:
    """1X2 y lambdas de goles de la última predicción en vivo de los partidos pendientes de una liga."""
    path = DBS[liga]
    if not path.exists():
        return pd.DataFrame()
    with sqlite3.connect(path) as con:
        m = pd.read_sql("SELECT match_id, date, time, home, away, played FROM matches", con)
        c = pd.read_sql("SELECT match_id, run_id, market, outcome, prob, prob_raw FROM catalog WHERE kind='live' AND "
                        "(market='1X2' OR (market IN ('L_TOT0.5','V_TOT0.5','L_TOT1.5','V_TOT1.5','L_TOT2.5','V_TOT2.5') "
                        "AND outcome='menos'))", con)
    if c.empty:
        return pd.DataFrame()
    c = c[c.run_id == c.groupby("match_id").run_id.transform("max")]
    w = c.pivot_table(index="match_id", columns=["market", "outcome"], values="prob_raw", aggfunc="first")
    p = c[c.market == "1X2"].pivot_table(index="match_id", columns="outcome", values="prob", aggfunc="first")
    out = m.set_index("match_id").join(p, how="inner")
    for side, k in (("lh", "L_TOT0.5"), ("la", "V_TOT0.5")):
        out[side] = -np.log(w[(k, "menos")].reindex(out.index).clip(lower=1e-9)) if (k, "menos") in w else np.nan
    out["liga"] = liga
    return out.reset_index()


def _find(probs: pd.DataFrame, home: str, away: str) -> dict | None:
    h, a = canonical(home), canonical(away)
    g = probs[(probs.home == h) & (probs.away == a)]
    if g.empty:
        return None
    g = g.sort_values("date").iloc[-1]
    s = g[["1", "X", "2"]].astype(float)
    tot = s.sum()
    return {"match_id": g.match_id, "liga": g.liga, "local": h, "visitante": a, "fecha": str(g.date)[:10],
            "p": [float(s[k] / tot) for k in SIGNS], "lh": float(g.lh), "la": float(g.la)}


def choose_signs(rows: list[dict], dobles: int = 4, triples: int = 0) -> None:
    """Fijo = signo más probable; dobles/triples donde más sube log P(acierto)."""
    for r in rows:
        if r.get("p"):
            order = np.argsort(r["p"])[::-1]
            r["orden"] = [int(i) for i in order]
            r["signo"] = SIGNS[order[0]]
            r["p_acierto"] = r["p"][order[0]]
    cand = [r for r in rows[:14] if r.get("p")]
    gain2 = sorted(cand, key=lambda r: -(np.log(r["p"][r["orden"][0]] + r["p"][r["orden"][1]]) - np.log(r["p"][r["orden"][0]])))
    for r in gain2[:triples]:
        r["signo"], r["p_acierto"], r["tipo"] = "1X2", 1.0, "triple"
    rest = [r for r in gain2 if r.get("tipo") != "triple"]
    for r in rest[:dobles]:
        a, b = sorted(r["orden"][:2])
        r["signo"] = SIGNS[a] + SIGNS[b]
        r["p_acierto"] = r["p"][a] + r["p"][b]
        r["tipo"] = "doble"
    for r in cand:
        r.setdefault("tipo", "fijo")


def hits_distribution(ps: list[float]) -> np.ndarray:
    """Poisson-binomial: P(k aciertos) para k = 0..n."""
    d = np.zeros(len(ps) + 1)
    d[0] = 1.0
    for p in ps:
        d[1:] = d[1:] * (1 - p) + d[:-1] * p
        d[0] *= (1 - p)
    return d


def pleno(lh: float, la: float) -> list[tuple[str, float]]:
    """Las combinaciones más probables del Pleno al 15 (goles 0/1/2/M de cada equipo)."""
    from scipy.stats import poisson
    def buckets(lam):
        p = poisson.pmf(np.arange(3), lam)
        return list(p) + [1 - p.sum()]
    bh, ba = buckets(lh), buckets(la)
    lab = ["0", "1", "2", "M"]
    combos = [(f"{lab[i]}-{lab[j]}", bh[i] * ba[j]) for i in range(4) for j in range(4)]
    return sorted(combos, key=lambda x: -x[1])


def build(spec: dict, dobles: int = 4, triples: int = 0) -> dict:
    probs = pd.concat([_league_probs("1"), _league_probs("2")], ignore_index=True)
    rows = []
    for i, x in enumerate(spec.get("partidos", [])[:15], 1):
        r = _find(probs, x["local"], x["visitante"]) if not probs.empty else None
        rows.append({"n": i, "local": x["local"], "visitante": x["visitante"], **(r or {})})
    choose_signs(rows, dobles, triples)
    ok = [r["p_acierto"] for r in rows[:14] if r.get("p_acierto")]
    dist = hits_distribution(ok) if ok else np.array([1.0])
    n = len(ok)
    cum = {k: float(dist[k:].sum()) for k in range(max(0, n - 4), n + 1)}
    out = {"jornada": spec.get("jornada"), "fecha": spec.get("fecha"), "fuente": spec.get("fuente"), "dobles": dobles,
           "triples": triples, "apuestas": int(2 ** dobles * 3 ** triples), "partidos": rows,
           "aciertos": {"esperados": float(sum(ok)), "n": n, "al_menos": cum}, "faltan": [r["n"] for r in rows if not r.get("p")]}
    if len(rows) >= 15 and rows[14].get("lh") is not None and rows[14].get("lh") == rows[14].get("lh"):
        out["pleno"] = pleno(rows[14]["lh"], rows[14]["la"])[:4]
    return out


def save(spec: dict, dobles: int = 4) -> tuple[str, dict]:
    DIR.mkdir(parents=True, exist_ok=True)
    board = build(spec, dobles)
    name = f"{spec.get('fecha') or pd.Timestamp.today():%Y-%m-%d}" if not isinstance(spec.get("fecha"), str) else spec["fecha"]
    path = DIR / f"{name}.json"
    path.write_text(json.dumps({"spec": spec, "tablero": board}, ensure_ascii=False, indent=1), encoding="utf-8")
    return str(path), board


def latest() -> dict | None:
    if not DIR.exists():
        return None
    files = sorted(DIR.glob("*.json"))
    if not files:
        return None
    d = json.loads(files[-1].read_text(encoding="utf-8"))
    return build(d["spec"], d["tablero"].get("dobles", 4), d["tablero"].get("triples", 0))
