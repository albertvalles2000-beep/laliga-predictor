"""«Sigue a tu equipo» (18A, aprobado el 10/12/2026): una franja bajo la barra de Primera y Segunda con el equipo que
elige quien mira (puesto, puntos, partidos, su racha con el último partido delante y el próximo partido). Se elige una vez
y el navegador lo recuerda (localStorage, una clave por liga). Sin equipo elegido sale una línea con el selector, que se
puede cerrar; el selector está también arriba de la vista Equipos. Con equipo elegido, «Quitar» deja de seguirlo y
esconde la franja (pedido el 10/12/2026); se vuelve a elegir desde Equipos.

Las fichas de cada equipo se escriben aquí como <template>; el navegador solo pinta la elegida.

Abajo, la píldora flotante del móvil (19B)."""
from __future__ import annotations

import html

import pandas as pd

from . import config, crests

DIAS = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


def _e(s) -> str:
    return html.escape(str(s), quote=True)


def _cuando(r) -> str:
    """«sáb 13 dic · 21:00» en hora de Madrid; sin hora si aún no está puesta."""
    from .recap import kickoff_utc
    try:
        if r.time is None or r.time != r.time or not str(r.time).strip():
            d = pd.Timestamp(r.date)
            return f"{DIAS[d.dayofweek]} {d.day} {MESES[d.month - 1]}"
        k = kickoff_utc(pd.DataFrame([{"date": pd.Timestamp(r.date), "time": r.time}])).iloc[0].tz_convert("Europe/Madrid")
        return f"{DIAS[k.dayofweek]} {k.day} {MESES[k.month - 1]} · {k:%H:%M}"
    except Exception:
        return ""


def _selector(teams: list[str], cls: str = "") -> str:
    from . import nombres
    ops = "".join(f"<option value='{crests.tslug(t)}'>{_e(nombres.oficial(t))}</option>" for t in sorted(teams, key=lambda t: nombres.oficial(t).lower()))   # el nombre de LaLiga («FC Barcelona»)
    return f"<select class='tu-s{(' ' + cls) if cls else ''}' aria-label='Elige tu equipo'><option value=''>Elige equipo…</option>{ops}</select>"


def build(matches: pd.DataFrame, fichas: set) -> tuple[str, str]:
    """(franja con las plantillas de cada equipo, línea con el selector para la vista Equipos)."""
    from . import report as R
    season = matches[matches.played].season.max()
    m = matches[matches.season == season]
    teams = sorted(set(m.home) | set(m.away), key=lambda t: t.lower())
    hoy = pd.Timestamp.today().normalize() + pd.Timedelta(days=1)
    tpls = []
    for t in teams:
        st = R.season_stats(t, hoy) or {}
        chips = R._form_chips(t, hoy, "h")[0]
        pj = int((m.played & ((m.home == t) | (m.away == t))).sum())
        sl = crests.tslug(t)
        nx = m[~m.played & ((m.home == t) | (m.away == t))].sort_values("date").head(1)
        prox = ""
        if len(nx):
            r = nx.iloc[0]
            casa = r.home == t
            fs = R.slug(r.match_id)
            dentro = (f"<small>Próximo</small><b>{_e(r.away if casa else r.home)}</b>"
                      f"<span>{_e(_cuando(r))}{' · ' if _cuando(r) else ''}{'en casa' if casa else 'fuera'}</span>")
            fs = fs if fs in fichas else (fs + "-prox" if fs + "-prox" in fichas else fs)   # la ficha del partido sin jugar se llama «p-…-prox»
            prox = (f"<a class='tu-pr' href='#{fs}'>{dentro}</a>" if fs in fichas else f"<span class='tu-pr'>{dentro}</span>")
        cifras = (f"<strong>{st['pos']}.º</strong> · {st['pts']} puntos · {pj} partidos" if st else f"{pj} partidos")
        tpls.append(f"<template class='tu-t' data-t='{sl}'><a class='tu-cr' href='#{sl}' aria-label='{_e(t)}'>{crests.img(t, 46)}</a>"
                    f"<div class='tu-i'><small>Tu equipo</small><a class='tu-n' href='#{sl}'>{_e(t)}</a><div class='tu-d'>{cifras}</div>"
                    f"{f'<div class=fm>{chips}</div>' if chips else ''}</div>{prox}"
                    f"<div class='tu-b'><button type='button' class='tu-c'>Cambiar</button>"
                    f"<button type='button' class='tu-q' aria-label='Dejar de seguir a {_e(t)}'>Quitar</button></div></template>")
    k = f"lab-tu-{config.LIGA}"
    franja = (f"<div class='tu' id='tu-eq' data-k='{k}' hidden><div class='tu-sel' hidden><span class='tu-l'>Sigue a tu equipo</span>"
              f"{_selector(teams)}<button type='button' class='tu-x' aria-label='Cerrar'>×</button></div><div class='tu-on' hidden></div>"
              f"{''.join(tpls)}</div>{JS_TU}")
    linea = f"<div class='tu-eqv'><span class='tu-l'>Tu equipo</span>{_selector(teams)}</div>"
    return franja, linea


