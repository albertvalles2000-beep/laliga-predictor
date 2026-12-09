"""Tema de toda la web: el azul marino, el ámbar y la pizarra de la cabecera de la Portada (9/12/2026, por la noche).

El usuario probó antes un oscuro casi negro («hay muchas cosas que no se leen bien») y un crema; al ver la cabecera
nueva de la Portada pidió llevar ese formato y esos colores a todo. Lo que manda es que se lea: cada cambio de este
fichero se comprueba con el medidor de contraste de la skill revision-panel antes de publicar.

Se aplica al final, sobre la página ya montada, en los cinco paneles:
1. Colores base (fondo azul marino, superficies un punto más claras, texto claro, acento ámbar) y titulares grandes
   en letra estrecha.
2. Traducción automática de los colores fijos que quedan en las hojas de estilo y en los `style=""`: un fondo o borde
   claro pasa a una superficie azul (o a su tono, oscurecido, si tenía color) y un texto oscuro, a claro. Los colores
   con carácter (los de los equipos, verdes, rojos…) y las imágenes no se tocan.
3. Bloques que entran con un fundido al bajar (salvo para quien tiene desactivadas las animaciones) y redacción
   justificada.
"""
from __future__ import annotations

import colorsys
import os
import re

FUENTES = ("<link rel='stylesheet' href='https://fonts.googleapis.com/css2?family=Anton&display=swap'>")

