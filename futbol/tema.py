"""Tema de toda la web: «Pizarra» (10/12/2026). El lenguaje de la cabecera de la Portada llevado al resto.

Lo eligió el usuario entre tres bocetos (Pizarra, Prensa, Cromos) después de decir que el crema no le convencía y que el
resto de la web se veía «más cutre» que la Portada. Solo cambia el formato, no la estructura ni el contenido:
- Fondo «Cabecera a sangre» (23/12/2026, `futbol/fondo.py`): arriba el azul marino con el campo a tiza y el corte ámbar,
  debajo gris azulado con la cuadrícula; bloques blancos sin borde, con sombra.
- Cabeceras y títulos de bloque en azul marino, con la letra estrecha (Anton) y la marca ámbar inclinada.
- Todo lo que se lee va sobre claro, con texto oscuro. Una web entera en oscuro se probó tres veces el 9/12 y no se
  leía bien: no se repite.
- La Quiniela va con sus colores de siempre, rojo sobre blanco (`oficial=True`): no se le cambian los colores.

Se aplica al final, sobre la página ya montada, en los cinco paneles. Cualquier cambio de color pasa el medidor de
contraste de la skill revision-panel antes de publicarse.
"""
from __future__ import annotations

import colorsys
import os
import re

from . import fondo

# letra «Prensa» (13/12/2026, elegida entre Deportiva, Prensa y Contundente): Libre Franklin para todo lo que no es texto
# largo y, para leer (previas, crónicas, «Cómo fue»), IBM Plex Sans desde el 14/12/2026 (antes Source Serif 4); titulares en Anton
FUENTES = ("<link rel='stylesheet' href='https://fonts.googleapis.com/css2?family=Anton&family=Libre+Franklin:ital,wght@0,400;0,500;0,600;0,700;1,400"
           "&family=IBM+Plex+Sans:ital,wght@0,400;0,500;0,600;0,700;1,400&family=Bebas+Neue&display=swap'>")

# el nombre (17/12/2026): «Al Segundo Palo», en Bebas Neue (elegida entre doce letras; antes, Chakra Petch) y con la jugada
# dibujada a tiza (boceto C, elegido entre «El centro al segundo palo», «Escudo de club» y «Dibujado a tiza»): la portería vista desde arriba, la flecha ámbar
# que busca el palo de lejos, una X y un círculo. Sustituye a «El Laboratorio» en todo lo público.
NOMBRE = "Al Segundo Palo"


def marca_svg(cls: str = "brand-i", tiza: bool = False) -> str:
    """El dibujo de la marca (18/12/2026, boceto T1 «Pizarra a tiza, un poco más lejos»): la portería vista desde arriba,
    la X de quien centra y la flecha ámbar a rayas que se abre hacia fuera y se cierra al segundo palo, donde espera el
    balón. Siempre con el temblor de la tiza; `tiza` (la entrada de la Portada, en grande) lo pinta con trazo más fino."""
    g = 4.5 if tiza else 6
    return (f'<svg class="{cls}" viewBox="1 7 96 86" aria-hidden="true"><defs><filter id="asp-tiza" x="-10%" y="-10%" width="120%" height="120%">'
            '<feTurbulence type="fractalNoise" baseFrequency=".9" numOctaves="2" seed="4"/><feDisplacementMap in="SourceGraphic" scale="2.4"/></filter></defs>'
            '<g fill="none" stroke-linecap="round" stroke-linejoin="round" filter="url(#asp-tiza)">'
            f'<path d="M6 30H94" stroke="currentColor" stroke-width="2.5" opacity=".5"/>'
            f'<path d="M34 30V12H74V30" stroke="currentColor" stroke-width="{g + .5}"/>'
            f'<circle cx="74" cy="38" r="6" stroke="currentColor" stroke-width="{g - .5}"/>'
            f'<path d="M5 66l9 10M14 66l-9 10" stroke="currentColor" stroke-width="{g}"/>'
            f'<path class="asp-tr" d="M14 76C36 96 68 88 69 50" stroke="#f0b23e" stroke-width="{g}" stroke-dasharray="7 6"/>'
            f'<path d="M63.8 56.1L69 50L72.9 57" stroke="#f0b23e" stroke-width="{g}"/>'
            '</g></svg>')


CSS_PIZARRA = """
:root {
  --bg: #eaeff4; --surface: #ffffff; --surface-2: #f1f4f8; --fg: #14202b; --muted: #5a6673; --line: #dfe5ec; --line-2: #c7d0d9;
  --navy: #12263a; --navy-2: #1b3550; --navy-ink: #b3c1d0; --sky: #8cc4f5; --strong: #12263a; --ambar: #f0b23e;
  color-scheme: light;
}
html { background: var(--bg); }
body { color: var(--fg); background-color: var(--bg);
  background-image: linear-gradient(rgba(18,38,58,.045) 1px, transparent 1px), linear-gradient(90deg, rgba(18,38,58,.045) 1px, transparent 1px);
  background-size: 44px 44px; }
::selection { background: #12263a; color: #fff; }
/* bloques blancos sin borde, con sombra; el título, banda azul marino con la marca ámbar inclinada */
.box, .panel, .match, .combo, .stat, .tbl-wrap, .chart, .kp, .qi, .card { border-color: transparent !important; border-radius: 0 !important;
  box-shadow: 0 1px 0 rgba(18,38,58,.08), 0 14px 30px -22px rgba(18,38,58,.45); }
.axc .panel, .jp-kp .kp { box-shadow: none; }
.box h4 { display: flex; align-items: center; gap: 10px; padding: 10px 14px !important; background: var(--navy) !important; color: #fff !important;
  font: 400 18px/1.1 var(--titular) !important; letter-spacing: .03em !important; }
.box h4::before { content: ""; flex: none; width: 8px; height: 18px; background: var(--ambar); transform: skewX(-16deg); }
.box h4 span { float: none !important; margin-left: auto; font: 500 12px var(--display) !important; }
.panel h3, .detail .panel h3, details.panel > summary { font: 400 17px/1.1 var(--titular) !important; letter-spacing: .03em !important; color: var(--navy) !important; }
.panel > h3:first-child, .detail .panel > h3:first-child { display: flex; align-items: center; gap: 9px; }
.panel > h3:first-child::before { content: ""; flex: none; width: 7px; height: 16px; background: var(--ambar); transform: skewX(-16deg); }
.sub-h h2, .st-sec h2, h2 { font-family: var(--titular) !important; font-weight: 400 !important; letter-spacing: .02em !important; }
.sub-h h2, .st-sec h2 { font-size: 26px !important; }
.sub-h h2::before, .view > section > .sec-head h2::before { background: var(--ambar) !important; width: 9px !important; height: 22px !important; }
/* cabecera de página: banda azul marino con el filo ámbar, como la portada */
.jh { padding: 16px 18px !important; border-bottom: 4px solid var(--ambar) !important; color: #fff;
  background: radial-gradient(120% 160% at 90% 0, #1d4468 0%, #12263a 55%, #0c1a29 100%); }
.jh h1 { color: #fff !important; }
.tm-h { border-radius: 0 !important; }
.vst-t { font-family: var(--titular) !important; font-weight: 400 !important; letter-spacing: .01em !important; font-size: clamp(34px, 5vw, 54px) !important; }
.vst-t b { background: none !important; -webkit-background-clip: border-box !important; background-clip: border-box !important; color: var(--ambar) !important; }
.vst-k { color: var(--ambar) !important; }
.vst::after { height: 4px !important; background: var(--ambar) !important; }
.day { padding: 9px 14px !important; font: 400 17px/1.1 var(--titular) !important; letter-spacing: .03em !important; }
.day::before { content: ""; flex: none; width: 8px; height: 17px; background: var(--ambar); transform: skewX(-16deg); }
.day.otras { background: var(--navy-2) !important; }
.day em { background: var(--ambar) !important; color: #12263a !important; font: 700 11px var(--display) !important; }
/* la apuesta de la jornada, en un bloque azul marino con los dos escudos (9/12/2026) */
a.potd { position: relative; display: grid !important; grid-template-columns: auto minmax(0, 1fr) auto !important; gap: 4px 18px !important; align-items: center;
  padding: 18px 22px !important; background: radial-gradient(120% 180% at 100% 0, #1d4468 0%, #12263a 60%) !important; color: #fff !important;
  border: 0 !important; border-bottom: 4px solid var(--ambar) !important; text-decoration: none; overflow: hidden; transition: transform .18s, box-shadow .18s;
  box-shadow: 0 14px 30px -22px rgba(18,38,58,.6); }
a.potd:hover { transform: translateY(-2px); box-shadow: 0 18px 30px -20px rgba(18,38,58,.7); }
a.potd .pz-cr { display: flex; align-items: center; gap: 6px; grid-row: 1 / span 2; }
a.potd .pz-cr .cr { --s: 48px !important; width: 48px !important; height: 48px !important; filter: drop-shadow(0 3px 6px rgba(0,0,0,.4)); }
a.potd .pl { grid-column: 2; color: var(--ambar) !important; font: 700 11.5px var(--display) !important; letter-spacing: .16em !important; display: flex; align-items: center; gap: 8px; }
a.potd .pl::before { content: ""; width: 9px; height: 16px; background: var(--ambar); transform: skewX(-14deg); }
a.potd .pv { grid-column: 2; color: #c9d6e2; font-size: 13.5px !important; text-align: left !important; }
a.potd .pv b { display: block; color: #fff; font: 400 clamp(22px, 3vw, 30px)/1.1 var(--titular); text-transform: uppercase; letter-spacing: .01em; margin-bottom: 2px; }
a.potd .pw { color: #b3c1d0 !important; font-size: 13.5px !important; }
a.potd .pgo { grid-column: 3; grid-row: 1 / span 2; color: #12263a !important; background: var(--ambar); padding: 10px 14px; font: 700 12.5px var(--display) !important; letter-spacing: .08em !important; transform: skewX(-8deg); }
@media (max-width: 640px) {
  a.potd { grid-template-columns: auto minmax(0, 1fr) !important; padding: 16px !important; }
  a.potd .pz-cr { grid-row: 1; } a.potd .pz-cr .cr { --s: 34px !important; width: 34px !important; height: 34px !important; }
  a.potd .pl { grid-column: 2; } a.potd .pv { grid-column: 1 / -1; }
  a.potd .pgo { grid-column: 1 / -1; grid-row: auto; justify-self: start; margin-top: 6px; } }
.ox .o.on { box-shadow: inset 0 -3px 0 var(--ambar); }
.axc-h h3 { font: 400 22px/1.1 var(--titular) !important; text-transform: uppercase !important; letter-spacing: .02em !important; color: var(--navy) !important; }
.axc-n { background: var(--ambar) !important; color: #12263a !important; }
.pt-h::before { background: var(--ambar) !important; }
/* bloques con foto (10/12/2026, boceto «A sangre»): sin marco, con sombra y el filo ámbar; el texto a la izquierda
   sobre un degradado azul marino y el estadio a la derecha. Igual en el partido de la jornada y en las cabeceras de equipo. */
.ph-hero { border: 0 !important; border-radius: 0 !important; border-bottom: 4px solid var(--ambar) !important;
  box-shadow: 0 24px 50px -24px rgba(8,16,28,.75) !important; }
.ph-img.ft::after { background: linear-gradient(90deg, rgba(11,24,38,.92) 0%, rgba(11,24,38,.55) 42%, rgba(11,24,38,.12) 76%),
  linear-gradient(0deg, rgba(11,24,38,.9), transparent 48%) !important; }
.ph-ov { grid-template-columns: minmax(0, 1fr) !important; grid-template-rows: auto minmax(12px, 1fr) auto auto auto !important; justify-items: start;
  align-items: start; gap: 8px !important; padding: 22px 24px 34px !important; }
.ph-ov > .ph-lab { grid-row: 1; } .ph-ov > .ph-t:nth-child(2) { grid-row: 2; align-self: end; } .ph-ov > .ph-mid { grid-row: 3; }
.ph-ov > .ph-t:nth-child(4) { grid-row: 4; } .ph-ov > .ph-pr { grid-row: 5; margin-top: 8px; }
.ph-lab { display: flex !important; flex-direction: row !important; flex-wrap: wrap; justify-content: flex-start !important; align-items: center; gap: 4px 10px !important;
  color: var(--ambar); font: 700 12px var(--display) !important; letter-spacing: .14em !important; }
.ph-lab::before { content: ""; flex: none; width: 8px; height: 16px; background: var(--ambar); transform: skewX(-16deg); }
.ph-lab span { background: none !important; padding: 0 !important; }
/* 14/12/2026: la etiqueta caía sobre el videomarcador de la foto y no se leía: va sobre una franja oscura */
.ph-lab { background: rgba(10,22,34,.78); padding: 6px 12px 6px 10px !important; width: fit-content; max-width: 100%; box-sizing: border-box; }
.ph-lab span + span { color: #fff; } .ph-lab span + span::before { content: "· "; color: var(--ambar); }
.ph-t { display: flex !important; flex-direction: row !important; align-items: center; justify-items: start; gap: 14px !important; text-align: left !important; }
.ph-t b { font: 400 clamp(30px, 4.2vw, 46px)/1 var(--titular) !important; letter-spacing: .02em; }
.ph-t .cr { width: 64px !important; height: 64px !important; }
.ph-mid { justify-items: start !important; padding-left: 78px; }
.ph-mid .hdr, .ph-mid .hvs { display: none !important; }
.ph-mid:not(:has(.hsc))::before { content: "contra"; font: 400 18px/1 var(--titular); color: var(--ambar); text-transform: lowercase; }
.ph-mid .hsc { font: 400 40px/1 var(--titular) !important; background: none !important; padding: 0 !important; color: var(--ambar); }
.ph-mid .hsc i { color: #fff !important; }
.ph-pr { width: min(100%, 540px); background: none !important; padding: 6px 0 0 !important; }
.ph-bar { height: 6px !important; } .ph-bar .h { background: var(--ambar) !important; } .ph-bar .d { background: #9aa9b8 !important; } .ph-bar .a { background: var(--sky) !important; }
.ph-pl b { font: 400 28px/1 var(--titular) !important; }
.ph-pl small, .ph-pl .h small, .ph-pl .a small { color: #c9d6e2 !important; }
.ph-st { left: 24px !important; bottom: 10px !important; text-transform: none !important; letter-spacing: 0 !important; font: 400 12.5px var(--body, Roboto, sans-serif) !important; color: #b3c1d0; }
.tm-h { border-radius: 0 !important; border-bottom: 4px solid var(--ambar) !important; box-shadow: 0 24px 50px -24px rgba(8,16,28,.75); }
.tm-h.ft::after { background: linear-gradient(90deg, rgba(11,24,38,.92) 0%, rgba(11,24,38,.55) 42%, rgba(11,24,38,.12) 76%),
  linear-gradient(0deg, rgba(11,24,38,.7), transparent 50%) !important; }
.tm-h h2 { font-family: var(--titular) !important; font-weight: 400 !important; }
@media (max-width: 860px) {
  .ph-ov { padding: 18px 16px 34px !important; } .ph-t b { font-size: 30px !important; } .ph-t .cr { width: 48px !important; height: 48px !important; }
  .ph-mid { padding-left: 62px; }
  .ph-img.ft::after { background: linear-gradient(0deg, rgba(11,24,38,.94) 0%, rgba(11,24,38,.55) 55%, rgba(11,24,38,.45) 100%) !important; }
  .tm-h.ft::after { background: linear-gradient(180deg, rgba(11,24,38,.82) 0%, rgba(11,24,38,.6) 60%, rgba(11,24,38,.8) 100%) !important; }
}
/* móvil: la foto (la mitad de arriba) se funde en el azul marino justo en su borde de abajo; la línea de cifras, a la izquierda */
@media (max-width: 760px) {
  .tm-h.ft::after { background: linear-gradient(180deg, rgba(11,24,38,.82) 0%, rgba(11,24,38,.66) 30%, var(--navy) 50%) !important; }
  html body .tm-h .tm-hi > p:not(.tm-meta) { text-align: left !important; hyphens: manual !important; -webkit-hyphens: manual !important; }
}
/* repaso visual del 11/12/2026: los bloques de las fichas (partido, equipo, jugador, entrenador) con el formato de .panel:
   blancos, sin borde, con la sombra y la marca ámbar inclinada en el título (sin el cuadrado numerado) */
.axc { background: var(--surface) !important; border: 0 !important; border-radius: 0 !important;
  box-shadow: 0 1px 2px rgba(18,38,58,.08), 0 14px 30px -22px rgba(18,38,58,.45); }
.axc .axc { box-shadow: none; }
.ax-hero { background: var(--surface) !important; border-top: 0 !important; }
.axc-n { display: none !important; }
.axc-h { border-bottom: 0 !important; padding-bottom: 2px !important; }
.axc-h h3 { position: relative; padding-left: 22px; }
.axc-h h3::before { content: ""; position: absolute; left: 2px; top: 2px; width: 9px; height: 20px; background: var(--ambar); transform: skewX(-16deg); }
.axc .panel > h3:first-child, .detail .axc .panel > h3:first-child, .axc .surp > h3 { display: none !important; }
/* la marca no encoge ni se va al medio cuando el título ocupa dos líneas */
.panel > h3:first-child::before, .detail .panel > h3:first-child::before { align-self: flex-start; margin-top: 1px; }
.sub-h h2, .st-sec > h2 { line-height: 1.15 !important; }
.sub-h h2::before { align-self: flex-start; margin-top: 4px; }
.st-sec > h2 { display: flex; align-items: center; gap: 10px; }
.st-sec > h2::before { content: ""; flex: none; align-self: flex-start; margin-top: 4px; width: 9px; height: 22px; background: var(--ambar); transform: skewX(-16deg); }
/* viñetas de «30 segundos» y tarjetas de «Así fue cada jornada»: ámbar, sin el azul de antes */
.ax-bul li::before { width: 6px !important; height: 11px !important; border-radius: 0 !important; background: var(--ambar) !important; transform: skewX(-16deg); top: .45em !important; }
.j5k { border-color: transparent !important; border-top: 3px solid var(--ambar) !important; box-shadow: 0 1px 2px rgba(18,38,58,.08), 0 10px 22px -18px rgba(18,38,58,.45); }
.j5k-d i { color: var(--ambar) !important; }
/* tabla Equipos de Estadísticas: la celda del nombre sigue siendo celda (con flex se descuadraba la fila) */
.sortt td.pn { display: table-cell !important; }
.sortt td.pn .pn-in { display: inline-flex; align-items: center; gap: 7px; max-width: 100%; min-width: 0; vertical-align: middle; }
.st-sec .sortt td.pn .pn-in { gap: 10px; }
/* enlaces de paso («← Todos los partidos», «Todas las estadísticas →», «Leer la previa completa →», «Ver el acta completa →»…):
   azul marino con la flecha en ámbar, sin subrayado y con sombra al pasar el ratón; nada del azul de antes */
a.back, .ldr a.ldr-more, .go-tab, p.ar-mas > a, a.q-lnk { color: var(--navy) !important; text-decoration: none !important; }
details:not(.tx-fold):not(.axc):not(.ap-more):not(.j5-old):not(.nwm):not(.tx-muro-mas):not(.pl-dd) > summary { color: var(--navy) !important; text-decoration: none !important; }   /* «▶ Noticias de la semana»; los plegados con botón propio, no */
a.back, .ldr a.ldr-more, .go-tab, p.ar-mas > a, a.q-lnk { border-radius: 3px; transition: background-color .15s, box-shadow .15s; }
a.back:hover, a.back:focus-visible, .go-tab:hover, p.ar-mas > a:hover, p.ar-mas > a:focus-visible, a.q-lnk:hover, a.q-lnk:focus-visible {
  background: rgba(18,38,58,.08); box-shadow: 0 0 0 5px rgba(18,38,58,.08); }
.ldr a.ldr-more:hover, .ldr a.ldr-more:focus-visible { background: rgba(18,38,58,.07); }
i.fl { font-style: normal; }
a.back i.fl, .ldr-more i.fl, .go-tab i.fl, p.ar-mas > a i.fl, a.q-lnk i.fl, a.hl i.fl, .press i.fl { color: #e9a52a; font-weight: 700; }
a.potd .pgo i.fl, .apm-go i.fl { color: inherit; }
.press li a:hover { color: var(--navy) !important; background: rgba(18,38,58,.07); box-shadow: 0 0 0 3px rgba(18,38,58,.07); border-radius: 3px; }
.ar-mas a { font-weight: 700; }
"""

