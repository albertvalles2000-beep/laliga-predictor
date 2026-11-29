"""Probabilidad del MODELO para cada tesis del analista (con la última predicción en vivo del partido).

Sirve para dos cosas:
  - el dossier muestra, por estadística, la probabilidad de cada umbral: la confianza de una tesis parte
    de ese número y solo se aparta con un motivo explícito (así no se escribe «a ojo» ni con optimismo);
  - al guardar la previa se registra p_modelo en cada tesis; la autopsia compara después el error del
    analista con el del modelo: si el analista no lo mejora, que no se aparte de él.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import db
from . import markets as mk

TEAM = {"tiros": ("hs", "as"), "tiros_puerta": ("hst", "ast"), "corners": ("hc", "ac"), "tarjetas": ("hcards", "acards")}


def dists(match_id: str, before: str | None = None) -> dict:
    """{stat: pmf (array) | {"p": prob} } para las comprobaciones del vocabulario de tesis.
    `before`: usar solo la última predicción emitida antes de ese instante (ISO, UTC)."""
    cut = " AND created_at < ?" if before else ""
    args = (match_id, before) if before else (match_id,)
    c = db.query("SELECT run_id, market, outcome, prob, prob_raw FROM catalog WHERE kind='live' AND match_id=?" + cut, args)
    if c.empty:
        return {}
    c = c[c.run_id == c.run_id.max()]
    raw = {(a, b): v for a, b, v in zip(c.market, c.outcome, c.prob_raw)}
    cal = {(a, b): v for a, b, v in zip(c.market, c.outcome, c.prob)}
    out = {}
    try:
        lh, la = -np.log(max(raw[("L_TOT0.5", "menos")], 1e-9)), -np.log(max(raw[("V_TOT0.5", "menos")], 1e-9))
        f = float(np.clip(-np.log(max(raw.get(("H1_TOT0.5", "menos"), np.exp(-(lh + la) * 0.44)), 1e-9)) / (lh + la), 0.3, 0.6))
        out["goles_local"], out["goles_visitante"] = mk._nb_pmf(lh, 0, 15), mk._nb_pmf(la, 0, 15)
        out["goles_total"] = np.convolve(out["goles_local"], out["goles_visitante"])
        out["goles_1a_parte"] = mk._nb_pmf((lh + la) * f, 0, 15)
    except KeyError:
        pass
    if ("BTTS", "sí") in cal:
        out["ambos_marcan"] = {"p1": cal[("BTTS", "sí")]}
    if ("1X2", "1") in cal:
        out["resultado"] = {k: cal[("1X2", k)] for k in ("1", "X", "2")}
    pe = db.query("SELECT run_id, model, market, outcome, value FROM predictions WHERE kind='live' AND match_id=? "
                  "AND market IN ('EXP','DISP')" + cut, args)
    if not pe.empty:
        pe = pe[pe.run_id == pe.run_id.max()]
        g = pe[pe.model == "ml"] if (pe.model == "ml").any() else pe
        E = dict(zip(g[g.market == "EXP"].outcome, g[g.market == "EXP"].value))
        D = dict(zip(g[g.market == "DISP"].outcome, g[g.market == "DISP"].value))
        nb = lambda k: mk._nb_pmf(float(E[k]), float(D.get(k, 0) or 0), 60) if k in E else None
        for name, (h, a) in TEAM.items():
            ph, pa = nb(h), nb(a)
            if ph is not None and pa is not None:
                out[f"{name}_local"], out[f"{name}_visitante"] = ph, pa
                if name != "tiros_puerta" and name != "tiros":
                    out[f"{name}_total"] = np.convolve(ph, pa)
        if "fouls" in E:
            out["faltas_total"] = mk._nb_pmf(float(E["fouls"]), float(D.get("fouls", 0) or 0), 80)
        if "hposs" in E:
            out["posesion_local"] = mk._normal_pmf(float(E["hposs"]), float(D.get("hposs", 8) or 8), 100)
    jp = db.query("SELECT run_id, jugador, market, prob FROM player_preds WHERE kind='live' AND match_id=?" + cut, args)
    if not jp.empty:
        jp = jp[jp.run_id == jp.run_id.max()]
        out["_jugadores"] = {(m_, j): p for j, m_, p in zip(jp.jugador, jp.market, jp.prob)}
    return out


def prob(thesis: dict, D: dict) -> float | None:
    """P(la tesis se cumple) según el modelo, o None si el modelo no cubre esa comprobación."""
    stat, op, val = thesis.get("stat", ""), thesis.get("op"), thesis.get("valor")
    if ":" in stat:
        kind, name = stat.split(":", 1)
        mkey = {"jugador_tarjeta": "tarjeta", "jugador_gol": "gol", "jugador_tiros_puerta": "tiro_puerta"}.get(kind)
        if kind == "jugador_tiros" and op == ">=" and float(val) == 2:
            mkey = "tiros2"
        if not mkey or "_jugadores" not in D or not (op in (">=",) and float(val) == (2 if mkey == "tiros2" else 1)):
            return None
        from .analyst import _plain
        for (m_, j), p in D["_jugadores"].items():
            if m_ == mkey and _plain(j) == _plain(name):
                return float(p)
        return None
    if stat == "resultado" and "resultado" in D:
        r = D["resultado"]
        return float(r.get(str(val), 0)) if op == "==" else float(1 - r.get(str(val), 0)) if op == "!=" else None
    if stat == "ambos_marcan" and "ambos_marcan" in D:
        p1 = D["ambos_marcan"]["p1"]
        want = (op in ("==", ">=") and float(val) >= 1) or (op == "!=" and float(val) == 0)
        return float(p1 if want else 1 - p1)
    pmf = D.get(stat)
    if pmf is None or isinstance(pmf, dict):
        return None
    k = np.arange(len(pmf))
    v = float(val)
    mask = {">": k > v, ">=": k >= v, "<": k < v, "<=": k <= v, "==": k == v, "!=": k != v}.get(op)
    return None if mask is None else float(pmf[mask].sum())


def table(D: dict) -> list[str]:
    """Líneas de Markdown para el dossier: media y P(≥ umbral) de cada estadística."""
    lines = []
    order = ["goles_local", "goles_visitante", "goles_total", "goles_1a_parte", "tiros_local", "tiros_visitante",
             "tiros_puerta_local", "tiros_puerta_visitante", "corners_local", "corners_visitante", "corners_total",
             "tarjetas_local", "tarjetas_visitante", "tarjetas_total", "faltas_total", "posesion_local"]
    for s in order:
        pmf = D.get(s)
        if pmf is None or isinstance(pmf, dict):
            continue
        k = np.arange(len(pmf))
        mean = float((k * pmf).sum())
        step = 5 if s == "posesion_local" else 2 if mean > 12 else 1
        lo = max(1, int(mean) - 2 * step)
        ths = [lo + i * step for i in range(6)]
        cells = " · ".join(f"≥{t}: {100 * float(pmf[k >= t].sum()):.0f}%" for t in ths)
        lines.append(f"- {s}: media {mean:.1f} · {cells}")
    if "ambos_marcan" in D:
        lines.append(f"- ambos_marcan: {100 * D['ambos_marcan']['p1']:.0f}%")
    if "resultado" in D:
        r = D["resultado"]
        lines.append(f"- resultado: 1 {100 * r['1']:.0f}% · X {100 * r['X']:.0f}% · 2 {100 * r['2']:.0f}%")
    return lines