CSS = """
:root, :root:not([data-theme="light"]), :root[data-theme="dark"] {
  --bg: #0f2133; --surface: #17314b; --surface-2: #1d3b59; --fg: #eef2f6; --muted: #adbccb; --line: #2a4763; --line-2: #3a5d80;
  --navy: #0b1826; --navy-2: #13293f; --navy-ink: #b3c1d0; --sky: #8cc4f5; --strong: #f1e6d0;
  --accent: #f0b23e; --accent-ink: #12263a; --home: #6aaef2; --away: #b79bff; --draw: #9aa8b6;
  --good: #5ccf8b; --bad: #f58476; --warn: #f0b23e;
  --titular: "Anton", "Roboto Condensed", "Arial Narrow", sans-serif;
  color-scheme: dark;
}
html { background: #0f2133; }
body { color: var(--fg); background-color: #0f2133;
  background-image: linear-gradient(rgba(241,230,208,.035) 1px, transparent 1px), linear-gradient(90deg, rgba(241,230,208,.035) 1px, transparent 1px),
                    radial-gradient(120% 70vh at 85% 0, #1d4468 0%, rgba(15,33,51,0) 70%);
  background-size: 44px 44px, 44px 44px, 100% 100%; background-repeat: repeat, repeat, no-repeat; }
a { color: var(--sky); }
::selection { background: #f0b23e; color: #12263a; }
/* el nombre en la barra, con la letra y el ámbar de la portada */
.brand { font: 400 21px/1 var(--titular) !important; letter-spacing: .03em !important; color: #f0b23e !important; }
.brand span { color: #fff !important; margin-left: 6px; } .brand-i { color: #f0b23e !important; }
/* titulares grandes en letra estrecha */
.jh h1, .tm-h h2, .fh-n b, h1 { font-family: var(--titular) !important; font-weight: 400 !important; letter-spacing: .01em; text-transform: uppercase; }
.jh h1 { font-size: clamp(34px, 5.4vw, 60px) !important; line-height: .95; }
.jh2 h1 { font-size: clamp(28px, 4.2vw, 46px) !important; }
.tm-h h2 { font-size: clamp(30px, 4.6vw, 48px) !important; line-height: 1; }
img { color-scheme: normal; }
/* tarjetas: un borde fino y un pequeño salto al pasar por encima de lo que se pulsa */
.box, .panel, .qi, .tb { box-shadow: 0 10px 28px -18px rgba(0,0,0,.7); }
a.tm-c, a.ld, a.en-p, a.ur, a.rc-t, .tb { transition: transform .16s ease, box-shadow .16s ease, border-color .16s ease; }
a.tm-c:hover, a.ld:hover, a.ur:hover, .tb:hover { transform: translateY(-3px); border-color: #f0b23e; }
:focus-visible { outline: 3px solid #f0b23e; outline-offset: 2px; }
/* sobre rellenos vivos (verde, rojo, gris, ámbar, celeste) la letra va en tinta oscura: en blanco no se leía */
.lx-cb i, .en-bar i, .b3-l.real em, h3.day.today em, h3.day.otras, td.pc.t:not(.lt) { color: #0b1826 !important; }
/* barras y marcas que iban en azul marino sobre claro: ahora en celeste, que se ve sobre el fondo */
.b3-bar i.on, .cal-b i, .dl-bar i, .en-tl i, .h2x-bar .h, .hb-b i, .kr-db i:first-child, .lt-b i, .lt-mb i, .lx-b i.mid, .lx-ep i, .mb span, .np-cb i, .pbar .h,
.pm-bar i, .pr-b i, .rg-leg .lg-m, .rg-m, .sc-g i, .ts-b i, .pb-o.on, .pb-o.real { background: var(--sky); }
/* lo elegido (pestañas y signos) en ámbar con tinta oscura */
.cl-tabs button[aria-pressed="true"], .seg-tabs button[aria-pressed="true"], .st-q button[aria-pressed="true"], .ox .o.on, .qi-s i.on {
  background: #f0b23e !important; border-color: #f0b23e !important; color: #12263a !important; }
/* Portada: títulos y botones que iban en el color de cada liga (oscuro) pasan a tinta clara, con su color en una marca */
.tb h3, .tb .more, .gsb h3, .gs-more, .lgsel button:not([aria-pressed="true"]) { color: var(--fg) !important; }
.tb h3, .gsb h3 { box-shadow: inset 4px 0 0 #f0b23e; padding-left: 10px; } .tk-k { color: #0b1826 !important; }
/* Quiniela: el rojo, como letra, aclarado para que se lea */
.qn, .tk-st, .tk-c b { color: #ff8f96 !important; }
.lf-bar span.d, .lf-bar span.a { color: #0b1826 !important; }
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
_DECL = re.compile(r"(?<![\w-])(background(?:-color)?|border(?:-(?:top|bottom|left|right))?(?:-color)?|outline|fill|stroke|color)"
                   r"(\s*:\s*)([^;}\"']+)")


def _rgb(h: str) -> tuple[float, float, float]:
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def _hex(r: float, g: float, b: float) -> str:
    return "#" + "".join(f"{max(0, min(255, round(x * 255))):02x}" for x in (r, g, b))


def _fondo(h: str) -> str:
    """Fondo o borde claro → superficie azul marino; si tenía color (verde o rojo pálido…), su tono oscurecido."""
    r, g, b = _rgb(h)
    hh, l, sat = colorsys.rgb_to_hls(r, g, b)
    if l < 0.72:
        return h
    frio = sat < 0.14 or 0.5 <= hh <= 0.72
    if frio:                               # blanco → superficie; gris claro de borde o de fondo alterno → un punto más claro
        return _hex(*colorsys.hls_to_rgb(210 / 360, 0.192 + (1 - l) * 0.62, 0.53))
    return _hex(*colorsys.hls_to_rgb(hh, 0.2 + (1 - l) * 0.35, min(sat, 0.55) * 0.75))


def _texto(h: str) -> str:
    """Texto oscuro → claro. Los colores con carácter (rojo, verde…) se aclaran lo justo para leerse sobre el azul."""
    r, g, b = _rgb(h)
    hh, l, sat = colorsys.rgb_to_hls(r, g, b)
    if l > 0.62:
        return h
    if sat < 0.35 or 0.52 <= hh <= 0.72:   # grises y azules oscuros: a la tinta clara
        return _hex(*colorsys.hls_to_rgb(210 / 360, 0.93 - l * 0.42, 0.3))
    return _hex(*colorsys.hls_to_rgb(hh, 0.68, min(sat, 0.8)))


def _gris_oscuro(h: str) -> bool:
    hh, l, sat = colorsys.rgb_to_hls(*_rgb(h))
    return l < 0.45 and (sat < 0.35 or 0.52 <= hh <= 0.72)


_RGBA_B = re.compile(r"rgba\(\s*255,\s*255,\s*255,\s*([\d.]+)\s*\)")


def _decl(m: re.Match) -> str:
    prop, sep, val = m.group(1), m.group(2), m.group(3)
    if "url(" in val or "data:" in val:
        return m.group(0)
    if prop == "color":
        val = _HEX.sub(lambda x: _texto(x.group(0)), val).replace("var(--navy)", "var(--strong)")
    elif prop == "fill":                   # en los dibujos solo se aclara la tinta oscura; los rellenos claros son etiquetas sobre color
        val = _HEX.sub(lambda x: _texto(x.group(0)) if _gris_oscuro(x.group(0)) else x.group(0), val)
    elif prop == "stroke":
        val = _HEX.sub(lambda x: _texto(x.group(0)) if _gris_oscuro(x.group(0)) else _fondo(x.group(0)), val)
    elif "gradient" not in val:
        val = _HEX.sub(lambda x: _fondo(x.group(0)), val)
        if prop.startswith("background"):
            # un blanco casi opaco (tarjeta sobre foto) pasa a azul; los velos finos sobre cabeceras se quedan
            val = _RGBA_B.sub(lambda x: f"rgba(15,33,51,{x.group(1)})" if float(x.group(1)) >= .5 else x.group(0), val)
    return prop + sep + val


def _estilos(css: str) -> str:
    return _DECL.sub(_decl, css)


_STYLE = re.compile(r"(<style[^>]*>)(.*?)(</style>)", re.S)
_ATTR = re.compile(r"""style=(['"])(.*?)\1""", re.S)


def aplicar(html: str) -> str:
    if os.environ.get('TEMA_CRUDO'):      # para probar el tema sobre la página sin tratar
        return html
    html = _STYLE.sub(lambda m: m.group(1) + _estilos(m.group(2)) + m.group(3), html)
    html = _ATTR.sub(lambda m: f"style={m.group(1)}{_estilos(m.group(2))}{m.group(1)}", html)
    extra = FUENTES + f"<style id='tema'>{CSS}</style>"
    if "</head>" in html:
        html = html.replace("</head>", extra + "</head>", 1)
    elif "</style>" in html:      # las páginas no llevan <head>: justo detrás de la hoja de estilos principal
        html = html.replace("</style>", "</style>" + extra, 1)
    else:
        html = extra + html
    html = html.replace("</body>", JS + "</body>", 1) if "</body>" in html else html + JS
    return html