CSS = """
/* letra «Prensa» (13/12/2026) */
:root { --body: "Libre Franklin", Roboto, Arial, sans-serif; --lectura: "IBM Plex Sans", "Libre Franklin", Arial, sans-serif; }
body { font-family: var(--body); }
:is(.cf-t, .np-lead, .cronica > p:not(.verdict), .an-ul li, .an-p, .lead2, ul.reading p, .ax-bul li, .j5k p, .dd-t p) { font-family: var(--lectura) !important; font-size: 1.08em; line-height: 1.6; }
/* repaso de la letra (13/12/2026): todo lo que se lee de corrido, en Source Serif y a buen tamaño */
html body :is(.cf-t, .np-lead, .cronica p:not(.verdict):not(.note), .an-ul li, .an-p, .lead2, ul.reading p, .ax-bul li, .plan p:not(.note), ul.pl-k li, .cx-c p, .ts-c p, .rc-mi p, .rc-mi li, .tm-hi p.just, .dd-t p) { font-family: var(--lectura) !important; font-size: 16.5px !important; line-height: 1.62 !important; }
html body :is(.j5k p, .kr-t, .es-c p) { font-family: var(--lectura) !important; font-size: 15px !important; line-height: 1.55 !important; color: var(--fg); hyphens: auto; }
html body .cronica :is(li.v0, li.v2), html body .cronica :is(li.v0, li.v2) p { font-size: 15.5px !important; line-height: 1.55 !important; }
html body .an-h { font-size: 12.5px !important; }
html body .cronica p.an-p + p.an-p { margin-top: .7em; }
@media (max-width: 760px) { html body :is(.cf-t, .np-lead, .cronica p:not(.verdict):not(.note), .an-ul li, .an-p, .lead2, ul.reading p, .ax-bul li, .plan p:not(.note), ul.pl-k li, .cx-c p, .ts-c p, .rc-mi p, .rc-mi li, .tm-hi p.just, .dd-t p) { font-size: 16px !important; } }
/* historias: el texto, en la letra normal y no en la estrecha */
html body .fe-st-s p:not(.fe-st-n):not(.hs-tx), html body .fe-st-row { font-family: var(--body) !important; font-weight: 400 !important; font-size: 16px !important; line-height: 1.5 !important; }
html body .fe-st-n { font-size: 14px !important; }
html body .fe-st-s p.hs-tx { font-family: var(--lectura) !important; font-size: 16px !important; line-height: 1.52 !important; }   /* el texto de cada historia de la jornada, en la letra de leer (13/12/2026) */
html body :is(.cf-t, .np-lead, .cronica p, .an-ul li, .an-p, .lead2, ul.reading p, .ax-bul li, .j5k p, .dd-t p, .plan p, ul.pl-k li, .cx-c p, .ts-c p, .rc-mi p, .rc-mi li, .tm-hi p.just, .kr-t, .es-c p, p.hs-tx) { font-variant-numeric: lining-nums; }   /* Source Serif pone por defecto cifras bajas: «2-1» parecía de otra letra */
/* cifras de ancho fijo en tablas y marcadores (aprobado el 14/12/2026): las columnas quedan rectas */
html body :is(table td, table th, .tb td, .np-t b, .sc, .lc-sc, .fx-sc, .pts, .num) { font-variant-numeric: tabular-nums; }
html body :is(p, li, .just) { overflow-wrap: break-word; hyphens: auto; -webkit-hyphens: auto; }
html body :is(p, li, .just) :is(a.pl, a.en-a, a.tm, .nw, b, strong) { hyphens: manual; -webkit-hyphens: manual; }   /* nombres y cifras enteros */
/* listas de datos, escenarios, notas y textos pequeños: nada por debajo de 13 px */
html body ul.news { gap: 8px; } html body ul.news li { font-size: 14px !important; line-height: 1.5 !important; }
html body .lx-e small { font-size: 14px !important; line-height: 1.5 !important; color: var(--fg) !important; text-align: justify; hyphens: auto; -webkit-hyphens: auto; }
html body :is(p.note, p.tx-nota) { font-size: 13.5px !important; line-height: 1.5 !important; }
html body .rc-r > b { font-family: var(--body) !important; font-weight: 600 !important; font-size: 15px !important; }
html body .mk-row span { font-size: 13.5px !important; }
html body li.just > span, html body .stat span.l, html body .lx-n { font-size: 13px !important; line-height: 1.4 !important; }
html body :is(footer.sitef p, .lg-anx p) { font-size: 13px !important; line-height: 1.55 !important; }
/* titulares de noticias: son títulos, en la letra normal y alineados a la izquierda */
html body :is(.nw-b b, .nwm-b b) { font-family: var(--body) !important; font-weight: 700 !important; font-size: 16px !important; line-height: 1.3 !important; text-align: left !important; }
html body .nwm-b b { font-size: 15px !important; font-weight: 600 !important; }
/* los nombres que se citan en un texto se pulsan: en negrita, con subrayado ámbar, y se sombrean al pasar (13/12/2026) */
:is(.cf-t, .np-lead, .cronica > p:not(.verdict), .an-ul li, .an-p, .lead2, ul.reading p, .ax-bul li, .j5k p, .dd-t p, .plan > p, .plan .pl-k li, .rc-mx p, p.pl-res, .ee-ln) :is(a.pl, a.en-a), .vst-n a.vst-a { font-family: var(--body); font-size: .92em; font-weight: 700; color: var(--navy, #12263a);
  text-decoration: underline; text-decoration-color: var(--ambar, #f0b23e); text-decoration-thickness: 2px; text-underline-offset: 3px;
  border-radius: 3px; transition: background .15s; }
:is(.cf-t, .np-lead, .cronica > p:not(.verdict), .an-ul li, .an-p, .lead2, ul.reading p, .ax-bul li, .j5k p, .dd-t p, .plan > p, .plan .pl-k li, .rc-mx p, p.pl-res, .ee-ln) :is(a.pl, a.en-a):hover { background: #fdf0d3; text-decoration-color: var(--ambar, #f0b23e); }
.dd-t p :is(a.pl, a.en-a) { color: #fff; }
/* cifras de las cabeceras: número y texto en la misma letra y en la misma línea */
.vst-n b { font-family: var(--body) !important; font-weight: 700 !important; letter-spacing: -.02em !important; }
.vst-n span { font-family: var(--body); font-size: 13px; line-height: 1.3; }
.vst-n a.vst-a { color: #fff; font-size: 1em; }
/* nombres de los clubes (10/12/2026): el que usa LaLiga («FC Barcelona») en el ordenador y el corto («Barça») en el móvil */
.nm-ct { display: none; }
@media (max-width: 640px) { .nm-of { display: none; } .nm-ct { display: inline; } }
/* la clasificación a la que lleva la Portada no se queda debajo de la barra */
/* el texto ocupa todo el bloque que lo contiene: sin cortes a media pantalla (9/12/2026, «cambiamos de línea antes de tiempo») */
.note, .lede, .sec-head p, .np-lead, .lead2, .ax-fallar, footer { max-width: none !important; }
#clasificacion { scroll-margin-top: calc(max(var(--ab-h, 0px), 52px) + 14px); }
/* nada se subraya al pasar el ratón (10/12/2026): lo que se puede pulsar se sombrea */
a:hover, a:focus-visible, a:hover *, .go-tab:hover, svg a:hover text { text-decoration: none !important; }
a.pl, a.en-a, a.fh-n, a.eq-lk, .tm-meta a { border-radius: 3px; transition: background-color .15s, box-shadow .15s; }
a.pl:hover, a.pl:focus-visible, a.en-a:hover, a.en-a:focus-visible, a.eq-lk:hover, a.eq-lk:focus-visible, .tm-meta a:hover {
  color: inherit !important; background: rgba(18,38,58,.09); box-shadow: 0 0 0 3px rgba(18,38,58,.09); border-bottom-color: transparent !important; }
.fh a.en-a:hover, .fh a.en-a:focus-visible, .fh a.fh-n:hover, .fh a.fh-n:focus-visible, .tm-h a.en-a:hover, .tm-h a.en-a:focus-visible, .estado .es-t > h4 a.eq-lk:hover, .estado .es-t > h4 a.eq-lk:focus-visible {
  background: rgba(255,255,255,.2); box-shadow: 0 0 0 3px rgba(255,255,255,.2); color: #fff !important; }
.go-tab { border-radius: 3px; transition: background-color .15s, box-shadow .15s; } .go-tab:hover { background: rgba(18,38,58,.08); box-shadow: 0 0 0 5px rgba(18,38,58,.08); }
/* cortes de línea: el minuto del goleador con su nombre, el porcentaje con su marcador */
.nw { white-space: nowrap; }
/* «Así fue la jornada»: los dos escudos del marcador (local y visitante) y, aparte y más pequeño, el tercero que se nombra */
.j5k-x { display: inline-flex; align-items: center; margin-left: 4px; padding-left: 9px; border-left: 1px solid rgba(18,38,58,.18); opacity: .85; }
.j5k-x .cr { --s: 22px !important; width: 22px !important; height: 22px !important; }
/* zonas táctiles de al menos 40 px en el móvil (11/12/2026): crece la zona que se puede pulsar, no lo que se ve */
@media (max-width: 760px) {
  button.tu-x, .go-tab, .stand td.tn a, a.back, .lab-sh, .jnav button { position: relative; }
  button.tu-x::after, .go-tab::after, .stand td.tn a::after, a.back::after, .lab-sh::after, .jnav button::after, button.tx-pin::after {
    content: ""; position: absolute; inset: -6px; }
  button.tu-x::after { inset: -10px -9px; } .go-tab::after { inset: -13px -4px; } .stand td.tn a::after { inset: -12px -2px; }
  a.back::after { inset: -11px -8px; } .lab-sh::after { inset: -7px -3px; } .jnav button::after { inset: -6px -3px; }
  button.tx-pin::after { inset: -12px; border-radius: 50%; }
  /* a 44 px (x4, 18/12/2026): los nombres que se pulsan crecen hacia arriba y abajo sin moverse, y los botones de verdad miden 44 */
  :is(a.pl, a.en-a, a.tx-a, a.tx-cra, a.lu-a, a.jp-tl, a.fh-n, .tn > a, a.vst-a, a.h2x-cr, .ld-o a) { position: relative; }
  :is(a.pl, a.en-a, a.tx-a, a.tx-cra, a.lu-a, a.jp-tl, a.fh-n, .tn > a, a.vst-a, a.h2x-cr, .ld-o a)::after { content: ""; position: absolute; inset: -12px -3px; }
  .detail > a.back:not(.lab-b1) { display: inline-flex; align-items: center; min-height: 44px; box-sizing: border-box; }   /* el «Volver» del pie, como el de arriba (20/12/2026) */
  a.lu-a::after, a.tx-cra::after { inset: -8px; }
  .jnav button, .jnav select, .jnow, select.tu-s, select.st-col, select.st-team, .tx-cp-sel select, .tx-cp-sel, button.st-more, .tx-play,
  .fe-pk-b input, .fe-chips button, .lgx-l, a.lab-b1, button.lab-sh { min-height: 44px; }
  .jnav button { min-width: 44px; } .jnav button::after { display: none; }
  .appbar .lg-switch a, .appbar .lg-switch span { min-height: 44px; padding-block: 0 !important; }
  a.ldr-more, .st-nav a, a.apm-go, .j5-old > summary, .ap-more > summary, .tx-fold > summary {
    min-height: 44px; display: flex; align-items: center; box-sizing: border-box; }
  a.rc-t, .rc-mi > summary, summary.axc-h { min-height: 44px; box-sizing: border-box; }
  button.tu-x { min-width: 44px; min-height: 44px; } button.tu-x::after { display: none; }
}

:root { --titular: "Anton", "Roboto Condensed", "Arial Narrow", sans-serif; }
/* el nombre en la barra (17/12/2026): «AL SEGUNDO PALO» en Bebas Neue, «Palo» en ámbar y la jugada a tiza delante */
.brand { font: 400 25px/1 "Bebas Neue", "Anton", "Roboto Condensed", sans-serif !important; text-transform: uppercase !important; letter-spacing: .02em !important; color: #fff !important; }
.brand span { color: #f0b23e !important; margin-left: 6px; } .brand-i { color: #e9eef3 !important; width: 29px !important; height: 26px !important; margin-right: 10px !important; }
/* contraste: lo que el medidor encontró justo sobre claro (enlaces, etiquetas ámbar, cifras blancas sobre barras pálidas) */
:root { --accent: #235a9f; }
.chip.warn, .tag.sig, .dl-r.r-medio { color: #8a5a00 !important; } .dl-r.r-bajo { color: #1f6b40 !important; } .dl-r.r-alto { color: #a93226 !important; }
.lx-cb i.d, .en-bar i.fE, .lf-bar span.d, .lf-bar span.a { color: #12263a !important; }
/* titulares grandes en letra estrecha */
.jh h1, .tm-h h2, .fh-n b, h1 { font-family: var(--titular) !important; font-weight: 400 !important; letter-spacing: .01em; text-transform: uppercase; }
h1 b, h1 strong, .tm-h h2 b { font-weight: 400 !important; }   /* Anton solo tiene un grosor: con negrita el navegador la engordaba y se empastaba (23/12/2026) */
.jh h1 { font-size: clamp(34px, 5.4vw, 60px) !important; line-height: .95; }
.jh2 h1 { font-size: clamp(28px, 4.2vw, 46px) !important; }
.tm-h h2 { font-size: clamp(30px, 4.6vw, 48px) !important; line-height: 1; }
/* superficies: un borde fino, sin sombras claras */
img { color-scheme: normal; }
/* textos con degradado y textos en el color de la liga o del equipo: que se lean sobre oscuro */
/* tarjetas: sombra suave y un pequeño salto al pasar por encima de lo que se pulsa */
.box, .panel, .qi, .tb { box-shadow: 0 1px 2px rgba(18,38,58,.08), 0 14px 30px -22px rgba(18,38,58,.45); }
.tm-c, .ld, a.en-p, a.ur, a.rc-t, .tb { transition: transform .16s ease, box-shadow .16s ease; }
a.tm-c:hover, .tm-c:hover, .ld:hover, a.ur:hover, .tb:hover { transform: translateY(-3px); box-shadow: 0 10px 24px -12px rgba(18,38,58,.55); }
:focus-visible { outline: 3px solid #2f6fbf; outline-offset: 2px; }
/* redacción justificada (9/12/2026): lo marca el script en los párrafos y viñetas de texto largo alineados a la izquierda */
.just { text-align: justify; hyphens: auto; -webkit-hyphens: auto; }   /* sin text-wrap: pretty: en tarjetas estrechas abría huecos entre palabras (23/12/2026) */
.just a.pl, .just a.en-a, .just .nw { hyphens: manual; -webkit-hyphens: manual; }   /* los nombres no se parten («Rap-hinha») */
/* bloques que entran al bajar */
@media (prefers-reduced-motion: no-preference) {
  .rv { opacity: 0; transform: translateY(18px); transition: opacity .55s ease, transform .55s ease; }
  .rv.in { opacity: 1; transform: none; }
}
/* barra que se comprime al bajar (9/12/2026): en el ordenador se va la fila de arriba y queda la de pestañas con la marca
   en pequeño; en el móvil la fila de arriba se va con la página y las pestañas se quedan pegadas. En la Portada no hay
   barra arriba: aparece al pasar la entrada, con la marca a la izquierda y las secciones a la derecha. */
.appbar { transition: transform .32s cubic-bezier(.2,.7,.2,1), box-shadow .2s; }
html.ab-min .appbar { transform: translateY(calc(-1 * var(--abt-h, 54px))); box-shadow: 0 10px 22px -16px rgba(8,18,30,.7); }
.ab-mini { display: none !important; align-items: center; flex: none; margin-right: 18px; padding-right: 18px; border-right: 1px solid rgba(255,255,255,.14);
  text-decoration: none; }
.brand.ab-mini { font-size: 21px !important; } .ab-mini .brand-i { width: 23px !important; height: 21px !important; margin-right: 8px !important; }
html.ab-min .ab-mini { display: flex !important; animation: ab-mini .25s ease; }
@keyframes ab-mini { from { opacity: 0; transform: translateX(-6px); } to { opacity: 1; transform: none; } }
.appbar .lg-switch a, .appbar .lg-switch span { position: relative; font: 700 12.5px var(--display) !important; letter-spacing: .14em !important; color: #b3c1d0 !important;
  border-bottom: 0 !important; padding: 0 15px !important; transition: color .15s, background-color .15s; }
.appbar .lg-switch a::after, .appbar .lg-switch .lg-on::after { content: ""; position: absolute; left: 15px; right: 15px; bottom: 11px; height: 3px; background: #f0b23e;
  transform: skewX(-24deg) scaleX(0); transform-origin: left; transition: transform .22s ease; }
.appbar .lg-switch a:hover { color: #fff !important; background: rgba(255,255,255,.06); }
.appbar .lg-switch a:hover::after, .appbar .lg-switch .lg-on::after { transform: skewX(-24deg) scaleX(1); }
.appbar .lg-switch .lg-on { color: #fff !important; }
@media (min-width: 761px) and (max-width: 900px) { .appbar .lg-switch a, .appbar .lg-switch span { padding: 0 9px !important; letter-spacing: .08em !important; } .appbar .lg-switch a::after, .appbar .lg-switch .lg-on::after { left: 9px; right: 9px; } }   /* en tableta «Quiniela» se cortaba (25/12/2026) */
html.lb-pt .appbar { position: fixed; left: 0; right: 0; top: 0; z-index: 30; transform: translateY(-105%); }
html.lb-pt.lb-on .appbar { transform: none; box-shadow: 0 10px 22px -16px rgba(8,18,30,.7); }
.brand-pt { cursor: pointer; }
@media (max-width: 760px) {
  .appbar { position: sticky; top: calc(env(safe-area-inset-top, 0px) - var(--abt-h, 0px)); } .ab-sub { position: static; }
  html.ab-min .appbar { transform: none; box-shadow: 0 8px 18px -14px rgba(8,18,30,.8); }
  .ab-mini { margin-right: 4px; padding-right: 10px; } .brand.ab-mini { font-size: 0 !important; } .ab-mini span { display: none; }
  .appbar .lg-switch a, .appbar .lg-switch span { padding: 10px 8px !important; letter-spacing: .07em !important; font-size: 11.5px !important; white-space: nowrap; }
  .appbar .lg-switch a::after, .appbar .lg-switch .lg-on::after { left: 8px; right: 8px; bottom: 4px; }
  html.lb-pt .ab-top .ab-in { flex-wrap: nowrap !important; align-items: center; min-height: 50px !important; }
  html.lb-pt .appbar .lg-switch { flex-basis: auto !important; margin: 0 -16px 0 auto !important; padding-right: 16px; }
  html.lb-pt .appbar .lg-switch:has(+ .sb-b) { flex: 0 1 auto !important; min-width: 0; margin-right: 0 !important; padding-right: 0; }   /* con la lupa al lado, las ligas se desplazan sin taparla */
  html.lb-pt .appbar .lg-switch.lg-mas:has(+ .sb-b) { -webkit-mask-image: linear-gradient(90deg, #000 84%, transparent); mask-image: linear-gradient(90deg, #000 84%, transparent); }   /* el degradado solo cuando de verdad hay más a la derecha (JS_BARRA) */
  html.lb-pt .appbar .lg-switch + .sb-b { margin-left: 2px; min-width: 44px; min-height: 44px; justify-content: center; border: 0; }
  html.lb-pt .appbar .lg-switch a, html.lb-pt .appbar .lg-switch span { padding: 0 10px !important; font-size: 11.5px !important; min-height: 50px; }
  html.lb-pt .appbar .lg-switch a::after { bottom: 10px; left: 10px; right: 10px; }
  @media (max-width: 420px) {   /* a 390 px caben las cuatro ligas: letra un punto menor y menos aire entre ellas (20/12/2026) */
    html.lb-pt .appbar .lg-switch a, html.lb-pt .appbar .lg-switch span { padding: 0 6px !important; font-size: 10.5px !important; letter-spacing: .04em !important; }
    html.lb-pt .appbar .lg-switch a::after { left: 6px; right: 6px; }
  }
  html.lb-pt .appbar .lg-switch .lg-on { display: none !important; }
  .brand-pt { font-size: 16px !important; min-height: 0 !important; margin-right: 6px !important; } .brand-pt .brand-i { display: none; }
  /* cabecera más corta en el móvil (x4, 18/12/2026): la lupa sube a la fila de la marca y la franja de abajo solo
     aparece, fija, al bajar (con la marca pequeña); antes era una fila azul vacía de 50 px */
  html:not(.lb-pt) .ab-sub { position: fixed !important; left: 0; right: 0; top: env(safe-area-inset-top, 0px); z-index: 31;
    background: transparent; border-top: 0; pointer-events: none; transition: background-color .2s, box-shadow .2s; }
  html:not(.lb-pt) .ab-sub .ab-in { min-height: 44px; justify-content: flex-end; }
  html:not(.lb-pt) .ab-sub .sb-b, html:not(.lb-pt) .ab-sub a { pointer-events: auto; }
  html:not(.lb-pt) .ab-sub .sb-b { min-width: 44px; min-height: 44px; margin: 0; justify-content: center; border: 0; }
  html.ab-min:not(.lb-pt) .ab-sub { background: #1b3550; box-shadow: 0 8px 18px -14px rgba(8,18,30,.8); pointer-events: auto; }
  html.ab-min:not(.lb-pt) .ab-sub .ab-in { justify-content: space-between; }
  html.ab-min:not(.lb-pt) .sb-p { position: fixed; top: calc(env(safe-area-inset-top, 0px) + 44px); z-index: 31; }
  .ab-top .brand { margin-right: 52px; }
  /* la cabecera de cada pestaña: las tres cifras en una fila */
  .vst-in { padding-block: 14px 14px !important; row-gap: 6px !important; }
  .vst-w .vst-n, .vst-n { display: grid !important; grid-template-columns: repeat(3, minmax(0, 1fr)); width: 100%; margin-top: 6px !important; row-gap: 0 !important; }
  .vst-n > div { display: grid !important; align-content: start; gap: 3px !important; padding: 0 8px !important; border-left: 1px solid rgba(240,178,62,.25) !important; }
  .vst-n > div:first-child { padding-left: 0 !important; border-left: 0 !important; }
  .vst-n b { font-size: 21px !important; } .vst-n span { font-size: 11.5px !important; line-height: 1.25 !important; max-width: none !important; }
  .tu { margin-bottom: 10px; } }
@media (prefers-reduced-motion: reduce) { .appbar, .ab-mini { transition: none; animation: none; } }
"""

