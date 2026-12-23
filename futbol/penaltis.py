"""Los lanzadores de penaltis de cada equipo (W4, aprobado por el usuario el 18/12/2026).

Sale de la narración jugada a jugada (`pbp_shots`, situación «penalti»): quién tiró cada penalti de su equipo en Liga, en
qué minuto y cómo acabó (gol, parado, fuera o al palo). En la ficha del equipo, los de esta temporada y, si este año aún
no ha tirado ninguno o hay pocos, los de la pasada que siguen en la plantilla. (La franja de la ficha del partido pasó a
`quien_tira.py` el 19/12/2026.)
"""
from __future__ import annotations

import math
from html import escape as e

import pandas as pd

from . import db, nombres

_CACHE: dict = {}

RES = {"gol": ("Gol", "g"), "puerta": ("Parado", "x"), "fuera": ("Fuera", "x"), "palo": ("Al palo", "x"),
       "bloqueado": ("Parado", "x")}


_NLP = ('cero', 'uno', 'dos', 'tres', 'cuatro', 'cinco', 'seis', 'siete', 'ocho', 'nueve')


def _nl(k):
    k = int(k)
    return _NLP[k] if 0 <= k <= 9 else str(k)


def _tabla() -> pd.DataFrame:
    if "t" not in _CACHE:
        try:
            p = db.query("SELECT s.match_id, s.season, s.team, s.jugador, s.minuto, s.resultado, m.date, m.home, m.away "
                         "FROM pbp_shots s JOIN matches m USING(match_id) WHERE s.situacion='penalti'")
            p["date"] = pd.to_datetime(p.date, errors="coerce")
            al = nombres.alias()      # un solo nombre por jugador (23/12/2026)
            p["jugador"] = [al.get((t, j), j) for t, j in zip(p.team, p.jugador)]
            _CACHE["t"] = p.sort_values(["date", "minuto"])
        except Exception:
            _CACHE["t"] = pd.DataFrame()
    return _CACHE["t"]


def _plantilla(team: str, season: str) -> set:
    k = ("pl", team, season)
    if k not in _CACHE:
        try:
            x = db.query("SELECT DISTINCT p.player FROM player_stats p JOIN matches m USING(match_id) "
                         "WHERE p.team=? AND m.season=? AND p.minutes > 0", (team, season))
            _CACHE[k] = nombres.unificados(team, x.player)
        except Exception:
            _CACHE[k] = set()
    return _CACHE[k]


def _anterior(season: str) -> str:
    try:
        a = int(season[:4]) - 1
        return f"{a}-{str(a + 1)[2:]}"
    except Exception:
        return ""


def lanzadores(team: str, season: str) -> list[dict]:
    """Los que han tirado penaltis por el equipo: esta temporada y, de la pasada, los que siguen en la plantilla. El más
    reciente primero. [{"n", "t" (lista de (resultado, minuto, rival, fecha)), "g", "tot", "pasada"}]."""
    T = _tabla()
    if T.empty:
        return []
    out = []
    for sea, pasada in ((season, False), (_anterior(season), True)):
        x = T[(T.team == team) & (T.season == sea)]
        if pasada:
            pl = _plantilla(team, season)
            x = x[x.jugador.isin(pl) & ~x.jugador.isin({o["n"] for o in out})]
        for n, y in sorted(x.groupby("jugador"), key=lambda kv: kv[1].date.max(), reverse=True):
            t = [(str(r.resultado), math.ceil(r.minuto) if r.minuto == r.minuto else None,
                  r.away if r.home == team else r.home, r.date) for r in y.itertuples()]
            out.append({"n": n, "t": t, "g": sum(1 for z in t if z[0] == "gol"), "tot": len(t), "pasada": pasada})
        if out and not pasada and sum(o["tot"] for o in out) >= 3:
            break          # con tres o más este año ya se sabe quién los tira
    return out


def _de(g: int, tot: int) -> str:
    """«2 de 3» para las casillas con cifra."""
    return f"{g} de {tot}"


def _de_l(g: int, tot: int) -> str:
    """«dos de tres», para cuando va dentro de una frase (del uno al nueve en letra, 21/12/2026)."""
    return f"{_nl(g)} de {_nl(tot)}"


def _fila(o: dict, team: str, jl, i: int, etq: str) -> str:
    """Una fila de lanzador: nombre, los últimos penaltis en balones (relleno gol, cruz fallo) y «N de M»."""
    bolas = "".join(f"<i class='pn-b {RES.get(r, ('', 'x'))[1]}' title='{e(RES.get(r, (r, ''))[0])}"
                    f"{f' en el {m}&#39;' if m else ''} contra {e(nombres.el(riv))}'></i>"
                    for r, m, riv, _ in o["t"])
    if o["tot"] == 1:      # solo se sabe el último: el icono basta, con su explicación
        r, m, riv, _ = o["t"][0]
        ic = (f"<i class='pn-b {RES.get(r, ('', 'x'))[1]}' title='{'Marcó' if o['g'] else 'Falló'} el último"
              f"{f', en el {m}&#39;' if m else ''}, contra {e(nombres.el(riv))}'></i>")
        return (f"<li class='un' style='--i:{i}'><span class='pn-n'>{jl(o['n'], team)}{etq}</span><span class='pn-bs'>{ic}</span>"
                f"<b class='pn-c'>{_de(o['g'], o['tot'])}</b></li>")
    return (f"<li style='--i:{i}'><span class='pn-n'>{jl(o['n'], team)}{etq}</span><span class='pn-bs'>{bolas}</span>"
            f"<b class='pn-c'>{_de(o['g'], o['tot'])}</b></li>")


