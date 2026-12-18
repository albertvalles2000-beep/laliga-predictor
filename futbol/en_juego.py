"""«En juego hoy» (c8, aprobada el 18/12/2026): dos o tres datos de lo que está en juego en un partido que falta.

- una racha que, con el resultado que toca, iguala o supera la mejor (o la peor) del equipo en nuestra base;
- un campo donde el visitante no gana desde hace años (o donde el local no gana a ese rival);
- un jugador a un gol de una cifra redonda en la Liga de esta temporada.

Todo sale de nuestros partidos (Primera o Segunda, desde la primera temporada de la base) y solo de lo jugado antes del
partido, así que se puede comprobar. Se dice siempre «en Liga» y «en Primera/Segunda desde <año>»: la base no tiene
Copa ni Europa, ni los años del equipo en otra categoría."""
from __future__ import annotations

import html

import pandas as pd

from . import config, nombres as N

e = html.escape
_NUM = {1: "una", 2: "dos", 3: "tres", 4: "cuatro", 5: "cinco", 6: "seis", 7: "siete", 8: "ocho", 9: "nueve"}
_NUM_M = {1: "un", 2: "dos", 3: "tres", 4: "cuatro", 5: "cinco", 6: "seis", 7: "siete", 8: "ocho", 9: "nueve"}
_CACHE: dict = {}
REDONDAS = (10, 15, 20, 25, 30, 35, 40)


def _n(k: int, fem: bool = False) -> str:
    return (_NUM if fem else _NUM_M).get(k, str(k))


def _liga() -> str:
    return "Segunda" if config.SEGUNDA else "Primera"


def _seq(matches: pd.DataFrame, before) -> dict:
    """Por equipo, la lista de (fecha, resultado G/E/P) de lo jugado antes de `before`, en orden."""
    k = ("seq", str(before))
    if k in _CACHE:
        return _CACHE[k]
    m = matches[matches.played.astype(bool) & (pd.to_datetime(matches.date) < pd.Timestamp(before).tz_localize(None)
                                                if pd.Timestamp(before).tzinfo else pd.to_datetime(matches.date) < pd.Timestamp(before))]
    m = m.sort_values("date")
    out: dict = {}
    for r in m.itertuples():
        for t, gf, ga in ((r.home, r.fthg, r.ftag), (r.away, r.ftag, r.fthg)):
            out.setdefault(t, []).append((pd.Timestamp(r.date), "G" if gf > ga else "E" if gf == ga else "P"))
    _CACHE[k] = out
    return out


def _rachas(seq: list, ok) -> tuple[int, int]:
    """(racha actual, mejor racha) de partidos seguidos que cumplen `ok`. Un hueco de más de 200 días (el equipo
    estuvo en otra categoría) corta la racha."""
    cur = best = 0
    prev = None
    for d, res in seq:
        if prev is not None and (d - prev).days > 200:
            cur = 0
        cur = cur + 1 if ok(res) else 0
        best = max(best, cur)
        prev = d
    return cur, best


def _racha_frases(t: str, seq: list, desde: str) -> list[tuple[int, int, str]]:
    """(peso, cifra, frase) de las rachas de `t` que el partido puede llevar a su marca."""
    out = []
    casos = (("G", lambda x: x == "G", 4, "Si gana", "victorias seguidas", "su mejor racha", 30, True),
             ("noP", lambda x: x != "P", 8, "Si no pierde", "partidos seguidos sin perder", "su mejor racha", 20, False),
             ("noG", lambda x: x != "G", 7, "Si no gana", "partidos seguidos sin ganar", "su peor racha", 18, False),
             ("P", lambda x: x == "P", 4, "Si pierde", "derrotas seguidas", "su peor racha", 16, True))
    for _k, ok, minimo, si, que, marca, peso, fem in casos:
        cur, best = _rachas(seq, ok)
        nueva = cur + 1
        if cur < 2 or nueva < minimo or nueva < best:
            continue
        verbo = "y supera" if nueva > best else "e iguala"
        if nueva > best:
            frase = f"{si}, {N.el(t)} llega a {_n(nueva, fem)} {que} en Liga, {marca} en {_liga()} desde {desde}."
        else:
            frase = f"{si}, {N.el(t)} llega a {_n(nueva, fem)} {que} en Liga {verbo} {marca} en {_liga()} desde {desde}."
        out.append((peso + (5 if nueva > best else 0), nueva, frase))
    return out


def _campo(matches: pd.DataFrame, home: str, away: str, before, desde: str) -> list[tuple[int, int, str]]:
    """El visitante que no gana en ese campo (o el local que no gana en casa a ese rival) desde hace mucho."""
    b = pd.Timestamp(before)
    b = b.tz_localize(None) if b.tzinfo else b
    m = matches[matches.played.astype(bool) & (matches.home == home) & (matches.away == away) & (pd.to_datetime(matches.date) < b)]
    m = m.sort_values("date")
    if len(m) < 5:
        return []
    out = []
    for quien, gana in ((away, lambda r: r.ftag > r.fthg), (home, lambda r: r.fthg > r.ftag)):
        k, ult = 0, None
        for r in m.itertuples():
            if gana(r):
                k, ult = 0, pd.Timestamp(r.date)
            else:
                k += 1
        if k < 5:
            continue
        veces = f"{_n(k, True)} visitas" if quien == away else f"{_n(k, False)} partidos"
        if quien == away:
            frase = (f"{N.el(away, True)} no gana en Liga en el campo {N.del_(home)} desde {ult.year} ({veces})." if ult is not None else
                     f"{N.el(away, True)} no ha ganado nunca en Liga en el campo {N.del_(home)} desde {desde}: {veces}.")
        else:
            frase = (f"{N.el(home, True)} no gana en casa {N.al(away)} en Liga desde {ult.year} ({veces})." if ult is not None else
                     f"{N.el(home, True)} no ha ganado nunca en casa {N.al(away)} en Liga desde {desde}: {veces}.")
        out.append((12 + k, k, frase, quien))
    return out