JS = """<script>(() => {   // LabScroll (22/12/2026): un solo oyente de desplazamiento de la ventana y un solo cuadro por paso
  // Cada bloque se apunta con (window.__labSc = window.__labSc || []).push({lee, pinta}), antes o después de este script.
  // En cada cuadro se hacen primero TODAS las lecturas (lee(s), con s = {y, dy, vh, alto, movil}) y después TODAS las
  // escrituras (pinta(dato, s)): así el navegador recalcula la página una vez y no una por bloque.
  if (window.LabScroll) return;
  const H = [], mq = matchMedia("(max-width: 760px)");
  let raf = 0, y0 = scrollY, vh = 0, alto = 0, viejo = true;
  const cuadro = () => {
    raf = 0;
    if (viejo) { vh = innerHeight; alto = document.documentElement.scrollHeight; viejo = false; }
    const y = scrollY, s = { y, dy: y - y0, vh, alto, movil: mq.matches }; y0 = y;
    const d = H.map(h => { try { return h.lee ? h.lee(s) : undefined; } catch (e) { console.error(e); return null; } });
    H.forEach((h, i) => { try { if (h.pinta) h.pinta(d[i], s); } catch (e) { console.error(e); } });
  };
  const pide = () => { if (!raf) raf = requestAnimationFrame(cuadro); };
  const caduca = () => { viejo = true; };
  addEventListener("scroll", pide, { passive: true });
  addEventListener("resize", caduca);
  if ("ResizeObserver" in window) new ResizeObserver(caduca).observe(document.body || document.documentElement);
  else addEventListener("scroll", caduca, { passive: true });
  const add = h => { H.push(h); };
  (window.__labSc || []).forEach(add);
  window.__labSc = { push: add };
  window.LabScroll = { add, pide };
})();</script><script>(() => {
  if (!document.documentElement.lang) document.documentElement.lang = 'es';
  // lo que casa con «sel» en las ramas a la vista: se baja desde <body> saltando lo oculto ([hidden]), para no recorrer
  // las fichas cerradas (en Primera son más de 300.000 elementos y cada repaso costaba medio segundo en un móvil)
  window.__vivo = sel => { const r = [];
    const baja = (el, d) => { for (const k of el.children) { if (k.hidden || /^(SCRIPT|STYLE|TEMPLATE|LINK|META)$/.test(k.tagName)) continue;
      if (k.matches(sel)) r.push(k);
      if (d < 4 && [...k.children].some(x => x.hidden)) baja(k, d + 1); else k.querySelectorAll(sel).forEach(x => r.push(x)); } };
    baja(document.body, 0); return r; };
  // redacción justificada: párrafos y viñetas con texto largo que van alineados a la izquierda (lo centrado no se toca)
  // primero se mide todo y después se cambia: de uno en uno, cada cambio obligaba a recolocar la página entera (23/12/2026)
  const just = () => {
    const c = window.__vivo('p, li, blockquote, dd').filter(el => !el.classList.contains('just') &&
      !el.closest('nav, button, table, .tabs, .appbar, svg, .nojust') &&   // .nojust: rótulos de una línea (Entrenador · Estadio)
      (el.textContent || '').trim().length >= 40);
    c.filter(el => { if (el.clientWidth < 170) return false;   // en columnas muy estrechas (o aún ocultas) justificar abre huecos; con guiones, desde 170 px va bien
      const a = getComputedStyle(el).textAlign; return a === 'start' || a === 'left'; }).forEach(el => el.classList.add('just'));
  };
  const pasa = () => just(), luego = ms => { clearTimeout(window.__jt); window.__jt = setTimeout(pasa, ms); };
  addEventListener('load', pasa); addEventListener('hashchange', () => setTimeout(pasa, 400));
  // también al cambiar de pestaña dentro de una ficha o de apartado: lo que estaba oculto (hidden) no se había medido
  addEventListener('click', () => luego(120)); addEventListener('resize', () => luego(300));
  new MutationObserver(() => luego(250)).observe(document.body || document.documentElement,
    { childList: true, subtree: true, attributes: true, attributeFilter: ['hidden', 'open'] });
})();</script><script>(() => {
  if (!('IntersectionObserver' in window) || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  const io = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target); } }),
                                      { rootMargin: '0px 0px -8% 0px' });
  const SEL = '.panel, .box, .cap, .qi, .po-sec, .card, section.j5b, .ax-hero, .kp-row';
  const marca = root => root.querySelectorAll(SEL).forEach(el => {   // todo el documento: lo oculto queda marcado y entra al aparecer
    if (el.classList.contains('rv') || el.closest('.rv')) return;
    const r = el.getBoundingClientRect();
    if (r.top < innerHeight && r.bottom > 0) return;          // lo que ya se ve no se anima
    el.classList.add('rv'); io.observe(el);
  });
  const go = () => requestAnimationFrame(() => marca(document));
  addEventListener('load', go); addEventListener('hashchange', () => setTimeout(go, 60));
  (window.__secIni = window.__secIni || []).push(marca);   // fichas que se montan al abrirlas (aún ocultas: entran al aparecer)
})();</script>"""

JS_BARRA = """<script>(() => {      // barra que se comprime al bajar y barra de la Portada (ver CSS)
  const root = document.documentElement, bar = document.querySelector(".appbar"); if (!bar) return;
  const top = bar.querySelector(".ab-top"), sub = bar.querySelector(".ab-sub");
  const mq = matchMedia("(max-width: 760px)"), quieto = matchMedia("(prefers-reduced-motion: reduce)");
  const portada = !!document.querySelector(".pf-dn");
  const arriba = ev => { ev.preventDefault(); root.classList.remove("ab-min"); scrollTo({top: 0, behavior: quieto.matches ? "auto" : "smooth"}); };
  let hT = null, hV = null;
  const setH = () => {
    const tH = top ? top.offsetHeight : 0; let v;
    if (tH !== hT) { hT = tH; root.style.setProperty("--abt-h", tH + "px"); }
    if (portada) v = root.classList.contains("lb-on") ? bar.offsetHeight : 0;
    else if (mq.matches) v = root.classList.contains("ab-min") && sub ? sub.offsetHeight : 0;   // en el móvil la franja va fija y solo al bajar
    else v = root.classList.contains("ab-min") ? bar.offsetHeight - tH : bar.offsetHeight;
    if (v !== hV) { hV = v; root.style.setProperty("--ab-h", v + "px"); }
  };
  window.LabAbH = setH;
  // las medidas solo cambian si cambia el tamaño de la barra (o su clase, abajo): no se mide en cada paso
  if ("ResizeObserver" in window) { const ro = new ResizeObserver(setH); [bar, top, sub].forEach(el => el && ro.observe(el)); }
  const sc = (window.__labSc = window.__labSc || []);
  if (portada) {
    root.classList.add("lb-pt");
    const b = bar.querySelector(".brand-pt"); if (b) b.addEventListener("click", arriba);
    const hero = document.querySelector(".pf-dn").parentElement;
    const lee = () => hero.getBoundingClientRect().bottom < 90;
    const pinta = on => { if (on === root.classList.contains("lb-on")) return; root.classList.toggle("lb-on", on); setH(); };
    const mira = () => { pinta(lee()); setH(); };
    sc.push({ lee, pinta }); addEventListener("resize", mira); mira();
    const ls = bar.querySelector(".lg-switch");      // si las ligas no caben, un degradado al borde derecho avisa de que hay más
    if (ls) {
      const mas = () => ls.classList.toggle("lg-mas", ls.scrollWidth > ls.clientWidth + 1 && ls.scrollLeft + ls.clientWidth < ls.scrollWidth - 2);
      ls.addEventListener("scroll", mas, {passive: true}); addEventListener("resize", mas); addEventListener("load", mas); mas();
    }
    return;
  }
  const marca = top && top.querySelector(".brand");
  if (sub && marca) {
    const m = document.createElement("a"); m.className = "brand ab-mini"; m.href = "#"; m.setAttribute("aria-label", "Subir al principio");
    m.innerHTML = marca.innerHTML; m.addEventListener("click", arriba);
    sub.querySelector(".ab-in").prepend(m);
  }
  // LabIr (23/12/2026): ir a un apartado con la barra ya en su altura final. Antes la barra se encogía a mitad de camino y
  // el apartado caía tapado o dejando ver el anterior. LabIr(el, {resta, margen, senal}): resta() son las filas fijas de
  // debajo de la barra. Mientras viaja, la barra no cambia; al llegar se corrige si algo se movió y el bloque se señala.
  let viaje = null, fij = null;
  const lienzo = el => {   // altura en la página sin las animaciones de entrada (translateY), que si no descuadran el destino
    let t = 0;
    for (let n = el; n && n.nodeType === 1; n = n.parentElement) {
      const cs = getComputedStyle(n);
      if (cs.transform && cs.transform !== "none") t += new DOMMatrixReadOnly(cs.transform).m42;
      if (cs.translate && cs.translate !== "none") t += parseFloat(cs.translate.split(" ")[1]) || 0;
    }
    return el.getBoundingClientRect().top + scrollY - t;
  };
  const abNow = () => parseFloat(root.style.getPropertyValue("--ab-h")) || 0;
  const pon = min => { if (root.classList.contains("ab-min") !== min) root.classList.toggle("ab-min", min); setH(); };
  const senala = el => {   // raya ámbar arriba un momento, sumada a la sombra que ya tuviera
    const b = getComputedStyle(el).boxShadow, m = b && b !== "none" ? ", " + b : "";
    const si = "inset 0 3px 0 0 #f0b23e" + m, no = "inset 0 0px 0 0 rgba(240,178,62,0)" + m;
    if (el._senal) el._senal.cancel();
    el._senal = el.animate(quieto.matches ? [{boxShadow: si}, {boxShadow: si}]
      : [{boxShadow: si}, {boxShadow: si, offset: .4}, {boxShadow: no}], {duration: 1200, easing: "ease-out"});
  };
  const suelta = llegado => {
    const v = viaje; if (!v) return;
    clearTimeout(v.t);
    if (!llegado) { viaje = null; fij = null; return; }
    let y = v.calc();
    if (Math.abs(y - scrollY) > 6) scrollTo({top: y, behavior: "instant"});
    if (fij) fij.y = scrollY;
    if (v.senal) senala(v.el);
    requestAnimationFrame(() => requestAnimationFrame(() => { if (viaje === v) { viaje = null; if (window.LabScroll) window.LabScroll.pide(); } }));
    v.llegando = true;
  };
  const quizas = () => {   // ¿se ha parado ya? (un «scrollend» puede ser el del viaje anterior, cortado por este)
    const v = viaje; if (!v || v.llegando) return;
    const y = scrollY; clearTimeout(v.t);
    v.t = setTimeout(() => { if (viaje !== v) return; if (Math.abs(scrollY - y) > 1 && performance.now() - v.t0 < 4000) quizas(); else suelta(true); }, 90);
  };
  window.LabIr = (el, o = {}) => {
    if (!el) return;
    if (viaje) { clearTimeout(viaje.t); viaje = null; }
    const resta = o.resta || (() => 0), margen = o.margen === undefined ? 10 : o.margen;
    const calc = () => Math.round(Math.max(0, Math.min(document.documentElement.scrollHeight - innerHeight, lienzo(el) - abNow() - resta() - margen)));
    const umbral = () => mq.matches ? (hT === null ? 0 : hT) : 90;
    pon(true); let y = calc();
    if (y <= umbral()) { pon(false); y = calc(); }
    const v = viaje = {el, calc, t0: performance.now(), senal: o.senal !== false};
    fij = {el, y: null};
    y = calc();
    scrollTo({top: y, behavior: quieto.matches ? "instant" : "smooth"});
    v.t = setTimeout(quizas, Math.abs(y - scrollY) < 2 || quieto.matches ? 80 : 1400);
  };
  window.LabIr.viajando = () => !!viaje;
  window.LabIr.fijo = () => {   // el bloque pulsado, mientras se viaja y hasta que la persona se mueve de donde llegó
    if (fij && !viaje && (fij.y === null || Math.abs(scrollY - fij.y) > 24)) fij = null;
    return fij && fij.el;
  };
  addEventListener("scrollend", quizas, {passive: true});
  ["wheel", "touchstart", "keydown", "mousedown"].forEach(k => addEventListener(k, () => suelta(false), {passive: true, capture: true}));
  addEventListener("hashchange", () => { suelta(false); fij = null; });
  let acc = 0;
  sc.push({ pinta: (_, s) => {
    if (viaje) { acc = 0; return; }
    const y = s.y, d = s.dy, antes = root.classList.contains("ab-min"); let min = antes;
    if (mq.matches) min = y > (hT === null ? 0 : hT);
    else if (y < 90) { min = false; acc = 0; }
    else if (d > 0) { acc = Math.max(0, acc) + d; if (acc > 40) min = true; }
    else if (d < 0) { acc = Math.min(0, acc) + d; if (acc < -60) min = false; }
    if (min !== antes) { root.classList.toggle("ab-min", min); setH(); }
  } });
  addEventListener("resize", setH); setH();
})();</script>"""

