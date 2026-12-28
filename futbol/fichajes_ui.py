"""«Fichajes de invierno» en la pestaña Equipos y en la ficha de cada equipo (aprobado sobre boceto el 22/12/2026).

Los datos, en `futbol/fichajes.py`. El bloque solo sale mientras dure el mercado (`fichajes.ventana`) y solo para los
equipos con movimientos; sin nada apuntado no se añade ni una letra a la página.
"""
from __future__ import annotations

import html

from . import crests, fichajes
from . import nombres as N

e = html.escape
A_LA_VISTA = 8          # equipos con movimientos que se ven sin abrir el plegable
PUESTOS = {"POR": "portero", "DEF": "defensa", "MED": "centrocampista", "DEL": "delantero"}


def _escudo(club: str, px: int) -> str:
    """El escudo de un club; de fuera sin escudo guardado, una placa con las siglas (como en «De dónde viene»)."""
    if club in fichajes.nuestros():
        return crests.img(club, px)
    k = crests.club(club)[0]
    if k:
        return crests.img(k, px)
    from .jugadores import sigla
    return f"<span class='fc-bdg' style='--s:{px}px' aria-hidden='true'><b>{e(sigla(club))}</b></span>"


def _club(club: str, panel: set) -> str:
    """El club del otro lado: si tiene ficha en este panel, se pulsa."""
    nom = e(N.corto(club))
    dentro = f"{_escudo(club, 26)}<b>{nom}</b>"
    if club in panel:
        return f"<a class='eq-lk fc-cl' href='#{crests.tslug(club)}'>{dentro}</a>"
    return f"<span class='fc-cl'>{dentro}</span>"


def _fila(f: dict, panel: set) -> str:
    from . import report as R
    llega = f["mov"] == "llega"
    otro = f["de"] if llega else f["a"]
    suyo = f["a"] if f["a"] in fichajes.nuestros() else f["de"]
    nom = R.jl(f["jugador"], suyo)          # enlace a su ficha solo si tiene una esta temporada
    puesto = f.get("puesto") or PUESTOS.get(f["pos"], "")
    puesto = puesto[:1].upper() + puesto[1:]
    lado = "de" if llega else "a"
    club = f"<em>{lado}</em>{_club(otro, panel)}"
    if f["tipo"] == "rescision" and not llega:      # se queda libre: no hay club al otro lado (28/12/2026)
        club = "<span class='fc-cl'><b>Sin equipo</b></span>"
    return (f"<li class='fc-mv'><span class='fc-tag {'fc-in' if llega else 'fc-out'}'>{'Llega' if llega else 'Se va'}</span>"
            f"<span class='fc-who'><b>{nom}</b><small>{e(puesto)}</small></span>"
            f"<span class='fc-club'>{club}</span>"
            f"<span class='fc-cond'><span>{e(fichajes.condiciones(f))}</span><i> · </i><span>{e(fichajes.dia(f['fecha']))}</span></span></li>")


def _lista(team: str, panel: set, hoy=None) -> str:
    return "<ul class='fc-l'>" + "".join(_fila(f, panel) for f in fichajes.de_equipo(team, hoy)) + "</ul>"


def recursos() -> str:
    """Los estilos, una sola vez por página y solo si hay algo apuntado."""
    return f"<style>{CSS}</style>" if fichajes.load() else ""


def equipos_html(equipos: list, hoy=None) -> str:
    """El bloque de la pestaña Equipos: una tarjeta por equipo con movimientos, el del último fichaje primero."""
    if not fichajes.ventana(hoy):
        return ""
    from . import report as R
    from . import tema
    panel = set(equipos)
    orden: list = []
    for f in fichajes.del_mercado(hoy):
        for t in (f["a"], f["de"]):
            if t in panel and t not in orden:
                orden.append(t)
    if not orden:
        return ""

    def tarjeta(t: str) -> str:
        return (f"<article class='fc-card'><h4><a class='fc-eqh' href='#{crests.tslug(t)}'>{crests.img(t, 34)}<b>{N.doble(t)}</b></a></h4>"
                f"{_lista(t, panel, hoy)}</article>")

    cuerpo = (f"<p class='fc-frase'>{e(fichajes.frase_mercado(hoy))}</p>"
              f"<div class='fc-g'>{''.join(map(tarjeta, orden[:A_LA_VISTA]))}</div>")
    resto = orden[A_LA_VISTA:]
    if resto:
        cuerpo += tema.pleg("Ver los demás equipos", f"<div class='fc-g'>{''.join(map(tarjeta, resto))}</div>")
    return R._cap("", "Fichajes de invierno", cuerpo, "fc-sec")


def equipo_html(team: str, equipos: set, numero="@@N@@", hoy=None) -> str:
    """El apartado de la ficha de un equipo, solo si tiene movimientos."""
    if not fichajes.ventana(hoy) or not fichajes.de_equipo(team, hoy):
        return ""
    from . import report as R
    return R._cap(numero, "Fichajes de invierno",
                  _lista(team, set(equipos), hoy) + f"<p class='note'>{e(fichajes.frase_mercado(hoy))}</p>", "fc-sec")