def _goles(r, before) -> list[tuple[int, int, str]]:
    """Jugadores a un gol de una cifra redonda en la Liga de esta temporada (sin los que son baja)."""
    from . import bajas as _bj
    from . import db
    k = ("ps", str(r.season))
    if k not in _CACHE:
        ps = db.load_table("player_stats")
        mt = db.load_matches()[["match_id", "season", "date"]]
        ps = ps.merge(mt, on="match_id")
        _CACHE[k] = ps[ps.season == r.season]
    ps = _CACHE[k]
    b = pd.Timestamp(before)
    b = b.tz_localize(None) if b.tzinfo else b
    ps = ps[pd.to_datetime(ps.date) < b]
    out = []
    tot = ps.groupby("player").totalGoals.sum()   # todos los de la liga, para decir qué puesto ocupa (18/12/2026, pedido suyo)

    def puesto(n: int) -> str:
        pos = int((tot > n).sum()) + 1
        emp = int((tot == n).sum()) - 1
        con = "" if emp <= 0 else f", empatado con {('otro', 'otros dos', 'otros tres', 'otros cuatro')[emp - 1]}" if emp <= 4 else f", empatado con {emp} más"
        if pos == 1:
            return " y es el máximo goleador" if emp <= 0 else f" y va primero entre los goleadores{con}"
        return f" y es el {pos}.º máximo goleador{con}"

    for t in (r.home, r.away):
        fuera = {x["jugador"] for x in _bj.active_for(t, b)}
        g = ps[ps.team == t].groupby("player").totalGoals.sum()
        for p, n in g.items():
            n = int(n)
            if n + 1 in REDONDAS and p not in fuera:
                out.append((10 + n, n + 1, f"{p} lleva {_n(n)} goles en esta Liga{puesto(n)}: con uno más llega a {n + 1}.", p, t))
    return out


def datos(r, matches: pd.DataFrame) -> list[dict]:
    """Hasta tres datos para el partido `r` (una fila de matches que falta)."""
    desde = str(matches.season.min())[:4]
    S = _seq(matches, r.date)
    cand = []
    fut = matches[~matches.played.astype(bool)]
    for t in (r.home, r.away):
        # la racha y los goles, solo en el próximo partido de cada equipo: en uno posterior dependen de lo que pase antes
        antes = fut[((fut.home == t) | (fut.away == t)) & (pd.to_datetime(fut.date) < pd.to_datetime(r.date))]
        if len(antes):
            continue
        cand += [dict(peso=w, n=n, txt=f, tipo="racha", team=t) for w, n, f in _racha_frases(t, S.get(t, []), desde)]
    cand += [dict(peso=w, n=n, txt=f, tipo="campo", team=q) for w, n, f, q in _campo(matches, r.home, r.away, r.date, desde)]
    try:
        cand += [dict(peso=w, n=n, txt=f, tipo="gol", team=t, jug=p) for w, n, f, p, t in _goles(r, r.date)
                 if not len(fut[((fut.home == t) | (fut.away == t)) & (pd.to_datetime(fut.date) < pd.to_datetime(r.date))])]
    except Exception:
        pass
    cand.sort(key=lambda x: -x["peso"])
    out, vistos = [], set()
    for c in cand:        # como mucho un dato de cada tipo por equipo, y tres en total
        key = (c["tipo"], c["team"])
        if key in vistos:
            continue
        vistos.add(key)
        out.append(c)
        if len(out) == 3:
            break
    return out


def html_(r, matches: pd.DataFrame, jl=None) -> str:
    """El bloque «En juego hoy» de la ficha del partido (vacío si no hay nada que contar)."""
    from . import crests
    try:
        xs = datos(r, matches)
    except Exception as ex:
        print(f"[aviso] en juego hoy ({r.home}-{r.away}): {ex}")
        return ""
    if not xs:
        return ""
    lis = []
    for i, x in enumerate(xs):
        txt = e(x["txt"])
        if x.get("jug") and jl:
            txt = txt.replace(e(x["jug"]), jl(x["jug"], x["team"]), 1)
        lis.append(f"<li style='--i:{i}'><span class='ejh-n'>{crests.img(x['team'], 22)}<b>{x['n']}</b></span><p>{txt}</p></li>")
    return f"<div class='panel ejh'><h3>En juego hoy</h3><ul class='ejh-l'>{''.join(lis)}</ul></div>"


CSS = """
.ejh-l { list-style: none; margin: 0; padding: 0; display: grid; gap: 8px; }
.ejh-l li { display: grid; grid-template-columns: 74px minmax(0, 1fr); align-items: center; gap: 12px; padding: 10px 12px; background: var(--surface-2, #f1f4f8); border-left: 3px solid #f0b23e; }
.ejh-n { display: flex; align-items: center; gap: 6px; } .ejh-n b { font: 400 30px/1 var(--titular, "Anton"), sans-serif; color: #12263a; }
.ejh-l p { margin: 0; font: 400 15px/1.45 var(--body); text-align: justify; color: var(--fg); }
@media (prefers-reduced-motion: no-preference) { .ejh-l li { animation: mv-up .45s cubic-bezier(.2,.7,.2,1) backwards; animation-delay: calc(var(--i, 0) * 70ms); } }
"""