# Movimiento en toda la web (9/12/2026, «en todo lo que podamos poner animaciones, pongámoslas»). Solo con
# prefers-reduced-motion: no-preference. Las animaciones van con `backwards`, nunca con `both`, para que al acabar
# manden otra vez los estilos normales (el salto al pasar el ratón, por ejemplo).
CSS_MOV = """
@media (prefers-reduced-motion: no-preference) {
  /* la marca va quieta: la flecha a tiza no se mueve (19/12/2026, pedido del usuario: «yo la haría estática») */
  /* listas, rejillas y tablas: los elementos entran uno detrás de otro */
  .mv-s:not(.mv-on) > .mv-i { opacity: 0; }
  .mv-on > .mv-i { animation: mv-up .5s cubic-bezier(.2,.7,.2,1) backwards; animation-delay: calc(var(--i, 0) * 45ms); }
  tbody.mv-on > .mv-i { animation-name: mv-izq-s; animation-duration: .42s; animation-delay: calc(var(--i, 0) * 30ms); }
  @keyframes mv-up { from { opacity: 0; transform: translateY(16px); } }
  @keyframes mv-izq-s { from { opacity: 0; transform: translateX(-12px); } }
  /* rachas: las casillas salen en orden (la del último partido va resaltada, sin latido: no le gustó, 10/12/2026) */
  .fm > i:nth-child(2) { --k: 1; } .fm > i:nth-child(3) { --k: 2; } .fm > i:nth-child(4) { --k: 3; } .fm > i:nth-child(5) { --k: 4; }
  .mv-on > .mv-i .fm > i, .fh .fm > i { animation: mv-pop .34s cubic-bezier(.3,1.5,.5,1) backwards;
    animation-delay: calc(var(--i, 0) * 45ms + 220ms + var(--k, 0) * 55ms); }
  @keyframes mv-pop { from { opacity: 0; transform: scale(.3); } }
  /* los cuadritos con letra llevan opacity !important: animar ahí la opacidad no se veía y dejaba la animación en el hilo principal */
  .mv-on > .mv-i .fm > i[data-l], .fh .fm > i[data-l] { animation-name: mv-pop-r; }
  @keyframes mv-pop-r { from { transform: scale(.3); } }
  /* ficha del partido: los escudos entran por los lados, la hora o el marcador crece y la barra de probabilidades se llena */
  .fh-t.h > .cr { animation: mv-izq .6s cubic-bezier(.2,.7,.2,1) backwards .05s; }
  .fh-t.a > .cr { animation: mv-der .6s cubic-bezier(.2,.7,.2,1) backwards .05s; }
  .fh-c > .mvs, .fh-c > .hsc, .fh-c > span:first-child { animation: mv-zoom .55s cubic-bezier(.3,1.4,.5,1) backwards .15s; }
  .b3-bar { animation: mv-clip 1s cubic-bezier(.3,.8,.3,1) backwards .3s; }
  .b3-l b { animation: mv-up .45s ease backwards .35s; }
  @keyframes mv-izq { from { opacity: 0; transform: translateX(-46px) rotate(-8deg); } }
  @keyframes mv-der { from { opacity: 0; transform: translateX(46px) rotate(8deg); } }
  @keyframes mv-zoom { from { opacity: 0; transform: scale(.6); } }
  @keyframes mv-clip { from { clip-path: inset(0 100% 0 0); } }
  /* partido de la jornada: la foto se acerca despacio y los escudos entran por los lados */
  .ph-img.ft::before { animation: mv-ken 7s cubic-bezier(.2,.6,.3,1) backwards; }
  .ph-ov > .ph-t:nth-child(2) .cr { animation: mv-izq .7s cubic-bezier(.2,.7,.2,1) backwards .1s; }
  .ph-ov > .ph-t:last-child .cr { animation: mv-der .7s cubic-bezier(.2,.7,.2,1) backwards .1s; }
  .ph-mid { animation: mv-zoom .55s cubic-bezier(.3,1.4,.5,1) backwards .3s; }
  @keyframes mv-ken { from { transform: scale(1.12); } }
  /* cabecera de cada apartado: título y cifras */
  .vst-t { animation: mv-up .5s cubic-bezier(.2,.7,.2,1) backwards; }
  .vst-n > div { animation: mv-up .5s cubic-bezier(.2,.7,.2,1) backwards; }
  .vst-n > div:nth-child(2) { animation-delay: .08s; } .vst-n > div:nth-child(3) { animation-delay: .16s; } .vst-n > div:nth-child(4) { animation-delay: .24s; }
  /* fichas de jugador y de equipo: la cabecera entra al abrirlas */
  .jp-h, .tm-h { animation: mv-up .55s cubic-bezier(.2,.7,.2,1) backwards; }
  /* indicador que se desliza hasta la pestaña elegida */
  .mv-sl > .mv-bar { position: absolute; left: 0; bottom: 0; height: 3px; width: 0; background: var(--mv-c, #f0b23e); pointer-events: none; z-index: 1;
    transition: transform .38s cubic-bezier(.3,.8,.3,1), width .38s cubic-bezier(.3,.8,.3,1), background-color .2s; }
  .mv-sl.mv-ok > :not(.mv-bar) { border-bottom-color: transparent !important; }
  /* cuenta atrás en paletas (opción A de la 2, solo la cuenta atrás, 10/12/2026): cada cifra es una paleta y gira al cambiar */
  i.mv-pl { position: relative; display: inline-block; min-width: .64em; margin: 0 1px; padding: 0 .05em; font-style: normal; text-align: center;
    background: rgba(0,0,0,.26); border-radius: 3px; box-shadow: inset 0 -2px 0 rgba(255,255,255,.06); }
  i.mv-pl::after { content: ""; position: absolute; left: 0; right: 0; top: 50%; height: 1px; background: rgba(0,0,0,.5); pointer-events: none; }
  i.mv-pl.f { animation: mv-flap .3s ease-in; }
  @keyframes mv-flap { 50% { transform: rotateX(85deg); filter: brightness(.55); } }
  /* clasificación (opción B de la 1): la flecha de quien se ha movido aparece y late tres veces */
  .mv-on > .mv-i .mvp:not(.eq) { animation: mv-lat 4.1s cubic-bezier(.3,1.6,.5,1) calc(var(--i, 0) * 35ms + 350ms) backwards; }
  @keyframes mv-lat {   /* una sola animación (con dos a la vez el navegador no la llevaba al hilo de composición): aparece y late 3 veces */
    0% { opacity: 0; transform: scale(.3); } 11% { opacity: 1; transform: scale(1); animation-timing-function: ease-in-out; }
    27% { transform: scale(1.18); animation-timing-function: ease-in-out; } 41% { transform: scale(1); animation-timing-function: ease-in-out; }
    56% { transform: scale(1.18); animation-timing-function: ease-in-out; } 71% { transform: scale(1); animation-timing-function: ease-in-out; }
    85% { transform: scale(1.18); animation-timing-function: ease-in-out; } 100% { opacity: 1; transform: scale(1); } }
  /* gráficos de líneas (opción B de la 3): todas las líneas se dibujan de un trazo y los escudos y cifras salen al final */
  .lchart.mv-s .ln { stroke-dasharray: 1; }
  .lchart.mv-s:not(.mv-on) .ln { stroke-dashoffset: 1; }
  .lchart.mv-s:not(.mv-on) .lc-cr, .lchart.mv-s:not(.mv-on) svg circle, .lchart.mv-s:not(.mv-on) svg line, .lchart.mv-s:not(.mv-on) .el,
  .lchart.mv-s:not(.mv-on) svg rect:not(.hv) { opacity: 0; }
  .lchart.mv-on .ln { animation: mv-trazo 1.1s cubic-bezier(.45,.05,.3,1) backwards .1s; }
  .lchart.mv-on .lc-cr, .lchart.mv-on svg circle, .lchart.mv-on svg line, .lchart.mv-on .el, .lchart.mv-on svg rect:not(.hv) { animation: mv-aparece .4s ease backwards 1.15s; }
  @keyframes mv-trazo { from { stroke-dashoffset: 1; } }
  @keyframes mv-aparece { from { opacity: 0; } }
  /* del partido a la ficha (opción A de la 5): los escudos vuelan desde la fila hasta la cabecera */
  .mv-vuelo { position: fixed; left: 0; top: 0; z-index: 60; pointer-events: none; transform-origin: 0 0; margin: 0 !important; }
  .fh.mv-vuela .fh-t > .cr { animation: none; visibility: hidden; }
  /* tarjetas con relieve (opción A de la 6): se inclinan hacia el ratón con un brillo que lo sigue */
  .mv-tl { transform-style: preserve-3d; }
  .mv-tl > .mv-br { position: absolute; inset: 0; z-index: 3; pointer-events: none; opacity: 0; transition: opacity .25s; mix-blend-mode: soft-light;
    background: radial-gradient(260px circle at var(--mx, 50%) var(--my, 0%), rgba(255,255,255,.5), transparent 60%); }
  .mv-tl:hover > .mv-br { opacity: 1; }
  /* al pulsar, lo pulsable se hunde un poco */
  a.fx:active, .tm-c:active, .lgsel button:active, .fnav button:active, .tabs a:active { transform: scale(.985); transition-duration: .06s; }
}
/* 22/12/2026: la foto del estadio, con profundidad: mientras la cabecera sale por arriba, la foto baja un poco (24 px como
   mucho) y parece ir más despacio que la página. Arriba del todo no cambia nada, y el hueco que deja queda ya fuera de la
   vista. Usa `translate`, que no pisa el acercamiento (`transform`) del Partido de la jornada */
@supports (animation-timeline: scroll()) {
  @media (prefers-reduced-motion: no-preference) {
    .fh-ph.ft, .tm-h.ft, .ph-img.ft { view-timeline: --mv-foto block; }
    .fh-ph.ft::before, .tm-h.ft::before { animation: mv-hondo linear; animation-timeline: --mv-foto; animation-range: exit; }
    .ph-img.ft::before { animation: mv-ken 7s cubic-bezier(.2,.6,.3,1) backwards, mv-hondo linear;
      animation-timeline: auto, --mv-foto; animation-range: normal, exit; }
    @keyframes mv-hondo { to { translate: 0 24px; } }
  }
}
"""

def pleg(boton: str, body: str, resumen: str = "", cls: str = "") -> str:
    """Lo secundario, plegado (20/12/2026): una línea de resumen a la vista (si la hay) y el desplegable de siempre,
    `details.pl-dd`, con un botón que dice qué hay dentro. Sin contenido no sale nada."""
    import html as _h
    if not (body or "").strip():
        return ""
    r = f"<p class='pl-res'>{resumen}</p>" if resumen else ""
    return f"{r}<details class='pl-dd pl-s {cls}'><summary>{_h.escape(boton)}</summary><div class='pl-in'>{body}</div></details>"


JS_ABRE = """<script>(() => {
  // lo secundario va plegado (20/12/2026): al llegar a algo que está dentro de un <details> cerrado, se abren sus antepasados
  // (anclas, hashchange, clics en enlaces internos y scrollIntoView del panel)
  const abre = el => { let n = 0; if (!el || !el.querySelectorAll) return 0;
    // si se llega a una sección con su desplegable (details.pl-s, hijo directo), se abre; y si está dentro de uno cerrado, se abren los de fuera
    el.querySelectorAll(':scope > details.pl-s').forEach(d => { if (!d.open) { d.open = true; n++; } });
    for (let d = el.parentElement && el.parentElement.closest('details'); d; d = d.parentElement && d.parentElement.closest('details')) { if (!d.open) { d.open = true; n++; } } return n; };
  window.__abreDet = abre;
  const id = h => { try { return document.getElementById(decodeURIComponent((h || '').replace(/^#/, ''))); } catch (e) { return null; } };
  const sis = () => { const el = id(location.hash); if (el && abre(el)) requestAnimationFrame(() => el.scrollIntoView()); };
  addEventListener('hashchange', sis); addEventListener('load', sis);
  addEventListener('click', ev => { const a = ev.target.closest && ev.target.closest('a[href^="#"]'); if (a) { const el = id(a.getAttribute('href')); if (el) abre(el); } }, true);
  const orig = Element.prototype.scrollIntoView;
  Element.prototype.scrollIntoView = function (...a) { abre(this); return orig.apply(this, a); };
})();</script>"""

