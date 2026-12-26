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


def canon(name: str) -> str:
    """Nombre canónico solo si coincide de verdad con un equipo conocido. `canonical` busca palabras clave y
    convertiría «Rayo Majadahonda» en el Rayo Vallecano o «CD Atlético Paso» en el Atlético de Madrid."""
    import re
    from .teams import FD_NAMES, KNOWN, _KEYWORDS, _plain
    n = str(name).strip()
    if n in FD_NAMES:
        return FD_NAMES[n]
    p = _plain(n)
    p2 = re.sub(r"^(cd|cf|ud|sd|rc|rcd|ad|ca|cp|club|r\.)\s+", "", p)
    for c in KNOWN:
        if _plain(c) in (p, p2):
            return c
    for kw, c in _KEYWORDS:
        if kw in (p, p2):
            return c
    return n


def _find(probs: pd.DataFrame, home: str, away: str, fecha=None) -> dict | None:
    h, a = canon(home), canon(away)
    g = probs[(probs.home == h) & (probs.away == a)]
    if fecha is not None and len(g):   # el mismo partido, no otro de la temporada entre los mismos equipos
        g = g[(pd.to_datetime(g.date) - pd.Timestamp(fecha)).abs() <= pd.Timedelta(days=5)]
    if g.empty:
        return None
    g = g.sort_values("date").iloc[-1]
    s = g[["1", "X", "2"]].astype(float)
    tot = s.sum()
    return {"match_id": g.match_id, "liga": g.liga, "local": h, "visitante": a, "fecha": str(g.date)[:10],
            "p": [float(s[k] / tot) for k in SIGNS], "lh": float(g.lh), "la": float(g.la)}


# Copa (o cualquier partido fuera de la Liga): regresión multinomial con la diferencia de categoría (Primera 2,
# Segunda 1, inferior 0) y la fuerza de los equipos de Liga (puntos por partido de la temporada antes del cruce, menos
# 1,35). Ajustada con 1.008 partidos de Copa del Rey de 2014-15 a 2026-27 (ESPN) y el resultado a los 90 minutos (si
# hubo prórroga, empate). Validada temporada a temporada: log-loss 0,936 frente a 0,953 usando solo la categoría.
COPA_COEF = {"1": (0.116, (0.514, 0.612, -0.501)), "2": (0.098, (-0.486, -0.431, 0.41)), "X": (-0.214, (-0.029, -0.182, 0.091))}
NIVEL = {"1": 2, "2": 1}


def _ppg(liga: str, team: str, fecha) -> float | None:
    with sqlite3.connect(DBS[liga]) as con:
        m = pd.read_sql("SELECT season, date, home, away, fthg, ftag FROM matches WHERE fthg IS NOT NULL AND (home=? OR away=?)",
                        con, params=(team, team))
    if m.empty:
        return None
    m["date"] = pd.to_datetime(m.date)
    m = m[m.date < pd.Timestamp(fecha)]
    cur = m[m.season == m.season.max()] if len(m) else m
    g = cur if len(cur) >= 3 else m.sort_values("date").tail(19)
    if len(g) < 3:
        return None
    pts = [3 if (r.fthg > r.ftag and r.home == team) or (r.ftag > r.fthg and r.away == team) else (1 if r.fthg == r.ftag else 0)
           for r in g.itertuples()]
    return float(np.mean(pts))


def _liga_de(team: str, fecha) -> str | None:
    """Primera («1») o Segunda («2») si el equipo juega esa liga esta temporada; si no, None (categoría inferior)."""
    for liga in ("1", "2"):
        with sqlite3.connect(DBS[liga]) as con:
            s = pd.read_sql("SELECT MAX(season) s FROM matches WHERE date <= ?", con, params=(str(pd.Timestamp(fecha).date()),)).s.iloc[0]
            n = pd.read_sql("SELECT COUNT(*) n FROM matches WHERE season=? AND (home=? OR away=?)", con, params=(s, team, team)).n.iloc[0]
        if n:
            return liga
    return None


def _norm_f(s: str) -> str:
    import re
    import unicodedata
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\b(femenino|femenina|fem|women|cf|fc|club|sad|cd|ud|sd|rcd|ca|rc)\b", " ", s)
    return re.sub(r"[^a-z]+", " ", s).strip()


def ligaf_prob(local: str, visitante: str, fecha) -> dict | None:
    """Partido de Liga F: el mismo modelo que el panel de Liga F (ataque y defensa con los partidos anteriores)."""
    from . import ligaf
    try:
        df = pd.read_json(ligaf.DIR / "partidos.json", orient="records")
    except (OSError, ValueError):
        return None
    df["date"] = pd.to_datetime(df.date, utc=True).dt.tz_convert("Europe/Madrid")
    ix = {_norm_f(t): t for t in set(df.home) | set(df.away)}
    h, a = ix.get(_norm_f(local)), ix.get(_norm_f(visitante))
    if not h or not a:
        return None
    g = df[(df.home == h) & (df.away == a)]
    if g.empty:
        return None
    f = pd.Timestamp(fecha)
    f = f.tz_localize("Europe/Madrid") if f.tzinfo is None else f
    x = g.loc[(g.date - f).abs().idxmin()]
    if abs((x.date - f).days) > 6:
        return None
    M = ligaf.model(df, x.date)
    if not M:
        return None
    ph, pd_, pa, lh, la = ligaf.probs(M, h, a)
    return {"p": [float(ph), float(pd_), float(pa)], "lh": float(lh), "la": float(la), "ligaf": True}


