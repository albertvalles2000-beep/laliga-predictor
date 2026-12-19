"""Los lanzadores de penaltis de cada equipo (W4, aprobado por el usuario el 18/12/2026).

Sale de la narración jugada a jugada (`pbp_shots`, situación «penalti»): quién tiró cada penalti de su equipo en Liga, en
qué minuto y cómo acabó (gol, parado, fuera o al palo). En la ficha del equipo, los de esta temporada y, si este año aún
no ha tirado ninguno o hay pocos, los de la pasada que siguen en la plantilla; en la ficha de un partido por jugar, los
lanzadores de los dos equipos en una franja.
"""
from __future__ import annotations

import math
from html import escape as e

import pandas as pd

from . import db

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
            _CACHE[k] = set(x.player)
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
    return f"{g} de {tot}"


def _fila(o: dict, team: str, jl, i: int, etq: str) -> str:
    """Una fila de lanzador: nombre, los últimos penaltis en balones (relleno gol, cruz fallo) y «N de M»."""
    from . import nombres
    bolas = "".join(f"<i class='pn-b {RES.get(r, ('', 'x'))[1]}' title='{e(RES.get(r, (r, ''))[0])}"
                    f"{f' en el {m}&#39;' if m else ''} contra {e(nombres.el(riv))}'></i>"
                    for r, m, riv, _ in o["t"])
    if o["tot"] == 1:      # solo se sabe el último: el icono basta, con su explicación
        r, m, riv, _ = o["t"][0]
        ic = (f"<i class='pn-b {RES.get(r, ('', 'x'))[1]}' title='{'Marcó' if o['g'] else 'Falló'} el último"
              f"{f', en el {m}&#39;' if m else ''}, contra {e(nombres.el(riv))}'></i>")
        return (f"<li class='un' style='--i:{i}'><span class='pn-n'>{jl(o['n'], team)}{etq}</span><span class='pn-bs'>{ic}</span></li>")
    return (f"<li style='--i:{i}'><span class='pn-n'>{jl(o['n'], team)}{etq}</span><span class='pn-bs'>{bolas}</span>"
            f"<b class='pn-c'>{_de(o['g'], o['tot'])}</b></li>")


def equipo_html(team: str, season: str, jl) -> tuple[str, str] | None:
    """El bloque «Los penaltis» de la ficha del equipo: (título, cuerpo), o None si no hay nada que contar."""
    from . import nombres
    L = lanzadores(team, season)
    if not L:
        return None
    T = _tabla()
    este = T[(T.team == team) & (T.season == season)]
    filas = []
    for i, o in enumerate(L):
        etq = "<em class='pn-e'>La temporada pasada</em>" if o["pasada"] else ("<em class='pn-e a'>El último</em>" if i == 0 else "")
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


def partido_html(r, season: str, jl) -> str:
    """La franja «Quién tira los penaltis» de la ficha de un partido por jugar (vacía si no se sabe de ninguno)."""
    from . import crests, nombres
    if getattr(r, "fthg", None) == getattr(r, "fthg", None) and getattr(r, "fthg", None) is not None:
        return ""
    cols, hay = [], False
    for team in (r.home, r.away):
        L = lanzadores(team, season)[:2]
        hay = hay or bool(L)
        li = "".join(_fila(o, team, jl, i, "<em class='pn-e'>La temporada pasada</em>" if o["pasada"] else "")
                     for i, o in enumerate(L)) or "<li class='pn-0'>Aún no ha tirado ninguno</li>"
        cols.append(f"<div><h4>{crests.img(team, 18)}{e(nombres.corto(team))}</h4><ul class='pn-l'>{li}</ul></div>")
    if not hay:
        return ""
    return f"<div class='panel pnp'><h3>Quién tira los penaltis</h3><div class='pnp-c'>{''.join(cols)}</div></div>"


CSS = """
.pn-l { list-style: none; margin: 0; padding: 0; display: grid; gap: 0; }
.pn-l li { display: grid; grid-template-columns: minmax(0, 1fr) auto 76px; align-items: center; gap: 12px; padding: 9px 12px; background: #fff; border-left: 3px solid #f0b23e; border-bottom: 1px solid #e3e9f0; }
.pn-l li.un { grid-template-columns: minmax(0, 1fr) auto; }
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
.pnp-c { display: grid; grid-template-columns: 1fr 1fr; gap: 6px 22px; }
.pnp h4 { display: flex; align-items: center; gap: 6px; margin: 0 0 6px; font: 600 13px var(--display); color: #12263a; }
@media (max-width: 640px) { .pn-l li { grid-template-columns: minmax(0, 1fr) 70px; } .pn-l li.un { grid-template-columns: minmax(0, 1fr) auto; } .pnp .pn-l li { grid-template-columns: minmax(0, 1fr) auto auto; } .pnp .pn-l li.un { grid-template-columns: minmax(0, 1fr) auto; } .pnp .pn-bs { grid-column: auto; grid-row: auto; justify-content: flex-end; } .pn-bs { grid-column: 1 / -1; justify-content: flex-start; max-width: none; grid-row: 2; } .pnp-c { grid-template-columns: 1fr; } }
@media (prefers-reduced-motion: no-preference) { .pn-l li { animation: mv-up .45s cubic-bezier(.2,.7,.2,1) backwards; animation-delay: calc(var(--i, 0) * 60ms); } }
"""