CSS = """
.fc-sec .fc-frase { margin: 0; color: var(--muted); font-size: 13.5px; text-align: justify; }
.fc-sec .pl-dd > .pl-in { display: grid; gap: 14px; }
.fc-g { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 420px), 1fr)); gap: 14px; }
.fc-sec:not(.ax > *) { margin: 0 0 16px; }
.fc-card { min-width: 0; align-content: start; background: #fff; box-shadow: 0 1px 2px rgba(18,38,58,.08), 0 14px 30px -22px rgba(18,38,58,.45); border-top: 3px solid #f0b23e; }
.fc-card h4 { margin: 0; }
.fc-eqh { display: flex; align-items: center; gap: 10px; min-height: 52px; padding: 6px 14px; background: #12263a; color: #fff !important; text-decoration: none !important; transition: background-color .15s; }
.fc-eqh:hover { background: #1d3d5c; }
.fc-eqh:focus-visible { outline: 2px solid #f0b23e; outline-offset: -3px; }
.fc-eqh b { font: 400 19px/1.1 var(--titular, "Anton"), sans-serif; text-transform: uppercase; letter-spacing: .02em; min-width: 0; }
.fc-card .fc-l { padding: 0 14px; }
.fc-sec .fc-l { list-style: none; margin: 0; }
.fc-sec > .fc-l { padding: 0; }
.fc-mv { display: grid; grid-template-columns: 62px minmax(0, 1fr) minmax(0, auto); grid-template-areas: "tag who club" ". cond cond"; align-items: center; gap: 4px 12px; padding: 11px 0; }
.fc-mv + .fc-mv { border-top: 1px solid #e3e9f0; }
.fc-tag { grid-area: tag; justify-self: start; min-width: 54px; box-sizing: border-box; padding: 4px 8px; text-align: center; font: 700 11px/1.2 var(--display); letter-spacing: .08em; text-transform: uppercase; color: #fff; }
.fc-in { background: #1b7a43; } .fc-out { background: #b8322a; }
.fc-who { grid-area: who; display: grid; gap: 1px; min-width: 0; }
.fc-who > b { font: 400 19px/1.15 var(--titular, "Anton"), sans-serif; color: #12263a; letter-spacing: .01em; overflow-wrap: anywhere; }
.fc-who > b a.pl { font: inherit; color: inherit; display: inline-block; padding: 2px 4px; margin: -2px -4px; }
.fc-who small { font-size: 12.5px; color: var(--muted); }
.fc-club { grid-area: club; display: flex; align-items: center; justify-content: flex-end; gap: 6px; min-width: 0; }
.fc-club > em { font: 700 11px var(--display); font-style: normal; letter-spacing: .08em; text-transform: uppercase; color: var(--muted); }
.fc-cl { display: inline-flex; align-items: center; gap: 7px; min-width: 0; min-height: 34px; color: #12263a !important; text-decoration: none !important; }
a.fc-cl { padding: 0 6px; margin: 0 -6px; transition: background-color .15s; }
a.fc-cl:hover { background: rgba(240,178,62,.28); }
.fc-cl b { font: 600 14px/1.2 var(--display); overflow-wrap: anywhere; }
.fc-bdg { display: inline-grid; place-items: center; flex: none; width: var(--s); height: var(--s); border-radius: 50%; background: #1b3550; color: #fff; }
.fc-bdg b { font: 700 calc(var(--s) * .34)/1 var(--display); letter-spacing: .02em; }
.fc-cond { grid-area: cond; font-size: 13px; color: #40505f; line-height: 1.4; }
.fc-cond i { font-style: normal; }
.fc-fuera { font-style: normal; font-weight: 700; color: #b8322a; }
/* por ancho de pantalla y no con «container queries»: dentro de estas rejillas costaban 50 ms en cada cambio de la página (23/12/2026) */
@media (min-width: 821px) {   /* a lo ancho (un solo equipo, o la ficha del equipo), todo en una línea */
  :is(.fc-card:only-child, .fc-sec) > .fc-l > .fc-mv { grid-template-columns: 62px minmax(0, 1.1fr) minmax(0, .8fr) minmax(0, 1.6fr); grid-template-areas: "tag who club cond"; gap: 4px 18px; }
  :is(.fc-card:only-child, .fc-sec) > .fc-l > .fc-mv > .fc-club { justify-content: flex-start; }
}
@media (max-width: 480px) {
  .fc-mv { grid-template-columns: 62px minmax(0, 1fr); grid-template-areas: "tag who" ". club" ". cond"; }
  .fc-club { justify-content: flex-start; }
  .fc-cond i { display: none; } .fc-cond > span { display: block; }      /* la condición y, debajo, el día */
}
@media (max-width: 760px) {
  .fc-cl, .fc-eqh { min-height: 44px; }
  .fc-who > b a.pl { padding: 11px 4px; margin: -11px -4px; }
}
"""
