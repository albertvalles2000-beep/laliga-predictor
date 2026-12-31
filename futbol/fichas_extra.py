"""Bloques nuevos de las fichas, de los bocetos que el usuario aprobó el 10/12/2026.

Ficha de equipo (equipos.py):
- 12 · «Cuándo marca y cuándo encaja», opción A: barras arriba y abajo por tramos de 15 minutos (pbp_goals).
- 13 · «Mapa de tiros», opción A: un punto por tiro, los goles en ámbar (pbp_shots con posición; solo Primera).
- 42 · «De dónde son», opción B: las banderas del vestuario, de más a menos minutos (jugadores_bio.json).

Ficha de jugador (se pinta en el navegador con jugadores/<temporada>.json; aquí van los datos y el JS):
- 32 · «Cómo marca», opción B: tres barras y quién le da los pases de gol, plegado: se abre si se quiere.
- 13 · «Mapa de tiros» del jugador (el boceto lo ponía en la ficha de jugador y en la de equipo).
- 44 · «Comparar con otro jugador», opción A: barras enfrentadas; el otro jugador se busca o se elige.

Ficha del partido (report.py):
- 17 · «El ritmo del partido», opción A: carrera de tiros (desde el 14/12/2026 no sale: la sustituye la 49)
- 49 · «La línea del partido» (14/12/2026): goles, rojas y cambios en su minuto, en una tira fina
  (las carreras nunca arrancan solas ni en bucle: lo pidió el usuario el 10/12/2026).
- 25 · «El contexto en iconos», opción B: la tira azul debajo de la cabecera (partidos por jugar).
- 46 · «La previa en historias», opción A: tarjetas que pasan solas, pero solo después de abrirlas con el botón.

Nada se inventa: si falta el dato (Segunda no tiene tiros con posición ni el detalle de cada gol), el bloque no sale.
"""
from __future__ import annotations

import html
import json
import math
import re
import sqlite3

import pandas as pd

from . import banderas as B
from . import config, crests
from . import nombres as N

e = html.escape
_C: dict = {}
_UID = [0]


def _uid() -> int:
    _UID[0] += 1
    return _UID[0]


def _q(sql: str, params=(), path=None) -> pd.DataFrame:
    con = sqlite3.connect(f"file:{path or config.DB_PATH}?mode=ro", uri=True)
    try:
        return pd.read_sql(sql, con, params=params)
    finally:
        con.close()


def _cache(key, fn):
    k = (str(config.DB_PATH), key)
    if k not in _C:
        _C[k] = fn()
    return _C[k]


def _mil(n) -> str:
    return f"{int(round(float(n))):,}".replace(",", ".")


def _coma(v, d=1) -> str:
    return f"{float(v):.{d}f}".replace(".", ",")


def _v(r, k):
    """Valor numérico de una fila (None si falta)."""
    x = getattr(r, k, None)
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if x != x else x


def _pid(x) -> str:
    s = str(x)
    return s[:-2] if s.endswith(".0") else s


def _partidos(season: str) -> pd.DataFrame:
    return _cache(("m", season), lambda: _q(
        "SELECT match_id, date, matchday, home, away, fthg, ftag, played, hs, as_ FROM matches WHERE season=?", (season,)))


def _goles(season: str) -> pd.DataFrame:
    """Minuto y lado de cada gol de la narración (el lado es el del equipo que suma el gol, también en propia puerta)."""
    def f():
        g = _q("SELECT match_id, minuto, side, propia FROM pbp_goals WHERE match_id LIKE ?", (f"{season}%",))
        return g.merge(_partidos(season)[["match_id", "home", "away"]], on="match_id")
    return _cache(("g", season), f)


def _tiros(season: str) -> pd.DataFrame:
    return _cache(("t", season), lambda: _q(
        "SELECT match_id, team, side, rival, jugador, asistente, minuto, parte, x, y, cuerpo, zona, situacion, resultado "
        "FROM pbp_shots WHERE season=?", (season,)))


def _con_posicion(sh: pd.DataFrame) -> bool:
    """La narración trae dónde fue cada tiro (Primera). En Segunda solo están los goles, sin posición."""
    return bool(len(sh)) and sh.x.notna().mean() > 0.9


# ---------------------------------------------------------------------------- 12 · cuándo marca y cuándo encaja
TRAMOS = ("0-15'", "16-30'", "31-45'", "46-60'", "61-75'", "76'-final")


def _tramo(m) -> int:
    """Tramo de 15 minutos. La narración guarda el añadido de cada parte en el 45 y el 90: cuenta en su último tramo."""
    return min(5, max(0, math.ceil(float(m) / 15) - 1))


def _goles_tramos(team: str, season: str):
    """(partidos jugados, goles a favor por tramo, goles en contra por tramo), o None sin partidos."""
    m = _partidos(season)
    pl = m[(m.played == 1) & ((m.home == team) | (m.away == team))]
    if pl.empty:
        return None
    g = _goles(season)
    g = g[g.match_id.isin(set(pl.match_id))]
    f, c = [0] * 6, [0] * 6
    for r in g.itertuples():
        marca = (r.side == "home") == (r.home == team)
        (f if marca else c)[_tramo(r.minuto)] += 1
    return pl, f, c


_ENTRE = ("entre el 1' y el 15'", "entre el 16' y el 30'", "entre el 31' y el 45'", "entre el 46' y el 60'", "entre el 61' y el 75'", "a partir del 76'")


def cuando_marca_resumen(team: str, season: str) -> str:
    """La línea que se ve sin abrir «Cuándo marca y cuándo encaja»: en qué tramo marca más y en cuál encaja más (20/12/2026)."""
    x = _goles_tramos(team, season)
    if x is None:
        return ""
    _, f, c = x
    if not sum(f) + sum(c):
        return ""
    kf, kc = f.index(max(f)), c.index(max(c))
    if not max(c):
        return f"Marca más {_ENTRE[kf]}."
    if not max(f):
        return f"Encaja más {_ENTRE[kc]}."
    return f"Marca y encaja más {_ENTRE[kf]}." if kf == kc else f"Marca más {_ENTRE[kf]}; encaja más {_ENTRE[kc]}."


def cuando_marca_html(team: str, season: str) -> str:
    x = _goles_tramos(team, season)
    if x is None:
        return ""
    pl, f, c = x
    if not sum(f) + sum(c):
        return ""
    gf = int(sum(r.fthg if r.home == team else r.ftag for r in pl.itertuples()))
    gc = int(sum(r.ftag if r.home == team else r.fthg for r in pl.itertuples()))
    mx = max(f + c) or 1
    cols = "".join(
        f"<div class='fe-cm-c'><div class='fe-cm-b'><div class='f' style='height:{100 * f[k] / mx:.1f}%'><b>{f[k]}</b></div>"
        f"<div class='cw'><div class='c' style='height:{100 * c[k] / mx:.1f}%'><b>{c[k]}</b></div></div></div>"
        f"<small>{TRAMOS[k]}</small></div>" for k in range(6))
    falta = (gf - sum(f)) + (gc - sum(c))
    nota = "Goles de Liga por tramos de 15 minutos; el añadido va en el último de cada parte."
    if falta > 0:
        nota += f" Faltan los minutos de {falta} {'gol' if falta == 1 else 'goles'}: la narración de ese partido no los trae."
    return (f"<div class='fe-cm fe-v' role='img' aria-label='Goles a favor y en contra por tramo: "
            + "; ".join(f"{TRAMOS[k]}, {f[k]} a favor y {c[k]} en contra" for k in range(6)) + f"'>{cols}</div>"
            "<div class='fe-k'><span><i style='background:#12263a'></i>Marca</span><span><i style='background:#b3362b'></i>Encaja</span></div>"
            f"<p class='note'>{nota}</p>")


# ---------------------------------------------------------------------------- 13 · mapa de tiros
_EST = {"gol": ("g", 2.1), "puerta": ("p", 1.4), "fuera": ("f", 1.2), "palo": ("f", 1.2), "bloqueado": ("b", 1.1)}   # clase y radio


def _campo() -> str:
    a, p, s = (100 - 84.3) * 1.2, (100 - 94.8) * 1.2, (100 - 88.6) * 1.2
    return (f"<rect class='lin' x='0.5' y='0.5' width='99' height='59'/><rect class='lin' x='20.4' y='0.5' width='59.2' height='{a:.2f}'/>"
            f"<rect class='lin' x='36.8' y='0.5' width='26.4' height='{p:.2f}'/><circle class='lin' cx='50' cy='{s:.2f}' r='.5'/>"
            f"<path class='lin' d='M41 {a:.2f} A9 9 0 0 0 59 {a:.2f}'/><path class='lin' d='M38 60 A12 12 0 0 1 62 60'/>")


def _slug_partido(match_id: str) -> str:
    from . import report as _rp
    return _rp.slug(match_id)


def _dato_gol(r, jugador: str = "") -> str:
    """Lo que se sabe de un gol, para la tarjeta que sale al pasar por encima: jugador|minuto|rival|con qué|jugada|pase de."""
    def txt(v):
        return str(v).replace("|", " ") if isinstance(v, str) and v else ""
    return "|".join([txt(jugador), str(int(r.minuto) + 1), txt(N.el(r.rival)), txt(r.cuerpo), txt(r.situacion), txt(r.asistente),
                     crests.tslug(r.rival) if isinstance(r.rival, str) and r.rival else "",
                     (_slug_partido(r.match_id) + "~" + str(r.match_id)) if getattr(r, "match_id", None) else ""])


def _propias_a_favor(team: str, season: str) -> int:
    """Goles que le han marcado en propia puerta: suman en su marcador y no tienen tiro, así que el mapa no los dibuja."""
    try:
        g = _goles(season)
        pl = _partidos(season)
        g = g[g.match_id.isin(set(pl[(pl.played == 1) & ((pl.home == team) | (pl.away == team))].match_id))]
        return int(sum(1 for r in g.itertuples() if int(r.propia or 0) and (r.side == "home") == (r.home == team)))
    except Exception:
        return 0


def mapa_tiros_resumen(team: str, season: str) -> str:
    """La línea que se ve sin abrir «Mapa de tiros»: tiros, goles y cuántos acaban en gol (20/12/2026)."""
    sh = _tiros(season)
    if not _con_posicion(sh):
        return ""
    t = sh[(sh.team == team)]
    if len(t) < 5:
        return ""
    tot, gol = len(t), int((t.resultado == "gol").sum())
    pp = _propias_a_favor(team, season)
    sin = "" if not pp else (" (sin contar el gol en propia puerta)" if pp == 1 else f" (sin contar {N.letra9(f'los {pp} goles')} en propia puerta)")
    return f"{_mil(tot)} {'tiro' if tot == 1 else 'tiros'}, {gol} {'gol' if gol == 1 else 'goles'}{sin}; el {round(100 * gol / tot)} % acaba en gol."


def mapa_tiros_html(team: str, season: str) -> str:
    sh = _tiros(season)
    if not _con_posicion(sh):
        return ""
    t = sh[(sh.team == team)]
    if len(t) < 5:
        return ""
    res = t.resultado.value_counts().to_dict()
    tot, gol = len(t), int(res.get("gol", 0))
    dib = t[t.x.notna() & (t.x >= 50)].assign(_g=lambda d: d.resultado == "gol").sort_values(["_g", "minuto"])
    n = max(1, len(dib))
    dots, tanda = "", -1   # los puntos salen en 20 tandas (la tanda va en el <g> para no repetirla en cada punto)
    esc_r = 0.75 if n > 120 else 1   # con muchos tiros, puntos algo más pequeños para que no se tapen
    for i, r in enumerate(dib.itertuples()):
        k, rad = _EST.get(r.resultado, _EST["fuera"])
        rad = f"{rad * esc_r:.2g}"
        if 20 * i // n != tanda:
            dots += ("</g>" if tanda >= 0 else "") + f"<g style='--i:{3 * (20 * i // n)}'>"
            tanda = 20 * i // n
        dg = f" data-g='{e(_dato_gol(r, r.jugador))}'" if r.resultado == "gol" else ""
        dots += f"<circle class='d-{k}' cx='{100 - r.y:.1f}' cy='{(100 - r.x) * 1.2:.1f}' r='{rad}'{dg}/>"
    dots += "</g>" if tanda >= 0 else ""
    fuera_campo = int((t.x < 50).sum())
    nota = "Cada punto es un tiro de Liga de esta temporada. Pasa el ratón o toca un gol para ver cómo fue."
    if fuera_campo:
        nota += f" {'El tiro' if fuera_campo == 1 else N.letra9(f'Los {fuera_campo} tiros').capitalize()} desde su propio campo no {'se dibuja' if fuera_campo == 1 else 'se dibujan'}."
    pp = _propias_a_favor(team, season)
    if pp:      # su marcador suma goles en propia puerta del rival, que no tienen tiro (21/12/2026)
        nota += (" No cuenta el gol que le marcaron en propia puerta, que no tiene tiro." if pp == 1
                 else f" No cuentan {N.letra9(f'los {pp} goles')} que le marcaron en propia puerta, que no tienen tiro.")
    return (f"<div class='fe-mt'><div class='fe-mt-s'><span><b>{_mil(tot)}</b>{'tiro' if tot == 1 else 'tiros'}</span><span><b>{gol}</b>{'gol' if gol == 1 else 'goles'}</span>"
            f"<span><b>{gol + int(res.get('puerta', 0))}</b>entre los palos</span><span><b>{round(100 * gol / tot)} %</b>acaban en gol</span></div>"
            f"<svg class='fe-v' viewBox='0 0 100 60' role='img' aria-label='Mapa de los {tot} tiros: {gol} goles'>{_campo()}{dots}</svg>"
            "<div class='fe-mt-k'><span><i style='background:#f0b23e'></i>Gol</span><span><i style='background:#fff;box-shadow:0 0 0 1px #9aa'></i>A puerta</span>"
            "<span><i style='background:#7fa08a'></i>Fuera o al palo</span><span><i style='background:#3d5a48'></i>Bloqueado</span></div>"
            f"<p class='note'>{nota}</p></div>")


# ---------------------------------------------------------------------------- 42 · de dónde son
def vestuario_html(team: str, ps: pd.DataFrame, solo_resumen: bool = False) -> str:
    if ps is None or ps.empty:
        return ""
    x = ps[(ps.team == team)].copy()
    x["minutes"] = pd.to_numeric(x.minutes, errors="coerce").fillna(0)
    x = x[x.minutes > 0]
    if x.empty:
        return ""
    x["pid"] = x.player_id.map(_pid)
    j = x.groupby("pid").agg(n=("player", "first"), m=("minutes", "sum")).reset_index().sort_values("m", ascending=False)
    j["pais"] = j.pid.map(B.pais)
    tot = float(j.m.sum())
    con = j[j.pais != ""]
    if con.empty:
        return ""
    lk = lambda r: f"<a class='pl' href='#j/{e(r.pid)}'>{e(r.n)}</a>"
    pc = lambda v: "menos del 1 %" if 0 < 100 * v / tot < 0.5 else f"{round(100 * v / tot)} %"
    # Cada país, una tarjeta con sus jugadores en fichas pequeñas (puesto, minutos y una barra con lo que juega cada uno).
    # Los países con cuatro o más jugadores ocupan todo el ancho y van primero. Pedido el 10/12/2026: la lista de nombres
    # seguidos «es poco atractiva».
    grupos = sorted(con.groupby("pais"), key=lambda kv: (len(kv[1]) < 4, -kv[1].m.sum()))
    try:
        from . import jugadores as _J
        lin = _J.lineas()
    except Exception:
        lin = {}
    mx = float(j.m.max()) or 1.0

    def ficha(r) -> str:
        l = lin.get(r.pid, "")
        return (f"<a class='fe-pj' href='#j/{e(r.pid)}'><span class='fe-pj-n'>{e(r.n)}</span>"
                f"<span class='fe-pj-d'>{f'<i>{l}</i>' if l else ''}{_mil(r.m)} min</span>"
                f"<span class='fe-pj-b'><u style='width:{max(2.0, 100 * r.m / mx):.1f}%'></u></span></a>")

    cards = ""
    for pais, g in grupos:
        fl = B.html(pais)
        n = len(g)
        parte = pc(g.m.sum())
        cards += (f"<div class='fe-pa fe-v{' gr' if n >= 4 else ''}'><div class='fe-pa-h'>"
                  f"<span class='flag' role='img' aria-label='{e(pais)}'>{fl or '<i class=fe-nofl></i>'}</span>"
                  f"<b>{e(pais)}</b><small>{n} {'jugador' if n == 1 else 'jugadores'}</small>"
                  f"<em title='{parte} de los minutos'>{'&lt;1 %' if parte.startswith('menos') else parte}</em></div>"
                  f"<div class='fe-pa-j'>{''.join(ficha(r) for r in g.itertuples())}</div></div>")
    es = float(con[con.pais == "España"].m.sum())
    sub = (f"Los españoles juegan el {pc(es)} de los minutos" if es else "Ningún español ha jugado aún esta temporada")
    sin = j[j.pais == ""]
    nota = ("Por selección. Cada país lleva su porcentaje de minutos en Liga; la barra compara a cada jugador con el que "
            "más ha jugado.")
    if len(sin):
        _ns = [lk(r) for r in sin.itertuples()]
        nota += f" No consta la de {_ns[0] if len(_ns) == 1 else ', '.join(_ns[:-1]) + ' ni ' + _ns[-1]}."
    npais = len(grupos)
    if solo_resumen:      # la línea que se ve sin abrir «De dónde son» (20/12/2026); dentro ya no se repite
        pa_ = N.letra9(f"{npais} {'país' if npais == 1 else 'países'}")
        return pa_[0].upper() + pa_[1:] + f"; {sub[0].lower() + sub[1:]}."
    return f"<div class='fe-fg'>{cards}</div><p class='note'>{nota}</p>"


def equipo_tras_juego(team: str, season: str) -> list[tuple[str, str]]:
    """Capítulos de la ficha de equipo que van después de «Cómo juega»: (título, cuerpo)."""
    out = []
    for tit, fn in (("Cuándo marca y cuándo encaja", cuando_marca_html), ("Mapa de tiros", mapa_tiros_html)):
        try:
            h = fn(team, season)
            if h and fn is mapa_tiros_html:   # 17/12/2026: el mapa C (filtros y comparar); hasta que llegan los tiros, el de siempre
                from . import mapa_tiros as _mt
                h = _mt.bloque_html(team, h)
        except Exception as ex:      # un bloque que falla no tumba la ficha
            print(f"[aviso] {tit} ({team}): {ex}")
            h = ""
        if h:
            out.append((tit, h))
    return out


def equipo_resumenes(team: str, season: str, ps: pd.DataFrame) -> dict[str, str]:
    """La línea con lo principal de cada bloque plegado de la ficha de equipo, por título (C20, 20/12/2026). Vacía si no hay."""
    out = {}
    for tit, fn in (("Cuándo marca y cuándo encaja", lambda: cuando_marca_resumen(team, season)),
                    ("Mapa de tiros", lambda: mapa_tiros_resumen(team, season)),
                    ("De dónde son", lambda: vestuario_html(team, ps, True))):
        try:
            h = fn()
        except Exception as ex:
            print(f"[aviso] resumen de {tit} ({team}): {ex}")
            h = ""
        if h:
            out[tit] = h
    return out


def equipo_tras_plantilla(team: str, ps: pd.DataFrame) -> list[tuple[str, str]]:
    try:
        h = vestuario_html(team, ps)
    except Exception as ex:
        print(f"[aviso] De dónde son ({team}): {ex}")
        h = ""
    return [("De dónde son", h)] if h else []


# ---------------------------------------------------------------------------- 17 · el ritmo del partido
def ritmo_html(r) -> str:
    """Carrera de tiros de un partido jugado: los tiros de cada uno se suman con el reloj y el marcador cambia en cada
    gol. Solo si la narración trae los tiros con posición (Primera) y el minuto de todos los goles."""
    season = str(r.match_id).split("_", 1)[0]
    sh = _tiros(season)
    sh = sh[sh.match_id == r.match_id]
    if len(sh) < 10 or not _con_posicion(sh):
        return ""
    hs, as_ = _v(r, "hs"), _v(r, "as_")
    if hs and as_ and len(sh) < 0.6 * (hs + as_):
        return ""
    fh, fa = _v(r, "fthg"), _v(r, "ftag")
    if fh is None or fa is None:
        return ""
    gl = _goles(season)
    gl = gl[gl.match_id == r.match_id].sort_values("minuto")
    if (gl.side == "home").sum() != fh or (gl.side == "away").sum() != fa:
        return ""
    W, H = 960, 250   # a todo el ancho (14/12/2026); antes 600 × 230 en 445 px
    nh, na = int((sh.side == "home").sum()), int((sh.side == "away").sum())
    top = max(nh, na) + 2
    X = lambda m: 34 + float(m) * (W - 50) / 96
    Y = lambda n: H - 26 - n * (H - 40) / top

    def serie(side):
        d, n = f"M{X(0):.1f} {Y(0):.1f}", 0
        for m in sorted(sh[sh.side == side].minuto):
            n += 1
            d += f" H{X(m):.1f} V{Y(n):.1f}"
        return d + f" H{X(96):.1f}"

    cuenta = lambda side, m: int(((sh.side == side) & (sh.minuto <= m + 1e-9)).sum())
    uid = _uid()
    paso = 5 if top <= 32 else 10
    g = f"<defs><clipPath id='fe-rtc{uid}'><rect class='fe-rt-cr' x='0' y='-10' width='{W}' height='{H + 20}'/></clipPath></defs>"
    for k in range(0, top + 1, paso):
        dash = " stroke-dasharray='2 4'" if k else ""
        g += (f"<line class='ax' x1='{X(0):.1f}' x2='{X(96):.1f}' y1='{Y(k):.1f}' y2='{Y(k):.1f}'{dash}/>"
              f"<text x='{X(0) - 6:.1f}' y='{Y(k) + 3:.1f}' text-anchor='end'>{k}</text>")
    for m in (0, 15, 30, 45, 60, 75, 90):
        g += f"<text x='{X(m):.1f}' y='{H - 8}' text-anchor='middle'>{m}'</text>"
    g += (f"<line class='ax' x1='{X(45):.1f}' x2='{X(45):.1f}' y1='{Y(top):.1f}' y2='{Y(0):.1f}' stroke-dasharray='3 3'/>"
          f"<text x='{X(45) + 4:.1f}' y='{Y(top) + 10:.1f}'>DESCANSO</text>")
    g += (f"<g clip-path='url(#fe-rtc{uid})'><path d='{serie('home')}' fill='none' stroke='var(--ch, var(--home, #2563b8))' stroke-width='3'/>"
          f"<path d='{serie('away')}' fill='none' stroke='var(--ca, var(--away, #7c3aed))' stroke-width='3'/></g>")
    # quién marcó cada gol: el tiro que acabó en gol de ese equipo en ese minuto (en propia puerta no hay tiro)
    gt = sh[sh.resultado == "gol"].copy()
    usados, goles = set(), []
    for q in gl.itertuples():
        team = r.home if q.side == "home" else r.away
        quien = "en propia puerta"
        if not q.propia:
            c = gt[(gt.team == team) & ((gt.minuto - q.minuto).abs() <= 1.5) & ~gt.index.isin(usados)]
            quien = c.iloc[0].jugador if len(c) else ""
            if len(c):
                usados.add(c.index[0])
        side = "h" if q.side == "home" else "a"
        mm = float(q.minuto)
        goles.append([round(mm, 2), side])
        lab = f"{int(mm) + 1 if mm < 90 else 90}' · gol {N.del_(team)}" + (f" ({quien})" if quien else "")
        g += (f"<circle class='fe-gl' data-m='{mm:.2f}' cx='{X(mm):.1f}' cy='{Y(cuenta(q.side, mm)):.1f}' r='6' fill='#f0b23e' "
              f"stroke='#7a4f00' stroke-width='1.5'><title>{e(lab)}</title></circle>")
    g += f"<line class='fe-rt-hd ax' x1='{X(96):.1f}' x2='{X(96):.1f}' y1='{Y(top):.1f}' y2='{Y(0):.1f}'/>"
    sc = (f"<div class='fe-rt-sc'><a href='#{crests.tslug(r.home)}'>{crests.img(r.home, 46)}<b>{e(N.corto(r.home))}</b></a>"
          f"<div class='mk'><strong>{int(fh)}<i>-</i>{int(fa)}</strong><small>FINAL</small></div>"
          f"<a href='#{crests.tslug(r.away)}'><b>{e(N.corto(r.away))}</b>{crests.img(r.away, 46)}</a></div>")
    return (f"<div class='fe-rt fe-v' data-g='{json.dumps(goles)}' data-f='{int(fh)}-{int(fa)}' data-x0='34' data-xw='{(W - 50) / 96:.4f}'>{sc}"
            f"<svg viewBox='0 0 {W} {H}' role='img' aria-label='Tiros acumulados minuto a minuto: {nh} {e(N.del_(r.home))} y {na} {e(N.del_(r.away))}'>{g}</svg>"
            f"<div class='fe-k fe-rt-k'><span><i style='background:var(--ch, var(--home, #2563b8))'></i>{e(r.home)}</span>"
            f"<span><i style='background:var(--ca, var(--away, #7c3aed))'></i>{e(r.away)}</span><span><i class='b'></i>Gol</span>"
            f"<button type='button' class='fe-btn fe-rt-p'><svg width='10' height='11' viewBox='0 0 10 11' aria-hidden='true' style='vertical-align:-1px;margin-right:6px'><path d='M1 .5 9.5 5.5 1 10.5Z' fill='currentColor'/></svg>Reproducir</button></div>"
            "<p class='note'>Tiros acumulados de cada equipo. El añadido cuenta en el 45 y en el 90.</p></div>")


# ---------------------------------------------------------------------------- 49 · la línea del partido
def _pos_min(mn: str, cambio: bool = False) -> float | None:
    """«45'+2'» → posición de 0 a 100 en la tira: la primera parte va de 0 a 50 (con hasta 5 de añadido) y la segunda de
    50 a 100. Un cambio en el «45'» es del descanso (va en la raya del 50)."""
    import re as _re
    n = [int(x) for x in _re.findall(r"\d+", mn or "")]
    if not n:
        return None
    m, add = n[0], (n[1] if len(n) > 1 else 0)
    if m <= 45 and not (cambio and m == 45 and not add):
        return min(m, 45) + min(add, 5) * .9
    if m == 45:
        return 50.0
    return 50 + (min(m, 90) - 45) + min(add, 5) * .9


def momentos(r) -> list[dict]:
    """Momentos clave de la narración jugada a jugada de ESPN (solo donde la hay, Primera): palos, penaltis fallados o
    parados, paradas a remates desde el área pequeña y goles anulados por el VAR. {"min", "lado", "tipo", "txt"}."""
    import re as _re
    from . import db
    from .teams import canonical
    try:
        ev = db.query("SELECT event_id FROM espn_events WHERE match_id=?", (r.match_id,))
        f = config.RAW_DIR / "espn_pbp" / f"{ev.event_id.iloc[0]}.json"
        plays = json.loads(f.read_text(encoding="utf-8")).get("plays") or []
    except Exception:
        return []
    out = []
    for p in plays:
        t, txt = p.get("t") or "", p.get("txt") or ""
        team = canonical(p.get("team") or "")
        lado = "home" if team == r.home else "away" if team == r.away else ""
        who = (p.get("who") or [""])[0]
        if not lado or not who:
            continue
        cab = " de cabeza" if "header" in txt else ""
        portero = (_re.search(r"saved .*? by ([^()]+?) \(", txt) or [None, ""])[1].strip()
        if t == "Shot Hit Woodwork":
            out.append({"tipo": "palo", "txt": f"{who} da en el palo" + cab})
        elif t == "Penalty - Saved":
            out.append({"tipo": "pen", "txt": f"{portero} le para un penalti a {who}" if portero else f"Penalti parado a {who}"})
        elif t in ("Penalty - Hit Woodwork", "Penalty - Missed"):
            out.append({"tipo": "pen", "txt": f"Penalti fallado por {who}" + (" (al palo)" if "Woodwork" in t else "")})
        elif t.startswith("VAR") and "Not Awarded" in t:
            out.append({"tipo": "var", "txt": f"Gol anulado a {who} tras revisarlo el VAR"})
        elif t == "Shot On Target" and _re.search(r"very close range|six yard box", txt):
            out.append({"tipo": "par", "txt": f"{portero} para a bocajarro un remate{cab} de {who}" if portero
                        else f"Parada a bocajarro a un remate{cab} de {who}"})
        else:
            continue
        out[-1].update({"min": p.get("min") or "", "lado": lado, "quien": who})
    return out


def linea_html(r, inc: dict, jl=None) -> str:
    """«La línea del partido» (14/12/2026, sustituye a la carrera de tiros, que «ocupa demasiado»): una tira de 0' a 90'
    con los goles (balón y nombre), las rojas y los cambios en su minuto; el local arriba y el visitante abajo."""
    ev = inc.get("ev") or []
    goles = [x for x in ev if x["tipo"] in ("g", "pp")]
    fh, fa = _v(r, "fthg"), _v(r, "ftag")
    if fh is None or fa is None or len(goles) != int(fh) + int(fa):
        return ""
    if sum(1 for x in goles if x["para"] == "home") != int(fh):
        return ""
    jl = jl or (lambda n, t=None: e(n))
    cuenta, marcador = [0, 0], {}
    for x in sorted(goles, key=lambda z: _pos_min(z["min"]) or 0):     # el marcador después de cada gol
        cuenta[0 if x["para"] == "home" else 1] += 1
        marcador[id(x)] = f"{cuenta[0]}-{cuenta[1]}"
    try:
        mom = momentos(r)
    except Exception:
        mom = []
    marcas = {"home": [], "away": []}
    for x in ev:
        cambio = x["tipo"] == "sub"
        pos = _pos_min(x["min"], cambio)
        lado = x["para"] if x["tipo"] in ("g", "pp") else x["lado"]
        if pos is None or lado not in marcas:
            continue
        marcas[lado].append((pos, x))
    for x in mom:
        pos = _pos_min(x["min"])
        if pos is not None and x["lado"] in marcas:
            marcas[x["lado"]].append((pos, dict(x, tipo="m", clase=x["tipo"])))
    if not any(marcas.values()):
        return ""
    BAL = ("<svg viewBox='0 0 20 20' aria-hidden='true'><circle cx='10' cy='10' r='8.6' fill='#fff' stroke='#12263a' stroke-width='1.6'/>"
           "<path d='M10 6.2l3.3 2.4-1.3 3.9H8l-1.3-3.9z' fill='#12263a'/></svg>")
    TAR = "<i class='lp-am'></i>"
    PAL = ("<svg viewBox='0 0 20 20' aria-hidden='true'><path d='M3 17V4h14v13' fill='none' stroke='currentColor' stroke-width='2.4' "
           "stroke-linejoin='round'/><path d='M3 17h14' stroke='currentColor' stroke-width='1' stroke-dasharray='1.5 1.5'/></svg>")
    OCA = ("<svg viewBox='0 0 20 20' aria-hidden='true'><circle cx='10' cy='10' r='7.4' fill='#fff' stroke='currentColor' stroke-width='2'/>"
           "<path d='M10 6.8l2.8 2-1.1 3.3H8.3L7.2 8.8z' fill='currentColor'/></svg>")
    FLE = ("<svg viewBox='0 0 20 20' aria-hidden='true'><path d='M5 8h9l-3-3M15 12H6l3 3' fill='none' stroke='currentColor' "
           "stroke-width='2' stroke-linecap='round' stroke-linejoin='round'/></svg>")

    def piso(ocup: list, pos: float, letras: int, ancho: float, iz: bool) -> int:
        """La primera altura en la que el nombre no pisa a otro. `ancho`: píxeles de la tira (unos 900 en ordenador y
        350 en el móvil); el nombre ocupa sus letras más el balón y el minuto, hacia la derecha o, al final, a la izquierda."""
        w = (letras * 7.4 + 52) / ancho * 100
        a, b = (pos - w, pos + 2) if iz else (pos - 2, pos + w)
        for i, tramos in enumerate(ocup):
            if all(b + 1 < x or a - 1 > y for x, y in tramos):
                tramos.append((a, b))
                return i
        ocup.append([(a, b)])
        return len(ocup) - 1

    def fila(lado):
        team = r.home if lado == "home" else r.away
        out, ud, um, nd, nm = [], [], [], 1, 1        # alturas de los nombres en ordenador y en el móvil
        peq = []                                      # cambios, amarillas y ocasiones: iconos pequeños junto a la raya
        for pos, x in sorted(marcas[lado], key=lambda z: z[0]):
            mm = e(x["min"].replace("'+", "+"))
            if x["tipo"] in ("sub", "A", "m"):
                peq.append((pos, x, mm))
                continue
            iz = " iz" if pos > 70 else ""
            if x["tipo"] in ("g", "pp", "R"):
                n = len(x["quien"]) + len(x["min"]) + (6 if x["tipo"] == "pp" or x.get("pen") else 0) + (5 if x["tipo"] != "R" else 0)
                a, b = piso(ud, pos, n, 900, bool(iz)), piso(um, pos, n, 340, pos > 55)
                nd, nm = max(nd, a + 1), max(nm, b + 1)
                cl, kv = iz + (" izm" if pos > 55 else ""), f";--k:{min(a, 5)};--q:{min(b, 7)}"
            if x["tipo"] in ("g", "pp"):
                quien = jl(x["quien"], (r.home if x["lado"] == "home" else r.away) if x["lado"] else None)
                extra = " (p. p.)" if x["tipo"] == "pp" else " (pen.)" if x.get("pen") else ""
                out.append(f"<span class='lp-e lp-g{cl}' style='--x:{pos:.1f}{kv}'>{BAL}<span class='lp-n'><b>{mm}</b> {quien}{e(extra)}"
                           f"<em class='lp-m'>{marcador.get(id(x), '')}</em></span></span>")
            elif x["tipo"] == "R":
                out.append(f"<span class='lp-e lp-r{cl}' style='--x:{pos:.1f}{kv}' title='{mm} · roja a {e(x['quien'])}"
                           f"{' (segunda amarilla)' if x.get('doble') else ''}'><i></i><span class='lp-n'><b>{mm}</b> {jl(x['quien'], team)}</span></span>")
        grupos = []                                   # los que caen casi en el mismo minuto van juntos en un icono
        for pos, x, mm in peq:
            mm = x["min"].replace("'+", "+")          # sin escapar: el texto entero se escapa una vez abajo
            if grupos and pos - grupos[-1][0] < 2.6:
                grupos[-1][1].append((x, mm))
            else:
                grupos.append([pos, [(x, mm)]])
        orden = {"m": 0, "A": 1, "sub": 2}
        for pos, xs in grupos:
            lineas = []
            for x, mm in xs:
                if x["tipo"] == "sub":
                    lineas.append(f"{mm} · Entra {x['quien']}" + (f" por {x['otro']}" if x.get("otro") else ""))
                elif x["tipo"] == "A":
                    lineas.append(f"{mm} · Amarilla a {x['quien']}")
                else:
                    lineas.append(f"{mm} · {x['txt']}")
            top = min(xs, key=lambda z: orden[z[0]["tipo"]])[0]
            ic = (TAR if top["tipo"] == "A" else FLE if top["tipo"] == "sub" else PAL if top.get("clase") == "palo" else OCA)
            cls = {"A": "lp-ya", "sub": "lp-s"}.get(top["tipo"], "lp-o")
            n = f"<sup>{len(xs)}</sup>" if len(xs) > 1 else ""
            txt = "&#10;".join(e(t) for t in lineas)
            out.append(f"<span class='lp-e lp-p {cls}' style='--x:{pos:.1f}' tabindex='0' role='button' data-t='{txt}' "
                       f"aria-label='{txt}'>{ic}{n}</span>")
        return f"<div class='lp-f lp-{lado[0]}' style='--nd:{min(nd, 6)};--nm:{min(nm, 8)}'>" + "".join(out) + "</div>"

    hh, ha = _v(r, "hthg"), _v(r, "htag")
    desc = f"DESC. <b>{int(hh)}-{int(ha)}</b>" if hh is not None and ha is not None else "DESC."
    eje = "".join(f"<span class='lp-t' style='--x:{x}'>{t}</span>"
                  for x, t in ((0, "0'"), (15, "15'"), (30, "30'"), (50, desc), (65, "60'"), (80, "75'"), (100, "90'")))
    hay = {x[1]["tipo"] for v in marcas.values() for x in v} | {x[1].get("clase") for v in marcas.values() for x in v}
    cab = (f"<div class='lp-k'><span><i style='background:var(--ch, var(--home, #2563b8))'></i>{e(N.corto(r.home))}</span>"
           f"<span><i style='background:var(--ca, var(--away, #7c3aed))'></i>{e(N.corto(r.away))}</span>"
           f"<span>{BAL}Gol</span>" + ("<span><i class='rj'></i>Roja</span>" if "R" in hay else "")
           + ("<span><i class='am'></i>Amarilla</span>" if "A" in hay else "")
           + (f"<span class='lp-ks'>{FLE}Cambio</span>" if "sub" in hay else "")
           + (f"<span class='lp-ko'>{PAL}Palo</span>" if "palo" in hay else "")
           + (f"<span class='lp-ko'>{OCA}Ocasión</span>" if hay & {"pen", "par", "var"} else "")
           + "<span class='lp-kt'>Toca un icono para ver quién</span></div>")
    return (f"<div class='lp fe-v' role='group' aria-label='La línea del partido: goles, tarjetas, cambios y ocasiones minuto a minuto'>{cab}"
            f"{fila('home')}<div class='lp-ej'><span class='lp-1'></span><span class='lp-2'></span>{eje}</div>{fila('away')}</div>")


