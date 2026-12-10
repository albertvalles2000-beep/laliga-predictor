"""Revisión semanal de errores: dónde se equivocó más el modelo y si hay un patrón que corregir.

Para cada partido jugado se toma la ÚLTIMA predicción emitida antes del inicio y se compara con lo que pasó:
- 1X2: probabilidad que dimos al resultado real (sorpresa = poca probabilidad).
- Estadísticas (goles, córners, tarjetas, tiros, faltas...): error estandarizado z = (real - esperado) / desviación
  (binomial negativa con la sobredispersión aprendida). |z| > 2 es un fallo grande.
- Tesis del analista falladas con confianza alta.
Además, sesgo de cada estadística en la jornada y en lo que va de temporada: solo se habla de «patrón» si
el sesgo acumulado es significativo (|t| >= 2 con al menos 30 partidos); si no, es ruido de una semana.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from . import config, db, recap

OUT = config.DATA_DIR / "errores"

STATS = {   # estadística -> (nombre, real a partir del partido, clave de dispersión)
    "home_goals": ("Goles local", lambda r: r.fthg, None), "away_goals": ("Goles visitante", lambda r: r.ftag, None),
    "hc": ("Córners local", lambda r: r.hc, "hc"), "ac": ("Córners visitante", lambda r: r.ac, "ac"),
    "hcards": ("Tarjetas local", lambda r: r.hy + (r.hr if r.hr == r.hr else 0), "hcards"),
    "acards": ("Tarjetas visitante", lambda r: r.ay + (r.ar if r.ar == r.ar else 0), "acards"),
    "hst": ("Tiros a puerta local", lambda r: r.hst, "hst"), "ast": ("Tiros a puerta visitante", lambda r: r.ast, "ast"),
    "hs": ("Tiros local", lambda r: r.hs, "hs"), "as": ("Tiros visitante", lambda r: r.as_, "as"),
    "fouls": ("Faltas totales", lambda r: r.hf + r.af, "fouls"),
}


def _preds(matches: pd.DataFrame, kind: str = "live") -> pd.DataFrame:
    p = db.query("SELECT match_id, market, outcome, value, created_at, run_id FROM predictions "
                 "WHERE kind=? AND model='blend' AND market IN ('EXP','DISP','1X2')", (kind,))
    if p.empty:
        return p
    if kind == "live":
        p = recap.pre_kickoff(p, matches)
    last = p.sort_values("created_at").groupby("match_id").run_id.last()
    return p[p.run_id == p.match_id.map(last)]


def records(matches: pd.DataFrame | None = None, kind: str = "live") -> pd.DataFrame:
    """Una fila por partido jugado y estadística: esperado, real, z."""
    matches = db.load_matches() if matches is None else matches
    p = _preds(matches, kind)
    if p.empty:
        return pd.DataFrame()
    info = matches[matches.played].set_index("match_id")
    rows = []
    for mid, g in p.groupby("match_id"):
        if mid not in info.index:
            continue
        r = info.loc[mid]
        exp = dict(zip(g[g.market == "EXP"].outcome, g[g.market == "EXP"].value))
        disp = dict(zip(g[g.market == "DISP"].outcome, g[g.market == "DISP"].value))
        x = dict(zip(g[g.market == "1X2"].outcome, g[g.market == "1X2"].value))
        res = "H" if r.fthg > r.ftag else ("D" if r.fthg == r.ftag else "A")
        base = {"match_id": mid, "fecha": r.date, "jornada": r.get("matchday"), "partido": f"{r.home} - {r.away}",
                "marcador": f"{int(r.fthg)}-{int(r.ftag)}"}
        if x:
            fav = max(x, key=x.get)
            rows.append({**base, "stat": "1X2", "nombre": "Resultado", "esperado": x.get(res), "real": res,
                         "z": np.nan, "p_real": x.get(res), "fav": fav, "p_fav": x[fav]})
        for k, (name, f, dk) in STATS.items():
            if k not in exp:
                continue
            try:
                y = float(f(r))
            except Exception:
                continue
            if y != y:
                continue
            mu = float(exp[k])
            a = float(disp.get(dk, 0) or 0) if dk else 0.0
            sd = np.sqrt(mu + a * mu * mu)
            rows.append({**base, "stat": k, "nombre": name, "esperado": mu, "real": y, "z": (y - mu) / sd if sd > 0 else np.nan})
    return pd.DataFrame(rows)


def _ultima_jornada(R: pd.DataFrame) -> int:
    """La última jornada de verdad: entre las que tienen al menos la mitad de sus partidos jugados, la de fecha mediana
    más reciente. No vale la jornada de número más alto: Real Sociedad-Real Madrid (J23) se adelantó al 6/12/2026 por
    la Supercopa y la revisión del lunes 7/12 salió con dos partidos en vez de la J15. Tampoco la de la fecha máxima: el
    Rayo-Athletic de la J8 se terminó el 9/12."""
    u = R.drop_duplicates("match_id").dropna(subset=["jornada"]).copy()
    if u.empty:
        return int(R.jornada.max())
    u["fecha"] = pd.to_datetime(u.fecha, errors="coerce")
    g = u.groupby("jornada").agg(n=("match_id", "size"), f=("fecha", "median"))
    g = g[g.n >= max(3, g.n.max() / 2)]
    return int(g.f.idxmax()) if not g.empty else int(R.jornada.max())


def review(matches: pd.DataFrame | None = None, jornada: int | None = None) -> dict:
    matches = db.load_matches() if matches is None else matches
    R = records(matches)
    if R.empty:
        return {}
    R["jornada"] = pd.to_numeric(R.jornada, errors="coerce")
    season = matches[matches.played].season.max()
    R = R[R.match_id.str.startswith(season)]
    jornada = _ultima_jornada(R) if jornada is None else jornada
    # sesgo de temporada: predicciones reales previas al partido y, donde no las hay, el backtest
    # (también fuera de muestra: cada partido se predijo solo con lo anterior)
    B = records(matches, "backtest")
    if not B.empty:
        B = B[B.match_id.str.startswith(season) & ~B.match_id.isin(set(R.match_id))]
        B["jornada"] = pd.to_numeric(B.jornada, errors="coerce")
    U = pd.concat([R, B], ignore_index=True)
    J = U[U.jornada == jornada]
    S = U[U.stat != "1X2"]
    out = {"jornada": jornada, "temporada": season, "partidos": int(J.match_id.nunique()),
           "con_prediccion_real": int(J.match_id.isin(set(R.match_id)).sum() and J[J.match_id.isin(set(R.match_id))].match_id.nunique())}
    # 1X2: sorpresas de la jornada y calibración del favorito
    x = J[J.stat == "1X2"]
    out["resultado"] = {"favorito_gana": int((x.fav == x.real).sum()), "esperado_fav": float(x.p_fav.sum()),
                        "sorpresas": [{"partido": t.partido, "marcador": t.marcador, "p": float(t.p_real)}
                                      for t in x.sort_values("p_real").itertuples() if t.p_real < 0.25]}
    # fallos grandes por estadística
    big = J[(J.stat != "1X2") & (J.z.abs() >= 2)].sort_values("z", key=abs, ascending=False)
    out["fallos_grandes"] = [{"partido": t.partido, "stat": t.nombre, "esperado": round(float(t.esperado), 1),
                              "real": t.real, "z": round(float(t.z), 1)} for t in big.head(10).itertuples()]
    n_stat = int((J.stat != "1X2").sum())
    out["fallos_grandes_esperados"] = round(n_stat * 0.0455, 1)   # |z|>=2 por azar ~4,6 %
    out["fallos_grandes_n"] = int(len(big))
    # sesgo por estadística: jornada y temporada
    bias = []
    for k, g in S.groupby("stat"):
        gj = g[g.jornada == jornada]
        d = g.real - g.esperado
        t = float(d.mean() / (d.std(ddof=1) / np.sqrt(len(d)))) if len(d) > 2 and d.std() > 0 else 0.0
        bias.append({"stat": k, "nombre": STATS[k][0], "jornada": float((gj.real - gj.esperado).mean()) if len(gj) else None,
                     "temporada": float(d.mean()), "n": int(g.match_id.nunique()), "t": t,
                     "rel": float(d.mean() / g.esperado.mean()) if g.esperado.mean() else 0.0,
                     # 11 estadísticas a la vez: con |t| >= 2 saldría una «por azar» cada dos semanas;
                     # patrón solo con |t| >= 2,8 (corrección por comparaciones múltiples); 2-2,8 = vigilar
                     "patron": bool(abs(t) >= 2.8 and g.match_id.nunique() >= 30),
                     "vigilar": bool(2 <= abs(t) < 2.8 and g.match_id.nunique() >= 30)})
    out["sesgos"] = sorted(bias, key=lambda b: -abs(b["t"]))
    # tesis falladas con confianza alta
    try:
        from . import analyst
        A = analyst.autopsy(matches)
        A = A[A.match_id.isin(set(J.match_id))]
        bad = A[(A.estado == "fallo") & (A.confianza >= 0.75)]
        out["tesis"] = {"n": int(len(A[A.estado.isin(["acierto", "fallo"])])), "aciertos": int((A.estado == "acierto").sum()),
                        "esperado": float(A[A.estado.isin(["acierto", "fallo"])].confianza.sum()),
                        "falladas_confianza_alta": [{"partido": t.partido, "tesis": t.tesis, "confianza": float(t.confianza),
                                                     "real": t.real} for t in bad.itertuples()]}
    except Exception:
        out["tesis"] = {}
    out["conclusiones"] = conclusions(out)
    return out


def conclusions(o: dict) -> list[str]:
    c = []
    r = o["resultado"]
    if o.get("con_prediccion_real", 0) < o["partidos"]:
        c.append(f"De los {o['partidos']} partidos, {o['con_prediccion_real']} tienen predicción real guardada antes del inicio; "
                 "el resto se evalúa con el backtest (también sin ver el resultado).")
    c.append(f"Favorito: ganó {r['favorito_gana']} de {o['partidos']} (lo esperable era {r['esperado_fav']:.1f}).")
    c.append(f"Fallos grandes en estadísticas (|z| ≥ 2): {o['fallos_grandes_n']}, frente a {o['fallos_grandes_esperados']} esperables por azar."
             + (" Más de lo normal: revisar si comparten causa (árbitro, once, expulsión)." if o['fallos_grandes_n'] > 2 * max(o['fallos_grandes_esperados'], 1) else ""))
    pats = [b for b in o["sesgos"] if b["patron"]]
    if pats:
        for b in pats:
            c.append(f"Patrón en {b['nombre'].lower()}: {'nos quedamos cortos' if b['temporada'] > 0 else 'nos pasamos'} "
                     f"en {abs(b['temporada']):.2f} por partido ({b['rel']:+.0%}) en {b['n']} partidos (t = {b['t']:.1f}). Candidato a corregir.")
    for b in [b for b in o["sesgos"] if b.get("vigilar")]:
        c.append(f"A vigilar: {b['nombre'].lower()} {b['temporada']:+.2f} por partido ({b['rel']:+.0%}, t = {b['t']:.1f}, {b['n']} partidos). "
                 "Aún puede ser azar (son 11 estadísticas a la vez); no se corrige hasta que se confirme.")
    if not pats:
        top = o["sesgos"][0] if o["sesgos"] else None
        c.append("Ningún sesgo de temporada es significativo: los fallos de la jornada son compatibles con el azar."
                 + (f" El más marcado, {top['nombre'].lower()} ({top['temporada']:+.2f} por partido, t = {top['t']:.1f}, {top['n']} partidos)." if top else ""))
    t = o.get("tesis") or {}
    if t.get("n"):
        c.append(f"Tesis: {t['aciertos']} de {t['n']} (esperado {t['esperado']:.1f}); {len(t['falladas_confianza_alta'])} falladas con confianza ≥ 75 %.")
    return c


def save(o: dict) -> str:
    OUT.mkdir(parents=True, exist_ok=True)
    p = OUT / f"{o['temporada']}_j{o['jornada']:02d}.json"
    o = {**o, "creado": pd.Timestamp.now(tz="UTC").isoformat()}
    p.write_text(json.dumps(o, ensure_ascii=False, indent=1, default=str))
    return str(p)


def latest() -> dict | None:
    if not OUT.exists():
        return None
    # la guardada más reciente; por nombre «j9» iría detrás de «j14» y la J23 adelantada, detrás de la J15
    os_ = [json.loads(f.read_text()) for f in OUT.glob("*.json")]
    os_.sort(key=lambda o: (str(o.get("temporada", "")), str(o.get("creado", "")), int(o.get("jornada") or 0)))
    return os_[-1] if os_ else None


def to_markdown(o: dict) -> str:
    L = [f"# Revisión de errores · jornada {o['jornada']} ({o['temporada']})", ""] + [f"- {x}" for x in o["conclusiones"]]
    if o["resultado"]["sorpresas"]:
        L += ["", "## Resultados con poca probabilidad (< 25 %)"] + [f"- {s['partido']} {s['marcador']}: le dábamos {s['p']:.0%}" for s in o["resultado"]["sorpresas"]]
    if o["fallos_grandes"]:
        L += ["", "## Fallos grandes en estadísticas"] + [f"- {x['partido']} · {x['stat']}: esperado {x['esperado']}, real {x['real']:g} (z {x['z']:+.1f})" for x in o["fallos_grandes"]]
    L += ["", "## Sesgo por estadística (real − esperado)", "| Estadística | Jornada | Temporada | Partidos | t |", "|---|---|---|---|---|"]
    for b in o["sesgos"]:
        L.append(f"| {b['nombre']} | {b['jornada']:+.2f} | {b['temporada']:+.2f} | {b['n']} | {b['t']:+.1f}{' ⚠' if b['patron'] else (' ·' if b.get('vigilar') else '')} |"
                 if b["jornada"] is not None else f"| {b['nombre']} | – | {b['temporada']:+.2f} | {b['n']} | {b['t']:+.1f} |")
    t = o.get("tesis") or {}
    if t.get("falladas_confianza_alta"):
        L += ["", "## Tesis falladas con confianza alta"] + [f"- {x['partido']}: {x['tesis']} ({x['confianza']:.0%}; real {x['real']})" for x in t["falladas_confianza_alta"]]
    return "\n".join(L)