CSS = """
.re-c { display: block; margin-top: 12px; min-height: 44px; padding: 0 18px; border: 0; background: #f0b23e; color: #12263a; font: 700 13px var(--display); letter-spacing: .06em; text-transform: uppercase; cursor: pointer; }
.tu { margin: -14px 0 14px; }
#tu-eq:not([hidden]) ~ .view > .vst:first-child { margin-top: 0; }   /* la cabecera de la pestaña sube bajo la barra; con la franja, no */
.tu-on { display: grid; grid-template-columns: auto minmax(0, 1fr) auto auto; gap: 14px; align-items: center; background: var(--navy, #12263a); color: #fff;
  padding: 12px 16px; position: relative; overflow: hidden; isolation: isolate; box-shadow: 0 14px 30px -22px rgba(18,38,58,.6); }
.tu-on::after { content: ""; position: absolute; right: -30px; top: 0; bottom: 0; width: 120px; background: var(--ambar, #f0b23e); transform: skewX(-20deg); opacity: .14; z-index: -1; }
.tu-cr { display: block; line-height: 0; transition: transform .25s; } .tu-cr:hover { transform: scale(1.08); }
.tu-i { min-width: 0; }
.tu-i small, .tu-pr small { display: block; font: 700 11px var(--display); letter-spacing: .1em; text-transform: uppercase; color: var(--ambar, #f0b23e); }
.tu-n { display: inline-block; font: 400 24px/1.05 var(--titular); text-transform: uppercase; color: #fff; text-decoration: none; letter-spacing: .01em;
  transition: text-shadow .2s; } .tu-n:hover { text-shadow: 0 0 14px rgba(255,255,255,.45); }
.tu-d { font: 500 13px var(--display); color: #dbe3ea; } .tu-d strong { color: #fff; }
.tu-on .fm { display: flex; gap: 3px; align-items: center; margin-top: 6px; }
.tu-on .fm i { width: 18px; height: 18px; display: grid; place-items: center; font: 700 10px var(--display); font-style: normal; color: #fff; }
.tu-on .fm i.ult { width: 22px; height: 22px; font-size: 12px; box-shadow: 0 0 0 2px var(--navy, #12263a), 0 0 0 3.5px var(--ambar, #f0b23e); margin-right: 3px; }
.tu-pr { display: block; text-align: right; font: 500 13px var(--display); color: #dbe3ea; text-decoration: none; padding: 6px 10px; border-radius: 6px;
  transition: background .2s, box-shadow .2s; } .tu-pr b { display: block; font: 700 18px var(--display); color: #fff; }
a.tu-pr:hover { background: rgba(255,255,255,.08); box-shadow: 0 8px 18px -10px rgba(0,0,0,.7); }
.tu-b { align-self: start; display: grid; justify-items: end; gap: 2px; }
.tu-c, .tu-q { border: 0; background: transparent; color: var(--ambar, #f0b23e); font: 700 11px var(--display); letter-spacing: .08em;
  text-transform: uppercase; cursor: pointer; padding: 4px 2px; }
.tu-q { color: #c3cfda; }
.tu-c:hover { text-shadow: 0 0 10px rgba(240,178,62,.6); }
.tu-q:hover { color: #fff; text-shadow: 0 0 10px rgba(255,255,255,.5); }
.tu-sel, .tu-eqv { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; background: var(--surface, #fff); padding: 10px 14px;
  box-shadow: 0 1px 0 rgba(18,38,58,.08), 0 14px 30px -22px rgba(18,38,58,.45); }
.tu-eqv { margin: 0 0 14px; }
.tu-l { display: inline-flex; align-items: center; gap: 8px; font: 400 17px/1 var(--titular); color: var(--navy, #12263a); text-transform: uppercase; letter-spacing: .02em; }
.tu-l::before { content: ""; width: 7px; height: 16px; background: var(--ambar, #f0b23e); transform: skewX(-16deg); }
.tu-s { font: 700 14px var(--display); padding: 7px 10px; border: 0; border-radius: 4px; background: var(--surface-2, #f1f4f8); color: var(--navy, #12263a); cursor: pointer; max-width: 100%; }
.tu-s:hover { box-shadow: 0 3px 10px -4px rgba(18,38,58,.45); }
.tu-x { flex: none; margin-left: auto; border: 0; background: transparent; color: var(--muted, #5a6673); font-size: 22px; line-height: 1; cursor: pointer; padding: 0 4px; }
@media (prefers-reduced-motion: no-preference) {
  .tu-on.tu-in { animation: tu-in .45s cubic-bezier(.2,.8,.2,1) backwards; }
  .tu-on.tu-in .fm i { animation: tu-chip .35s cubic-bezier(.3,1.4,.5,1) backwards; animation-delay: calc(.25s + var(--i, 0) * 70ms); }
  .tu-on.tu-out { animation: tu-out .24s ease-in forwards; }
}
@keyframes tu-out { to { opacity: 0; transform: translateY(-8px); } }
@keyframes tu-in { from { opacity: 0; transform: translateY(-8px); } }
@keyframes tu-chip { from { opacity: 0; transform: scale(.4); } }
@media (max-width: 760px) {
  .tu-on { grid-template-columns: auto minmax(0, 1fr) auto; gap: 10px 12px; padding: 12px 14px; }
  .tu-n { font-size: 21px; }
  .tu-b { grid-row: 1; grid-column: 3; }
  .tu-pr { grid-column: 1 / -1; text-align: left; display: flex; flex-wrap: wrap; gap: 4px 8px; align-items: baseline; padding: 8px 0 0; border-radius: 0;
    border-top: 1px solid rgba(255,255,255,.16); } .tu-pr b { display: inline; font-size: 15px; } .tu-pr small { display: inline; }
  a.tu-pr:hover { background: transparent; box-shadow: none; }
}
"""