def resumen(team: str, season: str, jl) -> str:
    """La línea que se ve sin abrir «Los penaltis» (HTML, con el nombre pulsable): el que más tira y cómo le va (20/12/2026)."""
    L = lanzadores(team, season)
    if not L:
        return ""
    este = [o for o in L if not o["pasada"]]
    if not este:
        o = L[0]
        return f"Penaltis: esta temporada aún no ha tirado ninguno; la pasada, {jl(o['n'], team)}, {_de_l(o['g'], o['tot'])}."
    from . import fichajes
    idos = nombres.unificados(team, fichajes.se_fue(team))          # la frase habla de quien sigue; si se han ido todos, del que más tiró
    o = max([z for z in este if z["n"] not in idos] or este, key=lambda z: (z["tot"], z["g"]))
    s = f"Penaltis: {jl(o['n'], team)}, {_de_l(o['g'], o['tot'])} esta temporada"
    if len(este) > 1:
        s += f"; el equipo, {_de_l(sum(z['g'] for z in este), sum(z['tot'] for z in este))}"
    return s + "."


def equipo_html(team: str, season: str, jl) -> tuple[str, str] | None:
    """El bloque «Los penaltis» de la ficha del equipo: (título, cuerpo), o None si no hay nada que contar."""
    L = lanzadores(team, season)
    if not L:
        return None
    T = _tabla()
    este = T[(T.team == team) & (T.season == season)]
    from . import fichajes
    idos = nombres.unificados(team, fichajes.se_fue(team))
    filas = []
    for i, o in enumerate(L):
        etq = "<em class='pn-e'>La temporada pasada</em>" if o["pasada"] else ("<em class='pn-e a'>El último</em>" if i == 0 else "")
        if o["n"] in idos:
            etq = "<em class='pn-e'>Ya no está</em>"
        filas.append(_fila(o, team, jl, i, etq))
    if len(este):
        g = int((este.resultado == "gol").sum())
        n_ = len(este)
        pie = (f"Esta temporada ha tirado {'un' if n_ == 1 else _nl(n_)} {'penalti' if n_ == 1 else 'penaltis'} en Liga"
               f" y {'no ha marcado ninguno' if g == 0 else 'lo ha marcado' if n_ == 1 else 'ha marcado ' + _nl(g)}.")
    else:
        pie = "Esta temporada aún no ha tirado ningún penalti en Liga."
    return ("Los penaltis", f"<ul class='pn-l'>{''.join(filas)}</ul><p class='note'>{e(pie)} El balón relleno es gol; "
                            f"la cruz, parado, fuera o al palo. Toca o pasa el ratón por cada uno para ver el partido.</p>")


CSS = """
.pn-l { list-style: none; margin: 0; padding: 0; display: grid; gap: 0; }
.pn-l li { display: grid; grid-template-columns: minmax(0, 1fr) auto 76px; align-items: center; gap: 12px; padding: 9px 12px; background: #fff; border-left: 3px solid #f0b23e; border-bottom: 1px solid #e3e9f0; }
.pn-l li:last-child { border-bottom: 0; } .pn-l li.pn-0 { display: block; color: var(--muted); font-weight: 400; }
.pn-n { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 8px; min-width: 0; font: 600 15px var(--display); }
.pn-e { font: 700 10.5px var(--etiqueta, var(--display)); font-style: normal; letter-spacing: .06em; text-transform: uppercase; color: var(--muted); }
.pn-e.a { padding: 2px 7px; color: #12263a; background: #f0b23e; }
.pn-bs { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 4px; max-width: 220px; }
.pn-b { width: 16px; height: 16px; border-radius: 50% !important; cursor: help; }
.pn-b.g { background: radial-gradient(circle, #12263a 0 2.6px, #fff 3px) !important; box-shadow: inset 0 0 0 2px #12263a; }
.pn-b.x { position: relative; background: #fff !important; box-shadow: inset 0 0 0 1.5px #b3261e; }
.pn-b.x::before, .pn-b.x::after { content: ""; position: absolute; left: 7px; top: 3px; width: 2px; height: 10px; background: #b3261e; transform: rotate(45deg); }
.pn-b.x::after { transform: rotate(-45deg); }
.pn-c { font: 400 19px/1 var(--titular, "Anton"), sans-serif; color: #12263a; text-align: right; font-variant-numeric: tabular-nums; }
@media (max-width: 640px) { .pn-l li { grid-template-columns: minmax(0, 1fr) 70px; } .pn-bs { grid-column: 1 / -1; justify-content: flex-start; max-width: none; grid-row: 2; } }
@media (prefers-reduced-motion: no-preference) { .pn-l li { animation: mv-up .45s cubic-bezier(.2,.7,.2,1) backwards; animation-delay: calc(var(--i, 0) * 60ms); } }
"""
