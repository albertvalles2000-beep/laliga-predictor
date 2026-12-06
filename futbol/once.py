"""«Once de la jornada»: los once jugadores con mejores números en una jornada ya completa.

Sale solo de la estadística de cada jugador en sus partidos de esa jornada (tabla player_stats): no hay opinión ni
texto escrito. Se reparte en 4-3-3 y en cada línea entran los que más puntos suman:

- gol: 6 el portero y los defensas, 5 los centrocampistas, 4 los delanteros; asistencia: 3;
- tiro a puerta que no fue gol: 0,5; parada del portero: 1;
- portería a cero habiendo jugado 60 minutos: 4 el portero y los defensas, 1 los centrocampistas;
- gol encajado estando en el campo (portero y defensas): -1; amarilla: -1; roja: -3; victoria del equipo: +1.

Los suplentes cuentan en la línea en la que suelen ser titulares esta temporada. No mide pases ni duelos, porque
no los tenemos por jugador; por eso el rótulo dice con qué números se elige.
"""
from __future__ import annotations

import html
import sqlite3
from functools import lru_cache

import pandas as pd

from . import config

DBS = {"1": config.ROOT / "data" / "futbol.db", "2": config.ROOT / "data" / "segunda" / "futbol.db"}
NOMBRE = {"1": "Primera", "2": "Segunda"}
LINEAS = (("DEL", 3), ("MED", 3), ("DEF", 4), ("POR", 1))   # de arriba abajo en el campo
_L = {"POR": ("G",), "DEF": ("D", "CD", "CD-L", "CD-R", "LB", "RB", "LWB", "RWB", "SW"),
      "MED": ("DM", "CM", "CM-L", "CM-R", "M", "LM", "RM", "AM"),
      "DEL": ("AM-L", "AM-R", "LW", "RW", "F", "ST", "CF", "CF-L", "CF-R", "LF", "RF", "LCF", "RCF")}
LINEA = {p: k for k, ps in _L.items() for p in ps}
GOL = {"POR": 6, "DEF": 6, "MED": 5, "DEL": 4}
CERO = {"POR": 4, "DEF": 4, "MED": 1, "DEL": 0}
NOTA = "Por puntos: suman goles, asistencias, tiros a puerta, paradas y portería a cero; restan goles encajados y tarjetas."


@lru_cache(maxsize=None)
def _datos(lg: str):
    path = DBS[lg]
    if not path.exists():
        return None
    with sqlite3.connect(path) as con:
        season = con.execute("SELECT MAX(season) FROM matches WHERE played = 1").fetchone()[0]
        m = pd.read_sql("SELECT match_id, matchday, date, home, away, played, fthg, ftag FROM matches WHERE season = ?", con, params=(season,))
        ps = pd.read_sql("SELECT ps.* FROM player_stats ps JOIN matches m USING (match_id) WHERE m.season = ?", con, params=(season,))
    m["matchday"] = pd.to_numeric(m.matchday, errors="coerce")
    m["date"] = pd.to_datetime(m.date)
    ps["player_id"] = ps.player_id.astype(str)
    ps["linea"] = ps.pos.map(LINEA)
    tit = ps[(ps.starter == 1) & ps.linea.notna()]
    habitual = tit.groupby("player_id").linea.agg(lambda s: s.value_counts().idxmax()).to_dict()   # dónde suele ser titular
    return season, m, ps, habitual


def completa(lg: str, md: int) -> bool:
    """Jornada jugada entera, salvo los aplazados (más de dos días después del último jugado), y con la estadística
    de jugadores de todos sus partidos."""
    d = _datos(lg)
    if not d:
        return False
    _, m, ps, _ = d
    p = m[m.matchday == md]
    jug, pend = p[p.played == 1], p[p.played != 1]
    if not len(jug) or 2 * len(jug) <= len(p):
        return False
    if (pend.date <= jug.date.max() + pd.Timedelta(days=2)).any():
        return False
    return set(jug.match_id) <= set(ps.match_id)


def ultima(lg: str) -> int | None:
    d = _datos(lg)
    if not d:
        return None
    mds = sorted({int(x) for x in d[1][d[1].played == 1].matchday.dropna()}, reverse=True)
    return next((md for md in mds[:5] if completa(lg, md)), None)


def _n(v) -> float:
    return 0.0 if v is None or v != v else float(v)


def _plural(n: int, uno: str, varios: str) -> str:
    return f"{n} {uno if n == 1 else varios}"


