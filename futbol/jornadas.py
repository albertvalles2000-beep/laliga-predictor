"""Métricas por partido jugado (pronóstico en vivo emitido antes del inicio) para el análisis de cada
jornada y el balance acumulado. Todo se compara con lo esperado: acertar al favorito de un 80 % no es mérito."""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from . import db
from .recap import REC_DESDE, es_recomendada, pre_kickoff


def records(matches: pd.DataFrame, autopsy: pd.DataFrame | None) -> pd.DataFrame:
    played = matches[matches.played]
    cat = db.query("SELECT match_id, run_id, created_at, market, outcome, prob FROM catalog WHERE kind='live' AND market='1X2'")
    if cat.empty:
        return pd.DataFrame()
    cat = pre_kickoff(cat, matches)
    cat = cat[cat.match_id.isin(set(played.match_id))]
    if cat.empty:
        return pd.DataFrame()
    cat = cat[cat.run_id == cat.groupby("match_id").run_id.transform("max")]
    p1 = cat.pivot_table(index="match_id", columns="outcome", values="prob", aggfunc="first")
    picks = db.query("SELECT run_id, created_at, ptype, match_id, legs, prob, result FROM picks WHERE kind='live' AND match_id IS NOT NULL")
    if not picks.empty:
        picks = pre_kickoff(picks, matches)
        picks = picks[picks.run_id == picks.groupby("match_id").run_id.transform("max")]
        picks = picks[es_recomendada(picks, REC_DESDE)]   # solo la recomendación de cada partido (como mucho dos)
    info = played.set_index("match_id")
    out = []
    for mid, row in p1.iterrows():
        r = info.loc[mid]
        real = "1" if r.fthg > r.ftag else "X" if r.fthg == r.ftag else "2"
        ps = {k: float(row.get(k, np.nan)) for k in ("1", "X", "2")}
        fav = max(ps, key=lambda k: ps[k] if ps[k] == ps[k] else -1)
        rec = {"match_id": mid, "jornada": int(r.matchday), "partido": f"{r.home} {int(r.fthg)}-{int(r.ftag)} {r.away}",
               "p_real": ps[real], "fav_hit": float(fav == real), "p_fav": ps[fav]}
        if autopsy is not None and not autopsy.empty:
            a = autopsy[(autopsy.match_id == mid) & autopsy.estado.isin(["acierto", "fallo"])]
            rec.update(tesis_ok=int((a.estado == "acierto").sum()), tesis_n=len(a), tesis_exp=float(a.confianza.astype(float).sum()))
        g = picks[picks.match_id == mid] if not picks.empty else picks
        for kind, pref in (("combos", "partido2"), ("seguros", "recomendada")):   # «con más cuota» y «la recomendada»
            x = g[(g.ptype == pref) & g.result.isin(["win", "lose"])] if len(g) else g
            rec[f"{kind}_ok"] = int((x.result == "win").sum()) if len(x) else 0
            rec[f"{kind}_n"] = len(x)
            rec[f"{kind}_exp"] = float(x.prob.sum()) if len(x) else 0.0
        out.append(rec)
    return pd.DataFrame(out)


def summarize(R: pd.DataFrame) -> dict:
    if R.empty:
        return {}
    s = lambda c: float(R[c].sum()) if c in R else 0.0
    return {"partidos": len(R), "fav_ok": int(s("fav_hit")), "fav_exp": s("p_fav"),
            "tesis_ok": int(s("tesis_ok")), "tesis_n": int(s("tesis_n")), "tesis_exp": s("tesis_exp"),
            "combos_ok": int(s("combos_ok")), "combos_n": int(s("combos_n")), "combos_exp": s("combos_exp"),
            "seguros_ok": int(s("seguros_ok")), "seguros_n": int(s("seguros_n")), "seguros_exp": s("seguros_exp"),
            "sorpresas": R.sort_values("p_real").head(3)[["partido", "p_real"]].to_dict("records")}
