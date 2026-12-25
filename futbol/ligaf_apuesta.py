"""«La apuesta de la jornada» de Liga F (18/12/2026, pedido del usuario: «primera, segunda y femenino tiene que ser igual»;
aprobado sabiendo que Liga F no tiene cuotas de casas y que su modelo está menos probado que el de Primera).

Liga F no tiene catálogo de mercados: con los goles esperados del modelo de `ligaf.py` (Poisson, con lo jugado antes del
partido) se calculan los mercados principales de Primera (1 X 2, doble oportunidad, empate apuesta no válida, hándicap, más
o menos goles y ambos marcan), la cuota se estima con la misma curva de margen que Primera usa cuando no hay cuota real
(`picks.est_odds`) y se elige igual que allí (`picks.recomendada`): en cada partido la más probable que se pague entre 1,50 y
1,80, y en la jornada la más probable de todas.

Cada apuesta se apunta antes del partido en `data/ligaf/apuestas.json` (la última versión antes del inicio, nunca
después) para poder seguirla por dentro; en la página no se enseñan recuentos.
"""
from __future__ import annotations

import json
import math

import numpy as np
import pandas as pd

from . import ligaf as LF
from . import picks

APUESTAS = LF.DIR / "apuestas.json"
MAXG = 11


def _matriz(lh: float, la: float) -> np.ndarray:
    P = lambda l: np.array([math.exp(-l) * l ** k / math.factorial(k) for k in range(MAXG)])
    m = np.outer(P(lh), P(la))
    return m / m.sum()


def catalogo(mid: str, lh: float, la: float) -> pd.DataFrame:
    """Los mercados principales de Primera para un partido, con las mismas claves y selecciones que su catálogo."""
    m = _matriz(lh, la)
    i, j = np.indices(m.shape)
    d, t = i - j, i + j
    p = lambda mask: float(m[mask].sum())
    p1, px, p2 = p(d > 0), p(d == 0), p(d < 0)
    rows = [("1X2", "1", p1), ("1X2", "X", px), ("1X2", "2", p2),
            ("DOBLE", "1X", p1 + px), ("DOBLE", "X2", px + p2), ("DOBLE", "12", p1 + p2),
            ("DNB", "1", p1 / (p1 + p2)), ("DNB", "2", p2 / (p1 + p2))]
    for n in (1, 2):
        for k, sí in ((f"HCP_L-{n}.5", d >= n + 1), (f"HCP_L+{n}.5", d >= -n), (f"HCP_V-{n}.5", d <= -(n + 1)),
                      (f"HCP_V+{n}.5", d <= n)):
            rows += [(k, "sí", p(sí)), (k, "no", 1 - p(sí))]
    for n in range(6):
        rows += [(f"TOT{n}.5", "más", p(t > n)), (f"TOT{n}.5", "menos", p(t <= n))]
    rows += [("BTTS", "sí", p((i > 0) & (j > 0))), ("BTTS", "no", 1 - p((i > 0) & (j > 0))),
             # no se apuestan: dan el «Se esperan … goles» del motivo, como en Primera
             ("L_TOT0.5", "menos", p(i == 0)), ("V_TOT0.5", "menos", p(j == 0))]
    c = pd.DataFrame(rows, columns=["market", "outcome", "prob"]).assign(match_id=str(mid))
    c["odds"] = [picks.est_odds(a, b) for a, b in zip(c.market, c.prob)]
    c["fair"] = 1 / c.prob.clip(lower=1e-6)
    c["odds_src"] = "estimada"
    return c


