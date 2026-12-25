"""Teclado de marcadores de «Todos los mercados» (25/12/2026, boceto aprobado).

Se pone en «Las que más se buscan» (`mercados_ui.bloque_html`): las filas que repite (1 X 2, doble oportunidad, ambos marcan,
más/menos 2,5 y marcador) siguen en el HTML y se esconden mientras está montado. La escena la dibuja `tacto/teclas.js` con
three.js; aquí van los datos por ficha, los estilos y el enganche que reserva el hueco (solo si hay WebGL). Las cifras de las
apuestas y de los marcadores son las de la tabla de mercados; las teclas «5 o más» reparten, según la rejilla del motor, lo
que queda de cada zona (gana local, empate, gana visitante) tras los marcadores que ya están en la tabla."""
from __future__ import annotations

import numpy as np

from . import markets as mk
from . import nombres as N
from . import tacto


def _celdas(d: dict) -> list[list[float]] | None:
    """Probabilidad de cada marcador 0-4 y «5 o más» de cada equipo (filas: goles del local)."""
    exactos = {(i, j): d.get(("MARCADOR", f"{i}-{j}")) for i in range(5) for j in range(5)}
    zonas = {1: d.get(("1X2", "1")), 0: d.get(("1X2", "X")), -1: d.get(("1X2", "2"))}
    o25 = d.get(("TOT2.5", "más"))
    if any(v is None or v != v for v in [*exactos.values(), *zonas.values(), o25]):
        return None
    lh, la, th = mk.fit_rejilla(zonas[1], zonas[-1], o25, (1.4, 1.1))
    P = mk.rejilla(lh, la, th)
    G = np.zeros((6, 6))
    for i in range(P.shape[0]):
        for j in range(P.shape[1]):
            G[min(i, 5), min(j, 5)] += P[i, j]
    signo = lambda i, j: (i > j) - (i < j)
    out = [[0.0] * 6 for _ in range(6)]
    for (i, j), v in exactos.items():
        out[i][j] = float(v)
    for z, total in zonas.items():
        altas = [(i, j) for i in range(6) for j in range(6) if 5 in (i, j) and signo(i, j) == z]
        resto = max(float(total) - sum(v for (i, j), v in exactos.items() if signo(i, j) == z), 0.0)
        peso = sum(G[i, j] for i, j in altas)
        for i, j in altas:
            out[i][j] = float(resto * G[i, j] / peso) if peso > 0 else 0.0
    return out


def bloque(d: dict, home: str, away: str, ch: str, ca: str) -> str:
    """El hueco del teclado con sus datos; vacío si al partido le falta algún mercado. `d`: {(mercado, opción): prob}."""
    from .report import pct3
    claves = [("1X2", "1"), ("1X2", "X"), ("1X2", "2"), ("TOT2.5", "más"), ("TOT2.5", "menos"), ("BTTS", "sí"),
              ("DOBLE", "1X"), ("DOBLE", "X2"), ("L_TOT0.5", "más"), ("V_TOT0.5", "más")]
    if any(d.get(k) is None or d[k] != d[k] or d[k] <= 0 for k in claves):
        return ""
    celdas = _celdas(d)
    if celdas is None:
        return ""
    tres = pct3([float(d[k]) for k in claves[:3]])     # el 1 X 2, redondeado como en la cabecera y en las filas
    pct = [*tres, *(int(f"{100 * d[k]:.0f}") for k in claves[3:])]
    cuota = [f"{1 / d[k]:.2f}".replace(".", ",") for k in claves]
    img = tacto.escudos([home, away])
    datos = {"g": [round(v * 1e12) for fila in celdas for v in fila], "n": [N.corto(home), N.corto(away)],
             "el": [N.el(home), N.el(away)], "img": [img[home], img[away]], "c": [ch, ca], "p": pct, "q": cuota}
    return f"<div class='tk' data-tacto='teclas'>{tacto.datos(datos)}</div>"


