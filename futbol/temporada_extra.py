"""Bloques nuevos de la temporada (bocetos aprobados el 10/12/2026).

- Temporada: la tabla en el tiempo (16 A), récords de la temporada (11), puntos remontados y escapados (40 B) y, solo en
  Segunda, la pelea por subir (50 A).
- Estadísticas: la carrera del pichichi (22 A), el muro de los porteros (48 B), los rematadores, plegados (49 B), y el
  comparador de equipos (15).
- Equipos: la liga en el mapa con los viajes, plegada (35 A).
- Para la Portada (la monta quien lleva portada.py): la temporada en cifras (28 A) y los datos del día.

Todo se calcula al compilar, de la base de la liga que toca (`config.SEGUNDA`), para la temporada en curso. Si una liga
no tiene el dato de un bloque, el bloque no sale: nunca se rellena con cifras inventadas.
Las dos «carreras» animadas (la tabla en el tiempo y el pichichi) no arrancan solas ni se repiten: se ven al pulsar
«Reproducir», una sola vez, y se paran al final (condición del usuario al aprobarlas, 10/12/2026). Entre tanto enseñan
la situación de hoy.
"""
from __future__ import annotations

import colorsys
import functools
import html
import json
import math

import pandas as pd

from . import config, crests, db, nombres

e = html.escape
NAVY = "#12263a"


def _seguro(defecto=""):
    """Un bloque que falla no tumba el panel: avisa y se queda fuera."""
    def deco(fn):
        @functools.wraps(fn)
        def w(*a, **k):
            try:
                return fn(*a, **k)
            except Exception as ex:
                print(f"[aviso] {fn.__name__}: {ex}")
                return defecto() if callable(defecto) else defecto
        return w
    return deco


# ----------------------------------------------------------------------------- utilidades
def _mil(n) -> str:
    return f"{int(round(float(n))):,}".replace(",", ".")


def _coma(v, d: int = 1) -> str:
    return f"{float(v):.{d}f}".replace(".", ",")


def _pl(n: int, uno: str, varios: str) -> str:
    return f"{n} {uno if n == 1 else varios}"