JS_TU = r"""<script>(() => {   // va pegado a la franja: si se pintaba al final de la carga, empujaba toda la página (28/12/2026)
  const box = document.getElementById("tu-eq"); if (!box) return;
  const K = box.dataset.k, sel = box.querySelector(".tu-sel"), on = box.querySelector(".tu-on");
  const lee = () => { try { return localStorage.getItem(K) || ""; } catch (e) { return ""; } };
  const guarda = v => { try { localStorage.setItem(K, v); } catch (e) {} };
  const plantilla = t => t && t !== "-" ? box.querySelector(`template.tu-t[data-t="${CSS.escape(t)}"]`) : null;
  let cambiando = false;
  function pinta(anima) {
    const v = lee(), T = plantilla(v);
    document.querySelectorAll("select.tu-s").forEach(s => { s.value = T ? v : ""; });
    cambiando = false;
    if (T) {
      on.replaceChildren(T.content.cloneNode(true));
      on.querySelectorAll(".fm i").forEach((c, i) => c.style.setProperty("--i", i));
      on.classList.remove("tu-in", "tu-out"); if (anima) { void on.offsetWidth; on.classList.add("tu-in"); }
      on.hidden = false; sel.hidden = true; box.hidden = false;
    } else if (v === "-") box.hidden = true;
    else { on.hidden = true; sel.hidden = false; box.hidden = false; }
  }
  document.addEventListener("change", ev => {
    const s = ev.target.closest && ev.target.closest("select.tu-s"); if (!s) return;
    guarda(s.value); pinta(true);
  });
  box.addEventListener("click", ev => {
    if (ev.target.closest(".tu-c")) { cambiando = true; on.hidden = true; sel.hidden = false; const s = sel.querySelector("select"); if (s) s.focus(); }
    else if (ev.target.closest(".tu-x")) { if (cambiando) pinta(false); else { guarda("-"); pinta(false); } }
    else if (ev.target.closest(".tu-q")) {
      guarda("-");
      if (matchMedia("(prefers-reduced-motion: reduce)").matches) pinta(false);
      else { on.classList.remove("tu-in"); on.classList.add("tu-out"); setTimeout(() => pinta(false), 240); }
    }
  });
  pinta(true);
  document.addEventListener("DOMContentLoaded", () => { const v = lee(); if (plantilla(v)) document.querySelectorAll("select.tu-s").forEach(s => { s.value = v; }); });
})();</script>"""
JS = ""


# ---------------------------------------------------------------------------------------------------------------------
# Píldora flotante en el móvil (19B, aprobada el 10/12/2026): las cinco pestañas abajo, donde llega el pulgar, en una
# píldora azul marino que se esconde al bajar y vuelve al subir. La pestaña en la que se está va en ámbar.
_ICONOS = [
    ("jornada", "Jornada", '<path d="M4 5h16v15H4z"/><path d="M4 10h16M9 3v4M15 3v4"/>'),
    ("apuestas", "Apuestas", '<path d="M4 7h16v10H4z"/><path d="M9 7v10" stroke-dasharray="2 2"/><circle cx="15" cy="12" r="2"/>'),
    ("temporada", "Temporada", '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>'),
    ("estadisticas", "Estadísticas", '<path d="M3 3v18h18"/><path d="M7 15l4-4 3 3 5-6"/>'),
    ("equipos", "Equipos", '<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/>'),
]


