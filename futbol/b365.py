"""Cuota «estilo bet365»: cómo convierte bet365 una probabilidad en cuota.

bet365 parte de una probabilidad parecida a la real y le añade su margen, que no es plano:
a los favoritos les paga casi lo justo (~3 %) y a lo improbable le recorta mucho (10-20 %,
sesgo favorito-sorpresa). Aquí se aprende esa curva con sus cuotas reales históricas de LaLiga
(1X2, más/menos 2,5 y hándicap asiático, vía football-data) frente a la probabilidad justa de
referencia (Pinnacle / media del mercado sin margen).

Para los mercados de los que no hay histórico de bet365 (córners, tarjetas, tiros, combinadas
de «crear apuesta"...) se aplica la misma curva por un factor de familia, que se corrige con las
cuotas que el usuario apunta en el panel (data/b365_usuario.json): cada cuota vista en la app
enseña al modelo cuánto margen pone bet365 en ese tipo de mercado.
"""
from __future__ import annotations

import json
from functools import lru_cache

import numpy as np
import pandas as pd

from . import config, db

MODEL = config.DATA_DIR / "b365_modelo.json"
USER = config.DATA_DIR / "b365_usuario.json"
GRID = np.array([0.02, 0.05, 0.08, 0.12, 0.17, 0.23, 0.30, 0.38, 0.46, 0.55, 0.65, 0.75, 0.85, 0.95])
# factor extra sobre la curva por familia de mercado, antes de ver cuotas del usuario
# Margen extra de bet365 sobre la curva de 1X2/goles, por familia (a priori; se corrige con las cuotas reales
# que apunta el usuario). En mercados secundarios y de jugador bet365 cobra bastante más que en el 1X2.
PRIOR = {"principal": 1.0, "goles": 1.03, "equipo": 1.06, "corners": 1.09, "tarjetas": 1.10, "tiros": 1.12,
         "faltas": 1.12, "mitades": 1.06, "marcador": 1.20, "jugador": 1.15, "crear_apuesta": 1.0, "otros": 1.08}
PRIOR_N = 6          # peso del factor a priori, en «cuotas vistas»


GROUP_FAM = {"Resultado": "principal", "Hándicap": "principal", "Goles": "goles", "Goles por equipo": "equipo",
             "Mitades": "mitades", "Marcador": "marcador", "Córners": "corners", "Tarjetas": "tarjetas",
             "Tiros": "tiros", "Faltas": "faltas", "Crear apuesta": "crear_apuesta"}


def family(market: str) -> str:
    from . import markets as mk
    if market in ("1X2", "TOT2.5", "AH"):
        return "principal"
    m = mk.BY_KEY.get(market)
    return GROUP_FAM.get(m.group, "otros") if m else "otros"


def _pairs(m: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """(probabilidad justa de referencia, cuota bet365) de cada selección histórica."""
    P, O = [], []
    for ref, b3 in ((["odds_h", "odds_d", "odds_a"], ["b365_h", "b365_d", "b365_a"]),
                    (["odds_o25", "odds_u25"], ["b365_o25", "b365_u25"])):
        d = m.dropna(subset=ref + b3)
        r, b = d[ref].to_numpy(float), d[b3].to_numpy(float)
        ok = (r > 1).all(1) & (b > 1).all(1)
        inv = 1 / r[ok]
        P.append((inv / inv.sum(1, keepdims=True)).ravel())
        O.append(b[ok].ravel())
    return np.concatenate(P), np.concatenate(O)


def fit(first_season: str = "2019-20") -> dict:
    m = db.load_matches()
    m = m[m.played & (m.season >= first_season)]
    p, o = _pairs(m)
    ratio = 1 / (p * o)                       # 1 + margen aplicado a esa selección
    lp, lg = np.log(p), np.log(GRID)
    pts = []
    for g in lg:                               # mediana local (ventana en escala log)
        w = np.abs(lp - g) < 0.25
        if w.sum() >= 30:
            pts.append(float(np.median(ratio[w])))
        else:
            pts.append(np.nan)
    pts = pd.Series(pts).interpolate(limit_direction="both").to_numpy()
    pred = 1 / (p * np.interp(lp, lg, pts))
    err = np.abs(pred / o - 1)
    out = {"grid": GRID.tolist(), "ratio": [round(float(x), 4) for x in pts], "n": int(len(p)),
           "error_mediano": round(float(np.median(err)), 4), "error_p80": round(float(np.quantile(err, 0.8)), 4),
           "desde": first_season}
    MODEL.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    _model.cache_clear()
    return out


@lru_cache(maxsize=1)
def _model() -> dict:
    if not MODEL.exists():
        try:
            return fit()
        except Exception:
            return {"grid": GRID.tolist(), "ratio": [1.04] * len(GRID)}
    return json.loads(MODEL.read_text(encoding="utf-8"))


def curve(p) -> np.ndarray:
    md = _model()
    return np.interp(np.log(np.clip(p, 0.01, 0.99)), np.log(md["grid"]), md["ratio"])


def user_rows() -> list[dict]:
    if not USER.exists():
        return []
    try:
        rows = json.loads(USER.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []
    return [r for r in rows if isinstance(r, dict) and 0.01 < float(r.get("p", 0)) < 0.99 and 1.01 < float(r.get("q", 0)) < 200]


@lru_cache(maxsize=1)
def factors() -> dict:
    """Factor por familia: a priori, corregido con las cuotas que ha apuntado el usuario."""
    out = {}
    rows = user_rows()
    for fam, prior in PRIOR.items():
        obs = [1 / (float(r["p"]) * float(r["q"])) / float(curve(float(r["p"]))) for r in rows if r.get("fam") == fam]
        obs = [x for x in obs if 0.7 < x < 1.6]              # descarta erratas al teclear
        out[fam] = {"factor": (PRIOR_N * prior + sum(obs)) / (PRIOR_N + len(obs)), "vistas": len(obs)}
    return out


def odds(p, market: str | None = None, fam: str | None = None):
    """Cuota estimada de bet365 para la probabilidad p (número o array)."""
    fam = fam or (family(market) if market else "otros")
    f = factors().get(fam, {"factor": PRIOR.get(fam, 1.04)})["factor"]
    arr = np.asarray(p, dtype=float)
    o = 1 / (np.maximum(arr, 1e-6) * curve(arr) * f)
    return float(o) if o.ndim == 0 else o


def summary() -> str:
    md = _model()
    fs = factors()
    seen = ", ".join(f"{k} {v['vistas']}" for k, v in fs.items() if v["vistas"])
    return (f"Curva bet365 con {md.get('n', 0)} cuotas reales (error típico ±{100 * md.get('error_mediano', 0):.1f} %)"
            + (f" · cuotas apuntadas por ti: {seen}" if seen else ""))