# ---------------------------------------------------------------------------- 25 · el contexto en iconos (tira azul)
def _arb_a(n):
    from .arbitro import arb_a
    return arb_a(n)


IC = {
    "sol": "<svg class='fe-ic' viewBox='0 0 30 30' aria-hidden='true'><circle cx='15' cy='15' r='5.5'/><path d='M15 3v3M15 24v3M3 15h3M24 15h3M6.5 6.5l2 2M21.5 21.5l2 2M6.5 23.5l2-2M21.5 8.5l2-2'/></svg>",
    "lluvia": "<svg class='fe-ic' viewBox='0 0 30 30' aria-hidden='true'><path d='M9 17a5 5 0 0 1 .6-9.9A6.5 6.5 0 0 1 22 8.4 4.4 4.4 0 0 1 21.5 17z'/><path d='M10 20.5l-1.4 3M15 20.5l-1.4 3M20 20.5l-1.4 3'/></svg>",
    "nubes": "<svg class='fe-ic' viewBox='0 0 30 30' aria-hidden='true'><path d='M8.5 22a5.5 5.5 0 0 1 .5-11 7 7 0 0 1 13.4 1.6A4.7 4.7 0 0 1 22 22z'/></svg>",
    "cama": "<svg class='fe-ic' viewBox='0 0 30 30' aria-hidden='true'><path d='M3 23V8M3 17h24v6M27 17v-3a4 4 0 0 0-4-4h-9v7'/><circle cx='8.5' cy='13' r='2.5'/></svg>",
    "ruta": "<svg class='fe-ic' viewBox='0 0 30 30' aria-hidden='true'><circle cx='7' cy='22' r='3'/><circle cx='23' cy='8' r='3'/><path d='M9.5 20.5c4-1 3-7 7-8.5s4.5-1.5 4.5-1.5' stroke-dasharray='2 3'/></svg>",
    "pito": "<svg class='fe-ic' viewBox='0 0 30 30' aria-hidden='true'><path d='M4 13h13a7 7 0 1 1-6.6 9.4L4 19z'/><circle cx='17' cy='20' r='2'/><path d='M14 9V5M19 10l2-3M10 10L8 7'/></svg>",
}


def _contexto(r) -> dict:
    """Clima, descanso, viaje y árbitro del partido, tal y como los tiene la ficha (columnas del contexto)."""
    out = {}
    t, rain, wind = _v(r, "wx_temp"), _v(r, "wx_rain"), _v(r, "wx_wind")
    if t is not None:
        lluvia = "sin lluvia" if not rain or rain < 0.1 else f"lluvia de {_coma(rain)}\u00a0mm"
        out["clima"] = (f"{t:.0f} °C", lluvia, wind)
    dh, da = _v(r, "h_rest_all"), _v(r, "a_rest_all")
    if dh is not None and da is not None:
        out["descanso"] = (round(dh), round(da))
    km = _v(r, "a_travel_km")
    if km is not None and km >= 5:      # un derbi de ciudad no tiene viaje: salía «0 km» (26/12/2026)
        out["viaje"] = km
    ref = getattr(r, "referee", None)
    if not (isinstance(ref, str) and ref.strip()):   # el designado apuntado a mano (arbitro <equipo> <nombre>) aún sin ingesta
        try:
            from . import bajas as _bj
            ref = _bj.referees_override().get(getattr(r, "match_id", ""), "")
        except Exception:
            ref = ""
    out["arbitro"] = ref if isinstance(ref, str) and ref.strip() else ""
    return out


ARB_PEND = "Árbitro: por designar"     # sin árbitro: va en pequeño, sin dato grande (10/12/2026)


def _ic_clima(r) -> str:
    """El icono del tiempo según la lluvia prevista: gotas desde 1 mm, nube si es poca y sol si no llueve."""
    rain = _v(r, "wx_rain")
    return IC["sol"] if not rain or rain < 0.1 else IC["nubes"] if rain < 1 else IC["lluvia"]


def tira_items(r) -> list[tuple[str, str, str]]:
    """Lo que enseña la tira del contexto: (icono, dato, explicación). Va en la cabecera del partido desde el 10/12/2026."""
    c = _contexto(r)
    it = []
    if "clima" in c:
        it.append((_ic_clima(r), c["clima"][0], c["clima"][1]))
    if "descanso" in c:
        a, b = c["descanso"]
        it.append((IC["cama"], f"{a}\u00a0{'día' if str(a) == '1' else 'días'}", "de descanso los dos") if str(a) == str(b)
                  else (IC["cama"], f"{a} y {b}\u00a0días", "de descanso"))
    if "viaje" in c:
        it.append((IC["ruta"], f"{_mil(c['viaje'])}\u00a0km", f"viaje {N.del_(r.away)}"))
    it.append((IC["pito"], c["arbitro"], "árbitro") if c["arbitro"] else (IC["pito"], "", ARB_PEND))
    return it


def tira_html(r) -> str:
    it = tira_items(r)
    if len(it) < 2:
        return ""
    return ("<div class='fe-tira' aria-label='El contexto del partido'>"
            + "".join(f"<div style='--i:{i}'>{ic}<div>{f'<b>{e(b)}</b>' if b else ''}<span>{e(s)}</span></div></div>" for i, (ic, b, s) in enumerate(it))
            + "</div>")


# ---------------------------------------------------------------------------- 46 · la previa en historias
_PAL = {"G": "Gana", "E": "Empata", "P": "Pierde"}


def _racha(team: str, before, m: pd.DataFrame) -> list[tuple[str, str]]:
    g = m[m.played.astype(bool) & ((m.home == team) | (m.away == team)) & (m.date < pd.Timestamp(before))].sort_values("date").tail(5)
    out = []
    for x in g.itertuples():
        gf, ga = (x.fthg, x.ftag) if x.home == team else (x.ftag, x.fthg)
        k = "G" if gf > ga else ("E" if gf == ga else "P")
        out.append((k, f"{x.home} {int(x.fthg)}-{int(x.ftag)} {x.away}"))
    return out


def _goleadores(team: str, season: str, n: int = 2) -> list[tuple[str, str, int]]:
    def f():
        ps = _q("SELECT p.team, p.player, p.player_id, p.totalGoals, p.minutes FROM player_stats p JOIN matches m ON m.match_id = p.match_id "
                "WHERE m.season = ? AND m.played = 1", (season,))
        ps["totalGoals"] = pd.to_numeric(ps.totalGoals, errors="coerce").fillna(0)
        ps["minutes"] = pd.to_numeric(ps.minutes, errors="coerce").fillna(0)
        ps["pid"] = ps.player_id.map(_pid)
        return ps.groupby(["team", "pid"]).agg(n=("player", "first"), g=("totalGoals", "sum"), m=("minutes", "sum")).reset_index()
    a = _cache(("gol", season), f)
    from . import fichajes          # va en lo que viene: sin quien ya no está
    x = a[(a.team == team) & (a.g > 0) & ~a.n.isin(fichajes.se_fue(team))].sort_values(["g", "m"], ascending=[False, True]).head(n)
    return [(r.n, r.pid, int(r.g)) for r in x.itertuples()]


# ---------------------------------------------------------------------------- 47 · historias con gráficos (13/12/2026)
# El usuario aprobó los bocetos A (la previa en 8 pantallas) y B (la jornada de la Portada) el 13/12/2026: «las historias
# tienen que ser mucho más atractivas visualmente». Cada pantalla lleva un dibujo que se entiende de un vistazo.
_NAVY = "#12263a"
_NUM = {2: "Dos", 3: "Tres", 4: "Cuatro", 5: "Cinco", 6: "Seis", 7: "Siete", 8: "Ocho", 9: "Nueve", 10: "Diez"}