CSS = """
.tk { position: relative; }
.mk-box:not(.tk-on) .tk > * { display: none; }
.mk-box.tk-on .mk-pop .mk-tk { display: none; }
.mk-box.tk-on .tk { display: grid; grid-template-columns: minmax(0, 1.45fr) minmax(250px, 1fr); margin: 12px -16px 6px; background: #0c1c2c; color: #fff; text-align: left; min-height: 540px; -webkit-tap-highlight-color: transparent; -webkit-user-select: none; user-select: none; }
.tk-lz { position: relative; min-width: 0; min-height: 540px; }
.tk-lz canvas { position: absolute; inset: 0; width: 100%; height: 100%; display: block; touch-action: pan-y; opacity: 0; transition: opacity .8s; }
.tk-lz.ok canvas { opacity: 1; }
.tk-lz canvas:focus { outline: none; }
.tk-lz canvas:focus-visible { outline: 3px solid #f0b23e; outline-offset: -3px; }
.tk-eje { position: absolute; left: 0; top: 0; display: flex; align-items: center; gap: 8px; pointer-events: none; white-space: nowrap; font: 700 16px/1.2 var(--display, "Roboto Condensed", sans-serif); color: #e9f0f6; }
.tk-eje img { width: 40px; height: 40px; object-fit: contain; flex: none; }
.tk-eje.l.col { flex-direction: column; text-align: center; white-space: normal; width: 104px; gap: 6px; }
.tk-eje.l.col img, .tk-eje.v img { width: 40px; height: 40px; }
.tk-tx { padding: 24px 20px 20px 8px; min-width: 0; align-self: center; }
.tk-tx .tk-tp { font: 700 15px/1.2 var(--display, "Roboto Condensed", sans-serif); text-transform: uppercase; letter-spacing: .06em; color: #b9c9d9; }
.tk-tx .tk-no { margin-top: 4px; font: 400 clamp(25px, 2.6vw, 34px)/1.15 var(--titular, "Anton", sans-serif); color: #fff; min-height: 2.3em; }
.tk-tx .tk-pc { margin-top: 6px; font: 400 clamp(64px, 6.4vw, 96px)/1.05 var(--titular, "Anton", sans-serif); color: #f0b23e; font-variant-numeric: tabular-nums; }
.tk-tx .tk-cu { margin-top: 4px; font: 700 17px/1.35 var(--display, "Roboto Condensed", sans-serif); color: #dfe9f2; min-height: 2.7em; text-align: justify; hyphens: auto; }
.tk-sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }
.tk-ch { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 16px; }
.tk-ch button { text-align: left; display: flex; align-items: center; justify-content: space-between; gap: 10px; flex: 1 1 auto; min-height: 44px; border: 0; border-radius: 0; background: #10253c; color: #fff; padding: 0 12px; font: 700 15px/1.2 var(--display, "Roboto Condensed", sans-serif); cursor: pointer; touch-action: manipulation; transition: transform .16s cubic-bezier(.23,1,.32,1), background-color .16s, opacity .2s; }
.tk-ch button b { font: 400 17px/1 var(--titular, "Anton", sans-serif); color: #f0b23e; font-variant-numeric: tabular-nums; white-space: nowrap; }
.tk-ch button:active { transform: scale(.97); }
.tk-ch button:focus-visible { outline: 3px solid #f0b23e; outline-offset: 2px; }
@media (hover: hover) { .tk-ch button:hover { background: #23466b; } }
.tk-ch button[aria-pressed="true"] { background: #fff; color: #10253c; } .tk-ch button[aria-pressed="true"] b { color: #10253c; }
.tk-ch button.si { box-shadow: inset 0 0 0 2px #f0b23e; } .tk-ch button.nx { opacity: .5; }
@media (max-width: 760px) {
  .mk-box.tk-on .tk { grid-template-columns: minmax(0, 1fr); min-height: 0; }
  .tk-lz { min-height: 0; height: max(300px, min(calc(100vw - 8px), 55vh, 55svh)); }
  .tk-tx { padding: 4px 12px 18px; align-self: start; }
  .tk-tx .tk-no { font-size: 25px; min-height: 0; }
  .tk-tx .tk-pc { font-size: 62px; margin-top: 2px; }
  .tk-eje { font-size: 15px; }
  .tk-eje img, .tk-eje.v img { width: 32px; height: 32px; }
}
@media (prefers-reduced-motion: reduce) { .tk * { transition-duration: .01s !important; } .tk-lz canvas { transition: none; } }
"""

# reserva el hueco al abrir la ficha (solo si hay WebGL); si algo falla, se quita y quedan las filas
JS = ("<script>(()=>{let gl=null;const hay=()=>{if(gl===null){try{const c=document.createElement('canvas'),g=c.getContext('webgl2')||c.getContext('webgl');"
      "gl=!!g;const x=g&&g.getExtension('WEBGL_lose_context');x&&x.loseContext()}catch(e){gl=false}}return gl};"
      "const pon=r=>r.querySelectorAll('.tk').forEach(t=>{if(hay())t.closest('.mk-box').classList.add('tk-on');else t.removeAttribute('data-tacto')});"
      "(window.__secIni=window.__secIni||[]).push(pon);pon(document);"
      "document.addEventListener('tacto-error',e=>{const b=e.target.matches&&e.target.matches('.tk')&&e.target.closest('.mk-box');b&&b.classList.remove('tk-on')})})()</script>")
