"""Tema de toda la web: azul marino y ámbar en la barra y las cabeceras, lectura sobre claro (9/12/2026, por la noche).

Historia del día, para no repetirla: un oscuro casi negro («hay muchas cosas que no se leen bien»), un crema, y toda la
web en azul marino («vuelvo a pensar que no sé si todo puede ser en oscuro… muchas cosas no se ven bien»). Lo que queda:
- La marca (azul marino, ámbar, letra estrecha y la pizarra dibujada) va en la barra, la cabecera de la Portada y las
  cabeceras de página. Ahí hay poco texto y en grande.
- Todo lo que se lee (tablas, fichas, redacción) va sobre crema, con texto oscuro.
- La Quiniela va con sus colores de siempre, rojo sobre blanco (`oficial=True`): no se le cambian los colores.

Se aplica al final, sobre la página ya montada, en los cinco paneles. Cualquier cambio de color pasa el medidor de
contraste de la skill revision-panel antes de publicarse.
"""
from __future__ import annotations

import colorsys
import os
import re

FUENTES = ("<link rel='stylesheet' href='https://fonts.googleapis.com/css2?family=Anton&display=swap'>")

CSS_CREMA = """
:root {
  --bg: #f3ebdc; --surface: #fffaf1; --surface-2: #f8f0e2; --fg: #1b2430; --muted: #6a6457; --line: #e3d7c1; --line-2: #d3c5aa;
  --navy: #12263a; --navy-2: #1b3550; --navy-ink: #b3c1d0; --sky: #8cc4f5; --strong: #12263a;
  color-scheme: light;
}
html, body { background: var(--bg); color: var(--fg); }
::selection { background: #12263a; color: #f3ebdc; }
"""

CSS = """
:root { --titular: "Anton", "Roboto Condensed", "Arial Narrow", sans-serif; }
/* el nombre en la barra, con la letra y el ámbar de la portada */
.brand { font: 400 21px/1 var(--titular) !important; letter-spacing: .03em !important; color: #f0b23e !important; }
.brand span { color: #fff !important; margin-left: 6px; } .brand-i { color: #f0b23e !important; }
/* contraste: lo que el medidor encontró justo sobre claro (enlaces, etiquetas ámbar, cifras blancas sobre barras pálidas) */
:root { --accent: #235a9f; }
.chip.warn, .tag.sig, .dl-r.r-medio { color: #8a5a00 !important; } .dl-r.r-bajo { color: #1f6b40 !important; } .dl-r.r-alto { color: #a93226 !important; }
.lx-cb i.d, .en-bar i.fE, .lf-bar span.d, .lf-bar span.a { color: #12263a !important; }
/* titulares grandes en letra estrecha */
.jh h1, .tm-h h2, .fh-n b, h1 { font-family: var(--titular) !important; font-weight: 400 !important; letter-spacing: .01em; text-transform: uppercase; }
.jh h1 { font-size: clamp(34px, 5.4vw, 60px) !important; line-height: .95; }
.jh2 h1 { font-size: clamp(28px, 4.2vw, 46px) !important; }
.tm-h h2 { font-size: clamp(30px, 4.6vw, 48px) !important; line-height: 1; }
/* superficies: un borde fino, sin sombras claras */
img { color-scheme: normal; }
/* textos con degradado y textos en el color de la liga o del equipo: que se lean sobre oscuro */
/* tarjetas: sombra suave y un pequeño salto al pasar por encima de lo que se pulsa */
.box, .panel, .qi, .tb { box-shadow: 0 1px 2px rgba(60,45,20,.06), 0 6px 18px -12px rgba(60,45,20,.25); }
a.tm-c, a.ld, a.en-p, a.ur, a.rc-t, .tb { transition: transform .16s ease, box-shadow .16s ease; }
a.tm-c:hover, a.ld:hover, a.ur:hover, .tb:hover { transform: translateY(-3px); box-shadow: 0 10px 24px -12px rgba(60,45,20,.45); }
:focus-visible { outline: 3px solid #2f6fbf; outline-offset: 2px; }
/* redacción justificada (9/12/2026): lo marca el script en los párrafos y viñetas de texto largo alineados a la izquierda */
.just { text-align: justify; hyphens: auto; -webkit-hyphens: auto; text-wrap: pretty; }
/* bloques que entran al bajar */
@media (prefers-reduced-motion: no-preference) {
  .rv { opacity: 0; transform: translateY(18px); transition: opacity .55s ease, transform .55s ease; }
  .rv.in { opacity: 1; transform: none; }
}
"""

JS = """<script>(() => {
  if (!document.documentElement.lang) document.documentElement.lang = 'es';
  // redacción justificada: párrafos y viñetas con texto largo que van alineados a la izquierda (lo centrado no se toca)
  const just = root => root.querySelectorAll('p, li, blockquote, dd').forEach(el => {
    if (el.classList.contains('just') || el.closest('nav, button, table, .tabs, .appbar, svg')) return;
    const t = (el.textContent || '').trim();
    if (t.length < 40 || el.clientWidth < 420) return;   // en columnas estrechas (o aún ocultas) justificar abre huecos
    const a = getComputedStyle(el).textAlign;
    if (a === 'start' || a === 'left') el.classList.add('just');
  });
  const pasa = () => just(document);
  addEventListener('load', pasa); addEventListener('hashchange', () => setTimeout(pasa, 400));
  new MutationObserver(() => { clearTimeout(window.__jt); window.__jt = setTimeout(pasa, 250); }).observe(document.body || document.documentElement, { childList: true, subtree: true });
})();</script><script>(() => {
  if (!('IntersectionObserver' in window) || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  const io = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target); } }),
                                      { rootMargin: '0px 0px -8% 0px' });
  const SEL = '.panel, .box, .cap, .tm-c, .qi, .po-sec, .card, section.j5b, .ax-hero, .kp-row';
  const marca = root => root.querySelectorAll(SEL).forEach(el => {
    if (el.classList.contains('rv') || el.closest('.rv')) return;
    const r = el.getBoundingClientRect();
    if (r.top < innerHeight && r.bottom > 0) return;          // lo que ya se ve no se anima
    el.classList.add('rv'); io.observe(el);
  });
  const go = () => requestAnimationFrame(() => marca(document));
  addEventListener('load', go); addEventListener('hashchange', () => setTimeout(go, 60));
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


def aplicar(html: str, oficial: bool = False) -> str:
    """`oficial`: la página conserva sus propios colores (la Quiniela, rojo sobre blanco); solo recibe la barra, la letra
    de los titulares, la redacción justificada y la entrada de los bloques."""
    if os.environ.get("TEMA_CRUDO"):      # para probar el tema sobre la página sin tratar
        return html
    if not oficial:
        html = _colores(html)
    extra = FUENTES + f"<style id='tema'>{':root { --muted: #5a6673; }' if oficial else CSS_CREMA}{CSS}</style>"
    if "</head>" in html:
        html = html.replace("</head>", extra + "</head>", 1)
    elif "</style>" in html:      # las páginas no llevan <head>: justo detrás de la hoja de estilos principal
        html = html.replace("</style>", "</style>" + extra, 1)
    else:
        html = extra + html
    return html.replace("</body>", JS + "</body>", 1) if "</body>" in html else html + JS


def _colores(html: str) -> str:
    html = _STYLE.sub(lambda m: m.group(1) + _estilos(m.group(2)) + m.group(3), html)
    html = _ATTR.sub(lambda m: f"style={m.group(1)}{_estilos(m.group(2))}{m.group(1)}", html)
    return html
