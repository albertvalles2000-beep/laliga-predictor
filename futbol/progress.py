"""¿Estamos mejorando? Métricas de aprendizaje a lo largo del tiempo.

Se calcula a partir del archivo (reports/archivo/*.json, ver archive.py), que guarda para cada partido
las ~312 selecciones con su probabilidad previa y si se cumplieron:
  - error medio (Brier) de las selecciones, jornada a jornada en la temporada actual, frente a la
    referencia de las tres temporadas anteriores (mismo modelo, simulado);
  - lo mismo por familia de mercado;
  - calibración: cuando decimos X %, ¿se cumple X %?;
  - tesis del analista y mercados seguros en vivo.
Más bajo es mejor en el Brier: 0 = acierto perfecto; 0,25 = decir siempre 50 %.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from . import archive


def _load(season: str) -> dict:
    p = archive.OUT / f"{season}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def _rows(data: dict, sel: list, info: dict) -> pd.DataFrame:
    out = []
    for mid, m in data.items():
        md = info.get(mid, (None, None))
        for i, p, r in m["r"]:
            if r == 2:
                continue
            out.append((mid, md[0], md[1], m["src"], sel[i][1], p / 100, r))
    return pd.DataFrame(out, columns=["match_id", "matchday", "date", "src", "grp", "p", "y"])


def compute() -> dict | None:
    idx_path = archive.OUT / "indice.json"
    if not idx_path.exists():
        return None
    idx = json.loads(idx_path.read_text(encoding="utf-8"))
    sel = idx["sel"]
    info = {m[0]: (m[3], m[1]) for m in idx["m"]}
    seasons = sorted({m[2] for m in idx["m"]})
    if len(seasons) < 2:
        return None
    cur, refs = seasons[-1], seasons[-4:-1]
    df = _rows(_load(cur), sel, info)
    ref = pd.concat([_rows(_load(s), sel, info) for s in refs], ignore_index=True)
    if df.empty or ref.empty:
        return None
    for d in (df, ref):
        d["b"] = (d.p - d.y) ** 2
    ref_b = float(ref.b.mean())
    # Brier por partido y luego por jornada (cada partido pesa lo mismo)
    pm = df.groupby(["match_id", "matchday", "src"], as_index=False).b.mean()
    jd = pm.groupby("matchday").agg(b=("b", "mean"), n=("b", "size"),
                                    live=("src", lambda s: int((s == "live").sum()))).reset_index()
    jd = jd.sort_values("matchday")
    live = df[df.src == "live"]
    sim = df[df.src != "live"]
    # por familia
    fam = []
    for g in sorted(set(ref.grp)):
        r_ = ref[ref.grp == g].b.mean()
        s_ = sim[sim.grp == g].b.mean() if (sim.grp == g).any() else np.nan
        l_ = live[live.grp == g].b.mean() if (live.grp == g).any() else np.nan
        fam.append({"grupo": g, "ref": float(r_), "temporada": float(s_) if s_ == s_ else None,
                    "vivo": float(l_) if l_ == l_ else None, "n_vivo": int((live.grp == g).sum())})
    # calibración (temporada actual entera y solo en vivo)
    bins = [0.5, 0.6, 0.7, 0.8, 0.9, 1.01]
    cal = []
    for a, b in zip(bins, bins[1:]):
        s = df[(df.p >= a) & (df.p < b)]
        lv = live[(live.p >= a) & (live.p < b)]
        cal.append({"tramo": f"{round(100 * a)}–{min(100, round(100 * b))} %", "pred": float(s.p.mean()) if len(s) else None,
                    "real": float(s.y.mean()) if len(s) else None, "n": int(len(s)),
                    "pred_vivo": float(lv.p.mean()) if len(lv) else None,
                    "real_vivo": float(lv.y.mean()) if len(lv) else None, "n_vivo": int(len(lv))})
    return {"temporada": cur, "referencia": refs, "ref_b": ref_b, "jornadas": jd.to_dict("records"),
            "temporada_b": float(sim.b.mean()) if len(sim) else None,
            "vivo_b": float(live.b.mean()) if len(live) else None,
            "n_vivo": int(live.match_id.nunique()), "n_temporada": int(df.match_id.nunique()),
            "familias": fam, "calibracion": cal}


def theses() -> dict:
    """Tesis del analista comprobadas, en orden cronológico (acierto acumulado frente a confianza)."""
    from . import analyst, db
    try:
        au = analyst.autopsy(db.load_matches())
    except Exception:
        return {}
    if au is None or au.empty:
        return {}
    a = au[au.estado.isin(["acierto", "fallo"])]
    if a.empty:
        return {}
    y = (a.estado == "acierto").astype(float)
    c = a.confianza.astype(float)
    return {"n": int(len(a)), "acierto": float(y.mean()), "confianza": float(c.mean()),
            "brier": float(((c - y) ** 2).mean()), "partidos": int(a.match_id.nunique())}