JS_MOV = """<script>(() => {
  if (!('IntersectionObserver' in window) || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  // contenedores cuyos hijos entran uno detrás de otro
  const GR = '.fxs, .tz-row, .tm-grid, .how, .tiles, .stat-row, .kp-row, .j5s, .lgsel, .cdw, .news, .nws, .gr, .fm-last, .jp-nums, .jp-ms-g, .j30-g, .jp-es, .tbs, tbody, ' +
             '.apks, .en-ps, .en-tr, .ldr > ol, .gl > ol, .tb > ol, .cpls, .apm ul, .axc > ul, .axc > ol, .panel > ul, ' +
             '[class$="-grid"], [class*="-grid "], [class$="-list"], [class*="-list "]';
  // cifras que cuentan desde cero al aparecer (el número es el primer texto del elemento)
  const CN = '.gl-1 em, .ld-v, .rng b, .xg-r em, .tz-sum b, .vst-n b, .ox .o, .b3-l b, .tm-c .m em, .jp-k1 b, .kp-v, .tm-p b, .es-c b, .en-k b, .rg-v, .ld-n, .sc-g b, .pr-n, .tp-n';
  const NUM = /^(\\s*)(\\d{1,3}(?:\\.\\d{3})+|\\d{1,4}(?:,\\d{1,2})?)(\\s?(?:%|º|\\.º)?\\s*)$/;
  const visto = el => el.getClientRects().length > 0;
  const busca = sel => window.__vivo ? window.__vivo(sel) : [...document.querySelectorAll(sel)];   // solo lo que está a la vista
  const enPantalla = el => { const r = el.getBoundingClientRect(); return r.top < innerHeight && r.bottom > 0; };
  const entra = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { e.target.classList.add('mv-on'); entra.unobserve(e.target); } }),
                                         { rootMargin: '0px 0px -6% 0px' });
  const cuenta = new IntersectionObserver(es => es.forEach(e => { if (!e.isIntersecting) return; cuenta.unobserve(e.target); anima(e.target); }), { threshold: .3 });
  const texto = el => [...el.childNodes].find(n => n.nodeType === 3 && n.nodeValue.trim());
  function anima(el) {
    const t = texto(el); if (!t) return;
    const m = t.nodeValue.match(NUM); if (!m) return;
    const fin = m[2], mil = /\\./.test(fin), [ent, dec = ''] = fin.replace(/\\./g, '').split(','), meta = parseFloat(ent + '.' + (dec || '0'));
    const t0 = performance.now(), T = 750;
    const paso = now => { const k = Math.min(1, (now - t0) / T), v = meta * (1 - Math.pow(1 - k, 3));
      const s = dec.length ? v.toFixed(dec.length).replace('.', ',') : mil ? String(Math.round(v)).replace(/\\B(?=(\\d{3})+$)/g, '.') : String(Math.round(v));
      t.nodeValue = m[1] + (k < 1 ? s : fin) + m[3]; if (k < 1) requestAnimationFrame(paso); };
    requestAnimationFrame(paso);
  }
  function hijos(c) {     // en un contenedor ya visto solo se marcan los hijos nuevos, que entran desde el primero
    const kids = [...c.children].filter(k => !k.hidden && !/^(SCRIPT|STYLE|TEMPLATE|COLGROUP)$/.test(k.tagName));
    if (kids.length < 2 || kids.length > 400) return false;
    let n = 0;
    kids.forEach(k => { if (k.classList.contains('mv-i')) return; k.classList.add('mv-i'); k.style.setProperty('--i', Math.min(n++, 14)); });
    return n > 0;
  }
  // pestañas con una raya bajo la elegida: la raya se desliza
  const TABS = '.fnav, .ab-sub .tabs';
  const elegida = c => c.querySelector(':scope > [aria-selected="true"], :scope > [aria-current="page"]');
  function raya(c) {
    let b = c.querySelector(':scope > .mv-bar');
    if (!b) {
      if (getComputedStyle(c).position === 'static') c.style.position = 'relative';
      b = document.createElement('i'); b.className = 'mv-bar'; b.setAttribute('aria-hidden', 'true'); c.appendChild(b);
      c.classList.add('mv-sl');
      c.addEventListener('click', () => setTimeout(() => raya(c), 0));
    }
    const s = elegida(c); if (!s || !visto(s)) { c.classList.remove('mv-ok'); return; }
    c.classList.remove('mv-ok'); const col = getComputedStyle(s).borderBottomColor, w = parseFloat(getComputedStyle(s).borderBottomWidth) || 0;
    if (!w) return;
    b.style.setProperty('--mv-c', col); b.style.height = w + 'px';
    b.style.width = s.offsetWidth + 'px'; b.style.transform = 'translateX(' + s.offsetLeft + 'px)';
    c.classList.add('mv-ok');
  }
  function repasa() {
    const cambiados = sucio; sucio = new Set();
    // medir primero y cambiar después, para no recolocar la página en cada vuelta (23/12/2026)
    const nuevos = [];
    busca(GR).forEach(c => {
      if (c.classList.contains('mv-s')) { if (cambiados.has(c)) nuevos.push([c, 0]); return; }
      if (!c.closest('.appbar, svg, .mv-no') && visto(c)) nuevos.push([c, enPantalla(c) ? 1 : 2]);
    });
    const cifras = busca(CN).filter(el => {
      if (el.dataset.mvn || el.dataset.n || !visto(el)) return false;
      const t = texto(el); return !!t && NUM.test(t.nodeValue) && !/^\\s*0\\s*%?\\s*$/.test(t.nodeValue);
    });
    const ya = [];
    nuevos.forEach(([c, v]) => { if (!hijos(c) || !v) return; c.classList.add('mv-s'); if (v === 1) ya.push(c); else entra.observe(c); });
    if (ya.length) requestAnimationFrame(() => ya.forEach(c => c.classList.add('mv-on')));
    cifras.forEach(el => { el.dataset.mvn = '1'; cuenta.observe(el); });
    busca(TABS).forEach(c => { if (visto(c)) raya(c); });
  }
  let tm = 0, sucio = new Set(); const luego = (ms = 50) => { clearTimeout(tm); tm = setTimeout(repasa, ms); };
  repasa(); addEventListener('load', () => luego(0)); addEventListener('hashchange', () => luego(80));
  addEventListener('resize', () => luego(150)); addEventListener('change', () => luego(30)); addEventListener('click', () => luego(60));
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(() => luego(0));
  new MutationObserver(ms => { let ok = false;
      ms.forEach(m => { if (m.type !== 'childList') ok = true; else if (m.addedNodes.length) { ok = true; sucio.add(m.target); } });
      if (ok) luego(60); })
    .observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ['hidden', 'open'] });
  // cuenta atrás en paletas: cada cifra es una paleta y gira la que cambia (el script de la cuenta atrás escribe el texto;
  // aquí se reparte en paletas, y su textContent sigue siendo el mismo número)
  document.querySelectorAll('.qcd-n b, .cd-t b').forEach(b => { let antes = '';
    const pinta = () => { const v = b.textContent.trim(); if (v === antes && b.querySelector('i.mv-pl')) return;
      b.innerHTML = [...v].map((c, k) => '<i class="mv-pl' + (antes && antes.length === v.length && antes[k] !== c ? ' f' : '') + '">' + c + '</i>').join('');
      antes = v; };
    pinta(); new MutationObserver(pinta).observe(b, { childList: true, characterData: true, subtree: true }); });
  // gráficos de líneas: se dibujan al aparecer
  const graficos = () => busca('.lchart:not(.mv-s)').forEach(f => {
    if (!visto(f)) return; f.classList.add('mv-s');
    if (enPantalla(f)) requestAnimationFrame(() => requestAnimationFrame(() => f.classList.add('mv-on'))); else entra.observe(f); });
  graficos(); addEventListener('hashchange', () => setTimeout(graficos, 120)); addEventListener('click', () => setTimeout(graficos, 120));
  // del partido a la ficha: los escudos de la fila vuelan hasta la cabecera de la ficha
  let vuelo = null;
  document.addEventListener('click', ev => {
    const a = ev.target.closest && ev.target.closest('a.fx[href^="#"]'); vuelo = null;
    if (!a || ev.ctrlKey || ev.metaKey || ev.shiftKey) return;
    const h = a.querySelector('.tq.h .cr'), w = a.querySelector('.tq.a .cr');
    if (h && w) vuelo = { id: decodeURIComponent(a.getAttribute('href').slice(1)), h: h.getBoundingClientRect(), a: w.getBoundingClientRect(), t: Date.now() };
  }, true);
  addEventListener('hashchange', () => {
    const v = vuelo; vuelo = null;
    if (!v || Date.now() - v.t > 1500 || decodeURIComponent(location.hash.slice(1)) !== v.id) return;
    const det = document.getElementById(v.id), fh = det && det.querySelector('.fh');
    if (!fh || det.hidden) return;
    fh.classList.add('mv-vuela');
    requestAnimationFrame(() => requestAnimationFrame(() => {
      let quedan = 0;
      [['h', v.h], ['a', v.a]].forEach(([lado, de]) => {
        const dst = fh.querySelector('.fh-t.' + lado + ' > .cr'); if (!dst) return;
        const r = dst.getBoundingClientRect(); if (!r.width || !de.width) return;
        const c = dst.cloneNode(true); c.classList.add('mv-vuelo'); c.removeAttribute('data-t');
        c.style.width = r.width + 'px'; c.style.height = r.height + 'px'; document.body.appendChild(c); quedan++;
        const k = de.width / r.width;
        const an = c.animate([{ transform: 'translate(' + de.left + 'px,' + de.top + 'px) scale(' + k + ')' },
                              { transform: 'translate(' + r.left + 'px,' + r.top + 'px) scale(1)' }],
                             { duration: 620, easing: 'cubic-bezier(.3,.9,.25,1)' });
        const fin = () => { c.remove(); if (--quedan <= 0) fh.classList.remove('mv-vuela'); };
        an.onfinish = fin; an.oncancel = fin;
      });
      if (!quedan) fh.classList.remove('mv-vuela');
    }));
  });
  // tarjetas con relieve: se inclinan hacia el ratón, con un brillo que lo sigue (solo con ratón)
  if (matchMedia('(hover: hover) and (pointer: fine)').matches) {
    const TL = '.tm-c, .kr, .tiles .tile';
    document.addEventListener('pointerover', ev => {
      const c = ev.target.closest && ev.target.closest(TL); if (!c || c.classList.contains('mv-tl')) return;
      if (getComputedStyle(c).position === 'static') c.style.position = 'relative';
      c.classList.add('mv-tl'); const br = document.createElement('i'); br.className = 'mv-br'; br.setAttribute('aria-hidden', 'true'); c.appendChild(br);
      c.addEventListener('pointermove', e2 => { const r = c.getBoundingClientRect(), x = (e2.clientX - r.left) / r.width, y = (e2.clientY - r.top) / r.height;
        c.style.transition = 'transform .12s ease-out, box-shadow .25s';
        c.style.transform = 'perspective(800px) rotateX(' + ((.5 - y) * 7).toFixed(2) + 'deg) rotateY(' + ((x - .5) * 9).toFixed(2) + 'deg) translateY(-3px)';
        c.style.setProperty('--mx', (100 * x).toFixed(1) + '%'); c.style.setProperty('--my', (100 * y).toFixed(1) + '%'); });
      c.addEventListener('pointerleave', () => { c.style.transition = 'transform .35s cubic-bezier(.2,.8,.2,1), box-shadow .25s'; c.style.transform = ''; });
    });
  }
})();</script>"""

# Compartir (24, aprobado el 10/12/2026): un botón junto a «Volver» en cada ficha (partido, equipo, jugador,
# entrenador) que copia el enlace directo. Solo en las páginas que dicen su dirección (window.LAB_URL). El jugador se
# comparte como #j-<id> y el partido del archivo como #x-<hex>, porque entre el enlace y la página solo pasa un #nombre
# limpio (letras, cifras y guiones); el panel los traduce al abrirse.
CSS_NAV = """
.detail > a.back.lab-b1 { grid-row: 1; grid-column: 1; }
.lab-sh { grid-row: 1; grid-column: 1; justify-self: end; align-self: center; display: inline-flex; align-items: center; gap: 6px; padding: 6px 13px 6px 11px;
  border: 0; border-radius: 999px; background: var(--surface, #fff); color: var(--navy, #12263a); font-family: inherit; font-size: 13px; font-weight: 600; line-height: 1; cursor: pointer;
  box-shadow: 0 1px 2px rgba(18,38,58,.16), 0 4px 12px -6px rgba(18,38,58,.35); transition: box-shadow .2s, transform .2s; }
.lab-sh svg { flex: none; color: #b07a12; }
.lab-sh:hover { box-shadow: 0 2px 4px rgba(18,38,58,.2), 0 10px 22px -8px rgba(18,38,58,.5); transform: translateY(-1px); }
.lab-sh:focus-visible { outline: 2px solid var(--ambar, #f0b23e); outline-offset: 2px; }
.lab-toast { position: fixed; left: 50%; bottom: calc(18px + env(safe-area-inset-bottom, 0px)); z-index: 80; transform: translateX(-50%);
  display: flex; align-items: center; gap: 10px; max-width: min(92vw, 560px); box-sizing: border-box; padding: 11px 14px 11px 12px;
  background: var(--navy, #12263a); color: #fff; font-family: inherit; font-size: 14px; font-weight: 600; line-height: 1.3; border-left: 5px solid var(--ambar, #f0b23e);
  box-shadow: 0 14px 30px -12px rgba(8,16,28,.6); animation: lab-toast .28s cubic-bezier(.2,.8,.2,1) backwards; }
.lab-toast input { flex: 1; min-width: 0; padding: 6px 8px; border: 0; border-radius: 4px; background: #fff; color: #14202b; font: 13px/1.2 ui-monospace, monospace; }
.lab-toast button { flex: none; border: 0; background: transparent; color: #fff; font-family: inherit; font-size: 18px; font-weight: 700; line-height: 1; cursor: pointer; padding: 0 2px; }
@keyframes lab-toast { from { opacity: 0; transform: translate(-50%, 12px); } }
@media (max-width: 760px) { .lab-toast { bottom: calc(86px + env(safe-area-inset-bottom, 0px)); } }
@media (prefers-reduced-motion: reduce) { .lab-toast { animation: none; } .lab-sh { transition: none; } }
"""

JS_NAV = r"""<script>(() => {
  const BASE = window.LAB_URL;
  if (!BASE) return;
  const hex = s => [...new TextEncoder().encode(s)].map(b => b.toString(16).padStart(2, "0")).join("");
  const enlace = () => {
    const id = decodeURIComponent(location.hash.slice(1));
    if (!id || id.startsWith("v-") || id === "inicio") return BASE;
    if (/^j\/[A-Za-z0-9-]+$/.test(id)) return BASE + "#j-" + id.slice(2);
    if (/^[A-Za-z0-9-]+$/.test(id)) return BASE + "#" + id;
    return BASE + "#x-" + hex(id);
  };
  const ICO = '<svg viewBox="0 0 24 24" width="15" height="15" aria-hidden="true"><path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  let quita = 0;
  const aviso = (txt, url) => {
    document.querySelectorAll(".lab-toast").forEach(t => t.remove()); clearTimeout(quita);
    const t = document.createElement("div"); t.className = "lab-toast"; t.setAttribute("role", "status");
    const s = document.createElement("span"); s.textContent = txt; t.append(s);
    if (url) {
      const i = document.createElement("input"); i.readOnly = true; i.value = url; i.setAttribute("aria-label", "Enlace de esta ficha");
      const x = document.createElement("button"); x.type = "button"; x.textContent = "×"; x.setAttribute("aria-label", "Cerrar"); x.onclick = () => t.remove();
      t.append(i, x); document.body.append(t); i.focus(); i.select();
      quita = setTimeout(() => t.remove(), 12000);
    } else { document.body.append(t); quita = setTimeout(() => t.remove(), 2200); }
  };
  document.addEventListener("click", ev => {
    const b = ev.target.closest(".lab-sh"); if (!b) return;
    ev.preventDefault();
    const url = enlace();
    const mal = () => aviso("Copia el enlace:", url);
    try { navigator.clipboard.writeText(url).then(() => aviso("Enlace copiado"), mal); } catch (e) { mal(); }
  });
  const pon = () => {
    const f = [...document.querySelectorAll(".detail")].find(d => !d.hidden);
    if (!f || f.querySelector(":scope > .lab-sh")) return;
    const v = f.querySelector(":scope > a.back"); if (!v) return;
    v.classList.add("lab-b1");
    const b = document.createElement("button"); b.type = "button"; b.className = "lab-sh"; b.innerHTML = ICO + "<span>Compartir</span>";
    b.title = "Copiar el enlace de esta ficha"; v.after(b);
  };
  const tarde = () => { pon(); setTimeout(pon, 0); setTimeout(pon, 400); };
  addEventListener("hashchange", tarde); tarde();
  const mira = new MutationObserver(pon);     // la ficha de jugador y la del archivo se dibujan al abrirlas
  document.querySelectorAll("#jugador-ver, #archivo-ver").forEach(h => mira.observe(h, {childList: true}));
})();</script>"""


_PROPS_FONDO = ("background", "background-color", "border", "border-top", "border-bottom", "border-left", "border-right",
                "border-color", "outline", "box-shadow", "fill", "stroke", "border-top-color", "border-bottom-color",
                "border-left-color", "border-right-color")
_HEX = re.compile(r"#([0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b")
_DECL = re.compile(r"(?<![\w-])(background(?:-color)?|border(?:-(?:top|bottom|left|right))?(?:-color)?|outline|color)"
                   r"(\s*:\s*)([^;}\"']+)")


def _rgb(h: str) -> tuple[float, float, float]:
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def _hex(r: float, g: float, b: float) -> str:
    return "#" + "".join(f"{max(0, min(255, round(x * 255))):02x}" for x in (r, g, b))


def _crema(h: str) -> str:
    """Fondo o borde claro y frío (blanco, gris azulado) → el mismo tono de claridad en crema. Lo que tiene color se queda."""
    r, g, b = _rgb(h)
    hh, l, sat = colorsys.rgb_to_hls(r, g, b)
    if l < 0.78:
        return h
    frio = sat < 0.12 or 0.5 <= hh <= 0.72
    if not frio or (sat > 0.6 and l < 0.9):
        return h
    return _hex(*colorsys.hls_to_rgb(40 / 360, min(l, 0.972) - 0.012, 0.62 if l > 0.9 else 0.42))


def _decl(m: re.Match) -> str:
    prop, sep, val = m.group(1), m.group(2), m.group(3)
    if prop == "color" or "url(" in val or "data:" in val or "gradient" in val:
        return m.group(0)
    return prop + sep + _HEX.sub(lambda x: _crema(x.group(0)), val)


def _estilos(css: str) -> str:
    return _DECL.sub(_decl, css)


_STYLE = re.compile(r"(<style[^>]*>)(.*?)(</style>)", re.S)
_ATTR = re.compile(r"""style=(['"])(.*?)\1""", re.S)


# ----------------------------------------------------------------------------- la racha en «globo» (18/12/2026, aprobado)
# Cada cuadrito lleva su letra (V, E o D, para no depender del color) y los datos del partido; al pulsarlo se abre un
# globo con los cinco: rival, en casa o fuera, marcador, fecha y la ficha del partido.
def cid_de(html_escudo: str) -> str:
    """La clase del escudo (crx-…) que pinta `crests.img`, para que el globo de la racha enseñe el del rival."""
    import re as _re
    m = _re.search(r"crx-([0-9a-f]{8})", html_escudo or "")
    return m.group(1) if m else ""


def fm_i(k: str, ult: bool, n: int, rival: str, gf: int, ga: int, casa: bool, fecha: str, href: str = "", cr: str = "") -> str:
    """Un cuadrito de la racha. `k` es G/E/P (como en el resto del código); `n`, 0 para el último partido; `cr`, la clase
    del escudo del rival (19/12/2026, pedido: «poner el escudo del rival» en el globo)."""
    import html as _h
    verbo = {"G": "Ganó", "E": "Empató", "P": "Perdió"}[k]
    from . import nombres as _N     # 21/12/2026: con su artículo, como la tira de la ficha de equipo («contra el Rayo», «en el campo del Celta»)
    dnd = f"contra {_N.el(rival)}" if casa else f"en el campo {_N.del_(rival)}"
    lab = f"{'Último partido: ' if ult else ''}{verbo} {gf}-{ga} {dnd} ({fecha})"
    return (f"<i class='f{k}{' ult' if ult else ''}' data-l='{ {'G': 'V', 'E': 'E', 'P': 'D'}[k]}' data-n='{n}' data-r='{_h.escape(rival, True)}'"
            f" data-s='{gf}-{ga}' data-c='{'c' if casa else 'f'}' data-d='{fecha}'{f' data-p={chr(39)}{href}{chr(39)}' if href else ''}{f" data-k='{cr}'" if cr else ''}"
            f" role='img' aria-label='{_h.escape(lab, True)}'></i>")


CSS_RACHA = """
.fm i[data-l] { box-sizing: border-box; display: inline-grid !important; place-items: center; width: 15px !important; height: 15px !important;
  font: 700 9px/1 'Roboto Condensed', var(--display, sans-serif) !important; color: #fff !important; font-style: normal; opacity: 1 !important;
  border-radius: 2px; cursor: pointer; transition: transform .12s; margin: 0 !important; }
.fm i[data-l]::after { content: attr(data-l); }
.fm i[data-l].fG { background: #2e7d4f !important; } .fm i[data-l].fE { background: #7c8894 !important; } .fm i[data-l].fP { background: #c0392b !important; }
.fm i[data-l].ult { width: 17px !important; height: 17px !important; font-size: 10px !important; box-shadow: 0 0 0 1.5px #fff, 0 0 0 3px #f0b23e !important; margin: 0 3px !important; }
.fm:has(i[data-l]) { display: inline-flex !important; align-items: center; gap: 2px !important; }
.fm i[data-l]:hover { transform: translateY(-1px) scale(1.08); }
.rcg-pop { position: absolute; z-index: 9000; width: min(300px, calc(100vw - 24px)); background: #12263a; color: #fff; box-shadow: 0 18px 40px -16px rgba(0,0,0,.65);
  padding: 10px 10px 8px; font: 500 13px/1.3 'Libre Franklin', var(--body, sans-serif); text-align: left; }
.rcg-pop::before { content: ""; position: absolute; top: -6px; left: var(--fx, 50%); width: 12px; height: 12px; margin-left: -6px; background: #12263a; transform: rotate(45deg); }
.rcg-pop.arr-b::before { top: auto; bottom: -6px; }
.rcg-pop h5 { margin: 0 0 6px; font: 700 10.5px 'Roboto Condensed', sans-serif; letter-spacing: .1em; text-transform: uppercase; color: #ffd28a; display: flex; justify-content: space-between; }
.rcg-pop h5 button { all: unset; cursor: pointer; color: #c9d6e2; font-size: 15px; line-height: 1; padding: 0 2px; }
.rcg-pop a, .rcg-pop .rcg-r { display: grid; grid-template-columns: 20px minmax(0,1fr) auto 44px; gap: 8px; align-items: center; padding: 6px 4px; color: #fff !important;
  text-decoration: none !important; border-top: 1px solid rgba(255,255,255,.1); }
.rcg-pop a:hover { background: rgba(255,255,255,.08); box-shadow: none; }
.rcg-pop .rcg-k { width: 20px; height: 20px; display: grid; place-items: center; font: 700 11px 'Roboto Condensed', sans-serif; border-radius: 2px; }
.rcg-pop .rcg-k.fG { background: #2e7d4f; } .rcg-pop .rcg-k.fE { background: #7c8894; } .rcg-pop .rcg-k.fP { background: #c0392b; }
.rcg-pop .rcg-t { min-width: 0; display: flex; align-items: center; gap: 8px; }
.rcg-pop .rcg-tn { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.rcg-pop .rcg-e { flex: none; display: grid; place-items: center; width: 28px; height: 28px; }
.rcg-pop .rcg-t small { display: flex; align-items: center; gap: 0; font-size: 11px; color: #c9d6e2; }
.rcg-pop .rcg-lg { display: inline-flex; width: 14px; height: 14px; color: #c9d6e2; }
.rcg-pop .rcg-lg svg { width: 14px; height: 14px; display: block; }
.rcg-pop .rcg-s { font: 400 18px/1 'Anton', var(--titular, sans-serif); letter-spacing: .02em; }
.rcg-pop .rcg-d { font-size: 11.5px; color: #c9d6e2; text-align: right; }
.rcg-pop .rcg-u { margin-left: 6px; padding: 1px 5px; background: #f0b23e; color: #12263a; font: 700 9.5px 'Roboto Condensed', sans-serif; letter-spacing: .06em; text-transform: uppercase; }
@media (prefers-reduced-motion: no-preference) { .rcg-pop { animation: rcg-in .16s ease-out backwards; } @keyframes rcg-in { from { opacity: 0; transform: translateY(4px); } } }
"""