_SCHED: dict = {}


def _europeo(espanol: str, rival: str, fecha) -> bool:
    """¿Partido europeo? Si el rival es un club europeo conocido o si, en el calendario de ESPN en caché, el equipo
    español juega ese día (±1) en la Champions, la Europa League o la Conference."""
    from .quiniela_src import EUROPEOS
    from .teams import canonical
    if rival in EUROPEOS:
        return True
    f = pd.Timestamp(fecha).normalize()
    y = f.year if f.month >= 7 else f.year - 1
    if y not in _SCHED:
        ev = []
        for base in (config.ROOT / "data" / "raw" / "context", config.ROOT / "data" / "segunda" / "raw" / "context"):
            for p in base.glob(f"espn_sched_*_{y}.json"):
                try:
                    d = json.loads(p.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    continue
                for e in d.get("events", []):
                    lg = (e.get("league") or {}).get("name") or ""
                    if not any(k in lg for k in ("Champions", "Europa", "Conference")):
                        continue
                    eqs = [canonical(c["team"]["displayName"]) for c in e["competitions"][0].get("competitors", [])]
                    ev.append((pd.Timestamp(e["date"]).tz_convert("Europe/Madrid").tz_localize(None).normalize(), set(eqs)))
        _SCHED[y] = ev
    return any(espanol in eqs and abs((d - f).days) <= 1 for d, eqs in _SCHED[y])


def noche_europea(partidos: list[dict]) -> bool:
    """Jornada de copas europeas: tres o más clubes europeos conocidos entre los equipos (como en quiniela_src)."""
    from .quiniela_src import EUROPEOS
    return len({x[k] for x in partidos for k in ("local", "visitante")} & EUROPEOS) >= 3


def copa_prob(local: str, visitante: str, fecha, europea: bool = False) -> dict:
    h, a = canon(local), canon(visitante)
    lh, la = _liga_de(h, fecha), _liga_de(a, fecha)
    if lh is None and la is None:   # ninguno juega Primera ni Segunda: Liga F con su modelo; si no, sin pronóstico
        r = ligaf_prob(local, visitante, fecha)   # (el de Copa, sin categoría ni puntos, daba siempre 37/27/36; 11/12/2026)
        return {"local": h, "visitante": a, **(r or {"p": None, "sin_modelo": True})}
    if europea or _europeo(h if lh else a, a if lh else h, fecha):   # noche europea: el rival no es de una categoría inferior
        return {"local": h, "visitante": a, "p": None, "sin_modelo": True}   # (salía Arsenal-Madrid 5/17/79; 11/12/2026)
    ph = (_ppg(lh, h, fecha) if lh else None)
    pa = (_ppg(la, a, fecha) if la else None)
    x = (NIVEL.get(lh, 0) - NIVEL.get(la, 0), (ph - 1.35) if ph is not None else 0.0, (pa - 1.35) if pa is not None else 0.0)
    z = {k: b + sum(c * v for c, v in zip(w, x)) for k, (b, w) in COPA_COEF.items()}
    ex = {k: np.exp(v) for k, v in z.items()}
    t = sum(ex.values())
    return {"local": h, "visitante": a, "p": [float(ex[k] / t) for k in SIGNS], "copa": True,
            "categorias": [{"1": "Primera", "2": "Segunda"}.get(lh, "inferior"), {"1": "Primera", "2": "Segunda"}.get(la, "inferior")]}


def choose_signs(rows: list[dict], dobles: int = 4, triples: int = 0) -> None:
    """Fijo = signo más probable; dobles/triples donde más sube log P(acierto)."""
    for r in rows:
        if r.get("p"):
            order = np.argsort(r["p"])[::-1]
            r["orden"] = [int(i) for i in order]
            r["signo"] = SIGNS[order[0]]
            r["p_acierto"] = r["p"][order[0]]
    cand = [r for r in rows[:14] if r.get("p")]
    # Reparto óptimo (programación dinámica): con exactamente `dobles` dobles y `triples` triples, el que maximiza
    # la probabilidad de acertar los 14 (suma de log de lo que cubre cada partido). Es lo mismo que hace la página.
    dobles, triples = min(dobles, len(cand)), min(triples, max(0, len(cand) - dobles))
    opts = []
    for r in cand:
        o = r["orden"]
        opts.append({"fijo": r["p"][o[0]], "doble": r["p"][o[0]] + r["p"][o[1]], "triple": 1.0})
    f = {(0, 0): (0.0, [])}
    for op in opts:
        g = {}
        for (d, t), (v, path) in f.items():
            for k, dd, tt in (("fijo", 0, 0), ("doble", 1, 0), ("triple", 0, 1)):
                x, y = d + dd, t + tt
                if x > dobles or y > triples:
                    continue
                nv = v + np.log(max(op[k], 1e-12))
                if (x, y) not in g or nv > g[(x, y)][0] + 1e-12:
                    g[(x, y)] = (nv, path + [k])
        f = g
    for r, k in zip(cand, f[(dobles, triples)][1]):
        if k == "triple":
            r["signo"], r["p_acierto"], r["tipo"] = "1X2", 1.0, "triple"
        elif k == "doble":
            a, b = sorted(r["orden"][:2])
            r["signo"], r["p_acierto"], r["tipo"] = SIGNS[a] + SIGNS[b], r["p"][a] + r["p"][b], "doble"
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
    eu = noche_europea(spec.get("partidos", []))
    rows = []
    for i, x in enumerate(spec.get("partidos", [])[:15], 1):
        r = _find(probs, x["local"], x["visitante"], spec.get("fecha")) if not probs.empty else None
        if r is None:   # fuera de la Liga (Copa): modelo de categoría y fuerza
            r = copa_prob(x["local"], x["visitante"], spec.get("fecha") or pd.Timestamp.today(), eu)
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
        t = d["tablero"]
        eu = noche_europea(d.get("spec", {}).get("partidos", []))
        for r in t.get("partidos", []):   # el modelo de Copa no servía aquí: daba 37/27/36 a dos equipos de fuera de la Liga
            if r.get("copa") and (eu or r.get("categorias") == ["inferior", "inferior"]):   # o trataba a un club europeo como
                r["p"], r["sin_modelo"] = None, True                                       # de categoría inferior (11/12/2026)
                for k in ("signo", "p_acierto", "tipo", "orden"):
                    r.pop(k, None)
        return t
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


def resumen_nuestra() -> list[dict]:
    """Nuestra quiniela de cada jornada frente al resultado, para Interno. El resultado sale del escrutinio oficial
    (data/quiniela_oficial.json, por número de partido) y, si falta, de nuestras bases de Primera y Segunda.
    Solo cuenta lo que se guardó antes de la jornada (el tablero guardado no se reescribe). Los totales (apuestas,
    esperados) salen de los signos que de verdad dimos: en las noches europeas hay partidos sin signo."""
    try:
        of = json.loads((config.ROOT / "data" / "quiniela_oficial.json").read_text(encoding="utf-8"))
    except Exception:
        of = {}
    res = _results()
    out = []
    for w in weeks():
        rows = w["tablero"]["partidos"]
        o = {p["n"]: p for p in (of.get(w["fecha"]) or {}).get("partidos", [])}
        filas = []
        viejo = pd.Timestamp(w["fecha"]) <= pd.Timestamp.today().normalize() - pd.Timedelta(days=3)
        for r in rows[:15]:
            g, fin = None, False
            # mismo número, mismo partido (como la Quiniela pública: la lista oficial a veces cambia la forma de un nombre)
            if r["n"] in o and o[r["n"]].get("goles") is not None:
                # la fuente oficial a veces deja «final» sin marcar: con marcador y la jornada de hace 3 días o más, está
                # terminado (la misma regla que la Quiniela pública)
                g, fin = tuple(o[r["n"]]["goles"]), bool(o[r["n"]].get("final")) or viejo
            elif r.get("match_id") in res:
                g, fin = res[r["match_id"]], True
            s = r.get("signo") or ""
            if r["n"] == 15:
                pl = [x[0] for x in (w["tablero"].get("pleno") or [])[:1]]
                real = _pleno_bucket(g) if g and fin else None
                filas.append({"n": 15, "local": r["local"], "visitante": r["visitante"], "signo": pl[0] if pl else "",
                              "goles": g, "real": real, "hit": (real in pl) if real and pl else None, "fin": fin,
                              "sin_dato": viejo and g is None})
                continue
            real = _sign(g) if g and fin else None
            filas.append({"n": r["n"], "local": r["local"], "visitante": r["visitante"], "signo": s, "goles": g,
                          "real": real, "hit": (real in s) if real and s else None, "fin": fin, "sin_dato": viejo and g is None,
                          "p_real": (r["p"]["1X2".index(real)] if r.get("p") and real else None),
                          "p_signo": (sum(r["p"]["1X2".index(c)] for c in s) if r.get("p") and s else None)})
        h = [f for f in filas[:14] if f["hit"] is not None]
        con = [f for f in filas[:14] if f["signo"]]
        ps = [f["p_signo"] for f in con if f["p_signo"] is not None]
        out.append({"fecha": w["fecha"], "filas": filas, "aciertos": sum(f["hit"] for f in h), "jugados": len(h),
                    "con_signo": len(con), "apuestas": int(np.prod([len(f["signo"]) for f in con])) if con else 0,
                    "esperados": float(sum(ps)) if ps else None})
    return out