def calcular(lg: str, md: int | None = None) -> dict | None:
    """El once de esa jornada (o de la última completa): {liga, temporada, jornada, lineas: {DEL: [...], ...}}."""
    d = _datos(lg)
    md = ultima(lg) if md is None else md
    if not d or md is None or not completa(lg, md):
        return None
    season, m, ps, habitual = d
    part = m[(m.matchday == md) & (m.played == 1)].set_index("match_id")
    filas = []
    for r in ps[ps.match_id.isin(part.index)].itertuples():
        linea = r.linea if isinstance(r.linea, str) else habitual.get(r.player_id)
        mins = _n(r.minutes)
        if not linea or mins <= 0:
            continue
        pm = part.loc[r.match_id]
        gf, gc = (pm.fthg, pm.ftag) if r.side == "home" else (pm.ftag, pm.fthg)
        gol, asi, par = int(_n(r.totalGoals)), int(_n(r.goalAssists)), int(_n(r.saves))
        tap = max(int(_n(r.shotsOnTarget)) - gol, 0)
        cero = gc == 0 and mins >= 60
        pts = (GOL[linea] * gol + 3 * asi + 0.5 * tap + (par if linea == "POR" else 0) + (CERO[linea] if cero else 0)
               - (_n(r.goalsConceded) if linea in ("POR", "DEF") else 0) - _n(r.yellowCards) - 3 * _n(r.redCards) + (1 if gf > gc else 0))
        hechos = ([_plural(gol, "gol", "goles")] if gol else []) + ([f"{asi} asist."] if asi else [])
        if linea == "POR" and par:
            hechos.append(_plural(par, "parada", "paradas"))
        if cero and linea in ("POR", "DEF"):
            hechos.append("portería a cero")
        if not hechos:
            hechos = [_plural(tap, "tiro a puerta", "tiros a puerta")] if tap else [f"{int(mins)} min"]
        filas.append({"nombre": r.player, "pid": r.player_id, "equipo": r.team, "linea": linea, "pts": round(pts, 1),
                      "dato": " · ".join(hechos[:2]), "_k": (-pts, -gol, -mins, r.player)})
    if not filas:
        return None
    filas.sort(key=lambda x: x["_k"])
    out = {}
    for linea, n in LINEAS:
        out[linea] = [{k: v for k, v in x.items() if k != "_k"} for x in filas if x["linea"] == linea][:n]
        if len(out[linea]) < n:
            return None
    return {"liga": NOMBRE[lg], "temporada": season, "jornada": int(md), "lineas": out}


def _corto(nombre: str, tope: int = 13) -> str:
    return nombre if len(nombre) <= tope or " " not in nombre else nombre.split()[-1]


def bloque(doc: dict | None, escudo, enlace=None, pie: str = "", titulo: str | None = None) -> str:
    """El once sobre el campo. `escudo(equipo)` devuelve el HTML del escudo; `enlace(pid)` el destino de la ficha
    del jugador, si la hay en esa página. Con `titulo` (la liga, en la Portada) el rótulo es «<liga> · Jornada N»."""
    if not doc:
        return ""
    e = html.escape
    filas = []
    for linea, n in LINEAS:
        js = []
        for x in doc["lineas"][linea]:
            href = enlace(x["pid"]) if enlace else None
            tag, attr = ("a", f" href='{e(href)}'") if href else ("span", "")
            js.append(f"<{tag} class='o11-p'{attr} title='{e(x['nombre'])} · {e(x['equipo'])}'><span class='o11-c'>{escudo(x['equipo'])}</span>"
                      f"<b>{e(_corto(x['nombre'], 11 if n >= 4 else 13))}</b><small>{e(x['dato'])}</small></{tag}>")
        filas.append(f"<div class='o11-r'>{''.join(js)}</div>")
    cab = (f"<header><h3>{e(titulo)}</h3><span>Jornada {doc['jornada']}</span></header>" if titulo
           else "<header><h3>Once de la jornada</h3></header>")
    return f"<section class='o11'>{cab}<div class='o11-f'>{''.join(filas)}</div><p class='o11-n'>{e(NOTA)}</p>{pie}</section>"

CSS = """
.o11 { background: var(--surface, #fff); border: 1px solid var(--line, #d8dee6); padding: 14px 16px 12px; margin: 14px 0; min-width: 0; }
.o11 header { display: flex; align-items: baseline; flex-wrap: wrap; gap: 4px 10px; margin-bottom: 10px; }
.o11 h3 { margin: 0; font: 700 19px var(--display, sans-serif); text-transform: uppercase; color: var(--navy, #12263a); }
.o11 header span { font: 700 12px var(--display, sans-serif); text-transform: uppercase; letter-spacing: .05em; color: var(--muted, #5b6875); }
.o11-f { position: relative; display: grid; grid-template-rows: repeat(4, 1fr); gap: 6px; max-width: 560px; margin: 0 auto; padding: 22px 8px 18px; overflow: hidden;
  background: repeating-linear-gradient(180deg, #2f7a4b 0 12.5%, #358553 12.5% 25%); }
.o11-f::before { content: ""; position: absolute; inset: 8px; border: 2px solid rgba(255,255,255,.55); pointer-events: none; }
.o11-f::after { content: ""; position: absolute; left: 50%; bottom: 8px; width: 44%; height: 15%; transform: translateX(-50%); border: 2px solid rgba(255,255,255,.55); border-bottom: 0; pointer-events: none; }
.o11-r { position: relative; z-index: 1; display: flex; justify-content: space-around; align-items: flex-start; gap: 2px; }
.o11-p { flex: 1 1 0; min-width: 0; display: flex; flex-direction: column; align-items: center; gap: 2px; padding: 4px 1px; text-align: center; text-decoration: none; color: #fff; }
.o11-c { display: inline-flex; align-items: center; justify-content: center; width: 38px; height: 38px; border-radius: 8px; overflow: hidden; background: #fff; box-shadow: 0 1px 4px rgba(0,0,0,.35); }
.o11-p b { max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font: 700 14px var(--display, sans-serif); letter-spacing: .01em; text-shadow: 0 1px 2px rgba(0,0,0,.7); }
.o11-p small { max-width: 100%; padding: 1px 6px; border-radius: 9px; background: rgba(8,24,16,.55); font: 600 11.5px/1.35 var(--body, sans-serif); color: #fff; }
a.o11-p:hover b { text-decoration: underline; }
.o11-n { margin: 8px 0 0; font-size: 12.5px; color: var(--muted, #5b6875); text-align: center; }
@media (max-width: 480px) { .o11 { padding: 12px 10px 10px; } .o11-c { width: 32px; height: 32px; } .o11-p b { font-size: 12.5px; } .o11-p small { font-size: 10.5px; padding: 1px 4px; } }
"""