JS_RACHA = """<script>(() => {
  // la racha en globo: al pulsar un cuadrito, los cinco partidos con su rival, marcador, fecha y la ficha (18/12/2026)
  let pop = null, de = null;
  const ICO_C = '<span class="rcg-lg" title="En casa" aria-label="En casa" role="img"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M2 7.5 8 2.5l6 5V14H10v-4H6v4H2z" fill="currentColor"/></svg></span>';
  const ICO_F = '<span class="rcg-lg" title="Fuera" aria-label="Fuera" role="img"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M15 8.6v-1.3L9.4 4.2V1.6C9.4.9 8.8.4 8 .4s-1.4.5-1.4 1.2v2.6L1 7.3v1.3l5.6-1.6v3.5L5 11.6v1.1l3-.8 3 .8v-1.1l-1.6-1.1V7z" fill="currentColor"/></svg></span>';
  const esc = s => String(s || "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
  const cierra = () => { if (pop) { pop.remove(); pop = null; de = null; } };
  function abre(fm) {
    if (de === fm) { cierra(); return; }
    cierra();
    const is = [...fm.querySelectorAll("i[data-l]")].sort((a, b) => (+a.dataset.n) - (+b.dataset.n));
    if (!is.length) return;
    const fila = i => {
      const d = i.dataset, dentro = `<span class="rcg-k f${d.l === "V" ? "G" : d.l === "E" ? "E" : "P"}">${esc(d.l)}</span>` +
        `<span class="rcg-t">${d.k ? `<span class="rcg-e"><i class="crx crx-${esc(d.k)}" style="--s:26px" aria-hidden="true"></i></span>` : ""}<span class="rcg-tn">${esc(d.r)}<small>${d.c === "c" ? ICO_C : ICO_F}${+d.n === 0 ? '<span class="rcg-u">Último</span>' : ""}</small></span></span>` +
        `<span class="rcg-s">${esc(d.s)}</span><span class="rcg-d">${esc(d.d)}</span>`;
      return d.p ? `<a href="#${esc(d.p)}">${dentro}</a>` : `<div class="rcg-r">${dentro}</div>`;
    };
    pop = document.createElement("div"); pop.className = "rcg-pop"; pop.setAttribute("role", "dialog"); pop.setAttribute("aria-label", "Últimos partidos");
    pop.innerHTML = `<h5><span>Sus últimos ${is.length === 1 ? "partido" : is.length + " partidos"}</span><button type="button" aria-label="Cerrar">×</button></h5>` + is.map(fila).join("");
    document.body.appendChild(pop); de = fm;
    const r = fm.getBoundingClientRect(), w = pop.offsetWidth, h = pop.offsetHeight;
    let x = r.left + r.width / 2 - w / 2; x = Math.max(12, Math.min(x, innerWidth - w - 12));
    const abajo = r.bottom + h + 14 < innerHeight || r.top < h + 14;
    pop.style.left = (x + scrollX) + "px";
    pop.style.top = (abajo ? r.bottom + 10 + scrollY : r.top - h - 10 + scrollY) + "px";
    pop.classList.toggle("arr-b", !abajo);
    pop.style.setProperty("--fx", Math.max(14, Math.min(w - 14, r.left + r.width / 2 - x)) + "px");
    pop.querySelector("button").focus({preventScroll: true});
  }
  document.addEventListener("click", ev => {
    const i = ev.target.closest(".fm i[data-l]");
    if (i) { ev.preventDefault(); ev.stopPropagation(); abre(i.closest(".fm")); return; }
    if (pop && (ev.target.closest(".rcg-pop button") || !ev.target.closest(".rcg-pop"))) cierra();
    else if (pop && ev.target.closest(".rcg-pop a")) setTimeout(cierra, 0);
  }, true);
  document.addEventListener("keydown", ev => { if (ev.key === "Escape") cierra(); });
  addEventListener("resize", cierra); addEventListener("hashchange", cierra);
})();</script>"""