def _porque(market: str, outcome: str, h: str, a: str, c: pd.DataFrame) -> str:
    """El motivo en una frase corta, con las mismas frases que Primera (report._porque_apuesta) y los nombres de Liga F."""
    from . import report
    from .ligaf_panel import _al, _el
    P = {(x.market, x.outcome): x.prob for x in c.itertuples()}
    p1, p2 = P[("1X2", "1")], P[("1X2", "2")]
    Al = lambda t: (lambda s: s[:1].upper() + s[1:])(_al(t))
    if market in ("1X2", "DOBLE", "DNB") or market.startswith("HCP"):
        fav, pf = (h, p1) if p1 >= p2 else (a, p2)
        otro = a if fav == h else h
        mm = report._re_hcp.match(market)
        if mm:
            eq = h if mm.group(1) == "L" else a
            rival = a if eq == h else h
            protegido = eq if (mm.group(2), outcome) == ("+", "sí") else rival if (mm.group(2), outcome) == ("-", "no") else None
            if protegido == otro:
                n = int(mm.group(3))
                return f"{Al(otro)} le vale perder por {('un gol', 'dos goles', 'tres goles')[min(n, 3) - 1]}."
        if market == "DOBLE" and ((outcome == "1X" and otro == h) or (outcome == "X2" and otro == a)):
            return f"También se cobra si {_el(otro)} empata."
        from .porque import _cada
        px = P[("1X2", "X")]
        if market == "DOBLE" and outcome == "12":     # gana si no hay empate: el motivo es el empate
            return f"Hay ganador {_cada(1 - px)}."
        if market == "DOBLE" and outcome in ("1X", "X2"):
            pd_ = P.get(("DOBLE", outcome), (p1 if outcome == "1X" else p2) + px)
            return f"{_el(h if outcome == '1X' else a, True)} gana o empata {_cada(pd_)}."
        if market == "1X2" and outcome in ("1", "2"):
            return f"{_el(h if outcome == '1' else a, True)} gana {_cada(p1 if outcome == '1' else p2)}."
        if market == "DNB":
            t, pw, pl = (h, p1, p2) if outcome == "1" else (a, p2, p1)
            return (f"{_el(t, True)} gana más de lo que pierde: si empatan, se devuelve." if pw >= pl
                    else f"{_el(t, True)} no pierde {_cada(1 - pl)} y el empate se devuelve.")
        return f"{_el(fav, True)} gana {_cada(pf)}."
    lh, la = (-math.log(max(P[(k, "menos")], 1e-9)) for k in ("L_TOT0.5", "V_TOT0.5"))
    return f"Se esperan {lh + la:.1f} goles.".replace(".", ",", 1)


def por_jornada(M: pd.DataFrame, now: pd.Timestamp) -> dict:
    """{jornada: apuesta} para las jornadas con partidos por jugar, con el formato de report.best_bet."""
    from . import report
    from .ligaf_panel import SEASON, _corto, _sid
    df = pd.DataFrame({"date": M.ko, "home": M.home, "away": M.away, "hg": M.fthg, "ag": M.ftag, "played": M.played})
    up = M[(M.season == SEASON) & ~M.played & (M.date > now) & M.matchday.notna()]
    out = {}
    for md, g in up.groupby("matchday"):
        cands = []
        for x in g.itertuples():
            Mo = LF.model(df, x.ko)
            if not Mo:
                continue
            *_, lh, la = LF.probs(Mo, x.home, x.away)
            c = catalogo(x.match_id, lh, la)
            r = picks.recomendada(c)
            if len(r):
                cands.append((float(r.prob.iloc[0]), x, r.iloc[0], c))
        if not cands:
            continue
        pr, x, r, c = max(cands, key=lambda z: z[0])
        h, a = _corto(x.home), _corto(x.away)
        out[int(md)] = {"mid": str(x.match_id), "home": x.home, "away": x.away, "label": report._sel_text(r.market, r.outcome, h, a),
                        "market": r.market, "outcome": r.outcome, "prob": pr, "fair": float(r.fair), "odds": float(r.odds),
                        "real": False, "value": False, "sid": _sid(x.match_id), "ko": x.date.isoformat(), "pc": bool(x.pc),
                        "porque": _porque(r.market, r.outcome, x.home, x.away, c), "nivel": ""}
    return out


def apuntar(picks_md: dict, now: pd.Timestamp) -> None:
    """Guarda cada apuesta antes de su partido (la última versión antes del inicio; las de partidos empezados no se tocan)."""
    try:
        reg = json.loads(APUESTAS.read_text(encoding="utf-8"))
    except Exception:
        reg = {}
    cambio = False
    for md, b in picks_md.items():
        if pd.Timestamp(b["ko"]) <= now:
            continue
        nuevo = {k: b[k] for k in ("home", "away", "market", "outcome", "label", "prob", "odds", "ko")} | {"jornada": md}
        viejo = {k: v for k, v in (reg.get(b["mid"]) or {}).items() if k != "at"}
        if nuevo != viejo:
            reg[b["mid"]] = nuevo | {"at": now.isoformat()}
            cambio = True
    if cambio:
        APUESTAS.write_text(json.dumps(reg, ensure_ascii=False, indent=1), encoding="utf-8")
