"""«Quién los tira» (19/12/2026, boceto B elegido por el usuario): quién tira los penaltis, pone los córners que acaban en
remate y tira o sirve las faltas de balón parado de cada equipo, en un solo bloque con pestañas «Penaltis · Córners · Faltas»
dentro de «Todos los mercados» de la ficha de un partido por jugar, debajo de «El cruce».

Sale de la narración jugada a jugada (`pbp_shots`): esta temporada y la pasada, solo jugadores de la plantilla actual.
Segunda no tiene narración detallada desde 2024-25: allí solo se enseñan los penaltis (y solo si hay datos).
"""
from __future__ import annotations

import zlib
from html import escape as e

import pandas as pd

from . import bajas as _bajas
from . import config, crests, db, nombres
from . import penaltis as _pn

_CACHE: dict = {}

# Qué filas cuentan y quién es el protagonista de cada una (columna SQL)
_KINDS = {
    "pen": ("s.situacion='penalti'", "s.jugador"),
    "cor": ("s.situacion='corner' AND s.asistente IS NOT NULL", "s.asistente"),
    "fal": ("s.situacion='balon_parado' AND (s.asistente IS NOT NULL OR s.cuerpo!='cabeza') "
            "AND COALESCE(s.asistente, s.jugador) IS NOT NULL", "COALESCE(s.asistente, s.jugador)"),
}
TIT = {"pen": "Penaltis", "cor": "Córners", "fal": "Faltas"}
CAP = {"pen": "de los penaltis del equipo", "cor": "de los córners que acaban en remate", "fal": "de las faltas a balón parado"}
KICK = {"pen": "Lo tira normalmente", "cor": "Los pone normalmente", "fal": "Las tira normalmente"}
SUB = {
    "pen": "Quién tira los penaltis, y cómo le han salido.",
    "cor": "Quién pone los córners que acaban en remate.",
    "fal": "Quién tira las faltas que acaban en remate, directas o con un pase al área.",
}
INTRO = ("Quién tira los penaltis, pone los córners y lanza las faltas de cada equipo. Cuenta las dos últimas temporadas y solo a "
         "quienes siguen en la plantilla.")