# Desplegables (18/12/2026, aprobado: «desplegable si que me mola»): los <select> del navegador pasan a la pizarra. Cerrados,
# un botón azul marino con la letra estrecha, raya ámbar abajo y flecha ámbar; al pulsar, en vez de la lista del navegador,
# una rejilla con los escudos si son equipos o una lista si no (jornadas, temporadas, jugadores). En el móvil sale desde abajo.
# El <select> se queda (manda su valor y su evento «change»), así que nada de lo que ya funcionaba cambia.
CSS_COHER = """
/* textos cortos en tarjeta (18/12/2026, boceto C): equipos y marcadores en negrita, como en un periódico */
html body :is(.j5k p, .kr-t) b.k { font-weight: 700; color: #12263a; hyphens: manual; -webkit-hyphens: manual; }
html body b.k.mq { white-space: nowrap; display: inline; }  /* el marcador no se parte en el guion */
/* el ordinal «8.º» en la letra estrecha de los titulares: la «º» de Anton parece un cero, así que va en otra letra y volada (20/12/2026) */
html body .ord { font: 700 .5em/1 var(--display, 'Roboto Condensed', sans-serif); font-style: normal; letter-spacing: 0; vertical-align: baseline; position: relative; top: -.9em; margin-left: -.2em; }
html body .j5k-d > span { white-space: nowrap; } html body .j5k-d .ord { margin-left: -.35em; }   /* 21/12/2026: en la cifra grande la «º» queda pegada al número, no suelta */
/* ===== Repaso de coherencia (18/12/2026, «que todo tenga un mismo formato»): lo anticuado, a los formatos aprobados ===== */
/* 1 · plegables y «ver más»: un solo botón, azul marino con raya ámbar y flecha ámbar (como los desplegables nuevos) */
:is(.ap-more, .j5-old, details.nwm, .tx-muro-mas, details.pl-dd, details.tx-fold) > summary, button.st-more, .estado button.es-vm, .estado button.es-ub {
  display: inline-flex !important; align-items: center; justify-content: flex-start; gap: 10px; width: auto !important; min-height: 44px; box-sizing: border-box;
  margin-top: 10px; padding: 0 16px !important; border: 0 !important; border-radius: 0 !important; background: #12263a !important; color: #fff !important;
  box-shadow: inset 0 -3px 0 #f0b23e !important; font: 400 14.5px/1.15 "Anton", var(--display, sans-serif) !important; text-transform: uppercase !important;
  letter-spacing: .03em !important; list-style: none; cursor: pointer; transition: background-color .15s; }
:is(.ap-more, .j5-old, details.nwm, .tx-muro-mas, details.pl-dd, details.tx-fold) > summary::-webkit-details-marker { display: none; }
:is(.ap-more, .j5-old, details.nwm, .tx-muro-mas, details.pl-dd, details.tx-fold) > summary::marker { content: ""; }
:is(.ap-more, .j5-old, details.nwm, .tx-muro-mas, details.pl-dd, details.tx-fold) > summary::after, .estado button.es-vm::after, .estado button.es-ub::after {
  content: "" !important; width: 7px; height: 7px; flex: none; border-right: 2px solid #f0b23e; border-bottom: 2px solid #f0b23e;
  transform: translateY(-2px) rotate(45deg); transition: transform .2s; }
:is(.ap-more, .j5-old, details.nwm, .tx-muro-mas, details.pl-dd, details.tx-fold)[open] > summary::after, .estado button.es-vm[aria-expanded=true]::after, .estado button.es-ub[aria-expanded=true]::after { transform: translateY(2px) rotate(-135deg); }
button.st-more { justify-self: start; align-self: flex-start; width: fit-content !important; max-width: 100%; }
button.st-more::after { content: ""; width: 7px; height: 7px; flex: none; border-right: 2px solid #f0b23e; border-bottom: 2px solid #f0b23e; transform: translateY(-2px) rotate(45deg); transition: transform .2s; }
button.st-more[data-menos="1"]::after { transform: translateY(2px) rotate(-135deg); }
:is(.ap-more, .j5-old, details.nwm, .tx-muro-mas, details.pl-dd, details.tx-fold) > summary:hover, button.st-more:hover, .estado button.es-vm:hover, .estado button.es-ub:hover { background: #1d3d5c !important; }
:is(.ap-more, .j5-old, details.nwm, .tx-muro-mas, details.pl-dd, details.tx-fold) > summary *, details.nwm > summary:hover * { color: inherit !important; }
details.nwm > summary { margin-inline: auto; } details.nwm { text-align: center; } details.nwm > ul { text-align: left; }
details:is(.ap-more, .j5-old, .nwm, .tx-muro-mas, .pl-dd):not(.tx-fold):not(.axc) > summary { color: #fff !important; }
details.nwm .nwm-c { background: #f0b23e !important; color: #12263a !important; font: 700 12px var(--display) !important; }
details.pl-dd > summary + * { margin-top: 12px; }
/* lo secundario plegado (20/12/2026): línea de resumen a la vista y contenido que entra suave al abrir */
p.pl-res { margin: 4px 0 0; font: 500 14px/1.4 var(--body, sans-serif); color: #12263a; text-align: left; }
.box > p.pl-res { margin: 0; padding: 10px 12px 0; text-align: left; }   /* en las cajas de la columna (Rachas, A una amarilla) la línea no pega al borde */
details.pl-dd[open] > .pl-in { animation: plIn .28s ease backwards; }
@keyframes plIn { from { opacity: 0; transform: translateY(-6px); } }
@media (prefers-reduced-motion: reduce) { details.pl-dd[open] > .pl-in { animation: none; } }
/* la previa plegada del partido jugado: «Ver entera» como los demás */
.lx-prev .lx-ver { background: #12263a !important; color: #fff !important; box-shadow: inset 0 -3px 0 #f0b23e !important; border-radius: 0 !important;
  font: 400 13.5px/1.15 "Anton", var(--display, sans-serif) !important; letter-spacing: .03em; padding: 9px 14px !important; }
.lx-prev > summary:hover .lx-ver { background: #1d3d5c !important; } .lx-prev[open] .lx-ver::after { font-family: "Anton", var(--display, sans-serif); }
/* enlaces de texto que llevan a otra parte: mayúsculas pequeñas en azul marino con raya ámbar (como «Leer la previa completa») */
.kr-go, a.ldr-more, a.h2x-cr, a.cpa-go, a.j5-ir, .cb-ctl button.cb-swap {
  color: #12263a !important; background: none !important; font: 700 12px var(--display, sans-serif) !important; text-transform: uppercase !important;
  letter-spacing: .07em !important; text-decoration: none !important; }
.kr-go { justify-self: start; margin: 0 14px 14px; padding: 0 0 3px !important; box-shadow: inset 0 -2px 0 #f0b23e; }
a.ldr-more { box-shadow: none; } a.ldr-more:hover { background: #f3f6fa !important; }
a.h2x-cr, a.cpa-go, a.j5-ir, .cb-ctl button.cb-swap { display: inline-flex !important; border: 0 !important; cursor: pointer; align-items: center; min-height: 32px; padding: 0 0 2px !important; margin-left: 0 !important;
  box-shadow: inset 0 -2px 0 #f0b23e !important; border-radius: 0 !important; }
a.h2x-cr:hover, a.cpa-go:hover, a.j5-ir:hover, .cb-ctl button.cb-swap:hover { background: rgba(18,38,58,.07) !important; transform: none !important; }
/* 2 · recuadros de colores pastel: blanco con raya ámbar a la izquierda (como «Lo más seguro del partido») */
.ax-fallar, p.verdict, .verdict.v2, .verdict.v0 { background: #fff !important; border: 0 !important; border-left: 4px solid #f0b23e !important; border-radius: 0 !important;
  box-shadow: 0 1px 2px rgba(18,38,58,.08), 0 10px 24px -20px rgba(18,38,58,.45); }
.ax-fallar { padding: 12px 16px !important; }
.box.gl .gl-1, .box.gl.mal .gl-1 { background: #fff !important; box-shadow: inset 4px 0 0 #f0b23e; }
.box.gl.mal .gl-1 { box-shadow: inset 4px 0 0 #e0574a; }
.tx-duo .g, .tx-duo .p { background: #fff !important; box-shadow: 0 1px 2px rgba(18,38,58,.08), 0 10px 24px -20px rgba(18,38,58,.45), inset 4px 0 0 #1e7a3c; }
.tx-duo .p { box-shadow: 0 1px 2px rgba(18,38,58,.08), 0 10px 24px -20px rgba(18,38,58,.45), inset 4px 0 0 #c62828; }
.tx-duo li { background: #f3f6fa !important; }
/* las zonas, solo con la raya de color a la izquierda, como en las clasificaciones */
.tx-lad-r.z1, .tx-lad-r.z2, .tx-lad-r.z4 { background: none !important; }
.tx-lad-r.z1 { box-shadow: inset 4px 0 0 #1e7a3c; } .tx-lad-r.z2 { box-shadow: inset 4px 0 0 #1f5fae; } .tx-lad-r.z4 { box-shadow: inset 4px 0 0 #c62828; }
.tx-lad-k i.z1 { background: #1e7a3c !important; } .tx-lad-k i.z2 { background: #1f5fae !important; } .tx-lad-k i.z4 { background: #c62828 !important; }
/* 3 · cajas con borde fino: bloques blancos sin borde, con sombra suave */
.ld, .pj, .cp, .rc-card { border: 0 !important; box-shadow: 0 1px 2px rgba(18,38,58,.1), 0 8px 20px -16px rgba(18,38,58,.5); }
.ld { box-shadow: inset 0 3px 0 #12263a, 0 1px 2px rgba(18,38,58,.1), 0 8px 20px -16px rgba(18,38,58,.5); }
.cp { box-shadow: inset 0 3px 0 #12263a, 0 1px 2px rgba(18,38,58,.1), 0 8px 20px -16px rgba(18,38,58,.5); }
.cp.cp-si { box-shadow: inset 0 3px 0 #1e7a3c, 0 1px 2px rgba(18,38,58,.1), 0 8px 20px -16px rgba(18,38,58,.5); }
.cp.cp-no { box-shadow: inset 0 3px 0 #c62828, 0 1px 2px rgba(18,38,58,.1), 0 8px 20px -16px rgba(18,38,58,.5); }
/* 4 · «Nuestra recomendación» del partido jugado: como el billete, la apuesta en grande y la raya ámbar */
.ax-rec .rc-card, .rc-card.rc-done { box-shadow: none !important; background: none !important; display: grid; gap: 10px; }
.rc-done .rc-r, .rc-done .rc-r.a { background: #fff; border: 0 !important; border-left: 4px solid #f0b23e !important; padding: 12px 14px !important;
  box-shadow: 0 1px 2px rgba(18,38,58,.08), 0 10px 24px -20px rgba(18,38,58,.45); }
.rc-done .rc-r > b { font: 400 19px/1.25 "Anton", var(--display, sans-serif) !important; color: #12263a; letter-spacing: .01em; }
.rc-done .rc-r > b i { color: #f0b23e !important; }
.rc-done .rc-r > b > span + span { margin-top: 2px; }
.rc-done .rc-res .chip { font: 700 11.5px var(--display, sans-serif) !important; letter-spacing: .08em; text-transform: uppercase; padding: 5px 9px !important; border-radius: 0 !important; border: 0 !important; }
.rc-done .rc-res .chip.ok { background: #1e7a3c !important; color: #fff !important; } .rc-done .rc-res .chip.warn { background: #c62828 !important; color: #fff !important; }
.rc-done .rc-res .chip:not(.ok):not(.warn) { background: #eef2f6 !important; color: #12263a !important; }
/* 21/12/2026 · «Nuestra recomendación» del Resumen de un partido por jugar: la misma pieza, con la cuota en etiqueta (ámbar la recomendada, azul marino la de más cuota) donde la jugada pone «Acertada/Fallada» */
.rc-pn .rc-card.rc-done { max-width: none; }
.rc-done .rc-cu { display: grid; justify-items: center; gap: 2px; background: #f0b23e; color: #12263a; padding: 6px 13px 7px; transform: skewX(-8deg);
  font: 700 9.5px var(--display, sans-serif); text-transform: uppercase; letter-spacing: .1em; white-space: nowrap; }
.rc-done .rc-cu b { font: 400 25px/1 "Anton", var(--display, sans-serif); color: #12263a; letter-spacing: 0; }
.rc-done .rc-r.a .rc-cu { background: #12263a; color: #b3c1d0; } .rc-done .rc-r.a .rc-cu b { color: #fff; }
.rc-pn > .af-go { margin-top: 14px; }
/* «Cómo llegan»: el texto de la actualidad encima de las cifras de los dos equipos, a todo el ancho del bloque */
.estado .es-act { margin: 0 0 22px; max-width: none; } .estado .es-act .an-p { margin: 0 0 10px; } .estado .es-act .an-p:last-child { margin-bottom: 0; }
/* 6 · selectores de pestañas: una fila sin caja, cada opción en gris claro y la elegida en azul marino con raya ámbar */
:is(.cl-tabs, .seg-tabs, .st-q, .cpa-b) { display: flex !important; flex-wrap: nowrap !important; gap: 4px !important; border: 0 !important; width: auto !important;
  max-width: 100%; overflow-x: auto; scrollbar-width: none; padding-bottom: 2px; }
:is(.cl-tabs, .seg-tabs, .st-q, .cpa-b)::-webkit-scrollbar { display: none; }
:is(.cl-tabs, .seg-tabs, .st-q, .cpa-b) button { flex: none; border: 0 !important; margin: 0 !important; border-radius: 0 !important; background: #eef2f6 !important;
  color: #12263a !important; box-shadow: none !important; min-height: 40px; padding: 0 14px !important; white-space: nowrap;
  font: 700 12.5px var(--display, sans-serif) !important; text-transform: uppercase; letter-spacing: .05em !important; transition: background-color .15s; }
:is(.cl-tabs, .seg-tabs, .st-q, .cpa-b) button:hover { background: #e1e8f0 !important; }
:is(.cl-tabs, .seg-tabs, .st-q, .cpa-b) button[aria-pressed="true"] { background: #12263a !important; color: #fff !important; box-shadow: inset 0 -3px 0 #f0b23e !important; }
/* botones de la combinada: rectos, en gris claro, sin borde */
.gen-ctl button, .cb-ctl button:not(.cb-swap) { border: 0 !important; border-radius: 0 !important; background: #eef2f6 !important; color: #12263a !important;
  min-height: 40px; font: 700 12.5px var(--display, sans-serif) !important; text-transform: uppercase; letter-spacing: .04em; }
.gen-ctl button:hover:not(:disabled), .cb-ctl button:not(.cb-swap):hover { background: #e1e8f0 !important; }
.gen, .cb-ctl { border-top: 0 !important; }
/* 7 · etiquetas: rectas, en Roboto Condensed; el riesgo de tarjeta en azul marino, el alto en ámbar */
.dl-r.r-bajo, .dl-r.r-medio, .dl-r.r-alto { background: #eef2f6 !important; color: #12263a !important; }
.dl-r.r-alto { background: #f0b23e !important; color: #12263a !important; }
.dl-card { border: 0 !important; border-left: 4px solid #f0b23e !important; background: #fff; box-shadow: 0 1px 2px rgba(18,38,58,.08), 0 10px 24px -20px rgba(18,38,58,.45); }
/* Portada: la etiqueta «Resultados» de la barra, en ámbar (la paleta de la web), no en celeste */
.tk-k { background: #f0b23e !important; color: #12263a !important; }
/* iconos dibujados (no emoji): la amarilla, la roja y el balón, en cualquier sitio */
i.lu-ta, i.lu-tr { display: inline-block; flex: none; width: 8px; height: 11px; border-radius: 1.5px; background: #f5c400; box-shadow: 0 0 0 .5px rgba(0,0,0,.4); vertical-align: -1px; }
i.lu-tr { background: #d7261e; }
i.lu-g { display: inline-block; flex: none; width: 11px; height: 11px; border-radius: 50% !important; background: radial-gradient(circle, #12263a 0 2.2px, #fff 2.6px); box-shadow: inset 0 0 0 1.5px #12263a; vertical-align: -1px; }
i.lu-g + i.lu-g { margin-left: 2px; }
.jp-mi { display: flex; flex-wrap: wrap; align-items: center; gap: 2px 7px; } .jp-mi i.lu-g + i.lu-g { margin-left: -4px; }
.fh-tz .tz-p { white-space: nowrap; }
/* cabecera «Estadio» en el móvil: «Tu hora…» y la fecha del partido jugado no se montan sobre las rachas ni el marcador */
@media (max-width: 640px) {
  .fh-c .fh-tz { max-width: 118px; margin-inline: auto; font-size: 10.5px !important; line-height: 1.3; }
  .fh-c .fh-tz .tz-p { display: block; white-space: nowrap; } .fh-c .fh-tz .tz-s { display: none; }   /* cada hora en su línea, entera (21/12/2026) */
  .fh-c .hsc { margin-bottom: 6px; } .fh-c small { line-height: 1.25; }
}
/* «Sigue a tu equipo»: la × en la misma línea que el desplegable, y en Equipos no se repite el selector mientras la franja lo enseña */
.tu-sel { flex-wrap: nowrap !important; } .tu-sel .tu-l { flex: none; } .tu-sel select { flex: 1 1 auto; min-width: 0; }
.tu-sel .tu-x { flex: none; min-width: 44px; min-height: 44px; }
@media (max-width: 560px) { .tu-sel { gap: 8px !important; padding: 6px 4px 6px 12px !important; } .tu-sel .tu-l { max-width: 64px; font-size: 11px !important; line-height: 1.15 !important; } }
body:has(#tu-eq:not([hidden]) .tu-sel:not([hidden])) .tu-eqv { display: none !important; }
/* B27 (20/12/2026): sin equipo elegido, la franja es fina: una línea con el nombre y el desplegable pequeño (no uno azul a todo el ancho) */
.tu-sel { padding: 3px 4px 3px 14px !important; gap: 12px !important; }
.tu-sel select { flex: 1 1 0 !important; width: 0; max-width: 230px; }   /* desde cero: con su ancho natural, a 320-360 px ensanchaba la página (25/12/2026) */
.tu-sel .tu-x { margin-left: auto; margin-block: -4px; }
@media (min-width: 561px) { .tu-sel select.tu-s { height: 32px !important; min-height: 0 !important; font-size: 13px !important; padding-block: 0 !important; } .tu-sel .tu-x { min-height: 40px; } }
/* 5 · la letra de lectura en las listas de texto del partido jugado */
.surp li { font-family: var(--lectura) !important; }
/* cabecera del partido: la racha nunca encima del nombre (pasaba sin la línea del puesto, en la jornada 1) */
html body .fh-tx > a.fh-n { display: block; } html body .fh-tx > .fm { margin-top: 10px; }
/* «Cómo llegan» y «Cómo llegaban»: la raya de cada dato en ámbar, como el resto de viñetas (no la azul de antes) */
html body .facts2 li { border-left-color: var(--ambar, #f0b23e) !important; }
/* la fecha del Partido de la jornada salta de línea en el móvil: sin el «·» delante (18/12/2026) */
@media (max-width: 640px) { html body .ph-lab span + span::before { content: none !important; } }
/* billete de Apuestas (19/12/2026, boceto aprobado): la recomendada grande en Anton con raya ámbar, «con más cuota» en
   Anton sin cajas grises con raya azul marino, «lo más seguro» en blanco con sombra y línea fina continua entre filas */
html body .apm .rc-r { border-bottom: 1px solid #e3e9f0 !important; border-left: 4px solid transparent; }
html body .apm .rc-r.p { border-left-color: #f0b23e !important; }
html body .apm .rc-r.a { border-left-color: #12263a !important; }
html body .apm .rc-r > b { font: 400 30px/1.1 "Anton", sans-serif !important; text-transform: none !important; letter-spacing: .01em !important; color: #12263a !important; }
html body .apm .rc-r.a > b { font-size: 22px !important; display: flex; flex-wrap: wrap; align-items: center; gap: 4px 10px; }
html body .apm .rc-r.a > b > span { background: none !important; padding: 0 !important; font: inherit !important; border: 0 !important; }
html body .apm .rc-r.a > b > i { color: #f0b23e !important; font: 400 22px/1 "Anton", sans-serif !important; font-style: normal !important; }
html body .apm .apm-s li { background: #fff !important; border: 0 !important; box-shadow: 0 1px 3px rgba(18,38,58,.14), 0 1px 1px rgba(18,38,58,.06) !important; border-radius: 3px !important; }
html body .apm .apm-s li em { background: #fde9c2 !important; color: #12263a !important; font-weight: 700 !important; }
@media (max-width: 500px) { html body .apm .rc-r > b { font-size: 25px !important; } html body .apm .rc-r.a > b, html body .apm .rc-r.a > b > i { font-size: 19px !important; } }
/* ficha del árbitro, «Su próximo partido» (19/12/2026): blanco con raya ámbar a la izquierda, no el recuadro crema */
html body .arb-px { background: #fff !important; border: 0 !important; border-left: 4px solid #f0b23e !important; border-radius: 0 !important;
  box-shadow: 0 1px 2px rgba(18,38,58,.08), 0 10px 24px -20px rgba(18,38,58,.45); }
html body a.arb-px:hover { background: #fbfcfd !important; box-shadow: 0 1px 2px rgba(18,38,58,.1), 0 14px 26px -18px rgba(18,38,58,.55); }
html body .arb-px > span:first-child { color: #12263a; }
/* móvil: zonas de toque de 44 px (repaso 20/12/2026): «Cómo ha cambiado…», botones de «Cómo puede acabar la liga» y los del mapa de tiros */
@media (max-width: 560px) {
  a.cpa-go { min-height: 44px !important; }
  :is(.cl-tabs, .seg-tabs, .st-q, .cpa-b) button { min-height: 44px !important; }
  .mtc .mtc-foco button, .mtc .mtc-seg button { min-height: 44px !important; }
}
/* ficha del partido en el móvil (repaso 20/12/2026): pestañas y botones a 44 px y los nombres de la cabecera con zona de 44 sin
   moverse (relleno y margen negativo del mismo tamaño) */
@media (max-width: 560px) {
  .detail .fnav button { min-height: 44px; box-sizing: border-box; }
  .detail .fe-st-btn { min-height: 44px; box-sizing: border-box; }
  .detail .go-tab { padding-block: 15px; margin-block: -15px; }
  .detail .fh a.fh-n { padding-block: 12px; margin-block: -12px; }
  .detail .fh a.en-a, .detail .fe-tira a.en-a { padding-block: 15px; }
}
/* orden nuevo de la ficha del partido sin jugar (20/12/2026, aprobado por el usuario) */
/* La actualidad: árbitro, descanso y viaje en blanco con raya ámbar a la izquierda y sombra suave, no en pastel */
.axc ul.ctx > li { background: #fff !important; border-radius: 0; border-left: 3px solid #f0b23e; box-shadow: 0 1px 3px rgba(19,35,58,.12); }
.axc .ax-claves { max-width: 90ch; }
/* Apuestas · «Lo más seguro»: como el resto de apuestas, raya ámbar a la izquierda, sombra suave y la apuesta en Anton */
.ftab[data-ft="apuestas"] .sc-card { border: 0 !important; border-left: 3px solid #f0b23e !important; border-radius: 0; background: #fff;
  box-shadow: 0 1px 4px rgba(19,35,58,.14); }
.ftab[data-ft="apuestas"] .sc-sel { font: 400 21px/1.15 "Anton", Impact, var(--display, sans-serif); letter-spacing: .2px; }
.cr-arb { margin: -2px 0 0; padding: 6px 0 9px; border-bottom: 1px solid #e3e9f0; text-align: left !important; font: 500 12.5px/1.35 var(--body, sans-serif); color: #5a6673; }
.cr-arb span { font: 700 11px var(--display, sans-serif); text-transform: uppercase; letter-spacing: .08em; }
.cr-arb b { font: 700 14px var(--body, sans-serif); color: #12263a; margin: 0 4px; } .cr-arb b a.en-a { font: inherit; } .cr-arb em { font-style: normal; }
/* «Cara a cara» solo (sin «En juego hoy» al lado): el resumen a la izquierda y la lista a la derecha, sin la mitad vacía (20/12/2026) */
@media (min-width: 961px) {
  .ftab > .panel.h2x { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); column-gap: 32px; align-items: start; }
  .ftab > .panel.h2x > h3 { grid-column: 1 / -1; }
  .ftab > .panel.h2x > :not(h3):not(.h2x-l) { grid-column: 1; }
  .ftab > .panel.h2x > .h2x-l { grid-column: 2; grid-row: 2 / span 6; margin: 0; }
}
/* Apuestas · «Lo más seguro»: la cuota de cada apuesta en etiqueta sobre ámbar claro, como el billete de la página Apuestas (20/12/2026) */
.sc-g .sc-cu { background: #fde9c2; color: #12263a; padding: 3px 9px; font: 700 12px/1.2 var(--display, sans-serif); text-transform: none; letter-spacing: 0;
  display: inline-flex; align-items: baseline; gap: 5px; white-space: nowrap; }
.sc-g .sc-cu small { font-size: 12px; font-weight: 600; color: #5a6673; } .sc-g .sc-cu strong { font: 400 18px/1 "Anton", Impact, var(--display, sans-serif); color: #12263a; }
/* Apuestas · Jugadores: los tres primeros a la vista y el resto en el desplegable */
.pj-top { margin: 6px 0 4px; } .pj-top > .pj-lab { font: 700 11px/1.2 var(--display, sans-serif); letter-spacing: .08em; text-transform: uppercase; color: #12263a;
  margin-bottom: 6px; box-shadow: inset 0 -2px 0 #f0b23e; display: inline-block; padding-bottom: 2px; }
/* duelos por banda: el nombre del jugador en una sola línea, con puntos suspensivos si no cabe */
.dl-b li { grid-template-columns: minmax(0, 1fr) 54px 28px; }
/* 21/12/2026: el nombre y la amarilla se leen enteros (parten línea, no se cortan con «…»), también con la columna al lado */
.dl-n { min-width: 0; } .dl-n > a, .dl-n > .pl { display: block; white-space: normal; overflow-wrap: anywhere; text-align: left; hyphens: manual; }
.dl-n small { white-space: normal; overflow-wrap: anywhere; text-align: left; }
.dl-b li { align-items: start; } .dl-bar { margin-top: 7px; } .dl-b li b { margin-top: 1px; }
@media (max-width: 560px) { .dl-b li { grid-template-columns: minmax(0, 1fr) 40px 26px; gap: 6px; } .dl-b li .dl-n { font-size: 13px; } }
/* «El cruce» de Todos los mercados: las frases y el enlace de paso a Análisis */
.af-go { display: inline-flex; justify-self: start; width: fit-content; align-items: center; min-height: 32px; margin-top: 12px; padding: 0 0 2px; border: 0; border-radius: 0; background: none; cursor: pointer;
  color: #12263a; font: 700 12px var(--display, sans-serif); text-transform: uppercase; letter-spacing: .07em; box-shadow: inset 0 -2px 0 #f0b23e; }
.af-go:hover { background: rgba(18,38,58,.07); }
@media (max-width: 560px) { .af-go { min-height: 44px; } }
/* revisión del 21/12/2026: la «º» de Anton parece un cero volado («5.⁰»). Solo ese carácter se pide a una letra estrecha del sistema
   (si no hay ninguna, el navegador sigue con la «º» de Anton: no empeora nada) */
@font-face { font-family: "Anton"; font-weight: 400; unicode-range: U+00BA;
  src: local("Roboto Condensed Bold"), local("RobotoCondensed-Bold"), local("Arial Narrow Bold"), local("ArialNarrow-Bold"), local("Helvetica Neue Condensed Bold"), local("Arial Bold"), local("Arial-BoldMT"), local("Liberation Sans Narrow Bold"), local("DejaVu Sans Bold"); }
/* revisión del 21/12/2026 (P5): cajas con borde fino y fondo transparente → blanco con sombra, como las demás */
html body .np-c { background: #fff !important; border-width: 3px 0 0 !important; box-shadow: 0 1px 2px rgba(18,38,58,.08), 0 14px 30px -22px rgba(18,38,58,.45); }
/* «Próximo: Espanyol» de las tarjetas de Equipos: el rival se pulsa (por encima del enlace que cubre la tarjeta) y se sombrea al pasar */
html body .tm-c .nx { position: relative; z-index: 2; }
html body .tm-c .nx a.eq-lk { color: inherit; font-weight: inherit; text-decoration: none; padding: 2px 3px; margin: -2px -3px; border-radius: 3px; transition: background-color .15s; }
html body .tm-c .nx a.eq-lk:hover { background: rgba(240,178,62,.28); }
html body :is(.kp1, .es-c) { background: #fff !important; border: 0 !important; box-shadow: 0 1px 2px rgba(18,38,58,.08), 0 14px 30px -22px rgba(18,38,58,.45); }
/* 23/12/2026 · la ficha del partido sin huecos (ordenador). Resumen: las dos columnas acaban a la misma altura y el último
   bloque de cada una crece llenándola */
.bjap > small { flex: 1 0 calc(100% - 24px); }   /* «A una amarilla» siempre en su línea y con aire */
@media (max-width: 760px) { .bjap { margin-top: 14px; } }
@media (min-width: 961px) {
  .fr-grid { align-items: stretch; }
  .fr-grid > .fr-l, .fr-grid > .fr-r { display: flex; flex-direction: column; gap: 14px; }
  .fr-grid > div > * { flex: none; margin: 0; }
  .fr-grid > div > :last-child { flex: 1 0 auto; display: flex; flex-direction: column; }
  /* Claves en números: anillos, goles previstos y marcadores, tres franjas que se reparten la altura */
  .fr-grid .claves > .pb { flex: 1 0 auto; display: flex; flex-direction: column; }
  .fr-grid .claves .rgs { flex: 2 0 auto; min-height: 140px; container-type: size; align-content: center; }
  .fr-grid .claves .rng { --d: clamp(88px, min(100cqh - 40px, 22cqw), 130px); }
  .fr-grid .claves .rng svg { width: var(--d); height: var(--d); }
  .fr-grid .claves .rng b { top: calc(var(--d) / 2 - var(--d) * .155); font-size: calc(var(--d) * .3); }
  .fr-grid .claves .xg { flex: 1 0 auto; align-content: center; }
  .fr-grid .claves .pb-foot.mk { flex: 1 0 auto; align-content: center; }
  .fr-grid .claves .verdict { margin-bottom: 0; }
  /* la recomendación: si le sobra sitio, crecen sus dos apuestas */
  .fr-grid .rc-pn:last-child > .rc-card { flex: 1 0 auto; grid-auto-rows: 1fr; }
  .fr-grid .rc-pn:last-child > .af-go { align-self: flex-start; }
  /* Once probable: el césped sigue por arriba y por abajo, sin deformarse */
  .fr-grid .lu-card:last-child > .lu-h { flex: 1 0 auto; display: flex; flex-direction: column; }
  .fr-grid .lu-card:last-child > .lu-h:not(.lu-only) > svg { flex: 1 0 auto; border-radius: 6px; background: repeating-linear-gradient(90deg, #3b8049 0 8.333%, #3f8a4f 8.333% 16.666%); }
  .fr-grid .lu-card:last-child > .lu-h:not(.lu-only) > svg rect[fill^="url(#sh"] { display: none; }
  /* Bajas: las dos columnas igual de altas y «A una amarilla» abajo, a la misma altura */
  .fr-grid .bj2-p > .bj2 { flex: 1 0 auto; display: flex; flex-direction: column; }
  .fr-grid .bj2-g { flex: 1 0 auto; grid-template-rows: auto 1fr auto; row-gap: 0; }
  .fr-grid .bj2-g > .bjt { grid-row: span 3; display: grid; grid-template-rows: subgrid; row-gap: 0; align-content: start; }
  .fr-grid .bj2-g > .bjt > h5 { grid-row: 1; } .fr-grid .bj2-g > .bjt > :is(ul, .bjt-0) { grid-row: 2; align-self: start; }
  .fr-grid .bj2-g > .bjt > .bjap { grid-row: 3; align-self: start; margin-top: 0; padding-top: 12px; }
  /* En juego hoy y Cara a cara */
  .fr-grid .ejh:last-child > .ejh-l { flex: 1 0 auto; grid-auto-rows: 1fr; }
  .fr-grid .ejh-l:not(:has(> :nth-child(3))) > li { grid-template-columns: 104px minmax(0, 1fr); padding-inline: 18px; }   /* solo uno o dos datos: más grandes */
  .fr-grid .ejh-l:not(:has(> :nth-child(3))) .ejh-n b { font-size: 46px; } .fr-grid .ejh-l:not(:has(> :nth-child(3))) .ejh-n b:is(.ejh-s, .ejh-x) { font-size: 27px; }
  .fr-grid .ejh-l:not(:has(> :nth-child(3))) p { font-size: 17px; }
  .fr-grid .h2x:last-child > .h2x-l { flex: 1 0 auto; display: flex; flex-direction: column; }
  .fr-grid .h2x:last-child > .h2x-l > li { flex: 1 0 auto; }
  .fr-grid .h2x:last-child > .h2x-cr { align-self: flex-start; }
  /* Dónde se decide: la raya y el «Atento a», abajo y a la misma altura en todas */
  .cx-grid > .cx-c { grid-row: span 4; grid-template-rows: subgrid; row-gap: 8px; align-content: stretch; }
  .cx-grid > .cx-c > .lx-tag { grid-row: 1; } .cx-grid > .cx-c > p { grid-row: 2; align-self: start; }
  .cx-grid > .cx-c > .cx-f { grid-row: 3; align-self: end; } .cx-grid > .cx-c > small { grid-row: 4; align-self: start; }
  .cx-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }   /* si son impares, la última a todo el ancho */
  .cx-grid > .cx-c:last-child:nth-child(odd) { grid-column: 1 / -1; }
  /* Cómo puede ir: la última fila siempre llena */
  .es-grid { display: flex; flex-wrap: wrap; } .es-grid > .es-c { flex: 1 1 210px; min-width: 0; }
  /* Cómo fue, sin texto: «El mejor del partido» llena su mitad, a la altura del vídeo */
  .vc-dos > .vc-txt:has(> .mjp:only-child) { display: flex; max-width: none; } .vc-dos:has(> .vc-txt > .mjp:only-child) { align-items: stretch; }
  .vc-txt > .mjp:only-child { flex: 1; max-width: none; margin: 0; padding: 22px 30px; gap: 34px; grid-template-columns: 148px minmax(0, 1fr); }
  .vc-txt > .mjp:only-child .mjp-an { width: 148px; height: 148px; } .vc-txt > .mjp:only-child .mjp-an span { width: 116px; height: 116px; font-size: 52px; }
  .vc-txt > .mjp:only-child .mjp-tx { gap: 6px; } .vc-txt > .mjp:only-child .mjp-tx > b { font: 400 34px/1.12 var(--titular), sans-serif; } .vc-txt > .mjp:only-child .mjp-tx > b a { font: inherit !important; }
  .vc-txt > .mjp:only-child .mjp-tx em { font-size: 15px; } .vc-txt > .mjp:only-child .mjp-cf { gap: 8px; margin-top: 10px; } .vc-txt > .mjp:only-child .mjp-cf span { padding: 6px 11px; font-size: 15px; }
  /* Los onces: el campo a su tamaño con tres duelos al lado y el cuarto debajo, a todo el ancho (sin césped vacío ni hueco) */
  .ax-xi:has(.dl-card) { grid-template-columns: repeat(12, minmax(0, 1fr)); grid-template-rows: auto repeat(3, 1fr); gap: 10px 12px; align-items: stretch; }
  .ax-xi:has(.dl-card) > .ax-duel, .ax-xi:has(.dl-card) .dl-grid { display: contents; }
  .ax-xi:has(.dl-card) > .ax-pitch { position: static; grid-column: span 5; grid-row: 1 / span 4; display: flex; flex-direction: column; }
  .ax-xi:has(.dl-card) > .ax-pitch > svg.pitch { flex: 1 0 auto; border-radius: 8px; background: repeating-linear-gradient(180deg, var(--pitch) 0 44px, #2c7346 44px 88px); }
  .ax-xi:has(.dl-card) > .ax-pitch > svg.pitch > rect:first-of-type { fill: transparent; } .ax-xi:has(.dl-card) > .ax-pitch > svg.pitch .pf { fill: #fff !important; }
  .ax-xi:has(.dl-card) > .ax-duel > h4 { grid-column: 6 / -1; grid-row: 1; margin-bottom: -4px; }
  .ax-xi .dl-card { grid-column: 6 / -1; } .ax-xi .dl-card:nth-child(n+4) { grid-column: 1 / -1; }
  .ax-xi:has(.dl-card) > .ax-duel > .note { grid-column: 1 / -1; margin: 0; }
  .ax-xi .dl-card { align-content: start; } .ax-xi .dl-b li { grid-template-columns: minmax(0, 1fr) auto; gap: 4px 8px; }   /* la barra, debajo del nombre: así cabe entero */
  .ax-xi .dl-b li > b { grid-area: 1 / 2; align-self: start; } .ax-xi .dl-b li > .dl-bar { grid-column: 1 / -1; } .ax-xi .dl-b ul { gap: 9px; }
  /* Cómo juega cada uno: etiquetas en dos filas, a todo el ancho */
  .cj .cj-ch { flex: 1 1 calc(25% - 7px); padding-inline: 10px; text-align: center; }
  .cj .cj-chs:has(> :nth-child(9)) > .cj-ch { flex-basis: calc(20% - 7px); }
  .cj .cj-chs:has(> :nth-child(11)) > .cj-ch { flex-basis: calc(16.66% - 7px); }
  /* A favor y en contra: Balón, Defensa y Disciplina seguidos; el que se abre, a todo el ancho debajo */
  .ax-af .af-v:not([hidden]) { display: flex; flex-wrap: wrap; align-items: flex-start; column-gap: 8px; }
  .ax-af .af-v > * { flex: 0 0 100%; min-width: 0; }
  .ax-af .af-v > details.af-dd:not([open]) { flex: 0 0 auto; }
  .ax-af .af-v > details.af-dd[open] { order: 1; }
  /* Apuestas · «Lo más seguro»: la última fila siempre llena; la barra y la cuota, abajo */
  .ftab[data-ft="apuestas"] .sc-grid { grid-template-columns: repeat(12, minmax(0, 1fr)); }
  .ftab[data-ft="apuestas"] .sc-grid > * { grid-column: span 3; display: flex; flex-direction: column; }
  .ftab[data-ft="apuestas"] .sc-grid > * > .sc-g { margin-top: auto; }
  .ftab[data-ft="apuestas"] .sc-grid > :only-child { grid-column: span 12; }
  .ftab[data-ft="apuestas"] .sc-grid:has(> :nth-child(2):last-child) > * { grid-column: span 6; }
  .ftab[data-ft="apuestas"] .sc-grid:has(> :nth-child(3):last-child) > *, .ftab[data-ft="apuestas"] .sc-grid:has(> :nth-child(6):last-child) > * { grid-column: span 4; }
  .ftab[data-ft="apuestas"] .sc-grid:has(> :nth-child(5):last-child) > * { grid-column: span 4; }
  .ftab[data-ft="apuestas"] .sc-grid:has(> :nth-child(5):last-child) > :nth-child(n+4) { grid-column: span 6; }
  .ftab[data-ft="apuestas"] .sc-grid:has(> :nth-child(7):last-child) > :nth-child(n+5) { grid-column: span 4; }
  .ftab[data-ft="apuestas"] .sc-grid:has(> :nth-child(9):last-child) > * { grid-column: span 4; }
  .ftab[data-ft="apuestas"] .sc-grid:has(> :nth-child(10):last-child) > :nth-child(n+5) { grid-column: span 2; }
  .ftab[data-ft="apuestas"] .sc-grid:has(> :nth-child(11):last-child) > :nth-child(n+9) { grid-column: span 4; }
  /* Combinadas: nombre y cuota en dos líneas; «Cambiar combinada» a la misma altura en las cuatro */
  .ftab[data-ft="apuestas"] .sgp > .combo { display: flex; flex-direction: column; }
  .ftab[data-ft="apuestas"] .sgp > .combo > .cb-body { flex: 1 0 auto; align-content: start; }
  /* Jugadores: la tabla a todo el ancho */
  .ftab[data-ft="apuestas"] .pm-list { max-width: none; }
  .ftab[data-ft="apuestas"] .pm-list li { grid-template-columns: 22px 20px minmax(160px, 260px) minmax(80px, 1fr) 46px 76px; }
}
.combo-head.cb-nm { display: grid; gap: 2px; justify-content: start; padding-bottom: 4px; }
"""

