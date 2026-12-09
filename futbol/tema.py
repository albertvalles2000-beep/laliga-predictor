"""Tema oscuro de toda la web (elegido el 9/12/2026 tras ver elevenupsports.com).

Se aplica al final, sobre la página ya montada, en los cinco paneles:
1. Colores base nuevos (fondo casi negro, superficies grafito, texto claro) y titulares grandes en letra estrecha.
2. Traducción automática de los colores fijos que quedan en las hojas de estilo y en los `style=""`: un fondo o borde
   claro pasa a su versión oscura (mismo tono) y un texto oscuro, a claro. Los colores intermedios (los de los equipos,
   verdes, rojos…) no se tocan, y las imágenes (data:) tampoco.
3. Bloques que entran con un fundido al bajar (salvo para quien tiene desactivadas las animaciones).
"""
from __future__ import annotations

import colorsys
import re

FUENTES = ("<link rel='stylesheet' href='https://fonts.googleapis.com/css2?family=Anton&display=swap'>")

CSS = """
:root, :root:not([data-theme="light"]), :root[data-theme="dark"] {
  --bg: #0d1116; --surface: #151b22; --surface-2: #1b232c; --fg: #e7ecf1; --muted: #93a1b0; --line: #26303b; --line-2: #33404d;
  --navy: #0f1d2c; --navy-2: #172a3e; --navy-ink: #9fb0c2; --sky: #8cc4f5; --strong: #f1e6d0;
  --accent: #5b9be0; --home: #4a8be0; --away: #9a6bff; --draw: #8592a0;
  --good: #3fae6a; --bad: #e0574a; --warn: #e0a640;
  --titular: "Anton", "Roboto Condensed", "Arial Narrow", sans-serif;
  color-scheme: dark;
}
html, body { background: var(--bg); color: var(--fg); }
a { color: var(--sky); }
::selection { background: #f1e6d0; color: #0d1116; }
/* titulares grandes en letra estrecha */
.jh h1, .tm-h h2, .fh-n b, h1 { font-family: var(--titular) !important; font-weight: 400 !important; letter-spacing: .01em; text-transform: uppercase; }
.jh h1 { font-size: clamp(34px, 5.4vw, 60px) !important; line-height: .95; }
.jh2 h1 { font-size: clamp(28px, 4.2vw, 46px) !important; }
.tm-h h2 { font-size: clamp(30px, 4.6vw, 48px) !important; line-height: 1; }
/* superficies: un borde fino, sin sombras claras */
.box, .panel, .match, .ld, .tm-c, .qi { box-shadow: none !important; }
img { color-scheme: normal; }
/* textos con degradado y textos en el color de la liga o del equipo: que se lean sobre oscuro */
.mast-t b { background: linear-gradient(90deg, #8cc4f5, #e4f2ff 60%, #8cc4f5) !important; -webkit-background-clip: text !important; background-clip: text !important; }
.lgsel button:not([aria-pressed="true"]) { color: var(--fg) !important; }
.tb h3, .tb .more { color: var(--fg) !important; } .tb h3 { box-shadow: inset 4px 0 0 var(--c); }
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
    if (t.length < 40) return;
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
_DECL = re.compile(r"(?<![\w-])(background(?:-color)?|border(?:-(?:top|bottom|left|right))?(?:-color)?|outline|box-shadow|fill|stroke|color)"
                   r"(\s*:\s*)([^;}\"']+)")


def _rgb(h: str) -> tuple[float, float, float]:
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def _hex(r: float, g: float, b: float) -> str:
    return "#" + "".join(f"{max(0, min(255, round(x * 255))):02x}" for x in (r, g, b))


def _oscuro(h: str) -> str:
    """Fondo o borde claro → su versión oscura, con el mismo tono y menos saturación."""
    r, g, b = _rgb(h)
    hh, l, s = colorsys.rgb_to_hls(r, g, b)
    if l < 0.74:
        return h
    l2 = 0.085 + (1 - l) * 0.75          # blanco → grafito; gris claro de borde → gris oscuro
    return _hex(*colorsys.hls_to_rgb(hh, l2, s * 0.45))


def _claro(h: str) -> str:
    """Texto oscuro → claro."""
    r, g, b = _rgb(h)
    hh, l, s = colorsys.rgb_to_hls(r, g, b)
    if l > 0.38 or s > 0.55:              # los colores con carácter (rojo, verde…) se quedan
        return h
    return _hex(*colorsys.hls_to_rgb(hh, 0.9 - l * 0.4, s * 0.5))


def _decl(m: re.Match) -> str:
    prop, sep, val = m.group(1), m.group(2), m.group(3)
    if "url(" in val or "data:" in val:
        return m.group(0)
    if prop == "color":
        val = _HEX.sub(lambda x: _claro(x.group(0)), val)
        val = val.replace("var(--navy)", "var(--strong)")
    else:
        val = _HEX.sub(lambda x: _oscuro(x.group(0)), val)
        val = re.sub(r"rgba\(255,\s*255,\s*255,\s*([\d.]+)\)", lambda x: f"rgba(255,255,255,{float(x.group(1)) * .35:.3f})", val) if prop in ("background", "background-color") and "gradient" not in val else val
    return prop + sep + val


def _estilos(css: str) -> str:
    return _DECL.sub(_decl, css)


_STYLE = re.compile(r"(<style[^>]*>)(.*?)(</style>)", re.S)
_ATTR = re.compile(r"""style=(['"])(.*?)\1""", re.S)


def aplicar(html: str) -> str:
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