def _js(o) -> str:
    return json.dumps(o, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


def _pts(a: int, b: int) -> int:
    return 3 if a > b else (1 if a == b else 0)


def _slug(t: str) -> str:
    from .crests import tslug
    return tslug(t)


def _cr(t: str, s: int = 22, link: bool = False) -> str:
    from . import crests
    i = crests.img(t, s)
    return f"<a class='tx-cra' href='#{_slug(t)}' aria-label='{e(t)}'>{i}</a>" if link else i


def _c(t: str) -> str:
    """Nombre corto para tablas y listados («Barça», «Atlético»), escapado."""
    return e(nombres.corto(t))


def _eq(t: str) -> str:
    return f"<a class='tx-a' href='#{_slug(t)}'>{_c(t)}</a>"


def _pid(x) -> str:
    try:
        return str(int(float(x)))
    except (TypeError, ValueError):
        return str(x)


def _jug(pid, nombre: str) -> str:
    return f"<a class='pl' href='#j/{e(_pid(pid))}'>{e(str(nombre))}</a>"


def _de(t: str) -> str:
    """«del Sevilla», «de la Real Sociedad», «de Las Palmas», «del Barça»: como se habla."""
    return nombres.del_(t)


def _lum(c: str) -> float:
    r, g, b = (int(c[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return .299 * r + .587 * g + .114 * b


def _rel(rgb) -> float:
    f = [v / 12.92 if v <= .03928 else ((v + .055) / 1.055) ** 2.4 for v in rgb]
    return .2126 * f[0] + .7152 * f[1] + .0722 * f[2]


def _barra(t: str) -> str:
    """Color del club para una barra sin texto: los muy claros (equipaciones blancas o amarillas) pasan al azul marino."""
    from . import crests
    c = crests.color(t)
    return NAVY if _lum(c) > .72 else c


def _tinta(t: str) -> str:
    """Color del club para una barra con texto blanco encima: se oscurece hasta que el blanco se lee (contraste 4,5)."""
    c = _barra(t)
    if c == NAVY:
        return c
    h, l, s = colorsys.rgb_to_hls(*(int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)))
    while 1.05 / (_rel(colorsys.hls_to_rgb(h, l, s)) + .05) < 4.7 and l > .06:
        l -= .02
    return "#" + "".join(f"{round(v * 255):02x}" for v in colorsys.hls_to_rgb(h, l, s))


def _sids() -> dict:
    """Ficha de cada partido de la temporada en el panel (#p-…), si la tiene."""
    try:
        from . import report as R
        out = {}
        for J in R.JD.values():
            for x in list(J.get("up", [])) + list(J.get("done", [])):
                i = x.get("info") or {}
                if i.get("mid") and i.get("sid"):
                    out[i["mid"]] = i["sid"]
        return out
    except Exception:
        return {}


def _temporada(matches: pd.DataFrame):
    """Temporada en curso: su nombre, los partidos jugados (por fecha) y los equipos."""
    jug = matches[matches.played.astype(bool)]
    season = jug.season.max()
    p = jug[jug.season == season].copy()
    p["date"] = pd.to_datetime(p.date)
    p = p.sort_values(["date", "match_id"]).reset_index(drop=True)
    todos = matches[matches.season == season]
    return season, p, sorted(set(todos.home) | set(todos.away))


def _tabla(p: pd.DataFrame, eqs=()) -> tuple[list, dict]:
    """Clasificación con el mismo orden que la del panel: puntos, diferencia de goles, goles a favor."""
    st = {t: {"pj": 0, "pts": 0, "gf": 0, "gc": 0} for t in eqs}
    for r in p.itertuples():
        for t, a, b in ((r.home, int(r.fthg), int(r.ftag)), (r.away, int(r.ftag), int(r.fthg))):
            d = st.setdefault(t, {"pj": 0, "pts": 0, "gf": 0, "gc": 0})
            d["pj"] += 1; d["gf"] += a; d["gc"] += b; d["pts"] += _pts(a, b)
    orden = sorted(st, key=lambda t: (-st[t]["pts"], -(st[t]["gf"] - st[t]["gc"]), -st[t]["gf"], t))
    return orden, st


def _cortes(p: pd.DataFrame, eqs) -> list[tuple[str, pd.Timestamp]]:
    """Fecha en que se cerró cada jornada (sin los aplazados que se jugaron mucho después). Los partidos adelantados o
    aplazados entran en la tabla el día que se jugaron. Si hay partidos jugados después del último cierre, «Hoy»."""
    md = pd.to_numeric(p.matchday, errors="coerce")
    por = max(1, len(eqs) // 2)
    out = []
    for j in sorted(int(x) for x in md.dropna().unique()):
        g = p[md == j]
        if len(g) < por - 2:          # jornada a medias o partidos sueltos de otra jornada
            continue
        med = g.date.sort_values().iloc[len(g) // 2]      # el grueso de la jornada, sin el adelantado ni el aplazado
        fin = g[(g.date - med).abs() <= pd.Timedelta(days=4)].date.max()
        if out and fin <= out[-1][1]:
            continue
        out.append((f"J{j}", fin))
    if p.empty:
        return out
    if not out or p.date.max() > out[-1][1]:
        out.append(("Hoy", p.date.max()))
    return out


def _goles(p: pd.DataFrame) -> dict:
    """Orden de los goles de cada partido ('home'/'away') según la narración, solo si cuadra con el resultado."""
    if p.empty:
        return {}
    season = p.season.iloc[0]
    g = db.query("SELECT match_id, minuto, side FROM pbp_goals WHERE match_id LIKE ? ORDER BY match_id, minuto", (f"{season}%",))
    out = {}
    fin = {r.match_id: (int(r.fthg), int(r.ftag)) for r in p.itertuples()}
    for mid, q in g.groupby("match_id"):
        if mid not in fin:
            continue
        lados = list(q.sort_values("minuto").side)
        if (lados.count("home"), lados.count("away")) == fin[mid]:
            out[mid] = {"lados": lados, "min": list(q.sort_values("minuto").minuto)}
    return out


def _remontadas(p: pd.DataFrame, G: dict, eqs) -> dict:
    """Por equipo: puntos sumados en partidos en los que fue por detrás y puntos perdidos en los que fue por delante."""
    R = {t: {"g": 0, "p": 0, "gp": [], "pp": [], "sin": 0} for t in eqs}
    for r in p.itertuples():
        if r.match_id not in G:
            R.setdefault(r.home, {"g": 0, "p": 0, "gp": [], "pp": [], "sin": 0})["sin"] += 1
            R.setdefault(r.away, {"g": 0, "p": 0, "gp": [], "pp": [], "sin": 0})["sin"] += 1
            continue
        h = a = 0
        hl = al = False      # ¿el local fue por detrás alguna vez? ¿y el visitante?
        for s in G[r.match_id]["lados"]:
            h += s == "home"; a += s == "away"
            hl |= h < a; al |= a < h
        fh, fa = _pts(int(r.fthg), int(r.ftag)), _pts(int(r.ftag), int(r.fthg))
        x = [r.match_id, r.home, int(r.fthg), int(r.ftag), r.away]
        for t, detras, f in ((r.home, hl, fh), (r.away, al, fa)):
            if detras and f > 0:
                R[t]["g"] += f; R[t]["gp"].append(x + [f])
        for t, delante, f in ((r.home, al, fh), (r.away, hl, fa)):
            if delante and f < 3:
                R[t]["p"] += 3 - f; R[t]["pp"].append(x + [3 - f])
    return R


def _viajes(p: pd.DataFrame, eqs) -> tuple[dict, dict]:
    """Kilómetros en línea recta de cada partido jugado fuera (de la ciudad del club a la del rival)."""
    from . import context
    co = context.team_coords()
    V = {t: [] for t in eqs if t in co}
    for r in p.itertuples():
        if r.away in V and r.home in co:
            V[r.away].append([r.home, int(round(context.km(co[r.away], co[r.home])))])
    return V, co


def distancias_liga(matches: pd.DataFrame) -> dict:
    """Lo que le falta (o le sobra) a cada equipo respecto a las zonas de la tabla, en una frase corta (21/12/2026, P9: era «La
    pelea por subir» de Segunda y ahora va en cada fila de «Cómo puede acabar la liga», en Primera y en Segunda). Segunda: «a 7 del
    2.º», «a 3 del playoff», «a 2 de salir»; los dos primeros, «4 sobre el 3.º». Primera: «a 3 de la Champions», «a 2 de Europa»,
    «a 4 de salir»; los de Champions, «2 sobre el 5.º». Los filiales no cuentan para subir: su plaza pasa al siguiente."""
    season, p, eqs = _temporada(matches)
    if p.empty:
        return {}
    orden, st = _tabla(p, eqs)
    n = len(orden)
    arriba, medio, abajo = config.ZONAS_TABLA
    puede = [t for t in orden if not (config.SEGUNDA and config.es_filial(t))]       # los filiales no pueden subir
    P = {t: i + 1 for i, t in enumerate(orden)}
    pts = lambda t: st[t]["pts"]
    z1, z2 = set(puede[:arriba]), set(puede[arriba:arriba + medio])
    baja = set(orden[n - abajo:]) if abajo else set()
    out = {}
    cola = f"empatado con el {{}}.º"
    for t in orden:
        v = pts(t)
        if t in baja:
            ref = orden[n - abajo - 1]
            d = pts(ref) - v
            out[t] = f"a {d} de salir" if d else cola.format(P[ref])
        elif t in z1:
            ref = puede[arriba] if len(puede) > arriba else None
            if ref is not None:
                d = v - pts(ref)
                out[t] = f"{d} sobre el {P[ref]}.º" if d else cola.format(P[ref])
        elif config.SEGUNDA and config.es_filial(t) and len(puede) > arriba + medio - 1 and P[t] < P[puede[arriba + medio - 1]]:
            out[t] = "filial: no puede subir"
        elif t in z2 or not medio:
            ref = puede[arriba - 1] if arriba else None
            if ref is not None:
                d = pts(ref) - v
                out[t] = (f"a {d} del {P[ref]}.º" if config.SEGUNDA else f"a {d} de la Champions") if d else cola.format(P[ref])
        else:
            ref = puede[arriba + medio - 1] if len(puede) >= arriba + medio else None
            if ref is not None:
                d = pts(ref) - v
                out[t] = f"a {d} del playoff" if (config.SEGUNDA and d) else f"a {d} de Europa" if d else cola.format(P[ref])
    return out


@_seguro(None)
def cifras_extra(matches: pd.DataFrame) -> dict | None:
    """Para «Equipos en cifras» (21/12/2026, P10 y P11): por equipo, los puntos de sus últimos cinco partidos (la forma) y los puntos
    remontados y escapados, calculados como siempre (`_remontadas`, con la narración de los goles)."""
    season, p, eqs = _temporada(matches)
    if p.empty:
        return None
    pts = {}
    for r in p.itertuples():
        for t, a, b in ((r.home, int(r.fthg), int(r.ftag)), (r.away, int(r.ftag), int(r.fthg))):
            pts.setdefault(t, []).append(_pts(a, b))
    out = {t: {"forma": sum(v[-5:])} for t, v in pts.items() if len(v) >= 5}
    G = _goles(p)
    if len(G) >= max(10, len(p) // 2):
        R = _remontadas(p, G, eqs)
        for t in eqs:
            out.setdefault(t, {}).update(rem=R[t]["g"], esc=R[t]["p"])
    return out or None


# ----------------------------------------------------------------------------- 16 · la tabla en el tiempo
@_seguro()
def tabla_tiempo_html(matches: pd.DataFrame, cuerpo: bool = False) -> str:
    """La clasificación tras cada jornada, con una barra para moverse y «Reproducir» (opción A, «máquina del tiempo»)."""
    season, p, eqs = _temporada(matches)
    cortes = _cortes(p, eqs)
    if len(cortes) < 2:
        return ""
    pasos = []
    for _, fin in cortes:
        orden, st = _tabla(p[p.date <= fin], eqs)
        pasos.append([[t, st[t]["pts"]] for t in orden])
    z = list(config.ZONAS_TABLA)
    n = len(pasos[-1])

    def zona(i):
        return "z1" if i < z[0] else "z2" if i < z[0] + z[1] else "z3" if i >= n - z[2] else ""
    ant = {r[0]: i for i, r in enumerate(pasos[-2])}
    filas = ""
    for i, (t, pts) in enumerate(pasos[-1]):
        d = ant.get(t, i) - i
        filas += (f"<div class='tx-tt-r {zona(i)}' data-k='{e(t)}' style='transform:translateY({i * 28}px)'><span class='n'>{i + 1}</span>{_cr(t, 22)}"
                  f"{_eq(t)}<em>{pts}</em><small class='{'up' if d > 0 else 'dn' if d < 0 else 'eq'}'>{'▲' + str(d) if d > 0 else '▼' + str(-d) if d < 0 else '='}</small></div>")
    nombres = ("Ascenso directo", "Promoción", "Descenso") if config.SEGUNDA else ("Champions", "Europa", "Descenso")
    ley = "".join(f"<span><i class='{c}'></i>{x}</span>" for c, x in zip(("z1", "z2", "z3"), nombres))
    data = {"l": [c[0] for c in cortes], "t": pasos, "z": z}
    # B13 (20/12/2026): a la vista, la mayor subida de la temporada (entre dos jornadas seguidas)
    mejor = None
    for j in range(1, len(pasos)):
        if not (str(cortes[j][0]).startswith("J") and str(cortes[j][0])[1:].isdigit() and int(str(cortes[j][0])[1:]) >= 5):   # «Hoy» junta partidos sueltos; y las primeras jornadas mueven la tabla entera
            continue
        antes = {r[0]: i for i, r in enumerate(pasos[j - 1])}
        for i, r in enumerate(pasos[j]):
            d = antes.get(r[0], i) - i
            if d > 0 and (mejor is None or d > mejor[0]):
                mejor = (d, r[0], cortes[j][0], i + 1)
    res = (f"<p class='pl-res'>La mayor subida: {_eq(mejor[1])}, {_pl(mejor[0], 'puesto', 'puestos')} de golpe en la jornada {e(str(mejor[2])[1:])}</p>"
           if mejor else "")
    _in = f"""{res}
<details class="pl-dd pl-s"><summary>Ver la tabla en el tiempo</summary><div class="pl-in"><p class="lead2">Mueve la barra o pulsa «Reproducir» y los equipos suben y bajan hasta el puesto que tenían al acabar cada jornada.</p><div class="box tx-tt"><div class="tx-ctl"><button type="button" class="tx-btn tx-play" aria-pressed="false"><svg width="10" height="11" viewBox="0 0 10 11" aria-hidden="true" style="vertical-align:-1px;margin-right:6px"><path d="M1 .5 9.5 5.5 1 10.5Z" fill="currentColor"/></svg>Reproducir</button>
<input type="range" min="0" max="{len(pasos) - 1}" value="{len(pasos) - 1}" step="1" aria-label="Jornada"><span class="tx-jj">{cortes[-1][0]}</span></div>
<div class="tx-tt-b" style="height:{n * 28}px">{filas}</div>
<div class="tx-ley">{ley}</div>
<p class="tx-nota">La cifra de la derecha dice cuántos puestos ha ganado o perdido respecto a la jornada anterior. Los partidos aplazados
o adelantados cuentan el día que se jugaron.</p><script type="application/json" class="tx-d">{_js(data)}</script></div></div></details>"""
    if cuerpo:     # 21/12/2026 (P8): la vista «Puestos» de «La liga jornada a jornada»
        return _in
    return f"""<section id="t-tiempo"><div class="sub-h"><h2>La tabla en el tiempo</h2></div>{_in}</section>"""


# ----------------------------------------------------------------------------- 11 · récords de la temporada
@_seguro()
def records_html(matches: pd.DataFrame) -> str:
    season, p, eqs = _temporada(matches)
    if len(p) < len(eqs):
        return ""
    orden, _ = _tabla(p, eqs)
    pos = {t: i for i, t in enumerate(orden)}
    sids = _sids()
    res = {}
    for r in p.itertuples():
        for t, a, b in ((r.home, r.fthg, r.ftag), (r.away, r.ftag, r.fthg)):
            res.setdefault(t, []).append(("G" if a > b else "E" if a == b else "P", r.date))
    MES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre")
    dia = lambda d: f"{d.day} de {MES[d.month - 1]}"

    def racha(ok):        # por fechas y no por jornadas: los adelantados y aplazados descuadran la cuenta de jornadas
        best = {}
        for t, L in res.items():
            c = m = 0
            ini = fin = None
            for i, (x, _) in enumerate(L):
                c = c + 1 if x in ok else 0
                if c > m:
                    m, ini, fin = c, i - c + 1, i
            best[t] = (m, ini, fin, fin == len(L) - 1, L)
        t = min(best, key=lambda k: (-best[k][0], pos.get(k, 99)))
        m, i1, i2, sigue, L = best[t]
        if not m:
            cuando = "ninguno"
        elif sigue and i1 == 0:
            cuando = "desde el primer partido, y sigue"
        elif sigue:
            cuando = f"desde el {dia(L[i1][1])}, y sigue"
        elif m > 1:
            cuando = f"del {dia(L[i1][1])} al {dia(L[i2][1])}"
        else:
            cuando = _pl(m, "partido", "partidos")
        otros = [k for k in best if k != t and m and best[k][0] == m]      # empatados (11/12/2026: Albacete y Ceuta, 10)
        if 0 < len(otros) <= 2:
            cuando += " · igual que " + " y ".join(nombres.el(k) for k in sorted(otros, key=lambda k: pos.get(k, 99)))
        return t, m, cuando
    q = p.assign(dif=(p.fthg - p.ftag).abs(), tot=p.fthg + p.ftag)
    g1 = q.sort_values(["dif", "tot", "date"], ascending=False).iloc[0]
    g2 = q.sort_values(["tot", "dif", "date"], ascending=False).iloc[0]
    casa, fuera, cero = {}, {}, {}
    for r in p.itertuples():
        casa.setdefault(r.home, [0, 0]); fuera.setdefault(r.away, [0, 0])
        casa[r.home][0] += _pts(r.fthg, r.ftag); casa[r.home][1] += 1
        fuera[r.away][0] += _pts(r.ftag, r.fthg); fuera[r.away][1] += 1
        cero[r.home] = cero.get(r.home, 0) + (r.ftag == 0); cero[r.away] = cero.get(r.away, 0) + (r.fthg == 0)
    bc = min(casa, key=lambda t: (-casa[t][0] / casa[t][1], -casa[t][0], pos.get(t, 99)))
    bf = min(fuera, key=lambda t: (-fuera[t][0] / fuera[t][1], -fuera[t][0], pos.get(t, 99)))
    bz = min(cero, key=lambda t: (-cero[t], pos.get(t, 99)))
    rv, rs, rn = racha({"G"}), racha({"G", "E"}), racha({"E", "P"})

    def gana(r):
        return r.home if r.fthg >= r.ftag else r.away
    tarjetas = [
        ("Más victorias seguidas", rv[0], str(rv[1]), f"{_c(rv[0])} · {rv[2]}", None),
        ("Más partidos sin perder", rs[0], str(rs[1]), f"{_c(rs[0])} · {rs[2]}", None),
        ("Mayor goleada", gana(g1), f"{int(g1.fthg)}-{int(g1.ftag)}", f"{_c(g1.home)} - {_c(g1.away)}", g1.match_id),
        ("Partido con más goles", gana(g2), f"{int(g2.fthg)}-{int(g2.ftag)}", f"{_c(g2.home)} - {_c(g2.away)}", g2.match_id),
        ("Mejor en casa", bc, str(casa[bc][0]), f"{_c(bc)} · puntos de {3 * casa[bc][1]}", None),
        ("Mejor fuera", bf, str(fuera[bf][0]), f"{_c(bf)} · puntos de {3 * fuera[bf][1]}", None),
        ("Más porterías a cero", bz, str(cero[bz]), f"{_c(bz)} · en {len(res[bz])} partidos", None),
        ("Más partidos sin ganar", rn[0], str(rn[1]), f"{_c(rn[0])} · {rn[2]}", None),
    ]
    cards = ""
    for k, t, v, u, mid in tarjetas:
        href = "#" + (sids.get(mid) if mid and sids.get(mid) else _slug(t))
        cards += (f"<a class='tx-rc' href='{e(href)}'>{_cr(t, 46)}<small>{k}</small><b>{v}</b><span>{u}</span></a>")
    return f"""<section id="t-records"><div class="sub-h"><h2>Récords de la temporada</h2></div>
<div class="box tx-recb"><div class="tx-rec-grid">{cards}</div></div></section>"""


# ----------------------------------------------------------------------------- 40 · puntos remontados y escapados
@_seguro()
def remontadas_html(matches: pd.DataFrame) -> str:
    """Opción B, «los dos extremos»: el que más puntos ha sacado yendo por detrás y al que más se le han escapado."""
    season, p, eqs = _temporada(matches)
    G = _goles(p)
    if len(G) < max(10, len(p) // 2):
        return ""
    R = _remontadas(p, G, eqs)
    orden, _ = _tabla(p, eqs)
    pos = {t: i for i, t in enumerate(orden)}
    g = min(R, key=lambda t: (-R[t]["g"], pos.get(t, 99)))
    q = min(R, key=lambda t: (-R[t]["p"], -pos.get(t, 99)))
    if not R[g]["g"] or not R[q]["p"]:
        return ""
    sids = _sids()

    def li(x, signo):
        mid, h, a_, b_, aw, n = x
        txt = f"{_c(h)} {a_}-{b_} {_c(aw)}"
        if sids.get(mid):
            txt = f"<a class='tx-a' href='#{e(sids[mid])}'>{txt}</a>"
        return f"<li><span>{txt}</span><em>{signo}{n}</em></li>"

    def bloque(cls, titulo, t, v, lista, signo):
        return (f"<div class='{cls}'><small>{titulo}</small><div class='hd'>{_cr(t, 46, True)}<div><b>{v}</b><span>{_eq(t)}</span></div></div>"
                f"<ul class='tx-rm-list'>{''.join(li(x, signo) for x in lista)}</ul></div>")
    duo = (bloque("g", "El que más remonta", g, _pl(R[g]["g"], "punto", "puntos"), R[g]["gp"], "+")
           + bloque("p", "Al que más se le escapa", q, _pl(R[q]["p"], "punto", "puntos"), R[q]["pp"], "−"))
    nota = (f"Cuentan {len(G)} de los {len(p)} partidos: del resto no tenemos el minuto de cada gol."
            if len(G) < len(p) else "Cuentan todos los partidos jugados.")
    res = (f"<p class='pl-res'>{_eq(g)}, {_pl(R[g]['g'], 'punto remontado', 'puntos remontados')} y {R[g]['p']} escapados</p>" if g == q else
           f"<p class='pl-res'>{_eq(g)}, {_pl(R[g]['g'], 'punto remontado', 'puntos remontados')} · a {_eq(q)} se le escapan {R[q]['p']}</p>")   # B13 (20/12/2026)
    return f"""<section id="t-remontadas"><div class="sub-h"><h2>Puntos remontados y puntos que se escapan</h2></div>{res}
<details class="pl-dd pl-s"><summary>Ver remontados y escapados</summary><div class="pl-in"><p class="lead2">Remontados: los que sumó un equipo en partidos en los que fue por detrás en el marcador. Escapados: los que perdió en
partidos en los que fue por delante.</p><div class="box tx-duo">{duo}<p class="tx-nota">{nota}</p></div></div></details></section>"""


# ----------------------------------------------------------------------------- 50 · la pelea por subir (Segunda)
@_seguro()
def escalera_html(matches: pd.DataFrame) -> str:
    """Solo en Segunda (opción A, «escalera con zonas»): los 22 con sus puntos, las zonas y lo que le falta a cada uno."""
    if not config.SEGUNDA:
        return ""
    season, p, eqs = _temporada(matches)
    if p.empty:
        return ""
    orden, st = _tabla(p, eqs)
    n = len(orden)
    pts = [st[t]["pts"] for t in orden]
    puede = [t for t in orden if not config.es_filial(t)]      # los filiales no pueden subir: su plaza pasa al siguiente
    directo, promo = set(puede[:2]), set(puede[2:6])
    baja = set(orden[n - 4:])
    P = {t: i for i, t in enumerate(orden)}
    mx = max(pts) or 1

    def frase(t):
        i, v = P[t], st[t]["pts"]
        if t in baja:
            ref = orden[n - 5]
            d = st[ref]["pts"] - v
            return f"A {_pl(d, 'punto', 'puntos')} de salir" if d else "Empatado a puntos con el 18.º"
        if t in directo:
            ref = puede[2] if len(puede) > 2 else None
            if ref is None:
                return ""
            d = v - st[ref]["pts"]
            return f"{_pl(d, 'punto', 'puntos')} sobre el {P[ref] + 1}.º" if d else f"Empatado a puntos con el {P[ref] + 1}.º"
        if config.es_filial(t) and len(puede) > 5 and i < P[puede[5]]:
            return "Filial: no puede subir"
        ref = puede[1] if t in promo else (puede[5] if len(puede) > 5 else None)
        if ref is None:
            return ""
        d = st[ref]["pts"] - v
        return f"A {_pl(d, 'punto', 'puntos')} del {P[ref] + 1}.º" if d else f"Empatado a puntos con el {P[ref] + 1}.º"
    filas = ""
    for i, t in enumerate(orden):
        z = "z1" if t in directo else "z2" if t in promo else "z4" if t in baja else ""
        filas += (f"<div class='tx-lad-r {z}'><span class='n'>{i + 1}</span>{_cr(t, 22, True)}<b>{_eq(t)}</b>"
                  f"<span class='tr'><u style='width:{100 * st[t]['pts'] / mx:.1f}%'></u></span><em>{frase(t)}<strong>{st[t]['pts']}</strong></em></div>")
    pj = [st[t]["pj"] for t in orden]
    nota = "Puntos de hoy."
    if min(pj) != max(pj):
        nota += f" Hay equipos con algún partido más que otros (de {min(pj)} a {max(pj)} jugados)."
    if len(puede) < n:
        nota += " Los filiales no pueden subir a la categoría de su primer equipo: su plaza pasa al siguiente de la tabla."
    return f"""<section id="t-subir"><div class="sub-h"><h2>La pelea por subir</h2></div>
<p class="lead2">Dos plazas de ascenso directo, cuatro de promoción y cuatro de descenso. Al lado de cada equipo, lo que le falta para la zona de arriba.</p>
<div class="box tx-lad"><div class="tx-lad-list">{filas}</div>
<div class="tx-lad-k"><span><i class="z1"></i>Ascenso directo</span><span><i class="z2"></i>Promoción</span><span><i class="z4"></i>Descenso</span></div>
<p class="tx-nota">{nota}</p></div></section>"""


# ----------------------------------------------------------------------------- 22 · la carrera del pichichi
def _ps(p: pd.DataFrame) -> pd.DataFrame:
    if p.empty:
        return pd.DataFrame()
    season = p.season.iloc[0]
    ps = db.query("SELECT match_id, team, player, player_id, pos, minutes, totalGoals, goalAssists, totalShots, shotsOnTarget, saves, "
                  "goalsConceded FROM player_stats WHERE match_id LIKE ?", (f"{season}%",))
    ps = ps[ps.match_id.isin(set(p.match_id))].copy()
    ps["date"] = ps.match_id.map(dict(zip(p.match_id, p.date)))
    ps["pid"] = ps.player_id.map(lambda x: _pid(x) if x == x and x is not None else None).fillna(ps.player)
    return ps.sort_values(["date", "match_id"])


@_seguro()
def carrera_html(matches: pd.DataFrame, ps: pd.DataFrame | None = None, cuerpo: bool = False) -> str:
    """Opción A, «barras»: los goles de los seis primeros, jornada a jornada. Se mueve con la barra o al pulsar «Reproducir», nunca solo."""
    season, p, eqs = _temporada(matches)
    ps = _ps(p) if ps is None else ps
    if ps.empty:
        return ""
    g = ps.groupby("pid").agg(player=("player", "last"), team=("team", "last"), v=("totalGoals", "sum"), a_=("goalAssists", "sum"),
                              mn_=("minutes", "sum"))
    g = g[g.v > 0].sort_values(["v", "a_", "mn_", "player"], ascending=[False, False, True, True]).head(6)
    cortes = _cortes(p, eqs)
    if len(g) < 3 or len(cortes) < 2:
        return ""
    S = [[int(ps[(ps.pid == pid) & (ps.date <= fin)].totalGoals.sum()) for _, fin in cortes] for pid in g.index]
    mx = max(s[-1] for s in S) or 1
    orden = sorted(range(len(S)), key=lambda i: (-S[i][-1], i))
    filas = ""
    for i, (pid, x) in enumerate(g.iterrows()):
        k = orden.index(i)
        filas += (f"<a class='tx-rr' href='#j/{e(_pid(pid))}' data-i='{i}' style='transform:translateY({k * 32}px)' aria-label='{e(x.player)}, {S[i][-1]} goles'>"
                  f"<span class='tx-rb' style='background:{_tinta(x.team)};width:calc(120px + (100% - 120px) * {S[i][-1] / mx:.4f})'>{_cr(x.team, 18)}"
                  f"<b>{e(x.player)}</b><em>{S[i][-1]}</em></span></a>")
    data = {"l": [c[0] for c in cortes], "s": S, "mx": mx}
    _ini = "" if cuerpo else '<section class="panel st-sec" id="est-carrera"><h2>La carrera del pichichi</h2>'   # 21/12/2026: con `cuerpo`, dentro de «Trofeos»
    _fin = "" if cuerpo else "</section>"
    return f"""{_ini}<details class="pl-dd pl-s"><summary>Ver la carrera del pichichi</summary><div class="pl-in"><p class="note">Cómo han ido sumando goles los seis primeros, jornada a jornada. Mueve la barra para ir a una jornada o pulsa «Reproducir» para verlo desde la 1.</p>
<div class="tx-ctl"><button type="button" class="tx-btn tx-play" aria-pressed="false"><svg width="10" height="11" viewBox="0 0 10 11" aria-hidden="true" style="vertical-align:-1px;margin-right:6px"><path d="M1 .5 9.5 5.5 1 10.5Z" fill="currentColor"/></svg>Reproducir</button>
<input type="range" min="0" max="{len(cortes) - 1}" value="{len(cortes) - 1}" step="1" aria-label="Jornada"><span class="tx-jj">{cortes[-1][0]}</span></div>
<div class="tx-race" style="height:{len(S) * 32}px">{filas}<script type="application/json" class="tx-d">{_js(data)}</script></div></div></details>{_fin}"""


# ----------------------------------------------------------------------------- 48 · los porteros, «el muro»
@_seguro()
def muro_html(matches: pd.DataFrame, ps: pd.DataFrame | None = None) -> str:
    """El portero que más para (con 450 minutos o más) en grande y debajo la clasificación entera con sus cifras."""
    season, p, eqs = _temporada(matches)
    ps = _ps(p) if ps is None else ps
    if ps.empty:
        return ""
    K = ps[ps.pos.astype(str).str.upper().isin(["G", "GK", "POR"]) & (ps.minutes.fillna(0) > 0)].copy()
    if K.empty or K.saves.isna().all():
        return ""
    K["cero"] = ((K.goalsConceded.fillna(0) == 0) & (K.minutes >= 85)).astype(int)    # como en la tabla de porteros
    A = K.groupby("pid").agg(player=("player", "last"), team=("team", "last"), m=("minutes", "sum"), sv=("saves", "sum"),
                             gc=("goalsConceded", "sum"), cero=("cero", "sum"), pj=("match_id", "nunique"))
    A = A[(A.m >= 450) & ((A.sv + A.gc) > 0)].copy()
    if len(A) < 3:
        return ""
    A["pct"] = 100 * A.sv / (A.sv + A.gc)
    A = A.sort_values(["pct", "m"], ascending=[False, False])
    pid0, t = next(A.iterrows())
    top = (f"<div class='top'>{_cr(t.team, 46, True)}<div><small>El de mejor porcentaje de paradas</small><b>{_jug(pid0, t.player)}</b>"
           f"<span>{_eq(t.team)} · {_mil(t.m)} minutos en {_pl(int(t.pj), 'partido', 'partidos')}</span>"
           f"<div class='cf'><div><small>% de paradas</small><b>{_coma(t.pct)} %</b></div><div><small>Encajados</small><b>{int(t.gc)}</b></div>"
           f"<div><small>A cero</small><b>{int(t.cero)}</b></div></div></div></div>")
    # 18/12/2026: la clasificación entera, como el Pichichi (el primero en grande y todos los demás debajo con sus cifras)
    mxp = float(A.pct.max()) or 1

    def fila(i, pid, x):
        return (f"<div class='r'><span class='n'>{i}</span>{_cr(x.team, 22, True)}<span class='nm'>{_jug(pid, x.player)}<small>{e(nombres.corto(x.team))}</small></span>"
                f"<span class='pb'><i style='width:{100 * x.pct / mxp:.1f}%'></i></span><em>{_coma(x.pct)} %</em>"
                f"<span class='c'>{int(x.gc)}</span><span class='c'>{int(x.cero)}</span><span class='c x'>{int(x.pj)}</span></div>")
    filas = [fila(i, pid, x) for i, (pid, x) in enumerate(list(A.iloc[1:].iterrows()), 2)]
    cab = ("<div class='h'><span></span><span></span><span class='nm'>Portero</span><span class='pb'></span><em>% paradas</em>"
           "<span class='c'>Encaj.</span><span class='c'>A cero</span><span class='c x'>PJ</span></div>")
    mas = ""
    if len(filas) > 9:
        mas = (f"<details class='tx-muro-mas'><summary><span class='tx-ver'>Ver los {len(filas) - 9} restantes</span><span class='tx-ocu'>Ver menos</span></summary>"
               f"<div class='tx-muro-list'>{''.join(filas[9:])}</div></details>")
    return (f"<div class='tx-muro'>{top}<div class='tx-muro-list'>{cab}{''.join(filas[:9])}</div>{mas}"
            f"<p class='tx-nota'>Porteros con 450 minutos o más, ordenados por el porcentaje de tiros a puerta que paran. "
            f"Porterías a cero, en partidos que jugó enteros. Debajo, la tabla con todos los porteros.</p></div>")


# ----------------------------------------------------------------------------- W6 · el Zamora y el Zarra (18/12/2026, aprobado)
@_seguro()
def trofeos_html(matches: pd.DataFrame, ps: pd.DataFrame | None = None, carrera: str = "") -> str:
    """La carrera del Zamora (el portero con menos goles encajados por partido, contando los partidos en que jugó 60
    minutos o más y con un mínimo de partidos, como el trofeo: 28 de 38, aquí la misma parte de lo jugado) y la del Zarra
    (el máximo goleador español), con el líder en grande como el Pichichi."""
    from . import banderas as BD
    season, p, eqs = _temporada(matches)
    ps = _ps(p) if ps is None else ps
    if ps.empty:
        return ""
    J = int(max(((p.home == t) | (p.away == t)).sum() for t in eqs)) if len(eqs) else 0
    minimo = max(1, math.ceil(J * 28 / 38))

    def caja(titulo, unidad, filas, pie):
        if not filas:
            return ""
        (pid0, n0, t0, v0, s0), resto = filas[0], filas[1:]
        lider = (f"<a class='ld-top' href='#j/{e(_pid(pid0))}' aria-label='{e(n0)}, {v0} {unidad}'><span class='ld-cr'>{crests.img(t0, 50)}</span>"
                 f"<span class='ld-nm'><b>{e(n0)}</b><small>{e(nombres.corto(t0))} · {e(s0)}</small></span><span class='ld-v'>{v0}<small>{unidad}</small></span></a>")
        li = "".join(f"<li><span class='n'>{i}</span>{crests.img(t, 16)}<a class='pl' href='#j/{e(_pid(pid))}'>{e(n)}</a><em>{v}</em></li>"
                     for i, (pid, n, t, v, _) in enumerate(resto, 2))
        return f"<div class='box ldr ld1'><h4>{titulo}<span>{unidad}</span></h4>{lider}<ol>{li}</ol><p class='tx-nota'>{pie}</p></div>"

    K = ps[ps.pos.astype(str).str.upper().isin(["G", "GK", "POR"]) & (ps.minutes.fillna(0) >= 60)]
    zam = []
    if not K.empty:
        A = K.groupby("pid").agg(player=("player", "last"), team=("team", "last"), pj=("match_id", "nunique"), gc=("goalsConceded", "sum"))
        A = A[A.pj >= minimo].copy()
        A["c"] = A.gc / A.pj
        A = A.sort_values(["c", "pj"], ascending=[True, False]).head(5)
        zam = [(pid, x.player, x.team, _coma(x.c, 2), f"{int(x.gc)} en {_pl(int(x.pj), 'partido', 'partidos')}") for pid, x in A.iterrows()]
    G = ps.groupby("pid").agg(player=("player", "last"), team=("team", "last"), pid_=("player_id", "last"), v=("totalGoals", "sum"),
                              mn=("minutes", "sum"))
    G = G[(G.v > 0) & G.pid_.map(lambda x: BD.pais(_pid(x)) == "España" if x == x and x is not None else False)]
    G = G.sort_values(["v", "mn", "player"], ascending=[False, True, True]).head(5)
    zar = [(pid, x.player, x.team, int(x.v), f"{_mil(int(x.mn))} minutos") for pid, x in G.iterrows()]
    if not zam and not zar:
        return ""
    pie_z = (f"Goles encajados por partido en los que jugó 60 minutos o más. Entran los que llevan {_pl(minimo, 'partido', 'partidos')} o más, "
             "la misma parte de lo jugado que pide el trofeo (28 de 38).")
    # 21/12/2026 (P11): el Zamora, el Zarra y la carrera del pichichi, en un solo bloque
    return (f"<section class='panel st-sec' id='est-trofeos'><h2>Trofeos</h2>"
            f"<p class='note'>Los trofeos de la temporada: el portero menos goleado (el Zamora), el máximo goleador español (el Zarra) y la carrera del pichichi.</p>"
            f"<div class='tx-trof'>{caja('Zamora', 'por partido', zam, pie_z)}"
            f"{caja('Zarra', 'goles', zar, 'Goles de liga de los jugadores españoles.')}</div>"
            + (f"<div class='ti-b'><h3>La carrera del pichichi</h3>{carrera}</div>" if carrera else "") + "</section>")


# ----------------------------------------------------------------------------- 49 · los rematadores (plegado)
@_seguro()
def rematadores_html(matches: pd.DataFrame, ps: pd.DataFrame | None = None, cuerpo: bool = False) -> str:
    """Opción B: los más certeros y los que más tiran sin premio (jugadores con 15 tiros o más). Va plegado."""
    season, p, eqs = _temporada(matches)
    ps = _ps(p) if ps is None else ps
    if ps.empty or ps.totalShots.isna().all():
        return ""
    F = ps[~ps.pos.astype(str).str.upper().isin(["G", "GK", "POR"])]
    A = F.groupby("pid").agg(player=("player", "last"), team=("team", "last"), s=("totalShots", "sum"), g=("totalGoals", "sum"),
                             m=("minutes", "sum"))
    A = A[A.s >= 15].copy()
    if len(A) < 6:
        return ""
    A["c"] = A.g / A.s
    cert = A[A.g >= 4].sort_values(["c", "g", "m"], ascending=[False, False, True]).head(5)
    seco = A.sort_values(["c", "s", "m"], ascending=[True, False, True]).head(5)
    if len(cert) < 3:
        return ""

    def fila(pid, x):
        return (f"<div class='r'>{_cr(x.team, 22, True)}<span>{_jug(pid, x.player)}</span>"
                f"<small>{_pl(int(x.g), 'gol', 'goles')} en {int(x.s)} tiros</small></div>")
    dos = (f"<div><h4>Los más certeros (cuatro goles o más)</h4><div class='tx-two-list'>{''.join(fila(i, x) for i, x in cert.iterrows())}</div></div>"
           f"<div><h4>Muchos tiros, poco premio</h4><div class='tx-two-list'>{''.join(fila(i, x) for i, x in seco.iterrows())}</div></div>")
    _ini = "" if cuerpo else '<section class="panel st-sec" id="est-rematadores"><h2>Los rematadores</h2>'   # 21/12/2026: con `cuerpo`, dentro de «Tiros»
    return f"""{_ini}
<details class="tx-fold"><summary><span class="tx-ver">Ver los rematadores</span><span class="tx-ocu">Ocultar los rematadores</span></summary>
<div class="tx-fold-b"><p class="note">Quién aprovecha mejor sus tiros y quién tira mucho sin premio, entre los {len(A)} jugadores con 15 tiros o más.</p>
<div class="tx-two">{dos}</div></div></details>{"" if cuerpo else "</section>"}"""


# ----------------------------------------------------------------------------- 15 · comparador de equipos
@_seguro()
def comparador_html(matches: pd.DataFrame) -> str:
    """Se eligen dos equipos y se comparan sus cifras por partido de esta temporada."""
    from . import crests
    season, p, eqs = _temporada(matches)
    if p.empty:
        return ""
    orden, _ = _tabla(p, eqs)
    K = [("Goles", 2, False), ("Encajados", 2, True), ("Tiros", 1, False), ("A puerta", 2, False), ("xG", 2, False),
         ("Córners", 1, False), ("Tarjetas", 1, True)]
    acc = {t: {k: [0.0, 0] for k, _, _ in K} for t in orden}

    def suma(t, k, v):
        if v == v and v is not None:
            acc[t][k][0] += float(v); acc[t][k][1] += 1
    for r in p.itertuples():
        for t, s in ((r.home, "h"), (r.away, "a")):
            suma(t, "Goles", r.fthg if s == "h" else r.ftag); suma(t, "Encajados", r.ftag if s == "h" else r.fthg)
            suma(t, "Tiros", r.hs if s == "h" else r.as_); suma(t, "A puerta", getattr(r, f"{s}st"))
            suma(t, "xG", getattr(r, f"{s}xg")); suma(t, "Córners", getattr(r, f"{s}c"))
            y, rr = getattr(r, f"{s}y"), getattr(r, f"{s}r")
            if y == y and y is not None:
                suma(t, "Tarjetas", float(y) + (float(rr) if rr == rr and rr is not None else 0))
    K = [k for k in K if all(acc[t][k[0]][1] > 0 for t in orden)]      # una cifra que falta en algún equipo no se compara
    if len(K) < 3 or len(orden) < 2:
        return ""
    V = {t: [round(acc[t][k][0] / acc[t][k][1], 2) for k, _, _ in K] for t in orden}
    mx = [max(V[t][j] for t in orden) or 1 for j in range(len(K))]
    a, b = orden[0], orden[1]
    opts = lambda sel: "".join(f"<option value='{e(t)}'{' selected' if t == sel else ''}>{_c(t)}</option>" for t in orden)

    def f(v, d):
        return _coma(v, d)
    filas = ""
    for j, (k, d, menos) in enumerate(K):
        va, vb = V[a][j], V[b][j]
        wa, wb = (va < vb, vb < va) if menos else (va > vb, vb > va)
        filas += (f"<div class='tx-cp-r'><em class='{'w' if wa else ''}'>{f(va, d)}</em><span class='l'><i style='width:{100 * va / mx[j]:.1f}%;background:{_barra(a)}'></i></span>"
                  f"<small>{k}</small><span class='r'><i style='width:{100 * vb / mx[j]:.1f}%;background:{_barra(b)}'></i></span><em class='{'w' if wb else ''}'>{f(vb, d)}</em></div>")
    data = {"k": [[k, d, menos] for k, d, menos in K], "v": V, "mx": mx, "c": {t: _barra(t) for t in orden},
            "cr": {t: crests.img(t, 46) for t in orden}, "s": {t: _slug(t) for t in orden}, "n": {t: nombres.corto(t) for t in orden}}
    menos_txt = " y ".join(f"«{k}»" for k, _, m in K if m)
    return f"""<section class="panel st-sec" id="est-comparador"><h2>Comparador de equipos</h2>
<div class="tx-cp"><div class="tx-cp-sel"><select aria-label="Primer equipo">{opts(a)}</select><span>VS</span><select aria-label="Segundo equipo">{opts(b)}</select></div>
<div class="tx-cp-h"><div>{_cr(a, 46, True)}{_eq(a)}</div><div>{_eq(b)}{_cr(b, 46, True)}</div></div>
<div class="tx-cp-rows">{filas}</div>
<p class="tx-nota">Cifras por partido de esta temporada{f'. En {menos_txt}, menos es mejor' if menos_txt else ''}. Tarjetas: amarillas y rojas.</p>
<script type="application/json" class="tx-d">{_js(data)}</script></div></section>"""


def estadisticas(html_: str, matches: pd.DataFrame) -> str:
    """Mete los bloques nuevos en Estadísticas: los rematadores y la carrera del pichichi debajo de la tabla de jugadores, el muro al principio de Porteros y el comparador antes de la tabla de equipos."""
    try:
        season, p, eqs = _temporada(matches)
        ps = _ps(p)
    except Exception as ex:
        print(f"[aviso] estadísticas nuevas: {ex}")
        return html_
    # 20/12/2026: el «Comparador de equipos» de aquí hacía lo mismo que «Comparar dos equipos» de Equipos (dos equipos lado a lado): se quita
    car, rem, muro, comp = carrera_html(matches, ps), rematadores_html(matches, ps), muro_html(matches, ps), ""
    tro = trofeos_html(matches, ps)
    car += tro
    if tro:
        html_ = html_.replace("<a href='#est-jugadores'>Jugadores</a>", "<a href='#est-jugadores'>Jugadores</a><a href='#est-trofeos'>Trofeos</a>", 1)
    evi = ""
    try:   # 20/12/2026: «En forma» y los récords después de los goleadores; «Goles evitados» (solo Primera) después de los porteros
        from . import forma_records as _fr, porteros as _pt
        fo, rc, evi = _fr.forma_html(matches), _fr.records_html(matches), _pt.bloque_html(matches)
        car += fo + rc
        html_ = html_.replace("<a href='#est-porteros'>Porteros</a>", "<a href='#est-porteros'>Porteros</a>" + ("<a href='#est-evitados'>Goles evitados</a>" if evi else ""), 1)
        html_ = html_.replace("<a href='#est-equipos'>Equipos</a>", ("<a href='#est-forma'>En forma</a>" if fo else "") + ("<a href='#est-records'>Récords</a>" if rc else "") + "<a href='#est-equipos'>Equipos</a>", 1)
    except Exception as ex:
        print(f"[aviso] estadísticas: en forma, récords y goles evitados: {ex}")
    j0 = '<section class="panel st-sec" id="est-jugadores">'
    k0 = '<section class="panel st-sec" id="est-porteros"><h2>Porteros</h2>'
    q0 = '<section class="panel st-sec" id="est-equipos">'
    if j0 in html_:     # 18/12/2026: la carrera del pichichi ya no va la primera: después de Jugadores y los rematadores
        i = html_.find("</section>", html_.find(j0)) + len("</section>")
        html_ = html_[:i] + rem + car + html_[i:]
    else:
        html_ += car + rem
    html_ = html_.replace(k0, k0 + muro, 1) if k0 in html_ else html_ + muro
    if evi:     # «Goles evitados» justo después de la sección de porteros
        i0 = html_.find('<section class="panel st-sec" id="est-porteros">')
        i1 = html_.find("</section>", i0) + len("</section>") if i0 >= 0 else -1
        html_ = html_[:i1] + evi + html_[i1:] if i1 > 0 else html_ + evi
    if q0 in html_:
        html_ = html_.replace(q0, comp + q0, 1)
        if comp:
            html_ = html_.replace("<a href='#est-equipos'>Equipos</a>", "<a href='#est-comparador'>Comparador</a><a href='#est-equipos'>Equipos</a>", 1)
    else:
        html_ += comp
    return html_


# ----------------------------------------------------------------------------- 35 · la liga en el mapa (plegado)
_ES = [[-1.79, 43.37], [-1.98, 43.32], [-2.95, 43.42], [-3.8, 43.47], [-4.6, 43.42], [-5.66, 43.56], [-5.85, 43.66], [-7.04, 43.56], [-7.69, 43.79],
       [-8.4, 43.38], [-9.0, 43.2], [-9.27, 42.88], [-8.9, 42.6], [-8.8, 42.2], [-8.87, 41.87], [-8.16, 42.05], [-7.2, 41.9], [-6.55, 41.95], [-6.2, 41.58],
       [-6.93, 41.03], [-6.8, 40.35], [-7.02, 39.67], [-7.3, 39.45], [-7.0, 38.85], [-7.3, 38.45], [-7.0, 38.05], [-7.45, 37.55], [-7.4, 37.18], [-6.95, 37.2],
       [-6.4, 36.8], [-6.29, 36.53], [-5.6, 36.01], [-5.35, 36.15], [-4.42, 36.72], [-3.52, 36.73], [-2.46, 36.83], [-2.19, 36.72], [-1.9, 37.2], [-0.98, 37.6],
       [-0.69, 37.63], [-0.48, 38.34], [0.23, 38.73], [-0.33, 39.45], [0.0, 39.98], [0.87, 40.72], [1.25, 41.11], [2.17, 41.37], [2.8, 41.67], [3.32, 42.32],
       [3.17, 42.43], [2.0, 42.42], [1.45, 42.6], [0.7, 42.85], [-0.3, 42.8], [-1.0, 43.0], [-1.45, 43.27]]
_PT = [[-8.87, 41.87], [-8.67, 41.15], [-8.9, 40.2], [-9.4, 39.36], [-9.5, 38.75], [-8.8, 38.5], [-8.87, 37.95], [-9.0, 37.02], [-7.93, 37.0],
       [-7.4, 37.18], [-7.45, 37.55], [-7.0, 38.05], [-7.3, 38.45], [-7.0, 38.85], [-7.3, 39.45], [-7.02, 39.67], [-6.8, 40.35], [-6.93, 41.03],
       [-6.2, 41.58], [-6.55, 41.95], [-7.2, 41.9], [-8.16, 42.05]]
_MA = [[-6.3, 35.0], [-6.25, 35.55], [-5.92, 35.79], [-5.4, 35.92], [-5.28, 35.88], [-5.35, 35.6], [-4.95, 35.3], [-4.3, 35.17], [-3.6, 35.25],
       [-2.95, 35.28], [-2.2, 35.1], [-1.75, 35.0]]
_BAL = [[[2.35, 39.55], [2.6, 39.93], [3.15, 39.95], [3.48, 39.72], [3.25, 39.33], [2.92, 39.35], [2.7, 39.5]],
        [[3.82, 40.02], [4.3, 39.9], [4.3, 39.8], [3.85, 39.93]],
        [[1.2, 38.95], [1.45, 39.1], [1.6, 39.03], [1.55, 38.88], [1.3, 38.85]]]
# Canarias, en un recuadro aparte (islas como elipses: centro, radios en grados)
_CAN = [(-16.6, 28.27, .42, .2), (-15.6, 27.95, .26, .22), (-13.65, 29.03, .24, .18), (-14.0, 28.4, .38, .17), (-17.85, 28.68, .1, .2),
        (-17.23, 28.1, .1, .09), (-18.0, 27.73, .12, .08)]


@_seguro()
def mapa_html(matches: pd.DataFrame) -> str:
    """Opción A, «mapa con los viajes»: cada escudo en su ciudad; al pulsarlo se dibujan sus viajes. Va plegado."""
    import math
    season, p, eqs = _temporada(matches)
    V, co = _viajes(p, eqs)
    T = [t for t in eqs if t in co]
    if len(T) < len(eqs) or not any(V.values()):
        return ""
    W, lo0, lo1, la0, la1 = 600, -9.7, 4.5, 35.0, 44.0
    cosl = math.cos(math.radians(40))
    k = W / ((lo1 - lo0) * cosl)
    H = round((la1 - la0) * k)
    canarias = [t for t in T if co[t][0] < 30]
    ins = (8, H - 92, 170, 84) if canarias else None        # recuadro de Canarias: x, y, ancho, alto

    def px(lon, lat):
        if lat < 30 and ins:
            x, y, w, h = ins
            return x + (lon + 18.4) / 5.2 * w, y + (29.6 - lat) / 2.2 * h
        return (lon - lo0) * cosl * k, (la1 - lat) * k

    def path(P):
        return "M" + "L".join(f"{px(a, b)[0]:.1f},{px(a, b)[1]:.1f}" for a, b in P) + "Z"
    fondo = f"<path class='pt' d='{path(_PT)}'/><path class='pt' d='{path(_MA)}'/><path class='es' d='{path(_ES)}'/>" + "".join(
        f"<path class='es' d='{path(P)}'/>" for P in _BAL)
    if ins:
        x, y, w, h = ins
        fondo += f"<rect class='ins' x='{x}' y='{y}' width='{w}' height='{h}'/>" + "".join(
            f"<ellipse class='es' cx='{px(a, b)[0]:.1f}' cy='{px(a, b)[1]:.1f}' rx='{rx / 5.2 * w:.1f}' ry='{ry / 2.2 * h:.1f}'/>" for a, b, rx, ry in _CAN)
    # los escudos de la misma ciudad (o muy cerca) se separan en un pequeño anillo alrededor de su punto
    pos, usados = {}, set()
    for t in T:
        if t in usados:
            continue
        x, y = px(co[t][1], co[t][0])
        g = [u for u in T if u not in usados and math.hypot(px(co[u][1], co[u][0])[0] - x, px(co[u][1], co[u][0])[1] - y) < 26]
        for i, u in enumerate(g):
            usados.add(u)
            a = -math.pi / 2 + 2 * math.pi * i / len(g)
            r = 17 if len(g) > 1 else 0
            pos[u] = (x + r * math.cos(a), y + r * math.sin(a), x, y)
    from . import crests
    import re
    sin_enlace = lambda h: re.sub(r' data-t="[^"]*"', "", h)       # el escudo del mapa enseña los viajes, no abre la ficha
    # punto y raya fina solo para los escudos que se apartan de su ciudad: los viajes salen y llegan al punto
    fondo += "".join(f"<line class='ld' x1='{pos[t][2]:.1f}' y1='{pos[t][3]:.1f}' x2='{pos[t][0]:.1f}' y2='{pos[t][1]:.1f}'/>"
                     f"<circle class='dt' cx='{pos[t][2]:.1f}' cy='{pos[t][3]:.1f}' r='2.6'/>" for t in T if pos[t][:2] != pos[t][2:])
    pins = "".join(f"<button type='button' class='tx-pin' data-k='{e(t)}' aria-label='Viajes {_de(t)}' aria-pressed='false' "
                    f"style='left:{100 * pos[t][0] / W:.2f}%;top:{100 * pos[t][1] / H:.2f}%'>{sin_enlace(crests.img(t, 22))}</button>" for t in T)
    D = {}
    for t in T:
        L = V.get(t, [])
        lejos = max(L, key=lambda v: v[1]) if L else None
        D[t] = {"c": [round(pos[t][2], 1), round(pos[t][3], 1)], "km": sum(v[1] for v in L), "v": L, "s": _slug(t), "nm": nombres.corto(t),
                "n": _pl(len(L), "viaje", "viajes"), "far": (f"el más largo, al campo {_de(lejos[0])} ({_mil(lejos[1])} km)" if lejos else "")}
    data = {"W": W, "H": H, "e": D, "crb": {t: crests.img(t, 46) for t in T}}
    nota = "En línea recta de ciudad a ciudad y solo en partidos de Liga ya jugados fuera de casa; las copas y Europa no cuentan."
    if canarias:
        nota += " Canarias va en el recuadro de abajo a la izquierda."
    return f"""<section id="eq-mapa"><div class="sub-h"><h2>La liga en el mapa</h2></div>
<details class="tx-fold"><summary><span class="tx-ver">Ver el mapa de viajes</span><span class="tx-ocu">Ocultar el mapa</span></summary>
<div class="tx-fold-b box tx-mapb"><div class="tx-map"><svg viewBox="0 0 {W} {H}" aria-hidden="true">{fondo}<g class="tx-lns"></g></svg>{pins}
<script type="application/json" class="tx-d">{_js(data)}</script></div>
<div class="tx-mapinfo" aria-live="polite"><span>Pulsa un escudo para ver sus viajes de esta temporada.</span></div>
<p class="tx-nota">{nota}</p></div></details></section>"""


# ----------------------------------------------------------------------------- 28 · la temporada en cifras (Portada)
@_seguro(dict)
def cifras_temporada(matches: pd.DataFrame) -> dict:
    """Las cifras de la liga hasta hoy para la Portada (opción A, «muro de cifras»). Se guarda en portada.json."""
    season, p, eqs = _temporada(matches)
    if p.empty:
        return {}
    G = _goles(p)
    rem, desc = _rem_desc(p, G)
    out = {"liga": "Segunda" if config.SEGUNDA else "Primera", "temporada": season, "partidos": len(p),
           "goles": int((p.fthg + p.ftag).sum()), "local": int((p.fthg > p.ftag).sum()), "empates": int((p.fthg == p.ftag).sum()),
           "fuera": int((p.fthg < p.ftag).sum()), "cero": int((p.fthg == 0).sum() + (p.ftag == 0).sum()),
           "goleadas": int(((p.fthg - p.ftag).abs() >= 3).sum())}
    if len(G) >= max(10, len(p) // 2):
        out.update({"remontadas": int(rem), "descuento": int(desc), "con_minuto": len(G)})
    return out


def _rem_desc(p: pd.DataFrame, G: dict) -> tuple[int, int]:
    """Partidos ganados tras ir perdiendo y goles del minuto 90 en adelante, sobre los partidos con el minuto de cada gol."""
    rem = desc = 0
    for r in p.itertuples():
        if r.match_id not in G:
            continue
        h = a = 0
        hl = al = False
        for s in G[r.match_id]["lados"]:
            h += s == "home"; a += s == "away"
            hl |= h < a; al |= a < h
        rem += (hl and r.fthg > r.ftag) or (al and r.ftag > r.fthg)
        desc += sum(1 for m in G[r.match_id]["min"] if m >= 90)
    return int(rem), int(desc)


_NUM_P = {2: "dos", 3: "tres", 4: "cuatro", 5: "cinco", 6: "seis", 7: "siete", 8: "ocho", 9: "nueve", 10: "diez", 11: "once", 12: "doce",
          13: "trece", 14: "catorce", 15: "quince"}


def _n_pal(n: int, fem: bool = False) -> str:
    return ("una" if fem else "uno") if n == 1 else _NUM_P.get(n, str(n))


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:] if s else s


@_seguro(dict)
def contexto_cifras(c: dict, lg: str = "1") -> dict:
    """Una línea de contexto por cifra de la temporada en cifras (aprobado el 14/12/2026), comparada con las temporadas
    anteriores completas de la base de esa liga. «A estas alturas» es con el mismo número de partidos jugados (los primeros
    por fecha). Solo sale la frase que se puede afirmar con los datos: si no hay temporadas comparables, esa cifra va sin línea.
    Remontadas y goles del 90 se comparan solo con temporadas con el minuto de los goles en una parte parecida de los partidos."""
    import sqlite3
    if not c or not c.get("partidos") or not c.get("temporada"):
        return {}
    dbp = config.ROOT / "data" / ("segunda/futbol.db" if lg == "2" else "futbol.db")
    if not dbp.exists():
        return {}
    with sqlite3.connect(dbp) as con:
        m = pd.read_sql("SELECT match_id, season, date, home, away, fthg, ftag, played FROM matches", con)
        try:
            gq = pd.read_sql("SELECT match_id, minuto, side FROM pbp_goals ORDER BY match_id, minuto", con)
        except Exception:
            gq = None
    m["played"] = m.played.fillna(0).astype(bool) & m.fthg.notna() & m.ftag.notna()
    m["date"] = pd.to_datetime(m.date, errors="coerce")
    cur, N = str(c["temporada"]), int(c["partidos"])
    previas = sorted((s for s in m.season.dropna().unique() if str(s) < cur), reverse=True)    # de la más reciente hacia atrás
    G_all = {}
    if gq is not None:
        for mid, q in gq.groupby("match_id"):
            G_all[mid] = q
    temporadas = []      # (nombre, entera, a estas alturas)
    for s in previas:
        g = m[m.season == s]
        ne = len(set(g.home) | set(g.away))
        j = g[g.played].sort_values(["date", "match_id"])
        if ne < 4 or len(j) < ne * (ne - 1) or len(j) < N:
            break                      # temporada incompleta o con otro formato: aquí se acaba la comparación
        def cuenta(p):
            p = p.copy()
            p["fthg"], p["ftag"] = p.fthg.astype(int), p.ftag.astype(int)
            G = {}
            fin = {r.match_id: (r.fthg, r.ftag) for r in p.itertuples()}
            for mid in p.match_id:
                q = G_all.get(mid)
                if q is None:
                    continue
                lados = list(q.side)
                if (lados.count("home"), lados.count("away")) == fin[mid]:
                    G[mid] = {"lados": lados, "min": list(q.minuto)}
            rem, desc = _rem_desc(p, G)
            return {"n": len(p), "goles": int((p.fthg + p.ftag).sum()), "local": int((p.fthg > p.ftag).sum()),
                    "empates": int((p.fthg == p.ftag).sum()), "fuera": int((p.fthg < p.ftag).sum()),
                    "cero": int((p.fthg == 0).sum() + (p.ftag == 0).sum()), "goleadas": int(((p.fthg - p.ftag).abs() >= 3).sum()),
                    "remontadas": rem, "descuento": desc, "cob": len(G) / max(1, len(p))}
        temporadas.append((str(s), cuenta(j), cuenta(j.head(N))))
    if not temporadas:
        return {}
    out = {}
    pasado = temporadas[0]

    def racha(vals, x):
        """Cuántas temporadas seguidas, desde la última, quedan por debajo (o por encima) de x, y cuál corta la racha."""
        for sgn in (1, -1):
            k = 0
            while k < len(vals) and (vals[k][1] is not None) and sgn * vals[k][1] < sgn * x:
                k += 1
            if k >= 3:
                corta = vals[k][0] if k < len(vals) and vals[k][1] is not None else None
                return sgn, k, corta, k == len(vals)
        return 0, 0, None, False

    # goles: los de a estas alturas del año pasado
    d = c["goles"] - pasado[2]["goles"]
    out["goles"] = (f"{_cap(_n_pal(abs(d)))} {'más' if d > 0 else 'menos'} que a estas alturas del año pasado" if d
                    else "Los mismos que a estas alturas del año pasado")
    # goles por partido: frente a la media de cada temporada entera
    med = round(c["goles"] / N, 2)
    vals = [(s, round(t["goles"] / t["n"], 2)) for s, t, _ in temporadas]
    sgn, k, corta, todas = racha(vals, med)
    if sgn:
        adj = "alta" if sgn > 0 else "baja"
        out["media"] = (f"La más {adj} de las {_n_pal(k + 1, True)} últimas temporadas" if todas
                        else f"La más {adj} desde la temporada {corta}" if corta else "")
    if not out.get("media"):
        out["media"] = f"La temporada pasada acabó con {_coma(vals[0][1], 2)} por partido"
    # cifras que se cuentan: frente a las mismas alturas de cada temporada; si ya iguala la temporada pasada entera, se dice
    for key, fem, nombre in (("goleadas", True, "goleadas"), ("cero", True, "veces"), ("remontadas", False, "partidos"),
                             ("descuento", False, "goles")):
        if key not in c:
            continue
        x = int(c[key])
        minuto = key in ("remontadas", "descuento")
        cob = (c.get("con_minuto") or N) / N
        ok = (lambda t: abs(t["cob"] - cob) <= .05) if minuto else (lambda t: True)
        vals = [(s, a[key] if ok(a) else None) for s, _, a in temporadas]
        tan = ("tantas" if fem else "tantos")
        poco = ("tan pocas" if fem else "tan pocos")
        sgn, k, corta, todas = racha(vals, x)
        txt = ""
        if sgn:
            q = tan if sgn > 0 else poco
            if todas:
                txt = f"Ninguna de las {_n_pal(k, True)} temporadas anteriores llevaba {q} a estas alturas"
            elif corta:
                txt = f"{_cap(q)} a estas alturas no se veían desde la temporada {corta}"
        if not txt and (not minuto or abs(pasado[1]["cob"] - cob) <= .05) and pasado[1][key] and x >= pasado[1][key]:
            txt = (f"Ya {tan} como en toda la {pasado[0]}" if x == pasado[1][key] else f"Ya más que en toda la {pasado[0]}")
        if not txt and vals[0][1] is not None:
            d = x - vals[0][1]
            txt = (f"{_cap(_n_pal(abs(d), fem))} {'más' if d > 0 else 'menos'} que a estas alturas del año pasado" if d
                   else f"{'Las mismas' if fem else 'Los mismos'} que a estas alturas del año pasado")
        if txt:
            out[key] = txt
    # cómo acaban: las victorias del local frente a cada temporada entera
    loc = c["local"] / N
    vals = [(s, t["local"] / t["n"]) for s, t, _ in temporadas]
    sgn, k, corta, todas = racha(vals, loc)
    if sgn and todas:
        out["split"] = f"Al local le va {'mejor' if sgn > 0 else 'peor'} que en cualquiera de las {_n_pal(k, True)} temporadas anteriores"
    elif sgn and corta:
        out["split"] = f"Al local no le iba tan {'bien' if sgn > 0 else 'mal'} desde la temporada {corta}"
    else:
        t = pasado[1]
        from .ligaf import pct3
        a, b, z = pct3(t["local"] / t["n"], t["empates"] / t["n"], t["fuera"] / t["n"])
        out["split"] = f"La temporada pasada: {a} % de victorias del local, {b} % de empates y {z} % del visitante"
    return out


def cifras_html(c: dict, lg: str = "", parte: str = "todo") -> str:
    """El muro de cifras listo para meter en la Portada (lleva su estilo y su script). `lg`: «1» o «2», para el selector
    de liga de la Portada (data-lg). Cada cifra lleva debajo su línea de contexto (contexto_cifras), si la hay.
    `parte` (20/12/2026, lo principal a la vista y el resto plegado): «cabeza» son las tres primeras casillas; «resto»,
    lo demás (el reparto de resultados incluido); «todo», como siempre."""
    if not c or not c.get("partidos"):
        return ""
    n = c["partidos"]
    pct = lambda x: round(100 * x / n)
    med = _coma(c["goles"] / n, 2)
    X = {} if lg == "f" else contexto_cifras(c, lg or "1")     # Liga F no tiene temporadas anteriores en su base: sin línea de contexto
    cx = lambda k: f"<small class='tx-cf-c'>{e(X[k])}</small>" if X.get(k) else ""
    cel = [f"<div><b data-n='{c['goles']}'>{_mil(c['goles'])}</b><span>goles en {n} partidos</span>{cx('goles')}</div>",
           f"<div><b>{med}</b><span>goles por partido</span>{cx('media')}</div>"]
    if "remontadas" in c:
        cel.append(f"<div><b data-n='{c['remontadas']}'>{c['remontadas']}</b><span>partidos ganados tras ir perdiendo</span>{cx('remontadas')}</div>")
    cel.append(f"<div><b data-n='{c['goleadas']}'>{c['goleadas']}</b><span>goleadas (tres goles o más de diferencia)</span>{cx('goleadas')}</div>")
    cel.append(f"<div><b data-n='{c['cero']}'>{c['cero']}</b><span>veces que un equipo no marcó</span>{cx('cero')}</div>")
    if "descuento" in c:
        cel.append(f"<div><b data-n='{c['descuento']}'>{c['descuento']}</b><span>goles del minuto 90 en adelante</span>{cx('descuento')}</div>")
    cabeza = cel[:3]
    cel.append(f"<div class='wide'><span class='k'>Cómo acaban los partidos</span><div class='split'>"
               f"<i style='flex:{c['local']};background:#2e7d4f'>{pct(c['local'])} %</i>"
               f"<i style='flex:{c['empates']};background:#5d6975'>{pct(c['empates'])} %</i>"
               f"<i style='flex:{c['fuera']};background:#b3362b'>{pct(c['fuera'])} %</i></div>"
               f"<div class='split-k'><em style='flex:{c['local']}'>Gana el local</em><em style='flex:{c['empates']}'>Empate</em>"
               f"<em style='flex:{c['fuera']}'>Gana el visitante</em></div>{cx('split')}</div>")
    nota = ""
    if "con_minuto" in c and c["con_minuto"] < n:
        nota = f"<p class='tx-cf-n'>Remontadas y goles del 90 en adelante: sobre los {c['con_minuto']} partidos con el minuto de cada gol.</p>"
    dl = f" data-lg={chr(39)}{e(lg)}{chr(39)}" if lg else ""
    if parte == "cabeza":
        return f"<style>{CSS_CIFRAS}</style><div class='tx-cf tx-cf-cab'{dl}><div class='tx-cf-grid'>{''.join(cabeza)}</div></div>{JS_CIFRAS}"
    if parte == "resto":
        return f"<div class='tx-cf'{dl}><div class='tx-cf-grid'>{''.join(cel[3:])}</div>{nota}</div>{JS_CIFRAS}"
    return (f"<style>{CSS_CIFRAS}</style><div class='tx-cf'{dl}><div class='tx-cf-grid'>{''.join(cel)}</div>{nota}</div>"
            f"{JS_CIFRAS}")


# ----------------------------------------------------------------------------- dato del día (Portada)
@_seguro(list)
def datos_del_dia(matches: pd.DataFrame) -> list[dict]:
    """De 4 a 6 datos llamativos de la temporada en curso para la Portada: {"t": equipo, "k": cifra en grande, "txt": frase}.
    Solo salen los que se pueden afirmar con los datos que hay (si falta algo o no es seguro, ese dato no sale)."""
    season, p, eqs = _temporada(matches)
    if p.empty:
        return []
    liga = "Segunda" if config.SEGUNDA else "Primera"
    orden, st = _tabla(p, eqs)
    out, usados = [], set()
    # 1 · el ritmo del líder frente a los mejores arranques de las temporadas completas anteriores
    try:
        lid = orden[0]
        N = st[lid]["pj"]
        v = st[lid]["pts"]
        jug = matches[matches.played.astype(bool)].copy()
        jug["date"] = pd.to_datetime(jug.date)
        previas = sorted(s for s in jug.season.unique() if s < season)
        completas = []
        for s in reversed(previas):        # desde la temporada más reciente hacia atrás, mientras estén completas
            g = matches[matches.season == s]
            ne = len(set(g.home) | set(g.away))
            if len(jug[jug.season == s]) < ne * (ne - 1):
                break
            completas.insert(0, s)
        arr = []
        for s in completas:
            acc = {}
            for r in jug[jug.season == s].sort_values("date").itertuples():
                for t, a, b in ((r.home, r.fthg, r.ftag), (r.away, r.ftag, r.fthg)):
                    L = acc.setdefault(t, [0])
                    if len(L) <= N:
                        L.append(L[-1] + _pts(a, b))
            arr += [(L[N], t, s) for t, L in acc.items() if len(L) > N]
        if len(completas) >= 3 and N >= 5:
            arr.sort(key=lambda x: -x[0])
            mejores = [x for x in arr if x[0] > v]
            iguales = [x for x in arr if x[0] == v]
            desde = completas[0]
            NUMS = {3: "tres", 4: "cuatro", 5: "cinco", 6: "seis", 7: "siete", 8: "ocho", 9: "nueve", 10: "diez"}
            # «desde 2021-22, el del Almería de 2021-22» se repite: si el récord es de la primera temporada, se cuenta en temporadas
            rg = lambda s_: (f"de las últimas {NUMS.get(len(completas) + 1, len(completas) + 1)} temporadas" if s_ == desde else f"desde {desde}")
            pos_ = len(mejores) + 1
            ORD = {1: "el mejor", 2: "el segundo mejor", 3: "el tercer mejor"}
            txt = None
            if pos_ == 1 and not iguales:
                txt = (f"en {N} partidos: el mejor arranque de {liga} {rg(arr[0][2] if arr else None)}"
                       + (f"; el anterior, el {_de(arr[0][1])} de {arr[0][2]}, sumó {arr[0][0]}." if arr else "."))
            elif pos_ == 1:
                x = iguales[0]
                txt = (f"en {N} partidos: iguala el mejor arranque de {liga} {rg(x[2])}, el {_de(x[1])} de {x[2]}." if len(iguales) == 1
                       else f"en {N} partidos: iguala el mejor arranque de {liga} desde {desde}.")
            elif pos_ in ORD and not iguales:
                x = mejores[-1]
                d = x[0] - v
                txt = (f"en {N} partidos: {ORD[pos_]} arranque de {liga} {rg(x[2])}, "
                       f"a {'uno' if d == 1 else 'dos' if d == 2 else _pl(d, 'punto', 'puntos')} {_de(x[1])} de {x[2]}.")
            if txt:
                out.append({"t": lid, "k": f"{v} puntos", "txt": txt})
                usados.add(lid)
    except Exception as ex:
        print(f"[aviso] dato del día (líder): {ex}")
    # 2 · el que más kilómetros lleva
    try:
        V, co = _viajes(p, eqs)
        if len(V) == len(eqs) and any(V.values()):
            t = max(V, key=lambda k: (sum(x[1] for x in V[k]), k))
            km = sum(x[1] for x in V[t])
            out.append({"t": t, "k": f"{_mil(km)} km", "txt": f"en {len(V[t])} salidas: nadie ha viajado tanto esta temporada."})
            usados.add(t)
    except Exception as ex:
        print(f"[aviso] dato del día (viajes): {ex}")
    # 3 · el que más puntos ha sacado yendo por detrás (solo si los partidos sin minuto de los goles no pueden cambiarlo)
    try:
        G = _goles(p)
        if len(G) >= max(10, len(p) // 2):
            R = _remontadas(p, G, eqs)
            t = max(R, key=lambda k: (R[k]["g"], -R[k]["sin"]))
            otros = max((R[k]["g"] + 3 * R[k]["sin"] for k in R if k != t), default=0)
            if R[t]["g"] >= 3 and R[t]["sin"] == 0 and R[t]["g"] > otros:
                out.append({"t": t, "k": _pl(R[t]["g"], "punto", "puntos") + " sumados",
                            "txt": "en partidos en los que fue por detrás en el marcador: nadie ha remontado tantos."})
                usados.add(t)
    except Exception as ex:
        print(f"[aviso] dato del día (remontadas): {ex}")
    # 4 · goles por encima de lo que daban sus ocasiones (xG)
    try:
        if p.hxg.notna().all() and p.axg.notna().all():
            X = {}
            for r in p.itertuples():
                for t, gf, xf in ((r.home, r.fthg, r.hxg), (r.away, r.ftag, r.axg)):
                    d = X.setdefault(t, [0, 0.0]); d[0] += int(gf); d[1] += float(xf)
            cand = sorted(X, key=lambda k: -(X[k][0] - X[k][1]))
            t = next((k for k in cand if k not in usados), cand[0])
            d = X[t][0] - X[t][1]
            if d >= 1:
                out.append({"t": t, "k": f"+{_coma(d)} goles", "txt": f"más de lo que daban sus ocasiones: {X[t][0]} marcados con {_coma(X[t][1])} esperados."})
                usados.add(t)
    except Exception as ex:
        print(f"[aviso] dato del día (xG): {ex}")
    # 5 · la plantilla más veterana, con la edad media ponderada por minutos
    try:
        from . import banderas
        bio = banderas.bio()
        ps = _ps(p)
        hoy = pd.Timestamp.today().normalize()

        def edad(pid):
            fn = (bio.get(str(pid)) or {}).get("fn")
            if not fn:
                return None
            try:
                return (hoy - pd.Timestamp(str(fn)[:10])).days / 365.25
            except (ValueError, TypeError):
                return None
        A = ps[ps.minutes.fillna(0) > 0].groupby(["team", "pid"], as_index=False).agg(m=("minutes", "sum"))
        A["edad"] = A.pid.map(edad)
        E = {}
        for t, g in A.groupby("team"):
            con = g[g.edad.notna()]
            if con.m.sum() <= 0:
                continue
            E[t] = ((con.edad * con.m).sum() / con.m.sum(), con.m.sum() / g.m.sum(), g)
        if len(E) == len(eqs):
            t = max(E, key=lambda k: E[k][0])
            cob = E[t][1]

            def tope(k, alto):     # edad media si los minutos sin fecha fueran de un jugador de 40 (o de 16) años
                g = E[k][2]
                return (g.edad.fillna(40 if alto else 16) * g.m).sum() / g.m.sum()
            if cob >= .95 and tope(t, False) > max(tope(k, True) for k in E if k != t):
                out.append({"t": t, "k": f"{_coma(E[t][0])} años de media", "txt": f"entre los que juegan: el equipo más veterano de {liga}."})
    except Exception as ex:
        print(f"[aviso] dato del día (edad): {ex}")
    # de reserva, si faltan datos para llegar a cuatro: la racha sin perder en curso y las porterías a cero (solo si nadie empata)
    if len(out) < 4:
        res = {}
        for r in p.itertuples():
            for t, a, b in ((r.home, r.fthg, r.ftag), (r.away, r.ftag, r.fthg)):
                res.setdefault(t, []).append(a >= b)
        run = {}
        for t, L in res.items():
            n = 0
            for ok in reversed(L):
                if not ok:
                    break
                n += 1
            run[t] = n
        top = sorted(run.values(), reverse=True)
        t = max(run, key=run.get)
        if top[0] >= 5 and (len(top) < 2 or top[0] > top[1]) and t not in usados:
            out.append({"t": t, "k": _pl(top[0], "partido", "partidos") + " seguidos sin perder", "txt": f"la racha más larga que hay ahora en {liga}."})
            usados.add(t)
    if len(out) < 4:
        cero = {}
        for r in p.itertuples():
            cero[r.home] = cero.get(r.home, 0) + (r.ftag == 0); cero[r.away] = cero.get(r.away, 0) + (r.fthg == 0)
        top = sorted(cero.values(), reverse=True)
        t = max(cero, key=cero.get)
        if top[0] >= 3 and (len(top) < 2 or top[0] > top[1]) and t not in usados:
            out.append({"t": t, "k": _pl(int(top[0]), "portería a cero", "porterías a cero"), "txt": "en lo que va de temporada: nadie ha dejado su portería a cero tantas veces."})
    # 14/12/2026: «El dato» cambia cada día; la página elige los del día de una lista larga
    try:
        vistos = {(d["t"], d["k"]) for d in out}
        por = {}
        for d in out:
            por[d["t"]] = por.get(d["t"], 0) + 1
        for d in _datos_extra(p, eqs, liga, st):
            if (d["t"], d["k"]) in vistos or d["txt"] in {x["txt"] for x in out} or por.get(d["t"], 0) >= 4:
                continue
            out.append(d)
            por[d["t"]] = por.get(d["t"], 0) + 1
    except Exception as ex:
        print(f"[aviso] datos de más: {ex}")
    return out[:20]


def _unico(vals: dict, alto: bool = True):
    """(equipo, valor) del primero si nadie le iguala; si no, None."""
    if not vals:
        return None
    orden = sorted(vals.items(), key=lambda kv: (-kv[1] if alto else kv[1]))
    if len(orden) > 1 and orden[1][1] == orden[0][1]:
        return None
    return orden[0]


def _datos_extra(p: pd.DataFrame, eqs, liga: str, st: dict) -> list[dict]:
    """Más datos de la temporada para que «El dato» cambie cada día. Cada uno sale solo si es seguro: el primero no
    empata con nadie y la cifra está para todos los partidos."""
    out = []

    def mete(t, k, txt):
        out.append({"t": t, "k": k, "txt": txt})

    def prueba(f):
        try:
            f()
        except Exception as ex:      # noqa: BLE001
            print(f"[aviso] dato de más ({f.__name__}): {ex}")

    filas = []
    for r in p.itertuples():
        filas.append((r.home, True, int(r.fthg), int(r.ftag), r))
        filas.append((r.away, False, int(r.ftag), int(r.fthg), r))
    pj = {t: st[t]["pj"] for t in st}
    if min(pj.values() or [0]) < 5:
        return out

    def casa_fuera():
        for es_casa, sufijo, txt in ((True, " en casa", "nadie ha sumado tantos en su estadio."),
                                     (False, " fuera de casa", f"el mejor visitante de {liga}.")):
            v = {}
            for t, c, a, b, _ in filas:
                if c == es_casa:
                    v[t] = v.get(t, 0) + _pts(a, b)
            u = _unico(v)
            if u and u[1] >= 6:
                mete(u[0], _pl(u[1], "punto", "puntos") + sufijo, txt)

    def goles():
        u = _unico({t: st[t]["gf"] for t in st})
        if u:
            mete(u[0], _pl(u[1], "gol", "goles") + " marcados", f"el equipo más goleador de {liga}.")
        u = _unico({t: st[t]["gc"] for t in st}, alto=False)
        if u:
            mete(u[0], _pl(u[1], "gol encajado", "goles encajados"), f"en {st[u[0]]['pj']} partidos: la defensa menos goleada de {liga}.")

    def rachas():
        res = {}
        for t, c, a, b, r in filas:
            res.setdefault(t, []).append((r.date, a, b))
        gan, sin = {}, {}
        for t, L in res.items():
            L = [x[1:] for x in sorted(L, key=lambda x: x[0])]
            n = 0
            for a, b in reversed(L):
                if a <= b:
                    break
                n += 1
            gan[t] = n
            n = 0
            for a, b in reversed(L):
                if a > b:
                    break
                n += 1
            sin[t] = n
        u = _unico(gan)
        if u and u[1] >= 3:
            mete(u[0], _pl(u[1], "victoria", "victorias") + " seguidas", f"la mejor racha que hay ahora en {liga}.")
        u = _unico(sin)
        if u and u[1] >= 5:
            mete(u[0], _pl(u[1], "partido", "partidos") + " sin ganar", "todavía no conoce la victoria esta temporada." if u[1] == pj[u[0]]
                 else f"la racha más larga que hay ahora en {liga}.")
        forma = {t: sum(_pts(a, b) for _, a, b in sorted(L, key=lambda x: x[0])[-5:]) for t, L in res.items()}
        u = _unico(forma)
        if u and u[1] >= 10:
            mete(u[0], f"{u[1]} de 15 puntos", "en los últimos cinco partidos: nadie llega tan en forma.")

    def empates():
        v = {}
        for t, c, a, b, _ in filas:
            v[t] = v.get(t, 0) + (a == b)
        u = _unico(v)
        if u and u[1] >= 5:
            mete(u[0], _pl(int(u[1]), "empate", "empates"), "nadie ha empatado tantas veces esta temporada.")

    def goleada():
        mejor = sorted(((a - b, a, t, r) for t, c, a, b, r in filas if a > b), key=lambda x: (-x[0], -x[1]))
        if len(mejor) >= 2 and (mejor[0][0], mejor[0][1]) != (mejor[1][0], mejor[1][1]) and mejor[0][0] >= 3:
            d, a, t, r = mejor[0]
            riv = r.away if t == r.home else r.home
            j = pd.to_numeric(r.matchday, errors="coerce")
            mete(t, f"{a}-{a - d}", f"ante {nombres.el(riv)}" + (f" en la jornada {int(j)}" if j == j else "")
                 + ": la goleada más amplia de la temporada.")

    def por_partido(col_f, col_c, nombre, txt_f, txt_c, dec=1, minimo=None, nombre_c=None):
        """Media por partido con los partidos que tienen la cifra; solo si cada equipo la tiene en el 80 % de los suyos."""
        f, c, n = {}, {}, {}
        for t, es_casa, _, _, r in filas:
            mi, su = (getattr(r, col_f), getattr(r, col_c)) if es_casa else (getattr(r, col_c), getattr(r, col_f))
            if pd.isna(mi) or pd.isna(su):
                continue
            f[t] = f.get(t, 0) + float(mi); c[t] = c.get(t, 0) + float(su); n[t] = n.get(t, 0) + 1
        if set(n) != set(pj) or any(n[t] < .8 * pj[t] for t in pj):
            return
        F = {t: round(f[t] / n[t], dec) for t in f}
        C = {t: round(c[t] / n[t], dec) for t in c}
        u = _unico(F)
        if u and txt_f:
            mete(u[0], f"{_coma(u[1], dec)}{nombre}", txt_f)
        u = _unico(C, alto=False)
        if u and txt_c:
            mete(u[0], f"{_coma(u[1], dec)}{nombre_c or nombre}", txt_c)

    def tiros():
        por_partido("hs", "as_", " tiros por partido", "nadie remata tanto.", "nadie concede tan pocos.", nombre_c=" tiros recibidos por partido")

    def corners():
        por_partido("hc", "ac", " córneres por partido", "nadie bota tantos.", "")

    def xg():
        por_partido("hxg", "axg", " goles esperados", "por partido: nadie genera tantas ocasiones.",
                    "en contra por partido: nadie deja tan poco a sus rivales.", dec=2)

    def posesion():
        v, n = {}, {}
        for t, es_casa, _, _, r in filas:
            if pd.isna(r.hposs):
                continue
            v[t] = v.get(t, 0) + float(r.hposs if es_casa else 100 - r.hposs); n[t] = n.get(t, 0) + 1
        if set(n) != set(pj) or any(n[t] < .8 * pj[t] for t in pj):
            return
        u = _unico({t: round(v[t] / n[t], 1) for t in v})
        if u:
            mete(u[0], f"{_coma(u[1])} %", "de posesión media: nadie tiene tanto el balón.")

    def tarjetas():
        if p.hy.isna().any() or p.ay.isna().any():
            return
        v = {}
        for t, es_casa, _, _, r in filas:
            v[t] = v.get(t, 0) + int(r.hy if es_casa else r.ay)
        u = _unico(v)
        if u:
            mete(u[0], _pl(u[1], "amarilla", "amarillas"), f"en {pj[u[0]]} partidos: el equipo más amonestado de {liga}.")
        u = _unico(v, alto=False)
        if u:
            mete(u[0], _pl(u[1], "amarilla", "amarillas"), f"en {pj[u[0]]} partidos: el equipo con menos tarjetas de {liga}.")

    def plantilla():
        ps = _ps(p)
        if ps.empty or set(ps.team) != set(st):
            return
        jug = ps[ps.minutes.fillna(0) > 0]
        marc = jug[jug.totalGoals.fillna(0) > 0].groupby("team").pid.nunique().to_dict()
        u = _unico(marc)
        if u and u[1] >= 8:
            mete(u[0], _pl(int(u[1]), "goleador", "goleadores") + " distintos", "nadie reparte tanto el gol.")
        usados = jug.groupby("team").pid.nunique().to_dict()
        u = _unico(usados, alto=False)
        if u:
            mete(u[0], _pl(int(u[1]), "jugador usado", "jugadores usados"), "en toda la temporada: nadie repite tanto el equipo.")
        par = ps.groupby("team").saves.sum().to_dict()
        if not ps.saves.isna().all():
            u = _unico({t: int(v) for t, v in par.items()})
            if u and u[1] >= 30:
                mete(u[0], _pl(u[1], "parada", "paradas"), "nadie ha tenido que parar tanto como sus porteros.")

    def finales():
        G = _goles(p)
        if len(G) < len(p):
            return
        v = {t: 0 for t in st}
        for r in p.itertuples():
            g = G[r.match_id]
            for lado, mi in zip(g["lados"], g["min"]):
                if float(mi) >= 80:
                    v[r.home if lado == "home" else r.away] += 1
        u = _unico(v)
        if u and u[1] >= 4:
            mete(u[0], _pl(u[1], "gol", "goles") + " tras el minuto 80", "nadie marca tanto en el tramo final.")

    def descanso():
        if p.hthg.isna().any() or p.htag.isna().any():
            return
        v, seg = {}, {}
        for t, es_casa, a, b, r in filas:
            ha, hb = (int(r.hthg), int(r.htag)) if es_casa else (int(r.htag), int(r.hthg))
            v[t] = v.get(t, 0) + _pts(ha, hb)
            seg[t] = seg.get(t, 0) + (a - ha)
        u = _unico(v)
        if u:
            mete(u[0], _pl(u[1], "punto", "puntos"), "si los partidos acabaran en el descanso: sería el líder.")
        u = _unico(seg)
        if u and u[1] >= 10:
            mete(u[0], _pl(u[1], "gol", "goles") + " en las segundas partes", "nadie marca tanto después del descanso.")

    def rachas_gol():
        res = {}
        for t, c, a, b, r in filas:
            res.setdefault(t, []).append((r.date, a, b))
        marca, cero = {}, {}
        for t, L in res.items():
            L = [x[1:] for x in sorted(L, key=lambda x: x[0])]
            marca[t] = next((i for i, (a, _) in enumerate(reversed(L)) if a == 0), len(L))
            cero[t] = next((i for i, (_, b) in enumerate(reversed(L)) if b > 0), len(L))
        u = _unico(marca)
        if u and u[1] >= 6:
            mete(u[0], _pl(u[1], "partido", "partidos") + " seguidos marcando", f"la racha más larga que hay ahora en {liga}.")
        u = _unico(cero)
        if u and u[1] >= 3:
            mete(u[0], _pl(u[1], "partido", "partidos") + " seguidos sin encajar", "nadie lleva tanto con la portería a cero.")

    def diferencia():
        u = _unico({t: st[t]["gf"] - st[t]["gc"] for t in st})
        if u and u[1] > 0:
            mete(u[0], f"+{u[1]} de diferencia de goles", f"la mejor de {liga}.")

    for f in (casa_fuera, goles, rachas, empates, goleada, tiros, corners, xg, posesion, tarjetas, plantilla, finales,
              descanso, rachas_gol, diferencia):
        prueba(f)
    return out


# ----------------------------------------------------------------------------- estilos y scripts
CSS = """
/* bloques nuevos de la temporada (bocetos del 10/12/2026) */
[class^="tx-"] a.pl, [class*=" tx-"] a.pl { font-size: inherit; font-family: inherit; }   /* .pl suelto es de las etiquetas del campo (12px) */
.st-nav { flex-wrap: wrap; }          /* con «Comparador» son cuatro enlaces: en el móvil no caben en una fila */
@media (max-width: 560px) { .st-nav a { padding: 8px 10px; } }
.tx-a { color: inherit; text-decoration: none; border-radius: 3px; transition: background-color .15s, box-shadow .15s; }
.tx-a:hover, .tx-a:focus-visible { color: inherit; background: rgba(18,38,58,.09); box-shadow: 0 0 0 3px rgba(18,38,58,.09); }
.tx-cra { display: inline-flex; flex: none; line-height: 0; transition: transform .18s; } .tx-cra:hover { transform: scale(1.12); }
.tx-nota { color: var(--muted); font-size: 13px; margin: 12px 0 0; text-align: justify; }
.tx-btn { font: 700 13px var(--display); letter-spacing: .06em; text-transform: uppercase; border: 0; background: #f0b23e; color: #12263a; padding: 9px 15px;
  cursor: pointer; transition: transform .15s, box-shadow .15s; }
.tx-btn:hover { transform: translateY(-1px); box-shadow: 0 6px 14px -8px rgba(18,38,58,.7); }
.tx-btn[aria-pressed="true"] { background: #12263a; color: #fff; }
.tx-ctl { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 12px; }
.tx-ctl input[type=range] { flex: 1; min-width: 140px; accent-color: #12263a; }
.tx-jj { font: 400 26px/1 var(--titular); color: #12263a; min-width: 64px; text-align: right; margin-left: auto; }
/* plegados: se abren a voluntad */
.tx-fold > summary { list-style: none; display: inline-flex; align-items: center; gap: 12px; cursor: pointer; padding: 11px 16px; background: #12263a; color: #fff;
  font: 700 13px var(--display); letter-spacing: .08em; text-transform: uppercase; box-shadow: 0 10px 22px -16px rgba(18,38,58,.8); transition: transform .15s, box-shadow .15s; }
.tx-fold > summary::-webkit-details-marker { display: none; }
.tx-fold > summary::after { content: ""; width: 8px; height: 8px; border-right: 2.5px solid #f0b23e; border-bottom: 2.5px solid #f0b23e; transform: translateY(-2px) rotate(45deg);
  transition: transform .2s; }
.tx-fold[open] > summary::after { transform: translateY(2px) rotate(-135deg); }
.tx-fold > summary:hover { transform: translateY(-1px); box-shadow: 0 12px 24px -14px rgba(18,38,58,.85); }
.tx-fold[open] > summary .tx-ver, .tx-fold:not([open]) > summary .tx-ocu { display: none; }
.tx-fold-b { margin-top: 14px; }
@media (prefers-reduced-motion: no-preference) { .tx-fold[open] > .tx-fold-b { animation: tx-abre .45s cubic-bezier(.2,.7,.2,1) backwards; } }
@keyframes tx-abre { from { opacity: 0; transform: translateY(-8px); } }

/* 16 · la tabla en el tiempo */
.box.tx-tt { padding: 14px 16px; }
.tx-tt-b { position: relative; }
.tx-tt-r { position: absolute; left: 0; right: 0; top: 0; height: 26px; display: grid; grid-template-columns: 28px 24px minmax(0,1fr) 44px 40px; align-items: center;
  gap: 6px; padding: 0 6px; background: #f1f4f7; transition: transform .65s cubic-bezier(.3,.8,.3,1); }
.tx-tt-r .n { font: 400 15px/1 var(--titular); color: #12263a; text-align: center; }
.tx-tt-r .tx-a { font: 500 13.5px var(--display); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; justify-self: start; max-width: 100%; }
.tx-tt-r em { font: 400 16px/1 var(--titular); font-style: normal; color: #12263a; text-align: right; }
.tx-tt-r small { font: 700 12px var(--display); text-align: right; }
.tx-tt-r small.up { color: #23703f; } .tx-tt-r small.dn { color: #b3362b; } .tx-tt-r small.eq { color: var(--muted); }
.tx-tt-r.z1 { box-shadow: inset 4px 0 0 #1e7a3c; } .tx-tt-r.z2 { box-shadow: inset 4px 0 0 #1f5fae; } .tx-tt-r.z3 { box-shadow: inset 4px 0 0 #c62828; }
.tx-ley { display: flex; flex-wrap: wrap; gap: 4px 14px; margin-top: 10px; font: 500 12.5px var(--display); color: var(--muted); }
.tx-ley i { display: inline-block; width: 4px; height: 13px; margin-right: 6px; vertical-align: -2px; }
.tx-ley i.z1 { background: #1e7a3c; } .tx-ley i.z2 { background: #1f5fae; } .tx-ley i.z3 { background: #c62828; }
@media (prefers-reduced-motion: reduce) { .tx-tt-r, .tx-rr, .tx-rb { transition: none !important; } }

/* 11 · récords */
.box.tx-recb { padding: 16px; }
.tx-rec-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 230px), 1fr)); gap: 10px; }
a.tx-rc { display: grid; grid-template-columns: auto minmax(0,1fr); gap: 4px 12px; align-items: center; padding: 14px; background: #f1f4f7; position: relative;
  overflow: hidden; color: inherit; text-decoration: none; transition: transform .18s, box-shadow .18s; }
a.tx-rc::before { content: ""; position: absolute; left: 0; top: 0; bottom: 0; width: 4px; background: #f0b23e; }
a.tx-rc:hover { transform: translateY(-2px); box-shadow: 0 10px 22px -14px rgba(18,38,58,.6); }
a.tx-rc .cr { grid-row: span 3; transition: transform .18s; } a.tx-rc:hover .cr { transform: scale(1.08); }
a.tx-rc small { font: 700 11px var(--display); text-transform: uppercase; letter-spacing: .08em; color: var(--muted); }
a.tx-rc b { font: 400 30px/1 var(--titular); color: #12263a; } a.tx-rc span { font-size: 12.5px; color: var(--muted); }

/* 40 · remontadas, los dos extremos */
.box.tx-duo { padding: 16px; display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.tx-duo > div { padding: 14px; min-width: 0; } .tx-duo .g { background: #e6f1ea; } .tx-duo .p { background: #f8e6e3; }
.tx-duo > div > small { display: block; font: 700 11px var(--display); letter-spacing: .08em; text-transform: uppercase; }
.tx-duo .g > small { color: #23603c; } .tx-duo .p > small { color: #8f2a21; }
.tx-duo .hd { display: flex; align-items: center; gap: 10px; margin: 8px 0; } .tx-duo .hd b { display: block; font: 400 34px/1 var(--titular); color: #12263a; }
.tx-duo .hd span { font: 500 14px var(--display); }
.tx-duo ul { margin: 0; padding: 0; list-style: none; display: grid; gap: 5px; }
.tx-duo li { font: 500 12.5px var(--display); color: var(--fg); background: rgba(255,255,255,.7); padding: 5px 8px; display: flex; justify-content: space-between; gap: 8px; }
.tx-duo li em { font-style: normal; font-weight: 700; white-space: nowrap; }
.tx-duo .tx-nota { grid-column: 1 / -1; margin: 2px 0 0; }

/* 50 · la pelea por subir */
.box.tx-lad { padding: 14px 16px; }
.tx-lad-list { display: grid; gap: 2px; }
.tx-lad-r { display: grid; grid-template-columns: 24px 22px minmax(0,130px) minmax(0,1fr) auto; gap: 8px; align-items: center; min-height: 28px; padding: 0 6px;
  font: 500 13px var(--display); }
.tx-lad-r.z1 { background: #e6f1ea; } .tx-lad-r.z2 { background: #e5eef8; } .tx-lad-r.z4 { background: #f8e6e3; }
.tx-lad-r .n { font: 400 15px var(--titular); color: #12263a; text-align: center; }
.tx-lad-r b { font-weight: 500; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tx-lad-r .tr { height: 12px; position: relative; } .tx-lad-r .tr u { position: absolute; inset: 0 auto 0 0; background: #12263a; transform-origin: left; }
.tx-lad-r em { font: 700 11.5px var(--display); font-style: normal; text-align: right; color: var(--fg); white-space: nowrap; }
.tx-lad-r em strong { display: inline-block; min-width: 26px; font: 400 16px var(--titular); color: #12263a; margin-left: 6px; }
.tx-lad-k { display: flex; flex-wrap: wrap; gap: 6px 14px; margin-top: 10px; font: 500 12.5px var(--display); }
.tx-lad-k i { display: inline-block; width: 12px; height: 12px; margin-right: 6px; vertical-align: -1px; }
.tx-lad-k i.z1 { background: #cfe5d6; } .tx-lad-k i.z2 { background: #cddff2; } .tx-lad-k i.z4 { background: #f1cfca; }
@media (prefers-reduced-motion: no-preference) {
  .tx-lad-list.mv-on .tr u { animation: tx-crece .8s cubic-bezier(.3,.8,.3,1) backwards; animation-delay: calc(var(--i, 0) * 45ms + 200ms); } }
@keyframes tx-crece { from { transform: scaleX(0); } }

/* 22 · la carrera del pichichi */
.tx-race { position: relative; }
a.tx-rr { position: absolute; left: 0; right: 0; top: 0; height: 26px; display: block; text-decoration: none; transition: transform .5s cubic-bezier(.3,.8,.3,1); }
.tx-rb { box-sizing: border-box; height: 26px; display: flex; align-items: center; gap: 7px; padding: 0 9px; color: #fff; min-width: 120px; overflow: hidden;
  transition: width .5s cubic-bezier(.3,.8,.3,1), box-shadow .18s; }
a.tx-rr:hover .tx-rb { box-shadow: 0 8px 18px -10px rgba(18,38,58,.8); }
.tx-rb b { font: 400 13.5px/1.4 var(--titular); text-transform: uppercase; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; flex: 1; min-width: 0; }
.tx-rb em { font: 400 17px/1 var(--titular); font-style: normal; }
.tx-rb .cr { filter: drop-shadow(0 0 2px rgba(0,0,0,.45)); }

/* 48 · el muro */
.tx-trof { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }
.tx-trof .ldr { margin: 0; } .tx-trof .ldr h4 span { margin-left: 8px; }
.tx-trof .tx-nota { margin: 0; padding: 8px 12px 10px; font-size: 12.5px; color: var(--muted); text-align: justify; border-top: 1px solid #edf0f3; }
@media (max-width: 760px) { .tx-trof { grid-template-columns: 1fr; } }
.tx-muro { display: grid; gap: 10px; margin-bottom: 14px; }
.tx-muro .top { background: #12263a; color: #fff; padding: 16px; display: grid; grid-template-columns: auto minmax(0,1fr); gap: 14px; align-items: center; }
.tx-muro .top small { display: block; font: 700 11px var(--display); letter-spacing: .08em; text-transform: uppercase; color: #ffd28a; }
.tx-muro .top > div > b { display: block; margin-top: 3px; font: 400 30px/1.2 var(--titular); color: #fff; text-transform: uppercase; }   /* la tilde de «Á» no toca la etiqueta */
.tx-muro .top a.pl { color: #fff !important; font: inherit; letter-spacing: inherit; }
.tx-muro .top a.pl:hover { background: rgba(255,255,255,.14); box-shadow: 0 0 0 3px rgba(255,255,255,.14); }
.tx-muro .top span { font: 500 13.5px var(--display); color: #e3e9ef; }
.tx-muro .top span .tx-a:hover { background: rgba(255,255,255,.14); box-shadow: 0 0 0 3px rgba(255,255,255,.14); }
.tx-muro .cf { display: grid; grid-template-columns: repeat(3, minmax(0,1fr)); gap: 8px; margin-top: 10px; }
.tx-muro .cf div { background: rgba(255,255,255,.08); padding: 8px; } .tx-muro .cf b { display: block; font: 400 24px/1.1 var(--titular); color: #fff; }
.tx-muro .cf small { color: #d6dee6; letter-spacing: .04em; }
.tx-muro-list { display: grid; gap: 0; background: #fff; box-shadow: 0 1px 3px rgba(18,38,58,.14), 0 1px 1px rgba(18,38,58,.06); }
.tx-muro-list > div { display: grid; grid-template-columns: 34px 22px minmax(0,1fr) minmax(60px,150px) 84px 54px 54px 36px; gap: 8px; align-items: center;
  padding: 0 10px; min-height: 50px; background: #fff; border-bottom: 1px solid #e3e9f0; font: 500 13px var(--display); }
.tx-muro-list > div.h { background: #12263a; color: #fff; min-height: 38px; border: 0; font: 700 11px var(--display); letter-spacing: .08em; text-transform: uppercase; }
.tx-muro-list > div.h span, .tx-muro-list > div.h em { color: #fff; }
.tx-muro-list > div.h em { background: #0b1a2a; box-shadow: inset 0 -3px 0 #f0b23e; font: 700 11px var(--display); letter-spacing: .08em; }
.tx-muro-list > div.h .c { font: inherit; letter-spacing: inherit; }
.tx-muro-list > div.h .nm { text-align: left; justify-items: start; justify-content: start; }
.tx-muro-list .n { font: 400 15px var(--titular); color: #12263a; text-align: center; }
.tx-muro > .tx-muro-list > div.r:nth-child(2) .n, .tx-muro > .tx-muro-list > div.r:nth-child(3) .n {
  background: linear-gradient(105deg, transparent 0 calc(50% - 15px), #f0b23e calc(50% - 12px) calc(50% + 12px), transparent calc(50% + 15px)) center / 100% 26px no-repeat; line-height: 26px; }
.tx-muro-list .nm { min-width: 0; text-align: left; justify-self: stretch; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; display: grid; line-height: 1.2; }
.tx-muro-list .nm a.pl { font: 600 14.5px var(--body); color: var(--fg, #12263a); justify-self: start; }
.tx-muro-list .nm small { margin: 0; font: 400 12px var(--body); color: var(--muted, #5b6b7a); }
.tx-muro-list .pb { height: 4px; background: #e3e9f0; } .tx-muro-list > div.h .pb { background: none; visibility: hidden; } .tx-muro-list .pb i { display: block; height: 100%; background: #2b4a6f; }
.tx-muro-list em { align-self: stretch; display: flex; align-items: center; justify-content: center; background: #f3f6fa; font: 400 18px var(--titular);
  font-style: normal; color: #12263a; font-variant-numeric: tabular-nums; }
.tx-muro-list .c { text-align: center; font: 400 14px var(--display); font-variant-numeric: tabular-nums; }
.tx-muro-mas > summary { list-style: none; cursor: pointer; display: inline-flex; align-items: center; gap: 8px; margin-top: 4px; padding: 8px 14px; background: #fff;
  box-shadow: 0 0 0 1px #d5dde5; font: 700 12px var(--display); letter-spacing: .06em; text-transform: uppercase; color: #12263a; }
.tx-muro-mas > summary::-webkit-details-marker { display: none; }
.tx-muro-mas > summary::after { content: ""; width: 7px; height: 7px; border-right: 2px solid #f0b23e; border-bottom: 2px solid #f0b23e; transform: translateY(-2px) rotate(45deg); }
.tx-muro-mas[open] > summary::after { transform: translateY(2px) rotate(-135deg); }
.tx-muro-mas > summary:hover { background: #f1f4f7; }
.tx-muro-mas[open] > summary .tx-ver, .tx-muro-mas:not([open]) > summary .tx-ocu { display: none; }
.tx-muro-mas > .tx-muro-list { margin-top: 0; box-shadow: none; }

/* 49 · los rematadores */
.tx-two { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; margin-top: 10px; }
.tx-two h4 { margin: 0 0 6px; font: 700 11.5px var(--display); letter-spacing: .08em; text-transform: uppercase; color: var(--muted); }
.tx-two .r { display: grid; grid-template-columns: 22px minmax(0,1fr) auto; gap: 8px; align-items: center; padding: 6px 8px; background: #f1f4f7; margin-bottom: 4px;
  font: 500 13px var(--display); }
.tx-two .r > span { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tx-two .r small { font: 700 12px var(--display); color: var(--fg); white-space: nowrap; }

/* 15 · comparador */
.tx-cp-sel { display: grid; grid-template-columns: minmax(0,1fr) auto minmax(0,1fr); gap: 10px; align-items: center; margin-bottom: 12px; }
.tx-cp-sel select { width: 100%; font: 700 14px var(--display); padding: 9px 8px; border: 0; background: #f1f4f7; color: #12263a; cursor: pointer; }
.tx-cp-sel span { font: 400 18px var(--titular); color: var(--muted); }
.tx-cp-h { display: grid; grid-template-columns: minmax(0,1fr) minmax(0,1fr); gap: 10px; margin-bottom: 8px; }
.tx-cp-h div { display: flex; align-items: center; gap: 8px; min-width: 0; } .tx-cp-h div:last-child { justify-content: flex-end; }
.tx-cp-h .tx-a { font: 400 18px/1.45 var(--titular); text-transform: uppercase; color: #12263a; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tx-cp-r { display: grid; grid-template-columns: 44px minmax(0,1fr) 92px minmax(0,1fr) 44px; align-items: center; gap: 6px; padding: 4px 0; }
.tx-cp-r em { font: 700 14px var(--display); font-style: normal; } .tx-cp-r em:last-child { text-align: right; }
.tx-cp-r small { text-align: center; font: 700 11px var(--display); letter-spacing: .06em; text-transform: uppercase; color: var(--muted); }
.tx-cp-r .l, .tx-cp-r .r { height: 10px; background: #eef2f6; position: relative; }
.tx-cp-r .l i, .tx-cp-r .r i { position: absolute; top: 0; bottom: 0; transition: width .6s cubic-bezier(.2,.8,.2,1), background-color .3s; }
.tx-cp-r .l i { right: 0; } .tx-cp-r .r i { left: 0; }
.tx-cp-r .w { color: #12263a; } .tx-cp-r em:not(.w) { font-weight: 500; color: var(--muted); }

/* 35 · el mapa */
.box.tx-mapb { padding: 14px 16px; }
.tx-map { position: relative; max-width: 720px; margin: 0 auto; }
.tx-map .ld { stroke: #12263a; stroke-width: 1; opacity: .45; } .tx-map .dt { fill: #12263a; }
.tx-map svg { display: block; width: 100%; height: auto; }
.tx-map .es { fill: #e2e9f0; stroke: #9fb0c0; stroke-width: 1.4; } .tx-map .pt { fill: #f7f9fb; stroke: #d5dde5; stroke-width: 1; stroke-dasharray: 3 3; }
.tx-map .ins { fill: #f7f9fb; stroke: #c3cfda; stroke-width: 1; }
.tx-map .tx-ln { stroke: #f0b23e; stroke-width: 2; fill: none; stroke-linecap: round; }
@media (prefers-reduced-motion: no-preference) {
  .tx-map .tx-ln { stroke-dasharray: var(--l); stroke-dashoffset: var(--l); animation: tx-dibuja .7s ease-out forwards; animation-delay: calc(var(--i) * 60ms); } }
@keyframes tx-dibuja { to { stroke-dashoffset: 0; } }
.tx-pin { position: absolute; transform: translate(-50%, -50%); cursor: pointer; border: 0; padding: 0; background: none; line-height: 0; border-radius: 50%;
  transition: transform .2s, opacity .2s; }
.tx-pin:hover, .tx-pin.on { transform: translate(-50%, -50%) scale(1.35); z-index: 3; }
.tx-pin.dim { opacity: .35; }
.tx-mapinfo { display: flex; align-items: center; gap: 12px; margin-top: 10px; min-height: 58px; padding: 8px 12px; background: #f1f4f7; }
.tx-mapinfo b { display: block; font: 400 30px/1.1 var(--titular); color: #12263a; } .tx-mapinfo span { font: 500 13px var(--display); color: var(--fg); }
@media (max-width: 560px) {
  .tx-tt-r { grid-template-columns: 24px 22px minmax(0,1fr) 36px 34px; gap: 5px; }
  .box.tx-duo { grid-template-columns: 1fr; }
  .tx-lad-r { grid-template-columns: 20px 20px minmax(0,1fr) auto; gap: 5px; font-size: 12px; } .tx-lad-r .tr { display: none; }
  .tx-two { grid-template-columns: 1fr; }
  .tx-cp-r { grid-template-columns: 40px minmax(0,1fr) 74px minmax(0,1fr) 40px; gap: 5px; } .tx-cp-r small { font-size: 10px; letter-spacing: .03em; }
  .tx-cp-h .tx-a { font-size: 15px; } .tx-cp-h .cr { --s: 34px !important; }
  .tx-muro .top > div > b { font-size: 24px; } .tx-muro .cf b { font-size: 20px; }
  .tx-muro-list > div { grid-template-columns: 26px 20px minmax(0,1fr) 58px 38px 38px; gap: 6px; padding: 0 6px; min-height: 46px; }
  .tx-muro-list .pb, .tx-muro-list .x { display: none; } .tx-muro-list .nm small { display: none; }
  .tx-muro-list > div.h, .tx-muro-list > div.h em { font-size: 9.5px; letter-spacing: .03em; }
  .tx-muro-list .nm { white-space: normal; } .tx-muro-list .nm a.pl { font-size: 13.5px; } .tx-muro-list em { font-size: 15px; }
  .tx-muro > .tx-muro-list > div.r:nth-child(2) .n, .tx-muro > .tx-muro-list > div.r:nth-child(3) .n {
    background: linear-gradient(105deg, transparent 0 calc(50% - 12px), #f0b23e calc(50% - 9px) calc(50% + 9px), transparent calc(50% + 12px)) center / 100% 24px no-repeat; line-height: 24px; }
  .tx-pin .cr { --s: 17px !important; }
  .tx-mapinfo b { font-size: 24px; }
}
"""

CSS_CIFRAS = """
.tx-cf-grid { display: flex; flex-wrap: wrap; gap: 10px; }
.tx-cf-grid > div { background: #12263a; color: #fff; padding: 16px 14px 14px; position: relative; overflow: hidden; min-width: 0; flex: 1 1 140px; box-sizing: border-box; }
.tx-cf-grid > div::after { content: ""; position: absolute; left: 14px; bottom: 0; width: 34px; height: 4px; background: #f0b23e; transform: skewX(-20deg); }
.tx-cf-grid b { display: block; font: 400 44px/1 var(--titular, "Anton", sans-serif); letter-spacing: .01em; color: #fff; }
.tx-cf-grid span { font: 500 13px var(--display, "Roboto Condensed", sans-serif); color: #c7d2dc; display: block; margin-top: 6px; }
.tx-cf-grid .wide { flex-basis: 100%; } .tx-cf-grid .wide .k { margin: 0; }
@media (max-width: 560px) { .tx-cf-grid > div { padding: 14px 12px 12px; } .tx-cf-grid b { font-size: 38px; } }
.tx-cf .split { display: flex; height: 26px; margin-top: 10px; gap: 2px; }
.tx-cf .split i { display: grid; place-items: center; font: 700 12px var(--display, "Roboto Condensed", sans-serif); font-style: normal; color: #fff; overflow: hidden; white-space: nowrap; }
.tx-cf .split-k { display: flex; gap: 2px; margin-top: 5px; }
.tx-cf .split-k em { font: 500 12px var(--display, "Roboto Condensed", sans-serif); font-style: normal; color: #c7d2dc; text-align: center; min-width: 0; overflow-wrap: anywhere; margin: 0; }
.tx-cf-n { color: var(--muted, #5a6673); font-size: 13px; margin: 10px 0 0; text-align: justify; }
/* la línea de contexto de cada cifra (14/12/2026): frente a las temporadas anteriores */
.tx-cf-grid .tx-cf-c { display: block; margin-top: 9px; padding-top: 8px; border-top: 1px solid rgba(255,255,255,.16); font: 500 12.5px/1.4 var(--display, "Roboto Condensed", sans-serif);
  color: #ffd28a; text-align: justify; text-align-last: left; hyphens: manual; }
.tx-cf-grid .wide .tx-cf-c { margin-top: 10px; }
@media (prefers-reduced-motion: no-preference) {
  .tx-cf .split i:first-child { animation: tx-cf-crece 1s cubic-bezier(.3,.8,.3,1) backwards .2s; transform-origin: left; } }
@keyframes tx-cf-crece { from { transform: scaleX(0); } }
"""

JS_CIFRAS = r"""<script>(() => {      // las cifras de la temporada se cuentan solas al llegar a ellas
  const f = n => String(n).replace(/\B(?=(\d{3})+(?!\d))/g, '.');
  document.querySelectorAll('.tx-cf:not([data-ok])').forEach(w => { w.dataset.ok = '1';
    const bs = [...w.querySelectorAll('b[data-n]')];
    if (!('IntersectionObserver' in window) || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    bs.forEach(b => { b.textContent = '0'; });
    const io = new IntersectionObserver(es => es.forEach(x => { if (!x.isIntersecting) return; io.disconnect();
      bs.forEach(b => { const n = +b.dataset.n, t0 = performance.now();
        const st = now => { const k = Math.min(1, (now - t0) / 1300); b.textContent = f(Math.round(n * (1 - Math.pow(1 - k, 3)))); if (k < 1) requestAnimationFrame(st); };
        requestAnimationFrame(st); }); }), { threshold: .3 });
    io.observe(w); });
})();</script>"""

JS = r"""<script>(() => {
  const dat = w => { const s = w.querySelector('script.tx-d'); try { return s ? JSON.parse(s.textContent) : null; } catch (x) { return null; } };
  const mil = n => String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, '.');
  const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
  // reproductor de las carreras: arranca solo al pulsar, pasa una vez de la primera jornada a la última y se para.
  // Mientras no se pulsa, se ve la situación de hoy. Pulsar otra vez a mitad la para.
  function reproductor(btn, N, show, ms, rng) {
    if (!btn) return;
    let tm = null;
    const para = () => { if (tm) clearInterval(tm); tm = null; btn.innerHTML = '<svg width="10" height="11" viewBox="0 0 10 11" aria-hidden="true" style="vertical-align:-1px;margin-right:6px"><path d="M1 .5 9.5 5.5 1 10.5Z" fill="currentColor"/></svg>Reproducir'; btn.setAttribute('aria-pressed', 'false'); };
    btn.addEventListener('click', () => {
      if (tm) { para(); return; }
      let k = 0; show(0); btn.textContent = '■ Parar'; btn.setAttribute('aria-pressed', 'true');
      tm = setInterval(() => { k++; show(k); if (k >= N - 1) para(); }, ms);
    });
    if (rng) rng.addEventListener('input', () => { para(); show(+rng.value); });
  }
  // 16 · la tabla en el tiempo
  document.querySelectorAll('.tx-tt').forEach(w => {
    const D = dat(w); if (!D) return;
    const rows = {}; w.querySelectorAll('.tx-tt-r').forEach(r => { rows[r.dataset.k] = r; });
    const rng = w.querySelector('input[type=range]'), jj = w.querySelector('.tx-jj'), z = D.z, n = D.t[0].length;
    const zona = i => i < z[0] ? 'z1' : i < z[0] + z[1] ? 'z2' : i >= n - z[2] ? 'z3' : '';
    function show(k) {
      const T = D.t[k], P = k ? D.t[k - 1] : null, pp = {};
      if (P) P.forEach((r, i) => { pp[r[0]] = i; });
      T.forEach((r, i) => { const el = rows[r[0]]; if (!el) return;
        el.style.transform = 'translateY(' + (i * 28) + 'px)'; el.className = ('tx-tt-r ' + zona(i)).trim();
        el.querySelector('.n').textContent = i + 1; el.querySelector('em').textContent = r[1];
        const d = P ? pp[r[0]] - i : 0, s = el.querySelector('small');
        s.textContent = !P ? '' : d > 0 ? '▲' + d : d < 0 ? '▼' + (-d) : '='; s.className = d > 0 ? 'up' : d < 0 ? 'dn' : 'eq'; });
      if (rng) rng.value = k; if (jj) jj.textContent = D.l[k];
    }
    reproductor(w.querySelector('.tx-play'), D.t.length, show, 750, rng);
  });
  // 22 · la carrera del pichichi
  document.querySelectorAll('.tx-race').forEach(w => {
    const D = dat(w); if (!D) return;
    const sec = w.closest('section') || w.parentNode, rows = [...w.querySelectorAll('.tx-rr')], jj = sec.querySelector('.tx-jj'), N = D.l.length;
    const rng = sec.querySelector('.tx-ctl input[type=range]');      // la barra para elegir jornada, como en «La tabla en el tiempo» (10/12/2026)
    const fin = D.s.map(s => s[N - 1]);
    function show(k) {
      const v = D.s.map(s => s[k]), ord = v.map((_, i) => i).sort((a, b) => v[b] - v[a] || fin[b] - fin[a] || a - b);
      ord.forEach((i, p) => { const r = rows.find(x => +x.dataset.i === i); if (!r) return;
        r.style.transform = 'translateY(' + (p * 32) + 'px)';
        r.querySelector('.tx-rb').style.width = 'calc(120px + (100% - 120px) * ' + (D.mx ? v[i] / D.mx : 0) + ')';
        r.querySelector('em').textContent = v[i]; });
      if (rng) rng.value = k; if (jj) jj.textContent = D.l[k];
    }
    reproductor(sec.querySelector('.tx-play'), N, show, 650, rng);
  });
  // 15 · comparador de equipos
  document.querySelectorAll('.tx-cp').forEach(w => {
    const D = dat(w); if (!D) return;
    const [sa, sb] = w.querySelectorAll('select'), head = w.querySelector('.tx-cp-h'), rows = [...w.querySelectorAll('.tx-cp-r')];
    const f = (v, d) => v.toFixed(d).replace('.', ',');
    const lado = t => '<a class="tx-cra" href="#' + D.s[t] + '" aria-label="' + esc(t) + '">' + D.cr[t] + '</a>';
    const nom = t => '<a class="tx-a" href="#' + D.s[t] + '">' + esc((D.n || {})[t] || t) + '</a>';
    function pinta() {
      const a = sa.value, b = sb.value, A = D.v[a], B = D.v[b]; if (!A || !B) return;
      head.innerHTML = '<div>' + lado(a) + nom(a) + '</div><div>' + nom(b) + lado(b) + '</div>';
      D.k.forEach(([k, d, menos], j) => { const r = rows[j]; if (!r) return;
        const wa = menos ? A[j] < B[j] : A[j] > B[j], wb = menos ? B[j] < A[j] : B[j] > A[j], em = r.querySelectorAll('em'), ib = r.querySelectorAll('i');
        em[0].textContent = f(A[j], d); em[0].className = wa ? 'w' : ''; em[1].textContent = f(B[j], d); em[1].className = wb ? 'w' : '';
        ib[0].style.width = (100 * A[j] / D.mx[j]).toFixed(1) + '%'; ib[0].style.background = D.c[a];
        ib[1].style.width = (100 * B[j] / D.mx[j]).toFixed(1) + '%'; ib[1].style.background = D.c[b]; });
    }
    sa.addEventListener('change', pinta); sb.addEventListener('change', pinta);
  });
  // 35 · la liga en el mapa
  document.querySelectorAll('.tx-map').forEach(w => {
    const D = dat(w); if (!D) return;
    const box = w.parentNode, g = w.querySelector('.tx-lns'), info = box.querySelector('.tx-mapinfo'), pins = [...w.querySelectorAll('.tx-pin')];
    pins.forEach(p => p.addEventListener('click', () => {
      const t = p.dataset.k, M = D.e[t]; if (!M) return;
      const V = M.v, rivales = new Set(V.map(v => v[0]));
      pins.forEach(q => { q.classList.toggle('on', q === p); q.classList.toggle('dim', q !== p && !rivales.has(q.dataset.k)); q.setAttribute('aria-pressed', q === p ? 'true' : 'false'); });
      const [x1, y1] = M.c;
      g.innerHTML = V.map(([r], i) => { const R = D.e[r]; if (!R) return '';
        const [x2, y2] = R.c, d = Math.hypot(x2 - x1, y2 - y1) || 1, nx = -(y2 - y1) / d, ny = (x2 - x1) / d, o = d * .18, cx = (x1 + x2) / 2, cy = (y1 + y2) / 2;
        const sg = Math.hypot(cx + nx * o - D.W / 2, cy + ny * o - D.H / 2) < Math.hypot(cx - nx * o - D.W / 2, cy - ny * o - D.H / 2) ? 1 : -1;   // la curva se dobla hacia el centro
        return '<path class="tx-ln" style="--l:' + (Math.round(d * 1.15) + 2) + ';--i:' + i + '" d="M' + x1 + ',' + y1 + ' Q' + (cx + sg * nx * o).toFixed(1) + ',' + (cy + sg * ny * o).toFixed(1) + ' ' + x2 + ',' + y2 + '"/>'; }).join('');
      info.innerHTML = '<a class="tx-cra" href="#' + M.s + '" aria-label="' + esc(t) + '">' + D.crb[t] + '</a><div><b>' + mil(M.km) + ' km</b><span><a class="tx-a" href="#' + M.s + '">' + esc(M.nm || t) + '</a>: ' + M.n + (M.far ? ' · ' + M.far : '') + '</span></div>';
    }));
  });
})();</script>"""


try:    # estilos de «En forma», los récords y «Goles evitados» (20/12/2026)
    from . import forma_records as _fr_css, porteros as _pt_css
    CSS += _fr_css.CSS + _pt_css.CSS
except Exception as _ex:
    print(f"[aviso] estilos de En forma, récords y goles evitados: {_ex}")