def pildora_html() -> str:
    links = "".join(f"<a href='#v-{v}' data-pv='{v}'><svg viewBox='0 0 24 24' aria-hidden='true'>{ic}</svg><span>{n}</span></a>"
                    for v, n, ic in _ICONOS)
    # Interno, al final y en gris (14/12/2026: arriba en el móvil se quedaba solo y ocupaba el sitio más visible)
    links += ("<!--INT--><a href='#v-interno' data-pv='interno' class='pil-int'><svg viewBox='0 0 24 24' aria-hidden='true'>"
              "<rect x='5' y='11' width='14' height='9' rx='2'/><path d='M8 11V8a4 4 0 0 1 8 0v3'/></svg><span>Interno</span></a><!--/INT-->")
    return f"<nav class='pil' aria-label='Secciones'>{links}</nav><div class='pil-sp' aria-hidden='true'></div>"


CSS_PILDORA = """
.pil, .pil-sp { display: none; }
@media (max-width: 760px) {
  .pil { position: fixed; z-index: 60; left: max(12px, env(safe-area-inset-left, 0px)); right: max(12px, env(safe-area-inset-right, 0px));
    bottom: calc(10px + env(safe-area-inset-bottom, 0px)); display: grid; grid-auto-flow: column; grid-auto-columns: minmax(0, 1fr); padding: 6px 4px;
    background: var(--navy, #12263a); border-radius: 22px; box-shadow: 0 10px 24px -10px rgba(0,0,0,.6), 0 0 0 1px rgba(255,255,255,.06) inset;
    transition: transform .35s cubic-bezier(.3,.8,.3,1); }
  .pil.hide { transform: translateY(calc(100% + 24px + env(safe-area-inset-bottom, 0px))); }
  .pil a { display: grid; justify-items: center; gap: 2px; min-width: 0; margin: 0 2px; padding: 5px 0 4px; border-radius: 16px; color: #b8c6d4;
    font: 700 9.5px var(--display); letter-spacing: .02em; text-decoration: none; transition: background .25s, color .25s; }
  .pil a span { max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .pil a svg { width: 22px; height: 22px; stroke: currentColor; fill: none; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; }
  .pil a.on { color: var(--navy, #12263a); background: var(--ambar, #f0b23e); }
  .pil-sp { display: block; height: calc(78px + env(safe-area-inset-bottom, 0px)); }
  /* el botón «volver arriba» va encima de la píldora, no debajo (13/12/2026) */
  .lab-top { bottom: calc(88px + env(safe-area-inset-bottom, 0px)); }
  /* las pestañas van en la píldora y arriba no se repiten; Interno también va en ella, al final y en gris (14/12/2026) */
  .ab-sub .tabs a { display: none; }
  .pil a.pil-int { color: #7d8b99; } .pil a.pil-int.on { color: var(--navy, #12263a); }
}
@media (prefers-reduced-motion: reduce) { .pil, .pil a { transition: none; } }
"""

JS_PILDORA = r"""<script>(() => {
  const p = document.querySelector(".pil"); if (!p) return;
  const marca = () => {
    const t = document.querySelector(".tabs a[aria-current=page]"), v = t ? t.dataset.view : (window.__lastView || "jornada");
    p.querySelectorAll("a").forEach(a => a.classList.toggle("on", a.dataset.pv === v));
  };
  addEventListener("hashchange", () => setTimeout(marca, 0)); marca();
  let y0 = scrollY;
  (window.__labSc = window.__labSc || []).push({pinta: (_, s) => {
    const y = s.y, fin = s.vh + y >= s.alto - 40;
    if (!s.movil || Math.abs(y - y0) < 6) return;
    const esc = y > y0 && y > 80 && !fin; y0 = y;
    if (p.classList.contains("hide") !== esc) p.classList.toggle("hide", esc);
  }});
})();</script>"""


# índice de apartados de las fichas de equipo y de partido (21/12/2026): va con la navegación, que ya está en las tres ligas
from . import indice as _indice
CSS += _indice.CSS
JS += _indice.JS
from . import flechas as _flechas   # filas con desplazamiento: degradado en el borde y flechas (21/12/2026)
CSS += _flechas.CSS
JS += _flechas.JS