CSS_DD = """
body select:not([multiple]) { -webkit-appearance: none !important; appearance: none !important; border: 0 !important; border-radius: 0 !important;
  background: #12263a url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 12 8'%3E%3Cpath d='M1 1l5 5 5-5' fill='none' stroke='%23f0b23e' stroke-width='2.2'/%3E%3C/svg%3E") no-repeat right 12px center / 12px 8px !important;
  color: #fff !important; box-shadow: inset 0 -3px 0 #f0b23e !important; font: 400 15px/1.15 'Anton', var(--display, sans-serif) !important; text-transform: uppercase;
  letter-spacing: .02em; padding: 10px 34px 10px 12px !important; min-height: 44px; cursor: pointer; max-width: 100%; transition: background-color .15s; }
body select:not([multiple]):hover { background-color: #1d3d5c !important; }
body select:not([multiple]):focus-visible { outline: 2px solid #f0b23e; outline-offset: 2px; }
body select option { font: 500 14px var(--display, sans-serif); text-transform: none; color: #14212e; background: #fff; }
.dd-pn { position: absolute; z-index: 1200; background: #fff; color: #14212e; box-shadow: 0 18px 40px rgba(12,27,49,.32); padding: 12px; animation: dd-baja .2s ease-out backwards; }
@keyframes dd-baja { from { opacity: 0; transform: translateY(-6px); } }
.dd-pn .dd-h { display: flex; justify-content: space-between; align-items: center; gap: 10px; margin-bottom: 10px; }
.dd-pn .dd-h span { font: 700 11px var(--display, sans-serif); letter-spacing: .14em; text-transform: uppercase; color: #5a6673; }
.dd-pn .dd-h button { border: 0; background: #eef2f7; width: 36px; height: 36px; cursor: pointer; font: 400 22px/1 sans-serif; color: #12263a; }
.dd-b { max-height: min(60vh, 460px); overflow-y: auto; overscroll-behavior: contain; }
.dd-g { display: grid; grid-template-columns: repeat(auto-fill, minmax(86px, 1fr)); gap: 6px; }
.dd-g button { border: 0; background: #f3f6fa; padding: 8px 4px; min-height: 74px; cursor: pointer; display: flex; flex-direction: column; align-items: center;
  justify-content: center; gap: 5px; font: 600 12px/1.15 var(--display, sans-serif); color: #14212e; text-align: center; transition: transform .15s, box-shadow .15s; }
.dd-g button.w { grid-column: 1 / -1; min-height: 44px; flex-direction: row; font-weight: 700; }
.dd-l { display: grid; gap: 3px; }
.dd-l button { border: 0; background: #f3f6fa; min-height: 44px; padding: 8px 12px; cursor: pointer; text-align: left; font: 600 14px var(--display, sans-serif);
  color: #14212e; transition: background-color .15s, box-shadow .15s; }
.dd-pn button:not(:disabled):hover { background: #e6edf5; box-shadow: 0 4px 12px rgba(19,41,75,.15); }
.dd-g button:not(:disabled):hover { transform: scale(1.05); }
.dd-pn button.on { background: #fdf0d5 !important; box-shadow: inset 0 0 0 2px #f0b23e !important; }
.dd-pn button:disabled { opacity: .3; cursor: default; }
.dd-pn button:focus-visible { outline: 2px solid #f0b23e; outline-offset: 1px; }
@media (max-width: 560px) {
  .dd-pn { position: fixed; left: 0 !important; right: 0; top: auto !important; bottom: 0; width: auto !important; padding: 14px 14px calc(14px + env(safe-area-inset-bottom, 0px));
    animation-name: dd-sube; box-shadow: 0 -12px 40px rgba(12,27,49,.4); }
  @keyframes dd-sube { from { transform: translateY(40px); opacity: 0; } }
  .dd-g { grid-template-columns: repeat(4, minmax(0, 1fr)); }
}
@media (prefers-reduced-motion: reduce) { .dd-pn { animation: none; } }
"""

JS_DD = """<script>(() => {
  // desplegables de la pizarra (18/12/2026): el <select> sigue mandando; esto solo cambia cómo se elige
  let pn = null, sel = null, CR = null;
  const slug = s => "t-" + String(s || "").normalize("NFKD").replace(/[\\u0300-\\u036f]/g, "").replace(/[^A-Za-z0-9]+/g, "-").replace(/^-+|-+$/g, "").toLowerCase();
  const escudos = () => { if (!CR) { CR = {}; document.querySelectorAll("i.crx[data-t], svg.cr[data-t]").forEach(x => { if (!CR[x.dataset.t]) CR[x.dataset.t] = x; }); } return CR; };
  const escudo = o => { const c = escudos(); const v = o.value; return c[/^t-/.test(v) ? v : slug(v)] || c[slug(o.textContent)] || null; };
  const cierra = (foco) => { if (pn) { pn.remove(); pn = null; if (foco && sel) sel.focus({preventScroll: true}); sel = null; } };
  function abre(s) {
    if (pn && sel === s) { cierra(true); return; }
    cierra(); sel = s;
    const ops = [...s.options].filter(o => !o.hidden);
    const llenas = ops.filter(o => o.value !== "");
    const conEsc = llenas.filter(o => escudo(o)).length;
    const rejilla = llenas.length > 1 && conEsc >= llenas.length * .6;
    pn = document.createElement("div"); pn.className = "dd-pn"; pn.setAttribute("role", "dialog");
    const tit = s.getAttribute("aria-label") || "Elige";
    pn.setAttribute("aria-label", tit);
    const h = document.createElement("div"); h.className = "dd-h";
    h.innerHTML = "<span></span><button type='button' aria-label='Cerrar'>×</button>"; h.firstChild.textContent = tit;
    const b = document.createElement("div"); b.className = "dd-b " + (rejilla ? "dd-g" : "dd-l");
    ops.forEach(o => {
      const x = document.createElement("button"); x.type = "button"; x.dataset.i = o.index;
      if (o.disabled) x.disabled = true;
      if (o.index === s.selectedIndex) x.classList.add("on");
      const e = rejilla && o.value !== "" ? escudo(o) : null;
      if (e) { const k = e.cloneNode(true); k.style.setProperty("--s", "30px"); if (k.tagName.toLowerCase() === "svg") { k.setAttribute("width", 30); k.setAttribute("height", 30); } x.appendChild(k); }
      if (rejilla && o.value === "") x.classList.add("w");
      x.appendChild(document.createTextNode(o.textContent.trim()));
      b.appendChild(x);
    });
    pn.append(h, b); document.body.appendChild(pn);
    const r = s.getBoundingClientRect(), W = Math.min(Math.max(r.width, rejilla ? 340 : 240), innerWidth - 16);
    pn.style.width = W + "px";
    pn.style.left = Math.max(8, Math.min(r.left, innerWidth - W - 8)) + scrollX + "px";
    pn.style.top = r.bottom + 8 + scrollY + "px";
    const on = b.querySelector(".on") || b.querySelector("button:not(:disabled)");
    if (on) { on.scrollIntoView({block: "nearest"}); on.focus({preventScroll: true}); }
  }
  const quiere = e => { const s = e.target.closest && e.target.closest("select:not([multiple])"); return s && !s.disabled ? s : null; };
  const toca = e => { const s = quiere(e); if (s) { e.preventDefault(); abre(s); } };
  document.addEventListener("mousedown", e => { if (e.button === 0) toca(e); }, true);
  document.addEventListener("touchstart", toca, {capture: true, passive: false});
  document.addEventListener("keydown", e => {
    if (pn && e.key === "Escape") { cierra(true); return; }
    const s = quiere(e);
    if (s && (e.key === "Enter" || e.key === " " || (e.altKey && e.key === "ArrowDown"))) { e.preventDefault(); abre(s); }
  }, true);
  document.addEventListener("click", e => {
    if (!pn) return;
    if (e.target.closest(".dd-pn .dd-h button")) { cierra(true); return; }
    const x = e.target.closest(".dd-pn button[data-i]");
    if (x && !x.disabled) {
      const s = sel; s.selectedIndex = +x.dataset.i; cierra(true);
      s.dispatchEvent(new Event("input", {bubbles: true})); s.dispatchEvent(new Event("change", {bubbles: true})); return;
    }
    if (!e.target.closest(".dd-pn") && !quiere(e)) cierra();
  });
  addEventListener("resize", () => cierra());
})();</script>"""


def aplicar(html: str, oficial: bool = False) -> str:
    """`oficial`: la página conserva sus propios colores (la Quiniela, rojo sobre blanco); solo recibe la barra, la letra
    de los titulares, la redacción justificada y la entrada de los bloques."""
    if os.environ.get("TEMA_CRUDO"):      # para probar el tema sobre la página sin tratar
        return html
    # sin idioma declarado el navegador no parte palabras y el justificado deja huecos enormes en columnas estrechas (14/12/2026)
    extra = "<script>document.documentElement.lang='es'</script>" + FUENTES + f"<style id='tema'>{':root { --muted: #5a6673; }' if oficial else CSS_PIZARRA + fondo.CSS_FONDO}{CSS}{CSS_MOV}{CSS_NAV}{CSS_RACHA}{'' if oficial else CSS_DD}{'' if oficial else CSS_COHER}</style>"
    if "</head>" in html:
        html = html.replace("</head>", extra + "</head>", 1)
    elif "</style>" in html:      # las páginas no llevan <head>: justo detrás de la hoja de estilos principal
        html = html.replace("</style>", "</style>" + extra, 1)
    else:
        html = extra + html
    js = JS + JS_BARRA + JS_ABRE + JS_MOV + JS_NAV + JS_RACHA + ('' if oficial else JS_DD)
    return html.replace("</body>", js + "</body>", 1) if "</body>" in html else html + js


def _colores(html: str) -> str:
    html = _STYLE.sub(lambda m: m.group(1) + _estilos(m.group(2)) + m.group(3), html)
    html = _ATTR.sub(lambda m: f"style={m.group(1)}{_estilos(m.group(2))}{m.group(1)}", html)
    return html