_NLP = ("cero", "uno", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve")

IC = {
    "pen": '<svg viewBox="0 0 28 22" width="26" height="20" aria-hidden="true"><path d="M3 20V4h22v16" fill="none" stroke="#12263a" stroke-width="2.2"/><path d="M3 9h22M3 14h22M9 4v16M15 4v16M21 4v16" stroke="#12263a" stroke-width=".7" opacity=".35"/><circle cx="14" cy="17" r="2.6" fill="#f0b23e" stroke="#12263a" stroke-width="1.3"/></svg>',
    "cor": '<svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true"><path d="M6 21V3" stroke="#12263a" stroke-width="2.2" stroke-linecap="round"/><path d="M6 4l12 4-12 5z" fill="#f0b23e" stroke="#12263a" stroke-width="1.4" stroke-linejoin="round"/><path d="M2 21h10" stroke="#12263a" stroke-width="2" stroke-linecap="round"/></svg>',
    "fal": '<svg viewBox="0 0 28 24" width="26" height="22" aria-hidden="true"><rect x="3" y="4" width="4" height="13" rx="2" fill="#12263a"/><rect x="9" y="4" width="4" height="13" rx="2" fill="#12263a"/><rect x="15" y="4" width="4" height="13" rx="2" fill="#12263a"/><circle cx="24" cy="17" r="3" fill="#f0b23e" stroke="#12263a" stroke-width="1.4"/><path d="M2 21h26" stroke="#12263a" stroke-width="1.6" stroke-linecap="round"/></svg>',
}


def _w(n, un: bool = False) -> str:
    n = int(n)
    if un and n == 1:
        return "un"
    return _NLP[n] if 0 <= n <= 9 else str(n)


def _wf(n) -> str:
    """Del cero al nueve en letra, en femenino («una falta», «una con tiro directo»)."""
    return "una" if int(n) == 1 else _w(n)


def _W(n, un: bool = False) -> str:
    s = _w(n, un)
    return s[0].upper() + s[1:]


def _pct(a: int, b: int) -> int:
    return int(a / b * 100 + 0.5)


def _anterior(season: str) -> str:
    return _pn._anterior(season)


def _tabla(kind: str) -> pd.DataFrame:
    """Todas las filas de ese tipo de la liga activa (una consulta por tipo y por proceso)."""
    k = ("t", kind, config.LIGA)
    if k not in _CACHE:
        w, col = _KINDS[kind]
        try:
            t = db.query(f"SELECT {col} AS quien, s.team, s.season, s.resultado, s.minuto, "
                         f"(s.asistente IS NULL) AS directa, m.date FROM pbp_shots s JOIN matches m USING(match_id) WHERE {w}")
            t["date"] = pd.to_datetime(t.date, errors="coerce")
            al = nombres.alias()      # la narración solo trae nombres: un solo nombre por jugador (23/12/2026)
            t["quien"] = [al.get((tm, q), q) for tm, q in zip(t.team, t.quien)]
            _CACHE[k] = t.sort_values(["date", "minuto"])
        except Exception:
            _CACHE[k] = pd.DataFrame()
    return _CACHE[k]


def _bajas_equipo(team: str, fecha) -> dict:
    """{jugador: motivo} de las bajas apuntadas que siguen vigentes en esa fecha."""
    k = ("b", config.LIGA)
    if k not in _CACHE:
        try:
            _CACHE[k] = _bajas.load()
        except Exception:
            _CACHE[k] = []
    out = {}
    for b in _CACHE[k]:
        if b.get("equipo") == team and b.get("jugador") and _bajas.sigue(b, fecha):
            out[nombres.alias().get((team, b["jugador"]), b["jugador"])] = b.get("motivo") or "Baja"
    return out


def calc(team: str, season: str, kind: str, fecha) -> dict:
    """Los que lo hacen en el equipo (solo plantilla actual), de más a menos, con su baja si la tienen."""
    T = _tabla(kind)
    vacio = {"team": team, "kind": kind, "L": [], "suma": 0, "suma_este": 0}
    if T.empty:
        return vacio
    ss = (season, _anterior(season))
    x = T[(T.team == team) & T.season.isin(ss) & T.quien.notna()]
    from . import fichajes as _fc          # solo quien sigue en el equipo (22/12/2026)
    pl = _pn._plantilla(team, season) - nombres.unificados(team, _fc.se_fue(team, fecha))
    out: dict = {}
    for r in x.itertuples():
        if r.quien not in pl:
            continue
        o = out.setdefault(r.quien, {"n": r.quien, "tot": 0, "este": 0, "g": 0, "dir": 0, "seq": [], "peso": 0})
        o["tot"] += 1
        o["dir"] += int(bool(r.directa))
        o["g"] += r.resultado == "gol"
        o["este"] += r.season == season
        o["seq"].append(str(r.resultado))
    for o in out.values():       # 21/12/2026: lo de esta temporada pesa doble, para que el habitual no contradiga a la ficha del equipo («el último»)
        o["peso"] = o["tot"] + 2 * o["este"]
    L = sorted(out.values(), key=lambda o: (-o["peso"], -o["tot"], -o["este"], o["n"]))
    bj = _bajas_equipo(team, fecha)
    for o in L:
        o["baja"] = bj.get(o["n"])
    return {"team": team, "kind": kind, "L": L, "suma": sum(o["tot"] for o in L),
            "suma_este": sum(o["este"] for o in L)}


# ------------------------------------------------------------------ piezas de HTML

def _golt(n: int) -> str:
    return f"{_w(n, True)} gol" + ("" if n == 1 else "es")


def _seq_txt(o: dict) -> str:
    sq = o["seq"]
    g = sq.count("gol")
    parts = [_golt(g) if g else "ningún gol"]
    pa, pal, fu = sq.count("puerta") + sq.count("bloqueado"), sq.count("palo"), sq.count("fuera")
    if pa:
        parts.append(f"{_w(pa, True)} parado" + ("s" if pa > 1 else ""))
    if pal:
        parts.append(f"{_w(pal)} al palo")
    if fu:
        parts.append(f"{_w(fu)} fuera")
    return ", ".join(parts[:-1]) + (" y " if len(parts) > 1 else "") + parts[-1]


def _balls(o: dict) -> str:   # hasta ocho, a 17 px; más, más pequeños: siempre caben en una línea
    tt = {"gol": "Gol", "puerta": "Parado", "palo": "Al palo", "fuera": "Fuera", "bloqueado": "Parado"}
    return "".join(f'<i class="qt-pb {"g" if r == "gol" else "x"}" title="{tt.get(r, "Fallo")}"></i>' for r in o["seq"])


def _chip(o: dict) -> str:
    return f'<em class="qt-bj" title="{e(o["baja"] or "")}">Baja</em>'


def _unidad(o: dict, team: str, jl, cifras: str = "") -> str:
    """Un «Nombre (cifras) BAJA» como unidad: salta de línea entera y la etiqueta no se queda sola."""
    cola = ((f"({cifras})" if cifras else "") + (" " if cifras and o["baja"] else "") + (_chip(o) if o["baja"] else "")).strip()
    return f'<span class="qt-u">{jl(o["n"], team)}' + (f' <span class="qt-nw">{cola}</span>' if cola else "") + "</span>"


def _clara(R: dict) -> bool:
    L = R["L"]
    if not L:
        return False
    if len(L) > 1 and L[1]["peso"] == L[0]["peso"]:
        return False
    return L[0]["tot"] >= 2 and L[0]["peso"] / (R["suma"] + 2 * R["suma_este"]) >= 0.30


def _nom(o: dict, team: str, jl) -> str:
    return _unidad(o, team, jl)


def _lista(os_: list, team: str, jl) -> str:
    ns = [_nom(o, team, jl) for o in os_]
    return ", ".join(ns[:-1]) + (" y " if len(ns) > 1 else "") + ns[-1]


def _detras(R: dict, kind: str, top: dict, team: str, jl) -> str:
    rest = [o for o in R["L"] if o is not top][:2]
    if not rest:
        return ""
    xs = []
    for o in rest:
        if kind == "pen":
            if o["tot"] == 1:
                d = "uno, " + ("marcado" if o["g"] == 1 else "fallado")
            elif o["g"] == o["tot"]:
                d = f'los {_w(o["tot"])}, marcados'
            else:
                d = f'{_w(o["tot"])}, ' + ("ninguno marcado" if o["g"] == 0 else f'{_w(o["g"])} marcado' + ("s" if o["g"] > 1 else ""))
        else:
            d = _w(o["tot"])
        xs.append(_unidad(o, team, jl, d))
    return '<p class="qt-d"><b>Detrás</b><span class="qt-dl">' + "".join(xs) + "</span></p>"


def _card(team: str, kind: str, R: dict, jl) -> str:
    L, suma = R["L"], R["suma"]
    head = f'<div class="qt-h">{crests.img(team, 22)}<span>{e(nombres.oficial(team))}</span></div>'
    if not L:
        return (f'<div class="qt-card sin">{head}<p class="qt-t">No hay datos de {TIT[kind].lower()} de la plantilla actual.</p></div>')
    top = L[0]
    if not _clara(R):
        ties = [o for o in L if o["tot"] == top["tot"] and o["este"] == top["este"]]
        if len(ties) >= 2:
            if kind == "pen":
                frase = (f'Solo {_w(len(ties))} jugadores de la plantilla han tirado {_w(top["tot"], True)} penalti{"" if top["tot"] == 1 else "s"} cada uno de los '
                         f'{_w(suma)} que se conocen: {_lista(ties, team, jl)}.')
            else:
                nm = "las" if kind == "fal" else "los"
                frase = (f'{_W(len(ties))} jugadores {"han tirado o servido" if kind == "fal" else "han puesto"} {_w(top["tot"])} cada uno '
                         f'de {nm} {_w(suma)} {"faltas" if kind == "fal" else "córners"} con remate: {_lista(ties, team, jl)}.')
            return (f'<div class="qt-card sin">{head}<div class="qt-k">Sin lanzador claro</div><div class="qt-n mut">Se reparten</div>'
                    f'<p class="qt-t">{frase}</p></div>')
    p = _pct(top["tot"], suma)
    if kind == "pen":
        if top["tot"] == suma:
            t1 = f'Ha tirado {"el" if suma == 1 else "los " + _w(suma)} penalti{"" if suma == 1 else "s"} de la plantilla actual: {_seq_txt(top)}.'
        else:
            t1 = f'Ha tirado {_w(top["tot"])} de los {_w(suma)} penaltis de la plantilla actual: {_seq_txt(top)}.'
        # los de esta temporada son los últimos `este` de la secuencia (va ordenada por fecha)
        ult = top["seq"][len(top["seq"]) - top["este"]:] if top["este"] else []
        g_este = ult.count("gol")
        if top["este"]:
            if g_este == top["este"]:
                t2 = "El de este año, gol." if top["este"] == 1 else f'Los {_w(top["este"])} de este año, gol.'
            elif g_este == 0:
                t2 = "El de este año, fallo." if top["este"] == 1 else f'Los {_w(top["este"])} de este año, fallo.'
            else:
                t2 = f'Ha marcado {_w(g_este)} de {"los" if top["este"] > 1 else "el"} {_w(top["este"])} que ha tirado esta temporada.'
        else:
            t2 = "Este año aún no ha tirado ninguno."
        t = t1 + " " + t2
        extra = (f'<div class="qt-b{" m" if len(top["seq"]) > 8 else ""}"><span class="lg">Del más antiguo al último</span>'
                 f'<span class="qt-bs">{_balls(top)}</span></div>')
    elif kind == "cor":
        t = f'Pone el {p}&nbsp;% de los córners que acaban en remate: {_w(top["tot"])} de {_w(suma)} en dos temporadas.'
        if R["suma_este"]:
            t += f' Este año, {_w(top["este"])} de {_w(R["suma_este"])}.'
        t += (f' {_W(top["g"])} de esos remates {"acabó" if top["g"] == 1 else "acabaron"} en gol.' if top["g"] else " Ninguno de esos remates acabó en gol.")
        extra = ""
    else:
        t = (f'Tira o sirve el {p}&nbsp;% de las faltas que acaban en remate: {_w(top["tot"])} de {_w(suma)} en dos temporadas '
             f'({_wf(top["dir"])} con tiro directo y {_wf(top["tot"] - top["dir"])} con pase al área).')
        if R["suma_este"]:
            t += f' Este año, {_w(top["este"])} de {_w(R["suma_este"])}.'
        extra = ""
    nm = f'<div class="qt-n">{_unidad(top, team, jl)}</div>'
    bar = (f'<div class="qt-bar"><div class="qt-bb"><div class="qt-fill" style="width:{p}%" title="{p}&nbsp;%"></div></div>'
           f'<div class="qt-v"><b>{top["tot"]}</b> de {suma}<small>{CAP[kind]}</small></div></div>')
    heir = ""
    if top["baja"]:
        motivo = top["baja"].split(";")[0].strip()
        motivo = motivo[:1].lower() + motivo[1:]
        nxt = next((o for o in L[1:] if not o["baja"]), None)
        if nxt:
            det = _w(nxt["tot"])
            if kind == "pen" and nxt["tot"] == 1:
                det += ", marcado" if nxt["g"] == 1 else ", fallado"
            heir = f'<p class="qt-heir"><b>Baja:</b> {e(motivo)}. Lo heredaría {jl(nxt["n"], team)} ({det}).</p>'
        else:
            que = {"pen": "ha tirado un penalti", "cor": "ha puesto un córner con remate", "fal": "ha tirado una falta con remate"}[kind]
            heir = f'<p class="qt-heir"><b>Baja:</b> {e(motivo)}. Nadie más de la plantilla actual {que}: no hay relevo claro.</p>'
    return (f'<div class="qt-card{" bajaq" if top["baja"] else ""}">{head}<div class="qt-k">{KICK[kind]}</div>{nm}'
            f'<p class="qt-t">{t}</p>{bar}{extra}{heir}{_detras(R, kind, top, team, jl)}</div>')


_LEY_PEN = '<span><i class="qt-pb g"></i>Gol</span><span><i class="qt-pb x"></i>Fallo: parado, al palo o fuera</span>'
_LEYENDA = '<div class="qt-ver"><span><em class="qt-bj">Baja</em>Lesión o sanción</span></div>'


def html(r, jl) -> str:
    """El bloque «Quién los tira» de la ficha de un partido por jugar, o "" si no hay nada que contar."""
    try:
        season = str(r.season)
        fecha = r.date
        kinds = ("pen",) if config.SEGUNDA else ("pen", "cor", "fal")
        datos = {}
        for k in kinds:
            Rh, Ra = calc(r.home, season, k, fecha), calc(r.away, season, k, fecha)
            if Rh["L"] or Ra["L"]:
                datos[k] = (Rh, Ra)
        if not datos:
            return ""
        bid = f"qt{zlib.crc32(str(r.match_id).encode()) % 10**8}"
        ks = list(datos)
        tabs = ""
        if len(ks) > 1:
            tabs = ('<div class="qt-tabs" role="group" aria-label="Qué se tira">' + "".join(
                f'<button type="button" class="qt-tab" data-k="{k}" aria-pressed="{"true" if i == 0 else "false"}">{TIT[k]}</button>'
                for i, k in enumerate(ks)) + "</div>")
        bodies = ""
        for i, k in enumerate(ks):
            Rh, Ra = datos[k]
            bodies += (f'<div class="qt-body" data-k="{k}"{"" if i == 0 else " hidden"}>'
                       + (f'<p class="qt-s">{IC[k]}<span>{SUB[k]}</span></p>' if len(ks) > 1 else "")
                       + f'<div class="qt-g">{_card(r.home, k, Rh, jl)}{_card(r.away, k, Ra, jl)}</div>'
                       f'{"<div class=qt-ver>" + _LEY_PEN + "</div>" if k == "pen" else ""}</div>')
        intro = INTRO if len(ks) > 1 else "Quién tira los penaltis de cada equipo. Cuenta las dos últimas temporadas y solo a quienes siguen en la plantilla."
        return (f'<div class="panel qt-x" id="{bid}"><h3>Quién los tira</h3><p class="qt-i">{intro}</p>{tabs}{bodies}{_LEYENDA if 'class="qt-bj"' in bodies else ""}</div>')
    except Exception as ex:      # un fallo aquí nunca tira la ficha
        print(f"[aviso] quién los tira {getattr(r, 'home', '?')}-{getattr(r, 'away', '?')}: {ex}")
        return ""


CSS = """
.qt-x .qt-i { margin: -4px 0 14px; font: 400 13.5px/1.5 var(--lectura, var(--body)); color: var(--muted); text-align: justify; }
.qt-tabs { display: flex; gap: 4px; margin: 0 0 14px; max-width: 100%; overflow-x: auto; scrollbar-width: none; padding-bottom: 2px; }
.qt-tabs::-webkit-scrollbar { display: none; }
.qt-tab { flex: none; appearance: none; border: 0; border-radius: 0; cursor: pointer; min-height: 44px; padding: 0 16px; background: transparent; color: #12263a;
  font: 700 12.5px var(--display, sans-serif); text-transform: uppercase; letter-spacing: .05em; white-space: nowrap; transition: background-color .15s; }
.qt-tab:hover { background: #eef2f6; }
.qt-tab[aria-pressed="true"], .qt-tab[aria-pressed="true"]:hover { background: #12263a; color: #fff; box-shadow: inset 0 -3px 0 #f0b23e; }
.qt-s { display: flex; align-items: center; gap: 10px; margin: 0; padding: 8px 0 18px; font: 400 13px/1.4 var(--lectura, var(--body)); color: var(--muted); }
.qt-s svg { flex: none; display: block; overflow: visible; }
.qt-body[hidden] { display: none; }
.qt-g { display: grid; align-items: stretch; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 16px; margin-bottom: 12px; }
.qt-card { background: #fff; box-shadow: 0 1px 6px rgba(18, 38, 58, .10); border-left: 4px solid #f0b23e; padding: 12px 14px 14px; min-width: 0; display: flex; flex-direction: column; }
.qt-card.sin { border-left-color: #aab6c3; }
.qt-h { display: flex; align-items: center; gap: 8px; font: 700 12px var(--display, sans-serif); letter-spacing: .09em; text-transform: uppercase; color: var(--muted); margin-bottom: 10px; }
.qt-h img, .qt-h svg { display: block; object-fit: contain; flex: none; }
.qt-k { font: 700 10.5px var(--display, sans-serif); letter-spacing: .1em; text-transform: uppercase; color: #12263a; display: inline-block; align-self: flex-start; border-bottom: 2px solid #f0b23e; padding-bottom: 1px; margin-bottom: 4px; }
.qt-card.sin .qt-k { border-bottom-color: #aab6c3; color: var(--muted); }
.qt-n { font: 400 30px/1.08 var(--titular, "Anton"), sans-serif; text-transform: uppercase; letter-spacing: .03em; color: #12263a; margin-bottom: 8px; overflow-wrap: anywhere; }
.qt-n.mut { color: #6b7886; }
.qt-n a.pl { font: inherit; letter-spacing: inherit; color: inherit; display: inline-block; padding-bottom: 2px; }
.qt-t { margin: 0 0 10px; font: 400 14px/1.5 var(--lectura, var(--body)); color: #14202b; text-align: justify; hyphens: auto; }
.qt-t a.pl, .qt-d a.pl, .qt-heir a.pl { font-weight: 700; }
.qt-bar { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 12px; align-items: center; margin: 2px 0 10px; }
.qt-bb { position: relative; height: 12px; background: #fff; box-shadow: inset 0 0 0 1px #e3e9f0; }
.qt-fill { position: absolute; left: 0; top: 0; bottom: 0; background: #12263a; }
.qt-v { font: 400 24px/1 var(--titular, "Anton"), sans-serif; color: #12263a; text-align: right; max-width: 150px; font-variant-numeric: tabular-nums; }
.qt-v b { font-weight: 400; }
.qt-v small { display: block; font: 600 10.5px/1.25 var(--display, sans-serif); letter-spacing: .05em; color: var(--muted); margin-top: 4px; text-transform: uppercase; }
.qt-b { display: flex; flex-direction: column; align-items: flex-start; gap: 6px; margin: 0 0 10px; }
.qt-b .lg { font: 600 10.5px var(--display, sans-serif); letter-spacing: .07em; text-transform: uppercase; color: var(--muted); }
.qt-bs { display: flex; flex-wrap: nowrap; gap: 4px; max-width: 100%; }
.qt-b.m .qt-pb { width: 13px; height: 13px; }
.qt-pb { flex: none; width: 17px; height: 17px; border-radius: 50% !important; display: inline-block; position: relative; background: #fff !important; }
.qt-pb.g { box-shadow: inset 0 0 0 2px #12263a; background: radial-gradient(circle, #12263a 0 2.7px, #fff 3.2px) !important; }
.qt-pb.x { box-shadow: inset 0 0 0 1.6px #b3261e; }
.qt-pb.x::before, .qt-pb.x::after { content: ""; position: absolute; left: calc(50% - 1px); top: 20%; width: 2px; height: 60%; background: #b3261e; transform: rotate(45deg); }
.qt-pb.x::after { transform: rotate(-45deg); }
.qt-d { margin: 0; padding-top: 8px; border-top: 1px solid #e3e9f0; font: 400 13px/1.55 var(--lectura, var(--body)); color: #14202b; }
.qt-d b { font: 700 10.5px var(--display, sans-serif); letter-spacing: .1em; text-transform: uppercase; color: var(--muted); margin-right: 6px; }
.qt-heir { margin: 0 0 10px; padding: 8px 10px; background: #fff; box-shadow: 0 1px 4px rgba(18, 38, 58, .10); border-left: 3px solid #b3261e; font: 400 13px/1.5 var(--lectura, var(--body)); color: #14202b; text-align: justify; }
.qt-heir b { color: #b3261e; }
.qt-nw { white-space: nowrap; }
.qt-u { display: inline-block; max-width: 100%; vertical-align: top; text-align: left; }
.qt-d { text-align: left; }
.qt-t .qt-u, .qt-heir .qt-u { display: inline; }
.qt-d { display: grid; grid-template-columns: auto minmax(0, 1fr); gap: 2px 8px; align-items: baseline; }
.qt-d b { margin-right: 0; } .qt-dl { display: flex; flex-wrap: wrap; gap: 2px 16px; min-width: 0; }
.qt-n .qt-u { display: inline; }
/* un solo aviso por jugador: con la etiqueta BAJA no va el icono de lesión o apercibido, y en los títulos grandes tampoco */
.qt-x a.pl[href]::after { content: none !important; display: none !important; }
.qt-bj { font: 700 10px var(--display, sans-serif); font-style: normal; letter-spacing: .09em; text-transform: uppercase; color: #b3261e; box-shadow: inset 0 0 0 1.5px #b3261e; padding: 2px 6px 1px; margin-left: 2px; line-height: 1.2; vertical-align: .08em; background: #fff; white-space: nowrap; }
.qt-n .qt-bj { font-size: 11px; vertical-align: .32em; }
.qt-card.bajaq .qt-n a.pl { opacity: .75; }
.qt-ver { display: flex; flex-wrap: wrap; gap: 6px 16px; margin: 10px 0 0; font: 400 12.5px/1.4 var(--lectura, var(--body)); color: var(--muted); }
.qt-ver span { display: inline-flex; align-items: center; gap: 6px; }
@media (prefers-reduced-motion: no-preference) { .qt-body:not([hidden]) .qt-card { animation: qt-in .35s ease backwards; } .qt-body:not([hidden]) .qt-card + .qt-card { animation-delay: .07s; } }
@keyframes qt-in { from { opacity: 0; transform: translateY(6px); } }
@media (max-width: 760px) {
  .qt-g { grid-template-columns: 1fr; gap: 12px; }
  .qt-n { font-size: 27px; }
  .qt-tabs { display: grid; grid-auto-flow: column; grid-auto-columns: 1fr; overflow: visible; }
  .qt-tab { padding: 0 6px; text-align: center; }
}
"""

JS = r"""<script>
(() => {   // «Quién los tira»: pestañas por delegación y solo dentro de su bloque
  document.addEventListener("click", ev => {
    const b = ev.target.closest && ev.target.closest(".qt-tab"); if (!b) return;
    const x = b.closest(".qt-x"); if (!x) return;
    x.querySelectorAll(".qt-tab").forEach(t => t.setAttribute("aria-pressed", t === b ? "true" : "false"));
    x.querySelectorAll(".qt-body").forEach(c => { c.hidden = c.dataset.k !== b.dataset.k; });
  });
})();
</script>"""