def _lum(hx: str) -> float:
    try:
        c = [int(hx.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    except (ValueError, AttributeError):
        return 0.0
    c = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in c]
    return .2126 * c[0] + .7152 * c[1] + .0722 * c[2]


def _contraste(a: str, b: str) -> float:
    la, lb = _lum(a), _lum(b)
    return (max(la, lb) + .05) / (min(la, lb) + .05)


def _col_noche(t: str) -> str | None:
    """Color del club que se ve sobre el azul marino de las historias (contraste 3 o más)."""
    k = crests.kit(t) or ("", "", "")
    for c in (crests.color(t), k[0], k[1]):
        if isinstance(c, str) and c.startswith("#") and len(c) == 7 and _contraste(c, _NAVY) >= 3.0:
            return c
    return None


def colores_noche(home: str, away: str) -> tuple[str, str]:
    """Los colores de los dos equipos en las historias: el de cada club si se ve sobre el azul; si los dos se parecen,
    el visitante en gris claro."""
    ch, ca = _col_noche(home) or "#f0b23e", _col_noche(away) or "#8fc3ff"
    rgb = lambda h: [int(h[i:i + 2], 16) for i in (1, 3, 5)]
    near = lambda x, y: sum((p - q) ** 2 for p, q in zip(rgb(x), rgb(y))) ** .5 < 110
    if near(ch, ca):
        ca = "#c9d2db" if not near(ch, "#c9d2db") else "#f0b23e"
    return ch, ca


def _tinta(c: str) -> str:
    """Texto que se lee sobre un fondo de color `c`."""
    return _NAVY if _lum(c) > .3 else "#fff"


def _cifra(v, d=0) -> str:
    return (f"{float(v):.{d}f}").replace(".", ",")


def hs_timeline(goles: list, ch: str, ca: str) -> str:
    """La línea del tiempo de los goles: (minuto, 'home'|'away'), los del local arriba y los del visitante abajo. Dos goles
    muy seguidos del mismo equipo no se pisan: el segundo sube (o baja) un escalón."""
    pts, ult = [], {"home": [], "away": []}
    for mn, sd in sorted(goles):
        x = 12 + min(mn, 95) / 95 * 256
        lv = 0
        while any(abs(x - x0) < 21 and l0 == lv for x0, l0 in ult[sd]):
            lv += 1
        ult[sd].append((x, lv))
        pts.append((x, lv, sd, mn if mn <= 90 else "90+"))
    alto = {sd: max([lv for _, lv, s_, _ in pts if s_ == sd], default=0) for sd in ("home", "away")}
    ax = 22 * (alto["home"] + 1) + 14
    H = ax + 22 * (alto["away"] + 1) + 30
    out = ""
    for x, lv, sd, mn in pts:
        y = ax - 22 * (lv + 1) if sd == "home" else ax + 22 * (lv + 1)
        c = ch if sd == "home" else ca
        out += (f"<g class='hs-gl'><line x1='{x:.0f}' y1='{ax}' x2='{x:.0f}' y2='{y}'/><circle cx='{x:.0f}' cy='{y}' r='9.5' style='fill:{c}'/>"
                f"<text x='{x:.0f}' y='{y + 3.5}' style='fill:{_tinta(c)}'>{mn}</text></g>")
    return (f"<svg viewBox='0 0 280 {H}' class='hs-tl' role='img' aria-label='Minuto de cada gol'><line x1='12' y1='{ax}' x2='268' y2='{ax}' class='ax'/>"
            f"<line x1='134.7' y1='{ax - 6}' x2='134.7' y2='{ax + 6}' class='ht'/><text x='12' y='{H - 2}' class='lb'>0'</text>"
            f"<text x='134.7' y='{H - 2}' class='lb' text-anchor='middle'>Descanso</text><text x='268' y='{H - 2}' class='lb' text-anchor='end'>90'</text>{out}</svg>")


def hs_stats(filas: list, ch: str, ca: str) -> str:
    """Barras partidas (local | visitante) con la cifra a cada lado: [(etiqueta, local, visitante)]."""
    out = ""
    for i, (lab, a, b) in enumerate(filas):
        t = (a + b) or 1
        out += (f"<div class='hs-st' style='--i:{i}'><em>{_cifra(a)}</em><span class='hs-st-b'><i style='width:{100 * a / t:.0f}%;background:{ch}'></i>"
                f"<i style='width:{100 * b / t:.0f}%;background:{ca}'></i></span><em>{_cifra(b)}</em><small>{e(lab)}</small></div>")
    return f"<div class='hs-sts'>{out}</div>" if out else ""


def hs_donut(L: int, E: int, V: int) -> str:
    t = (L + E + V) or 1
    C = 2 * math.pi * 44
    segs, off = "", 0.0
    for k, v in (("c1", L), ("c2", E), ("c3", V)):
        if v:
            d = C * v / t
            segs += (f"<circle cx='60' cy='60' r='44' class='hs-d {k}' stroke-dasharray='{max(d - 2, .1):.1f} {C:.1f}' "
                     f"stroke-dashoffset='{-off:.1f}' transform='rotate(-90 60 60)'/>")
            off += d
    return (f"<div class='hs-dn'><svg viewBox='0 0 120 120' aria-hidden='true'><circle cx='60' cy='60' r='44' class='hs-d0'/>{segs}</svg>"
            f"<ul><li><i class='c1'></i>Gana el local<b>{L}</b></li><li><i class='c2'></i>Empate<b>{E}</b></li>"
            f"<li><i class='c3'></i>Gana el visitante<b>{V}</b></li></ul></div>")


def hs_slope(mov: list, img, nombre) -> str:
    """La tabla que se mueve: [(equipo, puesto antes, puesto después)], una raya por equipo de un lado a otro."""
    rk = sorted({a for _, a, _ in mov} | {b for _, _, b in mov})
    n = len(rk)
    H = max(200, min(400, 28 * (n - 1) + 40))
    y = lambda p: 20 + rk.index(p) * ((H - 40) / max(1, n - 1))
    lines, lab = "", ""
    for i, (t, a, b) in enumerate(mov):
        c = "up" if b < a else "dn"
        lines += f"<line class='{c}' style='--i:{i}' x1='18' y1='{y(a):.1f}' x2='62' y2='{y(b):.1f}' vector-effect='non-scaling-stroke'/>"
        lab += f"<span class='l' style='top:{y(a):.0f}px'>{a}.º</span>"
        lab += f"<span class='r {c}' style='top:{y(b):.0f}px'><em>{b}.º</em>{img(t, 20)}<b>{e(nombre(t))}</b></span>"
    return (f"<div class='hs-sl' style='height:{H}px'><span class='hd' style='left:0'>Antes</span><span class='hd' style='left:52%'>Después</span>"
            f"<svg viewBox='0 0 100 {H}' preserveAspectRatio='none' aria-hidden='true'>{lines}</svg>{lab}</div>")


def hs_rachas(m: pd.DataFrame, equipos, hasta) -> list[tuple[str, str, list[str], float]]:
    """Rachas que destacan después de una jornada: (equipo, frase, últimos seis resultados del más reciente al más
    antiguo, peso). Solo la temporada en curso."""
    cur = m[m.played.astype(bool) & (m.date <= pd.Timestamp(hasta))]
    if cur.empty:
        return []
    cur = cur[cur.season == cur.season.max()].sort_values("date")
    out = []
    for t in equipos:
        g = cur[(cur.home == t) | (cur.away == t)]
        R = []
        for x in g.itertuples():
            gf, ga = (x.fthg, x.ftag) if x.home == t else (x.ftag, x.fthg)
            R.append("G" if gf > ga else ("E" if gf == ga else "P"))
        if len(R) < 3:
            continue
        R = R[::-1]
        run = lambda ok: next((i for i, k in enumerate(R) if not ok(k)), len(R))
        w, l, inv, sg = run(lambda k: k == "G"), run(lambda k: k == "P"), run(lambda k: k != "P"), run(lambda k: k != "G")
        num = lambda k: _NUM.get(k, str(k))
        fr = None
        if w >= 3:
            fr, p = f"{num(w)} victorias seguidas", w + .5
        elif l >= 3:
            fr, p = f"{num(l)} derrotas seguidas", l + .4
        elif R[0] == "G" and len(R) > 1 and run_(R[1:], "G") >= 3:
            k = run_(R[1:], "G")
            fr, p = f"Gana tras {num(k).lower()} partidos sin ganar", k + .2
        elif inv >= 5:
            fr, p = f"{num(inv)} partidos sin perder", inv
        elif sg >= 5:
            fr, p = f"{num(sg)} partidos sin ganar", sg - .1
        if fr:
            out.append((t, fr, R[:6], p))
    return sorted(out, key=lambda z: -z[3])


def run_(R: list, evita: str) -> int:
    return next((i for i, k in enumerate(R) if k == evita), len(R))


def hs_racha_html(rs: list, img, nombre, lk=None) -> str:
    rows = ""
    for i, (t, fr, R, _) in enumerate(rs):
        pal = {"G": "ganó", "E": "empató", "P": "perdió"}
        sq = "".join(f"<i class='{k}{' ult' if j == 0 else ''}'></i>" for j, k in enumerate(R))
        cr = lk(t) if lk else img(t, 34)
        rows += (f"<div class='hs-rc' style='--i:{i}'>{cr}<div><b>{e(nombre(t))}</b><span>{e(fr)}</span>"
                 f"<div class='hs-rc-s' role='img' aria-label='Del más reciente al más antiguo: {', '.join(pal[k] for k in R)}'>{sq}</div></div></div>")
    return rows


# La jornada en historias de la Portada, estilo B «Cartel con foto» (aprobado el 17/12/2026): la foto del estadio arriba con
# la cifra o el marcador en grande y, debajo, en blanco, el gráfico y una frase. Sin la línea escalonada del marcador
# («cutrísima»): la remontada va en una tira de 0' a 90' y la cadena de goles con el marcador tras cada uno.
def colores_dia(home: str, away: str) -> tuple[str, str]:
    """Los colores de los dos equipos sobre blanco: el de cada club si se ve (contraste 3 o más); si no, el azul del
    local o el morado del visitante; si los dos se parecen, el visitante en gris."""
    def todos(t):
        k = crests.kit(t) or ("", "", "")
        out = []
        for c in (crests.color(t), k[0], k[1]):
            if isinstance(c, str) and c.startswith("#") and len(c) == 7 and _contraste(c, "#ffffff") >= 3.0 and c.lower() not in out:
                out.append(c.lower())
        return out
    rgb = lambda h: [int(h[i:i + 2], 16) for i in (1, 3, 5)]
    near = lambda x, y: sum((p - q) ** 2 for p, q in zip(rgb(x), rgb(y))) ** .5 < 110
    H, A = todos(home) or ["#2563b8"], todos(away) or ["#7c3aed"]
    # si los dos primeros se parecen, se prueba otro color del visitante y luego otro del local; si no, el visitante en gris
    for ch, ca in [(H[0], a) for a in A] + [(h, a) for h in H[1:] for a in A]:
        if not near(ch, ca):
            return ch, ca
    return H[0], next((c for c in ("#6b7783", "#7c3aed", "#b7791f") if not near(H[0], c)), "#6b7783")


def hjb_tira(goles: list, ch: str, ca: str, sep: float = 7) -> str:
    """La tira de 0' a 90' con cada gol en su minuto: [{'x': minuto para colocarlo, 'lab': '15' o '90+1', 'side', 'tip'}].
    Los del local arriba y los del visitante abajo; dos muy seguidos del mismo equipo no se pisan (el segundo sube)."""
    ult, pts = {"home": [], "away": []}, []
    for i, g in enumerate(goles):
        x = 2 + min(max(g["x"], 0), 95) / 95 * 96
        lv = 0
        while any(abs(x - x0) < sep and l0 == lv for x0, l0 in ult[g["side"]]):
            lv += 1
        ult[g["side"]].append((x, lv))
        pts.append((x, lv, g, i))
    alto = {sd: 1 + max([lv for _, lv, g, _ in pts if g["side"] == sd], default=-1) for sd in ("home", "away")}
    arriba = 24 * max(alto["home"], 1) + 4
    H = arriba + 24 * max(alto["away"], 1) + 20
    out = ""
    for x, lv, g, i in pts:
        c = ch if g["side"] == "home" else ca
        top = arriba - 24 * (lv + 1) if g["side"] == "home" else arriba + 4 + 24 * lv
        out += (f"<span class='hjb-tg' style='left:{x:.1f}%;top:{top}px;background:{c};color:{_tinta(c)};--i:{i}' title='{e(g.get('tip', ''))}'>"
                f"{e(g['lab'])}</span>")
    return (f"<div class='hjb-tl' style='height:{H}px' role='img' aria-label='Minuto de cada gol'>"
            f"<i class='ax' style='top:{arriba}px'></i><i class='ht' style='top:{arriba - 6}px'></i>{out}"
            f"<small style='left:0'>0'</small><small style='left:50%;transform:translateX(-50%)'>Descanso</small><small style='right:0'>90'</small></div>")


def hjb_quien(goles: list, ch: str, ca: str, jl) -> str:
    """Quién marcó, con sus minutos, en el color de su equipo: [{'side', 'j', 'pid', 'lab', 'pen', 'og'}]."""
    por: dict = {}
    for g in goles:
        k = (g["side"], "En propia puerta" if g.get("og") else g["j"])
        por.setdefault(k, {"pid": g.get("pid", ""), "m": []})["m"].append(f"{g['lab']}'" + (" (p.)" if g.get("pen") else ""))
    return "<div class='hjb-who'>" + "".join(
        f"<span style='--c:{ch if sd == 'home' else ca}'><b>{e(n) if n == 'En propia puerta' else jl(n, v['pid'])}</b> {' '.join(v['m'])}</span>"
        for (sd, n), v in por.items()) + "</div>"


def hjb_cadena(goles: list, ch: str, ca: str, jl, clave: tuple | None = None) -> str:
    """La cadena de goles: una fila por gol, el goleador del local a la izquierda y el del visitante a la derecha, y en
    medio el marcador tras ese gol en una etiqueta del color de quien marcó. `clave` (local, visitante) resalta el
    marcador desde el que empezó la remontada."""
    gh = ga = 0
    out = ""
    for i, g in enumerate(goles):
        if g["side"] == "home":
            gh += 1
        else:
            ga += 1
        c = ch if g["side"] == "home" else ca
        quien = ("En propia puerta" if g.get("og") else jl(g["j"], g.get("pid", ""))) + (" <small>(p.)</small>" if g.get("pen") else "")
        celda = f"<span class='n'><em>{e(g['lab'])}'</em> {quien}</span>"
        k = " k" if clave and (gh, ga) == tuple(clave) else ""
        fin = " fin" if i == len(goles) - 1 else ""
        out += (f"<div class='hjb-cd-r{k}{fin}' style='--i:{i}'>{celda if g['side'] == 'home' else '<span></span>'}"
                f"<b style='background:{c};color:{_tinta(c)}'>{gh}-{ga}</b>{celda if g['side'] == 'away' else '<span></span>'}</div>")
    return f"<div class='hjb-cd{' apr' if len(goles) > 7 else ''}'>{out}</div>"


def hjb_barras(filas: list, ch: str, ca: str) -> str:
    """Barras partidas (local | visitante) con la cifra a cada lado: [(etiqueta, local, visitante, decimales)]."""
    out = ""
    for i, (lab, a, b, d) in enumerate(filas):
        t = (a + b) or 1
        out += (f"<div class='hjb-hb' style='--i:{i}'><em>{_cifra(a, d)}</em><span class='b'><i style='width:{100 * a / t:.0f}%;background:{ch}'></i>"
                f"<i style='width:{100 * b / t:.0f}%;background:{ca}'></i></span><em>{_cifra(b, d)}</em><small>{e(lab)}</small></div>")
    return f"<div class='hjb-hbs'>{out}</div>" if out else ""


def hjb_ventaja(vals: list, nombre: str) -> str:
    """La ventaja del líder sobre el segundo al acabar cada jornada, en columnas: hacia arriba si iba por delante y hacia
    abajo si iba por detrás; la última, la de ahora, en ámbar."""
    n = len(vals)
    if not n:
        return ""
    mx = max([abs(v) for v in vals] + [3])
    neg = any(v < 0 for v in vals)
    W, H = 280, 112
    y0 = 18 + (H - 34) * (mx / (mx + (mx if neg else 0)) if neg else 1)
    esc = (y0 - 18) / mx
    bw = (W - 24) / n
    out = ""
    for i, v in enumerate(vals):
        x = 12 + i * bw + bw * .14
        h = max(abs(v) * esc, 1.5 if v == 0 else 0)
        y = y0 - h if v >= 0 else y0
        cls = "u" if i == n - 1 else ("p" if v > 0 else ("n" if v < 0 else "z"))
        out += (f"<rect class='{cls}' x='{x:.1f}' y='{y:.1f}' width='{bw * .72:.1f}' height='{h:.1f}' style='--i:{i}'>"
                f"<title>Jornada {i + 1}: {'+' if v > 0 else ''}{v}</title></rect>")
    ult = vals[-1]
    xl = 12 + (n - 1) * bw + bw * .5
    yl = (y0 - abs(ult) * esc - 5) if ult >= 0 else (y0 + abs(ult) * esc + 14)
    return (f"<svg class='hjb-vt' viewBox='0 0 {W} {H}' role='img' aria-label='Ventaja {e(nombre)} jornada a jornada'>"
            f"<text x='12' y='10' class='t'>{e(nombre.upper())} POR DELANTE</text>"
            f"<line x1='10' x2='{W - 10}' y1='{y0:.1f}' y2='{y0:.1f}' class='ax'/>{out}"
            f"<text x='{xl:.1f}' y='{yl:.1f}' text-anchor='middle' class='v'>{'+' if ult > 0 else ''}{ult}</text>"
            f"<text x='12' y='{H - 1}' class='t'>J1</text><text x='{W - 12}' y='{H - 1}' text-anchor='end' class='t'>J{n}</text></svg>")


def hjb_slope(mov: list, img, nombre) -> str:
    """Quién sube y quién baja: [(equipo, antes, después)]. A la izquierda los puestos de antes, a la derecha los de
    después con el escudo, y una raya de cada equipo de un lado a otro (verde si sube, roja si baja)."""
    ant = sorted(mov, key=lambda z: z[1])
    des = sorted(mov, key=lambda z: z[2])
    rh, top = 26, 22
    H = top + rh * len(mov)
    ya = {t: top + rh * i + rh / 2 for i, (t, _, _) in enumerate(ant)}
    yd = {t: top + rh * i + rh / 2 for i, (t, _, _) in enumerate(des)}
    lines = "".join(f"<line class='{'up' if b < a else 'dn'}' x1='0' x2='100' y1='{ya[t]:.0f}' y2='{yd[t]:.0f}' style='--i:{i}' vector-effect='non-scaling-stroke'/>"
                    for i, (t, a, b) in enumerate(mov))
    izq = "".join(f"<span class='l' style='top:{ya[t]:.0f}px'>{a}.º</span>" for t, a, _ in ant)
    der = "".join(f"<span class='r' style='top:{yd[t]:.0f}px;--i:{i}'><em>{b}.º</em>{img(t, 18)}<b>{e(nombre(t))}</b>"
                  f"<i class='{'up' if b < a else 'dn'}'>{'▲' if b < a else '▼'}{abs(a - b)}</i></span>" for i, (t, a, b) in enumerate(des))
    return (f"<div class='hjb-sl' style='height:{H}px'><span class='hd' style='left:0'>Antes</span><span class='hd' style='left:40%'>Después</span>"
            f"<svg viewBox='0 0 100 {H}' preserveAspectRatio='none' aria-hidden='true'>{lines}</svg>{izq}{der}</div>")


def _forma(team: str, before, m: pd.DataFrame, n: int = 5) -> list[dict]:
    g = m[m.played.astype(bool) & ((m.home == team) | (m.away == team)) & (m.date < pd.Timestamp(before))].sort_values("date").tail(n)
    out = []
    for x in g.itertuples():
        casa = x.home == team
        gf, ga = (int(x.fthg), int(x.ftag)) if casa else (int(x.ftag), int(x.fthg))
        out.append({"k": "G" if gf > ga else ("E" if gf == ga else "P"), "gf": gf, "ga": ga, "riv": x.away if casa else x.home, "casa": casa,
                    "txt": f"{x.home} {int(x.fthg)}-{int(x.ftag)} {x.away}"})
    return out


def _forma_html(team: str, F: list[dict], st: dict, c: str) -> str:
    pal = {"G": "Gana", "E": "Empata", "P": "Pierde"}
    tiles = "".join(f"<span class='hs-ft {f['k']}{' ult' if i == len(F) - 1 else ''}' style='--i:{i}' title='{pal[f['k']]}: {e(f['txt'])}'>"
                    f"<b>{f['gf'] if f['casa'] else f['ga']}-{f['ga'] if f['casa'] else f['gf']}</b>{crests.img(f['riv'], 18)}<small>{'Casa' if f['casa'] else 'Fuera'}</small></span>"
                    for i, f in enumerate(F))
    pts, acc = 0, []
    for f in F:
        pts += {"G": 3, "E": 1, "P": 0}[f["k"]]
        acc.append(pts)
    n = len(F)
    xs = [20 + (240 * i / (n - 1) if n > 1 else 120) for i in range(n)]
    yv = lambda v: 68 - v * 60 / (3 * n)
    path = " ".join(f"{x:.0f},{yv(v):.1f}" for x, v in zip(xs, acc))
    spark = (f"<svg viewBox='0 0 280 74' class='hs-sp' aria-hidden='true'><line x1='20' y1='8' x2='260' y2='8' class='mx'/>"
             f"<polyline points='{path}' class='ln' pathLength='1' style='stroke:{c}'/>"
             + "".join(f"<circle cx='{x:.0f}' cy='{yv(v):.1f}' r='4.5' style='stroke:{c};--i:{i}'/>" for i, (x, v) in enumerate(zip(xs, acc))) + "</svg>")
    pos = f"<span class='hs-pos'>{st['pos']}.º</span>" if st else ""
    return (f"<div class='hs-fm'><div class='hs-fm-h'>{crests.img(team, 26)}<b>{e(N.corto(team))}</b>{pos}<span class='hs-pts'>{pts} de {3 * n} pts</span></div>"
            f"<div class='hs-fm-t' style='--n:{n}'>{tiles}</div>{spark}</div>")


def _h2h(home: str, away: str, m: pd.DataFrame, exclude: str, n: int = 5) -> pd.DataFrame:
    return m[m.played.astype(bool) & (m.match_id != exclude) & (((m.home == home) & (m.away == away)) | ((m.home == away) & (m.away == home)))
             ].sort_values("date").tail(n)


def _icono_baja(txt: str) -> tuple[str, str]:
    low = txt.lower()
    if "ancion" in low or "anción" in low or "roja" in low or "amarilla" in low:
        return "red", "S"
    if "lesi" in low or "rotura" in low or "esguince" in low or "molestia" in low or "operad" in low or "rodilla" in low or "muscular" in low:
        return "inj", "+"
    return "out", "–"


def _tit_portada(home, away, sh, sa, p) -> str:
    """Titular de la portada de las historias, con «|» antes de lo que va en ámbar."""
    n = 22 if config.LIGA == "2" else 20
    a_, b_ = (sh or {}).get("pos"), (sa or {}).get("pos")
    if a_ and b_:
        if min(a_, b_) > n - 5:
            return "Duelo en el|sótano"
        if max(a_, b_) <= 4:
            return "Duelo en lo|más alto"
    if p and p[0] == p[0]:
        k = max(range(3), key=lambda i: p[i])
        if p[k] >= .6 and k != 1:
            return f"{N.corto(home if k == 0 else away)},|gran favorito"
        if max(p) - min(p) < .12:
            return "Partido|abierto"
    return f"{N.corto(home)} vs|{N.corto(away)}"


def _sub_portada(sh, sa) -> str:
    a_, b_ = (sh or {}).get("pos"), (sa or {}).get("pos")
    if not (a_ and b_):
        return ""
    d = abs(int(sh.get("pts", 0)) - int(sa.get("pts", 0)))
    cola = f", empatados a {sh['pts']} puntos" if d == 0 else (f", a un punto" if d == 1 else f", a {d} puntos")
    return f"<p class='hs-sub'>El {a_}.º recibe al {b_}.º{cola}.</p>"


def _tit_forma(home, away, fh, fa) -> str:
    v = lambda F: sum(1 for f in F if f["k"] == "G")
    if len(fh) == 5 and len(fa) == 5 and v(fh) == 0 and v(fa) == 0:
        return "Cinco sin|ganar"
    for t, F in ((home, fh), (away, fa)):
        if len(F) == 5 and v(F) >= 4:
            return f"{N.corto(t)}|llega lanzado"
    for t, F in ((home, fh), (away, fa)):
        if len(F) == 5 and all(f["k"] == "P" for f in F[-3:]):
            return f"{N.corto(t)},|en caída"
    return "Cómo|llegan"


def historias_html(r, hour: str = "", x: dict | None = None) -> str:
    """Botón «Ver la previa en historias» y las pantallas, ocultas hasta que se pulsa el botón. Formato A de los bocetos
    del 13/12/2026: portada con la foto del estadio, cómo llegan, quién marca, cara a cara, lo que esperamos, bajas,
    contexto y la apuesta. `x` trae lo que calcula report.py (probabilidades, cifras previstas, bajas y apuestas)."""
    from . import fotos, tema
    from . import report as R
    x = x or {}
    m = R.MATCHES_REF.get("m")
    if m is None:
        return ""
    home, away = r.home, r.away
    ch, ca = colores_noche(home, away)
    season = str(r.match_id).split("_", 1)[0]
    lk_t = lambda t, s: f"<a class='fe-st-a' href='#{crests.tslug(t)}' aria-label='{e(t)}'>{crests.img(t, s)}</a>"
    plk = lambda html_: html_.replace("<a class='pl'", "<a class='fe-st-a pl'")
    S = []   # (antetítulo, título, cuerpo, clase, estilo)
    sh, sa = R.season_stats(home, r.date) or {}, R.season_stats(away, r.date) or {}
    cuando = R._day_label(pd.Timestamp(r.date)) + (f" · {hour}" if hour else "")
    md = f"Jornada {int(r.matchday)} · " if r.matchday == r.matchday else ""
    # 1 · portada: la foto del estadio del local, los escudos y el 1 X 2
    p = x.get("p") or (float("nan"),) * 3
    tag = lambda st: f"<small>{st['pos']}.º · {st['pts']} pts</small>" if st else ""
    p3 = ""
    if p[0] == p[0]:
        v = R.pct3(p)
        k = max(range(3), key=lambda i: v[i])
        cols = (ch, "#8ea3b8", ca)
        p3 = ("<div class='hs-p3'><div class='hs-p3-b'>" + "".join(f"<i style='width:{v[i]}%;background:{cols[i]};--i:{i}'></i>" for i in range(3))
              + "</div><div class='hs-p3-l'>" + "".join(f"<span{' class=fav' if i == k else ''}><b>{v[i]}%</b>{e(lab)}</span>"
                                                    for i, lab in enumerate((N.corto(home), "Empate", N.corto(away)))) + "</div></div>")
    fn = fotos.variante(home, 1)[0] if fotos.load().get(home) else ""
    est = f"--ft:url(fotos/{fn});{fotos.estilo(fn, 0.55, 0.55)}" if fn else ""
    S.append((md + cuando, _tit_portada(home, away, sh, sa, p), _sub_portada(sh, sa) + f"<div class='hs-cv'><div>{lk_t(home, 88)}<b>{e(N.corto(home))}</b>{tag(sh)}</div><em>vs</em>"
                             f"<div>{lk_t(away, 88)}<b>{e(N.corto(away))}</b>{tag(sa)}</div></div>{p3}", "hs-cov" + (" ft" if fn else ""), est))
    # 2 · cómo llegan: los cinco últimos con la línea de puntos
    fh, fa = _forma(home, r.date, m), _forma(away, r.date, m)
    if fh or fa:
        S.append(("Cómo llegan", _tit_forma(home, away, fh, fa),
                  (_forma_html(home, fh, sh, ch) if fh else "") + (_forma_html(away, fa, sa, ca) if fa else "")
                  + "<p class='fe-st-n'>La línea suma los puntos partido a partido; la raya de arriba es el máximo.</p>", "", ""))
    # 3 · quién marca
    gol = sorted([(g_, n_, pid, t) for t in (home, away) for n_, pid, g_ in _goleadores(t, season, 3)], key=lambda z: -z[0])[:6]
    if gol:
        mx = max(z[0] for z in gol)
        rows = "".join(f"<div class='hs-sc' style='--i:{i}'><span class='hs-sc-n'>{crests.img(t, 22)}<a class='fe-st-a' href='#j/{e(pid)}'>{e(n_)}</a></span>"
                       f"<span class='hs-sc-b'><i style='width:{100 * g_ / mx:.0f}%;background:{ch if t == home else ca}'></i></span><em>{g_}</em></div>"
                       for i, (g_, n_, pid, t) in enumerate(gol))
        g0 = gol[0]
        S.append(("Sus goleadores", f"{g0[1]}|{g0[0]} {'gol' if g0[0] == 1 else 'goles'}" if len(gol) < 2 or gol[1][0] < g0[0] else "Quién|marca", rows + "<p class='fe-st-n'>Goles de liga esta temporada.</p>", "", ""))
    # 4 · cara a cara
    hh = _h2h(home, away, m, r.match_id)
    if len(hh):
        wh = sum(1 for z in hh.itertuples() if (z.fthg > z.ftag and z.home == home) or (z.ftag > z.fthg and z.away == home))
        wa = sum(1 for z in hh.itertuples() if (z.fthg > z.ftag and z.home == away) or (z.ftag > z.fthg and z.away == away))
        dr = len(hh) - wh - wa
        rows = ""
        for i, z in enumerate(hh.itertuples()):
            d = pd.Timestamp(z.date)
            win = z.home if z.fthg > z.ftag else (z.away if z.ftag > z.fthg else "")
            c = ch if win == home else (ca if win == away else "#6b7c8f")
            rows += (f"<div class='hs-hh{' ult' if i == len(hh) - 1 else ''}' style='--i:{i};border-color:{c}'><small>{d.day}/{d.month}/{d.year % 100:02d}</small>"
                     f"<span>{crests.img(z.home, 20)}<b>{int(z.fthg)}-{int(z.ftag)}</b>{crests.img(z.away, 20)}</span><em>{e(N.corto(z.home))} – {e(N.corto(z.away))}</em></div>")
        n_ = len(hh)
        S.append(("Cara a cara" + ("" if n_ == 1 else f" · los últimos {_NUM.get(n_, str(n_)).lower()}"),
                  f"Ventaja|{N.del_(home)}" if wh > wa else (f"Ventaja|{N.del_(away)}" if wa > wh else "Cara a cara|igualado"),
                  f"<div class='hs-hs'><div><b>{wh}</b>{e(N.corto(home))}</div><div><b>{dr}</b>{'Empate' if dr == 1 else 'Empates'}</div>"
                  f"<div><b>{wa}</b>{e(N.corto(away))}</div></div><div class='hs-hhs'>{rows}</div>"
                  f"<p class='fe-st-n'>Partidos de liga entre los dos; el último, resaltado.</p>", "", ""))
    # 5 · lo que esperamos: barras enfrentadas y el reloj de los goles
    lh, la, E = x.get("lh"), x.get("la"), x.get("E") or {}
    if lh is not None and lh == lh and la == la:
        filas = [("Goles", lh, la, 1)]
        for lab, a, b, d in (("Tiros", "hs", "as", 0), ("Córners", "hc", "ac", 0), ("Tarjetas", "hcards", "acards", 1)):
            if a in E and b in E and E[a] == E[a] and E[b] == E[b]:
                filas.append((lab, float(E[a]), float(E[b]), d))
        mir = ""
        for i, (lab, a, b, d) in enumerate(filas):
            mx = max(a, b) or 1
            mir += (f"<div class='hs-mr' style='--i:{i}'><em>{_cifra(a, d)}</em><span class='hs-mr-b l'><i style='width:{100 * a / mx:.0f}%;background:{ch}'></i></span>"
                    f"<small>{lab}</small><span class='hs-mr-b r'><i style='width:{100 * b / mx:.0f}%;background:{ca}'></i></span><em>{_cifra(b, d)}</em></div>")
        tot, hi, lo = lh + la, max(lh, la), max(min(lh, la), .05)
        fav = home if lh >= la else away
        tit = ("Un partido de un solo color" if hi / lo >= 2.5 else "Partido de goles" if tot >= 3.0 else "Un partido cerrado" if tot <= 2.2
               else "Muy igualado" if hi / lo < 1.25 else f"Con ventaja {N.del_(fav)}")
        o25 = x.get("o25")
        gauge = ""
        if o25 is not None and o25 == o25:
            gauge = (f"<div class='hs-ga'><svg viewBox='0 0 200 110' aria-hidden='true'><path d='M20 100 A80 80 0 0 1 180 100' class='g0' pathLength='100'/>"
                     f"<path d='M20 100 A80 80 0 0 1 180 100' class='g1' pathLength='100' style='--v:{100 * o25:.0f}'/></svg>"
                     f"<div><b>{round(100 * o25)}%</b><small>de que haya más de 2,5 goles</small></div></div>")
        S.append(("Lo que esperamos", "|".join(tit.rsplit(" ", 1)), f"<div class='hs-mr-h'>{crests.img(home, 30)}<span></span>{crests.img(away, 30)}</div>{mir}{gauge}"
                  "<p class='fe-st-n'>Lo previsto para cada equipo en este partido.</p>", "", ""))
    # 6 · bajas
    bj = x.get("bj") or []
    if bj:
        blq = ""
        for t in (home, away):
            L, vistos = [], set()
            for b in bj:
                if b.get("equipo") == t and b.get("jugador") not in vistos:
                    vistos.add(b.get("jugador"))
                    L.append(b)
            L.sort(key=lambda b: {"clave": 0, "titular": 1}.get(b.get("importancia"), 2))   # si no caben todas, primero las que más pesan
            rows = ""
            for i, b in enumerate(L[:6]):
                txt = R.baja_texto(b)
                cl, ic = _icono_baja(txt)
                rows += f"<div class='hs-bj-p' style='--i:{i}'><span class='hs-ic {cl}'>{ic}</span><div><b>{plk(R.jl(b['jugador'], t))}</b><small>{e(txt)}</small></div></div>"
            if len(L) > 6:
                rows += f"<p class='fe-st-n'>Y {len(L) - 6} más.</p>"
            blq += (f"<div class='hs-bj'><div class='hs-bj-h'>{crests.img(t, 26)}<b>{e(N.corto(t))}</b><em>{len(L)}</em></div>"
                    + (rows or "<div class='hs-bj-0'>Sin bajas confirmadas</div>") + "</div>")
        S.append(("Las bajas", "Quién no|está", blq, "", ""))
    # 7 · el contexto
    c = _contexto(r)
    cx = ""
    if "descanso" in c:
        a_, b_ = c["descanso"]
        mx = max(a_, b_, 7)
        cx += (f"<div class='hs-cx'>{IC['cama']}<div class='hs-cx-d'><small>Días de descanso</small>"
               f"<div class='hs-cx-b'>{crests.img(home, 20)}<span><i style='width:{100 * a_ / mx:.0f}%;background:{ch}'></i></span><b>{a_}</b></div>"
               f"<div class='hs-cx-b'>{crests.img(away, 20)}<span><i style='width:{100 * b_ / mx:.0f}%;background:{ca}'></i></span><b>{b_}</b></div></div></div>")
    if "viaje" in c:
        cx += (f"<div class='hs-cx'>{IC['ruta']}<div class='hs-cx-d'><small>Viaje {e(N.del_(away))}</small>"
               f"<div class='hs-rt'>{crests.img(away, 26)}<svg viewBox='0 0 160 40' preserveAspectRatio='none' aria-hidden='true'><path d='M4 32 Q 80 -6 156 32' pathLength='1'/></svg>"
               f"{crests.img(home, 26)}</div><b class='big'>{_mil(c['viaje'])} km</b></div></div>")
    if "clima" in c:
        t_, ll, w = c["clima"]
        cx += (f"<div class='hs-cx'>{_ic_clima(r)}<div class='hs-cx-d'><small>El tiempo</small><b>{e(t_)}, {e(ll)}"
               + (f", viento de {w:.0f} km/h" if w is not None else "") + "</b></div></div>")
    cx += (f"<div class='hs-cx'>{IC['pito']}<div class='hs-cx-d'><small>Árbitro</small><b>{_arb_a(c['arbitro']) if c['arbitro'] else 'Por designar'}</b></div></div>")
    S.append(("El contexto", "Antes de|empezar", f"<div class='hs-cxs'>{cx}</div>", "", ""))
    # 8 · la apuesta
    recs, seg = x.get("recs") or [], x.get("seg") or []
    sid = x.get("sid", "")
    if recs or seg:
        tk = f"<div class='hs-tk'><div class='hs-tk-h'>{crests.img(home, 30)}<b>{e(N.corto(home))} – {e(N.corto(away))}</b>{crests.img(away, 30)}</div>"
        rec = next((z for z in recs if z["tipo"] == "La recomendada"), None)
        mas = next((z for z in recs if z["tipo"] == "Con más cuota"), None)
        sel = lambda z: [R._sel_text(l["market"], l["outcome"], home, away) for l in z["legs"]]
        if rec:
            L = sel(rec)
            tk += (f"<div class='hs-tk-t'>La recomendada</div><div class='hs-tk-m'>{e(L[0])}</div>"
                   + "".join(f"<div class='hs-tk-plus'>+ {e(s)}</div>" for s in L[1:])
                   + f"<div class='hs-tk-q'><span>Cuota{'' if rec.get('real') else ' estimada'}</span><b>{R._c(rec['odds'])}</b></div>")
        if mas:
            tk += (f"<div class='hs-tk-a'><span>Con más cuota</span><b>{' + '.join(e(s) for s in sel(mas))}</b><i>{R._c(mas['odds'])}</i></div>")
        if seg:
            tk += "<div class='hs-tk-s'><span>Lo más seguro</span>" + "".join(f"<i>{e(s)}</i>" for s in seg[:2]) + "</div>"
        tk += "</div>"
        go = f"<button type='button' class='hs-go' data-sid='{e(sid)}' data-ft='apuestas'>Ver las apuestas →</button>" if sid else ""
        S.append(("Nuestra apuesta", "La|recomendada" if rec else "Lo más|seguro",
                  tk + go + "<p class='hs-leg'>+18 · Juega con responsabilidad · juegoseguro.es</p>", "", ""))
    uid = f"fe-st{_uid()}"
    # 18/12/2026, «Estadio XL» (elegido entre Estadio XL y Cartel XL: «previa con estadio xl mola»): la foto del estadio
    # del local de fondo en todas las pantallas, cada una con otra foto u otro encuadre, el titular grande con su final
    # en ámbar y la marca abajo, como irán en Instagram.
    fs = [f for f in dict.fromkeys(fotos.variante(home, n)[0] for n in (1, 2, 3)) if f] if fotos.load().get(home) else []
    def fondo(i):
        if not fs:
            return ""
        f = fs[i % len(fs)]
        sz, ps = fotos.pos(f, (0.55, 0.42, 0.34)[(i // len(fs)) % 3])
        return f"--ft:url(fotos/{f});--bsm:{sz};--bpm:{ps};"
    def tit(b):
        if not b:
            return ""
        a_, _, c_ = b.partition("|")
        return f"<h3>{e(a_)}" + (f" <em>{e(c_)}</em>" if c_ else "") + "</h3>"
    mk = f"<div class='hs-mk'>{tema.marca_svg('hs-mk-i')}<b>AL SEGUNDO <em>PALO</em></b></div>"
    cards = "".join(f"<div class='fe-st-s xl{' ft' if fs else ''} {cl}' style=\"{fondo(i)}\" aria-hidden='true'><h5>{e(a)}</h5>{tit(b)}{h}{mk}</div>"
                    for i, (a, b, h, cl, st) in enumerate(S))
    return (f"<button type='button' class='fe-st-btn' data-fe-st='{uid}' aria-haspopup='dialog'>"
            "<svg viewBox='0 0 24 24' aria-hidden='true'><rect x='5' y='2.5' width='14' height='19' rx='2.5'/><path d='M10 9.2v5.6l4.6-2.8z'/></svg>"
            f"Ver la previa en historias</button>"
            f"<div class='fe-st-ov' id='{uid}' hidden role='dialog' aria-modal='true' aria-label='La previa en historias: {e(home)} – {e(away)}'>"
            f"<div class='fe-st-ph'><div class='fe-st-bar'>{'<i><u></u></i>' * len(S)}</div>"
            f"<button type='button' class='fe-st-x' aria-label='Cerrar las historias'>×</button>{cards}"
            "<div class='fe-st-tap'><button type='button' aria-label='Anterior'></button><button type='button' aria-label='Siguiente'></button></div>"
            "</div>"
            # 10/12/2026: «en las historias de la previa también tiene que haber flechitas» (fuera de la tarjeta en el
            # ordenador, abajo en el móvil)
            "<button type='button' class='fe-st-fl' data-d='-1' aria-label='Historia anterior'><svg viewBox='0 0 24 24' aria-hidden='true'><path d='M15 5l-7 7 7 7'/></svg></button>"
            "<button type='button' class='fe-st-fl' data-d='1' aria-label='Historia siguiente'><svg viewBox='0 0 24 24' aria-hidden='true'><path d='M9 5l7 7-7 7'/></svg></button></div>")


def historias_partes(r, hour: str = "", x: dict | None = None) -> tuple[str, str]:
    """El botón de las historias y la capa que abre, por separado: el botón va sobre el borde de la cabecera y la capa,
    fuera de ella."""
    try:
        h = historias_html(r, hour, x)
    except Exception as ex:
        print(f"[aviso] historias ({r.home}-{r.away}): {ex}")
        return "", ""
    i = h.find("<div class='fe-st-ov'")
    return (h[:i], h[i:]) if i > 0 else ("", "")


def hist_css() -> str:
    """El CSS de las historias (la capa, las barras, las flechas), suelto: lo usa también la Portada."""
    i, j = CSS.find("/* 46 · la previa en historias */"), CSS.find("/* 32 · cómo marca")
    return CSS[i:j] if 0 <= i < j else ""


def hist_js() -> str:
    """El JS que abre las historias con su botón, suelto para la Portada."""
    i = JS.find("  // ---------- 46 · la previa en historias")
    k = JS.find("closest('.fe-st-btn'); if (b) historias(b); });", i)
    if i < 0 or k < 0:
        return ""
    k += len("closest('.fe-st-btn'); if (b) historias(b); });")
    return ("<script>(function () {\n  const RM = matchMedia('(prefers-reduced-motion: reduce)').matches;\n"
            + JS[i:k] + "\n})();</script>")


def previa_extra_html(r, hour: str = "") -> str:
    """Lo que va debajo de la cabecera de un partido por jugar: la tira del contexto y el botón de las historias."""
    out = ""
    for fn, args in ((tira_html, (r,)), (historias_html, (r, hour))):
        try:
            out += fn(*args)
        except Exception as ex:
            print(f"[aviso] {fn.__name__} ({r.home}-{r.away}): {ex}")
    return f"<div class='fe-pre'>{out}</div>" if out else ""


# ---------------------------------------------------------------------------- ficha de jugador: datos para el navegador
def jugadores_extra(out: dict, db_path, season: str) -> None:
    """Añade a cada jugador del JSON de las fichas (`out`, por id) la clave «fx»: sus cifras de la temporada para el
    comparador (c: partidos, minutos, goles, asistencias, tiros, a puerta; k: paradas, encajados y porterías a cero si
    es portero), cómo marcó cada gol (g) y dónde fue cada tiro (t), estos dos solo si la narración trae el detalle."""
    m = _q("SELECT match_id, date FROM matches WHERE season=? AND played=1", (season,), db_path)
    ps = _q("SELECT * FROM player_stats WHERE match_id LIKE ?", (f"{season}%",), db_path)
    ps = ps[ps.match_id.isin(set(m.match_id))].copy()
    if ps.empty:
        return
    ps["pid"] = ps.player_id.astype(str)
    ps["_f"] = ps.match_id.map(dict(zip(m.match_id, m.date.astype(str))))
    for c in ("minutes", "totalGoals", "goalAssists", "totalShots", "shotsOnTarget", "saves", "goalsConceded"):
        ps[c] = pd.to_numeric(ps[c], errors="coerce").fillna(0) if c in ps else 0
    ps = ps[ps.minutes > 0]
    ps["cs"] = ((ps.goalsConceded == 0) & (ps.minutes >= 85)).astype(int)
    a = ps.groupby("pid").agg(pj=("match_id", "nunique"), mi=("minutes", "sum"), g=("totalGoals", "sum"), a=("goalAssists", "sum"),
                              s=("totalShots", "sum"), sp=("shotsOnTarget", "sum"), sv=("saves", "sum"), gc=("goalsConceded", "sum"),
                              cs=("cs", "sum"))
    for pid, x in a.iterrows():
        if pid not in out:
            continue
        fx = {"c": [int(x.pj), int(x.mi), int(x.g), int(x.a), int(x.s), int(x.sp)]}
        if out[pid].get("p") == "Portero":
            fx["k"] = [int(x.sv), int(x.gc), int(x.cs)]
        out[pid]["fx"] = fx
    sh = _q("SELECT match_id, team, rival, jugador, asistente, minuto, x, y, cuerpo, zona, situacion, resultado FROM pbp_shots WHERE season=?",
            (season,), db_path)
    if not _con_posicion(sh):
        return
    ids = {(t, n): p for t, n, p in zip(ps.team, ps.player, ps.pid)}
    uno = ps.groupby("player").pid.nunique()
    ids.update({("", n): ps[ps.player == n].pid.iloc[0] for n in uno[uno == 1].index})
    cod = {"gol": "g", "puerta": "p", "fuera": "f", "palo": "f", "bloqueado": "b"}
    # 20/12/2026: quien cambió de equipo en la temporada junta los tiros de todos sus equipos (antes pisaba con el último)
    por_pid: dict = {}
    for (t, n), g in sh.groupby(["team", "jugador"]):
        pid = ids.get((t, n)) or ids.get(("", n))
        if not pid or pid not in out or "fx" not in out[pid]:
            continue
        por_pid.setdefault(pid, []).append((t, n, g))
    for pid, trozos in por_pid.items():
        pp = ps[ps.pid == pid].sort_values(["_f", "match_id"])
        actual = pp.team.iloc[-1] if len(pp) else trozos[-1][0]
        trozos.sort(key=lambda z: z[0] == actual)   # el equipo actual, el último: da el rótulo del mapa
        tiros, goles = [], []
        for t, n, g in trozos:
            p = g[g.x.notna()]
            tiros += [[round(float(r.x), 1), round(100 - float(r.y), 1), cod.get(r.resultado, "f")]   # y alta = izquierda de quien ataca: al revés en pantalla
                      + ([_dato_gol(r)] if r.resultado == "gol" else []) for r in p.itertuples()]
            gl = g[g.resultado == "gol"]
            goles += [(int(r.minuto), r, [int(r.minuto) + 1 if r.minuto < 90 else 90, r.rival, r.cuerpo, r.situacion, r.zona,
                                          r.asistente if isinstance(r.asistente, str) and r.asistente else "",
                                          (ids.get((t, r.asistente)) or "") if isinstance(r.asistente, str) else ""]) for r in gl.itertuples()]
        if tiros:
            out[pid]["fx"]["t"] = tiros
            out[pid]["fx"]["m"] = [trozos[-1][0], trozos[-1][1]]   # equipo (el actual) y nombre como en tiros/<temporada>.json: el mapa C con su comparador (17/12/2026)
        if goles:
            out[pid]["fx"]["g"] = [x[2] for x in sorted(goles, key=lambda x: x[0])]


# ---------------------------------------------------------------------------- estilos
CSS = """
/* ===== fichas_extra.py: bocetos aprobados el 10/12/2026 ===== */
.fe-k { display: flex; flex-wrap: wrap; gap: 6px 16px; align-items: center; margin-top: 8px; font: 500 12.5px var(--display); color: var(--muted); }
.fe-k i { display: inline-block; width: 12px; height: 12px; margin-right: 5px; vertical-align: -1px; }
.fe-btn { font: 700 13px var(--display); letter-spacing: .06em; text-transform: uppercase; border: 0; background: #12263a; color: #fff; padding: 8px 14px;
  cursor: pointer; transition: transform .15s, box-shadow .15s; }
.fe-btn:hover { transform: translateY(-1px); box-shadow: 0 6px 14px -8px rgba(18,38,58,.7); }
/* 12 · cuándo marca y cuándo encaja */
.fe-cm { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 8px; align-items: end; padding-top: 20px; }
.fe-cm-c { display: grid; gap: 4px; justify-items: center; min-width: 0; }
.fe-cm-b { width: 100%; display: grid; grid-template-rows: 110px 110px; }
.fe-cm-b .f { align-self: end; background: #12263a; margin: 0 18%; position: relative; }
.fe-cm-b .cw { position: relative; border-top: 1px solid #b8c3ce; }
.fe-cm-b .c { background: #b3362b; margin: 0 18%; position: relative; }
.fe-cm-b b { position: absolute; left: 50%; transform: translateX(-50%); font: 700 13px var(--display); background: #fff; padding: 0 3px; }   /* la cifra va fuera de la barra, sobre el blanco del bloque */
.fe-cm-b .f b { top: -18px; color: #12263a; } .fe-cm-b .c b { bottom: -18px; color: #b3362b; }
.fe-cm-c small { font: 700 11px var(--display); color: var(--muted); letter-spacing: .04em; margin-top: 20px; white-space: nowrap; }
@media (max-width: 520px) { .fe-cm { gap: 4px; } .fe-cm-b { grid-template-rows: 90px 90px; } .fe-cm-c small { font-size: 10px; letter-spacing: 0; } }
/* 13 · mapa de tiros */
.fe-mt svg { width: 100%; height: auto; display: block; background: #2f7d45; }
.fe-mt .lin { fill: none; stroke: rgba(255,255,255,.6); stroke-width: .35; }
.fe-mt-s { display: flex; gap: 18px; margin-bottom: 10px; flex-wrap: wrap; }
.fe-mt-s span { font-size: 12.5px; color: var(--muted); } .fe-mt-s b { display: block; font: 400 26px/1 var(--titular, var(--display)); color: #12263a; }
.fe-mt-k { display: flex; flex-wrap: wrap; gap: 6px 14px; margin-top: 8px; font: 500 12.5px var(--display); color: var(--muted); }
.fe-mt-k i { display: inline-block; width: 11px; height: 11px; border-radius: 50%; margin-right: 5px; vertical-align: -1px; }
@media (min-width: 760px) {   /* en ancho, el campo a la izquierda y las cifras, la leyenda y la nota a su lado */
  .fe-mt { display: grid; grid-template-columns: minmax(0, 620px) minmax(170px, 1fr); grid-template-rows: auto auto 1fr; column-gap: 28px; }
  .fe-mt > svg { grid-column: 1; grid-row: 1 / span 3; }
  .fe-mt > .fe-mt-s { grid-column: 2; grid-row: 1; flex-direction: column; gap: 14px; margin: 0 0 18px; }
  .fe-mt > .fe-mt-s b { font-size: 34px; }
  .fe-mt > .fe-mt-k { grid-column: 2; grid-row: 2; flex-direction: column; margin: 0; }
  .fe-mt > .note { grid-column: 2; grid-row: 3; align-self: end; margin-bottom: 0; }
}
.fe-mt circle[class^='d-'] { stroke: rgba(0,0,0,.35); stroke-width: .25; transform-box: fill-box; transform-origin: center; }
.fe-mt circle.d-g { fill: #f0b23e; stroke: #7a4f00; } .fe-mt circle.d-p { fill: #fff; } .fe-mt circle.d-f { fill: #7fa08a; } .fe-mt circle.d-b { fill: #3d5a48; }
.fe-mt circle.d-g[data-g] { cursor: pointer; transition: transform .15s, stroke-width .15s; }
.fe-mt circle.d-g.on { stroke: #fff; stroke-width: .7; transform: scale(1.35); }
.fe-tip { position: fixed; z-index: 90; left: 0; top: 0; max-width: min(260px, calc(100vw - 16px)); padding: 9px 12px 10px; background: #12263a; color: #dbe3ea;
  box-shadow: inset 3px 0 0 #f0b23e, 0 14px 28px -12px rgba(0,0,0,.6); pointer-events: auto; font: 500 13px/1.35 var(--display); }
.fe-tip small { display: block; font: 700 10.5px var(--display); letter-spacing: .1em; text-transform: uppercase; color: #f0b23e; }
.fe-tip b { display: block; margin: 2px 0 3px; font: 400 19px/1.1 var(--titular, var(--display)); letter-spacing: .01em; text-transform: uppercase; color: #fff; }
.fe-tip span { display: block; }
.fe-tip a.fe-go { display: inline-block; position: relative; margin-top: 7px; padding: 3px 0 2px; font: 700 11px var(--display); letter-spacing: .1em; text-transform: uppercase; color: #fff; text-decoration: none; box-shadow: inset 0 -2px #f0b23e; }
.fe-tip a.fe-go i { font-style: normal; color: #f0b23e; } .fe-tip a.fe-go::after { content: ""; position: absolute; inset: -10px -8px; }
.fe-tip a.fe-go:hover, .fe-tip a.fe-go:focus-visible { background: rgba(255,255,255,.14); }
@media (prefers-reduced-motion: no-preference) { .fe-tip:not([hidden]) { animation: fe-tip .16s ease-out backwards; } }
@keyframes fe-tip { from { opacity: 0; transform: translateY(4px); } }
@media (prefers-reduced-motion: reduce) { .fe-mt circle.d-g[data-g] { transition: none; } }
/* 42 · de dónde son */
.fe-fg-h { display: flex; align-items: center; gap: 12px; } .fe-fg-h > div { display: grid; gap: 2px; }
.fe-fg-h b { font: 400 34px/1 var(--titular, var(--display)); color: #12263a; } .fe-fg-h span { font: 500 13.5px var(--display); color: var(--fg); }
.fe-fg { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 230px), 1fr)); gap: 10px; margin-top: 14px; }
.fe-pa { display: grid; align-content: start; gap: 10px; background: var(--surface-2, #f1f4f8); padding: 12px; min-width: 0; }
.fe-pa.gr { grid-column: 1 / -1; }
.fe-pa-h { display: grid; grid-template-columns: auto minmax(0, 1fr) auto; column-gap: 10px; align-items: center; }
.fe-pa-h .flag { grid-row: 1 / span 2; font-size: 32px; line-height: 1; display: block; width: auto; } .fe-pa-h .flag .bdr { --h: 26px; }
.fe-pa-h .fe-nofl { display: block; width: 36px; height: 26px; background: #dfe5ec; }
.fe-pa-h b { grid-column: 2; font: 400 19px/1.05 var(--titular, var(--display)); letter-spacing: .01em; text-transform: uppercase; color: #12263a; overflow-wrap: anywhere; }
.fe-pa-h small { grid-column: 2; font: 500 12px var(--display); color: #4f5b67; }
.fe-pa-h em { grid-column: 3; grid-row: 1 / span 2; font: 400 21px/1 var(--titular, var(--display)); font-style: normal; color: #12263a; background: #fdecc8;
  padding: 6px 8px 5px; box-shadow: inset 0 -2px 0 #e0a030; white-space: nowrap; }
.fe-pa-j { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 130px), 1fr)); gap: 6px; }
.fe-pj { display: grid; grid-template-rows: 1fr auto auto; gap: 4px; padding: 8px 10px 0; background: #fff; color: var(--fg); text-decoration: none; min-width: 0;
  overflow: hidden; transition: transform .2s, box-shadow .2s, background .2s; }
.fe-pj:hover { transform: translateY(-2px); background: #fbfcfd; box-shadow: 0 10px 18px -12px rgba(18,38,58,.6); }
.fe-pj-n { font: 700 13.5px/1.2 var(--display); color: #12263a; overflow-wrap: anywhere; }
.fe-pj-d { display: flex; align-items: center; gap: 6px; font: 500 12px var(--display); color: #4f5b67; }
.fe-pj-d i { font: 700 10px/1 var(--display); font-style: normal; letter-spacing: .06em; color: #fff; background: #12263a; padding: 3px 5px 2px; }
.fe-pj-b { display: block; height: 3px; margin: 3px -10px 0; background: #e3e8ee; }
.fe-pj-b u { display: block; height: 100%; background: #12263a; text-decoration: none; transform-origin: left; }
@media (prefers-reduced-motion: no-preference) {   /* las barras crecen cuando la tarjeta del país entra en pantalla */
  .fe-pa.fe-w .fe-pj-b u { transform: scaleX(0); transition: transform .7s cubic-bezier(.2,.8,.2,1); }
  .fe-pa.fe-w.fe-on .fe-pj-b u { transform: none; }
}
@media (prefers-reduced-motion: reduce) { .fe-pj { transition: none; } }
@media (max-width: 560px) {   /* en el móvil, los países pequeños van de dos en dos con la cabecera en dos pisos */
  .fe-fg { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
  .fe-pa { padding: 10px; }
  .fe-pa:not(.gr) .fe-pa-h { grid-template-columns: auto minmax(0, 1fr); row-gap: 3px; }
  .fe-pa:not(.gr) .fe-pa-h .flag { grid-row: 1; grid-column: 1; font-size: 28px; } .fe-pa:not(.gr) .fe-pa-h .flag .bdr { --h: 22px; }
  .fe-pa:not(.gr) .fe-pa-h em { grid-row: 1; grid-column: 2; justify-self: end; font-size: 18px; padding: 5px 7px 4px; }
  .fe-pa:not(.gr) .fe-pa-h b { grid-column: 1 / -1; font-size: 17px; }
  .fe-pa:not(.gr) .fe-pa-h small { grid-column: 1 / -1; }
  .fe-pa:not(.gr) .fe-pa-j { grid-template-columns: minmax(0, 1fr); }
}
.fe-fg + .note a.pl { color: inherit; text-decoration: none; }
/* 49 · la línea del partido (14/12/2026) */
.lp { --lh: 25px; --sb: 20px; padding: 2px 0 0; }
.lp-k { display: flex; flex-wrap: wrap; gap: 6px 16px; font: 600 12px var(--display); color: var(--muted); margin-bottom: 10px; }
.lp-k span { display: inline-flex; align-items: center; gap: 6px; } .lp-k i { width: 14px; height: 4px; border-radius: 2px; }
.lp-k i.rj { width: 8px; height: 11px; border-radius: 1.5px; background: #d1293d; } .lp-k svg { width: 14px; height: 14px; }
.lp-ks svg { color: #5b6b7b; }
.lp-f { position: relative; height: calc(var(--sb) + var(--lh) * var(--nd, 1)); margin: 0 14px; }
.lp-ej { position: relative; height: 24px; margin: 0 14px; }
.lp-1, .lp-2 { position: absolute; top: 4px; height: 6px; border-radius: 3px; background: #cfd8e1; }
.lp-1 { left: 0; width: 48.6%; } .lp-2 { left: 51.4%; right: 0; }
.lp-t { position: absolute; left: calc(var(--x) * 1%); top: 12px; transform: translateX(-50%); font: 700 10.5px var(--display); color: var(--muted); letter-spacing: .04em; }
.lp-t:nth-of-type(3) { transform: none; } .lp-t:last-of-type { transform: translateX(-100%); }   /* 1 y 2 son las dos rayas */
.lp-e { position: absolute; left: calc(var(--x) * 1%); display: flex; align-items: center; gap: 5px; transform: translateX(-9px); white-space: nowrap; }
.lp-h .lp-e { bottom: calc(var(--sb) + var(--lh) * var(--k, 0)); } .lp-a .lp-e { top: calc(var(--sb) + var(--lh) * var(--k, 0)); }
.lp-h .lp-s { bottom: 1px; } .lp-a .lp-s { top: 1px; }
.lp-e.iz { flex-direction: row-reverse; transform: translateX(calc(-100% + 9px)); }
.lp-e { z-index: calc(10 - var(--k, 0)); }   /* las rayas largas (nombres más arriba) pasan por debajo de los nombres de abajo */
.lp-h .lp-g::before, .lp-h .lp-r::before, .lp-a .lp-g::before, .lp-a .lp-r::before { content: ""; position: absolute; left: 8px; width: 2px;
  height: calc(var(--sb) + var(--lh) * var(--k, 0) - 2px); background: var(--c, #12263a); opacity: .55; }
.lp-e.iz::before { left: auto; right: 8px; }
.lp-h .lp-e::before { top: 100%; } .lp-a .lp-e::before { bottom: 100%; }
.lp-h { --c: var(--ch, #2563b8); } .lp-a { --c: var(--ca, #7c3aed); }
.lp-e > svg { width: 18px; height: 18px; flex: none; filter: drop-shadow(0 2px 3px rgba(18,38,58,.25)); }
.lp-n { position: relative; z-index: 2; font: 500 13px/1.2 var(--body); color: var(--ink, #12263a); background: rgba(255,255,255,.94); padding: 1px 3px; border-radius: 3px; }
.lp-n b { font: 700 12px var(--display); color: #8a5a00; margin-right: 2px; }
.lp-r i { display: block; width: 10px; height: 14px; border-radius: 2px; background: #d1293d; box-shadow: 0 2px 4px rgba(18,38,58,.3); margin: 0 4px; flex: none; }
.lp-s { color: var(--c); transform: translateX(-8px); } .lp-s > svg { width: 16px; height: 16px; filter: none; }
.lp-p { cursor: pointer; border-radius: 4px; padding: 1px; }
.lp-h .lp-p { bottom: 1px; top: auto; } .lp-a .lp-p { top: 1px; bottom: auto; }
.lp-p:hover, .lp-p:focus-visible { background: rgba(240,178,62,.25); outline: none; }
.lp-p sup { font: 700 9px var(--display); color: var(--navy, #12263a); margin-left: -2px; align-self: flex-start; }
.lp-ya { transform: translateX(-6px); } .lp-am, .lp-k i.am { display: block; width: 9px; height: 13px; border-radius: 2px; background: #f5c518; box-shadow: 0 1px 3px rgba(18,38,58,.3); margin: 0 3px; }
.lp-k i.am { width: 8px; height: 11px; box-shadow: none; margin: 0; }
.lp-o { color: #5b6b7b; transform: translateX(-8px); } .lp-o > svg, .lp-ko svg { width: 16px; height: 16px; filter: none; color: #5b6b7b; }
.lp-kt { font-weight: 500; font-style: italic; }
.lp-m { font: 700 11px var(--display); font-style: normal; background: var(--navy, #12263a); color: #fff; border-radius: 3px; padding: 1px 4px; margin-left: 5px; letter-spacing: .03em; }
.lp-t b { font: 700 10.5px var(--display); background: var(--navy, #12263a); color: #fff; border-radius: 3px; padding: 0 4px; margin-left: 2px; }
.lp { position: relative; }
.lp-bb { position: absolute; z-index: 30; max-width: 260px; background: var(--navy, #12263a); color: #fff; font: 500 12.5px/1.35 var(--body); padding: 7px 10px; border-radius: 6px;
  white-space: pre-line; box-shadow: 0 6px 18px rgba(18,38,58,.3); border-bottom: 2px solid #f0b23e; pointer-events: none; text-align: left; }
@media (max-width: 560px) {
  .lp { --lh: 23px; } .lp-f, .lp-ej { margin: 0 4px; } .lp-n { font-size: 12px; }
  .lp-f { height: calc(var(--sb) + var(--lh) * var(--nm, 1)); }
  .lp-h .lp-e { bottom: calc(var(--sb) + var(--lh) * var(--q, 0)); } .lp-a .lp-e { top: calc(var(--sb) + var(--lh) * var(--q, 0)); }
  .lp-h .lp-s { bottom: 1px; } .lp-a .lp-s { top: 1px; }
  .lp-h .lp-g::before, .lp-h .lp-r::before, .lp-a .lp-g::before, .lp-a .lp-r::before { height: calc(var(--sb) + var(--lh) * var(--q, 0) - 2px); }
  .lp-t:nth-of-type(4), .lp-t:nth-of-type(8) { display: none; }   /* 15' y 75' (14/12: antes se escondía el descanso) */
  .lp { --sb: 22px; } .lp-p > svg { width: 14px; height: 14px; } .lp-am { width: 8px; height: 11px; }
  .lp-e { z-index: calc(10 - var(--q, 0)); }
  .lp-e.izm { flex-direction: row-reverse; transform: translateX(calc(-100% + 9px)); } .lp-e.izm::before { left: auto; right: 8px; }
}
@media (prefers-reduced-motion: no-preference) {
  .lp-e { animation: lpIn .45s cubic-bezier(.2,.8,.2,1) backwards; animation-delay: calc(var(--x) * 9ms); }
  @keyframes lpIn { from { opacity: 0; translate: 0 6px; } }
}
/* 17 · el ritmo del partido */
.fe-rt-sc { display: grid; grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr); align-items: center; gap: 12px; background: #12263a; color: #fff; padding: 12px 14px; margin-bottom: 12px; }
.fe-rt-sc a { display: flex; align-items: center; gap: 8px; min-width: 0; color: #fff; text-decoration: none; }
.fe-rt-sc a:last-child { justify-content: flex-end; }
.fe-rt-sc a .cr { transition: transform .2s; } .fe-rt-sc a:hover .cr { transform: scale(1.12); }
.fe-rt-sc b { font: 400 18px/1.25 var(--titular, var(--display)); text-transform: uppercase; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.fe-rt-sc .mk { display: grid; justify-items: center; }
.fe-rt-sc .mk strong { font: 400 38px/1 var(--titular, var(--display)); letter-spacing: .04em; color: #fff; }
.fe-rt-sc .mk strong i { font-style: normal; color: #f0b23e; padding: 0 6px; }
.fe-rt-sc .mk small { font: 700 12px var(--display); color: #f0b23e; letter-spacing: .08em; }
@media (max-width: 480px) { .fe-rt-sc b { display: none; } .fe-rt-sc .mk strong { font-size: 34px; } }
.fe-rt svg { width: 100%; height: auto; display: block; overflow: visible; }
.fe-rt .ax { stroke: #c9d3dd; stroke-width: 1; } .fe-rt svg text { font: 700 12px var(--display); fill: var(--muted); }
.fe-rt { width: 100%; justify-self: stretch; }
@media (max-width: 640px) { .fe-rt svg text { font-size: 24px; } }   /* el lienzo se encoge a un tercio en el móvil */
@media (max-width: 560px) {   /* el dibujo se encoge: letra, líneas y goles algo más gruesos para que se lean */
  .fe-rt svg text { font-size: 20px; } .fe-rt g[clip-path] path { stroke-width: 4.5; }
  .fe-rt .fe-gl:not(.off) { transform: scale(1.45); }
}
.fe-rt .fe-rt-hd { stroke: #12263a; stroke-width: 1.5; opacity: 0; }
.fe-rt .fe-gl { transform-box: fill-box; transform-origin: center; transition: transform .35s cubic-bezier(.3,1.6,.5,1), opacity .2s; }
.fe-rt .fe-gl.off { transform: scale(0); opacity: 0; }
.fe-rt-k { margin-top: 6px; } .fe-rt-k i { width: 14px; height: 4px; margin-right: 6px; vertical-align: 3px; }
.fe-rt-k i.b { width: 10px; height: 10px; border-radius: 50%; vertical-align: -1px; background: #f0b23e; box-shadow: 0 0 0 1.5px #7a4f00; }
.fe-rt-k .fe-btn { margin-left: auto; }
@media (prefers-reduced-motion: no-preference) { .fe-rt-sc .mk strong.fe-bump { animation: fe-golazo .5s; } }
@keyframes fe-golazo { 30% { transform: scale(1.25); color: #f0b23e; } }
/* 25 · el contexto en iconos: la tira azul */
.fe-pre { display: grid; gap: 10px; }
.fe-tira { display: flex; flex-wrap: wrap; background: #12263a; color: #fff; }
.fe-tira > div { flex: 1 1 140px; display: flex; align-items: center; gap: 10px; padding: 12px 14px; border-right: 1px solid rgba(255,255,255,.12); min-width: 0; }
.fe-tira > div:last-child { border-right: 0; }
.fe-ic { width: 26px; height: 26px; stroke: #f0b23e; fill: none; stroke-width: 1.8; stroke-linecap: round; stroke-linejoin: round; flex: none; }
.fe-tira b { font: 400 20px/1.05 var(--titular, var(--display)); display: block; color: #fff; overflow-wrap: anywhere; }
.fe-tira span { font: 500 12px var(--display); color: #c7d2dc; }
@media (max-width: 560px) { .fe-tira > div { flex-basis: 42%; border-bottom: 1px solid rgba(255,255,255,.12); } }
/* 46 · la previa en historias */
.fe-st-btn { justify-self: start; display: inline-flex; align-items: center; gap: 9px; border: 0; cursor: pointer; background: #f0b23e; color: #12263a;
  font: 700 13px var(--display); letter-spacing: .08em; text-transform: uppercase; padding: 11px 16px; transform: skewX(-8deg); transition: transform .15s, box-shadow .15s; }
.fe-st-btn > * { transform: skewX(8deg); }
.fe-st-btn svg { width: 18px; height: 18px; fill: none; stroke: #12263a; stroke-width: 2; } .fe-st-btn svg path { fill: #12263a; stroke: none; }
.fe-st-btn:hover { transform: skewX(-8deg) translateY(-2px); box-shadow: 0 10px 18px -10px rgba(18,38,58,.7); }
html.fe-st-on, html.fe-st-on body { overflow: hidden; }
.fe-st-ov { position: fixed; inset: 0; z-index: 1000; background: rgba(8,16,28,.78); display: grid; place-items: center; }
.fe-st-ov[hidden] { display: none !important; }
.fe-st-ph { position: relative; width: min(100vw, 420px); height: min(100vh, 760px); height: min(100dvh, 760px); background: #12263a; overflow: hidden;
  box-shadow: 0 30px 60px -20px rgba(0,0,0,.6); }
@media (max-width: 560px) { .fe-st-ph { width: 100vw; height: 100vh; height: 100dvh; } }
.fe-st-bar { position: absolute; top: calc(10px + env(safe-area-inset-top, 0px)); left: 10px; right: 10px; display: flex; gap: 4px; z-index: 3; }
.fe-st-bar i { flex: 1; height: 3px; background: rgba(255,255,255,.3); position: relative; overflow: hidden; }
.fe-st-bar i u { position: absolute; inset: 0 100% 0 0; background: #fff; }
.fe-st-bar i.done u { right: 0; } .fe-st-bar i.now u { animation: fe-lleno var(--dur, 4500ms) linear forwards; }
@keyframes fe-lleno { to { right: 0; } }
.fe-st-x { position: absolute; z-index: 5; top: calc(20px + env(safe-area-inset-top, 0px)); right: 8px; width: 40px; height: 40px; border: 0; background: none;
  color: #fff; font: 400 32px/1 var(--display); cursor: pointer; }
.fe-st-x:hover { color: #f0b23e; } .fe-st-x:focus-visible { outline: 2px solid #f0b23e; outline-offset: -4px; }
/* 19/12/2026: pausa. Botón junto a la ×, solo con ratón; mantener apretado pausa (clase hs-mant, interfaz atenuada); la barra y todo lo que
   se anima dentro se congelan con animation-play-state */
.fe-st-pa { display: none; position: absolute; z-index: 5; top: calc(18px + env(safe-area-inset-top, 0px)); right: 48px; width: 44px; height: 44px; padding: 0; border: 0; background: none;
  color: #fff; cursor: pointer; place-items: center; }
.fe-st-pa svg { width: 18px; height: 18px; fill: currentColor; } .fe-st-pa .p2 { display: none; }
.fe-st-ov.hs-man .fe-st-pa .p1 { display: none; } .fe-st-ov.hs-man .fe-st-pa .p2 { display: block; }
.fe-st-pa:hover { color: #f0b23e; } .fe-st-pa:focus-visible { outline: 2px solid #f0b23e; outline-offset: -4px; }
@media (hover: hover) and (pointer: fine) { .fe-st-pa { display: grid; } }
.fe-st-ph { -webkit-touch-callout: none; -webkit-user-select: none; user-select: none; }
.fe-st-bar, .fe-st-x, .fe-st-pa, .fe-st-fl { transition: opacity .2s ease; }
.fe-st-ov.hs-mant :is(.fe-st-bar, .fe-st-x, .fe-st-pa, .fe-st-fl:not(:disabled)) { opacity: .35; }
.fe-st-ov.hs-pausa .fe-st-bar i.now u, .fe-st-ov.hs-pausa .fe-st-s, .fe-st-ov.hs-pausa .fe-st-s *, .fe-st-ov.hs-pausa .fe-st-s *::before, .fe-st-ov.hs-pausa .fe-st-s *::after { animation-play-state: paused !important; }
.fe-st-s { position: absolute; inset: 0; padding: calc(58px + env(safe-area-inset-top, 0px)) 22px 22px; color: #fff; display: flex; flex-direction: column; opacity: 0;
  transform: scale(1.03); transition: opacity .35s, transform .35s; pointer-events: none; overflow-y: auto; }
.fe-st-s.on { opacity: 1; transform: none; }
.fe-st-s h5 { margin: 0 0 6px; font: 700 11px var(--display); letter-spacing: .1em; text-transform: uppercase; color: #ffd28a; }
.fe-st-s h3 { margin: 0 0 16px; font: 400 32px/1.05 var(--titular, var(--display)); color: #fff; text-transform: none; }
.fe-st-s p { font: 500 14.5px/1.45 var(--display); color: #e3e9ef; margin: 6px 0; }
.fe-st-s p.fe-st-n { color: #c7d2dc; font-size: 13px; margin-top: 12px; }
.fe-st-duo { display: flex; justify-content: space-around; align-items: center; margin: 14px 0 20px; }
.fe-st-duo > div { display: grid; justify-items: center; gap: 6px; } .fe-st-duo small { font: 700 12px var(--display); color: #ffd28a; letter-spacing: .06em; text-transform: uppercase; }
.fe-st-big { font: 400 54px/1 var(--titular, var(--display)); color: #fff; }
.fe-st-rach { display: flex; gap: 5px; margin: 4px 0 14px; }
.fe-st-rach i { width: 36px; height: 36px; display: grid; place-items: center; font: 700 13px var(--display); font-style: normal; color: #fff; }
.fe-st-rach .G { background: #2e7d4f; } .fe-st-rach .E { background: #5d6975; } .fe-st-rach .P { background: #b3362b; }
.fe-st-rach i.ult { box-shadow: 0 0 0 2px #f0b23e; }
.fe-st-ley i { display: inline-block; width: 11px; height: 11px; margin: 0 4px 0 8px; vertical-align: -1px; }
.fe-st-ley .G { background: #2e7d4f; } .fe-st-ley .E { background: #5d6975; } .fe-st-ley .P { background: #b3362b; }
.fe-st-row { display: flex; justify-content: space-between; align-items: baseline; gap: 12px; padding: 9px 0; border-bottom: 1px solid rgba(255,255,255,.15); font: 500 14.5px var(--display); color: #e3e9ef; }
.fe-st-row small { color: #ffd28a; } .fe-st-row b { font: 400 20px var(--titular, var(--display)); color: #fff; text-align: right; } .fe-st-row b.s { font-size: 16px; }
.fe-st-tap { position: absolute; inset: 0; display: grid; grid-template-columns: 1fr 2fr; z-index: 2; }
.fe-st-tap button { background: none; border: 0; cursor: pointer; }
/* 14/12/2026: los botones y enlaces de una historia («Ver las apuestas») quedaban debajo de la zona de toque y no se podían pulsar.
   La historia activa va encima y deja pasar el toque salvo en lo que se pulsa */
.fe-st-ph > .fe-st-s.on { z-index: 3; pointer-events: none; } .fe-st-ph > .fe-st-s.on :is(a, button, [role=button], summary) { pointer-events: auto; }
.fe-st-tap button:focus-visible { outline-offset: -6px; }
/* flechas a la vista (10/12/2026), como las de «El dato»: a los lados de la tarjeta en el ordenador y abajo en el móvil */
.fe-st-fl { position: absolute; z-index: 6; top: 50%; width: 48px; height: 48px; margin-top: -24px; display: grid; place-items: center; padding: 0;
  border: 1px solid rgba(255,255,255,.45); background: rgba(18,38,58,.55); cursor: pointer; transition: background-color .2s, border-color .2s, transform .2s, opacity .2s; }
.fe-st-fl svg { width: 24px; height: 24px; fill: none; stroke: #f0b23e; stroke-width: 2.6; stroke-linecap: square; }
.fe-st-fl[data-d="-1"] { left: calc(50% - 210px - 68px); } .fe-st-fl[data-d="1"] { right: calc(50% - 210px - 68px); }
.fe-st-fl:hover:not(:disabled) { background: rgba(255,255,255,.14); border-color: #f0b23e; transform: scale(1.08); }
.fe-st-fl:focus-visible { outline: 2px solid #f0b23e; outline-offset: 3px; }
.fe-st-fl:disabled { opacity: .3; cursor: default; }
@media (max-width: 560px) {
  .fe-st-fl { top: auto; margin-top: 0; bottom: calc(16px + env(safe-area-inset-bottom, 0px)); width: 44px; height: 44px; background: rgba(18,38,58,.8); }
  .fe-st-fl[data-d="-1"] { left: 16px; } .fe-st-fl[data-d="1"] { right: 16px; }
  .fe-st-s { padding-bottom: calc(80px + env(safe-area-inset-bottom, 0px)); }
}
@media (prefers-reduced-motion: reduce) { .fe-st-fl { transition: none; } }
a.fe-st-a { position: relative; z-index: 4; color: inherit; text-decoration: none; border-radius: 3px; transition: background-color .15s, box-shadow .15s, transform .2s; }
a.fe-st-a:hover { background: rgba(255,255,255,.14); box-shadow: 0 0 0 3px rgba(255,255,255,.14); }
.fe-st-duo a.fe-st-a { display: block; } .fe-st-duo a.fe-st-a:hover { background: none; box-shadow: none; transform: scale(1.08); }
/* 47 · historias con gráficos (bocetos A y B aprobados el 13/12/2026) */
/* en el ordenador, las vecinas a los lados (14/12/2026): la anterior y la siguiente, pequeñas y apagadas, se pulsan para pasar */
.fe-st-nb { display: none; }
@media (min-width: 900px) {
  .fe-st-ov { overflow: hidden; }
  .fe-st-nb { display: block; position: absolute; z-index: 1; top: 50%; left: 50%; width: 420px; height: min(100vh, 760px); height: min(100dvh, 760px);
    margin: calc(min(100dvh, 760px) / -2) 0 0 -210px; cursor: pointer; transform: translateX(var(--nx)) scale(.85); filter: brightness(.6);
    transition: filter .25s, transform .25s; }
  .fe-st-nb[data-d="-1"] { --nx: -490px; } .fe-st-nb[data-d="1"] { --nx: 490px; }
  .fe-st-nb[hidden] { display: none; }
  .fe-st-nb:hover { filter: brightness(.8); transform: translateX(var(--nx)) scale(.87); }
  /* apagada sin transparentar lo que hay detrás: el marco es opaco y lo de dentro va a .35 */
  .fe-st-nbi > .fe-st-s { opacity: .35 !important; transform: none !important; } .fe-st-nb:hover .fe-st-nbi > .fe-st-s { opacity: .55 !important; }
  .fe-st-nbi { position: absolute; inset: 0; overflow: hidden; pointer-events: none; box-shadow: 0 30px 60px -20px rgba(0,0,0,.6);
    background: radial-gradient(120% 60% at 100% 0%, #24476b 0%, transparent 60%), linear-gradient(180deg, #16314d, #0e1f31); }
  .fe-st-nbi .fe-st-s, .fe-st-nbi .fe-st-s *, .fe-st-nbi .fe-st-s *::before, .fe-st-nbi .fe-st-s *::after { transition: none !important; animation: none !important; }
  .fe-st-ph { z-index: 2; } .fe-st-fl { z-index: 6; }
}
@media (min-width: 900px) and (prefers-reduced-motion: reduce) { .fe-st-nb, .fe-st-nb:hover { transition: none; transform: translateX(var(--nx)) scale(.85); } }
.fe-st-ph { background: radial-gradient(120% 60% at 100% 0%, #24476b 0%, transparent 60%), linear-gradient(180deg, #16314d, #0e1f31); }
.fe-st-ph::before { content: ""; position: absolute; inset: 0; pointer-events: none; z-index: 0;
  background-image: linear-gradient(rgba(255,255,255,.035) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,.035) 1px, transparent 1px); background-size: 32px 32px; }
.fe-st-s h3 { text-transform: uppercase; letter-spacing: .01em; font-size: 31px; line-height: 1.02; }
.fe-st-s p.fe-st-n { margin-top: auto; padding-top: 12px; font: 400 12.5px/1.45 var(--display); color: #a9bacb; text-align: left; }
.fe-st-s .hs-tx { font: 400 16px/1.52 var(--lectura, "IBM Plex Sans", sans-serif); color: #eef3f8; text-align: justify; hyphens: auto; margin: auto 0 4px; padding-top: 12px; }
/* entradas: lo de cada pantalla aparece al llegar a ella */
.fe-st-s :is(.hs-ft, .hs-sc, .hs-hh, .hs-mr, .hs-bj-p, .hs-cx, .hs-st, .hs-rc, .hs-sl .r, .hs-sl .l) { opacity: 0; transform: translateY(8px); }
.fe-st-s.on :is(.hs-ft, .hs-sc, .hs-hh, .hs-mr, .hs-bj-p, .hs-cx, .hs-st, .hs-rc, .hs-sl .r, .hs-sl .l) { opacity: 1; transform: none;
  transition: opacity .4s ease calc(.15s + var(--i, 0) * 70ms), transform .4s ease calc(.15s + var(--i, 0) * 70ms); }
.fe-st-s :is(.hs-sc-b, .hs-mr-b, .hs-cx-b span, .hs-p3-b, .hs-st-b) i { transform: scaleX(0); }
.fe-st-s .hs-mr-b.l i { transform-origin: right; } .fe-st-s :is(.hs-sc-b, .hs-mr-b.r, .hs-cx-b span, .hs-p3-b, .hs-st-b) i { transform-origin: left; }
.fe-st-s.on :is(.hs-sc-b, .hs-mr-b, .hs-cx-b span, .hs-p3-b, .hs-st-b) i { transform: none; transition: transform .7s cubic-bezier(.2,.8,.2,1) calc(.3s + var(--i, 0) * 80ms); }
.fe-st-s .hs-sp .ln { stroke-dasharray: 1; stroke-dashoffset: 1; } .fe-st-s.on .hs-sp .ln { stroke-dashoffset: 0; transition: stroke-dashoffset 1.1s ease .45s; }
.fe-st-s .hs-sp circle { opacity: 0; } .fe-st-s.on .hs-sp circle { opacity: 1; transition: opacity .3s ease calc(.5s + var(--i, 0) * 200ms); }
.fe-st-s .hs-ga .g1 { stroke-dasharray: 0 100; } .fe-st-s.on .hs-ga .g1 { stroke-dasharray: var(--v) 100; transition: stroke-dasharray 1.1s cubic-bezier(.2,.8,.2,1) .4s; }
.fe-st-s .hs-d { opacity: 0; } .fe-st-s.on .hs-d { opacity: 1; transition: opacity .5s ease .3s; }
.fe-st-s .hs-rt path { stroke-dashoffset: 1; } .fe-st-s.on .hs-rt path { stroke-dashoffset: 0; transition: stroke-dashoffset 1s ease .5s; }
.fe-st-s .hs-gl { opacity: 0; } .fe-st-s.on .hs-gl { opacity: 1; transition: opacity .3s ease; }
.fe-st-s.on .hs-gl:nth-child(n) { transition-delay: .4s; } .fe-st-s.on .hs-gl:nth-child(n+6) { transition-delay: .55s; } .fe-st-s.on .hs-gl:nth-child(n+8) { transition-delay: .7s; } .fe-st-s.on .hs-gl:nth-child(n+10) { transition-delay: .85s; }
.fe-st-s .hs-sl line { opacity: 0; } .fe-st-s.on .hs-sl line { opacity: 1; transition: opacity .6s ease calc(.25s + var(--i, 0) * 90ms); }
@media (prefers-reduced-motion: reduce) {
  .fe-st-s *, .fe-st-s.on * { transition: none !important; }
  .fe-st-s :is(.hs-ft, .hs-sc, .hs-hh, .hs-mr, .hs-bj-p, .hs-cx, .hs-st, .hs-rc, .hs-sl .r, .hs-sl .l, .hs-sp circle, .hs-d, .hs-gl) { opacity: 1; transform: none; }
  .fe-st-s :is(.hs-sc-b, .hs-mr-b, .hs-cx-b span, .hs-p3-b, .hs-st-b) i { transform: none; }
  .fe-st-s .hs-sp .ln, .fe-st-s .hs-rt path { stroke-dashoffset: 0; } .fe-st-s .hs-sl line { opacity: 1; } .fe-st-s .hs-ga .g1 { stroke-dasharray: var(--v) 100; }
}
/* 1 · portada con la foto del estadio */
.fe-st-s.hs-cov { justify-content: flex-end; background: linear-gradient(180deg, rgba(14,31,49,.6), rgba(14,31,49,.15) 32%, rgba(14,31,49,.9) 66%, #0e1f31); }
.fe-st-s.hs-cov.ft { background-image: linear-gradient(180deg, rgba(14,31,49,.6), rgba(14,31,49,.15) 32%, rgba(14,31,49,.9) 66%, #0e1f31), var(--ft);
  background-size: auto, var(--bsm, cover); background-position: 0 0, var(--bpm, center); background-repeat: no-repeat; }
.fe-st-s.hs-cov h5 { position: absolute; top: calc(58px + env(safe-area-inset-top, 0px)); left: 22px; right: 60px; font-size: 12px; color: #fff; text-shadow: 0 1px 6px rgba(0,0,0,.6); }
.hs-cv { display: grid; grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr); align-items: center; gap: 6px; text-align: center; margin-bottom: 20px; }
.hs-cv > div { display: grid; justify-items: center; gap: 6px; min-width: 0; }
.hs-cv b { font: 400 24px/1 var(--titular, var(--display)); text-transform: uppercase; color: #fff; overflow-wrap: anywhere; }
.hs-cv small { font: 600 12px var(--display); color: #cbd8e5; }
.hs-cv em { font: 400 28px var(--titular, var(--display)); font-style: normal; color: #f0b23e; }
.fe-st-s.on .hs-cv a.fe-st-a { animation: hs-entra .6s cubic-bezier(.2,.9,.3,1.2) both; }
.fe-st-s.on .hs-cv > div:last-child a.fe-st-a { animation-name: hs-entra-d; }
@keyframes hs-entra { from { opacity: 0; transform: translateX(-30px); } } @keyframes hs-entra-d { from { opacity: 0; transform: translateX(30px); } }
@media (prefers-reduced-motion: reduce) { .fe-st-s.on .hs-cv a.fe-st-a { animation: none; } }
.hs-p3-b { display: flex; gap: 3px; height: 12px; } .hs-p3-b i { display: block; height: 100%; }
.hs-p3-l { display: flex; justify-content: space-between; margin-top: 7px; font: 500 12px var(--display); color: #cbd8e5; }
.hs-p3-l span { display: grid; gap: 2px; } .hs-p3-l span:nth-child(2) { text-align: center; } .hs-p3-l span:last-child { text-align: right; }
.hs-p3-l b { font: 400 30px/1 var(--titular, var(--display)); color: #fff; } .hs-p3-l .fav b { color: #f0b23e; }
/* 2 · cómo llegan */
.hs-fm { background: rgba(255,255,255,.06); padding: 10px 12px 2px; margin-bottom: 10px; }
.hs-fm-h { display: flex; align-items: center; gap: 8px; } .hs-fm-h b { font: 700 14.5px var(--display); color: #fff; }
.hs-pos { margin-left: auto; background: #f0b23e; color: #12263a; font: 700 11.5px/1 var(--display); padding: 4px 6px; } .hs-pts { font: 500 12px var(--display); color: #a9bacb; }
.hs-fm-t { display: grid; grid-template-columns: repeat(var(--n, 5), minmax(0, 1fr)); gap: 4px; margin: 9px 0 0; }
.hs-ft { display: grid; justify-items: center; gap: 3px; padding: 6px 0 5px; color: #fff; }
.hs-ft b { font: 700 14px/1 var(--display); } .hs-ft small { font: 600 9.5px var(--display); letter-spacing: .05em; text-transform: uppercase; opacity: .85; }
.hs-ft.G { background: #2e7d4f; } .hs-ft.E { background: #5d6975; } .hs-ft.P { background: #b3362b; } .hs-ft.ult { box-shadow: inset 0 0 0 2px #f0b23e; }
.hs-sp { display: block; width: 100%; height: 54px; } .hs-sp .mx { stroke: rgba(255,255,255,.25); stroke-dasharray: 3 4; }
.hs-sp .ln { fill: none; stroke-width: 2.5; stroke-linejoin: round; } .hs-sp circle { fill: #0e1f31; stroke-width: 2; }
/* 3 · quién marca */
.hs-sc { display: grid; grid-template-columns: minmax(0, 1fr) 40px; grid-template-areas: "n v" "b v"; column-gap: 10px; margin-bottom: 13px; }
.hs-sc-n { grid-area: n; display: flex; align-items: center; gap: 8px; min-width: 0; } .hs-sc-n a { font: 700 14.5px var(--display); color: #fff; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.hs-sc-b { grid-area: b; height: 10px; background: rgba(255,255,255,.08); margin-top: 6px; } .hs-sc-b i { display: block; height: 100%; }
.hs-sc em { grid-area: v; font: 400 34px/1 var(--titular, var(--display)); font-style: normal; color: #fff; align-self: center; text-align: right; }
/* 4 · cara a cara */
.hs-hs { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; text-align: center; margin-bottom: 14px; }
.hs-hs div { background: rgba(255,255,255,.06); padding: 8px 4px; font: 500 12px var(--display); color: #cbd8e5; overflow-wrap: anywhere; }
.hs-hs b { display: block; font: 400 34px/1 var(--titular, var(--display)); color: #fff; }
.hs-hhs { display: grid; gap: 6px; }
.hs-hh { display: grid; grid-template-columns: 58px auto minmax(0, 1fr); align-items: center; gap: 10px; padding: 7px 10px; background: rgba(255,255,255,.05); border-left: 4px solid #6b7c8f; }
.hs-hh.ult { background: rgba(240,178,62,.16); } .hs-hh small { font: 500 12px var(--display); color: #a9bacb; }
.hs-hh span { display: flex; align-items: center; gap: 6px; } .hs-hh span b { font: 700 16px var(--display); color: #fff; min-width: 30px; text-align: center; }
.hs-hh em { font: 500 12px var(--display); font-style: normal; color: #cbd8e5; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
/* 5 · lo que esperamos */
.hs-mr-h { display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; }
.hs-mr { display: grid; grid-template-columns: 36px minmax(0, 1fr) 70px minmax(0, 1fr) 36px; align-items: center; gap: 6px; margin-bottom: 13px; }
.hs-mr em { font: 700 15px var(--display); font-style: normal; color: #fff; } .hs-mr em:last-child { text-align: right; }
.hs-mr small { text-align: center; font: 600 11px var(--display); color: #cbd8e5; letter-spacing: .05em; text-transform: uppercase; }
.hs-mr-b { height: 12px; background: rgba(255,255,255,.08); display: flex; } .hs-mr-b.l { justify-content: flex-end; } .hs-mr-b i { display: block; height: 100%; }
.hs-ga { display: flex; align-items: center; gap: 14px; margin-top: 10px; } .hs-ga svg { width: 120px; flex: none; }
.hs-ga path { fill: none; stroke-width: 16; } .hs-ga .g0 { stroke: rgba(255,255,255,.12); } .hs-ga .g1 { stroke: #f0b23e; }
.hs-ga b { display: block; font: 400 42px/1 var(--titular, var(--display)); color: #fff; } .hs-ga small { font: 500 12.5px var(--display); color: #cbd8e5; }
/* 6 · bajas */
.hs-bj { background: rgba(255,255,255,.06); padding: 10px 12px; margin-bottom: 10px; }
.hs-bj-h { display: flex; align-items: center; gap: 8px; margin-bottom: 4px; } .hs-bj-h b { font: 700 14.5px var(--display); color: #fff; }
.hs-bj-h em { margin-left: auto; font: 400 28px/1 var(--titular, var(--display)); font-style: normal; color: #f0b23e; }
.hs-bj-p { display: flex; gap: 10px; align-items: center; padding: 7px 0; border-top: 1px solid rgba(255,255,255,.08); }
.hs-bj-p b { display: block; font: 600 14px var(--display); color: #fff; } .hs-bj-p small { display: block; font: 500 12.5px/1.35 var(--display); color: #b6c5d4; }
.hs-bj-p b a.fe-st-a { color: #fff; }
.hs-ic { width: 24px; height: 24px; flex: none; display: grid; place-items: center; font: 700 14px/1 var(--display); }
.hs-ic.red { color: #fff; background: #7d2318; border-radius: 50% !important; } .hs-ic.inj { color: #fff; background: #c0392b; border-radius: 50% !important; } .hs-ic.out { color: #cbd8e5; background: rgba(255,255,255,.12); }
.hs-bj-0 { margin: 4px 0 2px; font: 500 13px var(--display); color: #a9bacb; }
/* 7 · el contexto */
.hs-cxs { display: grid; gap: 14px; }
.hs-cx { display: flex; gap: 12px; } .hs-cx > .fe-ic { width: 34px; height: 34px; flex: none; padding: 6px; background: #f0b23e; fill: none; stroke: #12263a; stroke-width: 2; }
.hs-cx-d { flex: 1; min-width: 0; } .hs-cx-d small { display: block; font: 600 11px var(--display); color: #a9bacb; text-transform: uppercase; letter-spacing: .08em; margin-bottom: 4px; }
.hs-cx-d > b { font: 600 14.5px var(--display); color: #fff; } .hs-cx-d b.big { display: block; font: 400 28px/1 var(--titular, var(--display)); margin-top: 2px; }
.hs-cx-b { display: grid; grid-template-columns: 22px minmax(0, 1fr) 22px; align-items: center; gap: 8px; margin: 5px 0; }
.hs-cx-b span { height: 10px; background: rgba(255,255,255,.08); } .hs-cx-b span i { display: block; height: 100%; } .hs-cx-b b { font: 700 14px var(--display); color: #fff; }
.hs-rt { display: flex; align-items: center; gap: 6px; } .hs-rt svg { flex: 1; min-width: 0; height: 36px; }
.hs-rt path { fill: none; stroke: #f0b23e; stroke-width: 2.5; stroke-dasharray: .03 .025; vector-effect: non-scaling-stroke; }
/* 8 · la apuesta, en billete */
.hs-tk { background: #fff; color: #14202b; }
.hs-tk-h { background: #1b3550; color: #fff; display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 10px 12px; }
.hs-tk-h b { font: 700 13.5px var(--display); text-align: center; }
.hs-tk-t { padding: 14px 14px 0; font: 700 11px var(--display); letter-spacing: .1em; text-transform: uppercase; color: #5a6673; }
.hs-tk-m { font: 400 30px/1.05 var(--titular, var(--display)); text-transform: uppercase; color: #12263a; padding: 4px 14px 6px; }
.hs-tk-plus { padding: 0 14px 6px; font: 700 15px var(--display); color: #12263a; }
.hs-tk-q { display: flex; justify-content: space-between; align-items: center; padding: 6px 14px 14px; font: 500 12.5px var(--display); color: #5a6673; }
.hs-tk-q b { background: #f0b23e; color: #12263a; font: 700 22px/1 var(--display); padding: 6px 10px; }
.hs-tk-a { border-top: 1px dashed #c7d0d9; padding: 10px 14px; display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 2px 10px; align-items: center; }
.hs-tk-a span { grid-column: 1 / -1; font: 700 11px var(--display); letter-spacing: .1em; text-transform: uppercase; color: #5a6673; }
.hs-tk-a b { font: 700 14px/1.35 var(--display); color: #12263a; } .hs-tk-a i { font: 700 15px var(--display); font-style: normal; background: #fdf0d3; color: #12263a; padding: 4px 8px; }
.hs-tk-s { border-top: 1px dashed #c7d0d9; padding: 10px 14px 14px; display: flex; flex-wrap: wrap; gap: 6px; }
.hs-tk-s span { width: 100%; font: 700 11px var(--display); text-transform: uppercase; letter-spacing: .1em; color: #5a6673; }
.hs-tk-s i { font: 600 12.5px var(--display); font-style: normal; background: #eef2f6; color: #14202b; padding: 4px 8px; }
.fe-st-s.on .hs-tk { animation: hs-sube .6s cubic-bezier(.2,.8,.2,1) .15s both; } @keyframes hs-sube { from { opacity: 0; transform: translateY(24px); } }
@media (prefers-reduced-motion: reduce) { .fe-st-s.on .hs-tk { animation: none; } }
button.hs-go, a.hs-go { position: relative; z-index: 4; align-self: flex-start; margin: 16px 0 0; border: 0; cursor: pointer; background: #f0b23e; color: #12263a;
  font: 700 13px var(--display); letter-spacing: .08em; text-transform: uppercase; padding: 11px 15px; text-decoration: none; transition: background-color .15s, transform .15s; }
button.hs-go:hover, a.hs-go:hover { background: #ffc85a; transform: translateY(-1px); } .hs-go:focus-visible { outline: 2px solid #fff; outline-offset: 3px; }
/* jornada (Portada): resumen, partido, tabla y rachas */
.hs-sm { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; }
.hs-sm span { background: rgba(255,255,255,.06); padding: 10px 8px; font: 500 12px var(--display); color: #cbd8e5; } .hs-sm b { display: block; font: 400 38px/1 var(--titular, var(--display)); color: #fff; }
.hs-dn { display: flex; align-items: center; gap: 16px; margin-top: 22px; } .hs-dn svg { width: 128px; flex: none; }
.hs-dn circle { fill: none; stroke-width: 18; } .hs-d0 { stroke: rgba(255,255,255,.08); } .hs-d.c1 { stroke: #f0b23e; } .hs-d.c2 { stroke: #8ea3b8; } .hs-d.c3 { stroke: #e7745f; }
.hs-dn ul { list-style: none; padding: 0; margin: 0; display: grid; gap: 9px; flex: 1; min-width: 0; font: 500 13.5px var(--display); color: #e3e9ef; }
.hs-dn li { display: flex; align-items: center; gap: 8px; } .hs-dn li b { margin-left: auto; font: 400 22px/1 var(--titular, var(--display)); color: #fff; }
.hs-dn li i { width: 12px; height: 12px; flex: none; } .hs-dn .c1 { background: #f0b23e; } .hs-dn .c2 { background: #8ea3b8; } .hs-dn .c3 { background: #e7745f; }
.hs-tl { display: block; width: 100%; height: auto; margin: 2px 0 6px; } .hs-tl .ax { stroke: rgba(255,255,255,.35); stroke-width: 2; } .hs-tl .ht { stroke: rgba(255,255,255,.5); }
.hs-tl .lb { fill: #a9bacb; font: 500 10px var(--display); } .hs-tl .hs-gl line { stroke: rgba(255,255,255,.4); } .hs-tl .hs-gl text { font: 700 9px var(--display); text-anchor: middle; }
.hs-chips { display: flex; flex-wrap: wrap; gap: 6px; margin: 4px 0 2px; }
.hs-chips > span { display: inline-flex; align-items: center; gap: 6px; background: rgba(255,255,255,.08); padding: 4px 8px; font: 600 12.5px var(--display); color: #fff; }
.hs-chips > span b { color: #f0b23e; } .hs-chips a.fe-st-a { color: #fff; }
.hs-sts { display: grid; gap: 9px; margin-top: 8px; }
.hs-st { display: grid; grid-template-columns: 30px minmax(0, 1fr) 30px; grid-template-areas: "a b c" "l l l"; align-items: center; gap: 3px 6px; }
.hs-st em { font: 700 13.5px var(--display); font-style: normal; color: #fff; } .hs-st em:last-of-type { text-align: right; }
.hs-st small { grid-area: l; text-align: center; font: 600 10.5px var(--display); color: #a9bacb; text-transform: uppercase; letter-spacing: .06em; }
.hs-st-b { display: flex; gap: 2px; height: 9px; } .hs-st-b i { display: block; height: 100%; }
.hs-sl { position: relative; margin: 6px 0 0; } .hs-sl svg { position: absolute; inset: 0; width: 100%; height: 100%; overflow: visible; }
.hs-sl line { stroke-width: 3; } .hs-sl line.up { stroke: #3fbf7f; } .hs-sl line.dn { stroke: #e0574f; }
.hs-sl .hd { position: absolute; top: -4px; font: 700 10.5px var(--display); letter-spacing: .1em; text-transform: uppercase; color: #a9bacb; }
.hs-sl .l, .hs-sl .r { position: absolute; transform: translateY(-50%); font: 700 13px var(--display); color: #fff; }
.fe-st-s.on .hs-sl :is(.l, .r) { transform: translateY(-50%); }
.hs-sl .l { left: 0; width: 15%; text-align: right; }
.hs-sl .r { left: 64%; right: 0; display: flex; align-items: center; gap: 6px; min-width: 0; } .hs-sl .r em { font-style: normal; width: 30px; }
.hs-sl .r.up em { color: #8fe0b0; } .hs-sl .r.dn em { color: #ffb4a3; }
.hs-sl .r b { font: 600 12.5px var(--display); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.hs-rc { display: flex; gap: 12px; align-items: center; background: rgba(255,255,255,.06); padding: 10px 12px; margin-bottom: 8px; }
.hs-rc > div { min-width: 0; } .hs-rc b { display: block; font: 700 14.5px var(--display); color: #fff; } .hs-rc span { display: block; font: 500 13px var(--display); color: #ffd28a; margin: 1px 0 6px; }
.hs-rc-s { display: flex; gap: 4px; } .hs-rc-s i { width: 22px; height: 14px; } .hs-rc-s i.G { background: #2e7d4f; } .hs-rc-s i.E { background: #5d6975; } .hs-rc-s i.P { background: #b3362b; }
.hs-rc-s i.ult { box-shadow: inset 0 0 0 2px #f0b23e; }
@media (max-width: 560px) { .fe-st-s h3 { font-size: 28px; } .hs-cv b { font-size: 21px; } }
/* la jornada en historias, estilo B «Cartel con foto» (17/12/2026): foto arriba, gráfico y frase en blanco debajo */
.fe-st-s.hjb { padding: 0; background: #fff; color: #14202b; }
.fe-st-ph:has(> .hjb) > .fe-st-bar { z-index: 4; } .fe-st-ph:has(> .hjb) > .fe-st-bar i { background: rgba(255,255,255,.4); }
.hjb-ph { position: relative; flex: none; height: 42%; min-height: 236px; display: flex; flex-direction: column; justify-content: flex-end; overflow: hidden;
  padding: calc(54px + env(safe-area-inset-top, 0px)) 20px 16px; color: #fff; background-color: #12263a; background-repeat: no-repeat;
  background-size: var(--bs, cover); background-position: var(--bp, center); }
.hjb-ph::after { content: ""; position: absolute; inset: 0; background: linear-gradient(180deg, rgba(11,24,38,.62) 0%, rgba(11,24,38,.5) 34%, rgba(11,24,38,.95) 100%); }
.hjb-ph > * { position: relative; z-index: 1; }
.hjb-ph.hjb-np { background: radial-gradient(120% 140% at 90% 0, #1d4468, #12263a 60%, #0c1a29); } .hjb-ph.hjb-np::after { display: none; }
.hjb-ph.hjb-cl { background: linear-gradient(150deg, var(--cc) 0%, #12263a 78%); } .hjb-ph.hjb-cl::after { background: linear-gradient(180deg, rgba(11,24,38,.25), rgba(11,24,38,.85)); }
.hjb-ph .hjb-big { position: absolute; z-index: 0; right: 4px; top: 22px; font: 400 170px/1 var(--titular, var(--display)); color: rgba(240,178,62,.16); pointer-events: none; }
.fe-st-s.hjb h5 { display: flex; align-items: center; gap: 7px; margin: 0; color: #f0b23e; font: 700 11px var(--display); letter-spacing: .16em; }
.fe-st-s.hjb h5::before { content: ""; width: 6px; height: 12px; background: #f0b23e; transform: skewX(-16deg); }
.fe-st-s.hjb h3 { margin: 4px 0 0; font-size: 30px; line-height: 1.02; color: #fff; overflow-wrap: anywhere; }
.hjb-top { margin-top: 10px; }
.hjb-bd { flex: 1; min-height: 0; display: flex; flex-direction: column; justify-content: center; gap: 12px; padding: 14px 18px 16px; border-top: 4px solid #f0b23e; overflow: hidden; }
.fe-st-s.hjb p.hjb-cap { margin: 6px 0 0; padding: 2px 0 2px 10px; border-left: 4px solid #f0b23e; font: 600 14.5px/1.42 var(--lectura, "IBM Plex Sans", sans-serif);
  color: #12263a; text-align: justify; hyphens: auto; }
.hjb a.fe-st-a { color: inherit; } .hjb a.fe-st-a:hover { background: rgba(18,38,58,.08); box-shadow: 0 0 0 3px rgba(18,38,58,.08); }
.hjb-cap a.fe-st-a { hyphens: manual; font-weight: 700; text-decoration: underline; text-decoration-color: #f0b23e; text-decoration-thickness: 2px; text-underline-offset: 3px; }
.hjb-ph a.fe-st-a:hover { background: rgba(255,255,255,.14); box-shadow: 0 0 0 3px rgba(255,255,255,.14); }
.hjb-k { font: 700 10.5px var(--display); letter-spacing: .14em; text-transform: uppercase; color: #5a6673; }
/* cifras grandes y marcador, sobre la foto */
.hjb-b3 { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; }
.hjb-b3 span { display: grid; align-content: start; padding: 6px 8px; background: rgba(255,255,255,.13); font: 600 10px/1.2 var(--display); letter-spacing: .08em;
  text-transform: uppercase; color: #dde6ee; overflow-wrap: anywhere; }
.hjb-b3 b { font: 400 30px/1.05 var(--titular, var(--display)); color: #fff; letter-spacing: 0; }
.hjb-sc { display: grid; grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr); align-items: center; gap: 6px; text-align: center; }
.hjb-sc > div { display: grid; justify-items: center; gap: 4px; min-width: 0; }
.hjb-sc > div > b { font: 600 12.5px var(--display); text-transform: uppercase; letter-spacing: .04em; color: #fff; overflow-wrap: anywhere; }
.hjb-sc em { font: 400 54px/1 var(--titular, var(--display)); font-style: normal; color: #fff; white-space: nowrap; }
.hjb-sc em i { color: #f0b23e; font-style: normal; margin: 0 4px; }
.hjb-nx { display: grid; grid-template-columns: auto minmax(0, 1fr) auto; gap: 10px; align-items: center; padding: 10px 12px; background: rgba(18,38,58,.82);
  border-bottom: 3px solid #f0b23e; color: #fff; text-decoration: none; }
.hjb-nx b { display: block; font: 400 18px/1.05 var(--titular, var(--display)); text-transform: uppercase; } .hjb-nx small { display: block; margin-top: 3px; font: 500 12px/1.3 var(--display); color: #d3dde7; }
a.hjb-nx { position: relative; z-index: 4; transition: background-color .15s; } a.hjb-nx:hover { background: rgba(27,53,80,.95); }
/* los diez marcadores */
.hjb-ten { display: grid; grid-template-columns: 1fr 1fr; gap: 5px; }
.hjb-ten > div { display: grid; grid-template-columns: 22px minmax(0, 1fr) 22px; align-items: center; gap: 4px; padding: 4px 6px; background: #f1f4f8;
  border-left: 4px solid #6b7783; font: 400 19px/1.1 var(--titular, var(--display)); text-align: center; color: #12263a; }
.hjb-ten > div.L { border-left-color: #2563b8; } .hjb-ten > div.V { border-left-color: #7c3aed; }
.hjb-lg { display: flex; flex-wrap: wrap; gap: 4px 12px; font: 600 11px var(--display); letter-spacing: .03em; color: #4d5864; }
.hjb-lg i { display: inline-block; width: 10px; height: 10px; margin-right: 5px; vertical-align: -1px; }
/* la tira de los goles, quién marcó y la cadena del marcador */
.hjb-tl { position: relative; margin: 0 4px; flex: none; }   /* sin encogerse: en el móvil las marcas de minuto pisaban los nombres (20/12/2026) */
.hjb-who { flex: none; }
.hjb-tl .ax { position: absolute; left: 0; right: 0; height: 2px; background: #9aa9b8; }
.hjb-tl .ht { position: absolute; left: 50%; width: 2px; height: 14px; background: #9aa9b8; }
.hjb-tg { position: absolute; transform: translateX(-50%); min-width: 22px; height: 20px; padding: 0 4px; display: grid; place-items: center;
  font: 700 10px/1 var(--display); box-shadow: 0 0 0 2px #fff; }
.hjb-tl small { position: absolute; bottom: 0; font: 600 10px var(--display); color: #5a6673; }
.hjb-who { display: flex; flex-wrap: wrap; gap: 3px 12px; font: 400 14px/1.25 var(--titular, var(--display)); color: #12263a; }
.hjb-who span { white-space: nowrap; } .hjb-who b { font: 700 12.5px var(--display); color: var(--c); }
.hjb-cd { display: grid; gap: 4px; }
.hjb-cd-r { display: grid; grid-template-columns: minmax(0, 1fr) 46px minmax(0, 1fr); align-items: center; gap: 8px; font: 600 12.5px/1.2 var(--display); color: #14202b; }
.hjb-cd-r > b { display: grid; place-items: center; height: 24px; font: 400 16px/1 var(--titular, var(--display)); }
.hjb-cd-r.k > b, .hjb-cd-r.fin > b { box-shadow: 0 0 0 2px #fff, 0 0 0 4px #f0b23e; }
.hjb-cd-r .n { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.hjb-cd-r > span:first-child { text-align: right; }
.hjb-cd-r em { font: 400 14px var(--titular, var(--display)); font-style: normal; color: #5a6673; }
.hjb-cd-r small { font: 600 10.5px var(--display); color: #5a6673; }
.hjb-cd.apr { gap: 2px; } .hjb-cd.apr .hjb-cd-r > b { height: 20px; font-size: 14px; }
/* barras partidas */
.hjb-hbs { display: grid; gap: 7px; }
.hjb-hb { display: grid; grid-template-columns: 38px minmax(0, 1fr) 38px; grid-template-areas: "a b c" "l l l"; align-items: center; gap: 1px 6px; }
.hjb-hb em { font: 400 16px var(--titular, var(--display)); font-style: normal; color: #12263a; } .hjb-hb em:last-of-type { text-align: right; }
.hjb-hb .b { display: flex; gap: 2px; height: 9px; background: #e3e8ee; } .hjb-hb .b i { display: block; height: 100%; }
.hjb-hb small { grid-area: l; text-align: center; font: 700 9.5px var(--display); letter-spacing: .12em; text-transform: uppercase; color: #5a6673; }
/* la tabla de abajo */
.hjb-mt { display: grid; gap: 3px; }
.hjb-mt .r { display: grid; grid-template-columns: 24px 20px minmax(0, 1fr) 30px 26px; gap: 6px; align-items: center; padding: 4px 8px; background: #f1f4f8;
  font: 600 13px var(--display); color: #14202b; }
.hjb-mt .r .p { font: 400 15px var(--titular, var(--display)); color: #5a6673; } .hjb-mt .r em { font: 400 16px var(--titular, var(--display)); font-style: normal; text-align: right; }
.hjb-mt .r.on { background: #fdf0d3; } .hjb-mt .r.dz { box-shadow: inset 3px 0 0 #c0392b; }
.hjb-mt .r > span:last-child { text-align: right; }
.hjb-mt .cut { height: 0; border-top: 2px dashed #c0392b; margin: 3px 0; position: relative; }
.hjb-mt .cut span { position: absolute; right: 0; top: -9px; background: #c0392b; color: #fff; font: 700 9px var(--display); letter-spacing: .1em; padding: 1px 6px; text-transform: uppercase; }
.hjb .up { color: #2e7d4f; font: 700 11px var(--display); } .hjb .dn { color: #c0392b; font: 700 11px var(--display); } .hjb .eq { color: #5a6673; font: 700 11px var(--display); }
/* arriba: los dos resultados, la ventaja jornada a jornada y las rachas */
.hjb-rs { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; }
.hjb-rs > div { display: flex; align-items: center; justify-content: center; gap: 6px; padding: 4px; background: #f1f4f8; font: 400 18px var(--titular, var(--display)); color: #12263a; }
.hjb-vt { display: block; width: 100%; height: auto; overflow: visible; }
.hjb-vt .ax { stroke: #9aa9b8; stroke-width: .8; } .hjb-vt .t { font: 600 8.5px var(--display); fill: #5a6673; letter-spacing: .04em; }
.hjb-vt .v { font: 400 15px var(--titular, var(--display)); fill: #12263a; }
.hjb-vt rect.p { fill: #12263a; } .hjb-vt rect.n { fill: #9aa6b2; } .hjb-vt rect.z { fill: #c7d0d9; } .hjb-vt rect.u { fill: #f0b23e; stroke: #12263a; stroke-width: 1; }
.hjb-fm { display: grid; gap: 5px; }
.hjb-fm > div { display: flex; align-items: center; gap: 8px; font: 600 12.5px var(--display); color: #14202b; } .hjb-fm > div > span { flex: 1; min-width: 0; }
.hjb-q { display: inline-flex; gap: 3px; } .hjb-q i { width: 11px; height: 11px; display: block; }
.hjb-q i.G { background: #2e7d4f; } .hjb-q i.E { background: #9aa6b2; } .hjb-q i.P { background: #c0392b; } .hjb-q i.ult { outline: 2px solid #12263a; outline-offset: 1px; }
/* goles por cuarto de hora */
.hjb-hist { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 5px; align-items: end; height: 150px; }
.hjb-hist > div { display: flex; flex-direction: column; justify-content: flex-end; align-items: center; gap: 2px; height: 100%; min-width: 0; }
.hjb-hist i { width: 100%; background: #12263a; display: block; transform-origin: bottom; } .hjb-hist .mx i { background: #f0b23e; box-shadow: inset 0 0 0 1px #12263a; }
.hjb-hist b { font: 400 17px var(--titular, var(--display)); color: #12263a; } .hjb-hist small { font: 600 9.5px var(--display); color: #5a6673; white-space: nowrap; }
.hjb-late { display: grid; gap: 4px; }
.hjb-late > div { display: flex; gap: 8px; align-items: center; font: 600 12.5px var(--display); color: #14202b; }
.hjb-late > div > em { width: 44px; font: 400 15px var(--titular, var(--display)); font-style: normal; color: #12263a; }
/* goleadores */
.hjb-pk { display: grid; gap: 7px; }
.hjb-pk .r { display: grid; grid-template-columns: 20px minmax(0, 1fr) 30px; gap: 8px; align-items: center; font: 600 12.5px var(--display); color: #14202b; }
.hjb-pk .n { display: grid; gap: 3px; min-width: 0; } .hjb-pk .n > span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.hjb-pk .n > span small { margin-left: 4px; color: #2e7d4f; font: 700 10.5px var(--display); }
.hjb-pk .n > i { height: 8px; background: #12263a; display: block; position: relative; transform-origin: left; }
.hjb-pk .n > i u { position: absolute; right: 0; top: 0; bottom: 0; background: #f0b23e; }
.hjb-pk em { font: 400 21px var(--titular, var(--display)); font-style: normal; text-align: right; color: #12263a; }
/* quién sube y quién baja */
.hjb-sl { position: relative; }
.hjb-sl svg { position: absolute; top: 0; left: 12%; width: 25%; height: 100%; overflow: visible; }
.hjb-sl line { stroke-width: 2.2; } .hjb-sl line.up { stroke: #2e7d4f; } .hjb-sl line.dn { stroke: #c0392b; }
.hjb-sl .hd { position: absolute; top: 0; font: 700 9.5px var(--display); letter-spacing: .12em; text-transform: uppercase; color: #5a6673; }
.hjb-sl .l, .hjb-sl .r { position: absolute; transform: translateY(-50%); font: 600 12.5px var(--display); color: #14202b; }
.hjb-sl .l { left: 0; width: 10%; text-align: right; color: #5a6673; }
.hjb-sl .r { left: 40%; right: 0; display: flex; align-items: center; gap: 6px; min-width: 0; }
.hjb-sl .r em { width: 28px; font-style: normal; color: #5a6673; } .hjb-sl .r b { font: 600 12.5px var(--display); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; }
.hjb-sl .r i { font-style: normal; flex: none; } .hjb-sl .r i.up { color: #2e7d4f; } .hjb-sl .r i.dn { color: #c0392b; }
/* rachas */
.hjb-rr { display: grid; gap: 6px; }
.hjb-rr .r { display: grid; grid-template-columns: auto minmax(0, 1fr) auto; gap: 10px; align-items: center; padding: 7px 10px; background: #f1f4f8; }
.hjb-rr .r b { display: block; font: 700 13.5px var(--display); color: #14202b; } .hjb-rr .r small { display: block; margin: 1px 0 4px; font: 600 11.5px var(--display); color: #4d5864; }
.hjb-rr .r em { font: 400 26px/1 var(--titular, var(--display)); font-style: normal; color: #12263a; }
.fe-st-s.hjb a.hs-go { margin-top: 2px; }
@media (max-width: 560px) { .hjb-ph { background-size: var(--bsm, cover); background-position: var(--bpm, center); }
  .hjb-bd { padding-bottom: calc(74px + env(safe-area-inset-bottom, 0px)); } .fe-st-s.hjb h3 { font-size: 27px; } .hjb-sc em { font-size: 48px; } }
@media (max-height: 700px) { .hjb-ph { min-height: 210px; } .fe-st-s.hjb h3 { font-size: 25px; } }
/* movimiento: entra al abrir la pantalla (con transiciones, sin fijar estados que pisen el ratón) */
.fe-st-s.hjb :is(.hjb-ten > div, .hjb-cd-r, .hjb-mt .r, .hjb-rr .r, .hjb-late > div, .hjb-sl .r, .hjb-pk .r, .hjb-hb, .hjb-who span, .hjb-rs > div) { opacity: 0; transform: translateY(6px); }
.fe-st-s.hjb .hjb-tg { opacity: 0; transform: translateX(-50%) scale(.5); }
.fe-st-s.hjb.on :is(.hjb-ten > div, .hjb-cd-r, .hjb-mt .r, .hjb-rr .r, .hjb-late > div, .hjb-sl .r, .hjb-pk .r, .hjb-hb, .hjb-who span, .hjb-rs > div) { opacity: 1; transform: none;
  transition: opacity .4s ease calc(.2s + var(--i, 0) * 70ms), transform .45s cubic-bezier(.2,.8,.2,1) calc(.2s + var(--i, 0) * 70ms); }
.fe-st-s.hjb.on .hjb-cd .hjb-cd-r { transition-delay: calc(.35s + var(--i, 0) * 260ms); }
.fe-st-s.hjb.on .hjb-tg { opacity: 1; transform: translateX(-50%); transition: opacity .3s ease calc(.3s + var(--i, 0) * 120ms), transform .4s cubic-bezier(.2,.8,.2,1.4) calc(.3s + var(--i, 0) * 120ms); }
.fe-st-s.hjb .hjb-hist i { transform: scaleY(0); } .fe-st-s.hjb.on .hjb-hist i { transform: none; transition: transform .7s cubic-bezier(.2,.8,.2,1) calc(.2s + var(--i, 0) * 80ms); }
.fe-st-s.hjb :is(.hjb-pk .n > i, .hjb-hb .b i) { transform: scaleX(0); transform-origin: left; } .fe-st-s.hjb .hjb-hb .b i + i { transform-origin: right; }
.fe-st-s.hjb.on :is(.hjb-pk .n > i, .hjb-hb .b i) { transform: none; transition: transform .7s cubic-bezier(.2,.8,.2,1) calc(.3s + var(--i, 0) * 80ms); }
.fe-st-s.hjb .hjb-vt rect { transform: scaleY(0); transform-box: fill-box; transform-origin: bottom; } .fe-st-s.hjb .hjb-vt rect.n { transform-origin: top; }
.fe-st-s.hjb.on .hjb-vt rect { transform: none; transition: transform .5s cubic-bezier(.2,.8,.2,1) calc(.2s + var(--i, 0) * 45ms); }
.fe-st-s.hjb .hjb-sl line { opacity: 0; } .fe-st-s.hjb.on .hjb-sl line { opacity: 1; transition: opacity .6s ease calc(.25s + var(--i, 0) * 90ms); }
.fe-st-s.hjb .hjb-big { opacity: 0; transform: translateX(30px); } .fe-st-s.hjb.on .hjb-big { opacity: 1; transform: none; transition: opacity .8s ease .1s, transform .9s cubic-bezier(.2,.8,.2,1) .1s; }
@media (prefers-reduced-motion: reduce) {
  .fe-st-s.hjb :is(.hjb-ten > div, .hjb-cd-r, .hjb-mt .r, .hjb-rr .r, .hjb-late > div, .hjb-sl .r, .hjb-pk .r, .hjb-hb, .hjb-who span, .hjb-rs > div, .hjb-big, .hjb-sl line) { opacity: 1; transform: none; }
  .fe-st-s.hjb .hjb-tg { opacity: 1; transform: translateX(-50%); }
  .fe-st-s.hjb :is(.hjb-hist i, .hjb-pk .n > i, .hjb-hb .b i, .hjb-vt rect) { transform: none; }
}
/* 18/12/2026 · «Estadio XL»: la foto del estadio de fondo en cada pantalla, titular grande con su final en ámbar y la marca */
.fe-st-ph > .fe-st-s.xl.ft { background-image: linear-gradient(180deg, rgba(8,20,34,.8) 0%, rgba(8,20,34,.74) 22%, rgba(8,20,34,.3) 33%, rgba(8,20,34,.62) 44%, #0a1928 58%, #0a1928 100%), var(--ft);
  background-size: auto, var(--bsm, cover); background-position: 0 0, var(--bpm, center); background-repeat: no-repeat; background-color: #0a1928; }
.fe-st-s.xl h5 { color: #ffd28a; text-shadow: 0 1px 6px rgba(0,0,0,.6); }
.fe-st-s.xl h3 { font: 400 50px/.92 'Anton', var(--titular, var(--display)); text-transform: uppercase; letter-spacing: .005em; margin: 4px 0 10px;
  text-shadow: 0 4px 24px rgba(0,0,0,.45); overflow-wrap: anywhere; }
.fe-st-s.xl h3 em { font-style: normal; color: #f0b23e; }
.fe-st-s.xl > h3 + * { margin-top: auto; }
.fe-st-s.xl > h3 + .hs-sub + * { margin-top: auto; }
.fe-st-s.xl > h3 + .hs-sub { margin-top: 0; }
.fe-st-s.xl p.fe-st-n { margin-top: 10px; }
.fe-st-s.xl .hs-sub { margin: 0 0 12px; font: 500 15px/1.35 var(--display); color: #e3e9ef; text-shadow: 0 1px 8px rgba(0,0,0,.6); max-width: 300px; }
.fe-st-s.xl.hs-cov { justify-content: flex-start; }
.fe-st-s.xl.hs-cov h5 { position: static; font-size: 11px; color: #ffd28a; }
.fe-st-s.xl.hs-cov .hs-cv { margin-bottom: 14px; }
.fe-st-s.xl .hs-leg { margin: 10px 0 0; font: 600 10.5px var(--display); letter-spacing: .06em; color: rgba(255,255,255,.72); text-align: left; }
.hs-mk { display: flex; align-items: center; gap: 8px; margin-top: 14px; color: #fff; flex: none; }
.hs-mk-i { width: 30px; height: 27px; } .hs-mk b { font: 400 17px/1 'Bebas Neue', 'Anton', sans-serif; letter-spacing: .06em; } .hs-mk em { font-style: normal; color: #f0b23e; }
@media (max-width: 560px) { .fe-st-s.xl h3 { font-size: 44px; } }
@media (max-height: 700px) { .fe-st-s.xl h3 { font-size: 38px; } }
/* 32 · cómo marca (plegado) */
details.fe-cmj > summary { list-style: none; cursor: pointer; border-bottom: 0; padding-bottom: 0; }
details.fe-cmj > summary::-webkit-details-marker { display: none; }
details.fe-cmj[open] > summary { border-bottom: 1px solid var(--line); padding-bottom: 12px; }
details.fe-cmj > summary small { font: 500 13px var(--display); color: var(--muted); white-space: nowrap; }
details.fe-cmj > summary .fe-tg { flex: none; display: inline-flex; align-items: center; gap: 6px; background: #12263a; color: #fff; font: 700 12px var(--display);
  letter-spacing: .06em; text-transform: uppercase; padding: 7px 12px; transition: background-color .15s; }
details.fe-cmj > summary .fe-tg::after { content: ""; width: 7px; height: 7px; border-right: 2px solid #f0b23e; border-bottom: 2px solid #f0b23e; transform: rotate(45deg) translate(-2px, -2px); transition: transform .2s; }
details.fe-cmj[open] > summary .fe-tg::after { transform: rotate(-135deg) translate(-2px, -2px); }
details.fe-cmj > summary:hover .fe-tg { background: #1b3550; }
.fe-gb { display: grid; gap: 14px; }
@media (min-width: 900px) {   /* en ancho, las tres barras una al lado de otra y los pases debajo */
  .fe-gb { grid-template-columns: repeat(3, minmax(0, 1fr)); column-gap: 32px; } .fe-gb > div:nth-child(4) { grid-column: 1 / -1; }
}
.fe-gb h4 { margin: 0 0 6px; font: 700 11.5px var(--display); letter-spacing: .08em; text-transform: uppercase; color: var(--muted); }
.fe-gb-r { display: grid; grid-template-columns: minmax(0, 130px) minmax(0, 1fr) 28px; gap: 8px; align-items: center; margin-bottom: 4px; font: 500 13px var(--display); }
.fe-gb-r .tr { height: 14px; background: #eef2f6; position: relative; } .fe-gb-r .tr u { position: absolute; inset: 0 auto 0 0; background: #12263a; transform-origin: left; }
.fe-gb-r em { font: 400 16px var(--titular, var(--display)); font-style: normal; color: #12263a; text-align: right; }
.fe-pas { display: flex; flex-wrap: wrap; gap: 8px; } .fe-pas > span { background: var(--surface-2, #f1f4f8); padding: 6px 10px; font: 500 13px var(--display); }
.fe-pas b { font: 400 16px var(--titular, var(--display)); color: #12263a; margin-left: 6px; }
.fe-pas a.pl { color: inherit; text-decoration: none; }
/* 44 · comparar con otro jugador */
.fe-pk { display: grid; grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr); gap: 10px; align-items: center; margin-bottom: 10px; }
.fe-pk > span { font: 400 20px var(--titular, var(--display)); color: #12263a; box-shadow: inset 0 -3px 0 #f0b23e; padding: 0 2px; }
.fe-pk-a { font: 600 13.5px var(--display); padding: 9px 10px; background: var(--surface-2, #f1f4f8); color: #12263a; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.fe-pk-b { position: relative; min-width: 0; }
.fe-pk-b input { width: 100%; font: 600 13.5px var(--display); padding: 9px 10px; border: 0; background: var(--surface-2, #f1f4f8); color: #12263a; box-shadow: inset 0 -2px 0 #12263a; outline: none; }
.fe-pk-b input:focus { box-shadow: inset 0 -3px 0 #f0b23e; }
.fe-sug { position: absolute; left: 0; right: 0; top: 100%; z-index: 20; background: #fff; box-shadow: 0 14px 30px -12px rgba(18,38,58,.5); max-height: 320px; overflow-y: auto; }
.fe-sug[hidden] { display: none; }
.fe-sug button { display: grid; grid-template-columns: 22px minmax(0, 1fr) auto; gap: 8px; align-items: center; width: 100%; padding: 8px 10px; border: 0; background: #fff;
  text-align: left; cursor: pointer; font: 600 13px var(--display); color: var(--fg); box-shadow: 0 1px 0 var(--line); }
.fe-sug button small { font: 600 11.5px var(--display); color: var(--muted); }
.fe-sug button:hover, .fe-sug button.sel { background: var(--surface-2, #f1f4f8); }
.fe-sug p { margin: 0; padding: 10px; font: 500 13px var(--display); color: var(--muted); }
.fe-chips { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; margin-bottom: 14px; font: 600 12px var(--display); color: var(--muted); }
.fe-chips button { font: 700 12px var(--display); border: 0; padding: 6px 10px; background: var(--surface-2, #f1f4f8); color: #12263a; cursor: pointer; transition: transform .15s, box-shadow .15s; }
.fe-chips button:hover { transform: translateY(-1px); box-shadow: 0 6px 12px -8px rgba(18,38,58,.6); }
.fe-chips button.on { background: #12263a; color: #fff; box-shadow: inset 0 -3px 0 #f0b23e; }
.fe-vs-h { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-bottom: 10px; }
.fe-vs-h > div { display: flex; align-items: center; gap: 8px; font: 600 14px var(--display); min-width: 0; } .fe-vs-h > div:last-child { justify-content: flex-end; text-align: right; }
.fe-vs-h small { display: block; font: 600 11.5px var(--display); color: var(--muted); }
.fe-vs-h small .cr { vertical-align: -3px; margin-right: 4px; }
.fe-sil { position: relative; flex: none; width: 46px; height: 52px; display: grid; place-items: end center; background: var(--surface-2, #f1f4f8); border-radius: 4px; overflow: hidden; }
.fe-sil svg { width: 38px; height: 44px; fill: var(--k); stroke: #12263a; stroke-width: 1.2; }
.fe-sil > small { position: absolute; top: 3px; right: 3px; font: 700 9px/1 var(--display) !important; letter-spacing: .04em; color: #12263a !important; background: #f0b23e; padding: 2px 3px; border-radius: 2px; }
.fe-vs-h > div:last-child .fe-sil > small { right: auto; left: 3px; }
.fe-vs-h a { color: inherit; text-decoration: none; border-radius: 3px; transition: background-color .15s, box-shadow .15s; }
.fe-vs-h a:hover { background: rgba(18,38,58,.09); box-shadow: 0 0 0 3px rgba(18,38,58,.09); }
.fe-vs { display: grid; gap: 8px; }
.fe-vs-r { display: grid; grid-template-columns: 56px minmax(0, 1fr) 108px minmax(0, 1fr) 56px; gap: 8px; align-items: center; }
.fe-vs-r b { font: 400 19px var(--titular, var(--display)); color: #12263a; font-weight: 400; white-space: nowrap; } .fe-vs-r b.l { text-align: right; }
.fe-vs-r b.gana { box-shadow: inset 0 -3px 0 #f0b23e; }
.fe-vs-r small { font: 700 10.5px var(--display); letter-spacing: .06em; text-transform: uppercase; color: var(--muted); text-align: center; }
.fe-vs-r .tr { height: 14px; position: relative; background: #eef2f6; overflow: hidden; } .fe-vs-r .tr u { position: absolute; top: 0; bottom: 0; width: 0; transition: width .6s cubic-bezier(.3,.8,.3,1); }
.fe-vs-r .tr.l u { left: 0; background: #12263a; } .fe-vs-r .tr.r u { right: 0; background: #f0b23e; }   /* 19/12/2026: cada barra sale de su borde exterior, junto a su cifra, y crece hacia el centro */
.fe-vs-r .tr.l::before, .fe-vs-r .tr.r::before { content: ""; position: absolute; top: 0; bottom: 0; width: 2px; z-index: 1; } .fe-vs-r .tr.l::before { left: 0; background: #12263a; } .fe-vs-r .tr.r::before { right: 0; background: #f0b23e; }
@media (max-width: 560px) { .fe-vs-r { grid-template-columns: 44px minmax(0, 1fr) 80px minmax(0, 1fr) 44px; gap: 5px; } .fe-vs-r b { font-size: 16px; }
  .fe-vs-r small { font-size: 9.5px; letter-spacing: .02em; } .fe-vs-h > div { font-size: 12.5px; } .fe-vs-h .cr { --s: 34px !important; } }
/* movimiento: solo si el navegador no pide quietud; con backwards, nunca both */
@media (prefers-reduced-motion: no-preference) {
  .fe-w:not(.fe-on) .fe-cm-b .f, .fe-w:not(.fe-on) .fe-cm-b .c, svg.fe-w:not(.fe-on) circle[class^='d-'] { opacity: 0; }
  .fe-on .fe-cm-b .f { animation: fe-growy .9s cubic-bezier(.3,.8,.3,1) backwards; transform-origin: bottom; animation-delay: calc(var(--k, 0) * 70ms); }
  .fe-on .fe-cm-b .c { animation: fe-growy .9s cubic-bezier(.3,.8,.3,1) backwards; transform-origin: top; animation-delay: calc(var(--k, 0) * 70ms + .15s); }
  .fe-cm-c:nth-child(2) { --k: 1; } .fe-cm-c:nth-child(3) { --k: 2; } .fe-cm-c:nth-child(4) { --k: 3; } .fe-cm-c:nth-child(5) { --k: 4; } .fe-cm-c:nth-child(6) { --k: 5; }
  svg.fe-on circle[class^='d-'] { animation: fe-pop .4s cubic-bezier(.3,1.6,.5,1) backwards; animation-delay: calc(var(--i, 0) * 22ms + .15s); }
  .fe-tira > div { animation: fe-up .45s cubic-bezier(.2,.7,.2,1) backwards; animation-delay: calc(var(--i, 0) * 70ms + .2s); }
  .fe-st-btn { animation: fe-up .45s cubic-bezier(.2,.7,.2,1) backwards .5s; }
  section.fe-cm-sec details[open] .fe-gb-r .tr u { animation: fe-grow .8s cubic-bezier(.3,.8,.3,1) backwards .1s; }
  section.fe-cm-sec details[open] .fe-gb > div { animation: fe-up .4s ease backwards; }
}
@keyframes fe-growy { from { transform: scaleY(0); } }
@keyframes fe-grow { from { transform: scaleX(0); } }
@keyframes fe-pop { from { opacity: 0; transform: scale(0); } }
@keyframes fe-up { from { opacity: 0; transform: translateY(10px); } }
"""


JS = r"""<script>
(function(){ /* 49 · la línea del partido: burbuja con quién al tocar o pasar por un icono (fichas montadas al abrirlas: escucha en el documento) */
  function quita(){ var o=document.querySelector('.lp-bb'); if(o) o.remove(); }
  function pon(t){ quita(); var lp=t.closest('.lp'); if(!lp) return; var b=document.createElement('div'); b.className='lp-bb';
    b.textContent=t.getAttribute('data-t'); lp.appendChild(b); var r=lp.getBoundingClientRect(), q=t.getBoundingClientRect();
    var x=q.left+q.width/2-r.left, w=b.offsetWidth; b.style.left=Math.max(0,Math.min(r.width-w,x-w/2))+'px';
    var y=q.top-r.top-b.offsetHeight-8; if(y<0) y=q.bottom-r.top+8; b.style.top=y+'px'; }
  document.addEventListener('click',function(ev){ var t=ev.target.closest && ev.target.closest('.lp [data-t]'); if(t) pon(t); else quita(); });
  document.addEventListener('keydown',function(ev){ var t=ev.target.closest && ev.target.closest('.lp [data-t]'); if(t && (ev.key==='Enter'||ev.key===' ')){ ev.preventDefault(); pon(t); } else if(ev.key==='Escape') quita(); });
  if(window.matchMedia && matchMedia('(hover: hover)').matches){
    document.addEventListener('mouseover',function(ev){ var t=ev.target.closest && ev.target.closest('.lp [data-t]'); if(t) pon(t); });
    document.addEventListener('mouseout',function(ev){ var t=ev.target.closest && ev.target.closest('.lp [data-t]'); if(t && !t.contains(ev.relatedTarget)) quita(); });
  }
})();

(() => {
  // fichas_extra.py: animaciones al llegar a cada bloque, la carrera de tiros, las historias de la previa y los bloques
  // nuevos de la ficha de jugador (cómo marca, mapa de tiros y comparador)
  const RM = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const IO = 'IntersectionObserver' in window && !RM;
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const mil = n => String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, '.');
  const coma = (v, d = 1) => v.toFixed(d).replace('.', ',');
  const cr = (c, s) => c ? `<i class="cr crx crx-${c}" style="--s:${s}px" aria-hidden="true"></i>` : '';
  const norm = s => String(s).normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();

  // ---------- 17 · carrera de tiros: enseña el final y solo se reproduce al pulsar «Reproducir», una vez; nunca sola ni en bucle
  function carrera(el) {
    if (el.feRt) return el.feRt;
    const G = JSON.parse(el.dataset.g || '[]'), x0 = +el.dataset.x0, xw = +el.dataset.xw, X = m => x0 + m * xw;
    const rect = el.querySelector('.fe-rt-cr'), hd = el.querySelector('.fe-rt-hd'), mk = el.querySelector('.mk strong'), mn = el.querySelector('.mk small');
    const gls = [...el.querySelectorAll('.fe-gl')];
    let raf = 0, last = '';
    function at(m) {
      rect.setAttribute('width', X(m)); hd.setAttribute('x1', X(m)); hd.setAttribute('x2', X(m)); hd.style.opacity = m >= 96 || m <= 0 ? 0 : 1;
      let h = 0, a = 0; G.forEach(q => { if (q[0] <= m) q[1] === 'h' ? h++ : a++; });
      gls.forEach(c => c.classList.toggle('off', +c.dataset.m > m));
      const s = `${h}<i>-</i>${a}`;
      if (s !== last) { mk.innerHTML = s; mk.classList.remove('fe-bump'); void mk.offsetWidth; if (last && m > 0) mk.classList.add('fe-bump'); last = s; }
      mn.textContent = m >= 96 ? 'FINAL' : Math.min(90, Math.floor(m) + (m > 0 ? 1 : 0)) + "'";
    }
    function play() {
      cancelAnimationFrame(raf); last = '';
      if (RM) { at(96); return; }
      const t0 = performance.now(), dur = 7000;
      const step = now => { const k = Math.min(1, (now - t0) / dur); at(96 * k); if (k < 1) raf = requestAnimationFrame(step); };
      raf = requestAnimationFrame(step);
    }
    const b = el.querySelector('.fe-rt-p'); if (b) b.addEventListener('click', play);
    return (el.feRt = {at, play});
  }

  // ---------- bloques que se animan al aparecer (barras, puntos, carrera)
  const io = IO ? new IntersectionObserver(es => es.forEach(en => {
    if (!en.isIntersecting) return;
    io.unobserve(en.target); en.target.classList.add('fe-on');
  }), {threshold: .35}) : null;
  function vigila(root) {
    root.querySelectorAll('.fe-v').forEach(el => {
      if (el.classList.contains('fe-w')) return;
      el.classList.add('fe-w');
      if (el.classList.contains('fe-rt')) carrera(el).at(96);   // se ve el partido entero hasta que se pulsa el botón
      if (io) io.observe(el); else el.classList.add('fe-on');
    });
  }

  // ---------- 46 · la previa en historias: solo se abre con el botón; se cierra con la ×, con Escape o tocando fuera
  const DUR = 6500;   // 13/12/2026: las pantallas llevan gráficos; se les da algo más de tiempo
  let abierta = null;
  function historias(btn) {
    const ov = document.getElementById(btn.dataset.feSt); if (!ov) return;
    if (ov.parentNode !== document.body) document.body.appendChild(ov);
    const S = [...ov.querySelectorAll('.fe-st-ph > .fe-st-s')], bars = [...ov.querySelectorAll('.fe-st-bar i')];
    let k = 0, tm = 0;
    // 19/12/2026 · pausa: a mano (botón o espacio, se queda al cambiar de pantalla), mantener apretado (móvil y ratón, solo mientras
    // se aprieta) y pestaña oculta. El avance es un setTimeout y la barra una animación CSS: se guarda el tiempo que falta y se
    // congela la animación con la clase hs-pausa.
    let man = false, mant = false, oc = document.hidden, par = false, resta = DUR, t0 = 0, supr = false, hold = 0, pulsa = false;
    const ph = ov.querySelector('.fe-st-ph');
    let pa = ov.querySelector('.fe-st-pa');
    if (!pa) { pa = document.createElement('button'); pa.type = 'button'; pa.className = 'fe-st-pa';
      pa.innerHTML = "<svg class='p1' viewBox='0 0 24 24' aria-hidden='true'><rect x='5' y='3.5' width='5' height='17' rx='1'/><rect x='14' y='3.5' width='5' height='17' rx='1'/></svg>"
        + "<svg class='p2' viewBox='0 0 24 24' aria-hidden='true'><path d='M7 3.8v16.4L20.5 12z'/></svg>";
      ph.appendChild(pa); }
    const pausado = () => man || mant || oc;
    function ui() {
      ov.classList.toggle('hs-man', man); ov.classList.toggle('hs-mant', mant); ov.classList.toggle('hs-pausa', par);
      pa.setAttribute('aria-label', man ? 'Seguir' : 'Pausar'); pa.setAttribute('aria-pressed', man ? 'true' : 'false');
    }
    function sync() {
      const p = pausado();
      if (p !== par) {
        par = p;
        if (p) { clearTimeout(tm); resta = Math.max(0, resta - (performance.now() - t0)); }
        else if (!RM && k < S.length - 1) { t0 = performance.now(); tm = setTimeout(() => ve(k + 1), resta); }
      }
      ui();
    }
    function suelta() {
      document.removeEventListener('pointerup', suelta, true); document.removeEventListener('pointercancel', cancela, true);
      clearTimeout(hold); pulsa = false;
      if (mant) { mant = false; supr = true; setTimeout(() => { supr = false; }, 80); sync(); }
    }
    function cancela() { document.removeEventListener('pointerup', suelta, true); document.removeEventListener('pointercancel', cancela, true);
      clearTimeout(hold); pulsa = false; if (mant) { mant = false; sync(); } }
    ph.onpointerdown = ev => {
      if ((ev.pointerType === 'mouse' && ev.button !== 0) || (ev.target.closest && ev.target.closest('.fe-st-x, .fe-st-pa'))) return;
      pulsa = true; clearTimeout(hold);
      hold = setTimeout(() => { if (pulsa) { mant = true; sync(); } }, 220);
      document.addEventListener('pointerup', suelta, true); document.addEventListener('pointercancel', cancela, true);
    };
    ph.addEventListener('click', ev => { if (supr) { supr = false; ev.stopPropagation(); ev.preventDefault(); } }, true);
    ph.oncontextmenu = ev => { if (mant || pulsa) ev.preventDefault(); };
    pa.onclick = () => { man = !man; sync(); };
    function visib() { oc = document.hidden; sync(); }
    document.addEventListener('visibilitychange', visib);
    // 47 · en el ordenador (900 px o más), la anterior y la siguiente a los lados, pequeñas y apagadas; se pulsan para pasar
    // (14/12/2026). Son copias quietas de la pantalla, sin enlaces activos; en el móvil no salen (CSS).
    let nb = [...ov.querySelectorAll(':scope > .fe-st-nb')];
    if (!nb.length) nb = [-1, 1].map(d => {
      const x = document.createElement('div'); x.className = 'fe-st-nb'; x.dataset.d = d; x.hidden = true;
      x.setAttribute('role', 'button'); x.setAttribute('aria-label', d < 0 ? 'Historia anterior' : 'Historia siguiente');
      x.innerHTML = "<div class='fe-st-nbi' inert aria-hidden='true'></div>"; ov.appendChild(x); return x; });
    nb.forEach(x => { x.onclick = ev => { ev.stopPropagation(); ve(k + +x.dataset.d); }; });
    function vecinas() {
      nb.forEach(x => { const s = S[k + +x.dataset.d], i = x.firstElementChild; x.hidden = !s; i.textContent = '';
        if (s) { const c = s.cloneNode(true); c.classList.remove('pr-cara'); c.style.transform = c.style.opacity = c.style.transition = ''; c.classList.add('on'); c.removeAttribute('aria-hidden'); i.appendChild(c); } });
    }
    const cubo = window.LabCubo ? window.LabCubo(ov, S) : null;   // 25/12/2026: las historias en un cubo (futbol/premium.py)
    function ve(n) {
      k = Math.max(0, Math.min(S.length - 1, n)); clearTimeout(tm); if (cubo) cubo.va(k); mant = false; resta = DUR; t0 = performance.now(); par = pausado();
      ui();   // la clase hs-pausa va antes de arrancar la barra: la pantalla nueva empieza quieta si la pausa era a mano
      S.forEach((s, i) => { s.classList.toggle('on', i === k || !!cubo && cubo.on(i)); s.setAttribute('aria-hidden', i === k ? 'false' : 'true'); });
      bars.forEach((b, i) => { b.className = i < k ? 'done' : ''; b.style.setProperty('--dur', DUR + 'ms'); void b.offsetWidth;
                               if (i === k) b.className = RM ? 'done' : 'now'; });
      if (!RM && !par && k < S.length - 1) tm = setTimeout(() => ve(k + 1), DUR);      // pasan solas, hasta la última (sin volver a empezar)
      fl.forEach(b => { b.disabled = +b.dataset.d < 0 ? k === 0 : k === S.length - 1; });
      vecinas();
    }
    const fl = [...ov.querySelectorAll('.fe-st-fl')];
    if (cubo) cubo.api = {k: () => k, ve, pausa: v => { mant = v; sync(); }};
    fl.forEach(b => { b.onclick = () => ve(k + +b.dataset.d); });
    function cierra() {
      clearTimeout(tm); clearTimeout(hold); ov.hidden = true; document.documentElement.classList.remove('fe-st-on');
      document.removeEventListener('visibilitychange', visib); document.removeEventListener('keyup', teclaUp, true);
      document.removeEventListener('pointerup', suelta, true); document.removeEventListener('pointercancel', cancela, true);
      ov.classList.remove('hs-pausa', 'hs-man', 'hs-mant');
      document.removeEventListener('keydown', tecla, true); abierta = null; btn.focus({preventScroll: true});
    }
    function teclaUp(ev) { if (ev.key === ' ') { ev.preventDefault(); ev.stopPropagation(); } }   // que el espacio no pulse el botón enfocado (la ×)
    function tecla(ev) {
      if (ev.key === ' ' || ev.code === 'Space') { ev.preventDefault(); ev.stopPropagation(); if (!ev.repeat) { man = !man; sync(); } }
      else if (ev.key === 'Escape') { ev.preventDefault(); ev.stopPropagation(); cierra(); }
      else if (ev.key === 'ArrowRight') ve(k + 1);
      else if (ev.key === 'ArrowLeft') ve(k - 1);
    }
    const [ant, sig] = ov.querySelectorAll('.fe-st-tap button');
    ant.onclick = () => ve(k - 1);
    sig.onclick = () => (k === S.length - 1 ? cierra() : ve(k + 1));
    ov.querySelector('.fe-st-x').onclick = cierra;
    ov.onclick = ev => { if (ev.target === ov) cierra(); };
    ov.querySelectorAll('a').forEach(a => a.addEventListener('click', () => cierra()));
    ov.querySelectorAll('.hs-go[data-ft]').forEach(b => { b.onclick = () => {      // «Ver las apuestas»: cierra y abre esa pestaña
      cierra(); const sec = document.getElementById(b.dataset.sid);
      const t = sec && sec.querySelector('.fnav [data-ft="' + b.dataset.ft + '"]'); if (t) { t.click(); t.scrollIntoView({block: 'start'}); } }; });
    ov.hidden = false; document.documentElement.classList.add('fe-st-on');
    document.addEventListener('keydown', tecla, true); document.addEventListener('keyup', teclaUp, true);
    abierta = cierra;
    man = false; mant = false; oc = document.hidden;
    ve(0); ov.querySelector('.fe-st-x').focus({preventScroll: true});
  }
  document.addEventListener('click', ev => { const b = ev.target.closest && ev.target.closest('.fe-st-btn'); if (b) historias(b); });
  addEventListener('hashchange', () => { if (abierta) abierta(); });

  // ---------- ficha de jugador
  const N = {izquierda: 'Pierna izquierda', derecha: 'Pierna derecha', cabeza: 'Cabeza', otra: 'Otra',
    juego: 'Jugada', contraataque: 'Contraataque', corner: 'Córner', balon_parado: 'Balón parado', penalti: 'Penalti',
    area_pequena: 'Área pequeña', area_centro: 'Área, centro', area_lado: 'Área, lados', fuera_area: 'Fuera del área', angulo: 'Ángulo', lejos: 'Desde lejos'};
  function comoMarca(G) {
    const grupo = (k, t) => { const c = {}; G.forEach(g => c[g[k]] = (c[g[k]] || 0) + 1); const mx = Math.max(...Object.values(c));
      return `<div><h4>${t}</h4>` + Object.entries(c).sort((a, b) => b[1] - a[1]).map(([v, n]) =>
        `<div class="fe-gb-r"><span>${esc(N[v] || v)}</span><span class="tr"><u style="width:${(100 * n / mx).toFixed(1)}%"></u></span><em>${n}</em></div>`).join('') + '</div>'; };
    const pas = {}; G.forEach(g => { if (g[5]) { const p = pas[g[5]] || (pas[g[5]] = [0, g[6]]); p[0]++; } });
    const top = Object.entries(pas).sort((a, b) => b[1][0] - a[1][0]).slice(0, 4);
    const nm = (n, id) => id ? `<a class="pl" href="#j/${esc(id)}">${esc(n)}</a>` : esc(n);
    // la línea que se ve sin abrir (C25, 20/12/2026): lo que más repite en cuanto a con qué y de qué jugada
    const cima = k => { const c = {}; G.forEach(g => c[g[k]] = (c[g[k]] || 0) + 1); const t = Object.entries(c).sort((a, b) => b[1] - a[1])[0]; return t ? t : null; };
    const CON = {izquierda: 'con la pierna izquierda', derecha: 'con la pierna derecha', cabeza: 'de cabeza', otra: 'de otra forma'};
    const JUG = {juego: 'en jugada', contraataque: 'al contraataque', corner: 'tras un córner', balon_parado: 'a balón parado', penalti: 'de penalti'};
    const c1 = cima(2), c2 = cima(3), n = G.length;
    const L9 = ['', 'uno', 'dos', 'tres', 'cuatro', 'cinco', 'seis', 'siete', 'ocho', 'nueve'];   // del uno al nueve, en letra (21/12/2026)
    const l9 = k => k >= 1 && k <= 9 ? L9[k] : k;
    const num = (k, txt) => k === n && n > 1 ? `todos ${txt}` : `${l9(k)} ${txt}`;
    const res = n === 1 ? `Su gol: ${[CON[c1 && c1[0]], JUG[c2 && c2[0]]].filter(Boolean).join(', ')}.`
      : `Sus ${l9(n)} goles: ${[c1 && CON[c1[0]] ? num(c1[1], CON[c1[0]]) : '', c2 && JUG[c2[0]] ? num(c2[1], JUG[c2[0]]) : ''].filter(Boolean).join(' y ')}.`;
    return `<section class="axc fe-cm-sec"><header class="axc-h"><h3>Cómo marca</h3></header><p class="pl-res">${esc(res)}</p><details class="pl-dd pl-s"><summary>Ver cómo marca</summary><div class="pl-in">
      <div class="fe-gb">${grupo(2, 'Con qué')}${grupo(3, 'De qué jugada')}${grupo(4, 'Desde dónde')}
      ${top.length ? `<div><h4>Quién le da los pases de gol</h4><div class="fe-pas">${top.map(([n, [k, id]]) => `<span>${nm(n, id)}<b>${k}</b></span>`).join('')}</div></div>` : ''}</div>
      <p class="note">Goles de Liga de esta temporada.</p></div></details></section>`;
  }
  const EST = {g: 2.1, p: 1.4, f: 1.2, b: 1.1};
  function mapaTiros(T) {
    const a = (100 - 84.3) * 1.2, p = (100 - 94.8) * 1.2, s = (100 - 88.6) * 1.2;
    const campo = `<rect class="lin" x="0.5" y="0.5" width="99" height="59"/><rect class="lin" x="20.4" y="0.5" width="59.2" height="${a}"/><rect class="lin" x="36.8" y="0.5" width="26.4" height="${p}"/>`
      + `<circle class="lin" cx="50" cy="${s}" r=".5"/><path class="lin" d="M41 ${a} A9 9 0 0 0 59 ${a}"/><path class="lin" d="M38 60 A12 12 0 0 1 62 60"/>`;
    const D = T.filter(t => t[0] >= 50).sort((x, y) => (x[2] === 'g') - (y[2] === 'g')), n = Math.max(1, D.length);
    const dots = D.map((t, i) => { const k = EST[t[2]] ? t[2] : 'f';
      return `<circle class="d-${k}" style="--i:${Math.round(60 * i / n)}" cx="${t[1]}" cy="${((100 - t[0]) * 1.2).toFixed(1)}" r="${EST[k]}"${k === 'g' && t[3] ? ` data-g="${esc(t[3])}"` : ''}/>`; }).join('');
    const tot = T.length, gol = T.filter(t => t[2] === 'g').length, pal = gol + T.filter(t => t[2] === 'p').length, lejos = T.length - D.length;
    return `<section class="axc"><header class="axc-h"><h3>Mapa de tiros</h3></header><div class="fe-mt">
      <div class="fe-mt-s"><span><b>${mil(tot)}</b>${tot === 1 ? 'tiro' : 'tiros'}</span><span><b>${gol}</b>${gol === 1 ? 'gol' : 'goles'}</span><span><b>${pal}</b>entre los palos</span><span><b>${Math.round(100 * gol / tot)} %</b>${tot === 1 ? 'acaba' : 'acaban'} en gol</span></div>
      <svg class="fe-v" viewBox="0 0 100 60" role="img" aria-label="Mapa de sus ${tot} ${tot === 1 ? 'tiro' : 'tiros'}: ${gol} ${gol === 1 ? 'gol' : 'goles'}">${campo}${dots}</svg>
      <div class="fe-mt-k"><span><i style="background:#f0b23e"></i>Gol</span><span><i style="background:#fff;box-shadow:0 0 0 1px #9aa"></i>A puerta</span><span><i style="background:#7fa08a"></i>Fuera o al palo</span><span><i style="background:#3d5a48"></i>Bloqueado</span></div>
      <p class="note">Cada punto, uno de sus tiros de Liga de esta temporada.${gol ? ' Pasa el ratón o toca un gol para ver cómo fue.' : ''}${lejos ? (lejos === 1 ? ' El tiro desde su propio campo no se dibuja.' : ` Los ${lejos} tiros desde su propio campo no se dibujan.`) : ''}</p></div></section>`;
  }
  // 13 · la tarjeta de cada gol: sale al pasar el ratón cerca de un punto ámbar o al tocarlo (pedida el 10/12/2026)
  const CU = {derecha: 'con la derecha', izquierda: 'con la izquierda', cabeza: 'de cabeza'};
  const SI = {juego: 'en jugada', contraataque: 'al contraataque', corner: 'tras un córner', balon_parado: 'a balón parado'};
  let tip = null, golOn = null;
  const hay = id => window.LabSec && window.LabSec.hay ? window.LabSec.hay(id) : !!document.getElementById(id);   // ¿tiene ficha en el panel? (las fichas se montan al abrirlas)
  let tmrG = 0, golFija = false;   // la tarjeta se queda fija al pulsar la bola, hasta pulsar fuera o Esc
  document.addEventListener('pointerdown', ev => { if (golFija && !ev.target.closest('.fe-tip') && !ev.target.closest('.fe-mt svg')) quitaGol(); });
  document.addEventListener('keydown', ev => { if (ev.key === 'Escape' && golFija) quitaGol(); });
  const quitaGol = () => { clearTimeout(tmrG); golFija = false; if (golOn) { golOn.classList.remove('on'); golOn = null; } if (tip) tip.hidden = true; };
  const quitaGolLento = () => { if (golFija) return; clearTimeout(tmrG); tmrG = setTimeout(quitaGol, 300); };   // da tiempo a llegar a la tarjeta y pulsar el rival
  function ponGol(c) {
    clearTimeout(tmrG);
    if (c === golOn) return;
    quitaGol();
    const [j, m, riv, cu, si, as, rs, pm] = (c.dataset.g || '').split('|');
    const [psl, pid] = (pm || '~').split('~');
    const ph = !psl ? '' : hay(psl + '-final') ? '#' + psl + '-final' : hay(psl) ? '#' + psl : '#a/' + encodeURIComponent(pid);
    const rv = riv && rs && hay(rs) ? `<a class="jp-tl" href="#${esc(rs)}">${esc(riv)}</a>` : esc(riv);
    let como = si === 'penalti' ? 'de penalti' : [CU[cu], SI[si]].filter(Boolean).join(', ');
    como = como ? como[0].toUpperCase() + como.slice(1) : '';
    if (!tip) { tip = document.createElement('div'); tip.className = 'fe-tip'; tip.setAttribute('role', 'status'); document.body.appendChild(tip); tip.addEventListener('pointerenter', () => clearTimeout(tmrG)); tip.addEventListener('pointerleave', e => { if (e.pointerType === 'mouse') quitaGolLento(); }); }
    tip.innerHTML = `<small>Gol · minuto ${esc(m)}</small><b>${esc(j || ('Contra ' + riv))}</b>`
      + (j && riv ? `<span>Contra ${rv}</span>` : '') + (como ? `<span>${esc(como)}</span>` : '') + (as ? `<span>Pase de ${esc(as)}</span>` : '')
      + (ph ? `<a class="fe-go" href="${esc(ph)}">Ver el partido <i>→</i></a>` : '');
    tip.hidden = false; c.classList.add('on'); golOn = c;
    const r = c.getBoundingClientRect(), w = tip.offsetWidth, h = tip.offsetHeight;
    const x = Math.max(8, Math.min(innerWidth - w - 8, r.left + r.width / 2 - w / 2));
    const y = r.top - h - 10 >= 8 ? r.top - h - 10 : r.bottom + 10;
    tip.style.left = x + 'px'; tip.style.top = y + 'px';
  }
  function buscaGol(ev) {
    if (golFija && ev.type === 'pointermove') return;
    if (ev.target.closest && ev.target.closest('.fe-tip')) return clearTimeout(tmrG);
    const svg = ev.target.closest && ev.target.closest('.fe-mt svg');
    if (!svg) return ev.pointerType === 'mouse' && ev.type === 'pointermove' ? quitaGolLento() : quitaGol();
    const r = svg.getBoundingClientRect(); if (!r.width) return;
    const ux = (ev.clientX - r.left) / r.width * 100, uy = (ev.clientY - r.top) / r.height * 60;
    let mejor = null, d0 = ev.pointerType === 'mouse' ? 3.2 : 5.5;   // el dedo necesita más margen que el ratón
    svg.querySelectorAll('circle.d-g[data-g]').forEach(c => {
      const d = Math.hypot(c.cx.baseVal.value - ux, c.cy.baseVal.value - uy);
      if (d < d0) { d0 = d; mejor = c; }
    });
    if (mejor) { ponGol(mejor); if (ev.type === 'pointerdown') golFija = true; } else if (ev.type === 'pointerdown') quitaGol(); else quitaGolLento();
  }
  document.addEventListener('pointermove', ev => { if (ev.pointerType === 'mouse' && (golOn || ev.target.closest('.fe-mt svg'))) buscaGol(ev); });
  document.addEventListener('pointerdown', buscaGol);
  addEventListener('scroll', () => { if (golOn) quitaGol(); }, {passive: true});
  addEventListener('hashchange', quitaGol);

  // 44 · comparar con otro jugador: el de la ficha a la izquierda y el elegido a la derecha
  const FILAS = [['Goles', c => c[2], 0], ['Asistencias', c => c[3], 0], ['Goles cada 90', c => c[1] >= 270 ? 90 * c[2] / c[1] : null, 2],
                 ['Tiros', c => c[4], 0], ['A puerta', c => c[5], 0], ['Puntería', c => c[4] ? 100 * c[5] / c[4] : null, 0, ' %'], ['Minutos', c => c[1], 0]];
  const FILAS_GK = [['Paradas', (c, k) => k[0], 0], ['Goles encajados', (c, k) => k[1], 0, '', true],
                    ['Encajados cada 90', (c, k) => c[1] >= 270 ? 90 * k[1] / c[1] : null, 2, '', true],
                    ['Tiros parados', (c, k) => (k[0] + k[1]) ? 100 * k[0] / (k[0] + k[1]) : null, 0, ' %'], ['Porterías a cero', (c, k) => k[2], 0], ['Minutos', c => c[1], 0]];
  const LIN = {POR: 'Portero', DEF: 'Defensa', MED: 'Centrocampista', DEL: 'Delantero'};
  function linea(p) {   // como jugadores.linea
    const t = (p || '').toLowerCase();
    if (t.includes('porter')) return 'POR';
    if (['medio', 'mediapunta', 'centrocamp', 'interior', 'pivote'].some(k => t.includes(k))) return 'MED';
    if (['central', 'lateral', 'carrilero', 'defensa', 'líbero'].some(k => t.includes(k))) return 'DEF';
    if (['extremo', 'delanter', 'punta', 'ariete'].some(k => t.includes(k))) return 'DEL';
    return '';
  }
  function comparador(id, J, host, todos) {
    const box = host.querySelector('.fe-cp'); if (!box) return;
    const GK = !!J.fx.k;
    const pool = Object.entries(todos).filter(([i, x]) => i !== id && x.fx && x.fx.c && (GK ? !!x.fx.k : !x.fx.k) && x.fx.c[1] > 0);
    const ga = x => x.fx.c[2] + x.fx.c[3];
    // 25/12/2026: se propone a alguien del mismo puesto y con minutos parecidos; con menos de 270 minutos, a nadie
    const mio = J.fx.c[1], lejos = x => Math.abs(x.fx.c[1] - mio);
    const sug = mio < 270 ? [] : pool.filter(([, x]) => (GK || x.p === J.p) && x.fx.c[1] >= 270).sort((a, b) => lejos(a[1]) - lejos(b[1]) || ga(b[1]) - ga(a[1])).slice(0, 4);
    const inp = box.querySelector('input'), lst = box.querySelector('.fe-sug'), chips = box.querySelector('.fe-chips');
    chips.innerHTML = sug.length ? 'Por ejemplo:' + sug.map(([i, x]) => `<button type="button" data-id="${esc(i)}">${esc(x.n)}</button>`).join('') : '';
    function pinta(oid) {
      const O = todos[oid]; if (!O) return;
      inp.value = O.n; chips.querySelectorAll('button').forEach(b => b.classList.toggle('on', b.dataset.id === oid));
      const lado = (x, sl, der) => { const t = `${x.e} · ${x.fx.c[0]} ${x.fx.c[0] === 1 ? 'partido' : 'partidos'}`;
        // silueta con el color del club y la línea (idea 22 del 14/12/2026): el escudo, pequeño junto al equipo
        const ln = linea(x.p), sil = `<svg viewBox="0 0 40 46" aria-hidden="true"><circle cx="20" cy="11" r="8"/><path d="M4 46c0-12 6-20 16-20s16 8 16 20z"/></svg>${ln ? `<small>${ln}</small>` : ''}`;
        const nom = der ? `<a href="#j/${esc(sl)}">${esc(x.n)}</a>` : esc(x.n);
        const cre = x.s ? `<a class="fe-sil" style="--k:${esc(x.k || '#1b3550')}" href="#${esc(x.s)}" aria-label="${esc(x.e)}" title="${esc(LIN[ln] || x.e)}">${sil}</a>` : `<span class="fe-sil" style="--k:${esc(x.k || '#1b3550')}">${sil}</span>`;
        const eqn = x.s ? `<a class="jp-tl" href="#${esc(x.s)}">${esc(x.e)}</a>` : esc(x.e);
        const sm = `<small>${cr(x.c, 15)}${eqn} · ${x.fx.c[0]} ${x.fx.c[0] === 1 ? 'partido' : 'partidos'}</small>`;
        return der ? `<div><span>${nom}${sm}</span>${cre}</div>` : `<div>${cre}<span>${nom}${sm}</span></div>`; };
      box.querySelector('.fe-vs-h').innerHTML = lado(J, id, false) + lado(O, oid, true);
      const F = GK ? FILAS_GK : FILAS;
      box.querySelector('.fe-vs').innerHTML = F.map(([n, f, d, suf = '', menos]) => {
        const x = f(J.fx.c, J.fx.k || []), y = f(O.fx.c, O.fx.k || []);
        const ok = x != null && y != null, mx = Math.max(x || 0, y || 0) || 1;   // sin dato en un lado, la barra del otro se mide contra sí misma (antes salía al 4.000 %)
        const s = v => v == null ? '–' : (d ? coma(v, d) : mil(v)) + suf;
        const gx = ok && (menos ? x < y : x > y), gy = ok && (menos ? y < x : y > x);
        return `<div class="fe-vs-r"><b class="l${gx ? ' gana' : ''}">${s(x)}</b><span class="tr l"><u data-w="${x == null ? 0 : (100 * x / mx).toFixed(1)}"></u></span><small>${n}</small>`
             + `<span class="tr r"><u data-w="${y == null ? 0 : (100 * y / mx).toFixed(1)}"></u></span><b class="${gy ? 'gana' : ''}">${s(y)}</b></div>`; }).join('');
      requestAnimationFrame(() => requestAnimationFrame(() => box.querySelectorAll('.fe-vs u').forEach(u => { u.style.width = u.dataset.w + '%'; })));
      // la línea que se ve sin abrir: frente a quién está puesto ahora y en cuántas cifras es mejor (C25, 20/12/2026; redactada de nuevo el 21/12/2026)
      let gana = 0, tot = 0;
      F.forEach(([, f, , , menos]) => { const x = f(J.fx.c, J.fx.k || []), y = f(O.fx.c, O.fx.k || []); if (x == null || y == null) return; tot++; if (menos ? x < y : x > y) gana++; });
      const rs = box.querySelector('.fe-cp-res');
      if (rs && tot) {
        const NUM = ['ninguna', 'una', 'dos', 'tres', 'cuatro', 'cinco', 'seis', 'siete', 'ocho', 'nueve'];
        const num = n => n < 10 ? NUM[n] : String(n);
        const rival = `<a class="pl" href="#j/${esc(oid)}">${esc(O.n)}</a> (${esc(O.e)})`;
        const unica = tot === 1, todas = unica ? 'la única cifra' : `las ${num(tot)} cifras`;
        rs.innerHTML = gana === 0 ? `Ahora, frente a ${rival}, que va por delante en ${todas}. Elige otro jugador en el comparador.`
          : gana === tot ? `Ahora, frente a ${rival}: mejor en ${todas}.`
          : `Ahora, frente a ${rival}: mejor en ${num(gana)} de las ${num(tot)} cifras.`;
      }
    }
    let sel = -1;
    function busca() {
      const q = norm(inp.value.trim()); sel = -1;
      if (q.length < 2) { lst.hidden = true; return; }
      const r = pool.filter(([, x]) => norm(x.n).includes(q)).sort((a, b) => b[1].fx.c[1] - a[1].fx.c[1]).slice(0, 8);
      lst.innerHTML = r.length ? r.map(([i, x]) => `<button type="button" data-id="${esc(i)}">${cr(x.c, 20)}<span>${esc(x.n)}<br><small>${esc(x.e)}</small></span><small>${GK ? x.fx.k[2] + (x.fx.k[2] === 1 ? ' portería a cero' : ' porterías a cero') : x.fx.c[2] + (x.fx.c[2] === 1 ? ' gol · ' : ' goles · ') + x.fx.c[3] + ' asist.'}</small></button>`).join('')
                           : `<p>${GK ? 'Ningún portero' : 'Nadie'} con ese nombre esta temporada.</p>`;
      lst.hidden = false;
    }
    inp.addEventListener('input', busca);
    inp.addEventListener('focus', () => inp.select());
    inp.addEventListener('keydown', ev => {
      const its = [...lst.querySelectorAll('button')];
      if (ev.key === 'Escape') { lst.hidden = true; return; }
      if (!its.length || lst.hidden) return;
      if (ev.key === 'ArrowDown' || ev.key === 'ArrowUp') { ev.preventDefault(); sel = (sel + (ev.key === 'ArrowDown' ? 1 : -1) + its.length) % its.length; its.forEach((b, i) => b.classList.toggle('sel', i === sel)); }
      if (ev.key === 'Enter') { ev.preventDefault(); const b = its[Math.max(0, sel)]; if (b) { lst.hidden = true; pinta(b.dataset.id); } }
    });
    lst.addEventListener('mousedown', ev => ev.preventDefault());
    lst.addEventListener('click', ev => { const b = ev.target.closest('button'); if (b) { lst.hidden = true; pinta(b.dataset.id); } });
    inp.addEventListener('blur', () => setTimeout(() => { lst.hidden = true; }, 120));
    chips.addEventListener('click', ev => { const b = ev.target.closest('button'); if (b) pinta(b.dataset.id); });
    if (sug.length) pinta(sug[0][0]);
  }
  async function jugador(id, J, host, cargar) {
    const plegar = (sec, btn, res) => sec.replace(/<\/header>([\s\S]*)<\/section>\s*$/, (_, c) => `</header>${res ? `<p class="pl-res">${res}</p>` : ''}<details class="pl-dd pl-s"><summary>${btn}</summary><div class="pl-in">${c}</div></details></section>`);
    const ax = host.querySelector('.ax'), hero = ax && ax.querySelector('.ax-hero');
    const fx = J && J.fx; if (!hero || !fx) return;
    let h = '';
    if (fx.g && fx.g.length) h += comoMarca(fx.g);
    if (fx.t && fx.t.length >= 3) {
      const tt = fx.t.length, gg = fx.t.filter(t => t[2] === 'g').length;   // la línea que se ve sin abrir (C25, 20/12/2026)
      h += plegar(mapaTiros(fx.t), 'Ver el mapa de tiros', `${mil(tt)} ${tt === 1 ? 'tiro' : 'tiros'}, ${gg} ${gg === 1 ? 'gol' : 'goles'}; el ${Math.round(100 * gg / tt)} % acaba en gol.`);
      // 17/12/2026: en la ficha de jugador también se compara con otro jugador (el mapa C de Equipos); hasta que llegan los
      // tiros de la liga se ve el mapa de siempre
      if (fx.m && window.LabTacto) h = h.replace(/<div class="fe-mt">([\s\S]*)<\/div>(<\/div><\/details><\/section>)$/, (_, d, cola) => `<div class="mtc" data-t="${esc(fx.m[0])}" data-j="${esc(fx.m[1])}" data-tacto="tiros"><div class="fe-mt">${d}</div></div>${cola}`);
    }
    if (fx.c && fx.c[1] > 0) h += `<section class="axc fe-cp"><header class="axc-h"><h3>Comparar con otro jugador</h3></header><p class="pl-res fe-cp-res">Elige a otro ${fx.k ? 'portero' : 'jugador'} de la liga y mira en qué cifras gana cada uno.</p><details class="pl-dd pl-s"><summary>Ver el comparador</summary><div class="pl-in">
      <div class="fe-pk"><div class="fe-pk-a">${esc(J.n)}</div><span>VS</span><div class="fe-pk-b"><input type="search" placeholder="Busca un ${fx.k ? 'portero' : 'jugador'} de la liga" aria-label="Jugador con el que comparar" autocomplete="off"><div class="fe-sug" hidden></div></div></div>
      <div class="fe-chips"></div><div class="fe-vs-h"></div><div class="fe-vs"></div>
      <p class="note">Liga de esta temporada. La cifra mejor de cada fila va subrayada en ámbar${fx.k ? '; en los goles encajados, menos es mejor' : ''}. Las cifras cada 90 minutos, desde 270 minutos jugados.</p></div></details></section>`;
    if (!h) return;
    // 21/12/2026 (P23): después de «Sus últimos partidos» (Cabecera, Cifras, 30 segundos, Últimos partidos, Cómo marca, Mapa de tiros, Comparar…)
    (ax.querySelector('.jp-par') || hero).insertAdjacentHTML('afterend', h);
    vigila(host);
    if (window.LabTacto) window.LabTacto(host);
    if (fx.c) { try { comparador(id, J, host, (await cargar()).j); } catch (e) {} }
  }
  window.LabFx = {jugador, vigila};
  (window.__secIni = window.__secIni || []).push(vigila);   // fichas que se montan al abrirlas
  const go = () => vigila(document);
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', go); else go();
})();
</script>"""


# ---------------------------------------------------------------------------- 48 · la columna de la lectura (13/12/2026)
# El usuario eligió el 13/12/2026 los textos largos a unas 80 letras por línea con una columna al lado (B) y, para la
# columna, «la 3 me mola pero de la primera me molaría lo del estadio»: la cabecera del estadio de la opción 1 y debajo
# lo que acompaña a la parte de la previa que se está leyendo (opción 3). Solo en ordenador; en el móvil no sale.
# 20/12/2026, orden nuevo de la ficha, aprobado por el usuario: las etiquetas siguen el orden de las secciones de Análisis
COL_SECC = ("Dónde se decide", "Cómo puede ir", "Dónde puede fallar", "Lo que esperamos", "Cómo juega cada uno",
            "Los onces", "A favor y en contra")
_COL_CORTO = {"Dónde se decide": "Dónde se decide", "Cómo puede ir": "Cómo puede ir",
              "Dónde puede fallar": "Dónde puede fallar", "Lo que esperamos": "Lo que esperamos", "Cómo juega cada uno": "Cómo juegan",
              "Los onces": "Los onces", "A favor y en contra": "A favor y en contra"}


def _lc_ring(v: float, lab: str) -> str:
    c = 2 * 3.14159 * 26
    return (f"<div class='lc-rg'><svg viewBox='0 0 64 64' aria-hidden='true'><circle cx='32' cy='32' r='26' class='r0'/>"
            f"<circle cx='32' cy='32' r='26' class='r1' style='--d:{v * c:.1f}' transform='rotate(-90 32 32)'/></svg>"
            f"<b data-n='{round(100 * v)}'>{round(100 * v)}</b><small>{e(lab)}</small></div>")


def _lc_n(v: float, d: int = 0) -> str:
    return f"<b data-n='{v:.{d}f}'>{_cifra(v, d)}</b>"


def columna_html(r, hour: str = "", x: dict | None = None) -> str:
    """La columna fija de la pestaña Análisis: el estadio arriba y, debajo, lo que va con la parte que se lee."""
    from . import fotos
    from . import report as R
    x = x or {}
    m = R.MATCHES_REF.get("m")
    if m is None:
        return ""
    home, away = r.home, r.away
    season = str(r.match_id).split("_", 1)[0]
    sh, sa = R.season_stats(home, r.date) or {}, R.season_stats(away, r.date) or {}
    ok = lambda v: v is not None and v == v
    lk_t = lambda t, s: f"<a class='lc-t' href='#{crests.tslug(t)}' aria-label='{e(t)}'>{crests.img(t, s)}</a>"
    tag = lambda st: f"<small>{st['pos']}.º · {st['pts']} pts</small>" if st else ""
    # cabecera: el estadio del local, los escudos y la cuenta atrás
    fn = fotos.variante(home, 1)[0] if fotos.load().get(home) else ""
    est = f" style=\"--ft:url(fotos/{fn});{fotos.estilo(fn, 0.25, 0.25)}\"" if fn else ""
    md = f"Jornada {int(r.matchday)}" if r.matchday == r.matchday else ""
    ko = x.get("ko")
    cd = ""
    if ko is not None and ko is not pd.NaT and hour:
        cd = f"<span class='lc-cd' data-ko='{pd.Timestamp(ko).tz_convert('UTC').strftime('%Y-%m-%dT%H:%M:%SZ')}'></span>"
    cuando = R._day_label(pd.Timestamp(r.date)).split(" de ")[0] + (f" · {hour}" if hour else "")
    head = (f"<div class='lc-hd{' ft' if fn else ''}'{est}><div class='lc-k'><span>{e(md)}</span><span>{e(cuando)}</span></div>{cd}"
            f"<div class='lc-m'><div>{lk_t(home, 52)}<b>{e(N.corto(home))}</b>{tag(sh)}</div><em>vs</em>"
            f"<div>{lk_t(away, 52)}<b>{e(N.corto(away))}</b>{tag(sa)}</div></div></div>")
    P = {}
    # en 30 segundos: quién gana y los goles previstos
    p = x.get("p") or (float("nan"),) * 3
    lh, la = x.get("lh"), x.get("la")
    h30 = ""
    if ok(p[0]):
        v = R.pct3(p)
        k = max(range(3), key=lambda i: v[i])
        h30 += ("<h5>Quién gana</h5><div class='lc-x3'>" + "".join(
            f"<div class='{'fav' if i == k else ''}'><b data-n='{v[i]}'>{v[i]}</b><small>{e(lab)}</small><i class='c{i}'></i></div>"
            for i, lab in enumerate((N.corto(home), "Empate", N.corto(away)))) + "</div>")
    # (los goles previstos ya salen en «Lo previsto para cada uno» y en «Lo que esperamos»: no se repiten aquí)
    # (lo de «El partido en 30 segundos» pasa a «Lo que esperamos», más abajo)
    # cómo juegan: cómo llegan
    fh, fa = _forma(home, r.date, m), _forma(away, r.date, m)
    if fh or fa:
        pal = {"G": "Gana", "E": "Empata", "P": "Pierde"}

        def fila(t, F):
            pts = sum({"G": 3, "E": 1, "P": 0}[f["k"]] for f in F)
            # 19/12/2026: la misma racha en globo que la cabecera (V/E/D, casa o fuera, escudo del rival y, al pulsar, los cinco
            # partidos); antes eran cuadritos mudos sin letra ni nada que pulsar. El último, junto al escudo.
            sq = R.form_of(t, r.date, "a")
            return f"<div class='lc-fo'>{lk_t(t, 24)}<div class='lc-fo-s lc-fo-f'>{sq}</div><b data-n='{pts}'>{pts}</b><small>de {3 * len(F)}</small></div>"
        P["Lo que esperamos"] = ("<h5>Cómo llegan</h5>" + (fila(home, fh) if fh else "") + (fila(away, fa) if fa else "")
                                    + "<p class='lc-nt'>Sus cinco últimos partidos; el último, junto al escudo.</p>")
    # los onces: las bajas
    bj = x.get("bj") or []
    if bj is not None:
        rows = ""
        for t in (home, away):
            L = list(dict.fromkeys(b.get("jugador") for b in bj if b.get("equipo") == t))
            # 21/12/2026: los nombres de las bajas se pueden pulsar (ficha del jugador)
            nombres = ", ".join(R.jl(n_, t) for n_ in L[:3]) + (f" y {len(L) - 3} más" if len(L) > 3 else "")
            rows += (f"<div>{crests.img(t, 24)}<b data-n='{len(L)}'>{len(L)}</b>"
                     f"<small>{nombres if L else 'Sin bajas confirmadas'}</small></div>")
        P["Los onces"] = f"<h5>Bajas</h5><div class='lc-bj'>{rows}</div>"
    # dónde se decide: el duelo en cifras y sus goleadores
    E = x.get("E") or {}
    GOL = ""
    if ok(lh) and ok(la):
        filas = [("Goles", lh, la, 1)]
        # 19/12/2026: tiros y córners, los mismos (y con el mismo redondeo) que «El partido en 30 segundos» de la pestaña Análisis
        try:
            EG = (R.lectura_memo(r.match_id) or {}).get("guion", {}).get("esperado", {})
        except Exception:
            EG = {}
        for lab, a, b, d, col in (("Tiros", "hs", "as", 0, "tiros"), ("Córners", "hc", "ac", 0, "corners"), ("Tarjetas", "hcards", "acards", 1, None)):
            eh, ea = (EG.get(home, {}).get(col), EG.get(away, {}).get(col)) if col else (None, None)
            if col and ok(eh) and ok(ea):
                filas.append((lab, float(eh), float(ea), 1))
            elif ok(E.get(a)) and ok(E.get(b)):
                filas.append((lab, float(E[a]), float(E[b]), d))
        mir = ""
        for i, (lab, a, b, d) in enumerate(filas):
            mx = max(a, b) or 1
            mir += (f"<div class='lc-mr'><em>{_cifra(a, d)}</em><span class='l'><i style='width:{100 * a / mx:.0f}%'></i></span>"
                    f"<small>{lab}</small><span class='r'><i style='width:{100 * b / mx:.0f}%'></i></span><em>{_cifra(b, d)}</em></div>")
        gol = ""
        for t in (home, away):
            g_ = _goleadores(t, season, 1)
            if g_:
                n_, pid, ng = g_[0]
                gol += (f"<div class='lc-gl'>{crests.img(t, 22)}<a class='pl' href='#j/{e(pid)}'>{e(n_)}</a>"
                        f"<b data-n='{ng}'>{ng}</b><small>{'gol' if ng == 1 else 'goles'}</small></div>")
        P["Dónde se decide"] = f"<h5>Lo previsto para cada uno</h5><div class='lc-mr-h'>{crests.img(home, 22)}<span></span>{crests.img(away, 22)}</div>{mir}"
        GOL = f"<h5>Su goleador</h5>{gol}" if gol else ""
    # cómo puede ir: quién marca primero y los marcadores
    # 20/12/2026 (C3): junto a «Cómo puede ir» (que ya cuenta quién marca primero) va quién gana y los marcadores
    sc = x.get("scores") or []
    hir = h30
    if sc:
        hir += ("<h5>Marcadores más probables</h5><div class='lc-mc'>" + "".join(
            f"<div><b>{e(str(o))}</b><small>{round(100 * v)} %</small></div>" for o, v in sc[:3]) + "</div>")
    if hir:
        P["Cómo puede ir"] = hir
    # lo que esperamos: tres anillos
    rg = [(x.get(k), lab) for k, lab in (("o25", "Más de 2,5 goles"), ("btts", "Ambos marcan"), ("t45", "Más de 4,5 tarjetas"))]
    rg = [(v, lab) for v, lab in rg if ok(v)]
    if rg and not x.get("sin_juego"):      # sin el bloque «Cómo juega cada uno» en el Análisis, tampoco su etiqueta aquí
        P["Cómo juega cada uno"] = "<h5>De un vistazo</h5><div class='lc-rgs'>" + "".join(_lc_ring(v, lab) for v, lab in rg) + "</div>"
    # el contexto: descanso, viaje y árbitro
    c = _contexto(r)
    cx = ""
    if "descanso" in c:
        a_, b_ = c["descanso"]
        mx = max(a_, b_, 7)
        cx += ("<h5>Días de descanso</h5><div class='lc-ds'>"
               f"<div>{crests.img(home, 22)}<span><i class='c0' style='width:{100 * a_ / mx:.0f}%'></i></span><b>{a_}</b></div>"
               f"<div>{crests.img(away, 22)}<span><i class='c2' style='width:{100 * b_ / mx:.0f}%'></i></span><b>{b_}</b></div></div>")
    if "viaje" in c:
        cx += (f"<h5>Viaje {e(N.del_(away))}</h5><div class='lc-vj'>{crests.img(away, 24)}<svg viewBox='0 0 160 40' preserveAspectRatio='none' aria-hidden='true'>"
               f"<path d='M4 32 Q 80 -6 156 32'/></svg>{crests.img(home, 24)}</div><div class='lc-big'><b>{_mil(c['viaje'])}</b><span>km</span></div>")
    cx += f"<h5>Árbitro</h5><p class='lc-arb'>{_arb_a(c['arbitro']) if c['arbitro'] else 'Por designar'}</p>"
    # 20/12/2026 (C3): junto a «A favor y en contra» va el duelo de goleadores y el descanso, el viaje y el árbitro
    P["A favor y en contra"] = GOL + cx
    # dónde puede fallar: la primera frase de cada punto que la previa da como riesgo
    import re as _re
    fl = []
    for ln in str(x.get("fallar") or "").splitlines():
        t_ = _re.sub(r"\*\*|^\s*(\d+\.|[-*])\s*", "", ln).strip()
        t_ = _re.split(r"(?<=[.!?])\s", t_, maxsplit=1)[0] if t_ else ""
        if len(t_) > 25:
            fl.append(t_ if len(t_) <= 140 else t_[:137].rsplit(" ", 1)[0] + "…")
    if fl:
        P["Dónde puede fallar"] = "<h5>Lo que puede torcerla</h5>" + "".join(f"<p class='lc-fl'>{e(t_)}</p>" for t_ in fl[:3])
    # abajo, siempre: la recomendada (o lo más seguro)
    recs, seg = x.get("recs") or [], x.get("seg") or []
    rec = next((z for z in recs if z["tipo"] == "La recomendada"), None)
    tk = ""
    if rec:
        L = [R._sel_text(l["market"], l["outcome"], home, away) for l in rec["legs"]]
        tk = (f"<button type='button' class='lc-tk go-tab' data-go='apuestas'><span class='lc-tk-t'>La recomendada</span><span class='lc-tk-m'>{e(L[0])}</span>"
              + "".join(f"<span class='lc-tk-p'>+ {e(s)}</span>" for s in L[1:])
              + f"<span class='lc-tk-q'><span>Cuota{'' if rec.get('real') else ' estimada'}</span><b>{R._c(rec['odds'])}</b></span></button>")
    elif seg:
        tk = (f"<button type='button' class='lc-tk go-tab' data-go='apuestas'><span class='lc-tk-t'>Lo más seguro</span><span class='lc-tk-m'>{e(seg[0])}</span></button>")
    if len(P) < 3:
        return ""
    keys = [k for k in COL_SECC if k in P]
    # 21/12/2026: fuera las etiquetas de arriba («Onces», «Cómo juegan»…): repetían el índice de apartados y robaban altura; la
    # columna sigue cambiando sola al bajar por el texto
    pans = "".join(f"<div class='lc-p{' on' if i == 0 else ''}' data-t='{e(k)}'>{P[k]}</div>" for i, k in enumerate(keys))
    return (f"<aside class='lc-col' aria-label='Lo esencial del partido'><div class='lc-box'>{head}"
            f"<div class='lc-v'>{pans}</div>{tk}</div></aside>")


def mini_marcas(r, inc: dict | None) -> list:
    """Los goles y las rojas de un partido para la línea pequeña: [lado ('home'/'away'), posición 0-100, 'g'/'r', minuto,
    título]. Vacía si los goles de la narración no cuadran con el marcador."""
    ev = (inc or {}).get("ev") or []
    goles = [x for x in ev if x.get("tipo") in ("g", "pp")]
    fh, fa = _v(r, "fthg"), _v(r, "ftag")
    if fh is None or fa is None or len(goles) != int(fh) + int(fa):
        return []
    marcas = []
    for x in ev:
        t = x.get("tipo")
        if t == "A" and x.get("doble"):
            t = "R"
        if t not in ("g", "pp", "R"):
            continue
        pos = _pos_min(x.get("min"))
        lado = x.get("para") if t in ("g", "pp") else x.get("lado")
        if pos is None or lado not in ("home", "away"):
            continue
        mn = re.sub(r"\s+", "", str(x.get("min") or ""))
        tit = ("Gol" if t == "g" else "Gol en propia puerta" if t == "pp" else "Roja") + f" · {mn}"
        marcas.append([lado, round(pos, 1), "g" if t in ("g", "pp") else "r", mn, tit])
    return sorted(marcas, key=lambda z: z[1])


def mini_linea_de(marcas: list, home: str, away: str, clase: str = "lcl", ch: float = 2.8) -> str:
    """Pinta la línea pequeña con las marcas de `mini_marcas`: goles del local encima, del visitante debajo y el minuto
    junto a cada uno. Los rótulos se colocan con su ancho calculado (`ch`: % de la raya por letra) y los que se pisarían
    van juntos en uno («56' · 64'»), para que no se monten (18/12/2026)."""
    if not marcas:
        return ""
    mn_c = lambda m: re.sub(r"^(\d+)'\+(\d+)'?$", r"\1+\2'", m)       # «90'+3'» → «90+3'»
    ancho = lambda g: (sum(len(m) for m, _ in g["p"]) + 3 * (len(g["p"]) - 1)) * ch

    def caja(g):
        w, c = ancho(g), (g["a"] + g["b"]) / 2
        if c + w / 2 > 100:
            return 100 - w, 100, "lcl-mr"
        if c - w / 2 < 0:
            return 0, w, "lcl-ml"
        return c - w / 2, c + w / 2, "lcl-mc"

    filas = {"home": [], "away": []}
    for lado, pos, k, mn, tit in marcas:
        f = filas[lado]
        f.append({"a": pos, "b": pos, "p": [(mn_c(mn), k)]})
        while len(f) > 1 and caja(f[-2])[1] + 2 > caja(f[-1])[0]:     # se pisarían: un solo rótulo
            g = f.pop()
            f[-1]["b"] = g["b"]
            f[-1]["p"] += g["p"]
    h = "".join(f"<span class='lcl-k {k} {'up' if lado == 'home' else 'dn'}' style='left:{pos:.1f}%' title='{e(tit)}'><i></i></span>"
                for lado, pos, k, mn, tit in marcas)
    for lado, f in filas.items():
        for g in f:
            x0, x1, al = caja(g)
            st = "right:0" if al == "lcl-mr" else "left:0" if al == "lcl-ml" else f"left:{(g['a'] + g['b']) / 2:.1f}%"
            txt = " · ".join(f"<span class='lcl-ro'>{e(m)}</span>" if k == "r" else e(m) for m, k in g["p"])
            h += f"<em class='lcl-m {'up' if lado == 'home' else 'dn'} {al}' style='{st}'>{txt}</em>"
    return (f"<div class='{clase}' role='img' aria-label='La línea del partido: los goles del {e(N.corto(home))} arriba y los del "
            f"{e(N.corto(away))} abajo'><div class='lcl-t'><b></b>{h}</div>"
            f"<div class='lcl-x'><span>0'</span><span>Desc.</span><span>90'</span></div></div>")


def mini_linea(r, inc: dict | None) -> str:
    """La línea del partido en pequeño para la columna de la crónica (aprobada el 14/12/2026, «Sucesos en la columna»):
    una raya de 0' a 90' con el descanso, los goles del local encima y los del visitante debajo con su minuto, y las rojas.
    Sin nombres: los goleadores ya van justo encima, en la cabecera."""
    return mini_linea_de(mini_marcas(r, inc), r.home, r.away, ch=1.9)


def columna_jugado_html(r, x: dict | None = None) -> str:
    """La columna fija de «Crónica y análisis» de un partido jugado (13/12/2026, aprobada con un «vale»): el estadio con
    el marcador y los goleadores arriba, y debajo lo que va con cada bloque: las cifras reales, lo previsto frente a lo
    real y el 1 X 2 que dábamos antes. Abajo, cómo quedan los dos en la tabla."""
    from . import fotos
    from . import report as R
    x = x or {}
    home, away = r.home, r.away
    ok = lambda v: v is not None and v == v
    gi = lambda c: int(getattr(r, c)) if ok(getattr(r, c, None)) else None
    fh, fa = gi("fthg"), gi("ftag")
    if fh is None or fa is None:
        return ""
    lk_t = lambda t, s: f"<a class='lc-t' href='#{crests.tslug(t)}' aria-label='{e(t)}'>{crests.img(t, s)}</a>"
    fn = fotos.variante(home, 1)[0] if fotos.load().get(home) else ""
    est = f" style=\"--ft:url(fotos/{fn});{fotos.estilo(fn, 0.25, 0.25)}\"" if fn else ""
    md = f"Jornada {int(r.matchday)}" if r.matchday == r.matchday else ""
    cuando = R._day_label(pd.Timestamp(r.date)).split(" de ")[0]
    gl = x.get("goles") or ([], [])
    gol = "".join(f"<div>{''.join(f'<span>{g}</span>' for g in L[:5])}</div>" for L in gl) if any(gl) else ""
    head = (f"<div class='lc-hd{' ft' if fn else ''}'{est}><div class='lc-k'><span>{e(md)}</span><span>{e(cuando)} · Final</span></div>"
            f"<div class='lc-m'><div>{lk_t(home, 52)}<b>{e(N.corto(home))}</b></div><strong class='lc-sc'>{fh}<i>–</i>{fa}</strong>"
            f"<div>{lk_t(away, 52)}<b>{e(N.corto(away))}</b></div></div>"
            + (f"<div class='lc-gls'>{gol}</div>" if gol else "") + mini_linea(r, x.get("inc")) + "</div>")
    P = {}
    # la crónica: el partido en cifras (lo real)
    poss = x.get("poss")
    filas = []
    if poss and all(ok(v) for v in poss):
        filas.append(("Posesión", float(poss[0]), float(poss[1]), 0, "%"))
    hy, ay = (gi("hy") or 0) + (gi("hr") or 0), (gi("ay") or 0) + (gi("ar") or 0)
    for lab, a, b in (("Tiros", gi("hs"), gi("as_")), ("A puerta", gi("hst"), gi("ast")), ("Córners", gi("hc"), gi("ac")), ("Tarjetas", hy, ay)):
        if a is not None and b is not None:
            filas.append((lab, float(a), float(b), 0, ""))
    if len(filas) >= 2:
        mir = ""
        for lab, a, b, d, u in filas:
            mx = max(a, b) or 1
            mir += (f"<div class='lc-mr'><em>{_cifra(a, d)}{u}</em><span class='l'><i style='width:{100 * a / mx:.0f}%'></i></span>"
                    f"<small>{lab}</small><span class='r'><i style='width:{100 * b / mx:.0f}%'></i></span><em>{_cifra(b, d)}{u}</em></div>")
        P["Lo previsto y lo que pasó"] = (f"<h5>El partido en cifras</h5><div class='lc-mr-h'>{crests.img(home, 22)}<span></span>{crests.img(away, 22)}</div>{mir}")
    # lo que esperábamos: lo real en barra y lo previsto como marca ámbar
    E = x.get("E") or {}
    pr = []
    for lab, real, ka, kb, d in (("Goles", (fh, fa), "home_goals", "away_goals", 1), ("Tiros", (gi("hs"), gi("as_")), "hs", "as", 1),
                                 ("A puerta", (gi("hst"), gi("ast")), "hst", "ast", 1), ("Córners", (gi("hc"), gi("ac")), "hc", "ac", 1),
                                 ("Tarjetas", (hy, ay), "hcards", "acards", 1)):
        if real[0] is not None and real[1] is not None and ok(E.get(ka)) and ok(E.get(kb)):
            pr.append((lab, real, (float(E[ka]), float(E[kb])), d))
    if pr:
        rows = ""
        for lab, (ra, rb), (ea, eb), d in pr:
            mx = max(ra, rb, ea, eb) or 1
            rows += (f"<div class='lc-pv'><small>{lab}</small>"
                     f"<div class='lc-pv-r'>{crests.img(home, 18)}<span><i class='c0' style='width:{100 * ra / mx:.0f}%'></i><u style='left:{100 * ea / mx:.0f}%'></u></span>"
                     f"<b>{ra}</b><em>{_cifra(ea, d)}</em></div>"
                     f"<div class='lc-pv-r'>{crests.img(away, 18)}<span><i class='c2' style='width:{100 * rb / mx:.0f}%'></i><u style='left:{100 * eb / mx:.0f}%'></u></span>"
                     f"<b>{rb}</b><em>{_cifra(eb, d)}</em></div></div>")
        P["Lo que esperábamos y lo que pasó"] = ("<h5>Lo previsto y lo real</h5>" + rows
                                                + "<p class='lc-nt'>La barra es lo que pasó; la raya ámbar y la cifra pequeña, lo previsto.</p>")
    # la previa: el 1 X 2 de antes, con lo que pasó marcado
    p = x.get("p")
    if p and all(ok(v) for v in p):
        v = R.pct3(p)
        real = 0 if fh > fa else (1 if fh == fa else 2)
        hp = ("<h5>Lo que dábamos antes</h5><div class='lc-x3'>" + "".join(
            f"<div class='{'real' if i == real else ''}'><b data-n='{v[i]}'>{v[i]}</b><small>{e(lab)}</small><i class='c{i}'></i>"
            + ("<span class='lc-rl'>Pasó</span>" if i == real else "") + "</div>"
            for i, lab in enumerate((N.corto(home), "Empate", N.corto(away)))) + "</div>")
        if ok(E.get("home_goals")) and ok(E.get("away_goals")):
            hp += (f"<h5>Goles previstos</h5><div class='lc-gp'><div>{crests.img(home, 26)}{_lc_n(float(E['home_goals']), 1)}</div><span>–</span>"
                   f"<div>{_lc_n(float(E['away_goals']), 1)}{crests.img(away, 26)}</div></div>")
        mm = x.get("mm")
        if mm:
            hp += (f"<h5>El marcador que más esperábamos</h5><div class='lc-mc'><div><b>{e(str(mm))}</b>"
                   f"<small>{'Fue el final' if str(mm) == f'{fh}-{fa}' else 'Acabó ' + str(fh) + '-' + str(fa)}</small></div></div>")
        P["La previa"] = hp
    if not P:
        return ""
    # abajo: cómo quedan en la tabla
    m = R.MATCHES_REF.get("m")
    tabla = ""
    if m is not None:
        d0, d1 = pd.Timestamp(r.date), pd.Timestamp(r.date) + pd.Timedelta(days=1)
        filas_t = ""
        for t in (home, away):
            a_, b_ = R.season_stats(t, d0) or {}, R.season_stats(t, d1) or {}
            if not b_:
                continue
            dif = (a_.get("pos") - b_["pos"]) if a_ else 0
            fl = f"<i class='up'>▲ {dif}</i>" if dif > 0 else (f"<i class='dn'>▼ {-dif}</i>" if dif < 0 else "<i class='eq'>=</i>")
            filas_t += f"<div>{crests.img(t, 22)}<b>{b_['pos']}<small>.º</small></b>{fl}<span>{b_['pts']} pts</span></div>"
        if filas_t:
            tabla = f"<button type='button' class='lc-tb go-tab' data-go='clasif'><span class='lc-tk-t'>Cómo quedan</span>{filas_t}</button>"
    keys = list(P)
    # 21/12/2026: sin las etiquetas de arriba (repetían el índice de apartados de la pestaña y robaban altura)
    pans = "".join(f"<div class='lc-p{' on' if i == 0 else ''}' data-t='{e(k)}'>{P[k]}</div>" for i, k in enumerate(keys))
    return (f"<aside class='lc-col' aria-label='Lo esencial del partido'><div class='lc-box'>{head}"
            f"<div class='lc-v'>{pans}</div>{tabla}</div></aside>")


COL_CSS = """
/* 48 · la columna de la lectura (13/12/2026) */
.lc-wrap { display: block; }
.lc-col { display: none; }
@media (min-width: 1100px) {
  .lc-wrap { display: grid; grid-template-columns: minmax(0, 1fr) 340px; gap: 24px; align-items: start; }
  .lc-wrap > .ax, .lc-wrap > .lc-main { min-width: 0; }
  .lc-col { display: block; position: sticky; top: 132px; min-width: 0; }
}
.lc-col .lc-box { background: #fff; border-radius: 12px; box-shadow: 0 6px 22px rgba(18,38,58,.14); overflow: hidden; color: #1b2733;
  max-height: calc(100vh - 148px); display: flex; flex-direction: column; }
/* 21/12/2026: la cabecera y «La recomendada» quedan siempre a la vista; lo que no cabe se desplaza en el medio */
.lc-col .lc-box > .lc-hd, .lc-col .lc-box > .lc-tk, .lc-col .lc-box > .lc-tb { flex: 0 0 auto; }
.lc-col .lc-box > .lc-v { flex: 1 1 auto; min-height: 0; overflow-y: auto; scrollbar-width: thin; padding-bottom: 24px;
  -webkit-mask-image: linear-gradient(#000 calc(100% - 22px), transparent); mask-image: linear-gradient(#000 calc(100% - 22px), transparent); }
.lc-hd { position: relative; background: #12263a; color: #fff; padding: 12px 14px 14px; border-bottom: 3px solid #f0b23e; }
.lc-hd.ft { background-image: linear-gradient(180deg, rgba(14,31,49,.30), rgba(14,31,49,.92)), var(--ft);
  background-size: auto, var(--bs, cover); background-position: 0 0, var(--bp, center); background-repeat: no-repeat; }
.lc-k { display: flex; justify-content: space-between; gap: 8px; font: 600 11px var(--ui, 'Libre Franklin', sans-serif); letter-spacing: .1em; text-transform: uppercase; }
.lc-cd { display: block; text-align: right; color: #f0b23e; font: 600 11px var(--ui, 'Libre Franklin', sans-serif); letter-spacing: .08em; text-transform: uppercase; margin-top: 2px; min-height: 1em; }
.lc-col .lc-m { display: grid; grid-template-columns: 1fr auto 1fr; align-items: center; margin-top: 8px; text-align: center; }
.lc-col .lc-m > div { display: flex; flex-direction: column; align-items: center; gap: 3px; min-width: 0; }
.lc-col .lc-m b { font: 400 21px/1.1 Anton, Impact, sans-serif; text-transform: uppercase; letter-spacing: .02em; }
.lc-col .lc-m small { font-size: 12px; opacity: .88; }
.lc-col .lc-m em { font: 400 15px Anton, sans-serif; color: #f0b23e; font-style: normal; }
.lc-t { display: inline-block; transition: transform .25s; } .lc-t:hover { transform: scale(1.1); }
.lc-fl { margin: 0 0 8px; font-size: 13px; line-height: 1.45; color: #14202b; text-align: justify; }
.lc-ch { display: flex; flex-wrap: wrap; gap: 4px; padding: 10px 12px 0; }
.lc-ch button { font: 600 10.5px var(--ui, 'Libre Franklin', sans-serif); letter-spacing: .05em; text-transform: uppercase; border: 0; padding: 5px 9px;
  border-radius: 20px; background: #eef2f6; color: #4a5866; cursor: pointer; transition: background .3s, color .3s; }
.lc-ch button:hover { background: #dfe6ee; }
.lc-ch button.on { background: #12263a; color: #fff; }
.lc-v { padding: 12px 14px 14px; min-height: 160px; }   /* 250 dejaba un hueco blanco de unos 120 px bajo los bloques cortos (17/12/2026) */
.lc-p { display: none; } .lc-p.on { display: block; }
.lc-p h5 { font: 600 11px var(--ui, 'Libre Franklin', sans-serif); letter-spacing: .13em; text-transform: uppercase; color: #12263a; margin: 14px 0 8px; }
.lc-p h5:first-child { margin-top: 2px; }
.lc-p b[data-n] { font-variant-numeric: tabular-nums; }
.lc-x3 { display: grid; grid-template-columns: repeat(3, 1fr); gap: 6px; }
.lc-x3 > div { position: relative; border-radius: 8px; padding: 7px 4px 9px; text-align: center; background: #f1f4f8; overflow: hidden; }
.lc-x3 > div.fav { background: #fdf0d6; }
.lc-x3 b { font: 400 27px/1.05 Anton, sans-serif; display: block; } .lc-x3 b::after { content: " %"; font-size: 14px; }
.lc-x3 small { font-size: 12px; color: #4a5866; }
.lc-x3 i { position: absolute; left: 0; right: 0; bottom: 0; height: 3px; }
.lc-col .c0 { background: var(--ch, #12263a); } .lc-col .c1 { background: #a3adb8; } .lc-col .c2 { background: var(--ca, #f0b23e); }
.lc-gp { display: flex; align-items: center; justify-content: center; gap: 14px; }
.lc-gp > div { display: flex; align-items: center; gap: 9px; }
.lc-gp b { font: 400 38px/1 Anton, sans-serif; } .lc-gp > span { font: 400 22px Anton, sans-serif; color: #f0b23e; }
.lc-fo { display: grid; grid-template-columns: auto 1fr auto auto; align-items: center; gap: 10px; margin: 8px 0; }
.lc-fo-s { display: flex; gap: 4px; flex-direction: row-reverse; justify-content: flex-end; }
.lc-fo-s:not(.lc-fo-f) i { width: 22px; height: 22px; border-radius: 4px; display: block; }
.lc-fo-s:not(.lc-fo-f) i.G { background: #2e9d5b; } .lc-fo-s i.E { background: #b9c2cc; } .lc-fo-s i.P { background: #d2463c; }
.lc-fo-s:not(.lc-fo-f) i.ult { outline: 2px solid #f0b23e; outline-offset: 2px; }
.lc-fo > b { font: 400 23px Anton, sans-serif; } .lc-fo > small { font-size: 12px; color: #4a5866; }
.lc-nt { font-size: 12.5px; color: #4a5866; margin: 6px 0 0; text-align: left !important; }
.lc-bj { display: grid; gap: 8px; }
.lc-bj > div { display: grid; grid-template-columns: auto auto 1fr; align-items: center; gap: 10px; background: #f4f6f9; border-radius: 8px; padding: 8px 10px; }
.lc-bj b { font: 400 24px Anton, sans-serif; color: #12263a; } .lc-bj small { font-size: 13px; line-height: 1.3; }
.lc-mr-h { display: flex; justify-content: space-between; margin-bottom: 4px; }
.lc-mr { display: grid; grid-template-columns: 38px 1fr 62px 1fr 38px; align-items: center; gap: 5px; margin: 7px 0; }
.lc-mr em { font: 400 16px Anton, sans-serif; font-style: normal; text-align: center; }
.lc-mr small { text-align: center; font-size: 12px; color: #4a5866; font-weight: 600; }
.lc-mr span { height: 10px; background: #eef2f6; border-radius: 5px; overflow: hidden; display: flex; }
.lc-mr span.l { justify-content: flex-end; }
.lc-mr span i { display: block; height: 100%; border-radius: 5px; }
.lc-mr span.l i { background: var(--ch, #12263a); transform-origin: right; } .lc-mr span.r i { background: var(--ca, #f0b23e); transform-origin: left; }
.lc-gl { display: grid; grid-template-columns: auto 1fr auto auto; align-items: center; gap: 8px; margin: 6px 0; }
.lc-gl .pl { font-weight: 600; color: #1b2733; text-decoration: none; border-radius: 4px; padding: 1px 3px; transition: background .2s; }
.lc-gl .pl:hover { background: #eef2f6; }
.lc-gl b { font: 400 22px Anton, sans-serif; color: #12263a; } .lc-gl small { font-size: 12px; color: #4a5866; }
.lc-pg { display: flex; gap: 2px; height: 14px; border-radius: 7px; overflow: hidden; }
.lc-pg i { display: block; transform-origin: left; }
.lc-pg-l { display: flex; justify-content: space-between; font-size: 12.5px; margin-top: 6px; }
.lc-pg-l b { font: 400 18px Anton, sans-serif; margin-right: 2px; } .lc-pg-l b::after { content: "%"; font-size: 11px; }
.lc-mc { display: grid; grid-template-columns: repeat(3, 1fr); gap: 6px; }
.lc-mc > div { border-radius: 8px; text-align: center; padding: 7px 4px; background: #f1f4f8; }
.lc-mc > div:first-child { background: #fdf0d6; }
.lc-mc b { font: 400 25px Anton, sans-serif; display: block; letter-spacing: .06em; } .lc-mc small { font-size: 12px; color: #4a5866; }
.lc-rgs { display: grid; grid-template-columns: repeat(3, 1fr); gap: 6px; }
.lc-rg { position: relative; text-align: center; }
.lc-rg svg { width: 74px; height: 74px; display: block; margin: 0 auto; }
.lc-rg .r0 { fill: none; stroke: #e3e8ee; stroke-width: 7; }
.lc-rg .r1 { fill: none; stroke: #f0b23e; stroke-width: 7; stroke-linecap: round; stroke-dasharray: var(--d) 200; }
.lc-rg > b { position: absolute; top: 37px; left: 0; right: 0; transform: translateY(-50%); font: 400 21px Anton, sans-serif; }
.lc-rg > b::after { content: "%"; font-size: 12px; }
.lc-rg small { display: block; font-size: 12px; line-height: 1.25; margin-top: 4px; color: #4a5866; }
.lc-ds > div { display: grid; grid-template-columns: auto 1fr auto; gap: 10px; align-items: center; margin: 6px 0; }
.lc-ds span { height: 10px; background: #eef2f6; border-radius: 5px; overflow: hidden; }
.lc-ds span i { display: block; height: 100%; border-radius: 5px; transform-origin: left; }
.lc-ds b { font: 400 17px Anton, sans-serif; min-width: 22px; text-align: right; }
.lc-vj { display: flex; align-items: center; gap: 8px; } .lc-vj svg { flex: 1; height: 38px; }
.lc-vj path { fill: none; stroke: #f0b23e; stroke-width: 2.5; stroke-dasharray: 5 5; vector-effect: non-scaling-stroke; }
.lc-big { display: flex; align-items: baseline; gap: 8px; } .lc-big b { font: 400 40px/1 Anton, sans-serif; color: #12263a; }
.lc-big span { font-size: 13px; color: #4a5866; }
.lc-arb { margin: 0; font-weight: 600; text-align: left !important; }
.lc-tk { display: block; width: 100%; text-align: left; text-transform: none; letter-spacing: 0; border: 0; background: #f0b23e; color: #12263a; padding: 13px 15px 15px; cursor: pointer;
  font: inherit; transition: filter .2s; }
.lc-tk:hover { filter: brightness(1.04); text-decoration: none; }
.lc-tk-t { display: block; font: 600 11px var(--ui, 'Libre Franklin', sans-serif); letter-spacing: .13em; text-transform: uppercase; }
.lc-tk-m { display: block; font: 400 24px/1.1 Anton, sans-serif; text-transform: uppercase; margin: 4px 0 4px; }
.lc-tk-p { display: block; font-weight: 600; font-size: 13.5px; }
.lc-tk-q { display: flex; align-items: center; justify-content: space-between; font-size: 12.5px; font-weight: 600; margin-top: 8px; }
.lc-tk-q b { font: 400 24px Anton, sans-serif; background: #12263a; color: #f0b23e; padding: 2px 11px; border-radius: 6px; transform: rotate(-3deg); }
.lc-sc { font: 400 46px/1 Anton, sans-serif; color: #fff; letter-spacing: .02em; padding: 0 6px; }
.lc-sc i { font-style: normal; color: #f0b23e; margin: 0 6px; }
.lcl { margin: 12px 2px 0; }
.lcl-t { position: relative; height: 46px; }
.lcl-t > b { position: absolute; left: 0; right: 0; top: 22px; height: 2px; border-radius: 2px; background: rgba(255,255,255,.45); }
.lcl-t > b::after { content: ""; position: absolute; left: 50%; top: -4px; width: 1px; height: 10px; background: rgba(255,255,255,.6); }
.lcl-k { position: absolute; top: 0; width: 0; height: 46px; }
.lcl-k i { position: absolute; left: -4px; top: 19px; width: 8px; height: 8px; border-radius: 50% !important; background: #fff; box-shadow: 0 0 0 1.5px #12263a; }
.lcl-k.r i { left: -3px; top: 18.5px; width: 6px; height: 9px; border-radius: 1px !important; background: #e0413a; box-shadow: none; }
.lcl-m { position: absolute; font: 600 10.5px/1 var(--cond, var(--display)); font-style: normal; color: #f0b23e; white-space: nowrap; font-variant-numeric: tabular-nums; }
.lcl-m.lcl-mc { transform: translateX(-50%); } .lcl-m.up { top: 3px; } .lcl-m.dn { bottom: 3px; }
.lcl-m .lcl-ro { color: #ffb3ae; }
.lcl-x { display: flex; justify-content: space-between; margin-top: 3px; font: 500 9.5px var(--cond, var(--display)); letter-spacing: .05em; text-transform: uppercase; color: rgba(255,255,255,.55); }
.lc-gls { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-top: 8px; font-size: 12px; line-height: 1.35; }
.lc-gls > div { display: flex; flex-direction: column; align-items: center; text-align: center; gap: 1px; }
.lc-gls a, .lc-gls .pl { color: #fff !important; text-decoration: none; font-weight: 600; }
.lc-gls .nw { color: #f0b23e; }
.lc-x3 > div.real { background: #12263a; color: #fff; } .lc-x3 > div.real small { color: #c9d6e3; }
.lc-rl { position: absolute; top: 4px; right: 5px; font: 600 9px var(--ui, 'Libre Franklin', sans-serif); letter-spacing: .08em; text-transform: uppercase; color: #f0b23e; }
.lc-pv { margin: 0 0 10px; } .lc-pv > small { display: block; font-size: 12px; font-weight: 600; color: #4a5866; margin-bottom: 3px; }
.lc-pv-r { display: grid; grid-template-columns: auto 1fr 26px 30px; align-items: center; gap: 8px; margin: 3px 0; }
.lc-pv-r span { position: relative; height: 10px; background: #eef2f6; border-radius: 5px; }
.lc-pv-r span i { display: block; height: 100%; border-radius: 5px; transform-origin: left; }
.lc-pv-r span u { position: absolute; top: -3px; width: 3px; height: 16px; margin-left: -1.5px; background: #f0b23e; border-radius: 2px; }
.lc-pv-r b { font: 400 17px Anton, sans-serif; text-align: right; } .lc-pv-r em { font-style: normal; font-size: 12px; color: #4a5866; }
.lc-tb { display: block; width: 100%; text-align: left; text-transform: none; letter-spacing: 0; border: 0; background: #12263a; color: #fff; padding: 12px 15px 14px; cursor: pointer; font: inherit; }
.lc-tb:hover { text-decoration: none; background: #1b3550; }
.lc-tb .lc-tk-t { color: #f0b23e; margin-bottom: 6px; }
.lc-tb > div { display: grid; grid-template-columns: auto auto 1fr auto; align-items: center; gap: 10px; margin: 5px 0; }
.lc-tb b { font: 400 22px Anton, sans-serif; color: #fff !important; } .lc-tb b small { font: 600 12px var(--ui, 'Libre Franklin', sans-serif); margin-left: 1px; vertical-align: 6px; } .lc-tb span:not(.lc-tk-t) { font-size: 13px; color: #c9d6e3; }
.lc-tb i { font-style: normal; font-size: 12px; font-weight: 600; } .lc-tb i.up { color: #6fd39a; } .lc-tb i.dn { color: #ff8a80; } .lc-tb i.eq { color: #9fb3c8; }
@media (prefers-reduced-motion: no-preference) { .lc-p.on .lc-pv-r i { animation: lc-gr .9s .12s cubic-bezier(.2,.7,.2,1) backwards; } }
@media (prefers-reduced-motion: no-preference) {
  .lc-p.on { animation: lc-in .45s cubic-bezier(.2,.7,.2,1) backwards; }
  .lc-p.on .lc-mr i, .lc-p.on .lc-pg i, .lc-p.on .lc-ds i { animation: lc-gr .9s .12s cubic-bezier(.2,.7,.2,1) backwards; }
  .lc-p.on .lc-fo-s:not(.lc-fo-f) i { animation: lc-pop .35s backwards; animation-delay: calc(var(--i, 0) * 80ms + .1s); }
  .lc-p.on .lc-rg .r1 { animation: lc-rg 1.1s .1s cubic-bezier(.2,.7,.2,1) backwards; }
  .lc-p.on .lc-vj path { animation: lc-dash 1.2s linear backwards; }
  .lc-col.vis .lc-m > div:first-child { animation: lc-l .6s .1s backwards; } .lc-col.vis .lc-m > div:last-child { animation: lc-r .6s .1s backwards; }
}
@keyframes lc-in { from { opacity: 0; transform: translateY(10px); } }
@keyframes lc-gr { from { transform: scaleX(0); } }
@keyframes lc-pop { from { opacity: 0; transform: scale(.4); } }
@keyframes lc-rg { from { stroke-dasharray: 0 200; } }
@keyframes lc-dash { from { stroke-dashoffset: 60; } }
@keyframes lc-l { from { opacity: 0; transform: translateX(-26px); } }
@keyframes lc-r { from { opacity: 0; transform: translateX(26px); } }
/* 21/12/2026 (revisión): en Análisis, las tarjetas de «Dónde se decide» y «Cómo puede ir» en blanco con sombra (sin borde fino) y
   «Qué vigilar en directo» sin amarillo pastel: etiqueta con raya ámbar y las ideas como casillas blancas con su raya */
.ax .cx-c, .ax .es-c { border: 0 !important; border-radius: 0 !important; background: #fff !important;
  box-shadow: 0 1px 2px rgba(18,38,58,.1), 0 8px 20px -16px rgba(18,38,58,.5) !important; }
.ax .cx-c { box-shadow: inset 4px 0 0 var(--accent, #f0b23e), 0 1px 2px rgba(18,38,58,.1), 0 8px 20px -16px rgba(18,38,58,.5) !important; padding-left: 18px !important; }
/* «Nuestra recomendación» de la ficha jugada: a todo el ancho (antes, un 55 % y la derecha vacía); las dos apuestas, una al lado de la otra */
.ax .ax-rec .rc-card.rc-done, .ax-rec .rc-card.rc-done { max-width: none !important; grid-template-columns: repeat(auto-fit, minmax(min(100%, 340px), 1fr)); align-items: stretch; }
.ax .lx-vg { gap: 8px; }
.ax .lx-vg > b { display: inline-block; padding-bottom: 3px; box-shadow: inset 0 -3px 0 #f0b23e; color: #12263a; margin-right: 8px; }
.ax .lx-chip { background: #fff !important; color: #1b2733 !important; box-shadow: inset 3px 0 0 #f0b23e, 0 1px 2px rgba(18,38,58,.1), 0 4px 12px -8px rgba(18,38,58,.45); padding: 5px 10px 5px 13px; }
"""

COL_JS = r"""<script>
(() => {
  // 48 · la columna de la lectura: enseña lo que va con la parte del análisis que se está leyendo
  const RM = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const cuenta = p => {
    if (RM) return;
    p.querySelectorAll('b[data-n]').forEach(b => {
      const s = b.dataset.n, n = parseFloat(s), d = s.includes('.') ? 1 : 0; let t0 = null;
      const f = t => { t0 = t0 || t; const q = Math.min(1, (t - t0) / 800), v = n * (1 - Math.pow(1 - q, 3));
        b.textContent = v.toFixed(d).replace('.', ','); if (q < 1) requestAnimationFrame(f); };
      requestAnimationFrame(f);
    });
  };
  const pon = (col, t) => {
    const cur = col.querySelector('.lc-p.on');
    if (cur && cur.dataset.t === t) return;
    const p = [...col.querySelectorAll('.lc-p')].find(x => x.dataset.t === t);
    if (!p) return;
    col.querySelectorAll('.lc-p').forEach(x => x.classList.toggle('on', x === p));
    col.querySelectorAll('.lc-ch button').forEach(x => x.classList.toggle('on', x.dataset.t === t));
    cuenta(p);
  };
  // el título de cada bloque: «Lo que esperábamos y lo que pasó · …» cuenta como «Lo que esperábamos y lo que pasó»
  const TIT = new WeakMap();
  const tit = s => { if (TIT.has(s)) return TIT.get(s);
    const h = s.querySelector(':scope > .axc-h h3, :scope > h3, :scope > summary h3'); const c = s.closest('.lc-wrap').querySelector('.lc-col');
    let t = h ? h.firstChild && h.firstChild.nodeType === 3 ? h.firstChild.textContent.trim() : h.textContent.trim() : '';
    if (t === 'Previsto y real') t = 'Lo que esperábamos y lo que pasó';   // el bloque del final de la crónica (21/12/2026) es el de ese botón
    const k = c ? [...c.querySelectorAll('.lc-p')].map(x => x.dataset.t).find(x => t.startsWith(x)) || t : t;
    TIT.set(s, k); return k; };
  const columnas = document.getElementsByClassName('lc-col');   // colección viva
  const activo = () => { for (const c of columnas) if (c.offsetParent) return c; return null; };
  let pend = false;      // mientras se desplaza solo tras pulsar una etiqueta, no se toca
  const lee = s => {
    if (pend) return null;
    const col = activo(); if (!col) return null;
    const W = col.closest('.lc-wrap'), secs = [...W.querySelectorAll(W.dataset.sec || '.ax > .axc')];
    const y = s.vh * 0.42; let t = null;
    for (const x of secs) { if (x.getBoundingClientRect().top < y) t = tit(x); }
    if (s.vh + s.y >= s.alto - 4 && secs.length) t = tit(secs[secs.length - 1]);
    const ps = [...col.querySelectorAll('.lc-p')].map(x => x.dataset.t);
    if (t && !ps.includes(t)) { const i = secs.findIndex(s => tit(s) === t);
      for (let j = i; j >= 0; j--) { const tt = tit(secs[j]); if (ps.includes(tt)) { t = tt; break; } } }
    return [col, ps.includes(t) ? t : ps[0]];
  };
  const pinta = d => {
    if (!d) return;
    const [col, t] = d;
    if (!col.classList.contains('vis')) { col.classList.add('vis'); cuenta(col.querySelector('.lc-p.on') || col); }
    pon(col, t);
  };
  (window.__labSc = window.__labSc || []).push({lee, pinta});
  document.addEventListener('click', ev => {
    const b = ev.target.closest('.lc-ch button'); if (b) {
      const col = b.closest('.lc-col'), t = b.dataset.t;
      const W = col.closest('.lc-wrap'), s = [...W.querySelectorAll(W.dataset.sec || '.ax > .axc')].find(x => tit(x) === t);
      pon(col, t);
      if (s) { if (window.__abreDet) window.__abreDet(s); pend = true; const f = s.closest('.detail');
        if (window.LabIr && f && window.LabResta) window.LabIr(s, {resta: () => window.LabResta(f)});
        else s.scrollIntoView();
        setTimeout(() => { pend = false; }, 900); }
      return;
    }
    if (ev.target.closest('.fnav [data-ft="analisis"], .fnav [data-ft="cronica"]')) setTimeout(() => window.LabScroll && window.LabScroll.pide(), 80);
  });
  const reloj = () => document.querySelectorAll('.lc-cd[data-ko]').forEach(c => {
    if (!c.offsetParent) return;
    const s = (new Date(c.dataset.ko) - new Date()) / 1000;
    if (s <= 0) { c.textContent = ''; return; }
    const d = Math.floor(s / 86400), h = Math.floor(s % 86400 / 3600), m = Math.floor(s % 3600 / 60);
    c.textContent = 'Faltan ' + (d ? d + ' d ' : '') + h + ' h ' + m + ' min';
  });
  setInterval(reloj, 30000);
  document.addEventListener('click', ev => { if (ev.target.closest('.fnav [data-ft="analisis"]')) setTimeout(reloj, 60); });
})();
</script>"""


# ---------------------------------------------------------------------------------------------------------------------
# 49 · la frase destacada (forma 4 del boceto del 14/12/2026): una frase del propio texto, en grande entre párrafos
# Se elige en el navegador al montar la ficha: de la previa (pestaña Análisis) y de la crónica, una frase de 60 a 150
# letras, sin porcentajes, mejor si lleva una cifra. No cambia el texto sellado: lo repite como cita, como en prensa.
# ---------------------------------------------------------------------------------------------------------------------
DEST_CSS = """
blockquote.fr-dest { margin: 20px 0 22px; padding: 6px 0 6px 18px; border-left: 5px solid #f0b23e; color: #12263a; quotes: none;
  font: 400 23px/1.22 Anton, Impact, sans-serif; text-transform: uppercase; letter-spacing: .01em; text-align: justify !important; hyphens: manual; }
blockquote.fr-dest::before { content: "«"; color: #f0b23e; margin-right: 2px; } blockquote.fr-dest::after { content: "»"; color: #f0b23e; margin-left: 2px; }
@media (max-width: 700px) { blockquote.fr-dest { font-size: 19px; margin: 16px 0 18px; padding-left: 14px; } }
@media (prefers-reduced-motion: no-preference) { blockquote.fr-dest.vis { animation: fr-in .7s ease-out backwards; } }
@keyframes fr-in { from { opacity: 0; transform: translateX(-14px); } }
/* pestañas de la ficha en el móvil: se apagan al borde cuando hay más a la derecha (14/12/2026). Con un degradado del
   blanco de la barra encima, no con una máscara: la máscara volvía transparente el fondo de la barra fija y por el borde
   asomaba el texto de la página (revisión del 17/12/2026) */
@media (max-width: 760px) {
  .fnav.mas::after, .fnav.mas-i::before { content: ""; position: sticky; flex: 0 0 44px; align-self: stretch; pointer-events: none; z-index: 1; }
  .fnav.mas::after { right: 0; margin-left: -44px; background: linear-gradient(90deg, rgba(255,255,255,0), var(--surface, #fff) 85%); }
  .fnav.mas-i::before { left: 0; margin-right: -44px; background: linear-gradient(270deg, rgba(255,255,255,0), var(--surface, #fff) 85%); }
}
"""

EQ_JS = r"""<script>
(() => {   // «Resumen» a dos columnas equilibradas (14/12/2026): si la izquierda queda mucho más larga, las bajas pasan a la derecha
  const eq = () => document.querySelectorAll('.detail:not([hidden]) .fr-grid:not([data-eq])').forEach(g => {
    const l = g.querySelector(':scope > .fr-l'), r = g.querySelector(':scope > .fr-r');
    if (!l || !r || !l.offsetHeight || getComputedStyle(g).gridTemplateColumns.trim().split(/\s+/).length < 2) return;
    g.dataset.eq = '1';
    const bj = l.querySelector('.bj2'); if (!bj) return;
    const h = bj.offsetHeight, d = l.offsetHeight - r.offsetHeight;
    if (d < h + 40) return;   // solo si después sigue mandando la izquierda o quedan parejas
    const p = document.createElement('div'); p.className = 'panel bj2-p'; p.appendChild(bj); r.appendChild(p);
  });
  const luego = () => setTimeout(eq, 160);
  addEventListener('hashchange', luego); addEventListener('load', luego);
  document.addEventListener('click', ev => { if (ev.target.closest('a[href^="#"], .fnav button')) luego(); });
})();
</script>"""

DEST_JS = r"""<script>
(() => {
  const NO = /^(Si|Pero|Y|Aunque|Eso|Esto|Ahí|Así|O)\b/;
  // en frases sin «mirar atrás» en la expresión: un iPhone anterior a iOS 16.4 no la entiende y se perdía el bloque entero (25/12/2026)
  const trozos = t => t.replace(/([.!?])\s+(?=[A-ZÁÉÍÓÚÑ¿¡])/g, '$1\u0001').split('\u0001');
  // sin la etiqueta de delante («Resultado:») ni lo que va entre paréntesis («(27')»); con un % solo si no habla de quién gana
  const frases = t => trozos(t.replace(/\s+/g, ' ').replace(/^\s*[A-Za-zÁÉÍÓÚáéíóúñ ]{3,20}:\s*/, '').replace(/\s*\([^)]*\)/g, ''))
    .map(x => x.trim())
    .filter(x => x.length >= 60 && x.length <= 150 && !/«|»|:|;/.test(x) && !(/%/.test(x) && /ganar|gana |probab|opciones|favorit/.test(x)) && !NO.test(x));
  // 20/12/2026 (C15): en la crónica, la frase destacada no es la que abre la crónica ni una que ya esté en «Cómo fue»: sale de más abajo
  const norm = t => t.replace(/\s+/g, ' ').replace(/\s*\([^)]*\)/g, '').replace(/[.!?]+$/, '').trim().toLowerCase();
  const yaVisto = cont => {
    const s = new Set(), d = cont.closest('.detail');
    if (d) d.querySelectorAll('.cf-t').forEach(p => trozos(p.textContent.replace(/\s+/g, ' ')).forEach(x => s.add(norm(x))));
    const p0 = cont.querySelector(':scope > p:not(.verdict):not(.note)');
    if (p0) s.add(norm(trozos(p0.textContent.replace(/\s+/g, ' ').replace(/^\s*[A-Za-zÁÉÍÓÚáéíóúñ ]{3,20}:\s*/, ''))[0]));
    return s;
  };
  const destaca = (cont, sel, min = 4, excl = null) => {
    if (!cont || cont.dataset.frd) return; cont.dataset.frd = '1';
    const els = [...cont.querySelectorAll(sel)].filter(e => e.textContent.trim().length > 120);
    if (els.length < min) return;
    let best = null, bs = -1;
    (min < 4 ? els : els.slice(1, -1)).forEach((el, i) =>   // la crónica es corta: cualquiera de sus párrafos
      frases(el.textContent).forEach(f => {
      if (excl && excl.has(norm(f))) return;
      const sc = (/\d/.test(f) ? 2 : 0) + (f.length >= 75 && f.length <= 125 ? 1 : 0) + (excl ? (i > 0 ? .5 : 0) : (i < 5 ? .5 : 0));
      if (sc > bs) { bs = sc; best = { el, f }; }
    }));
    if (!best) return;
    const q = document.createElement('blockquote'); q.className = 'fr-dest just';
    q.textContent = best.f.replace(/[.]$/, '');
    (best.el.tagName === 'LI' ? best.el.closest('ul, ol') : best.el).after(q);
    if (window.LabLuz) window.LabLuz(q);   // se enciende palabra a palabra al llegar leyendo (futbol/premium.py)
    if ('IntersectionObserver' in window) {
      const io = new IntersectionObserver(es => es.forEach(x => { if (x.isIntersecting) { q.classList.add('vis'); io.disconnect(); } }));
      io.observe(q);
    }
  };
  const prepara = root => {
    // en la previa plegada de un partido jugado no: la frase va en la crónica, que es lo que se lee
    root.querySelectorAll('.ax').forEach(c => { if (!c.closest('.lx-prev')) destaca(c, c.querySelector('.ax-claves') ? '.axc .ax-claves ul.an-ul > li, .axc .ax-claves p.an-p' : '.axc ul.an-ul > li, .axc p.an-p'); });   // orden nuevo (20/12/2026): la frase sale del texto de «Dónde se decide» o «Cómo puede ir'
    root.querySelectorAll('.cronica').forEach(c => destaca(c, ':scope > p:not(.verdict):not(.note)', 3, yaVisto(c)));
  };
  prepara(document); (window.__secIni = window.__secIni || []).push(prepara);
  const borde = n => { const r = n.scrollWidth - n.clientWidth; n.classList.toggle('mas', r > 4 && n.scrollLeft < r - 4); n.classList.toggle('mas-i', n.scrollLeft > 4); };
  const navs = root => root.querySelectorAll('.fnav').forEach(n => { borde(n); if (!n.dataset.mb) { n.dataset.mb = '1'; n.addEventListener('scroll', () => borde(n), { passive: true }); } });
  navs(document); window.__secIni.push(root => requestAnimationFrame(() => navs(root)));
  addEventListener('resize', () => navs(document), { passive: true });
})();
</script>"""


# «Los onces» del partido jugado y las cifras dentro del marcador (25/12/2026): su CSS y su JS van con los de las fichas
from . import marcador_cifras as _mq, partido_campo as _pcm   # noqa: E402

CSS += _pcm.CSS + _mq.CSS
JS += _mq.JS
