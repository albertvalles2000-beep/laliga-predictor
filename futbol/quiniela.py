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
    return _board_of(d, files[-1].stem)


def _board_of(d: dict, fecha: str) -> dict:
    """Jornada que aún no ha empezado: se recalcula con la última predicción. Ya empezada: el tablero tal como
    se guardó antes de los partidos (no se reescribe con información posterior)."""
    if pd.Timestamp(fecha) <= pd.Timestamp.today().normalize():
        return d["tablero"]
    return build(d["spec"], d["tablero"].get("dobles", 4), d["tablero"].get("triples", 0))


# ----------------------------------------------------------------------------
# La quiniela del usuario: análisis antes y después de la jornada
# ----------------------------------------------------------------------------
MIAS = DIR / "mias"


def _results() -> dict:
    """{match_id: (goles local, goles visitante)} de los partidos jugados de las dos ligas."""
    out = {}
    for liga, path in DBS.items():
        if not path.exists():
            continue
        with sqlite3.connect(path) as con:
            m = pd.read_sql("SELECT match_id, fthg, ftag, played FROM matches WHERE played=1", con)
        out.update({r.match_id: (int(r.fthg), int(r.ftag)) for r in m.itertuples() if r.fthg == r.fthg})
    return out


def _sign(g: tuple[int, int]) -> str:
    return "1" if g[0] > g[1] else "X" if g[0] == g[1] else "2"


def _pleno_bucket(g: tuple[int, int]) -> str:
    b = lambda x: "M" if x >= 3 else str(x)
    return f"{b(g[0])}-{b(g[1])}"


def save_ticket(ticket: dict) -> str:
    """ticket: {"fecha": "AAAA-MM-DD" (la de la jornada), "columnas": [["1","X2",...14 signos], ...],
    "pleno": "2-1" opcional, "nota": opcional}. Se empareja con el tablero de esa fecha."""
    MIAS.mkdir(parents=True, exist_ok=True)
    cols = ticket.get("columnas") or []
    for c in cols:
        if len(c) != 14 or any(not s or set(s) - set("1X2") for s in c):
            raise ValueError("cada columna debe tener 14 signos con 1, X o 2 (p. ej. '1', 'X2', '1X2')")
    path = MIAS / f"{ticket['fecha']}.json"
    path.write_text(json.dumps(ticket, ensure_ascii=False, indent=1), encoding="utf-8")
    return str(path)


def evaluate(board: dict, ticket: dict | None) -> dict:
    """Análisis de la jornada: nuestra propuesta y (si la hay) la quiniela del usuario."""
    res = _results()
    rows = board["partidos"]
    real = [(_sign(res[r["match_id"]]) if r.get("match_id") in res else None) for r in rows]
    played = sum(x is not None for x in real[:14])

    def column(signs: list[str]) -> dict:
        per, ps = [], []
        for i, (r, s) in enumerate(zip(rows[:14], signs)):
            p = sum(r["p"]["1X2".index(c)] for c in s) if r.get("p") else None
            ps.append(p)
            hit = None if real[i] is None or not s else real[i] in s
            p_real = r["p"]["1X2".index(real[i])] if r.get("p") and real[i] else None
            per.append({"n": r["n"], "signo": s, "p": p, "real": real[i], "hit": hit, "p_real": p_real,
                        "contra": p is not None and p < 0.30})
        hits = sum(1 for x in per if x["hit"])
        valid = [p for p in ps if p is not None]
        dist = hits_distribution(valid) if valid else np.array([1.0])
        return {"filas": per, "aciertos": hits, "jugados": played, "esperados": float(sum(valid)),
                "p14": float(dist[-1]) if len(valid) == 14 else None,
                "apuestas": int(np.prod([len(s) for s in signs]))}

    ours = column([r.get("signo", "") or "" for r in rows[:14]]) if any(r.get("signo") for r in rows[:14]) else None
    mine = []
    for c in (ticket or {}).get("columnas", []):
        col = column(c)
        # fallos «evitables» (el resultado real tenía ≥ 40 % y no lo cubriste) y «sorpresas» (< 20 %)
        col["evitables"] = [x for x in col["filas"] if x["hit"] is False and (x["p_real"] or 0) >= 0.40]
        col["sorpresas"] = [x for x in col["filas"] if x["hit"] is False and (x["p_real"] or 1) < 0.20]
        mine.append(col)
    pleno_real = _pleno_bucket(res[rows[14]["match_id"]]) if len(rows) >= 15 and rows[14].get("match_id") in res else None
    return {"real": real, "jugados": played, "nuestra": ours, "mias": mine,
            "pleno_real": pleno_real, "pleno_mio": (ticket or {}).get("pleno")}


def weeks() -> list[dict]:
    """Todas las jornadas guardadas, de la más reciente a la más antigua, con tablero, ticket y análisis."""
    if not DIR.exists():
        return []
    out = []
    for f in sorted(DIR.glob("*.json"), reverse=True):
        d = json.loads(f.read_text(encoding="utf-8"))
        board = _board_of(d, f.stem)
        tpath = MIAS / f.name
        ticket = json.loads(tpath.read_text(encoding="utf-8")) if tpath.exists() else None
        out.append({"fecha": f.stem, "tablero": board, "ticket": ticket, "analisis": evaluate(board, ticket)})
    return out
